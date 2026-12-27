import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from esteira import aparencia, config, fala, letras, pedacos
from esteira import quebra as quebras
from esteira.limpeza import remapear
from esteira.modelos import Cue, Palavra
from esteira.tela import VERTICAL, Tela

MAX_PALAVRAS = 6
MIN_PALAVRAS = 3
MAX_CARACTERES = 28
PONTUACAO_FINAL = ".,;:!?…"
ESPERA_DO_FIM = 1.0  # segundos

CABECALHO_ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: {largura}
PlayResY: {altura}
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
    palavras: list[Palavra], faixas: list[tuple[float, float]], nomes: list[str] = (), quebra: str = "simples",
    frase: bool = False, idioma: str = "pt",
) -> list[Cue]:
    """As telas da legenda. `quebra` "simples" enche cada tela até o limite, como sempre; "equilibrada" divide a fala
    inteira de uma vez (quebra.py). `frase`: guarda a maiúscula e a pontuação da fala (só na equilibrada)."""
    if quebra == "equilibrada":
        return _ate_o_fim(_cues_equilibradas(palavras, faixas, nomes, frase, idioma), faixas)
    conhecidos = _nomes_conhecidos(nomes)
    visiveis: list[tuple[str, float, float]] = []
    originais: list[str] = []
    inicio_de_frase = True
    for palavra in palavras:
        meio = remapear((palavra.inicio + palavra.fim) / 2, faixas)
        if meio is None:
            continue
        de = remapear(palavra.inicio, faixas)
        ate = remapear(palavra.fim, faixas)
        if visiveis and pedacos.gruda(originais[-1], palavra.texto, idioma):
            texto, inicio, _ = visiveis[-1]
            visiveis[-1] = (texto + palavra.texto, inicio, meio if ate is None else ate)
            originais[-1] += palavra.texto
            inicio_de_frase = palavra.texto.endswith((".", "?", "!"))
            continue
        originais.append(palavra.texto)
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
        cues.append(Cue(visiveis[i][1], visiveis[i + n - 1][2], linhas, palavras=tempos, originais=originais[i : i + n]))
        i += n
    return _ate_o_fim(cues, faixas)


def _ate_o_fim(cues: list[Cue], faixas: list[tuple[float, float]]) -> list[Cue]:
    """A última tela fica até o corte acabar: ela não some enquanto a última palavra ainda se ouve."""
    fim = round(sum(b - a for a, b in faixas), 3)
    if cues and 0 < fim - cues[-1].fim <= ESPERA_DO_FIM:
        cues[-1] = replace(cues[-1], fim=fim)
    return cues


def cues_do_canal(
    palavras: list[Palavra], faixas: list[tuple[float, float]], nomes: list[str], do_corte: dict | None = None
) -> list[Cue]:
    """As telas de um corte no estilo e no idioma do canal. `do_corte`: o `visual` do montagem.json, quando há.

    Nos estilos animados elas já saem divididas pelo tamanho da letra que vai no vídeo: o texto que o agente e a pessoa
    conferem é, tela por tela, o que aparece."""
    ajustes, idioma = config.atual(), fala.idioma()
    visual = aparencia.resolver(ajustes, do_corte)
    if visual.nova and visual.quebra == "equilibrada":
        from esteira import legenda_animada  # ele importa este módulo

        faladas = quebras.limpar(_no_corte(corrigir_palavras(palavras, nomes), faixas), idioma)
        return _ate_o_fim(legenda_animada.dividir_fala(faladas, visual, idioma, nomes), faixas)
    return montar_cues(
        corrigir_palavras(palavras, nomes), faixas, nomes, visual.quebra, visual.frase, idioma
    )


def lembrar_originais(cues: list[Cue], palavras: list[Palavra], faixas: list[tuple[float, float]]) -> list[Cue]:
    """As telas de um corte preparado antes de o montagem.json guardar a maiúscula, a pontuação e a voz de cada
    palavra, com isso trazido de volta da transcrição. Acha a palavra pelo tempo dela no corte."""
    if all(c.originais for c in cues):
        return cues
    por_tempo = {(round(p.inicio, 2), round(p.fim, 2)): p for p in _no_corte(palavras, faixas)}
    resultado = []
    for cue in cues:
        achadas = [por_tempo.get((round(a, 2), round(b, 2))) for a, b in cue.palavras or []]
        if cue.originais or not achadas or not all(achadas):
            resultado.append(cue)
            continue
        vozes = [p.voz for p in achadas]
        resultado.append(replace(cue, originais=[p.texto for p in achadas], vozes=vozes if any(vozes) else None))
    return resultado


def _nomes_conhecidos(nomes: list[str]) -> set[str]:
    return {_chave(parte) for nome in nomes for parte in nome.split() if parte[0].isupper()}


MEDIDA = quebras.Medida(len, limite=MAX_CARACTERES, alvo=24)


