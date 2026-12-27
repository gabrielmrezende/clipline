"""A escolha dos trechos sobre um assunto (`--sobre`) ou além dos que o episódio já tem (`--mais`).

Sem nada disso, é a escolha de sempre do `julgamento`. Com assunto, o que o motor propôs passa por mais uma peneira antes
de virar corte.
"""

from dataclasses import dataclass

from esteira import assunto, julgamento, mais_cortes
from esteira.julgamento import Escolhidos
from esteira.modelos import Palavra

LIMITE_SEM_CONTA = 10  # quantos cortes, no máximo, quando a pessoa pede um assunto e não diz quantos


@dataclass(frozen=True)
class Pedido:
    minimo: float
    maximo: float
    quantos: int | None = None
    sobre: str = ""
    ja: tuple[dict, ...] = ()  # os cortes que o episódio tem


def montar(dados: dict, palavras: list[Palavra], pedido: Pedido) -> tuple[Escolhidos, list[str]]:
    """Os cortes no formato do aprovados.json e o que impediu cada um dos outros de entrar."""
    if not pedido.sobre:
        return julgamento.montar_cortes(dados, palavras, pedido.minimo, pedido.maximo, pedido.quantos, ja=pedido.ja)
    return julgamento.montar_cortes(dados, palavras, pedido.minimo, pedido.maximo, pedido.quantos or LIMITE_SEM_CONTA,
                                    lambda corte, inicio, fim: assunto.fora_do_assunto(corte, palavras, inicio, fim),
                                    pedido.ja)


def nada_achado(dados: dict, pedido: Pedido) -> bool:
    """O motor respondeu que o assunto não aparece na conversa: é uma resposta válida, não um erro."""
    return bool(pedido.sobre) and assunto.nada_achado(dados)


def conferir(dados: dict, palavras: list[Palavra], pedido: Pedido) -> list[str]:
    if pedido.ja and mais_cortes.nada_novo(dados):
        return []
    if not pedido.sobre:
        return julgamento.conferir_cortes(dados, palavras, pedido.minimo, pedido.maximo, pedido.quantos, pedido.ja)
    if problemas := assunto.problemas(dados):
        return problemas
    if nada_achado(dados, pedido):
        return []
    if problemas := julgamento.conferir_cortes(dados, palavras, pedido.minimo, pedido.maximo, ja=pedido.ja):
        return problemas
    escolhidos, _ = montar(dados, palavras, pedido)
    return [] if escolhidos.cortes else [f"{d['titulo']}: {d['motivo']}" for d in escolhidos.descartados[:5]]
