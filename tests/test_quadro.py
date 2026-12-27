"""Quadro cheio: a disposição de cada plano, a geometria do recorte e o caminho calmo."""

import dataclasses
import re

import pytest

from esteira import config, quadro, ritmo
from esteira.acompanhar import Amostra, percurso_calmo, velocidade_maxima
from esteira.dividida import intervalos_na_saida, legenda_no_meio
from esteira.enquadrar import Cena, Rosto, TrechoVoz, enquadrar_cena
from esteira.na_tela import janelas, onde_aparece
from esteira.planos import Plano
from esteira.quadro import Fonte, Olhar, disposicao, montar_quadros, mostrar_todos, seguir_na_faixa
from esteira.render import _filtro_do_plano

HD = Fonte(1280, 720)
LEGENDA = 1250
ANA = Rosto("P1", 0.25, 0.35, 0.09, 0.2)
BIA = Rosto("P2", 0.75, 0.38, 0.09, 0.2)
CLOSE = Rosto("P1", 0.5, 0.36, 0.14, 0.32)


def quadros(cena, vozes=(), ligacao=None, olhar=None, amostras=None, fonte=HD):
    planos, _ = enquadrar_cena(cena, list(vozes), ligacao or {}, None, 1.5, 1.5)
    return montar_quadros(planos, [cena], amostras or {}, lambda c, r: olhar or Olhar(), fonte, LEGENDA)


def na_tela(plano, rosto, fonte=HD):
    visto = onde_aparece((rosto.x, rosto.y, rosto.largura, rosto.altura), janelas(plano, plano.inicio, fonte, LEGENDA))
    assert visto is not None
    return visto


# --- escolha por plano ---


def test_uma_pessoa_ocupa_a_tela_inteira():
    (plano,) = quadros(Cena(0, 10, [CLOSE]))
    assert disposicao(plano) == "cheio"
    visto = na_tela(plano, CLOSE)
    x0, y0, x1, y1 = visto.caixa
    assert visto.fracao == pytest.approx(1)
    assert abs((x0 + x1) / 2 - 540) < 5
    olhos = y0 + 0.4 * (y1 - y0)
    assert 1920 * 0.25 < olhos < 1920 * 0.42
    assert y1 < LEGENDA  # a legenda não cobre o queixo
    assert y0 - 0.3 * (y1 - y0) > 0  # sobra lugar para o cabelo
    assert plano.zoom <= quadro.ZOOM_MAXIMO


def test_duas_pessoas_sem_saber_quem_fala_saem_empilhadas():
    (plano,) = quadros(Cena(0, 10, [ANA, BIA]))
    assert disposicao(plano) == "dupla" and [p["pessoa"] for p in plano.divisao] == ["P1", "P2"]
    cima, baixo = na_tela(plano, ANA), na_tela(plano, BIA)
    assert cima.fracao == pytest.approx(1) and baixo.fracao == pytest.approx(1)
    assert cima.caixa[3] < quadro.ALTURA_DE_CIMA - 90  # a legenda, em cima da emenda, não encosta no queixo
    assert baixo.caixa[1] > quadro.ALTURA_DE_CIMA + 90 and baixo.caixa[3] < 1440


def test_duas_pessoas_com_uma_falando_mostra_so_quem_fala():
    vozes = [TrechoVoz(0, 5, "V1"), TrechoVoz(5, 10, "V2")]
    planos = quadros(Cena(0, 10, [ANA, BIA]), vozes, {"V1": "P1", "V2": "P2"})
    assert [disposicao(p) for p in planos] == ["cheio", "cheio"]
    assert [p.divisao[0]["pessoa"] for p in planos] == ["P1", "P2"]
    assert na_tela(planos[1], BIA).fracao == pytest.approx(1)


def test_grupo_mostra_todos_sem_cortar_ninguem():
    grupo = [Rosto(f"P{i}", 0.12 + 0.25 * i, 0.4, 0.06, 0.14) for i in range(4)]
    (plano,) = quadros(Cena(0, 10, grupo))
    assert disposicao(plano) == "inteiro"
    assert all(na_tela(plano, r).fracao == pytest.approx(1) for r in grupo)
    assert all(na_tela(plano, r).caixa[3] < LEGENDA for r in grupo)


