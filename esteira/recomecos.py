"""Recomeços: a pessoa começa a frase, para e começa de novo ("eu acho que, eu acho que o governo errou").

A primeira tentativa pode sair sem mudar o que foi dito, porque a segunda repete as mesmas palavras. É a única parte de
frase que pode ser tirada, e quem decide isso é a regra daqui, nunca o agente: ele só aponta onde olhar.
"""

import json
from collections.abc import Sequence
from pathlib import Path

from esteira import caminhos, frases, sentido
from esteira.modelos import Palavra

MAXIMO = 12  # palavras: uma tentativa mais longa do que isto já disse alguma coisa
REPETIDAS = 2  # palavras iguais seguidas, no mínimo, na primeira e na segunda vez
ESPERA = 1.5  # segundos entre as duas: depois disso, repetir costuma ser ênfase
RESTO = 3  # letras: a última palavra antes de parar ("eu fui no... eu fui na feira") só sai se for curta assim
CAMPO = "recomecos"
ARQUIVO = "recomecos.json"  # o que o agente apontou e ainda não foi conferido

TAREFA = """

Recomeços: em "recomecos", liste onde quem fala começa uma frase, para e começa a mesma frase de novo, com as mesmas
palavras ("eu acho que, eu acho que o governo errou"). Copie em "fala" só a primeira tentativa, a que pode sair, e em "em" o
segundo do vídeo em que ela começa. Repetição de propósito, lista e correção de número não são recomeço. A esteira confere
cada um e ignora o que não for. Sem nenhum, responda []."""
RESPOSTA = """
A resposta leva também, no nível de cima, "recomecos": [{"fala": "eu acho que", "em": 12.4}]."""

# Números repetidos no começo costumam ser contas e datas ("dois mil e dois mil e um"), não recomeço.
_NUMEROS = frozenset(frases.chaves(
    "um uma dois duas três quatro cinco seis sete oito nove dez onze doze treze quatorze catorze quinze dezesseis dezessete "
    "dezoito dezenove vinte trinta quarenta cinquenta sessenta setenta oitenta noventa cem cento duzentos trezentos "
    "quatrocentos quinhentos seiscentos setecentos oitocentos novecentos mil milhão milhões bilhão bilhões e de por "
    "one two three four five six seven eight nine ten eleven twelve twenty thirty forty fifty hundred thousand million and of "
    "uno dos tres cuatro siete ocho nueve diez veinte treinta cuarenta cincuenta cien ciento mil millón millones y".split()))


def _iguais(a: Sequence[str], b: Sequence[str]) -> int:
    total = 0
    for x, y in zip(a, b):
        if x != y or not x:
            break
        total += 1
    return total


def _so_numeros(chaves: Sequence[str]) -> bool:
    return all(c in _NUMEROS or c.isdigit() for c in chaves)


def por_que_nao(palavras: Sequence[Palavra], a: int, b: int, idioma: str, vozes: Sequence[str | None] = ()) -> str:
    """Por que as palavras de `a` a `b` não são um recomeço; vazio quando são. `vozes`: quem fala cada palavra."""
    fica = next((j for i, j in frases.dividir(palavras) if i <= b + 1 <= j), b)
    primeira = frases.chaves([p.texto for p in palavras[a:b + 1]])
    segunda = frases.chaves([p.texto for p in palavras[b + 1:fica + 1]])
    parou = palavras[b].texto
    iguais, resto = _iguais(primeira, segunda), None
    if len(primeira) > MAXIMO or iguais < REPETIDAS:
        return "as palavras não se repetem logo em seguida"
    if iguais < len(primeira):
        resto = primeira[iguais:]
        cortada = parou.endswith(("-", "—")) or (frases.interrompida(parou) and len(resto[0]) <= RESTO)
        if len(resto) > 1 or not cortada:
            return "a segunda vez não repete tudo o que a primeira disse"
    if frases.fecha_frase(parou) and not frases.interrompida(parou):
        return "a primeira vez já é uma frase completa"
    if palavras[b + 1].inicio - palavras[b].fim > ESPERA:
        return "a pausa entre as duas vezes é longa demais"
    if len(segunda) < len(primeira) + REPETIDAS:
        return "a segunda vez não vai além da primeira, então pode ser ênfase"
    if _so_numeros(primeira):
        return "são números, e repetir pode ser parte da conta"
    if len({v for v in vozes[a:b + 1 + iguais] if v is not None}) > 1:
        return "são duas pessoas falando"
    if perdidas := sentido.perdidas(" ".join(p.texto for p in palavras[a:b + 1]),
                                    " ".join(p.texto for p in palavras[b + 1:fica + 1]), idioma):
        return f"ela tem “{perdidas[0]}”, que a segunda vez não repete"
    return ""


def propostos(dados: dict) -> list[tuple[str, float]]:
    """O que o agente apontou, só no formato certo: (fala, segundo do vídeo)."""
    itens = dados.get(CAMPO)
    return [(i["fala"], float(i["em"])) for i in (itens if isinstance(itens, list) else [])
            if isinstance(i, dict) and isinstance(i.get("fala"), str) and i["fala"].strip()
            and isinstance(i.get("em"), (int, float)) and not isinstance(i["em"], bool)][:20]


def guardar(trabalho: Path, dados: dict, base: Path) -> None:
    """Deixa os apontados para depois das perguntas: tirar mexe na receita, e as perguntas correm ao mesmo tempo."""
    if achados := propostos(dados):
        arquivo = caminhos.garantir_escrita(Path(trabalho) / ARQUIVO, base_extra=base)
        caminhos.gravar_atomico(arquivo, json.dumps({CAMPO: [{"fala": f, "em": t} for f, t in achados]}, ensure_ascii=False))


def guardados(trabalho: Path) -> list[tuple[str, float]]:
    try:
        return propostos(json.loads((Path(trabalho) / ARQUIVO).read_text("utf-8")))
    except (OSError, ValueError, AttributeError):
        return []


def esquecer(trabalho: Path) -> None:
    (Path(trabalho) / ARQUIVO).unlink(missing_ok=True)


def achar(palavras: Sequence[Palavra], de: int, ate: int, idioma: str, vozes: Sequence[str | None] = ()) -> tuple[int, int] | None:
    """O primeiro recomeço entre as palavras `de` e `ate`; None sem nenhum."""
    for a in range(de, ate):
        for b in range(a + REPETIDAS - 1, min(ate, a + MAXIMO)):
            if not por_que_nao(palavras, a, b, idioma, vozes):
                return a, b
    return None
