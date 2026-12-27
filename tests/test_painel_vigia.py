"""O que o painel conta da vigia. Só leitura, e o agendador é falso."""

import pytest
from fastapi.testclient import TestClient

from esteira import config, vigia, vigia_comandos
from esteira.config import Config
from esteira.painel.app import criar_app
from esteira.vigia import Estado, Video

CANAL = "UC" + "a" * 22


@pytest.fixture
def painel(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "atual", lambda: Config(auto_canais=(CANAL,), aviso_ntfy="topico-secreto"))
    monkeypatch.setattr(vigia_comandos, "onde_esta", lambda: "windows")
    cortes = tmp_path / "cortes"
    cortes.mkdir()
    return TestClient(criar_app(cortes)), cortes


def test_ligada_com_historico_e_sem_o_topico(painel):
    cliente, cortes = painel
    videos = {f"v{n}": Video(f"v{n}", CANAL, f"Título {n}", "", estado=vigia.PRONTO, quando=f"2026-12-{n + 10}T10:00:00-03:00",
                             pasta=f"Ep {n}", prontos=3) for n in range(7)}
    videos["fila"] = Video("fila", CANAL, "Na fila", "", quando="2026-12-30T10:00:00-03:00")
    vigia.gravar(cortes, Estado(olhou="2026-12-27T14:17:00-03:00", mensagem="Nada novo.", videos=videos))
    resposta = cliente.get("/api/vigia")
    dados = resposta.json()
    assert (dados["ligada"], dados["olhou"], dados["na_fila"], dados["por_dia"]) == (True, "2026-12-27T14:17:00-03:00", 1, 1)
    assert [v["titulo"] for v in dados["videos"]] == [f"Título {n}" for n in (6, 5, 4, 3, 2)]
    assert dados["comando"].endswith("-m esteira vigiar --ligar") and "topico-secreto" not in resposta.text


def test_nunca_ligada_arquivo_estragado_e_agendador_mudo_nao_derrubam_a_tela(painel, monkeypatch):
    cliente, cortes = painel
    monkeypatch.setattr(vigia_comandos, "onde_esta", lambda: None)
    assert cliente.get("/api/vigia").json()["ligada"] is False
    (cortes / vigia.ARQUIVO).write_text("{", "utf-8")
    monkeypatch.setattr(vigia_comandos, "onde_esta", lambda: (_ for _ in ()).throw(FileNotFoundError("schtasks")))
    dados = cliente.get("/api/vigia").json()
    assert dados["ligada"] is None and dados["videos"] == []
    assert (cortes / vigia.ARQUIVO).read_text("utf-8") == "{"  # quem conserta é a vigia


def test_o_painel_nao_liga(painel):
    cliente, _ = painel
    assert cliente.post("/api/vigia", headers={"Origin": "http://testserver"}).status_code in (403, 405)
