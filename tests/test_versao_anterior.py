"""A cópia inteira do corte antes de um conserto: volta tudo, sem sobras, também depois de uma queda no meio."""

import json
import os

import pytest

from esteira import autoria, versao_anterior as va
from esteira.publicar.fila import trava


@pytest.fixture
def corte(tmp_path):
    destino = tmp_path / "Ep 01 - x" / "01-um"
    (destino / "trabalho" / "capas").mkdir(parents=True)
    (destino / "imagens-sugeridas").mkdir()
    (destino / "corte.mp4").write_bytes(b"video de antes")
    (destino / "post.md").write_text("texto de antes", "utf-8")
    for nome in ("montagem.json", "enquadramento.json", "pedidos.json", "registro.json", "conferencia.json", "legenda.srt"):
        (destino / "trabalho" / nome).write_text(f"{nome} de antes", "utf-8")
    (destino / "imagens-sugeridas" / "0001-lua.jpg").write_bytes(b"lua")
    aprovados = {"origem": {"modelo": "m"}, "cortes": [{"numero": 1, "inicio": 1.0, "fim": 9.0}, {"numero": 2, "inicio": 20.0, "fim": 29.0}]}
    (destino.parent / "aprovados.json").write_text(json.dumps(aprovados), "utf-8")
    autoria.registrar(destino, *autoria.VIGIADOS, "corte.mp4", base=tmp_path)
    return destino


def _foto(destino):
    """Tudo o que existe na pasta do corte, com o conteúdo, e a data do vídeo."""
    arquivos = {a.relative_to(destino).as_posix(): a.read_bytes() for a in sorted(destino.rglob("*")) if a.is_file()}
    return arquivos, (destino / "corte.mp4").stat().st_mtime_ns


def _estragar(destino):
    """O que um conserto muda: vídeo novo, planos, receita, um arquivo que não existia e uma imagem com outro nome."""
    (destino / "corte.mp4").unlink()
    (destino / "corte.mp4").write_bytes(b"video novo, maior que o outro")
    (destino / "post.md").write_text("texto novo", "utf-8")
    (destino / "trabalho" / "montagem.json").write_text("nova", "utf-8")
    (destino / "trabalho" / "enquadramento.json").write_text("nova", "utf-8")
    (destino / "trabalho" / "legenda.srt").unlink()
    (destino / "trabalho" / "sobra.json").write_text("{}", "utf-8")
    os.replace(destino / "imagens-sugeridas" / "0001-lua.jpg", destino / "imagens-sugeridas" / "0003-lua.jpg")


def test_volta_inteira_e_sem_sobras(corte):
    antes = _foto(corte)
    va.guardar(corte, 1)
    _estragar(corte)
    va.voltar(corte)
    assert _foto(corte) == antes  # a data do vídeo também: é ela que diz que a conferência e o olhar ainda valem
    assert autoria.por_que_nao_refazer(corte, 1) is None


def test_volta_so_a_entrada_deste_corte_no_aprovados(corte):
    va.guardar(corte, 1)
    arquivo = corte.parent / "aprovados.json"
    dados = json.loads(arquivo.read_text("utf-8"))
    dados["cortes"][0]["inicio"], dados["cortes"][1]["inicio"] = 3.0, 21.0
    arquivo.write_text(json.dumps(dados), "utf-8")
    va.voltar(corte)
    assert [c["inicio"] for c in json.loads(arquivo.read_text("utf-8"))["cortes"]] == [1.0, 21.0]


def test_descartar_fica_com_a_nova(corte):
    va.guardar(corte, 1)
    _estragar(corte)
    novo = _foto(corte)[0]["corte.mp4"]
    va.descartar(corte)
    assert (corte / "corte.mp4").read_bytes() == novo and not list((corte / "trabalho").glob("antes-do-conserto*"))
    assert va.recuperar(corte.parent) == []


