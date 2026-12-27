"""O que a tela do corte conta e entrega: a situação "precisa de revisão", o que mudou na legenda e o pacote para postar."""

import io
import json
import os
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from esteira import capa, conferencia
from esteira.cortar import pasta_do_corte
from esteira.modelos import Corte, Cue
from esteira.painel.app import criar_app
from esteira.painel.rotas_pacote import nome_do_pacote, textos_por_rede
from esteira.receita import Receita, gravar_receita
from tests.auxiliares_painel import criar_episodio

NOME = "Conversa 01"
CORTE = Corte(1, 'Quem paga? "Ele"', 10, 20, "tenso", instagram=True)


@pytest.fixture
def tela(tmp_path):
    pasta = criar_episodio(tmp_path, NOME, [CORTE], {1})
    destino = pasta_do_corte(pasta, CORTE)
    (destino / "corte.mp4").write_bytes(b"video de agora")
    app = criar_app(tmp_path)
    yield TestClient(app), pasta, destino
    app.state.fila.parar(5)


def _url(sufixo=""):
    return f"/api/episodios/{quote(NOME)}/cortes/1{sufixo}"


def _situacao(cliente):
    corte = cliente.get("/api/inicio").json()["episodios"][0]["cortes"][0]
    return corte["estado"], corte["motivo"]


def _conferido(destino: Path, *falhas: str):
    """O relatório da conferência deste corte.mp4, com estes problemas graves."""
    itens = [conferencia.Item("legenda", conferencia.FALHA, f) for f in falhas]
    relatorio = conferencia.Relatorio(1, itens, video=conferencia.marca_do_video(destino / "corte.mp4"))
    (destino / "trabalho" / conferencia.ARQUIVO).write_text(json.dumps(conferencia.como_dict(relatorio)), "utf-8")


# --- precisa de revisão -------------------------------------------------------------------------------------------


def test_revisar_chega_a_tela_com_o_motivo_ate_o_corte_ser_refeito(tela):
    cliente, _, destino = tela
    assert _situacao(cliente) == ("para ver", "")
    _conferido(destino, "a legenda não bate com a fala em 0:12")
    assert _situacao(cliente) == ("revisar", "a legenda não bate com a fala em 0:12")
    os.utime(destino / "corte.mp4", (time.time() + 60,) * 2)
    assert _situacao(cliente) == ("para ver", "")


def test_aprovado_pelo_dono_nao_pede_mais_revisao(tela):
    cliente, _, destino = tela
    _conferido(destino, "x")
    assert cliente.post(_url("/aprovar"), json={"confirmado": True}).status_code == 200
    assert _situacao(cliente) == ("aprovado", "")


# --- ouvi A, corrigi para B ---------------------------------------------------------------------------------------


def test_correcoes_do_relatorio_e_dos_nomes_na_ordem_do_corte(tela):
    cliente, _, destino = tela
    trabalho = destino / "trabalho"
    assert cliente.get(_url()).json()["correcoes"] == []
    gravar_receita(trabalho, Receita([(10, 20)], [], [Cue(0.0, 1.0, ["O Kjell veio"]), Cue(6.5, 8.0, ["com o Kjell"])]))
    trocas = [{"ouvido": "Chell", "certo": "Kjell", "tempos": [7.0], "fonte": "confirmado no título do vídeo", "link": ""},
              {"ouvido": "Joana", "certo": "Joanna", "tempos": [3.0], "fonte": "a frase saiu do corte", "link": ""}]
    (trabalho / "nomes.json").write_text(json.dumps({"versao": 1, "trocas": trocas}), "utf-8")
    anotadas = [{"tempo": 2.4, "antes": "passa", "depois": "não passa", "motivo": "duas escutas ouviram o não"},
                {"tempo": "x", "antes": "a", "depois": "b"}, {"antes": "igual", "depois": "igual"}, "lixo"]
    (trabalho / "conferencia.json").write_text(json.dumps({"itens": [], "correcoes": anotadas}), "utf-8")
    assert [(c["tempo"], c["antes"], c["depois"], c["motivo"]) for c in cliente.get(_url()).json()["correcoes"]] == [
        (2.4, "passa", "não passa", "duas escutas ouviram o não"), (6.5, "Chell", "Kjell", "confirmado no título do vídeo"),
        (None, "a", "b", "")]


# --- o pacote -----------------------------------------------------------------------------------------------------


def _pacote(cliente):
    resposta = cliente.get(_url("/pacote.zip"))
    assert resposta.status_code == 200 and resposta.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(resposta.content)) as pacote:
        return {nome: pacote.read(nome) for nome in pacote.namelist()}, resposta


def test_pacote_com_video_capa_e_um_texto_por_rede(tela, monkeypatch):
    cliente, _, destino = tela
    (destino / "capa.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(capa, "melhor_imagem", lambda _: destino / "capa.jpg")
    dentro, resposta = _pacote(cliente)
    assert set(dentro) == {"01 Quem paga Ele.mp4", "Capa.jpg", "TikTok.txt", "YouTube.txt", "Instagram.txt"}
    assert dentro["01 Quem paga Ele.mp4"] == b"video de agora" and dentro["Capa.jpg"] == b"jpg"
    youtube = dentro["YouTube.txt"].decode("utf-8-sig")
    assert youtube.startswith("Título\r\n------\r\nA Fórmula 1 faz sportswashing?") and "Descrição\r\n" in youtube
    assert "Título" not in dentro["TikTok.txt"].decode("utf-8-sig")
    assert "01%20Quem%20paga%20Ele.zip" in resposta.headers["content-disposition"] or \
        '"01 Quem paga Ele.zip"' in resposta.headers["content-disposition"]


def test_pacote_leva_o_video_final_do_dono_e_diz_o_que_faltou(tela):
    cliente, _, destino = tela
    (destino / "video-final").mkdir(exist_ok=True)
    (destino / "video-final" / "do-capcut.mp4").write_bytes(b"final do dono")
    futuro = time.time() + 60
    os.utime(destino / "video-final" / "do-capcut.mp4", (futuro, futuro))
    (destino / "post.md").unlink()
    dentro, _ = _pacote(cliente)
    assert dentro["01 Quem paga Ele.mp4"] == b"final do dono"
    assert "sem a capa, que ainda não foi separada e sem os textos do post" in dentro["Faltou.txt"].decode("utf-8-sig")


def test_pacote_sem_video_ou_durante_a_montagem(tela, monkeypatch):
    cliente, _, destino = tela
    monkeypatch.setattr(cliente.app.state.fila, "montando_corte", lambda ep, n: True)
    assert cliente.get(_url("/pacote.zip")).status_code == 409
    monkeypatch.undo()
    (destino / "corte.mp4").unlink()
    assert cliente.get(_url("/pacote.zip")).status_code == 404


def test_so_as_redes_do_corte_e_nome_que_o_windows_aceita(tela):
    _, _, destino = tela
    assert set(textos_por_rede(destino, ["tiktok"])) == {"TikTok.txt"}
    assert nome_do_pacote(3, "a/b: c?  d...") == "03 ab c d" and nome_do_pacote(4, "???") == "04"
    assert len(nome_do_pacote(5, "x" * 300)) == 83
