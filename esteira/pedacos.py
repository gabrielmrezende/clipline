"""Os pedaços de palavra que o Whisper entrega separados: "j" + "'étais", "yuna" + ".com", "10" + "%", "Covid" + "-19".

Ele diz que um pedaço gruda no anterior quando não põe espaço antes dele, e é isso que `juntar` obedece. As transcrições
gravadas antes disso perderam o espaço: `consertar` só junta o que nunca é uma palavra sozinha.
"""

import re
from collections.abc import Sequence
from dataclasses import replace

from esteira.modelos import Palavra

# Nestas línguas ninguém escreve espaço entre as palavras, e a falta dele não quer dizer nada.
SEM_ESPACO = frozenset({"zh", "ja", "th", "lo", "my", "yue", "km", "bo"})

# O que se escreve antes do apóstrofo e nunca aparece sozinho. Sem lista para o idioma, o apóstrofo solto fica como está.
ELISOES: dict[str, frozenset[str]] = {
    "pt": frozenset("d n p pr".split()),
    "en": frozenset("y o ma c d l".split()),
    "es": frozenset("d l o".split()),
    "fr": frozenset("c d j l m n s t y qu jusqu lorsqu puisqu quoiqu quelqu presqu aujourd entr p".split()),
    "it": frozenset("l d c n m t s v un dell all nell sull dall coll quell quest bell sant com cos dov quant tutt mezz anch "
                    "senz nient qualcun ciascun nessun buon grand gl degl agl negl sugl dagl quegl begl po mo".split()),
    "ca": frozenset("l d n s m t".split()),
}
COM_APOSTROFO = frozenset({"cause", "em", "til", "bout", "round", "n", "tis", "twas"})  # "'cause": inteiras em inglês
_ELISAO = re.compile(r"['’]\w")
_NUMERO = re.compile(r"[.,:/]\d|[%‰°ºª]")  # "3" + ",000", "2" + ".0", "10" + "%"
_LIGADO = re.compile(r"[.&/@_]\w|\+\+?\W*$|#\W*$")  # "yuna" + ".com", "R" + "&D", "C" + "++"
_FECHA = re.compile(r"[?!.,;:…%»”)\]}]+$")  # em francês, "?" vem separado da palavra: numa tela, ele não anda sozinho
_PONTA = re.compile(r"^\W+|\W+$")


def gruda(anterior: str, texto: str, idioma: str) -> bool:
    """`texto` é a continuação de `anterior`? Só responde sim ao que não existe solto na escrita."""
    if not anterior or not texto:
        return False
    if texto.startswith("-"):  # "pós" + "-crise"; depois de um ponto, é o travessão de quem responde
        return not anterior.endswith((".", "?", "!", "…"))
    if _ELISAO.match(texto):
        elisao = _PONTA.sub("", anterior).casefold() in ELISOES.get(idioma, frozenset())
        return elisao and anterior[-1:].isalpha() and _PONTA.sub("", texto).casefold() not in COM_APOSTROFO
    if _NUMERO.match(texto):
        return anterior[-1:].isdigit()
    if _LIGADO.match(texto):
        return anterior[-1:].isalnum()
    return bool(_FECHA.match(texto)) and anterior[-1:].isalnum()


def _unir(antes: Palavra, depois: Palavra) -> Palavra:
    letras = [max(1, len(_PONTA.sub("", p.texto))) for p in (antes, depois)]
    certeza = (antes.certeza * letras[0] + depois.certeza * letras[1]) / sum(letras)
    return replace(antes, texto=antes.texto + depois.texto, fim=max(antes.fim, depois.fim), certeza=certeza)


def juntar(cruas: Sequence[Palavra], idioma: str) -> list[Palavra]:
    """As palavras de um bloco do Whisper, com o espaço que ele pôs na frente de cada uma, inteiras e sem o espaço."""
    # Um bloco quase todo sem espaço é de uma língua que não o usa, mesmo que não esteja na lista.
    colados = sum(not p.texto.startswith(" ") for p in cruas[1:])
    obedecer = idioma not in SEM_ESPACO and colados * 2 <= len(cruas)
    saida: list[Palavra] = []
    for crua in cruas:
        palavra = replace(crua, texto=crua.texto.strip())
        if not palavra.texto:
            continue
        colado = obedecer and not crua.texto.startswith(" ")
        if saida and (colado or (_FECHA.match(palavra.texto) and saida[-1].texto[-1:].isalnum())):
            saida[-1] = _unir(saida[-1], palavra)
        else:
            saida.append(palavra)
    return saida


def consertar(palavras: Sequence[Palavra], idioma: str) -> list[Palavra]:
    """As palavras de uma transcrição já gravada, com os pedaços soltos de volta no lugar."""
    saida: list[Palavra] = []
    for palavra in palavras:
        perto = saida and palavra.inicio - saida[-1].fim < 0.5
        if perto and idioma not in SEM_ESPACO and gruda(saida[-1].texto, palavra.texto, idioma):
            saida[-1] = _unir(saida[-1], palavra)
        else:
            saida.append(palavra)
    return saida