def test_queda_no_meio_do_conserto_volta_na_proxima_vez(corte):
    antes = _foto(corte)[0]
    va.guardar(corte, 1)
    _estragar(corte)
    (corte / "corte.mp4").unlink()  # caiu enquanto montava: nem vídeo há
    assert va.recuperar(corte.parent) == ["01-um"]
    depois = _foto(corte)[0]
    # a conferência sai: o conserto que a queda interrompeu é tentado de novo
    assert antes.pop("trabalho/conferencia.json") and depois == antes


def test_queda_no_meio_da_volta_termina_depois(corte, monkeypatch):
    antes = _foto(corte)
    va.guardar(corte, 1)
    _estragar(corte)
    copiar, vezes = va._copiar, []

    def cair(origem, destino):
        vezes.append(1)
        if len(vezes) == 3:
            raise KeyboardInterrupt
        copiar(origem, destino)

    monkeypatch.setattr(va, "_copiar", cair)
    with pytest.raises(KeyboardInterrupt):
        va.voltar(corte)
    monkeypatch.setattr(va, "_copiar", copiar)
    va.voltar(corte)
    assert _foto(corte) == antes


def test_queda_enquanto_guardava_ou_apagava_nao_estraga_o_corte(corte):
    """Uma cópia pela metade nunca é usada: ela só ganha o nome certo quando está completa, e perde antes de sair."""
    antes = _foto(corte)[0]
    for resto in ("antes-do-conserto.tmp", "antes-do-conserto.apagar"):
        (corte / "trabalho" / resto).mkdir()
        (corte / "trabalho" / resto / "post.md").write_text("pela metade", "utf-8")
    assert va.recuperar(corte.parent) == [] and _foto(corte)[0] == antes


def test_video_aberto_num_player_nao_mistura_as_duas_versoes(corte, monkeypatch):
    va.guardar(corte, 1)
    _estragar(corte)
    novo = {n: b for n, b in _foto(corte)[0].items() if "antes-do-conserto" not in n}

    def aberto(origem, destino):
        raise PermissionError(32, "em uso")

    monkeypatch.setattr(va, "_trocar_video", aberto)
    with pytest.raises(PermissionError):
        va.voltar(corte)
    agora = {n: b for n, b in _foto(corte)[0].items() if "antes-do-conserto" not in n}
    assert agora == novo  # ficou a nova, inteira; a de antes continua guardada
    monkeypatch.undo()
    assert va.recuperar(corte.parent) == ["01-um"] and (corte / "post.md").read_text("utf-8") == "texto de antes"


def test_o_painel_nao_desfaz_o_conserto_que_esta_rodando(corte, tmp_path):
    va.guardar(corte, 1)
    _estragar(corte)
    with trava(corte.parent / ".fazer.trava"):
        assert va.recuperar_todos(tmp_path) == []
    assert (corte / "post.md").read_text("utf-8") == "texto novo"
    assert va.recuperar_todos(tmp_path) == ["Ep 01 - x/01-um"]
    assert (corte / "post.md").read_text("utf-8") == "texto de antes"


def test_copia_que_nao_deu_para_apagar_nao_volta_depois(corte, monkeypatch):
    va.guardar(corte, 1)
    _estragar(corte)

    def preso(origem, destino):
        raise PermissionError(32, "em uso")

    monkeypatch.setattr(va.os, "replace", preso)
    va.descartar(corte)
    monkeypatch.undo()
    assert va.recuperar(corte.parent) == [] and (corte / "post.md").read_text("utf-8") == "texto novo"


def test_guardar_de_novo_troca_a_copia_velha(corte):
    va.guardar(corte, 1)
    (corte / "post.md").write_text("segunda", "utf-8")
    va.guardar(corte, 1)
    (corte / "post.md").write_text("terceira", "utf-8")
    va.voltar(corte)
    assert (corte / "post.md").read_text("utf-8") == "segunda"
