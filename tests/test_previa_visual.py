"""A amostra de cada aparência na tela do corte, e o pedido de montar com várias mudanças de uma vez."""

import io
import json
import time
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops

from esteira import ajustes, previa_visual
from esteira.aparencia import ESTILOS
from esteira.modelos import Cue
from esteira.painel.app import criar_app
from esteira.receita import Receita, gravar_receita
from tests.auxiliares import gerar_video_teste

NOME = "Meu Podcast 1"
URL = f"/api/episodios/{quote(NOME)}/cortes/1"
FALA = "O governo gastou mais do que podia neste ano.".split()


@pytest.fixture
def tela(tmp_path):
    cortes = tmp_path / "cortes"
    pasta = cortes / NOME
    trabalho = pasta / "01-o-gasto" / "trabalho"
    trabalho.mkdir(parents=True)
    (pasta / "transcricao").mkdir()
    video = gerar_video_teste(tmp_path / "ep.mp4", 8)
    (pasta / "episodio.json").write_text(json.dumps({"video": str(video), "duracao": 8}), "utf-8")
    (pasta / "aprovados.json").write_text(json.dumps({"cortes": [
        {"numero": 1, "titulo": "O gasto", "inicio": 0.0, "fim": 7.0, "clima": "leve"}]}), "utf-8")
    tempos = [[k * 0.5, k * 0.5 + 0.4] for k in range(len(FALA))]
    (pasta / "transcricao" / "palavras.json").write_text(
        json.dumps([{"texto": t, "inicio": a, "fim": b} for t, (a, b) in zip(FALA, tempos)]), "utf-8")
    (pasta / "01-o-gasto" / "corte.mp4").write_bytes(b"video")
    gravar_receita(trabalho, Receita(
        [(0.0, 7.0)], [], [Cue(0.0, 2.4, ["o governo gastou", "mais do"], palavras=tempos[:5])], encerramento=False,
        gancho="Gastou mais do que podia"))
    app = criar_app(cortes)
    yield TestClient(app), trabalho, app
    app.state.fila.parar(5)


def _imagem(cliente, estilo):
    resposta = cliente.get(estilo["imagem"])
    assert resposta.status_code == 200, resposta.text
    with Image.open(io.BytesIO(resposta.content)) as aberta:
        return aberta.convert("RGB")


def test_cada_estilo_tem_a_sua_amostra_e_o_corte_nao_muda(tela):
    cliente, trabalho, _ = tela
    antes = (trabalho / "montagem.json").read_bytes()
    dados = cliente.get(f"{URL}/aparencia").json()
    assert dados["em_uso"] == "classico" and dados["tem_video"] and dados["gancho"] == "Gastou mais do que podia"
    assert [e["nome"] for e in dados["estilos"]] == list(ESTILOS)
    assert [e["nome"] for e in dados["estilos"] if e["igual"]] == ["classico"]
    amostras = [_imagem(cliente, e) for e in dados["estilos"]]
    assert {a.size for a in amostras} == {previa_visual.TAMANHO}
    assert all(ImageChops.difference(amostras[0], a).getbbox() for a in amostras[1:])
    assert (trabalho / "montagem.json").read_bytes() == antes


def test_ajuste_muda_a_amostra_e_para_no_limite(tela):
    cliente, _, _ = tela
    de_antes = {e["nome"]: e for e in cliente.get(f"{URL}/aparencia").json()["estilos"]}
    maior = {e["nome"]: e for e in cliente.get(f"{URL}/aparencia?ajuste=legenda-maior").json()["estilos"]}
    assert not maior["classico"]["igual"] and maior["podcast"]["imagem"] != de_antes["podcast"]["imagem"]
    assert ImageChops.difference(_imagem(cliente, de_antes["podcast"]), _imagem(cliente, maior["podcast"])).getbbox()
    no_fim = cliente.get(f"{URL}/aparencia?" + "&".join(["ajuste=legenda-maior"] * 4)).json()["estilos"]
    assert all("legenda-maior" not in e["pode"] and "legenda-menor" in e["pode"] for e in no_fim)
    ida_e_volta = cliente.get(f"{URL}/aparencia?ajuste=legenda-maior&ajuste=legenda-menor").json()["estilos"]
    assert next(e for e in ida_e_volta if e["nome"] == "classico")["igual"]


def test_sem_o_video_do_episodio_a_amostra_sai_num_fundo_liso(tela, tmp_path):
    cliente, _, _ = tela
    (tmp_path / "ep.mp4").unlink()
    dados = cliente.get(f"{URL}/aparencia").json()
    assert dados["tem_video"] is False
    assert _imagem(cliente, dados["estilos"][1]).getpixel((5, 900)) == pytest.approx((0x2B, 0x2E, 0x34), abs=4)


def test_recusa_estilo_e_ajuste_que_nao_existem(tela):
    cliente, trabalho, _ = tela
    assert cliente.get(f"{URL}/aparencia/neon.jpg").status_code == 422
    assert cliente.get(f"{URL}/aparencia?ajuste=estilo-podcast").status_code == 422
    (trabalho / "montagem.json").unlink()
    assert cliente.get(f"{URL}/aparencia").status_code == 404


def test_varias_mudancas_numa_montagem_so(tela, monkeypatch):
    cliente, _, app = tela
    recebidos = []
    monkeypatch.setattr(ajustes, "aplicar", lambda pasta, n, ajuste, *a, **k: recebidos.append(ajuste) or ajustes.Resultado("pronto", "ok"))
    pedido = cliente.post(f"{URL}/refazer", json={"botoes": ["estilo-podcast", "legenda-maior", "legenda-mais-alta", "sem-gancho"]})
    assert pedido.status_code == 202, pedido.text
    fim = time.monotonic() + 10
    while not recebidos and time.monotonic() < fim:
        time.sleep(0.01)
    assert recebidos == [ajustes.Ajuste(visual={"estilo": "podcast", "tamanho": 115, "altura": 1120, "gancho": False})]
    assert cliente.post(f"{URL}/refazer", json={"botoes": ["legenda-maior"], "botao": "legenda-menor"}).status_code == 422
    assert cliente.post(f"{URL}/refazer", json={"botoes": ["outra-musica"]}).status_code == 422
