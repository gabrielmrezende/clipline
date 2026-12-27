"""A legenda em outro idioma, pedida no painel: um .srt para subir na rede e, se a pessoa marcar, um segundo vídeo com
a tradução na tela. O corte.mp4 nunca muda (ver esteira/traduzir.py)."""

import re
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from esteira import fala, idiomas, motor, traduzir
from esteira.agente import ErroAgente
from esteira.cortar import CORTE_MP4, TRABALHO, ler_aprovados, pasta_do_corte
from esteira.fazer import IDADE_DA_TRAVA, TRAVA
from esteira.midia import ErroMidia
from esteira.modelos import Corte
from esteira.painel.fila import PedidoAtivo
from esteira.painel.leitura import NaoEncontrado, motivo_curto, resolver_episodio
from esteira.painel.rotas import _pasta_do_corte
from esteira.painel.rotas_fazer import Clique
from esteira.painel.rotas_pacote import nome_do_pacote
from esteira.painel.troca_musica import Resultado
from esteira.publicar.fila import travada
from esteira.receita import NOME_ARQUIVO

roteador = APIRouter(prefix="/api")

TIPO = "traduzir"
SEM_AGENTE = "Para traduzir, instale o Claude Code ou o Codex neste computador e entre na sua conta."
SEM_CORTE = "Nenhum corte deste episódio tem vídeo para traduzir."
ERROS = (traduzir.ErroTraducao, ErroAgente, ErroMidia, OSError, ValueError, KeyError, TypeError)


def _video_em(destino: Path, idioma: str) -> Path:
    return destino / CORTE_MP4.replace(".mp4", f".{idioma}.mp4")


def _legenda_em(destino: Path, idioma: str) -> Path:
    return destino / traduzir.PASTA / f"{idioma}.srt"


def _da_para_traduzir(destino: Path) -> bool:
    return (destino / CORTE_MP4).is_file() and (destino / TRABALHO / NOME_ARQUIVO).is_file()


def _prontas(destino: Path, de: str) -> list[dict]:
    """O que já foi traduzido neste corte. `antiga`: o corte mudou depois."""
    receita, video = destino / TRABALHO / NOME_ARQUIVO, destino / CORTE_MP4
    mudou = receita.stat().st_mtime if receita.is_file() else 0.0
    achadas = []
    for idioma in idiomas.NOMES:
        srt, traduzido = _legenda_em(destino, idioma), _video_em(destino, idioma)
        if idioma == de or not srt.is_file():
            continue
        tem_video = traduzido.is_file()
        antiga = srt.stat().st_mtime < mudou or (
            tem_video and video.is_file() and traduzido.stat().st_mtime < max(mudou, video.stat().st_mtime))
        achadas.append({"idioma": idioma, "video": tem_video, "antiga": antiga})
    return achadas


def _situacao(pasta: Path, cortes: list[Corte]) -> dict:
    de = fala.do_episodio(pasta)
    return {
        "de": de, "idiomas": [i for i in idiomas.NOMES if i != de],
        "cortes": [{"numero": c.numero, "titulo": c.titulo, "prontas": _prontas(pasta_do_corte(pasta, c), de)}
                   for c in cortes if _da_para_traduzir(pasta_do_corte(pasta, c))],
    }


def _cortes(pasta: Path) -> list[Corte]:
    try:
        return ler_aprovados(pasta) if (pasta / "aprovados.json").is_file() else []
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise HTTPException(422, f"Não consegui ler o episódio: {erro}") from erro


@roteador.get("/episodios/{ep}/traducoes")
def traducoes(ep: str, requisicao: Request) -> dict:
    """Os idiomas que dá para pedir e o que já está traduzido em cada corte com vídeo."""
    pasta = resolver_episodio(requisicao.app.state.cortes, ep)
    return _situacao(pasta, _cortes(pasta))


@roteador.get("/episodios/{ep}/cortes/{n}/traducoes")
def traducoes_do_corte(ep: str, n: int, requisicao: Request) -> dict:
    pasta, _ = _pasta_do_corte(requisicao, ep, n)
    return _situacao(pasta, [c for c in _cortes(pasta) if c.numero == n])


class PedidoTraduzir(Clique):
    para: str
    video: bool = False  # também um segundo vídeo, com a tradução na tela


@roteador.post("/episodios/{ep}/traduzir", status_code=202)
def traduzir_episodio(ep: str, corpo: PedidoTraduzir, requisicao: Request):
    pasta = resolver_episodio(requisicao.app.state.cortes, ep)
    return _na_fila(requisicao.app.state, pasta, _cortes(pasta), corpo)


