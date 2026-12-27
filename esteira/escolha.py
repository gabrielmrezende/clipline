"""A escolha dos trechos sobre um assunto (`--sobre`).

Sem assunto, é a escolha de sempre do `julgamento`. Com ele, o que o motor propôs passa por mais uma peneira antes de
virar corte.
"""

from dataclasses import dataclass, replace

from esteira import assunto, julgamento
from esteira.julgamento import Escolhidos
from esteira.modelos import Palavra

LIMITE_SEM_CONTA = 10  # quantos cortes, no máximo, quando a pessoa pede um assunto e não diz quantos


@dataclass(frozen=True)
class Pedido:
    minimo: float
    maximo: float
    quantos: int | None = None
    sobre: str = ""


def _peneirar(escolhidos: Escolhidos, palavras: list[Palavra], quantos: int) -> Escolhidos:
    """Só os que tratam do assunto, numerados de novo; os outros vão para os descartados, com o motivo."""
    cortes, candidatos, descartados = [], [], []
    for corte, proposta in zip(escolhidos.cortes, escolhidos.candidatos):
        motivo = assunto.fora_do_assunto(proposta, palavras, corte["inicio"], corte["fim"])
        if not motivo and len(cortes) >= quantos:
            motivo = f"passou dos {quantos} cortes pedidos"
        if motivo:
            descartados.append({**{k: corte[k] for k in ("titulo", "inicio", "fim")}, "motivo": motivo})
            continue
        cortes.append({**corte, "numero": 1 + len(cortes)})
        candidatos.append(proposta)
    return replace(escolhidos, cortes=cortes, candidatos=candidatos, descartados=descartados + escolhidos.descartados)


def montar(dados: dict, palavras: list[Palavra], pedido: Pedido) -> tuple[Escolhidos, list[str]]:
    """Os cortes no formato do aprovados.json e o que impediu cada um dos outros de entrar."""
    if not pedido.sobre:
        return julgamento.montar_cortes(dados, palavras, pedido.minimo, pedido.maximo, pedido.quantos)
    escolhidos, problemas = julgamento.montar_cortes(dados, palavras, pedido.minimo, pedido.maximo)
    return _peneirar(escolhidos, palavras, pedido.quantos or LIMITE_SEM_CONTA), problemas


def nada_achado(dados: dict, pedido: Pedido) -> bool:
    """O motor respondeu que o assunto não aparece na conversa: é uma resposta válida, não um erro."""
    return bool(pedido.sobre) and assunto.nada_achado(dados)


def conferir(dados: dict, palavras: list[Palavra], pedido: Pedido) -> list[str]:
    if not pedido.sobre:
        return julgamento.conferir_cortes(dados, palavras, pedido.minimo, pedido.maximo, pedido.quantos)
    if problemas := assunto.problemas(dados):
        return problemas
    if nada_achado(dados, pedido):
        return []
    if problemas := julgamento.conferir_cortes(dados, palavras, pedido.minimo, pedido.maximo):
        return problemas
    escolhidos, _ = montar(dados, palavras, pedido)
    return [] if escolhidos.cortes else [f"{d['titulo']}: {d['motivo']}" for d in escolhidos.descartados[:5]]
