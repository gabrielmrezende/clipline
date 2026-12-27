"""O pacote para postar à mão: o vídeo, a capa e um texto por rede, num zip só."""

import os
import re
import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from esteira import capa
from esteira.painel.rotas import _pasta_do_corte
from esteira.publicar.post import ErroPost, Textos, ler_extras_youtube, ler_post

roteador = APIRouter(prefix="/api")

PROIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')  # o Windows não aceita em nome de arquivo
MAIOR_NOME = 80
NOMES = {"tiktok": "TikTok", "youtube": "YouTube", "instagram": "Instagram"}


def nome_do_pacote(numero: int, titulo: str) -> str:
    limpo = re.sub(r"\s+", " ", PROIBIDOS.sub("", titulo)).strip(" .")[:MAIOR_NOME].rstrip(" .")
    return f"{numero:02d} {limpo}".strip()


def _texto_do_youtube(textos: Textos, tags: tuple[str, ...]) -> str:
    partes = [("Título", textos.youtube_titulo), ("Descrição", textos.youtube_descricao), ("Tags", ", ".join(tags))]
    return "\n\n".join(f"{nome}\n{'-' * len(nome)}\n{texto}" for nome, texto in partes if texto)


def textos_por_rede(pasta_corte: Path, redes: list[str]) -> dict[str, str]:
    """Um arquivo por rede do corte. Sem post.md legível, nenhum."""
    try:
        textos = ler_post(pasta_corte / "post.md")
    except (ErroPost, OSError, UnicodeDecodeError):
        return {}
    try:
        tags = ler_extras_youtube(pasta_corte / "post.md").tags
    except (ErroPost, OSError, ValueError):
        tags = ()
    prontos = {"youtube": _texto_do_youtube(textos, tags), "instagram": textos.instagram, "tiktok": textos.tiktok}
    return {f"{NOMES[r]}.txt": prontos[r].strip() + "\n" for r in redes if prontos.get(r, "").strip()}


def montar_pacote(pasta_corte: Path, nome: str, redes: list[str], destino: Path) -> None:
    video = capa.video_do_corte(pasta_corte)
    if video is None:
        raise FileNotFoundError("o corte ainda não tem vídeo")
    imagem, textos = capa.melhor_imagem(pasta_corte), textos_por_rede(pasta_corte, redes)
    falta = [o_que for o_que, tem in (("a capa, que ainda não foi separada", imagem), ("os textos do post", textos)) if not tem]
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_STORED) as pacote:  # o vídeo já é comprimido
        pacote.write(video, f"{nome}{video.suffix.lower()}")
        if imagem:
            pacote.write(imagem, "Capa.jpg")
        for arquivo, texto in textos.items():
            pacote.writestr(arquivo, texto.replace("\n", "\r\n").encode("utf-8-sig"))  # o Bloco de Notas lê os acentos
        if falta:
            pacote.writestr("Faltou.txt", f"Este pacote saiu sem {' e sem '.join(falta)}.\r\n".encode("utf-8-sig"))


@roteador.get("/episodios/{ep}/cortes/{n}/pacote.zip")
def pacote(ep: str, n: int, requisicao: Request) -> FileResponse:
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    if requisicao.app.state.fila.montando_corte(pasta.name, n):
        raise HTTPException(409, "Este corte está sendo montado. Espere terminar para baixar.")
    nome = nome_do_pacote(n, bloco.titulo)
    descritor, caminho = tempfile.mkstemp(prefix="clipline-pacote-", suffix=".zip")
    os.close(descritor)
    provisorio = Path(caminho)
    try:
        montar_pacote(pasta / bloco.pasta, nome, bloco.redes, provisorio)
    except OSError as erro:
        provisorio.unlink(missing_ok=True)
        status, motivo = (404, str(erro)) if isinstance(erro, FileNotFoundError) else (422, "Não deu para juntar os arquivos.")
        raise HTTPException(status, motivo) from erro
    return FileResponse(provisorio, media_type="application/zip", filename=f"{nome}.zip",
                        background=BackgroundTask(provisorio.unlink, missing_ok=True))
