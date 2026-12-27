"""Reenquadrar à mão no painel: as cenas do corte, a janela que a pessoa arrasta e a montagem que vem depois."""

import json
import time
from dataclasses import replace
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from esteira import fazer
from esteira.fazer import Dependencias
from esteira.modelos import Corte
from esteira.painel import rotas_quadro, troca_quadro
from esteira.painel.app import criar_app
from esteira.painel.troca_quadro import Mudanca, aplicar, cenas, janelas, mudar
from esteira.planos import Plano, centro_em, gravar_planos, ler_planos
from esteira.publicar.fila import trava
from esteira.quadro import CHEIO, FAIXA, INTEIRO, MEDIO, Fonte, disposicao, plano_inteiro
from esteira.quadro_filtros import filtro_do_quadro
from tests.auxiliares_painel import criar_episodio

HD = Fonte(1920, 1080)
ROSTO = [0.3, 0.4, 0.1, 0.25]


def _cheio(inicio=0.0, fim=10.0, x=0.3, y=0.45, zoom=1.2, trajeto=None, rosto=ROSTO):
    return Plano(inicio, fim, x, y, zoom, trajeto, [{"quadro": CHEIO, "pessoa": "P1", "rosto": rosto, "borda": 2.0}])


def _dupla(trajeto=None):
    cima = {"x": 0.25, "y": 0.45, "zoom": 1.3, "quadro": "dupla", "pessoa": "P1", "rosto": ROSTO}
    if trajeto:
        cima["trajeto"] = trajeto
    return Plano(0, 10, 0.5, 0.5, 1.0, None, [cima, {"x": 0.75, "y": 0.45, "zoom": 1.3, "quadro": "dupla", "pessoa": "P2"}])


def _cena(plano):
    return cenas([(plano.inicio, plano.fim)], [plano])[0]


# --- as cenas ----------------------------------------------------------------------------------------------------


def test_cada_plano_e_uma_cena_mesmo_partido_por_uma_pausa_tirada():
    planos = [_cheio(0, 10), _cheio(10, 10.1, x=0.6), _cheio(10.1, 30, x=0.7)]
    lista = cenas([(2, 5), (6, 20)], planos)
    assert [(c.em, c.dura) for c in lista] == [(0.0, 7.0), (7.1, 9.9)]  # a de 0,1 s ninguém vê
    assert lista[0].instante == 8.0 and lista[0].plano is planos[0]  # o meio do pedaço maior


def test_trecho_sem_plano_vira_a_cena_que_a_montagem_inventa():
    lista = cenas([(0, 10)], [])
    assert len(lista) == 1 and (lista[0].plano.x, disposicao(lista[0].plano)) == (0.5, FAIXA)
    novos = aplicar(lista, [], [Mudanca(1, "", ((0.7, 0.5, 1.4),))], HD)
    assert [(p.inicio, p.fim, p.x, p.zoom) for p in novos] == [(0.0, 10.0, 0.7, 1.4)]


@pytest.mark.parametrize("plano, lugares", [
    (_cheio(), [(0.0, 1.0)]),
    (Plano(0, 10, 0.5, 0.5, 1.0), [(0.2302, 0.5396)]),
    (_dupla(), [(0.0, 0.4604), (0.4604, 0.5396)]),
    (plano_inteiro(0, 10, None), []),
])
def test_a_janela_diz_onde_aparece_na_tela(plano, lugares):
    assert [(j["topo"], j["altura"]) for j in janelas(_cena(plano), HD)] == lugares


def test_a_proporcao_da_janela_e_a_do_filtro_da_montagem():
    """O que a tela desenha tem de ser o que o ffmpeg recorta."""
    j = janelas(_cena(_cheio(zoom=1.25)), HD)[0]
    altura = 1 / j["zoom"]
    largura = altura * j["proporcao"]
    filtro = filtro_do_quadro("a", "b", _cheio(zoom=1.25), 1920, 1080, 0, 10, 1500)
    recorte = filtro.split("crop=")[1].split(":")
    assert abs(int(recorte[0]) - largura * 1920) <= 2 and abs(int(recorte[1]) - altura * 1080) <= 2


# --- mudar --------------------------------------------------------------------------------------------------------


