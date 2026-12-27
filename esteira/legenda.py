import re
import unicodedata
from dataclasses import replace
from pathlib import Path

from esteira.limpeza import remapear
from esteira.modelos import Cue, Palavra

MAX_PALAVRAS = 6
MIN_PALAVRAS = 3
MAX_CARACTERES = 28
PONTUACAO_FINAL = ".,;:!?…"

CABECALHO_ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Montserrat,90,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,8,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _chave(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^\w-]", "", sem_acento).casefold()


def corrigir_palavras(palavras: list[Palavra], nomes: list[str]) -> list[Palavra]:
    resultado = list(palavras)
    for nome in sorted(nomes, key=lambda n: len(n.split()), reverse=True):
        partes = nome.split()
        alvo = [_chave(p) for p in partes]
        for i in range(len(resultado) - len(partes) + 1):
            janela = resultado[i : i + len(partes)]
            if [_chave(p.texto) for p in janela] == alvo:
                for j, (palavra, parte) in enumerate(zip(janela, partes)):
                    final = re.search(r"[^\w]*$", palavra.texto).group()
                    resultado[i + j] = replace(palavra, texto=parte + final)
    return resultado


def _disposicao(palavras: list[str]) -> list[str] | None:
    texto = " ".join(palavras)
    if len(texto) <= MAX_CARACTERES:
        return [texto]
    opcoes = []
    for corte in range(1, len(palavras)):
        a, b = " ".join(palavras[:corte]), " ".join(palavras[corte:])
        if len(a) <= MAX_CARACTERES and len(b) <= MAX_CARACTERES:
            opcoes.append((abs(len(a) - len(b)), [a, b]))
    return min(opcoes, key=lambda o: o[0])[1] if opcoes else None


# O pronome "I" do inglês e as contrações dele ("I'm", "I'll") são sempre maiúsculos.
_PRONOME_I = re.compile(r"^[\"“‘(\[]*I(['’][a-z]+)?\W*$")


def _caixa(texto: str, inicio_de_frase: bool, nomes: set[str]) -> str:
    letras = re.sub(r"[^\w]", "", texto)
    if not inicio_de_frase or _chave(texto) in nomes or (len(letras) >= 2 and letras.isupper()):
        return texto
    if _PRONOME_I.match(texto):
        return texto
    return texto[:1].lower() + texto[1:]


def _tamanho_do_bloco(textos: list[str], inicio: int) -> int:
    restantes = len(textos) - inicio
    n = min(MAX_PALAVRAS, restantes)
    while n > 1 and _disposicao(textos[inicio : inicio + n]) is None:
        n -= 1
    for i in range(1, n):
        ultimo = textos[inicio + i - 1][-1:]
        if ultimo in ".?!…" or (ultimo in PONTUACAO_FINAL and i >= MIN_PALAVRAS):
            n = i
            break
    sobra = restantes - n
    if 0 < sobra < MIN_PALAVRAS:
        n = max(MIN_PALAVRAS, n - (MIN_PALAVRAS - sobra))
        n = min(n, restantes)
    return n


def montar_cues(
    palavras: list[Palavra], faixas: list[tuple[float, float]], nomes: list[str] = ()
) -> list[Cue]:
    conhecidos = {_chave(parte) for nome in nomes for parte in nome.split() if parte[0].isupper()}
    visiveis: list[tuple[str, float, float]] = []
    inicio_de_frase = True
    for palavra in palavras:
        meio = remapear((palavra.inicio + palavra.fim) / 2, faixas)
        if meio is None:
            continue
        de = remapear(palavra.inicio, faixas)
        ate = remapear(palavra.fim, faixas)
        if palavra.texto.startswith("-") and visiveis:
            texto, inicio, _ = visiveis[-1]
            visiveis[-1] = (texto + palavra.texto, inicio, meio if ate is None else ate)
            inicio_de_frase = palavra.texto.endswith((".", "?", "!"))
            continue
        visiveis.append(
            (
                _caixa(palavra.texto, inicio_de_frase, conhecidos),
                meio if de is None else de,
                meio if ate is None else ate,
            )
        )
        inicio_de_frase = palavra.texto.endswith((".", "?", "!"))

    textos = [v[0] for v in visiveis]
    cues: list[Cue] = []
    i = 0
    while i < len(textos):
        n = _tamanho_do_bloco(textos, i)
        bloco = textos[i : i + n]
        bloco[-1] = bloco[-1].rstrip(PONTUACAO_FINAL)
        linhas = _disposicao(bloco) or [" ".join(bloco)]
        tempos = [[round(v[1], 3), round(v[2], 3)] for v in visiveis[i : i + n]]
        cues.append(Cue(visiveis[i][1], visiveis[i + n - 1][2], linhas, palavras=tempos))
        i += n
    return cues


