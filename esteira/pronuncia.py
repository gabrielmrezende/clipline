"""Como um texto soa: diz se duas grafias podem ser a mesma fala.

A transcrição erra pelo ouvido, não pela letra: "salle" e "sale" soam iguais em francês, "like" e "lack" quase iguais
em inglês. Aqui cada idioma troca a escrita por letras que representam sons (`sons`), e a comparação perdoa a troca
entre sons vizinhos, como "b" e "p" (`parecido`). É uma aproximação para comparar, não uma transcrição fonética.

Idioma sem regra usa as gerais. Escrita que não mostra o som (chinês, japonês) só é igual a si mesma.
"""

import re
import unicodedata
from functools import lru_cache

# x: "ch", "sh" e "j"; y: a semivogal; h: som de garganta ("j" espanhol, "ch" alemão). O "h" mudo sai antes.
VOGAIS = "aeiou"
VIZINHOS = ("pb", "td", "kg", "fv", "szx", "mn", "lr", "xh", "hf", "uw", "iy", "gh", "ei", "ou", "ae", "ao")
CUSTO_VIZINHO, CUSTO_VOGAL, CUSTO_FRACO = 0.35, 0.5, 0.5
FRACOS = "yuh"  # sons que entram e somem na fala corrida
# Na frente da palavra, viram o sentido dela, e o som quase não muda: "possível" e "impossível".
PREFIXOS_QUE_NEGAM = ("in", "im", "i", "ir", "il", "des", "dis", "un", "um", "anti", "non", "a", "de")

_Regras = tuple[tuple[str, str], ...]

_GERAIS: _Regras = (
    (r"ph", "f"), (r"ck", "k"), (r"qu(?=[ei])", "k"), (r"q", "k"), (r"c(?=[eiy])", "s"), (r"c", "k"), (r"w", "u"),
    (r"y", "i"), (r"j", "x"), (r"h", ""),
)
_REGRAS: dict[str, _Regras] = {
    "pt": (
        (r"ch", "x"), (r"lh", "ly"), (r"nh", "ny"), (r"ph", "f"), (r"ss|ç", "s"), (r"sc(?=[ei])", "s"),
        (r"(?<=[aeiou])s(?=[aeiou])", "z"), (r"rr", "h"), (r"h(?![aeiou])|\bh", ""), (r"ck", "k"), (r"c(?=[eiy])", "s"),
        (r"c", "k"), (r"qu(?=[ei])", "k"), (r"gu(?=[ei])", "g"), (r"q", "k"), (r"g(?=[ei])", "x"), (r"j", "x"),
        (r"w", "u"), (r"y", "i"), (r"l(?![aeiouy])", "u"), (r"m\b", "n"), (r"e\b", "i"), (r"o\b", "u"),
    ),
    "es": (
        (r"ch", "x"), (r"ph", "f"), (r"(?<![csp])h", ""), (r"ll", "y"), (r"v", "b"), (r"z", "s"), (r"c(?=[ei])", "s"),
        (r"qu(?=[ei])", "k"), (r"gu(?=[ei])", "g"), (r"g(?=[ei])|j", "h"), (r"c|q", "k"), (r"y\b", "i"), (r"w", "u"),
        (r"x", "ks"), (r"rr", "r"),
    ),
    "en": (
        (r"\bkn", "n"), (r"\bwr", "r"), (r"\bwh", "u"), (r"ph", "f"), (r"igh", "ai"), (r"augh|ough", "o"),
        (r"[ts]ion", "xn"), (r"tch|ch|sh", "x"), (r"th", "t"), (r"dge?|j", "x"), (r"ck", "k"), (r"c(?=[eiy])", "s"),
        (r"c", "k"), (r"qu", "ku"), (r"x", "ks"),
        (r"ai|ay|ei|ey", "ei"), (r"a([^aeiou])e(s?)\b", r"ei\1\2"), (r"i([^aeiou])e(s?)\b", r"ai\1\2"),
        (r"o([^aeiou])e(s?)\b", r"ou\1\2"), (r"u([^aeiou])e(s?)\b", r"iu\1\2"), (r"ee|ea|ie", "i"), (r"oo", "u"),
        (r"ou|ow", "au"),
        (r"au|aw", "o"), (r"(?<=[^aeiou])y\b", "i"), (r"(?<=[^aeiou])e\b", ""), (r"w", "u"), (r"h(?![aeiou])", ""),
    ),
    "fr": (
        (r"(?<=[a-z]{2})es?\b|(?<=[a-z]{2})(?<!m)ent\b|(?<=[a-z]{2})[tdspxz]+\b", ""),  # o fim mudo
        (r"eau|au", "o"), (r"ou", "u"), (r"oi", "ua"), (r"ai|ei", "e"), (r"ch", "x"), (r"ph", "f"), (r"gn", "ny"),
        (r"h", ""),
        (r"ç", "s"), (r"c(?=[eiy])", "s"), (r"qu", "k"), (r"gu(?=[ei])", "g"), (r"g(?=[ei])|j", "x"), (r"c|q", "k"),
        (r"(?<=[aeiou])s(?=[aeiou])", "z"), (r"e(?=[nm](?![aeiou]))", "a"), (r"y", "i"), (r"w", "u"),
    ),
    "it": (
        (r"sc(?=[ei])", "x"), (r"ch", "k"), (r"gh", "g"), (r"gli", "li"), (r"gn", "ny"), (r"[cg](?=[ei])", "x"),
        (r"c|q", "k"), (r"z", "s"), (r"h", ""), (r"j|y", "i"), (r"w", "u"),
    ),
    "de": (
        (r"sch", "x"), (r"ch", "h"), (r"ck", "k"), (r"ph", "f"), (r"qu", "kf"), (r"ß", "s"), (r"v", "f"), (r"w", "v"),
        (r"tz|z", "s"), (r"eu|äu", "oi"), (r"ei|ey|ay", "ai"), (r"ie", "i"), (r"th", "t"), (r"(?<=[aeiouäöü])h", ""),
        (r"ä", "e"), (r"b\b", "p"), (r"d\b", "t"), (r"g\b", "k"), (r"c", "k"), (r"j", "y"),
    ),
}


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _nasais(texto: str) -> str:
    """O "ã" soa como "an": sem isto, "pão" e "pau" ficariam iguais."""
    return re.sub(r"[ãõ]", lambda m: {"ã": "an", "õ": "on"}[m.group()], texto)


