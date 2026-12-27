"""As rotas do enquadramento de um corte: as cenas, o quadro original de cada uma e a janela que a pessoa arrastou."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from esteira import caminhos, config
from esteira.aparencia import resolver
from esteira.cortar import TRABALHO
from esteira.fazer import IDADE_DA_TRAVA, TRAVA, Dependencias
from esteira.leitura import tamanho_do_video
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.montar import _planos_do_corte
from esteira.painel import troca_quadro
from esteira.painel.fila import PedidoAtivo
from esteira.painel.leitura import NaoEncontrado, motivo_curto
from esteira.painel.rotas import _pasta_do_corte
from esteira.painel.troca_musica import Resultado, resumir_erro
from esteira.planos import ZOOM_MAXIMO_DO_QUADRO, Plano, gravar_planos
from esteira.publicar.fila import Ocupado, trava
from esteira.quadro import CHEIO, INTEIRO, Fonte
from esteira.receita import NOME_ARQUIVO, Receita, ler_receita
from esteira.tela import Tela, do_corte

roteador = APIRouter(prefix="/api/episodios/{ep}/cortes/{n}/cenas")

TIPO = "refazer"
ARQUIVO = "enquadramento.json"
QUADROS = "quadros"  # em trabalho/: o quadro original de cada cena, só para mostrar
LARGURA_DO_QUADRO = 960
ERROS = (ErroMidia, OSError, ValueError, KeyError, TypeError)
MUDOU = "O enquadramento mudou desde que você abriu. Abra a página de novo."
SEM_VIDEO = "O vídeo do episódio não está mais neste computador, e sem ele não dá para reenquadrar."


def _video(pasta: Path) -> Path:
    return Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])


def _versao(trabalho: Path) -> str:
    """Muda quando o enquadramento ou o trecho do corte muda."""
    arquivos = [trabalho / ARQUIVO, trabalho / NOME_ARQUIVO]
    return hashlib.sha1(b"|".join(a.read_bytes() if a.is_file() else b"" for a in arquivos)).hexdigest()[:16]


def _ler(destino: Path) -> tuple[Receita, list[Plano], list[troca_quadro.Cena]]:
    receita = ler_receita(destino / TRABALHO)
    planos = _planos_do_corte(destino, receita)
    return receita, planos, troca_quadro.cenas(receita.faixas, planos)


def _contexto(requisicao: Request, ep: str, n: int) -> tuple[Path, Path]:
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    destino = pasta / bloco.pasta
    if not (destino / TRABALHO / NOME_ARQUIVO).is_file():
        raise NaoEncontrado("corte ainda não preparado")
    return pasta, destino


@roteador.get("")
def cenas(ep: str, n: int, requisicao: Request) -> dict:
    """Cada cena do corte com a janela de agora. `disponivel` falso: o vídeo do episódio saiu do computador."""
    pasta, destino = _contexto(requisicao, ep, n)
    try:
        video = _video(pasta)
        if not video.is_file():
            return {"disponivel": False, "motivo": SEM_VIDEO, "versao": "", "legenda": 0, "forma": 0, "cenas": [],
                    **do_corte(destino).medidas}
        fonte = Fonte(*tamanho_do_video(video), do_corte(destino))
        receita, _, lista = _ler(destino)
        saida = troca_quadro.para_a_tela(lista, fonte)
        legenda = resolver(config.atual(), receita.visual).altura
    except ERROS as erro:
        raise HTTPException(422, f"Não consegui ler o enquadramento deste corte: {motivo_curto(erro)}") from erro
    endereco = f"/api/episodios/{quote(ep)}/cortes/{n}/cenas"
    for cena, dados in zip(lista, saida):
        dados["imagem"] = f"{endereco}/{dados['numero']}.jpg?v={round(cena.instante * 1000)}"
    return {"disponivel": True, "motivo": "", "versao": _versao(destino / TRABALHO), "legenda": round(legenda / fonte.tela.altura, 4),
            "forma": round(fonte.proporcao, 4), "cenas": saida, **fonte.tela.medidas}


@roteador.get("/{numero}.jpg")
def quadro(ep: str, n: int, numero: int, requisicao: Request) -> FileResponse:
    """O quadro inteiro do vídeo original no meio da cena."""
    pasta, destino = _contexto(requisicao, ep, n)
    try:
        video = _video(pasta)
        _, _, lista = _ler(destino)
        if not 1 <= numero <= len(lista):
            raise NaoEncontrado("cena não encontrada")
        guarda = caminhos.garantir_escrita(destino / TRABALHO / QUADROS, base_extra=requisicao.app.state.cortes)
        arquivo = guarda / f"{round(lista[numero - 1].instante * 1000)}.jpg"
        if not arquivo.is_file() or arquivo.stat().st_mtime < video.stat().st_mtime:
            guarda.mkdir(exist_ok=True)
            requisicao.app.state.tirar_quadro(video, lista[numero - 1].instante, arquivo)
    except ERROS as erro:
        raise HTTPException(422, f"Não consegui ler um quadro do vídeo: {motivo_curto(erro)}") from erro
    return FileResponse(arquivo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


def tirar_quadro(video: Path, instante: float, destino: Path) -> None:
    # Um nome por pedido: a tela pede a mesma cena duas vezes ao mesmo tempo, e um apagava o arquivo do outro.
    provisorio = destino.with_name(f"{destino.stem}.{uuid4().hex}.tmp.jpg")
    executar_ffmpeg(["-y", "-ss", f"{instante:.3f}", "-i", str(video), "-frames:v", "1", "-vf",
                     f"scale='min({LARGURA_DO_QUADRO},iw)':-2", "-q:v", "4", str(provisorio)], timeout=60)
    try:
        provisorio.replace(destino)
    except PermissionError:  # no Windows, o outro pedido já gravou e o arquivo está sendo lido
        provisorio.unlink(missing_ok=True)
        if not destino.is_file():
            raise


class NovaJanela(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    zoom: float = Field(ge=troca_quadro.ZOOM[0], le=ZOOM_MAXIMO_DO_QUADRO)  # numa chamada, a cena já nasce mais perto que 2


class NovaCena(BaseModel):
    numero: int
    tela: Literal[CHEIO, INTEIRO, ""] = ""  # vazio: do jeito que está, só com a janela em outro lugar
    janelas: list[NovaJanela] = Field(default_factory=list, max_length=2)


class PedidoDeQuadro(BaseModel):
    confirmado: Literal[True]
    versao: str
    cenas: list[NovaCena] = Field(min_length=1, max_length=200)


@roteador.post("", status_code=202)
def reenquadrar(ep: str, n: int, corpo: PedidoDeQuadro, requisicao: Request):
    """Grava as janelas novas e monta o corte de novo. Se a montagem falha, o enquadramento volta ao que era."""
    pasta, destino = _contexto(requisicao, ep, n)
    estado = requisicao.app.state
    trabalho = destino / TRABALHO
    if corpo.versao != _versao(trabalho):
        return JSONResponse({"detail": MUDOU}, status_code=409)
    mudancas = [troca_quadro.Mudanca(c.numero, c.tela, tuple((j.x, j.y, j.zoom) for j in c.janelas)) for c in corpo.cenas]
    try:
        fonte = Fonte(*tamanho_do_video(_video(pasta)), do_corte(destino))
        _, planos, lista = _ler(destino)
        novos = troca_quadro.aplicar(lista, planos, mudancas, fonte)
    except ERROS as erro:
        raise HTTPException(422, f"Não deu para reenquadrar: {erro}.") from erro
    caminhos.garantir_escrita(trabalho / ARQUIVO, base_extra=estado.cortes)

    def executar(progresso: Callable[[str], None]) -> Resultado:
        try:
            with trava(caminhos.garantir_escrita(pasta / TRAVA, base_extra=estado.cortes), IDADE_DA_TRAVA):
                if corpo.versao != _versao(trabalho):  # outro pedido passou na frente, na fila
                    return Resultado("erro", MUDOU, [], None)
                return _montar_com(estado.deps_refazer(), pasta, n, destino, novos, progresso, fonte.tela)
        except Ocupado:
            return Resultado("erro", "Este episódio está sendo feito agora. Espere terminar.", [], None)

    try:
        return estado.fila.pedir_tarefa(TIPO, pasta, [n], executar).como_dict()
    except PedidoAtivo:
        return JSONResponse({"detail": "Este corte já está sendo montado. Espere terminar."}, status_code=409)


def _montar_com(deps: Dependencias, pasta: Path, n: int, destino: Path, planos: list[Plano], progresso, tela: Tela) -> Resultado:
    arquivo = destino / TRABALHO / ARQUIVO
    antes = arquivo.read_bytes() if arquivo.is_file() else None
    progresso("Montando com o novo enquadramento")
    resultado = "erro: a montagem não terminou"
    try:
        gravar_planos(destino / TRABALHO, planos, tela)
        resultado = deps.remontar(pasta, n)
    except ERROS as erro:
        resultado = f"erro: {erro}"
    finally:
        if resultado.startswith("erro"):
            if antes is None:
                arquivo.unlink(missing_ok=True)
            else:
                caminhos.gravar_atomico(arquivo, antes.decode("utf-8"), newline="")
    if resultado.startswith("erro"):
        return Resultado("erro", resumir_erro(resultado), [], None)
    return Resultado("pronto", f"Corte {n} reenquadrado", _depois_de_montar(deps, pasta, n, destino, progresso), None)


def _depois_de_montar(deps: Dependencias, pasta: Path, n: int, destino: Path, progresso) -> list[str]:
    """A conferência e as capas do vídeo novo. Uma que falha vira aviso: o corte já está pronto."""
    avisos = []
    if deps.conferir is not None:
        progresso("Conferindo o corte")
        try:
            avisos += deps.conferir(pasta, n).avisos
        except (*ERROS, RuntimeError) as erro:
            avisos.append(f"não deu para conferir: {erro}")
    if deps.capas is not None:
        progresso("Separando os quadros da capa")
        try:
            deps.capas(destino)
        except (*ERROS, RuntimeError, ImportError) as erro:
            avisos.append(f"não separei quadros para a capa: {motivo_curto(erro)}")
    return avisos
