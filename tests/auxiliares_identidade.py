"""O Wikidata e a Wikipédia de mentira: respostas de verdade, guardadas em tests/dados_imagens/wikidata.json."""

import json
from functools import cache
from pathlib import Path

from esteira.identidade import Identidade, Identificador, Resposta

DADOS = Path(__file__).parent / "dados_imagens"


@cache
def _gravado() -> dict:
    return json.loads((DADOS / "wikidata.json").read_text("utf-8"))


def responder(params: dict, wikipedia: str = "") -> dict:
    """O que o Wikidata (ou a Wikipédia, com `wikipedia` "pt" ou "en") respondeu para este pedido."""
    db = _gravado()
    if params["action"] == "wbgetentities":
        return {"entities": {i: db["entidades"].get(i, {"id": i, "missing": True}) for i in params["ids"].split("|")}}
    if params["action"] == "wbsearchentities":
        return {"search": [{"id": i} for i in db["nomes"].get(params["search"], {}).get(params["language"], [])]}
    if params.get("list") == "search":
        return {"query": {"search": [{"title": t} for t in db["buscas"].get(params["srsearch"], [])]}}
    titulos = db["titulos"][wikipedia or "pt"]
    nomes = [n for n in params["titles"].split("|") if n in titulos]
    return {"query": {
        "redirects": [{"from": n, "to": titulos[n]["titulo"]} for n in nomes if titulos[n]["titulo"] != n],
        "pages": [{"title": titulos[n]["titulo"], "pageprops": titulos[n]["pageprops"]} for n in nomes],
    }}


class ServicosGravados:
    def __init__(self) -> None:
        self.pedidos: list[dict] = []

    def perguntar(self, servico, params: dict, porta: str = "") -> dict:
        self.pedidos.append(params)
        return responder(params, {"https://pt.w": "pt", "https://en.w": "en"}.get(servico.url[:12], ""))


def pessoa(nome: str, contexto: str) -> Resposta:
    return Identificador(ServicosGravados()).pessoa(nome, contexto)


def kjell() -> Identidade:
    return pessoa("Kjell Lindgren", "NASA astronaut").identidade or pessoa("Chell Lindgren", "NASA astronaut").identidade