def test_slide_aparece_inteiro_com_fundo_limpo():
    (plano,) = quadros(Cena(0, 10, []), olhar=Olhar(grafica=True))
    assert disposicao(plano) == "inteiro" and plano.divisao[0]["fundo"] == "limpo"
    (janela,) = janelas(plano, 0, HD, LEGENDA)
    assert janela.fonte == (0.01, 0.01, 0.99, 0.99) and janela.tela[2] == 1080
    assert janela.tela[1] + janela.tela[3] < LEGENDA


def test_figurante_nao_conta():
    assert quadro.principais(Cena(0, 5, [CLOSE, Rosto("P9", 0.9, 0.8, 0.04, 0.08)])) == [CLOSE]
    assert quadro.principais(Cena(0, 5, [Rosto("P9", 0.5, 0.5, 0.03, 0.05)])) == []


def test_quem_fala_conta_mesmo_pequeno():
    longe = Rosto("P9", 0.9, 0.4, 0.04, 0.08)
    assert longe in quadro.principais(Cena(0, 5, [CLOSE, longe]), [longe])


# --- definição da fonte ---


def test_fonte_sem_definicao_vai_para_o_meio_termo_e_depois_para_a_faixa():
    def com_borda(borda):
        return disposicao(quadros(Cena(0, 10, [CLOSE]), olhar=Olhar(bordas={"P1": borda}))[0])

    assert com_borda(2.6) == "cheio"  # 720p de estúdio
    assert com_borda(4.5) == "medio"
    assert com_borda(7.0) == "faixa"


def test_medio_deixa_o_rosto_inteiro_acima_da_legenda():
    (plano,) = quadros(Cena(0, 10, [CLOSE]), olhar=Olhar(bordas={"P1": 4.5}))
    assert na_tela(plano, CLOSE).fracao == pytest.approx(1) and na_tela(plano, CLOSE).caixa[3] < LEGENDA


# --- fontes que não são o podcast horizontal ---


@pytest.mark.parametrize("largura, altura", [(1080, 1920), (720, 1280), (1080, 1350), (960, 1280)])
def test_video_em_pe_entra_inteiro_sem_outro_recorte(largura, altura):
    fonte = Fonte(largura, altura)
    cena = Cena(0, 10, [Rosto("P1", 0.5, 0.35, 0.4, 0.25)])
    (plano,) = quadros(cena, fonte=fonte)
    (janela,) = janelas(plano, 0, fonte, LEGENDA)
    assert janela.fonte == (0, 0, 1, 1)
    x, y, w, h = janela.tela
    assert w == 1080 and w / h == pytest.approx(largura / altura, abs=0.01) and y + h <= 1920


def test_video_em_pe_e_um_plano_so():
    cenas = [Cena(0, 5, [ANA]), Cena(5, 10, [])]
    planos = [Plano(0, 5, ANA.x), Plano(5, 10)]
    prontos = montar_quadros(planos, cenas, {}, lambda c, r: Olhar(), Fonte(1080, 1920), LEGENDA)
    assert [(p.inicio, p.fim) for p in prontos] == [(0, 10)]


@pytest.mark.parametrize("largura, altura", [(1080, 1080), (1440, 1080), (640, 480), (1920, 1080), (2560, 1080)])
def test_outras_proporcoes_mostram_o_rosto_inteiro_e_sem_deformar(largura, altura):
    fonte = Fonte(largura, altura)
    rosto = Rosto("P1", 0.45, 0.35, 0.3 * 0.7 / fonte.proporcao, 0.3)
    (plano,) = quadros(Cena(0, 10, [rosto]), fonte=fonte)
    assert na_tela(plano, rosto, fonte).fracao == pytest.approx(1)
    (janela,) = janelas(plano, 0, fonte, LEGENDA)
    recorte = (janela.fonte[2] - janela.fonte[0]) * largura / ((janela.fonte[3] - janela.fonte[1]) * altura)
    assert recorte == pytest.approx(janela.tela[2] / janela.tela[3], rel=0.01)


# --- movimento ---


def _caminho(posicao, inicio=0.0, fim=20.0):
    janela = quadro.tamanho_do_recorte(1.1, HD, 1080, 1920)
    amostras = [Amostra(i * 0.5, posicao(i * 0.5), 0.36, 0.3) for i in range(int(fim * 2) + 1)]
    folga = (0.13 * janela.largura, 0.08 * janela.altura)
    limite = (0.24 * janela.largura, 0.14 * janela.altura)
    x, _, trajeto = percurso_calmo(amostras, inicio, fim, janela, folga, limite, (0.5, 0.5), (0, 0.1), quadro.preso)
    return x, trajeto, janela


