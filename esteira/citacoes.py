"""Achar na transcrição o que um texto diz que foi dito.

Uma régua só para comparar: maiúsculas, acentos, pontuação e espaços não contam; número vale como está escrito. Com
ela o corte começa na frase que o agente copiou (`achar`), e não na frase mais próxima do segundo que ele escreveu, e
só vai entre aspas o que a pessoa disse, com as mesmas palavras e na mesma ordem (`citacoes_falsas`).
"""

import re
import unicodedata
from difflib import SequenceMatcher

from esteira import idiomas
from esteira.modelos import Palavra

APOSTROFOS = "'’‘ʼ`"
ASPAS_DUPLAS = '"“”„‟«»＂'
ASPAS_SIMPLES = re.compile(r"(?<!\w)['‘](?=\w)((?:[^\n'‘’]|(?<=\w)['’](?=\w))+)['’](?!\w)")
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


def _entre_aspas(texto: str) -> tuple[list[tuple[str, str]], bool]:
    """([(o que está entre aspas, o que vem antes)], sobrou aspas sem par). Cada parágrafo fecha as suas."""
    achadas, sobrou = [], False
    for paragrafo in re.split(r"\n\s*\n", texto):
        abertura = None
        for i, c in enumerate(paragrafo):
            if c not in ASPAS_DUPLAS:
                continue
            if abertura is not None:
                achadas.append((paragrafo[abertura + 1:i], paragrafo[:abertura]))
                abertura = None
            elif not (i and paragrafo[i - 1].isdigit()):  # 5" é medida, não aspas
                abertura = i
        sobrou = sobrou or abertura is not None
        # Com aspas simples, só frase: 'n' e 'tá' são jeito de escrever, não citação.
        achadas += [(m.group(1), paragrafo[:m.start()]) for m in ASPAS_SIMPLES.finditer(paragrafo) if len(fichas(m.group(1))) > 1]
    return achadas, sobrou


def _sem_hesitacao(texto: str, idioma: str) -> list[str]:
    sons = idiomas.hesitacoes(idioma)
    return [f for p in texto.split() if p.strip(".,!?…-").casefold() not in sons for f in fichas(p)]


def onde(procurada: list[str], fala: list[str]) -> list[int]:
    """Onde a sequência começa na fala. Precisa estar inteira e seguida."""
    n = len(procurada)
    return [i for i in range(len(fala) - n + 1) if fala[i:i + n] == procurada] if n else []


def citacoes_falsas(texto: str, fala: str, idioma: str) -> list[str]:
    """O que está entre aspas e a pessoa não disse assim, com o motivo. Vazio: toda citação confere."""
    ditas, negacoes = _sem_hesitacao(fala, idioma), {f for n in idiomas.negacoes(idioma) for f in fichas(n)}
    entre_aspas, sobrou = _entre_aspas(texto)
    problemas = ["aspas sem par"] if sobrou else []
    for citacao, antes in entre_aspas:
        lugares = onde(_sem_hesitacao(citacao, idioma), ditas)
        if not lugares:
            problemas.append(f"a citação “{citacao.strip()}” não está na fala com essas palavras: copie da fala ou tire as aspas")
        elif all(i and ditas[i - 1] in negacoes for i in lugares) and not set(fichas(antes)[-1:]) & negacoes:
            problemas.append(f"a citação “{citacao.strip()}” deixou de fora a negação que vem antes e muda o sentido")
    return problemas