def _tempo_srt(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"


def _tempo_ass(t: float) -> str:
    cs = round(t * 100)
    return f"{cs // 360000}:{cs % 360000 // 6000:02d}:{cs % 6000 // 100:02d}.{cs % 100:02d}"


def escrever_srt(cues: list[Cue], caminho: Path) -> None:
    blocos = [
        f"{i}\n{_tempo_srt(c.inicio)} --> {_tempo_srt(c.fim)}\n" + "\n".join(c.linhas)
        for i, c in enumerate(cues, 1)
    ]
    Path(caminho).write_text("\n\n".join(blocos) + "\n", "utf-8", newline="\n")


def _escapar_ass(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("{", r"\{").replace("}", r"\}")


def _pintar_destaque(linhas: list[str], destaque: str | None) -> list[str]:
    alvo = _chave(destaque or "")
    resultado = []
    for linha in linhas:
        palavras = []
        for palavra in linha.split(" "):
            antes, miolo, depois = re.fullmatch(r"(\W*)(.*?)(\W*)", palavra).groups()
            if alvo and miolo and _chave(miolo) == alvo:
                miolo = r"{\c&H00FFFF&}" + _escapar_ass(miolo) + r"{\c&HFFFFFF&}"
                alvo = ""
            else:
                miolo = _escapar_ass(miolo)
            palavras.append(_escapar_ass(antes) + miolo + _escapar_ass(depois))
        resultado.append(" ".join(palavras))
    return resultado


ALTURA_PADRAO = 1530  # [legenda] altura


def _posicao(altura: int) -> str:
    return rf"{{\an8\pos(540,{altura})}}"
DURACAO_MINIMA_EVENTO = 0.02


def _cor_ass(cor: str) -> str:
    """"&H0000E5FF" (AABBGGRR, do estilo) -> "&H00E5FF&" (BBGGRR, da tag \\c)."""
    digitos = cor.upper().removeprefix("&H").rstrip("&")
    return f"&H{digitos[-6:].rjust(6, '0')}&"


def _acender(linhas: list[str], indice: int, cor: str) -> list[str]:
    """As linhas com a palavra de posição `indice` (contando todas as linhas) na cor de destaque."""
    resultado, k = [], 0
    for linha in linhas:
        partes = []
        for palavra in linha.split(" "):
            texto = _escapar_ass(palavra)
            partes.append(r"{\c" + cor + "}" + texto + r"{\c&HFFFFFF&}" if k == indice else texto)
            k += 1
        resultado.append(" ".join(partes))
    return resultado


def _eventos_por_palavra(c: Cue, cor: str, posicao: str) -> list[str] | None:
    total = sum(len(linha.split(" ")) for linha in c.linhas)
    if not c.palavras or len(c.palavras) != total:
        return None  # tela antiga (sem tempos) ou texto editado à mão: cai no estilo fixo
    eventos = []
    for k, (inicio, _) in enumerate(c.palavras):
        de = c.inicio if k == 0 else min(max(c.inicio, inicio), c.fim)
        ate = c.fim if k + 1 == total else min(max(c.inicio, c.palavras[k + 1][0]), c.fim)
        if ate - de < DURACAO_MINIMA_EVENTO:
            continue
        eventos.append(
            f"Dialogue: 0,{_tempo_ass(de)},{_tempo_ass(ate)},Default,,0,0,0,," + posicao + r"\N".join(_acender(c.linhas, k, cor))
        )
    return eventos or None


def escrever_ass(
    cues: list[Cue], caminho: Path, estilo: str = "fixa", cor_destaque: str = "&H0000E5FF", altura: int = ALTURA_PADRAO,
) -> None:
    """`estilo`: "fixa" (a tela inteira branca) ou "palavra" (a palavra falada acende em `cor_destaque`)."""
    cor, posicao = _cor_ass(cor_destaque), _posicao(altura)
    eventos: list[str] = []
    for c in cues:
        por_palavra = _eventos_por_palavra(c, cor, posicao) if estilo == "palavra" else None
        eventos += por_palavra or [
            f"Dialogue: 0,{_tempo_ass(c.inicio)},{_tempo_ass(c.fim)},Default,,0,0,0,,"
            + posicao
            + r"\N".join(_pintar_destaque(c.linhas, c.destaque))
        ]
    Path(caminho).write_text(CABECALHO_ASS + "\n".join(eventos) + "\n", "utf-8", newline="\n")


MINIMO_PEDACO = 0.3  # pedaço de tela que sobra ao lado de uma imagem: menos que isso só pisca


def ocultar_durante(cues: list[Cue], intervalos: list[tuple[float, float]]) -> list[Cue]:
    """Tira a legenda de dentro dos intervalos (as imagens). Uma tela que cobre a imagem inteira fica com o lado maior;
    um pedaço cortado com menos de 0,3 s some (só piscaria)."""
    for de, ate in intervalos:
        restantes = []
        for cue in cues:
            if cue.fim <= de or cue.inicio >= ate:
                restantes.append(cue)
                continue
            if cue.inicio < de and cue.fim > ate:
                pedaco = replace(cue, fim=de) if de - cue.inicio >= cue.fim - ate else replace(cue, inicio=ate)
            elif cue.inicio < de:
                pedaco = replace(cue, fim=de)
            elif cue.fim > ate:
                pedaco = replace(cue, inicio=ate)
            else:
                continue
            if pedaco.fim - pedaco.inicio >= MINIMO_PEDACO:
                restantes.append(pedaco)
        cues = restantes
    return cues