def _no_corte(palavras: list[Palavra], faixas: list[tuple[float, float]], idioma: str = "pt") -> list[quebras.Falada]:
    """As palavras que ficaram no corte, com os tempos dele. A que perdeu uma ponta numa pausa cortada usa o meio."""
    faladas: list[quebras.Falada] = []
    for p in palavras:
        meio = remapear((p.inicio + p.fim) / 2, faixas)
        if meio is None:
            continue
        de, ate = remapear(p.inicio, faixas), remapear(p.fim, faixas)
        de, ate = meio if de is None else de, meio if ate is None else ate
        if faladas and pedacos.gruda(faladas[-1].texto, p.texto, idioma):  # "pós" + "-crise"
            faladas[-1] = replace(faladas[-1], texto=faladas[-1].texto + p.texto, fim=ate)
        else:
            faladas.append(quebras.Falada(p.texto, de, ate, p.voz))
    return faladas


def _cues_equilibradas(
    palavras: list[Palavra], faixas: list[tuple[float, float]], nomes: list[str], frase: bool, idioma: str
) -> list[Cue]:
    conhecidos = _nomes_conhecidos(nomes)
    faladas = quebras.limpar(_no_corte(palavras, faixas, idioma), idioma)
    q = quebras.Quebra(faladas, idioma, nomes)
    telas = quebras.dividir(q, MEDIDA)
    cues = []
    for (i, j), (inicio, fim) in zip(telas, quebras.tempos(q, telas)):
        if frase:
            textos = [p.texto for p in faladas[i:j]]
        else:
            textos = [_caixa(faladas[k].texto, k == 0 or quebras.fecha_frase(faladas[k - 1].texto), conhecidos)
                      for k in range(i, j)]
            textos[-1] = textos[-1].rstrip(PONTUACAO_FINAL)
        disposicao = quebras.linhas_da_tela(q, i, j, MEDIDA)
        linhas = [" ".join(textos[a - i:b - i]) for a, b in (disposicao[1] if disposicao else [(i, j)])]
        vozes = [p.voz for p in faladas[i:j]]
        cues.append(Cue(
            inicio, fim, linhas, palavras=[[round(p.inicio, 3), round(p.fim, 3)] for p in faladas[i:j]],
            originais=[p.texto for p in faladas[i:j]], vozes=vozes if any(vozes) else None,
        ))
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


def _posicao(altura: int, tela: Tela = VERTICAL) -> str:
    return rf"{{\an8\pos({tela.largura // 2},{altura})}}"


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


FONTSIZE_PADRAO = 90  # o do CABECALHO_ASS
LARGURA_MAXIMA = 1000  # px: a legenda aumentada volta a caber na tela


def _posicao_com_tamanho(altura: int, linhas: list[str], tamanho: int, tela: Tela = VERTICAL) -> str:
    return _posicao(altura, tela)[:-1] + rf"\fs{fontsize_das_linhas(linhas, tamanho, tela):.1f}}}"


def fontsize_das_linhas(linhas: list[str], tamanho: int, tela: Tela = VERTICAL) -> float:
    """O da legenda "fixa" e da "palavra", com `tamanho` por cento, no vídeo de `tela`."""
    if tamanho == 100 and tela.em_pe:
        return FONTSIZE_PADRAO
    return tamanho_que_cabe(linhas, FONTSIZE_PADRAO * tela.letra * tamanho / 100)


def tamanho_que_cabe(linhas: list[str], fontsize: float) -> float:
    arquivo = letras.MONTSERRAT_BOLD
    mais_larga = max(letras.largura(linha, arquivo) for linha in linhas) * letras.corpo_do_fontsize(fontsize, arquivo)
    return fontsize * min(1.0, LARGURA_MAXIMA / max(mais_larga, 1.0))


def escrever_ass(
    cues: list[Cue], caminho: Path, estilo: str = "fixa", cor_destaque: str = "&H0000E5FF",
    altura: int | Sequence[int] = ALTURA_PADRAO, tamanho: int = 100, tela: Tela = VERTICAL,
) -> None:
    """`estilo`: "fixa" (a tela inteira branca) ou "palavra" (a palavra falada acende em `cor_destaque`).
    `altura`: a mesma para todas as telas ou uma para cada. `tamanho`: por cento do tamanho de sempre. Os estilos novos
    são de legenda_animada.py."""
    cor = _cor_ass(cor_destaque)
    eventos: list[str] = []
    for c, y in zip(cues, [altura] * len(cues) if isinstance(altura, int) else altura, strict=True):
        posicao = _posicao(y) if tamanho == 100 and tela.em_pe else _posicao_com_tamanho(y, c.linhas, tamanho, tela)
        por_palavra = _eventos_por_palavra(c, cor, posicao) if estilo == "palavra" else None
        eventos += por_palavra or [
            f"Dialogue: 0,{_tempo_ass(c.inicio)},{_tempo_ass(c.fim)},Default,,0,0,0,,"
            + posicao
            + r"\N".join(_pintar_destaque(c.linhas, c.destaque))
        ]
    cabecalho = CABECALHO_ASS.format(largura=tela.largura, altura=tela.altura)
    Path(caminho).write_text(cabecalho + "\n".join(eventos) + "\n", "utf-8", newline="\n")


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
