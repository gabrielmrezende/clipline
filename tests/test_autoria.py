"""O automático só refaz o que ele mesmo fez e ninguém tocou."""

import json

import pytest

from esteira import autoria


@pytest.fixture
def corte(tmp_path):
    destino = tmp_path / "ep" / "01-corte"
    (destino / "trabalho").mkdir(parents=True)
    (destino / "trabalho" / "montagem.json").write_text("{}", "utf-8")
    (destino / "corte.mp4").write_bytes(b"v")
    (destino / "post.md").write_text("texto", "utf-8")
    autoria.registrar(destino, "trabalho/montagem.json", "corte.mp4", "post.md", base=tmp_path)
    return destino


def test_feito_pelo_automatico_pode_refazer(corte):
    assert autoria.por_que_nao_refazer(corte, 1) is None


@pytest.mark.parametrize("arquivo", ["trabalho/montagem.json", "post.md", "corte.mp4", "trabalho/pedidos.json"])
def test_mudanca_da_pessoa_impede(corte, arquivo):
    (corte / arquivo).write_text("mudei", "utf-8")
    assert arquivo in autoria.por_que_nao_refazer(corte, 1)


def test_registrar_um_arquivo_nao_marca_a_mudanca_da_pessoa_em_outro(corte, tmp_path):
    (corte / "post.md").write_text("texto da pessoa", "utf-8")
    autoria.registrar(corte, "corte.mp4", base=tmp_path)
    assert autoria.e_nosso(corte, "corte.mp4") and not autoria.e_nosso(corte, "post.md")
    assert "post.md" in autoria.por_que_nao_refazer(corte, 1)


def test_arquivo_apagado_pela_pessoa_impede(corte):
    (corte / "post.md").unlink()
    assert "post.md" in autoria.por_que_nao_refazer(corte, 1)


def test_video_final_aprovacao_e_agenda_impedem(corte):
    (corte.parent / "postagens.json").write_text(json.dumps({"itens": [{"numero": 1, "estado": "cancelado"}]}), "utf-8")
    assert autoria.por_que_nao_refazer(corte, 1) is None
    (corte.parent / "postagens.json").write_text(json.dumps({"itens": [{"numero": 1, "estado": "agendado"}]}), "utf-8")
    assert "agendado" in autoria.por_que_nao_refazer(corte, 1)
    (corte.parent / "postagens.json").write_text("{", "utf-8")
    assert "agendado" in autoria.por_que_nao_refazer(corte, 1)
    (corte / "video-final").mkdir()
    (corte / "video-final" / "meu.mov").write_bytes(b"x")
    assert "video-final" in autoria.por_que_nao_refazer(corte, 1)


def test_corte_de_antes_nao_e_do_automatico(tmp_path):
    (tmp_path / "01" / "trabalho").mkdir(parents=True)
    assert "não foi feito pelo automático" in autoria.por_que_nao_refazer(tmp_path / "01", 1)
