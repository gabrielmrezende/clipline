"""`planos` com `achar_quem_fala` ou `quadro = "cheio"`: do que se mede no vídeo ao enquadramento, e o conserto."""

import dataclasses
import json
from types import SimpleNamespace

import pytest

from esteira import autoria, config, consertos, fluxo_planos, leitura
from esteira.conferencia import FALHA, Item, Relatorio, acompanhar_quem_fala, julgar_quem_fala
from esteira.fluxo_planos import planejar_episodio
from esteira.leitura import QuemOnde, falas_do_corte, ler_falas
from esteira.modelos import Corte
from esteira.planos import Plano, gravar_planos, ler_planos
from esteira.quadro import Fonte, Olhar, disposicao
from esteira.quem_fala import MEIO, Fala, Movimento
from esteira.receita import Receita, gravar_receita, ler_receita
from esteira.rostos import Deteccao

CORTE = {"numero": 1, "titulo": "Mesa", "inicio": 0.0, "fim": 20.0, "clima": "leve"}
MESA = {"A": (0.17, [1.0, 0.0, 0.0]), "B": (0.5, [0.0, 1.0, 0.0]), "C": (0.82, [0.0, 0.0, 1.0])}


def detectar_mesa(video, inicio, fim):
    """0 a 10 s: a câmera fechada em A. 10 a 20 s: a mesa com os três."""
    vistos = []
    for i in range(int((fim - inicio) * 2)):
        t = inicio + i * 0.5
        if t < 10:
            vistos.append(Deteccao(t, 0.5, 0.35, 0.13, 0.3, MESA["A"][1]))
        else:
            vistos += [Deteccao(t, x, 0.2, 0.05, 0.12, s) for x, s in MESA.values()]
    return vistos


def boca_de(quem_fala_na_mesa):
    """Um `observar` de mentira: `quem_fala_na_mesa(tempo)` diz a posição (x) de quem mexe a boca."""

    def observar(video, inicio, fim, trilhas, pessoas, tamanho):
        vistos = []
        for trilha, pessoa in zip(trilhas, pessoas):
            for i in range(int((trilha[-1].tempo - trilha[0].tempo + 0.5) * 15)):
                t = trilha[0].tempo + i / 15
                falando = trilha[0].altura > 0.2 or abs(trilha[0].x - quem_fala_na_mesa(t)) < 0.05
                vistos.append(Movimento(t, pessoa, 0.14 if falando else 0.04))
        return vistos

    return observar


@pytest.fixture
def mesa(tmp_path, monkeypatch):
    pasta = tmp_path / "ep"
    (pasta / "transcricao").mkdir(parents=True)
    (pasta / "episodio.json").write_text(json.dumps({"video": str(tmp_path / "v.mp4"), "duracao": 80}), "utf-8")
    (pasta / "aprovados.json").write_text(json.dumps({"cortes": [CORTE]}), "utf-8")
    monkeypatch.setattr(leitura, "limites_de_cena", lambda video, inicio, fim: [0.0, 10.0, 20.0])
    monkeypatch.setattr(leitura, "transicoes", lambda video, inicio, fim: [])
    monkeypatch.setattr(leitura, "silencios", lambda video, inicio, fim: [])
    monkeypatch.setattr(leitura, "sondar", lambda video: SimpleNamespace(largura=1280, altura=720))
    monkeypatch.setattr(fluxo_planos, "gerar_folha", lambda *a, **k: None)
    monkeypatch.setattr(fluxo_planos, "folha_pessoas", lambda *a, **k: None)
    monkeypatch.setattr(fluxo_planos, "olhar_cena", lambda video, amostras, cena, rostos: Olhar())
    ajustes = dataclasses.replace(config.Config(), legenda_altura=1250, enquadramento_achar_quem_fala=True)
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    return pasta


def _trabalho(pasta):
    return pasta / "01-mesa" / "trabalho"


def test_na_mesa_o_quadro_vai_para_quem_mexe_a_boca(mesa):
    """Sem vozes.json: a pessoa da câmera fechada continua na tela quando a mesa inteira aparece."""
    assert planejar_episodio(mesa, None, detectar=detectar_mesa, observar=boca_de(lambda t: 0.17)) == {1: "ok"}
    perto, longe = ler_planos(_trabalho(mesa))
    assert longe.x == pytest.approx(0.17, abs=0.02) and longe.zoom > 1.5
    quem = ler_falas(_trabalho(mesa).parent, Corte(**CORTE))
    assert [f.pessoa for f in quem.falas] == [quem.falando(2)] and quem.lugar(quem.falando(2), 15)[0] == 0.17


