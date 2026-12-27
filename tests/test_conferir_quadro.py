"""O enquadramento do corte pronto: acusa rosto cortado, recorte que corre, rosto borrado e legenda no rosto, e conserta."""

import numpy as np
import pytest
from PIL import Image, ImageFilter

from esteira import conferir_quadro as cq
from esteira.conferencia import AVISO, FALHA, OK, julgar_legenda, julgar_quadro
from esteira.consertos import consertar_quadros, planos_ruins
from esteira.dividida import Emenda
from esteira.leitura import QuemOnde
from esteira.midia import executar_ffmpeg
from esteira.modelos import Cue
from esteira.planos import Plano
from esteira.quadro import ALTURA_DE_CIMA, CHEIO, FAIXA, INTEIRO, Fonte, disposicao
from esteira.quem_fala import Fala

FONTE, TOPO = Fonte(1280, 720), 1250


def _quem(falando="P1", **lugares):
    """`lugares`: pessoa=(x, y, largura, altura), parada de 0 a 10 s."""
    return QuemOnde([Fala(0.0, 10.0, falando, 0.99)], {p: [[i * 0.5, *v] for i in range(20)] for p, v in lugares.items()}, [0.0])


def _cheio(x, inicio=0.0, fim=10.0, trajeto=None, pessoa="P1", rosto=(0.5, 0.4, 0.12, 0.3)):
    return Plano(inicio, fim, x, 0.5, 1.03, trajeto, [{"quadro": CHEIO, "pessoa": pessoa, "rosto": list(rosto)}])


def _cortados(quem, *planos, coberto=lambda t: False):
    return cq.rostos_cortados(quem, [(p.inicio, p.fim, p) for p in planos], FONTE, TOPO, coberto)


def test_rosto_inteiro_e_rosto_partido_na_borda():
    quem = _quem(P1=(0.5, 0.4, 0.12, 0.3))
    assert _cortados(quem, _cheio(0.5)) == (1.0, [])
    # o recorte 9:16 tem 0,307 do quadro: com o centro em 0,36, a borda passa no meio do rosto
    parte, defeitos = _cortados(quem, _cheio(0.5, 0, 8), _cheio(0.36, 8, 10))
    assert parte == pytest.approx(0.8, abs=0.02)
    assert {(d.motivo, d.plano, d.pessoa) for d in defeitos} == {("cortado", 8, "P1")} and defeitos[0].tempo == pytest.approx(8.125)
    assert julgar_quadro(parte, defeitos, [], [], True)[0].estado == FALHA
    assert _cortados(quem, _cheio(0.36), coberto=lambda t: True) == (1.0, [])  # uma foto cobre a tela


def test_vizinho_partido_e_so_aviso_e_fundo_nao_conta():
    """O plano mostra uma pessoa: o meio rosto do vizinho, na borda, incomoda, mas não reprova nem pede conserto."""
    dono = (0.5, 0.4, 0.12, 0.3)
    parte, defeitos = _cortados(_quem(P1=dono, P2=(0.65, 0.4, 0.1, 0.25)), _cheio(0.5))
    assert parte == 1.0 and {(d.motivo, d.pessoa) for d in defeitos} == {(cq.VIZINHO, "P2")}
    item = julgar_quadro(parte, defeitos, [], [], True)[0]
    assert (item.estado, item.acao) == (AVISO, "") and "ao lado" in item.mensagem
    assert _cortados(_quem(P1=dono, P2=(0.65, 0.4, 0.04, 0.08)), _cheio(0.5)) == (1.0, [])
    assert _cortados(_quem(P1=(0.03, 0.4, 0.12, 0.3)), _cheio(0.16))[0] == 1.0  # quem cortou foi a câmera do episódio


def test_na_faixa_vale_quem_esta_no_meio_e_quem_fala():
    """A faixa não diz quem enquadrou: é de quem fica mais perto do meio. Quem fala, partido, conta sempre."""
    lugares = dict(P1=(0.5, 0.4, 0.12, 0.3), P2=(0.8, 0.4, 0.1, 0.25))
    faixa = Plano(0, 10, 0.5, 0.5, 1.0)  # mostra de 0,21 a 0,79: o P2 sai pela metade
    assert {d.motivo for d in _cortados(_quem("P1", **lugares), faixa)[1]} == {cq.VIZINHO}
    parte, defeitos = _cortados(_quem("P2", **lugares), faixa)
    assert parte == 0.0 and {(d.motivo, d.pessoa) for d in defeitos} == {(cq.CORTADO, "P2")}