@roteador.post("/episodios/{ep}/cortes/{n}/traduzir", status_code=202)
def traduzir_corte(ep: str, n: int, corpo: PedidoTraduzir, requisicao: Request):
    pasta, _ = _pasta_do_corte(requisicao, ep, n)
    return _na_fila(requisicao.app.state, pasta, [c for c in _cortes(pasta) if c.numero == n], corpo)


def _na_fila(estado, pasta: Path, cortes: list[Corte], corpo: PedidoTraduzir):
    if corpo.para not in idiomas.NOMES:
        raise HTTPException(422, "Escolha um idioma da lista.")
    if corpo.para == fala.do_episodio(pasta):
        raise HTTPException(422, "O episódio já está neste idioma.")
    if travada(pasta / TRAVA, IDADE_DA_TRAVA):
        raise HTTPException(409, "Este episódio já está sendo feito.")
    numeros = [c.numero for c in cortes if _da_para_traduzir(pasta_do_corte(pasta, c))]
    if not numeros:
        raise HTTPException(409, SEM_CORTE)
    try:
        escolhido = estado.escolher_motor()
    except ErroAgente as erro:
        raise HTTPException(422, SEM_AGENTE) from erro

    def executar(progresso: Callable[[str], None]) -> Resultado:
        return _traduzir(pasta, numeros, corpo.para, corpo.video, escolhido, progresso)

    try:
        return estado.fila.pedir_tarefa(TIPO, pasta, numeros, executar).como_dict()
    except PedidoAtivo:
        return JSONResponse({"detail": "Já há uma tradução em andamento. Espere terminar."}, status_code=409)


def _porque(erro: Exception) -> str:
    """O que o agente ou a tradução disse já é uma frase para a pessoa; o do ffmpeg, não."""
    if isinstance(erro, (ErroAgente, traduzir.ErroTraducao)):
        return str(erro).strip().split("\n")[0][:300]
    return motivo_curto(erro)


def _traduzir(
    pasta: Path, numeros: list[int], para: str, com_video: bool, escolhido: motor.Motor, progresso: Callable[[str], None],
) -> Resultado:
    """Um corte de cada vez: o que não der certo num deles não perde a tradução dos outros."""
    avisos, falhas = [], []
    for posicao, n in enumerate(numeros, 1):
        progresso(f"Traduzindo o corte {posicao} de {len(numeros)}…")
        try:
            feito = traduzir.traduzir(pasta, para, escolhido, {n}, com_video, progresso)
        except ERROS as erro:
            falhas.append(f"corte {n}: não deu para traduzir ({_porque(erro)})")
            continue
        avisos += feito.avisos
        if feito.estado != "pronto":
            falhas.append(f"corte {n}: não deu para traduzir ({feito.mensagem})")
    if len(falhas) == len(numeros):
        return Resultado("erro", "\n".join(falhas), avisos, None)
    certos = len(numeros) - len(falhas)
    return Resultado("pronto", f"{certos} de {len(numeros)} traduzidos", [*falhas, *avisos], None)


# --- baixar -----------------------------------------------------------------------------------------------------


def _baixar(requisicao: Request, ep: str, n: int, idioma: str, achar: Callable[[Path, str], Path], tipo: str) -> FileResponse:
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    if not re.fullmatch(r"[a-z]{2,3}", idioma):
        raise NaoEncontrado("tradução não encontrada")
    if requisicao.app.state.fila.ativo(pasta.name, n, TIPO):
        raise HTTPException(409, "Esta tradução está sendo feita. Espere terminar para baixar.")
    arquivo = achar(pasta / bloco.pasta, idioma)
    if not arquivo.is_file():
        raise NaoEncontrado("tradução não encontrada")
    return FileResponse(arquivo, media_type=tipo, filename=f"{nome_do_pacote(n, bloco.titulo)}.{idioma}{arquivo.suffix}",
                        headers={"Cache-Control": "no-cache"})


@roteador.get("/episodios/{ep}/cortes/{n}/traducoes/{idioma}.srt")
def baixar_legenda(ep: str, n: int, idioma: str, requisicao: Request) -> FileResponse:
    return _baixar(requisicao, ep, n, idioma, _legenda_em, "application/x-subrip")


@roteador.get("/episodios/{ep}/cortes/{n}/traducoes/{idioma}.mp4")
def baixar_video(ep: str, n: int, idioma: str, requisicao: Request) -> FileResponse:
    return _baixar(requisicao, ep, n, idioma, _video_em, "video/mp4")
