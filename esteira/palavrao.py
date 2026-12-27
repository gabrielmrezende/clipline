"""Palavrão no corte: `[legenda] palavrao` esconde a palavra na legenda ("p***a") e, com "som", também cala a voz naquele
instante. Desligado por padrão: o corte é a fala da pessoa, e quem decide é o dono do canal.

A lista é curta de propósito. Só entra palavra que quase nunca é outra coisa: "saco" e "droga" ficam de fora, e "Dick",
que é nome de gente, também."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace

from esteira.modelos import Cue

MODOS = ("", "legenda", "som")
FOLGA = 0.03  # segundos em volta: a transcrição corta a consoante do começo
_LISTAS = {
    "pt": r"porras?|caralhos?|merdas?|putas?|putos?|putarias?|bostas?|bucetas?|foda-se|fod[aeiou]\w*|"
          r"fud[eio]\w*|cus?|cuzao|cuzoes|arrombad[oa]s?|viad[oa]s?|filhos?-da-puta|fdp|pqp|vsf|vtnc|krl",
    "en": r"fuck\w*|motherfuck\w*|shit\w*|bullshit|bitch\w*|assholes?|cunts?|pussy|pussies|wtf",
    "es": r"mierdas?|put[oa]s?|joder|jodid[oa]s?|coños?|cabron\w*|gilipollas|pendej[oa]s?|chinga\w*|verga|culos?",
    "fr": r"merdes?|putains?|connards?|connasses?|encules?|salopes?|foutre|niquer?",
    "it": r"cazz[oi]\w*|merda|stronz[oaie]|vaffanculo|puttan[ae]|coglion[ei]",
    "de": r"scheiss\w*|fick\w*|arschloch|hurensohn|fotze",
}


def _formas(palavra: str) -> tuple[str, str]:
    """A palavra como foi escrita e sem acento. O til do espanhol muda a palavra: "coño" só vale com ele."""
    escrita = palavra.casefold().strip("\"'“”‘’.,;:!?¡¿…()[]«»")
    return escrita, "".join(c for c in unicodedata.normalize("NFD", escrita) if unicodedata.category(c) != "Mn")


def e_palavrao(palavra: str, idioma: str) -> bool:
    lista = _LISTAS.get(idioma.split("-")[0].lower())
    return bool(lista) and any(re.fullmatch(lista, forma) for forma in _formas(palavra))


def esconder(palavra: str) -> str:
    """A primeira e a última letra ficam: quem lê entende, e o filtro da rede não acha a palavra."""
    letras = [i for i, c in enumerate(palavra) if c.isalnum()]
    if len(letras) < 3:
        return "".join("*" if i in letras[1:] else c for i, c in enumerate(palavra))
    return "".join("*" if i in letras[1:-1] else c for i, c in enumerate(palavra))


def no_texto(texto: str, idioma: str) -> str:
    return re.sub(r"\S+", lambda m: esconder(m[0]) if e_palavrao(m[0], idioma) else m[0], texto)


def na_legenda(telas: Sequence[Cue], idioma: str) -> list[Cue]:
    """As telas com o palavrão coberto. O número de palavras não muda: o tempo de cada uma continua valendo."""
    return [replace(
        t, linhas=[no_texto(linha, idioma) for linha in t.linhas], destaque=no_texto(t.destaque, idioma) if t.destaque else t.destaque,
        originais=[no_texto(p, idioma) for p in t.originais] if t.originais else t.originais) for t in telas]


def instantes(telas: Sequence[Cue], idioma: str) -> list[tuple[float, float]]:
    """Quando cada palavrão é dito, no tempo do corte. Sem o tempo da palavra, a legenda não diz onde: nada é calado."""
    achados = []
    for t in telas:
        escritas = t.originais or " ".join(t.linhas).split()
        if not t.palavras or len(t.palavras) != len(escritas):
            continue
        achados += [(max(0.0, a - FOLGA), b + FOLGA) for p, (a, b) in zip(escritas, t.palavras) if e_palavrao(p, idioma)]
    return achados


def filtro_do_silencio(entrada: str, saida: str, quando: Sequence[tuple[float, float]]) -> str:
    """Cala a voz nesses instantes; a música continua."""
    soma = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in quando)
    return f"[{entrada}]volume=volume=0:enable='{soma}'[{saida}]"