def test_na_imagem_inteira_todos_contam():
    """O `inteiro` existe para mostrar todos: rosto partido ali é defeito, de quem for."""
    plano = Plano(0, 10, 0.5, 0.5, 1.0, None, [{"quadro": INTEIRO, "area": [0.2, 0.0, 0.8, 1.0]}])
    parte, defeitos = _cortados(_quem(P1=(0.5, 0.4, 0.1, 0.25), P2=(0.8, 0.4, 0.1, 0.25)), plano)
    assert parte == 0.0 and defeitos[0].motivo == cq.CORTADO


def test_corte_curto_de_rosto_passa_e_seguido_nao():
    um_so = [cq.Defeito("cortado", 0, "P1", 3.0)]
    assert julgar_quadro(0.99, um_so, [], [], True)[0].estado == OK
    seguidos = [cq.Defeito("cortado", 0, "P1", 3 + k * 0.25) for k in range(6)]
    item = julgar_quadro(0.97, seguidos, [], [], True)[0]
    assert item.estado == FALHA and item.acao == "quadro" and "0:02.9 a 0:04.4" in item.mensagem
    assert julgar_quadro(0.97, seguidos, [], [], False)[0].acao == ""


def test_recorte_que_corre_e_recorte_calmo():
    calmo = _cheio(0.4, trajeto=[[0, 0.4, 0.5], [4, 0.4, 0.5], [5, 0.5, 0.5], [10, 0.5, 0.5]])
    correndo = _cheio(0.3, trajeto=[[0, 0.3, 0.5], [4, 0.3, 0.5], [4.5, 0.7, 0.5], [10, 0.7, 0.5]])
    assert cq.recortes_rapidos([(0, 10, calmo)], FONTE, TOPO) == (pytest.approx(0.33, abs=0.02), [])
    pior, defeitos = cq.recortes_rapidos([(2, 10, correndo)], FONTE, TOPO)
    assert pior == pytest.approx(0.8 / 0.307, rel=0.03)
    assert 2.0 <= defeitos[0].tempo <= 2.6 and julgar_quadro(1.0, [], defeitos, [], True)[0].estado == FALHA


def _rosto_desenhado(borrado, pasta):
    imagem = Image.new("RGB", (1080, 1920), (90, 70, 60))
    sorteio = np.random.default_rng(3)
    for _ in range(160):
        x, y = sorteio.integers(300, 760), sorteio.integers(500, 1060)
        imagem.paste(tuple(int(v) for v in sorteio.integers(0, 255, 3)), (int(x), int(y), int(x) + 40, int(y) + 40))
    if borrado:
        imagem = imagem.filter(ImageFilter.GaussianBlur(borrado))
    arquivo, video = pasta / f"{borrado}.png", pasta / f"{borrado}.mp4"
    imagem.save(arquivo)
    executar_ffmpeg(["-y", "-loop", "1", "-t", "2", "-i", str(arquivo), "-r", "30", "-pix_fmt", "yuv420p", "-crf", "18", str(video)])
    return video


def test_nitidez_medida_no_corte_pronto(tmp_path):
    rostos = {t: [(300.0, 500.0, 800.0, 1100.0)] for t in (0.0, 0.5, 1.0, 1.5)}
    segmentos = [(0, 1, _cheio(0.5, 0, 1)), (1, 2, _cheio(0.5, 1, 2))]
    nitido = cq.medir_bordas(_rosto_desenhado(0, tmp_path), rostos, segmentos)
    borrado = cq.medir_bordas(_rosto_desenhado(9, tmp_path), rostos, segmentos)
    assert [plano.inicio for _, plano, _ in nitido] == [0, 1]  # um quadro por plano
    assert julgar_quadro(1.0, [], [], nitido, True)[0].estado == OK
    item = julgar_quadro(1.0, [], [], borrado, True)[0]
    assert item.estado == FALHA and item.acao == "quadro" and "borrado" in item.mensagem
    na_faixa = [(t, Plano(0, 1, 0.5), b) for t, _, b in borrado]
    assert (julgar_quadro(1.0, [], [], na_faixa, True)[0].estado, julgar_quadro(1.0, [], [], na_faixa, True)[0].acao) == (AVISO, "")


def test_legenda_na_emenda_e_conferida_na_altura_dela():
    """Na dupla, a legenda fica em 884: um rosto em 960 está livre, e um em 884 está tapado."""
    cue = [Cue(0, 1, ["uma linha"])]
    def julgar(y):
        rosto = {0.5: [(400.0, y - 60.0, 680.0, y + 60.0)]}
        return julgar_legenda(cue, [Emenda(0, 1, ALTURA_DE_CIMA)], rosto, TOPO, consertavel=True)[0]
    assert julgar(ALTURA_DE_CIMA).estado == FALHA and julgar(ALTURA_DE_CIMA).acao == "quadro"
    assert julgar(1040).estado == OK
    assert julgar(TOPO + 40).estado == OK  # embaixo não há legenda nesse trecho