def test_quando_a_vez_troca_o_quadro_troca_junto(mesa):
    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=boca_de(lambda t: 0.17 if t < 15 else 0.82))
    planos = ler_planos(_trabalho(mesa))
    assert [round(p.x, 1) for p in planos[1:]] == [0.2, 0.8]
    assert planos[2].inicio == pytest.approx(15, abs=1)


def test_boca_escondida_no_aberto_segue_quem_falava_no_fechado(mesa):
    def nao_da_para_ler(*a):
        return [dataclasses.replace(m, valor=MEIO) if m.tempo >= 10 else m for m in boca_de(lambda t: 9)(*a)]

    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=nao_da_para_ler)
    _, logo_depois, bem_depois = ler_planos(_trabalho(mesa))
    assert logo_depois.x == pytest.approx(0.17, abs=0.02) and logo_depois.fim - logo_depois.inicio >= 2
    assert disposicao(bem_depois) == "inteiro"  # passados uns segundos sem pista nenhuma, já não dá para jurar


def test_sem_saber_quem_fala_mostra_a_mesa_toda_e_avisa(mesa):
    """Na câmera fechada ninguém fala (é uma reação) e, na mesa, as três bocas mexem igual."""

    def todos_falam(*a):
        return [dataclasses.replace(m, valor=0.14 if m.tempo >= 10 else 0.0) for m in boca_de(lambda t: 9)(*a)]

    vistas = planejar_episodio(mesa, None, detectar=detectar_mesa, observar=todos_falam)
    assert "a tela mostra todos" in vistas[1]
    assert disposicao(ler_planos(_trabalho(mesa))[-1]) == "inteiro"


def test_no_quadro_cheio_vale_o_mesmo(mesa, monkeypatch):
    ajustes = dataclasses.replace(config.Config(), legenda_altura=1250, enquadramento_quadro="cheio")
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=boca_de(lambda t: 0.82))
    planos = ler_planos(_trabalho(mesa))
    assert disposicao(planos[0]) == "cheio" and planos[-1].x == pytest.approx(0.82, abs=0.05)


def test_video_em_pe_nao_ganha_recorte(mesa, monkeypatch):
    monkeypatch.setattr(leitura, "sondar", lambda video: SimpleNamespace(largura=1080, altura=1920))
    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=boca_de(lambda t: 0.17))
    (plano,) = ler_planos(_trabalho(mesa))
    assert disposicao(plano) == "inteiro" and plano.divisao[0]["area"] == [0, 0, 1, 1]


def test_as_medidas_caras_sao_feitas_uma_vez(mesa):
    contagem = []

    def contar(*a):
        contagem.append(a)
        return boca_de(lambda t: 0.17)(*a)

    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=contar)
    (_trabalho(mesa) / "enquadramento.json").unlink()
    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=contar)
    assert len(contagem) == 1


def test_falas_de_outro_trecho_nao_valem(mesa):
    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=boca_de(lambda t: 0.17))
    outro = Corte(**{**CORTE, "fim": 19.0})
    assert ler_falas(_trabalho(mesa).parent, outro) is None
    assert falas_do_corte(mesa, Corte(**CORTE)).falas  # as gravadas: sem abrir o vídeo, que não existe


def test_lugar_nao_atravessa_o_corte_de_camera():
    quem = QuemOnde([], {"P1": [[9.5, 0.5, 0.4, 0.1, 0.2], [10.3, 0.17, 0.2, 0.05, 0.1]]}, [0.0, 10.0])
    assert quem.lugar("P1", 9.95)[0] == 0.5 and quem.lugar("P1", 10.05)[0] == 0.17
    assert quem.lugar("P1", 12) is None


# --- o conserto ---


def _quem_na_ponta():
    lugares = {p: [[i * 0.5, x, 0.2, 0.05, 0.12] for i in range(20)] for p, x in (("P1", 0.17), ("P2", 0.5))}
    return QuemOnde([Fala(0.0, 10.0, "P1", 0.99)], lugares, [0.0])