def test_arrastar_a_janela_muda_so_aquela_cena():
    planos = [_cheio(0, 10), _cheio(10, 20, x=0.7)]
    novos = aplicar(cenas([(0, 20)], planos), planos, [Mudanca(1, "", ((0.4, 0.5, 1.5),))], HD)
    assert (novos[0].x, novos[0].y, novos[0].zoom, novos[1]) == (0.4, 0.5, 1.5, planos[1])
    assert novos[0].divisao[0]["rosto"] == ROSTO  # o rosto ainda está na janela


def test_a_janela_nao_sai_do_quadro():
    novo = mudar(_cena(_cheio()), Mudanca(1, "", ((0.0, 1.0, 1.0),)), HD)
    metade = 9 / 16 / (16 / 9) / 2
    assert (novo.x, novo.y) == (round(metade, 4), 0.5)


def test_quem_segue_a_pessoa_continua_seguindo():
    plano = _cheio(trajeto=[[0.0, 0.30, 0.5], [10.0, 0.40, 0.5]], zoom=1.5)
    novo = mudar(_cena(plano), Mudanca(1, "", ((0.45, 0.5, 1.5),)), HD)
    assert [x for _, x, _ in novo.trajeto] == [0.40, 0.50] and centro_em(novo, 5.0)[0] == pytest.approx(0.45)
    outra = mudar(_cena(plano), Mudanca(1, "", ((0.8, 0.5, 1.5),)), HD)  # foi para quem está do outro lado
    assert outra.trajeto is None and outra.x == 0.8 and "rosto" not in outra.divisao[0]


def test_da_pessoa_para_a_imagem_inteira_e_de_volta():
    inteiro = mudar(_cena(_cheio()), Mudanca(1, INTEIRO), HD)
    assert disposicao(inteiro) == INTEIRO
    de_volta = mudar(_cena(inteiro), Mudanca(1, CHEIO, ((0.6, 0.5, 1.1),)), HD)
    assert disposicao(de_volta) == CHEIO and (de_volta.x, de_volta.zoom) == (0.6, 1.1)
    assert filtro_do_quadro("a", "b", de_volta, 1920, 1080, 0, 10, 1500)
    assert de_volta.divisao[0]["area"][0] < 0.6 < de_volta.divisao[0]["area"][2]  # a foto dividida sabe o que mostrar


def test_dois_na_tela_mudam_um_de_cada_vez():
    plano = _dupla(trajeto=[[0.0, 0.25, 0.45], [10.0, 0.27, 0.45]])
    cena = _cena(plano)
    embaixo = janelas(cena, HD)[1]
    novo = mudar(cena, Mudanca(1, "", ((0.36, 0.45, 1.3), (embaixo["x"], embaixo["y"], 1.6))), HD)
    assert [p[1] for p in novo.divisao[0]["trajeto"]] == [0.35, 0.37]
    assert novo.divisao[1] == {**plano.divisao[1], "zoom": 1.6} and disposicao(novo) == "dupla"


@pytest.mark.parametrize("mudanca, motivo", [
    (Mudanca(1, MEDIO, ((0.5, 0.5, 1.0),)), "não pode virar"), (Mudanca(1, "", ()), "precisa de 1"),
    (Mudanca(9, INTEIRO), "não existe"), (Mudanca(1, "", ((0.3, 0.45, 1.2),)), "já está assim"),
])
def test_o_que_nao_da_e_dito(mudanca, motivo):
    planos = [_cheio()]
    with pytest.raises(ValueError, match=motivo):
        aplicar(cenas([(0, 10)], planos), planos, [mudanca], HD)


# --- pela tela ---------------------------------------------------------------------------------------------------