def test_conserto_volta_a_faixa_so_no_plano_ruim():
    quem = _quem(P1=(0.5, 0.4, 0.12, 0.3))
    planos = [_cheio(0.5, 0, 6), _cheio(0.36, 6, 10)]
    ruins = planos_ruins(planos, {"defeitos_do_quadro": [["cortado", 6, "P1", 6.1]]}, quem)
    assert ruins == {6: "P1"}
    novos = consertar_quadros(planos, ruins, quem, FONTE, TOPO)
    assert novos[0] == planos[0] and disposicao(novos[1]) == FAIXA and (novos[1].inicio, novos[1].fim) == (6, 10)
    assert _cortados(quem, *novos) == (1.0, [])


def test_conserto_escolhe_a_imagem_inteira_quando_a_faixa_tambem_tapa_o_queixo():
    quem = _quem(P1=(0.5, 0.75, 0.2, 0.46))
    novo = consertar_quadros([_cheio(0.5)], {0.0: "P1"}, quem, FONTE, TOPO)[0]
    assert disposicao(novo) == INTEIRO and cq.serve(novo, "P1", quem, FONTE, TOPO)


def test_quem_fala_decide_antes_do_rosto_partido():
    quem = _quem(P1=(0.2, 0.4, 0.1, 0.2), P2=(0.8, 0.4, 0.1, 0.2))
    medidas = {"quem_fala": [[1.0, 0.0, "P1", False]], "defeitos_do_quadro": [["cortado", 0.0, "P2", 1.0]]}
    assert planos_ruins([_cheio(0.8)], medidas, quem) == {0.0: "P1"}
    calado = QuemOnde([Fala(0.0, 10.0, None, 0.4)], quem.lugares, [0.0])
    assert planos_ruins([_cheio(0.8, pessoa="P2")], {"defeitos_do_quadro": [["rapido", 0.0, "", 1.0]]}, calado) == {0.0: "P2"}


def _conversa(*falas):
    """Duas pessoas na mesma câmera: P1 à esquerda, P2 à direita. `falas`: (início, fim, pessoa)."""
    lugares = {"P1": (0.25, 0.4, 0.1, 0.2), "P2": (0.75, 0.4, 0.1, 0.2)}
    return QuemOnde([Fala(a, b, p, 0.9) for a, b, p in falas],
                    {p: [[i * 0.5, *v] for i in range(84)] for p, v in lugares.items()}, [0.0])


def test_meio_segundo_do_outro_nao_troca_a_pessoa_do_plano():
    """O defeito real: num plano de 42 s com 40 s de P2, o meio segundo do P1 fora da tela levou o plano para o P1."""
    quem = _conversa((0, 0.5, "P1"), (0.5, 42, "P2"))
    fora = [[t, 0.0, "P1", False] for t in (0.1, 0.4)]
    plano = _cheio(0.75, 0, 42, pessoa="P2", rosto=(0.75, 0.4, 0.1, 0.2))
    assert planos_ruins([plano], {"quem_fala": fora}, quem) == {}  # quem mais fala está na tela: nada a mudar
    com_defeito = {"quem_fala": fora, "defeitos_do_quadro": [["legenda", 0.0, "", 41.5]]}
    assert planos_ruins([plano], com_defeito, quem) == {0.0: "P2"}


def test_plano_em_que_quem_mais_fala_ficou_de_fora_e_refeito_nele():
    quem = _conversa((0, 30, "P1"), (30, 42, "P2"))
    plano = _cheio(0.75, 0, 42, pessoa="P2", rosto=(0.75, 0.4, 0.1, 0.2))
    fora = [[k * 0.25, 0.0, "P1", False] for k in range(120)]
    assert planos_ruins([plano], {"quem_fala": fora}, quem) == {0.0: "P1"}
    # um piscar de olhos fora da tela não vale um plano novo
    assert planos_ruins([plano], {"quem_fala": fora[:2]}, quem) == {}


