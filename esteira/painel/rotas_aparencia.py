"""As rotas da aparência de um corte: como a abertura dele fica em cada estilo, antes de montar de novo.

Aqui nada muda o corte. Quem monta com a aparência escolhida é `POST …/refazer`, com `botoes`."""

from collections.abc import Callable
from typing import Annotated, Literal
from urllib.parse import quote, urlencode

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from esteira import previa_visual
from esteira.aparencia import ESTILOS
from esteira.cortar import TRABALHO, ler_aprovados, pasta_do_corte
from esteira.midia import ErroMidia
from esteira.modelos import Corte
from esteira.painel.leitura import NaoEncontrado
from esteira.painel.rotas import _pasta_do_corte
from esteira.receita import NOME_ARQUIVO

roteador = APIRouter(prefix="/api/episodios/{ep}/cortes/{n}/aparencia")

Pedidos = Annotated[
    list[Literal[*previa_visual.AJUSTES, "com-gancho", "sem-gancho"]], Query(alias="ajuste", max_length=40),
]


def _no_corte(requisicao: Request, ep: str, n: int, fazer: Callable):
    pasta, _ = _pasta_do_corte(requisicao, ep, n)
    corte: Corte = next(c for c in ler_aprovados(pasta) if c.numero == n)
    if not (pasta_do_corte(pasta, corte) / TRABALHO / NOME_ARQUIVO).is_file():
        raise NaoEncontrado("corte ainda não preparado")
    try:
        return fazer(pasta, corte)
    except (ErroMidia, OSError, ValueError, KeyError, TypeError) as erro:
        raise HTTPException(422, f"Não consegui desenhar a aparência deste corte: {erro}") from erro


@roteador.get("")
def opcoes(ep: str, n: int, requisicao: Request, pedidos: Pedidos = ()) -> dict:
    """O estilo em uso e os quatro estilos com os ajustes pedidos, cada um com o endereço da amostra."""
    dados = _no_corte(requisicao, ep, n, lambda pasta, corte: previa_visual.opcoes(
        pasta, corte, pedidos, base=requisicao.app.state.cortes))
    endereco = f"/api/episodios/{quote(ep)}/cortes/{n}/aparencia"
    for estilo in dados["estilos"]:
        busca = urlencode([*(("ajuste", p) for p in pedidos), ("v", estilo.pop("chave"))])
        estilo["imagem"] = f"{endereco}/{estilo['nome']}.jpg?{busca}"
    return dados


@roteador.get("/{estilo}.jpg")
def amostra(ep: str, n: int, estilo: Literal[*ESTILOS], requisicao: Request, pedidos: Pedidos = ()) -> FileResponse:
    """A abertura do corte neste estilo, desenhada pelas funções da montagem. O `v` do endereço muda com o desenho."""
    arquivo = _no_corte(requisicao, ep, n, lambda pasta, corte: previa_visual.desenhar(
        pasta, corte, estilo, pedidos, base=requisicao.app.state.cortes))
    return FileResponse(arquivo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
