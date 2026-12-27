"""A escolha dos trechos com um pedido da pessoa: sobre um assunto (`--sobre`) ou além dos que já existem (`--mais`).

Sem nenhum dos dois, é a escolha de sempre do `julgamento`. Com eles, o que o motor propôs passa por mais uma peneira
antes de virar corte.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from esteira import assunto, julgamento
from esteira.julgamento import SOBREPOSICAO_MAXIMA, Escolhidos
from esteira.modelos import Corte, Palavra

LIMITE_SEM_CONTA = 10  # quantos cortes, no máximo, quando a pessoa pede um assunto e não diz quantos


@dataclass(frozen=True)
class Pedido:
    minimo: float
    maximo: float
    quantos: int | None = None
    sobre: str = ""
    feitos: tuple[Corte, ...] = ()  # os cortes que o episódio já tem

    @property
    def comum(self) -> bool:
        return not self.sobre and not self.feitos


def _por_que_nao(pedido: Pedido, corte: dict, proposta: dict, palavras: list[Palavra]) -> str:
    trecho = (corte["inicio"], corte["fim"])
    repetido = next((c for c in pedido.feitos if julgamento._comum(trecho, (c.inicio, c.fim)) > SOBREPOSICAO_MAXIMA), None)
    if repetido:
        return f"repete um trecho do corte {repetido.numero} ({repetido.titulo})"
    return assunto.fora_do_assunto(proposta, palavras, *trecho) if pedido.sobre else ""


def _peneirar(escolhidos: Escolhidos, motivo_de: Callable[[dict, dict], str], quantos: int, primeiro: int) -> Escolhidos:
    """Só os que passam, numerados a partir de `primeiro`; os outros vão para os descartados, com o motivo."""
    cortes, candidatos, descartados = [], [], []
    for corte, proposta in zip(escolhidos.cortes, escolhidos.candidatos):
        motivo = motivo_de(corte, proposta)
        if not motivo and len(cortes) >= quantos:
            motivo = f"passou dos {quantos} cortes pedidos"
        if motivo:
            descartados.append({**{k: corte[k] for k in ("titulo", "inicio", "fim")}, "motivo": motivo})
            continue
        cortes.append({**corte, "numero": primeiro + len(cortes)})
        candidatos.append(proposta)
    return replace(escolhidos, cortes=cortes, candidatos=candidatos, descartados=descartados + escolhidos.descartados)


def montar(dados: dict, palavras: list[Palavra], pedido: Pedido, primeiro: int = 1) -> tuple[Escolhidos, list[str]]:
    """Os cortes no formato do aprovados.json e o que impediu cada um dos outros de entrar."""
    if pedido.comum:
        return julgamento.montar_cortes(dados, palavras, pedido.minimo, pedido.maximo, pedido.quantos)
    escolhidos, problemas = julgamento.montar_cortes(dados, palavras, pedido.minimo, pedido.maximo)
    peneirados = _peneirar(escolhidos, lambda corte, proposta: _por_que_nao(pedido, corte, proposta, palavras),
                           pedido.quantos or LIMITE_SEM_CONTA, primeiro)
    return peneirados, problemas


def nada_novo(dados: dict, pedido: Pedido) -> bool:
    """O motor respondeu que não há trecho para este pedido: é uma resposta válida, não um erro."""
    return assunto.nada_achado(dados) if pedido.sobre else bool(pedido.feitos) and dados.get("cortes") == []


def conferir(dados: dict, palavras: list[Palavra], pedido: Pedido) -> list[str]:
    if pedido.sobre and (problemas := assunto.problemas(dados)):
        return problemas
    if nada_novo(dados, pedido):
        return []
    problemas = julgamento.conferir_cortes(
        dados, palavras, pedido.minimo, pedido.maximo, pedido.quantos if pedido.comum else None)
    if problemas or pedido.comum:
        return problemas
    escolhidos, _ = montar(dados, palavras, pedido)
    if escolhidos.cortes:
        return []
    return [f"{d['titulo']}: {d['motivo']}" for d in escolhidos.descartados[:5]]
