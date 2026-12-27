"""Programar os cortes aprovados de uma vez: a proposta, o resumo e a confirmação pelo painel."""

import json
import threading
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from esteira.aprovacao import aprovar
from esteira.cortar import pasta_do_corte
from esteira.modelos import Corte
from esteira.painel.app import criar_app
from esteira.publicar.fila import Item, gravar_fila, ler_fila, trava
from esteira.publicar.http import ErroRede, Resultado
from esteira.receita import Musica
from tests.auxiliares import gerar_video_teste
from tests.auxiliares_painel import criar_episodio
from tests.auxiliares_publicar import FUSO

CREDITO = "Música: Ice Flow — Kevin MacLeod (incompetech.com), licença CC BY 4.0"
AGORA = datetime(2026, 11, 1, 10, 0, tzinfo=FUSO)
BASE = "/api/episodios/Ep%2001/programar"


class RedeFalsa:
    def __init__(self, estado):
        self.estado, self.enviados, self.ao_publicar = estado, [], None

    def publicar(self, video, textos, data, modo, **extras):
        self.enviados.append(video.parent.parent.name[:2])
        if self.ao_publicar:
            self.ao_publicar(video)
        return Resultado(self.estado, "https://x/1", "1")


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    return gerar_video_teste(tmp_path_factory.mktemp("v") / "v.mp4", 3, 1080, 1920).read_bytes()  # o Reels pede 3 s


@pytest.fixture
def cenario(tmp_path, video):
    cortes = tmp_path / "cortes"
    lista = [Corte(1, "Um", 1.0, 20.0, "leve", instagram=False), Corte(2, "Dois", 1.0, 20.0, "leve", instagram=True),
             Corte(3, "Três", 1.0, 20.0, "leve", instagram=False, data="2026-11-20 12:00"),
             Corte(4, "Quatro, ainda por ver", 1.0, 20.0, "leve")]
    pasta = criar_episodio(cortes, "Ep 01", lista, {1, 2, 3, 4}, musica=Musica("m.mp3", credito=CREDITO))
    for corte in lista:
        destino = pasta_do_corte(pasta, corte)
        (destino / "corte.mp4").write_bytes(video)
        if corte.numero != 4:
            aprovar(destino, base=cortes)
    app = criar_app(cortes)
    redes = {"youtube": RedeFalsa("privado"), "tiktok": RedeFalsa("rascunho"), "instagram": RedeFalsa("publicado")}
    app.state.redes_publicar = lambda: redes
    app.state.contas_publicar = lambda: ["youtube", "instagram", "tiktok"]
    app.state.modos_publicar = lambda: {"youtube": "privado", "tiktok": "rascunho"}
    app.state.agora_publicar = lambda: AGORA
    app.state.trava_publicar = tmp_path / "publicar.trava"
    cliente = TestClient(app)
    cliente.app_, cliente.pasta, cliente.redes = app, pasta, redes
    return cliente


def _esperar(cliente, id_):
    for _ in range(500):
        pedido = cliente.app_.state.fila.pedido(id_)
        if pedido.estado not in ("na fila", "montando"):
            return pedido
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def _itens(cliente, **mudancas):
    proposta = cliente.get(BASE).json()["itens"]
    return [{"numero": i["numero"], "data": i["data"], "redes": i["redes"], **mudancas} for i in proposta]


def _confirmar(cliente, itens):
    marca = cliente.post(f"{BASE}/resumo", json={"itens": itens}).json()["marca"]
    return cliente.post(BASE, json={"itens": itens, "marca": marca, "confirmado": True})


# --- a proposta ----------------------------------------------------------------------------------------------------


