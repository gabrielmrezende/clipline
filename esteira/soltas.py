"""A palavra que pode sair sozinha do meio de uma frase: a muleta solta ("então, eu fui") e a repetida ("muito, muito").

Quem toca na palavra é a pessoa, mas a regra é daqui: sem "quase", "acho", um número ou um nome, quem fala passa a dizer
outra coisa, e com elas só sai a frase inteira. A última palavra da frase também fica: "ele pagou, né?" pergunta, e
"ele pagou" afirma. É uma lista curta de propósito: erra para o lado de não tirar.
"""

from collections.abc import Sequence

from esteira import frases, idiomas
from esteira.modelos import Palavra
from esteira.recomecos import ESPERA, _so_numeros

# Só entre vírgulas ou no começo da frase: "um tipo de pão" e "assim que ele chegou" dizem alguma coisa. Ficam de fora
# as que corrigem ("quer dizer", "I mean", "o sea") e as que põem dúvida ("acho", "sei lá", "maybe").
MULETAS: dict[str, tuple[str, ...]] = {
    "pt": ("né", "então", "bom", "bem", "olha", "olha só", "veja", "veja bem", "enfim", "aí", "tipo", "tipo assim", "assim",
           "cara", "gente", "sabe", "entende", "entendeu", "tá", "certo", "pois é", "é", "ah", "ó"),
    "en": ("so", "well", "like", "you know", "okay", "ok", "right", "look", "listen", "anyway", "oh", "man", "uh", "um"),
    "es": ("bueno", "pues", "entonces", "mira", "oye", "vale", "sabes", "a ver", "este", "hombre", "ah", "eh"),
}
MAIOR = 2  # palavras da muleta mais comprida
SEPARA = (",", ";", ":", ".", "?", "!", "…", "—", "-")
OUTRO_TEMPO = frozenset({"had"})  # "had had" e "had" não dizem o mesmo


def _separa(texto: str) -> bool:
    return texto.rstrip("\"”’')]").endswith(SEPARA)


def _repetida(palavras: Sequence[Palavra], i: int, idioma: str, vozes: Sequence[str | None]) -> bool:
    """A primeira de duas iguais: a que fica diz o mesmo. Com vírgula no meio, só as de ênfase: em "devolve para ele, ele
    joga" são duas pessoas diferentes."""
    uma, outra = (p.texto.casefold().strip(".,;:?!…—-\"“”¿¡") for p in palavras[i:i + 2])
    if not uma or uma != outra or uma in OUTRO_TEMPO or _so_numeros(frases.chaves([uma])):
        return False
    if _separa(palavras[i].texto) and uma not in idiomas.protegidas(idioma):
        return False
    juntas = palavras[i + 1].inicio - palavras[i].fim <= ESPERA
    return juntas and len({v for v in vozes[i:i + 2] if v is not None}) < 2


def _muleta(palavras: Sequence[Palavra], a: int, b: int, primeira: int, idioma: str) -> bool:
    dita = frases.chaves([p.texto for p in palavras[a:b + 1]])
    if dita not in [frases.chaves(m.split()) for m in MULETAS.get(idioma, ())]:
        return False
    if _so_numeros(frases.chaves([palavras[b + 1].texto])):
        return False  # "tipo, dez pessoas" são umas dez pessoas
    return (a == primeira or _separa(palavras[a - 1].texto)) and _separa(palavras[b].texto)


def achar(palavras: Sequence[Palavra], a: int, b: int, idioma: str, vozes: Sequence[str | None] = ()) -> list[tuple[int, int]]:
    """(primeira, última) palavra de cada pedaço da frase de `a` a `b` que pode sair sem ela."""
    achadas, i = [], a
    while i < b:
        ate = next((j for j in range(min(i + MAIOR, b) - 1, i - 1, -1) if _muleta(palavras, i, j, a, idioma)), None)
        if ate is None and _repetida(palavras, i, idioma, vozes):
            ate = i
        if ate is not None:
            achadas.append((i, ate))
        i = (i if ate is None else ate) + 1
    return achadas
