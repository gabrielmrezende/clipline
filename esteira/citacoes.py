"""Achar na transcrição o que um texto diz que foi dito.

Uma régua só para comparar: maiúsculas, acentos, pontuação e espaços não contam; número vale como está escrito. Com
ela o corte começa na frase que o agente copiou (`achar`), e não na frase mais próxima do segundo que ele escreveu.
"""

import re
import unicodedata
from difflib import SequenceMatcher

from esteira.modelos import Palavra

APOSTROFOS = "'’‘ʼ`"
FICHAS_COMPARADAS = 12  # as primeiras (ou últimas) palavras da frase bastam para saber onde ela está
SEMELHANCA_MINIMA = 0.75
FRASE_CURTA = 3  # com menos palavras do que isto, só vale igual e única por perto


def fichas(texto: str) -> list[str]:
    """As palavras do texto como a comparação as vê: "Não, 40%!" vira ["nao", "40", "%"]."""
    aberto = unicodedata.normalize("NFKD", texto.casefold())
    limpo = "".join(c for c in aberto if not unicodedata.combining(c) and c not in APOSTROFOS)
    return re.findall(r"[^\W_]+|[%$€£]", limpo)


def achar(palavras: list[Palavra], frase: str, perto: float, janela: float, do_fim: bool = False) -> int | None:
    """O índice da palavra em que `frase` começa (com `do_fim`, em que termina), a até `janela` s de `perto`.

    Aceita frase cortada ou com uma palavra diferente. None quando não dá para ter certeza."""
    pedidas = fichas(frase)
    ditas = [(f, i) for i, p in enumerate(palavras) if abs(p.inicio - perto) <= janela for f in fichas(p.texto)]
    if do_fim:
        pedidas.reverse()
        ditas.reverse()
    pedidas = pedidas[:FICHAS_COMPARADAS]
    if not pedidas or not ditas:
        return None
    exato = len(pedidas) < FRASE_CURTA
    comparador = SequenceMatcher(None, autojunk=False)
    comparador.set_seq2(pedidas)
    achados = []
    for s in range(len(ditas)):
        comparador.set_seq1([f for f, _ in ditas[s:s + len(pedidas)]])
        nota = comparador.ratio()
        if nota >= (1.0 if exato else SEMELHANCA_MINIMA):
            indice = ditas[s][1]
            tempo = palavras[indice].fim if do_fim else palavras[indice].inicio
            achados.append((-round(nota, 3), abs(tempo - perto), indice))
    if not achados or (exato and len(achados) > 1):
        return None
    return min(achados)[2]