def test_proposta(cenario):
    dados = cenario.get(BASE).json()
    assert [(i["numero"], i["data"], i["redes"], i["do_calendario"]) for i in dados["itens"]] == [
        (1, "2026-11-02T18:00", ["youtube", "tiktok"], False),
        (2, "2026-11-03T18:00", ["youtube", "instagram", "tiktok"], False),
        (3, "2026-11-20T12:00", ["youtube", "tiktok"], True),
    ]
    assert all(i["problemas"] == [] for i in dados["itens"])
    assert (dados["fuso"], dados["hoje"], dados["inicio"], dados["hora"], dados["intervalo"]) == (
        "Brasília", "2026-11-01", "2026-11-02", "18:00", 1)
    assert dados["programados"] == []
    assert all((i["formato"], i["largura"], i["altura"]) == ("9:16", 1080, 1920) for i in dados["itens"])


def test_comeco_hora_e_espaco_recalculam(cenario):
    dados = cenario.get(BASE, params={"inicio": "2026-11-10", "hora": "09:30", "intervalo": 2, "calendario": False}).json()
    assert [i["data"] for i in dados["itens"]] == ["2026-11-10T09:30", "2026-11-12T09:30", "2026-11-14T09:30"]
    dados = cenario.get(BASE, params={"fora": "1", "calendario": False}).json()
    assert [i["data"][:10] for i in dados["itens"]] == ["2026-11-04", "2026-11-02", "2026-11-03"]


@pytest.mark.parametrize("parametros", [{"intervalo": 0}, {"intervalo": 99}, {"inicio": "9999-12-31"}, {"hora": "25:00"}])
def test_ritmo_invalido(cenario, parametros):
    assert cenario.get(BASE, params=parametros).status_code == 422


def test_pula_o_dia_da_fila_de_outro_episodio(cenario):
    outro = cenario.pasta.parent / "Ep 02"
    outro.mkdir()
    gravar_fila(outro, [Item(9, "youtube", "2026-11-02T08:00:00-03:00", "privado")], base=cenario.pasta.parent)
    (cenario.pasta.parent / "Ep 03").mkdir()
    (cenario.pasta.parent / "Ep 03" / "postagens.json").write_text("{quebrado", "utf-8")
    assert [i["data"][:10] for i in cenario.get(BASE).json()["itens"]] == ["2026-11-03", "2026-11-04", "2026-11-20"]


def test_so_as_redes_com_conta_e_o_que_falta_em_cada_corte(cenario):
    cenario.app_.state.contas_publicar = lambda: ["youtube"]
    post = cenario.pasta / "01-um" / "post.md"
    post.write_text(post.read_text("utf-8").replace("Kevin MacLeod", "alguém"), "utf-8")
    um, dois, _ = cenario.get(BASE).json()["itens"]
    assert um["redes"] == um["livres"] == ["youtube"] and um["problemas"] == ["youtube: falta o crédito da música"]
    assert dois["problemas"] == [] and dois["sem_conta"] == ["tiktok", "instagram"]


def test_corte_com_algo_a_corrigir_nao_deixa_dia_vazio(cenario):
    (cenario.pasta / "01-um" / "post.md").unlink()
    um, dois, _ = cenario.get(BASE).json()["itens"]
    assert um["problemas"][0].startswith("post.md não encontrado")
    assert (dois["data"], um["data"]) == ("2026-11-02T18:00", "2026-11-03T18:00")


def test_sem_conta_nenhuma(cenario):
    cenario.app_.state.contas_publicar = list
    dados = cenario.get(BASE).json()
    assert dados["contas"] == [] and [i["redes"] for i in dados["itens"]] == [[], [], []]


def test_episodio_ilegivel_diz_o_motivo(cenario):
    (cenario.pasta / "postagens.json").write_text("{quebrado", "utf-8")
    r = cenario.get(BASE)
    assert r.status_code == 422 and r.json()["detail"].startswith("Não consegui ler o episódio")
    assert cenario.get("/api/inicio").status_code == 200


# --- o resumo e a confirmação ----------------------------------------------------------------------------------------