@lru_cache(maxsize=4096)
def sons(texto: str, idioma: str = "") -> str:
    """O texto sem espaços, em letras que representam sons."""
    texto = unicodedata.normalize("NFC", texto.casefold())
    if idioma == "it":
        texto = re.sub(r"\b([cg])['’](?=[eèiì])", r"\1", texto)  # "c'è" é "cè", com som de "tch"
    texto = re.sub(r"['’‘ʼ`-]", " " if idioma in ("fr", "it") else "", texto)
    if idioma == "pt":
        texto = _nasais(texto)
    if idioma == "es":
        texto = texto.replace("ñ", "ny")
    guardar = {"pt": "ç", "fr": "ç", "de": "äöüß"}.get(idioma, "")
    texto = "".join(c if c in guardar else _sem_acento(c) for c in texto)
    for procura, troca in _REGRAS.get(idioma, _GERAIS):
        texto = re.sub(procura, troca, texto)
    texto = re.sub(r"[\W_]", "", _sem_acento(texto))
    return re.sub(r"([^\d])\1+", r"\1", texto)


def _custo(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if any(a in par and b in par for par in VIZINHOS):
        return CUSTO_VIZINHO
    return CUSTO_VOGAL if a in VOGAIS and b in VOGAIS else 1.0


def _sobra(letra: str) -> float:
    return CUSTO_FRACO if letra in FRACOS else 1.0


def _distancia(a: str, b: str) -> float:
    linha = [0.0]
    for letra in b:
        linha.append(linha[-1] + _sobra(letra))
    for x in a:
        nova = [linha[0] + _sobra(x)]
        for j, y in enumerate(b, 1):
            nova.append(min(linha[j - 1] + _custo(x, y), linha[j] + _sobra(x), nova[-1] + _sobra(y)))
        linha = nova
    return linha[-1]


def _mostra_o_som(texto: str) -> bool:
    """Falso para ideogramas: neles, dois textos diferentes podem ter o mesmo som, e a escrita não conta."""
    return not any("぀" <= c <= "ヿ" or "㐀" <= c <= "鿿" for c in texto)


def parecido(a: str, b: str, idioma: str = "") -> float:
    """De 0 (nada a ver) a 1 (soa igual)."""
    x, y = sons(a, idioma), sons(b, idioma)
    if not x or not y:
        return 0.0
    if x == y:
        return 1.0
    if not _mostra_o_som(x + y):
        return 0.0
    return max(0.0, 1 - _distancia(x, y) / max(len(x), len(y)))


def nega_com_prefixo(a: str, b: str) -> bool:
    """"possível" e "impossível", "like" e "dislike": quase o mesmo som, sentido contrário."""
    curta, comprida = sorted((_sem_acento(a.casefold()), _sem_acento(b.casefold())), key=len)
    resto = comprida.removesuffix(curta)
    return len(curta) >= 4 and resto != comprida and resto in PREFIXOS_QUE_NEGAM
