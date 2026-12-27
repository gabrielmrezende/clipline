"""Mais cortes de um episódio que já tem os dele (`fazer <pasta> --mais 3`).

Os que existem ficam como estão: os novos entram no fim do aprovados.json, com o número seguinte, e não podem repetir um
trecho. O pedido fica no fazer.json até os cortes novos ficarem prontos, para o mesmo comando rodado de novo continuar o
trabalho em vez de pedir outros.
"""

import json
from collections.abc import Sequence
from pathlib import Path

from esteira import assunto

OPCAO = "mais"  # a chave em "opcoes" do fazer.json
LIMITE = 20
SEM_MAIS = "sem_mais"

TAREFA = f"""

Este episódio já tem cortes. Eles estão em <ja_escolhidos>, com os tempos: não repita nenhum desses trechos, nem a mesma
história contada em outro ponto. Traga só o que se sustenta ao lado deles. Se não há mais trecho bom, responda
"cortes": [] e diga por quê em "{SEM_MAIS}": é melhor do que corte fraco."""

RESPOSTA = f"""
Se não houver mais trecho bom: {{"cortes": [], "{SEM_MAIS}": "por que não há mais"}}."""


def bloco(ja: Sequence[dict]) -> str:
    lista = [{"titulo": assunto.limpar(str(c["titulo"])), "inicio": c["inicio"], "fim": c["fim"]} for c in ja]
    return f"\n\n<ja_escolhidos>\n{json.dumps(lista, ensure_ascii=False, indent=1)}\n</ja_escolhidos>"


def nada_novo(dados: dict) -> str:
    """O motivo que o motor deu para não haver mais cortes; vazio quando ele trouxe algum."""
    motivo = dados.get(SEM_MAIS)
    return assunto.limpar(motivo)[:200] if not dados.get("cortes") and isinstance(motivo, str) else ""


def existentes(pasta: Path) -> list[dict]:
    from esteira.cortar import ler_aprovados

    arquivo = Path(pasta) / "aprovados.json"
    if not arquivo.is_file():
        return []
    ler_aprovados(pasta)  # fora do formato, para aqui e diz o quê
    return json.loads(arquivo.read_text("utf-8"))["cortes"]


def pedido(pasta: Path, quantos: int | None, sobre: str, anterior: dict | None, pronto: str) -> dict | None:
    """O pedido que vale nesta rodada: o que ficou no meio, um novo ou nenhum. `anterior` é o fazer.json de antes dela."""
    guardado = ((anterior or {}).get("opcoes") or {}).get(OPCAO)
    no_meio = isinstance(guardado, dict) and (anterior or {}).get("estado") != pronto
    if no_meio and (quantos is None or guardado.get("escolhido") or (guardado.get("quantos"), guardado.get("sobre")) == (quantos, sobre)):
        return guardado
    if quantos is None:
        return None
    return {"quantos": quantos, "sobre": sobre, "primeiro": proximo_numero(existentes(pasta)), "escolhido": False}


def proximo_numero(cortes: Sequence[dict]) -> int:
    return max((c["numero"] for c in cortes), default=0) + 1


def somar(atual: dict, novos: Sequence[dict]) -> dict:
    """O aprovados.json com os cortes novos no fim. O que já estava nele não muda, nem o que a pessoa escreveu."""
    origem = atual.get("origem")
    if isinstance(origem, dict) and novos:
        faixa = f"{novos[0]['numero']}" if len(novos) == 1 else f"{novos[0]['numero']} a {novos[-1]['numero']}"
        nota = f"{'corte' if len(novos) == 1 else 'cortes'} {faixa} {'pedido' if len(novos) == 1 else 'pedidos'} depois"
        origem = {**origem, "observacao": "; ".join(t for t in (origem.get("observacao"), nota) if t)}
        atual = {**atual, "origem": origem}
    return {**atual, "cortes": [*atual["cortes"], *novos]}