def test_programa_todos_com_uma_confirmacao(cenario):
    itens = _itens(cenario)
    itens[0]["data"] = "2026-11-05T07:15"
    itens[1]["redes"] = ["tiktok"]
    r = cenario.post(f"{BASE}/resumo", json={"itens": itens})
    assert r.status_code == 200, r.text
    assert "Data: quinta-feira, 05/11/2026 às 07:15 (Brasília)" in r.json()["itens"][0]["resumo"]
    assert "== YouTube" not in r.json()["itens"][1]["resumo"]
    assert ler_fila(cenario.pasta) == []

    r = cenario.post(BASE, json={"itens": itens, "marca": r.json()["marca"], "confirmado": True})
    assert r.status_code == 202, r.text
    pedido = _esperar(cenario, r.json()["id"])
    assert (pedido.estado, pedido.mensagem, pedido.avisos) == ("pronto", "3 de 3 programados", [])
    assert [(i.numero, i.rede, i.estado) for i in ler_fila(cenario.pasta)] == [
        (1, "youtube", "privado"), (1, "tiktok", "agendado"), (2, "tiktok", "agendado"),
        (3, "youtube", "privado"), (3, "tiktok", "agendado")]
    dados = cenario.get(BASE).json()
    assert dados["itens"] == [] and [p["numero"] for p in dados["programados"]] == [1, 2, 3]
    episodio = cenario.get("/api/inicio").json()["episodios"][0]
    assert (episodio["para_programar"], episodio["programados"]) == (0, 3)


@pytest.mark.parametrize("corpo", [{}, {"confirmado": False}, {"confirmado": "true"}, {"confirmado": 1}])
def test_sem_o_sim_literal_nada_acontece(cenario, corpo):
    itens = _itens(cenario)
    marca = cenario.post(f"{BASE}/resumo", json={"itens": itens}).json()["marca"]
    assert cenario.post(BASE, json={"itens": itens, "marca": marca, **corpo}).status_code == 422
    assert ler_fila(cenario.pasta) == []


def _muda_texto(cenario, itens):
    post = cenario.pasta / "02-dois" / "post.md"
    post.write_text(post.read_text("utf-8").replace("## TikTok\n", "## TikTok\nMais uma frase.\n"), "utf-8")


def _muda_video(cenario, itens):
    destino = cenario.pasta / "02-dois"
    with open(destino / "corte.mp4", "ab") as arquivo:
        arquivo.write(b"\0" * 8)
    aprovar(destino, base=cenario.pasta.parent)


def _muda_data(cenario, itens):
    itens[1]["data"] = "2026-11-03T18:01"


def _tira_um(cenario, itens):
    itens.pop()


@pytest.mark.parametrize("mudar", [_muda_texto, _muda_video, _muda_data, _tira_um])
def test_recusa_se_algo_mudou_desde_o_resumo(cenario, mudar):
    itens = _itens(cenario)
    marca = cenario.post(f"{BASE}/resumo", json={"itens": itens}).json()["marca"]
    mudar(cenario, itens)
    r = cenario.post(BASE, json={"itens": itens, "marca": marca, "confirmado": True})
    assert r.status_code == 409 and "resumo de novo" in r.json()["detail"]
    assert ler_fila(cenario.pasta) == []


def test_um_corte_que_falha_nao_para_os_outros(cenario):
    """O texto do corte 2 muda enquanto o corte 1 sobe: o 2 é recusado, o 3 segue."""
    cenario.redes["youtube"].ao_publicar = lambda video: "01-um" in str(video) and _muda_texto(cenario, None)
    pedido = _esperar(cenario, _confirmar(cenario, _itens(cenario)).json()["id"])
    assert pedido.estado == "pronto" and pedido.mensagem == "2 de 3 programados"
    assert pedido.avisos == ["Corte 2: o corte, o texto ou a data mudaram desde o resumo"]
    assert {i.numero for i in ler_fila(cenario.pasta)} == {1, 3}
    assert [i["numero"] for i in cenario.get(BASE).json()["itens"]] == [2]