@pytest.fixture
def tela(tmp_path, monkeypatch):
    pasta = criar_episodio(tmp_path, "Conversa 01", [Corte(1, "Um corte", 2, 12, "leve")], {1})
    video = tmp_path / "v.mp4"
    video.write_bytes(b"video")
    (pasta / "episodio.json").write_text(json.dumps({"video": str(video), "duracao": 30}), "utf-8")
    trabalho = pasta / "01-um-corte" / "trabalho"
    gravar_planos(trabalho, [_cheio(0, 30)])
    monkeypatch.setattr(rotas_quadro, "tamanho_do_video", lambda _: (1920, 1080))
    feitos = []

    def remontar(_pasta, numero):
        feitos.append(ler_planos(trabalho)[0].x)
        return "ok"

    deps = Dependencias(remontar=remontar, conferir=None, capas=lambda destino: feitos.append(destino.name))
    app = criar_app(tmp_path, fazer={"deps_refazer": lambda: deps})
    app.state.tirar_quadro = lambda _video, instante, destino: destino.write_bytes(str(instante).encode())
    with TestClient(app) as cliente:
        yield SimpleNamespace(cliente=cliente, url=f"/api/episodios/{quote('Conversa 01')}/cortes/1/cenas", trabalho=trabalho,
                              video=video, feitos=feitos, deps=deps, app=app, pasta=pasta)


def _pedir(tela, x=0.5, versao=None, **outros):
    versao = versao or tela.cliente.get(tela.url).json()["versao"]
    corpo = {"confirmado": True, "versao": versao, "cenas": [{"numero": 1, "janelas": [{"x": x, "y": 0.45, "zoom": 1.2}]}], **outros}
    return tela.cliente.post(tela.url, json=corpo)


def _fim(tela):
    limite = time.monotonic() + 10
    while time.monotonic() < limite:
        ultimo = tela.app.state.fila.pedidos()[-1]
        if ultimo.estado in ("pronto", "erro"):
            return ultimo
        time.sleep(0.01)
    raise AssertionError("demorou demais")


def test_a_tela_recebe_as_cenas_e_o_quadro_original(tela):
    dados = tela.cliente.get(tela.url).json()
    assert dados["disponivel"] and [c["tela"] for c in dados["cenas"]] == [CHEIO] and dados["forma"] == round(16 / 9, 4)
    assert tela.cliente.get(dados["cenas"][0]["imagem"]).content == b"7.0"
    assert tela.cliente.get(tela.url + "/9.jpg").status_code == 404


def test_sem_o_video_do_episodio_a_tela_diz_por_que(tela):
    tela.video.unlink()
    dados = tela.cliente.get(tela.url).json()
    assert not dados["disponivel"] and "não está mais neste computador" in dados["motivo"]
    assert _pedir(tela, versao="x").status_code == 409


def test_grava_e_monta_de_novo(tela):
    resposta = _pedir(tela)
    assert resposta.status_code == 202 and resposta.json()["tipo"] == "refazer"
    assert _fim(tela).estado == "pronto" and tela.feitos == [0.5, "01-um-corte"]
    assert ler_planos(tela.trabalho)[0].x == 0.5


def test_a_montagem_que_falha_devolve_o_enquadramento(tela):
    antes = (tela.trabalho / "enquadramento.json").read_bytes()
    tela.app.state.deps_refazer = lambda: replace(tela.deps, remontar=lambda _p, _n: "erro: o ffmpeg parou")
    _pedir(tela)
    assert _fim(tela).estado == "erro" and (tela.trabalho / "enquadramento.json").read_bytes() == antes


def test_o_enquadramento_que_mudou_no_meio_nao_e_atropelado(tela):
    versao = tela.cliente.get(tela.url).json()["versao"]
    gravar_planos(tela.trabalho, [_cheio(0, 30, x=0.6)])
    assert _pedir(tela, versao=versao).status_code == 409 and tela.feitos == []


def test_episodio_ocupado_e_pedido_sem_clique(tela):
    assert _pedir(tela, confirmado=False).status_code == 422
    assert _pedir(tela, x=0.3).status_code == 422  # nada mudou
    with trava(tela.pasta / fazer.TRAVA, 60):
        _pedir(tela)
        ultimo = _fim(tela)
    assert ultimo.estado == "erro" and "sendo feito agora" in ultimo.mensagem and tela.feitos == []


def test_a_cena_curta_continua_no_arquivo():
    planos = [_cheio(0, 10), _cheio(10, 10.1), _cheio(10.1, 20)]
    novos = aplicar(cenas([(0, 20)], planos), planos, [Mudanca(2, INTEIRO)], HD)
    assert [disposicao(p) for p in novos] == [CHEIO, CHEIO, INTEIRO] and troca_quadro.VISIVEL > 0.1