def test_conserto_leva_o_quadro_para_quem_fala():
    quem, fonte = _quem_na_ponta(), Fonte(1280, 720)
    planos = [Plano(0, 6, 0.5), Plano(6, 10, 0.17, 0.2, 2.0)]

    def julgar(lista):
        return julgar_quem_fala(acompanhar_quem_fala(quem, [(p.inicio, p.fim, p) for p in lista], fonte, 1250), [], True)[0]

    assert (julgar(planos).estado, julgar(planos).acao) == (FALHA, "quadro")
    novos = consertos.consertar_quadros(planos, {0: "P1"}, quem, fonte, 1250)
    assert julgar(novos).estado == "ok" and novos[1] == planos[1]


def test_conserto_nao_mexe_no_enquadramento_do_dono(mesa, monkeypatch):
    planejar_episodio(mesa, None, detectar=detectar_mesa, observar=boca_de(lambda t: 0.17))
    trabalho, corte = _trabalho(mesa), Corte(**CORTE)
    ruins = [Plano(0, 20, 0.5)]
    gravar_planos(trabalho, ruins)
    gravar_receita(trabalho, Receita([(0.0, 20.0)], ruins, [], None))
    pessoa = ler_falas(trabalho.parent, corte).falando(15)
    relatorio = Relatorio(1, [Item("quem-fala", FALHA, "fora")], medidas={"quem_fala": [[12 + i / 4, 0, pessoa, False] for i in range(12)]})
    r = SimpleNamespace(destino=lambda c: trabalho.parent, pasta=mesa)
    monkeypatch.setattr(autoria, "e_nosso", lambda destino, arquivo: False)
    with pytest.raises(ValueError, match="mudado por você"):
        consertos._refazer_quadros(r, corte, relatorio)
    assert ler_planos(trabalho) == ruins
    monkeypatch.setattr(autoria, "e_nosso", lambda destino, arquivo: True)
    consertos._refazer_quadros(r, corte, relatorio)
    assert ler_planos(trabalho) == ler_receita(trabalho).planos != ruins


# --- só áudio, capa parada e foto ---------------------------------------------------------------------------------


def _proibido(*a, **k):
    raise AssertionError("não há rosto a procurar aqui")


def test_so_audio_nao_procura_rosto_nem_avisa(mesa):
    """O defeito real: 170 s procurando rosto num vídeo que é a capa e uma onda, e "00:00 sem rosto" no fim."""
    from esteira.fonte import SO_AUDIO

    dados = json.loads((mesa / "episodio.json").read_text("utf-8"))
    (mesa / "episodio.json").write_text(json.dumps(dados | {"ajustes_da_fonte": [SO_AUDIO]}), "utf-8")
    assert planejar_episodio(mesa, None, detectar=_proibido, observar=_proibido) == {1: "ok"}
    assert ler_planos(_trabalho(mesa)) and ler_falas(_trabalho(mesa).parent, Corte(**CORTE)).lugares == {}


def test_imagem_parada_olha_um_quadro_so(mesa, monkeypatch):
    from esteira import rostos

    pedidos = []

    def um_quadro(video, inicio, fim, fina=False):
        pedidos.append((inicio, fim))
        return [Deteccao(inicio, x, 0.2, 0.05, 0.12, s) for x, s in MESA.values()]

    monkeypatch.setattr(leitura, "imagem_parada", lambda *a: True)
    monkeypatch.setattr(rostos, "detectar", um_quadro)
    assert planejar_episodio(mesa, None, detectar=um_quadro, observar=_proibido) == {1: "ok"}
    assert pedidos == [(0.0, 0.5)]
    quem = ler_falas(_trabalho(mesa).parent, Corte(**CORTE))
    assert len(quem.lugares) == 3 and len(quem.lugares["P1"]) == 40  # a mesa vale para o corte inteiro


def test_foto_com_uma_onda_que_se_mexe_nao_pede_quem_fala(mesa):
    """A capa com três pessoas e enfeites que se mexem: ninguém fala ali, e não há o que avisar."""
    def foto(video, inicio, fim):
        return [Deteccao(t * 0.5, x + 0.0005 * (t % 3), 0.2, 0.05, 0.12, s) for t in range(40) for x, s in MESA.values()]

    ninguem = boca_de(lambda t: 9)
    assert planejar_episodio(mesa, None, detectar=foto, observar=ninguem) == {1: "ok"}
