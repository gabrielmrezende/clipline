"""Os motivos que a tela de programar traduz para palavras simples (painel-web/src/motivos.ts).

A lista de exemplos é a mesma do teste da tela. Se um motivo daqui mudar, este teste lembra de mudar a tradução."""

import json
from pathlib import Path

import pytest

from esteira.midia import Midia
from esteira.publicar import agendar, programar
from esteira.publicar.agendar import ErroAgendar, confirmar, preparar_pedido
from esteira.publicar.fila import Item, gravar_fila
from esteira.publicar.post import ExtrasYouTube, Textos, conferir_extras_youtube, conferir_textos, faltando_aviso_ia
from tests import test_publicar_agendar as um_corte
from tests.test_publicar_agendar import AGORA, TODAS

episodio, _sem_restricao = um_corte.episodio, um_corte._sem_restricao  # os mesmos preparos
EXEMPLOS = json.loads((Path(__file__).parent / "dados_motivos.json").read_text("utf-8"))


def _problemas(pasta, data="2026-11-08 18:00", numero=1):
    with pytest.raises(ErroAgendar) as erro:
        preparar_pedido(pasta, numero, data, TODAS, AGORA)
    return str(erro.value).splitlines()


def test_motivos_do_video_e_da_data(episodio):
    pasta, corte, midia = episodio
    assert _problemas(pasta, numero=7) == ["corte 7 não está no aprovados.json"]
    assert _problemas(pasta, "2026-11-01 18:00") == ["data no passado"]
    assert _problemas(pasta, "amanhã") == ["data inválida: use AAAA-MM-DD HH:MM"]
    (corte / "video-final" / "Corte 1.mp4").write_bytes(b"OUTRO VIDEO")  # outro arquivo: as medidas são lidas de novo
    midia["valor"] = Midia(200, 1920, 1080, True)
    vistos = _problemas(pasta)
    assert vistos == ["vídeo 1920x1080, esperado 1080x1920", "youtube: vídeo com 3:20; o Shorts aceita até 3:00"]
    (corte / "video-final" / "outro.mp4").write_bytes(b"V")
    vistos += _problemas(pasta)
    for video in (corte / "video-final").iterdir():
        video.unlink()
    vistos += _problemas(pasta)
    (corte / "post.md").write_text("## YouTube\nnada\n", "utf-8")
    vistos += [p for p in _problemas(pasta) if p.startswith("post.md")]
    assert set(vistos) <= set(EXEMPLOS) | {"post.md sem a seção ## TikTok"}


def test_motivos_do_texto(tmp_path):
    vazio = Textos("", "x" * 5001 + "<", "", "")
    longo = Textos("t" * 101, "", "#a " * 31, "y" * 2201)
    vistos = [p for t in (vazio, longo) for p in conferir_textos(t, "Música: X", set(TODAS))]
    vistos += faltando_aviso_ia(vazio, set(TODAS))
    for extras in (ExtrasYouTube(("a" * 501, "<"), "PL 1", tmp_path.parent / "x.jpg"),
                   ExtrasYouTube((), "", (tmp_path / "capa.gif").resolve()),
                   ExtrasYouTube((), "", (tmp_path / "capa.jpg").resolve())):
        vistos += conferir_extras_youtube(extras, tmp_path)
    assert len(vistos) > 15
    sem_rede = {e.split(": ", 1)[-1] for e in EXEMPLOS}
    assert [v for v in vistos if v.split(": ", 1)[-1] not in sem_rede] == []


def test_motivos_da_fila_e_do_lote(episodio):
    pasta, _, _ = episodio
    gravar_fila(pasta, [Item(1, "tiktok", "2026-11-08T18:00:00-03:00")])
    assert _problemas(pasta) == ["tiktok: corte 1 já agendado (agendado)"]
    assert programar.MUDOU in EXEMPLOS and programar.SEM_CONTA.format(rede="youtube") in EXEMPLOS
    assert agendar.VIDEO_FINAL_DESATUALIZADO in EXEMPLOS
    escolha = programar.Escolha(1, "2026-11-08 18:00", ())
    assert programar.conferir(pasta, escolha, TODAS, {}, AGORA).problemas == ["nenhuma rede escolhida"]
    assert "nenhuma rede escolhida" in EXEMPLOS