def test_quem_balanca_na_cadeira_nao_mexe_o_recorte():
    x, trajeto, _ = _caminho(lambda t: 0.5 + (0.02 if int(t * 2) % 2 else -0.02))
    assert trajeto is None and x == pytest.approx(0.5, abs=0.025)


def test_quem_muda_de_lugar_e_seguido_uma_vez_e_devagar():
    _, trajeto, janela = _caminho(lambda t: 0.3 if t < 10 else 0.6)
    xs = [x for _, x, _ in trajeto]
    assert xs[0] == pytest.approx(0.3, abs=0.01) and xs[-1] == pytest.approx(0.6, abs=0.01)
    assert xs == sorted(xs)  # sem ir e voltar
    assert velocidade_maxima(trajeto, janela) <= 0.5
    andando = [(a[0], b[0]) for a, b in zip(trajeto, trajeto[1:]) if b[1] != a[1]]
    assert 9 > andando[0][0] > 6 and andando[-1][1] < 14


def test_na_faixa_o_recorte_segue_quem_fala_e_nao_amplia_demais():
    longe = Rosto("P1", 0.4, 0.3, 0.05, 0.12)
    cena = Cena(0, 20, [longe, Rosto("P2", 0.8, 0.3, 0.05, 0.12)])
    planos, _ = enquadrar_cena(cena, [TrechoVoz(0, 20, "P1")], {"P1": "P1"})
    amostras = {"P1": [Amostra(i * 0.5, 0.25 if i < 20 else 0.55, 0.3, 0.12) for i in range(41)]}
    assert planos[0].zoom == 2.0
    (plano,) = seguir_na_faixa(planos, [cena], amostras, HD)
    assert plano.trajeto and quadro.ampliacao(plano.zoom, HD, 1080, 1036) <= 2.51
    for tempo, x in ((1, 0.25), (19, 0.55)):
        visto = onde_aparece((x, 0.3, 0.05, 0.12), janelas(plano, tempo, HD, LEGENDA))
        assert visto is not None and visto.fracao == pytest.approx(1)


def test_na_faixa_sem_saber_quem_fala_aparecem_todos():
    tres = [Rosto(f"P{i}", x, 0.2, 0.05, 0.12) for i, x in enumerate((0.17, 0.5, 0.82))]
    (plano,) = mostrar_todos([Plano(0, 10, 0.5)], [Cena(0, 10, tres)], {}, HD)
    assert all(na_tela(plano, r).fracao == pytest.approx(1) for r in tres)
    juntos = [Rosto("P1", 0.4, 0.3, 0.1, 0.2), Rosto("P2", 0.6, 0.3, 0.1, 0.2)]
    assert mostrar_todos([Plano(0, 10, 0.5)], [Cena(0, 10, juntos)], {}, HD) == [Plano(0, 10, 0.5)]  # já cabem na faixa


# --- a legenda na emenda ---


def test_legenda_da_dupla_fica_na_emenda_dela():
    (dupla,) = quadros(Cena(0, 10, [ANA, BIA]))
    antiga = Plano(10, 20, divisao=[{"x": 0.2, "y": 0.5, "zoom": 1.0}, {"x": 0.8, "y": 0.5, "zoom": 1.0}])
    trechos = intervalos_na_saida([(0, 10, dupla), (10, 20, antiga)])
    assert [(tuple(i), i.y) for i in trechos] == [((0, 10), quadro.ALTURA_DE_CIMA), ((10, 20), 960)]
    evento = r"Dialogue: 0,0:00:0{}.00,0:00:0{}.00,Bloco,,0,0,0,,{{\an8\pos(540,1250)}}oi"
    assert rf"\pos(540,{quadro.ALTURA_DE_CIMA})" in legenda_no_meio(evento.format(1, 2), trechos)


# --- quem já usa: nada muda ---

DE_SEMPRE = {
    "aberto": (Plano(10, 20), "[t0]crop=1124:1080:398:0,split=2[v0a][v0b];[v0a]scale=-2:1920,crop=1080:1920,gblur=sigma=40"
               "[v0f];[v0b]scale=1080:1036[v0c];[v0f][v0c]overlay=0:442,fps=30,setsar=1,format=yuv420p[v0]"),
    "segue": (Plano(10, 20, 0.3, 0.4, 1.35, [[10, 0.3, 0.4], [12, 0.4, 0.4], [20, 0.4, 0.42]]),
              "[t0]crop=832:800:'256+96*clip((t-0.000)/1.000,0,1)':'32+19*clip((t-1.000)/7.000,0,1)',split=2[v0a][v0b];"
              "[v0a]scale=-2:1920,crop=1080:1920,gblur=sigma=40[v0f];[v0b]scale=1080:1036[v0c];"
              "[v0f][v0c]overlay=0:442,fps=30,setsar=1,format=yuv420p[v0]"),
}


