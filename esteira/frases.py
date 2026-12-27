"""Achar uma frase nas palavras transcritas.

A comparação ignora maiúsculas, acento, pontuação e hífen: quem pede copia da legenda, digita no celular ou cita de
memória. Lógica pura, sem ler nem gravar arquivo.
"""

import difflib
import re
from collections.abc import Sequence

from esteira.legenda import _chave
from esteira.modelos import Palavra
from esteira.validar import INTERVALO_DE_FRASE

FRASE_LONGA = 60  # palavras: acima disto a transcrição veio sem ponto final, e a pausa é que separa as frases
ABREVIACOES = frozenset({"sr", "sra", "srs", "dr", "dra", "prof", "profa", "mr", "mrs", "ms", "st", "jr", "vs"})


def chaves(textos: Sequence[str]) -> list[str]:
    return [_chave(t).replace("-", "") for t in textos]


def texto(palavras: Sequence[Palavra]) -> str:
    """As palavras numa linha. Um pedaço que começa com hífen é continuação da palavra de antes ("guarda" "-chuva")."""
    return re.sub(r" (?=-\w)", "", " ".join(p.texto for p in palavras))


def fecha_frase(palavra: str) -> bool:
    limpa = palavra.rstrip("\"”’')]")
    return limpa.endswith((".", "?", "!", "…")) and not (limpa.endswith(".") and _chave(limpa) in ABREVIACOES)


def interrompida(palavra: str) -> bool:
    """A palavra em que a pessoa parou no meio: "eu acho que..." ou "o gover-"."""
    return palavra.rstrip("\"”’')]").endswith(("...", "…", "-", "—"))


def dividir(palavras: Sequence[Palavra]) -> list[tuple[int, int]]:
    """(primeira, última) palavra de cada frase, na ordem e sem deixar nenhuma de fora."""
    saida, inicio = [], 0
    for i, palavra in enumerate(palavras):
        if fecha_frase(palavra.texto) or i + 1 == len(palavras):
            saida += _nas_pausas(palavras, inicio, i)
            inicio = i + 1
    return saida


def _nas_pausas(palavras: Sequence[Palavra], inicio: int, fim: int) -> list[tuple[int, int]]:
    if fim - inicio < FRASE_LONGA:
        return [(inicio, fim)]
    saida, comeco = [], inicio
    for i in range(inicio, fim):
        if palavras[i + 1].inicio - palavras[i].fim > INTERVALO_DE_FRASE:
            saida.append((comeco, i))
            comeco = i + 1
    return [*saida, (comeco, fim)]


def ocorrencias(frase: str, textos: Sequence[str]) -> list[tuple[int, int]]:
    """Onde a frase aparece inteira: (primeira, última) palavra de cada vez. Compara letra a letra entre fronteiras de
    palavra, porque a transcrição e a legenda nem sempre separam as palavras do mesmo jeito."""
    procurada, das_palavras = "".join(chaves(frase.split())), chaves(textos)
    if not procurada:
        return []
    comecos: dict[int, int] = {}
    finais: dict[int, int] = {}
    posicao = 0
    for i, chave in enumerate(das_palavras):
        if chave:
            comecos[posicao] = i
            posicao += len(chave)
            finais[posicao] = i
    corrido, achadas, de = "".join(das_palavras), [], 0
    while (de := corrido.find(procurada, de)) >= 0:
        if de in comecos and de + len(procurada) in finais:
            achadas.append((comecos[de], finais[de + len(procurada)]))
            de += len(procurada)
        else:
            de += 1
    return achadas


def semelhanca(frase: str, textos: Sequence[str]) -> float:
    """De 0 a 1: quanto da frase aparece, seguido e na ordem, em algum ponto das palavras."""
    a, b = [c for c in chaves(frase.split()) if c], [c for c in chaves(textos) if c]
    if not a or not b:
        return 0.0
    maior = difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match()
    if not maior.size:
        return 0.0
    de = max(0, maior.b - maior.a - 2)
    blocos = difflib.SequenceMatcher(None, a, b[de:de + len(a) + 4], autojunk=False).get_matching_blocks()
    return sum(bloco.size for bloco in blocos) / len(a)


def parecidas(frase: str, palavras: Sequence[Palavra], quantas: int = 3) -> list[tuple[int, int]]:
    """As frases mais parecidas com a pedida, a melhor primeiro."""
    alvo = " ".join(chaves(frase.split()))
    notas = []
    for a, b in dividir(palavras):
        textos = [p.texto for p in palavras[a:b + 1]]
        nota = difflib.SequenceMatcher(None, alvo, " ".join(chaves(textos)), autojunk=False).ratio()
        notas.append((max(nota, semelhanca(frase, textos)), a, b))
    return [(a, b) for nota, a, b in sorted(notas, key=lambda n: (-n[0], n[1]))[:quantas] if nota >= 0.4]