def test_imagem_inteira_com_alguem_cortado_e_alargada_e_nao_vira_uma_pessoa_so():
    """O defeito real: 14 s com todos na tela, quase sem saber quem fala, viraram a faixa em cima de quem falou 2 s."""
    quem = QuemOnde([Fala(0, 7.5, None, 0.3), Fala(7.5, 10, "P2", 0.9)], _quem(
        P1=(0.3, 0.4, 0.08, 0.15), P2=(0.76, 0.56, 0.1, 0.17), P3=(0.1, 0.23, 0.07, 0.13)).lugares, [0.0])
    plano = Plano(0, 10, 0.4, 0.5, 1.0, None, [{"quadro": INTEIRO, "area": [0.01, 0.01, 0.79, 0.99]}])
    parte, defeitos = _cortados(quem, plano)
    assert parte == 0.0
    medidas = {"defeitos_do_quadro": [[d.motivo, d.plano, d.pessoa, d.tempo] for d in defeitos]}
    novo = consertar_quadros([plano], planos_ruins([plano], medidas, quem), quem, FONTE, TOPO)[0]
    assert disposicao(novo) == INTEIRO and _cortados(quem, novo) == (1.0, [])


def test_sem_saber_quem_fala_fica_quem_o_plano_ja_mostrava():
    quem = QuemOnde([Fala(0, 8, None, 0.3), Fala(8, 10, "P2", 0.9)], _quem(
        P1=(0.3, 0.4, 0.1, 0.2), P2=(0.8, 0.4, 0.1, 0.2)).lugares, [0.0])
    defeito = {"defeitos_do_quadro": [["rapido", 0.0, "", 1.0]]}
    assert planos_ruins([_cheio(0.3, rosto=(0.3, 0.4, 0.1, 0.2))], defeito, quem) == {0.0: "P1"}


def test_rosto_na_beirada_da_imagem_do_episodio_foi_a_camera_que_cortou():
    quem = _quem(P1=(0.5, 0.4, 0.1, 0.2), P2=(0.045, 0.4, 0.085, 0.2))  # começa em 0,0025: a montagem tira 1% da borda
    plano = Plano(0, 10, 0.5, 0.5, 1.0, None, [{"quadro": INTEIRO, "area": [0.01, 0.01, 0.99, 0.99]}])
    assert _cortados(quem, plano) == (1.0, [])


def test_tamanho_do_rosto_de_quem_fala():
    """Decide entre duas versões iguais no resto: a tela cheia mostra a pessoa maior que a imagem inteira."""
    quem = _quem(P1=(0.5, 0.4, 0.12, 0.3), P2=(0.9, 0.4, 0.12, 0.3))
    def medir(plano, de=quem):
        return cq.tamanho_de_quem_fala(de, [(0, 10, plano)], FONTE, TOPO, lambda t: False)
    inteira = Plano(0, 10, 0.5, 0.5, 1.0, None, [{"quadro": INTEIRO, "area": [0.01, 0.01, 0.99, 0.99]}])
    assert medir(_cheio(0.5)) == pytest.approx(0.3 * 1.03, abs=0.01) and medir(inteira) < 0.12
    assert medir(_cheio(0.9, pessoa="P2")) == 0.0  # mostra quem está calado: conta como nada
    assert medir(_cheio(0.5), QuemOnde([Fala(0, 10, None, 0.2)], quem.lugares, [0.0])) is None  # sem saber quem fala


def test_vizinho_cortado_nao_muda_o_plano():
    quem = _quem(P1=(0.5, 0.4, 0.12, 0.3), P2=(0.65, 0.4, 0.1, 0.25))
    assert planos_ruins([_cheio(0.5)], {"defeitos_do_quadro": [], "vizinhos_cortados": [[0.0, "P2", 5.4]]}, quem) == {}


# --- presença e foto ----------------------------------------------------------------------------------------------


def test_presenca_so_conta_quando_a_camera_mostra_alguem():
    quem = QuemOnde([], {"P1": [[i * 0.5, 0.5, 0.4, 0.12, 0.3] for i in range(10)]}, [0.0])  # some depois dos 5 s
    segmentos = [(0.0, 4.0, _cheio(0.5, 0, 4)), (4.0, 10.0, _cheio(0.1, 4, 10))]  # o segundo plano mostra outro lado
    vista = cq.presenca(quem, segmentos, FONTE, TOPO, [1.0, 3.0, 4.5, 8.0])
    assert vista == {1.0: True, 3.0: True, 4.5: False}


def test_foto_treme_menos_que_gente():
    def rosto(anda):
        return QuemOnde([], {"P1": [[i * 0.5, 0.5 + anda * (i % 4) / 3, 0.4, 0.1, 0.2] for i in range(40)]}, [0.0])

    assert cq.so_foto(rosto(0.002)) and not cq.so_foto(rosto(0.01))
    assert not cq.so_foto(QuemOnde([], {}, [0.0]))
    assert not cq.so_foto(QuemOnde([], {"P1": [[i * 0.5, 0.5, 0.4, 0.1, 0.2] for i in range(6)]}, [0.0]))  # três segundos não provam