@pytest.mark.parametrize("caso", DE_SEMPRE)
def test_sem_a_chave_o_filtro_e_o_mesmo_de_sempre(caso, monkeypatch):
    monkeypatch.setattr(config, "atual", lambda: config.Config())
    plano, esperado = DE_SEMPRE[caso]
    assert _filtro_do_plano("t0", "v0", plano, 1920, 1080, 11, 19) == esperado


def test_video_em_pe_ocupa_a_tela_sem_ser_achatado(monkeypatch):
    monkeypatch.setattr(config, "atual", lambda: config.Config())
    filtro = _filtro_do_plano("t0", "v0", Plano(10, 20), 720, 1280, 11, 19)
    largura, altura = map(int, re.match(r"\[t0\]crop=(\d+):(\d+):\d+:\d+,scale=1080:1920", filtro).groups())
    assert largura / altura == pytest.approx(1080 / 1920, abs=0.002)
    ligada = dataclasses.replace(config.Config(), enquadramento_achar_quem_fala=True)
    monkeypatch.setattr(config, "atual", lambda: ligada)
    assert "scale=1080:1036[" not in _filtro_do_plano("t0", "v0", Plano(10, 20), 720, 1280, 11, 19)


def test_quadro_desconhecido_no_enquadramento_e_erro_claro():
    with pytest.raises(ValueError, match="quadro 'torto' não existe"):
        disposicao(Plano(0, 1, divisao=[{"quadro": "torto"}]))


# --- a câmera parada ---


def _parada(fim=30.0, trajeto=None, borda=2.0, rosto=(0.5, 0.35, 0.12, 0.29)):
    painel = {"quadro": quadro.CHEIO, "pessoa": "P1", "rosto": list(rosto), "borda": borda}
    return Plano(0.0, fim, 0.5, 0.495, 1.03, trajeto, [painel])


def _alternar(plano, fins, rosto=(0.5, 0.35, 0.29)):
    vistos = {"P1": [Amostra(i * 0.5, *rosto) for i in range(int(plano.fim * 2))]}
    return ritmo.alternar_zoom([plano], vistos, fins, HD, LEGENDA)


def test_camera_parada_alterna_o_zoom_nos_fins_de_frase():
    novos = _alternar(_parada(), [2.0, 6.0, 9.0, 14.0, 28.5])
    assert [(p.inicio, p.fim) for p in novos] == [(0.0, 6.0), (6.0, 14.0), (14.0, 30.0)]
    assert [p.zoom for p in novos] == [1.03, pytest.approx(1.03 * 1.12, abs=1e-3), 1.03]

    def olhos_na_tela(p):
        return (0.35 - 0.029 - p.y) * p.zoom + 0.5

    assert olhos_na_tela(novos[1]) == pytest.approx(olhos_na_tela(novos[0]), abs=0.002)  # o rosto cresce sem pular


def test_camera_parada_sem_alternar():
    assert len(_alternar(_parada(fim=8.0), [4.0])) == 1  # plano curto
    assert len(_alternar(_parada(), [])) == 1  # sem fim de frase
    (sem_definicao,) = _alternar(_parada(borda=4.0), [6.0, 14.0])  # a fonte não aguenta aproximar: só respira devagar
    assert sem_definicao.zoom == _parada().zoom and sem_definicao.divisao[0]["lento"] is True
    na_borda = _alternar(_parada(), [6.0, 14.0], rosto=(0.59, 0.35, 0.29))
    assert [p.zoom for p in na_borda] == [_parada().zoom]  # mais perto, o rosto encostaria na borda
    outra = Plano(0.0, 30.0, 0.5, 0.5, 1.0)
    assert _alternar(outra, [6.0, 14.0]) == [outra]  # só no quadro cheio


def test_camera_parada_com_o_recorte_andando():
    andando = _parada(trajeto=[[0.0, 0.48, 0.495], [10.0, 0.48, 0.495], [11.0, 0.52, 0.495], [30.0, 0.52, 0.495]])
    novos = _alternar(andando, [6.0, 14.0])
    assert [p.zoom > 1.1 for p in novos] == [False, True, False]
    assert [t for t, _, _ in novos[1].trajeto] == [t for t, _, _ in andando.trajeto]
    assert novos[1].trajeto[0][1] == pytest.approx(0.48) and novos[1].trajeto[0][2] != 0.495