def test_erro_da_rede_diz_qual_e_por_que_e_volta_para_a_proposta(cenario):
    def recusar(video):
        if "02-dois" in str(video):
            raise ErroRede("youtube: HTTP 403 cota esgotada", False)

    cenario.redes["youtube"].ao_publicar = recusar
    pedido = _esperar(cenario, _confirmar(cenario, _itens(cenario)).json()["id"])
    assert pedido.avisos == ["Corte 2: youtube: youtube: HTTP 403 cota esgotada"]
    dois, = cenario.get(BASE).json()["itens"]
    assert dois["redes"] == ["youtube"] and dois["livres"] == ["youtube"]
    assert dois["falhas"] == [{"rede": "youtube", "erro": "youtube: HTTP 403 cota esgotada"}]


def test_resumo_recusa_e_diz_o_motivo_de_cada_corte(cenario):
    itens = _itens(cenario)
    itens[0]["data"], itens[1]["redes"] = "2026-10-01T18:00", []
    r = cenario.post(f"{BASE}/resumo", json={"itens": itens})
    assert r.status_code == 422
    assert r.json()["recusados"] == [{"numero": 1, "problemas": ["data no passado"]},
                                     {"numero": 2, "problemas": ["nenhuma rede escolhida"]}]


def test_conta_que_saiu_e_recusada(cenario):
    itens = _itens(cenario)[:1]
    cenario.app_.state.contas_publicar = lambda: ["tiktok"]
    r = cenario.post(f"{BASE}/resumo", json={"itens": itens})
    assert r.json()["recusados"] == [{"numero": 1, "problemas": ["youtube: conta não conectada"]}]


def test_corte_repetido_ou_lista_vazia(cenario):
    itens = _itens(cenario)[:1]
    assert cenario.post(f"{BASE}/resumo", json={"itens": itens * 2}).status_code == 422
    assert cenario.post(f"{BASE}/resumo", json={"itens": []}).status_code == 422


def test_outra_publicacao_em_andamento(cenario):
    with trava(cenario.app_.state.trava_publicar):
        pedido = _esperar(cenario, _confirmar(cenario, _itens(cenario)).json()["id"])
    assert pedido.estado == "erro" and "Outra publicação" in pedido.mensagem and ler_fila(cenario.pasta) == []


def test_parar_no_meio_mantem_o_que_ja_foi(cenario):
    comecou, seguir = threading.Event(), threading.Event()

    def esperar(_video):
        comecou.set()
        seguir.wait(10)

    cenario.redes["youtube"].ao_publicar = esperar
    id_ = _confirmar(cenario, _itens(cenario)).json()["id"]
    assert comecou.wait(10)
    corpo = {"data": "2026-11-09T18:00", "redes": ["tiktok"]}
    url = "/api/episodios/Ep%2001/cortes/2/publicacao"
    marca = cenario.post(f"{url}/resumo", json=corpo).json()["marca"]
    assert cenario.post(url, json={**corpo, "marca": marca, "confirmado": True}).status_code == 409  # já está no lote
    assert cenario.post(f"/api/tarefas/{id_}/cancelar", json={"confirmado": True}).status_code == 200
    seguir.set()
    assert _esperar(cenario, id_).estado == "cancelado"
    assert {i.numero for i in ler_fila(cenario.pasta)} == {1}
    assert not cenario.app_.state.trava_publicar.exists()


def test_cancelar_devolve_o_corte_para_a_proposta(cenario):
    itens = [{**i, "redes": ["tiktok"]} for i in _itens(cenario)]
    _esperar(cenario, _confirmar(cenario, itens).json()["id"])
    r = cenario.post("/api/episodios/Ep%2001/cortes/2/publicacao/cancelar", json={"redes": ["tiktok"], "confirmado": True})
    assert r.json()["mensagens"] == ["tiktok: cancelado"]
    dados = cenario.get(BASE).json()
    assert [i["numero"] for i in dados["itens"]] == [2] and [p["numero"] for p in dados["programados"]] == [1, 3]


def test_a_tela_inicial_conta_os_aprovados_sem_data(cenario):
    episodio = cenario.get("/api/inicio").json()["episodios"][0]
    assert (episodio["para_programar"], episodio["programados"]) == (3, 0)