# --- a disposição é do corte, não da cena ---


def corte(vezes, olhares, amostras=None, fonte=HD, topo=LEGENDA):
    """`vezes`: (início, fim, rostos, quem fala)."""
    cenas = [Cena(a, b, rostos) for a, b, rostos, _ in vezes]
    planos = []
    for cena, (a, b, rostos, quem) in zip(cenas, vezes):
        vozes, ligacao = ([TrechoVoz(a, b, "V")], {"V": quem}) if quem else ([], {})
        planos += enquadrar_cena(cena, vozes, ligacao, None, 1.5, 1.5)[0]
    return montar_quadros(planos, cenas, amostras or {}, lambda c, r: olhares[cenas.index(c)], fonte, topo)


def test_a_mesma_camera_tem_uma_definicao_so():
    """Numa das cenas a pessoa se mexeu e a medida saiu ruim: a tela não pula por causa disso."""
    boa, ruim = Olhar(bordas={"P1": 2.0}), Olhar(bordas={"P1": 6.0})
    planos = corte([(0, 5, [CLOSE], "P1"), (5, 9, [CLOSE], "P1"), (9, 20, [CLOSE], "P1")], [boa, ruim, boa])
    assert {disposicao(p) for p in planos} == {"cheio"}


def test_outra_camera_da_mesma_pessoa_tem_a_definicao_dela():
    longe = Rosto("P1", 0.5, 0.36, 0.05, 0.12)
    planos = corte([(0, 5, [CLOSE], "P1"), (5, 20, [longe], "P1")], [Olhar(bordas={"P1": 2.0}), Olhar(bordas={"P1": 7.0})])
    assert disposicao(planos[0]) != disposicao(planos[1])


def test_quem_nao_cabe_na_tela_inteira_em_boa_parte_fica_no_45_o_tempo_todo():
    baixo = Rosto("P1", 0.5, 0.5, 0.14, 0.32)
    vezes = [(0, 10, [CLOSE], "P1"), (10, 22, [baixo], "P1")]
    amostras = {"P1": [Amostra(t / 2, 0.5, (0.36 if t < 20 else 0.5), 0.32) for t in range(44)]}
    planos = corte(vezes, [Olhar(bordas={"P1": 2.0})] * 2, amostras)
    assert [disposicao(p) for p in planos] == ["medio", "medio"]


def test_um_instante_sem_saber_quem_fala_nao_pisca():
    dois = [ANA, BIA]
    planos = corte([(0, 8, dois, "P1"), (8, 9, dois, None), (9, 20, dois, "P1")], [Olhar()] * 3)
    assert {p.divisao[0]["pessoa"] for p in planos} == {"P1"} and {disposicao(p) for p in planos} == {"cheio"}
    longa = corte([(0, 8, dois, "P1"), (8, 14, dois, None), (14, 20, dois, "P1")], [Olhar()] * 3)
    assert [disposicao(p) for p in longa] == ["cheio", "dupla", "cheio"]
    assert longa[1].divisao[1]["pessoa"] == "P1"  # quem mais fala fica na metade de baixo, a maior


def test_rosto_baixo_sobe_o_recorte_em_vez_de_encolher():
    """O queixo ficaria atrás da legenda no lugar de sempre: o 4:5 sobe na tela, e não vira a faixa pequena."""
    baixo = Rosto("P1", 0.6, 0.5, 0.2, 0.56)
    amostras = {"P1": [Amostra(t / 2, 0.6, 0.5, 0.56) for t in range(40)]}
    (plano,) = corte([(0, 20, [baixo], "P1")], [Olhar(bordas={"P1": 2.2})], amostras, topo=1240)
    assert disposicao(plano) == "medio" and quadro.topo_do_medio(plano) < quadro.TOPO_MEDIO
    visto = onde_aparece((0.6, 0.5, 0.2, 0.56), janelas(plano, 0, HD, 1240))
    assert visto.fracao == pytest.approx(1) and visto.caixa[3] < 1240


# --- tarjas, chamada dividida e gravação de tela ---


def test_o_recorte_nunca_mostra_a_tarja():
    util = (0.2, 0.0, 0.8, 1.0)
    perto_da_tarja = Rosto("P1", 0.28, 0.4, 0.08, 0.2)
    (plano,) = corte([(0, 10, [perto_da_tarja], "P1")], [Olhar(bordas={"P1": 1.5}, util=util)])
    (janela, *_) = janelas(plano, 0, HD, LEGENDA)
    assert janela.fonte[0] >= 0.2 - 1e-3 and janela.fonte[2] <= 0.8 + 1e-3


CHAMADA = Olhar(bordas={"P1": 1.6, "P2": 1.6}, util=(0.0, 0.25, 1.0, 0.75),
                quadrinhos={"P1": (0.0, 0.25, 0.497, 0.75), "P2": (0.503, 0.25, 1.0, 0.75)})
NA_CHAMADA = [Rosto("P1", 0.27, 0.45, 0.07, 0.17), Rosto("P2", 0.62, 0.45, 0.07, 0.17)]


def test_na_chamada_quem_fala_enche_a_tela_sem_o_vizinho_pela_metade():
    fonte = Fonte(1920, 1080)
    planos = corte([(0, 10, NA_CHAMADA, "P2")], [CHAMADA], fonte=fonte)
    (plano,) = planos
    assert disposicao(plano) in quadro.UM_QUADRO and plano.divisao[0]["pessoa"] == "P2"
    (janela, *_) = janelas(plano, 0, fonte, LEGENDA)
    assert janela.fonte[0] >= 0.503 - 1e-3  # nada da janela da esquerda
    assert plano.divisao[0]["parte"] == [0.503, 0.25, 1.0, 0.75]


def test_na_chamada_sem_saber_quem_fala_cada_metade_e_uma_janela():
    fonte = Fonte(1920, 1080)
    (plano,) = corte([(0, 10, NA_CHAMADA, None)], [CHAMADA], fonte=fonte)
    assert disposicao(plano) == "dupla"
    esquerda, direita = janelas(plano, 0, fonte, LEGENDA)
    assert esquerda.fonte[2] <= 0.497 + 1e-3 and direita.fonte[0] >= 0.503 - 1e-3


def test_gravacao_de_tela_mostra_o_slide_em_cima_e_a_pessoa_embaixo():
    pessoa = Rosto("P1", 0.89, 0.5, 0.05, 0.12)
    olhar = Olhar(bordas={"P1": 3.0}, util=(0.0, 0.15, 0.77, 0.85), quadrinhos={"P1": (0.78, 0.4, 1.0, 0.6)},
                  conteudo=(0.0, 0.15, 0.75, 0.85))
    (plano,) = corte([(0, 10, [pessoa], "P1")], [olhar])
    assert disposicao(plano) == "conteudo" and plano.divisao[0]["area"] == [0.0, 0.15, 0.75, 0.85]
    slide, dela = janelas(plano, 0, HD, LEGENDA)
    assert dela.fonte[0] >= 0.78 - 1e-3 and dela.fonte[2] <= 1.0  # nada do slide junto dela
    assert slide.tela[2] > 700 and slide.tela[1] + slide.tela[3] <= quadro.ALTURA_DE_CIMA <= dela.tela[1]
    apoio = quadro.plano_de_apoio(plano, HD)  # com uma foto em cima, a pessoa continua no mesmo lugar
    assert disposicao(apoio) == "apoio" and (apoio.x, apoio.zoom) == (plano.divisao[1]["x"], plano.divisao[1]["zoom"])


def test_slide_sem_ninguem_se_move_devagar():
    (parado,) = quadros(Cena(0, 10, []), olhar=Olhar(grafica=True, parada=True))
    assert parado.divisao[0]["lento"] is True


def test_foto_com_duas_pessoas_aparece_toda_mesmo_com_uma_delas_falando():
    foto, camera = Olhar(parada=True), Olhar()
    planos = corte([(0, 8, [ANA], "P1"), (8, 12, [ANA, BIA], "P1"), (12, 20, [ANA], "P1")], [camera, foto, camera])
    assert [disposicao(p) for p in planos] == ["cheio", "inteiro", "cheio"] and planos[1].divisao[0]["lento"] is True


def test_retrato_enche_a_tela_e_foto_de_longe_aparece_toda():
    (retrato,) = corte([(0, 5, [CLOSE], "P1")], [Olhar(parada=True)])
    assert disposicao(retrato) == "cheio" and retrato.divisao[0]["lento"] is True
    longe = Rosto("P1", 0.4, 0.3, 0.03, 0.07)
    (toda,) = quadros(Cena(0, 5, [longe]), [TrechoVoz(0, 5, "V")], {"V": "P1"}, Olhar(parada=True))
    assert disposicao(toda) == "inteiro"
