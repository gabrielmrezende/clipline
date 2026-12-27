"""O texto na tela: cada palavra é desenhada uma vez e depois só anda, cresce e acende, no tempo da fala.

Primeiro as sombras e os contornos de todas as palavras, depois as letras: o contorno de uma nunca come a vizinha.
Escritas que ligam as letras (árabe, hindi, tailandês...) precisam do libass, que já vem no ffmpeg: ali a linha
inteira é uma peça só e as animações valem para ela.
"""

import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from esteira.aparencia import cor_do_texto, rgb
from esteira.caminhos import FONTES
from esteira.estudio.linha import PalavraNaTela, Texto
from esteira.estudio.movimento import Olhar, andamento, olhar
from esteira.midia import binario
from esteira.quebra import Falada, Quebra

ENTRADA_S = {"fusao": 0.22, "subir": 0.34, "pulo": 0.30, "mola": 0.55, "revelar": 0.42, "surgir": 0.46, "crescer": 0.36, "carimbo": 0.22,
             "desfoque": 0.36}
ATRASO_ENTRE_PALAVRAS = 0.045  # s: entram em fila, e não todas juntas
SAIDA_S = 0.16
SAIDA_POR_CIMA_S = 0.24  # "surgir": a linha sobe e some
LETRAS_POR_SEGUNDO = 32  # "digitar"
ACENDE_S = 0.09
APAGADA = 0.42  # opacidade da palavra ainda não dita, no karaokê
TRACO_DO_VAZADO = 0.02  # em corpos
MIUDA, AMPLIA = 56, 4  # abaixo destes pontos, a letra é medida e desenhada tantas vezes maior: arredondada, comeria o espaço
FOLGA = 1.18  # a peça é desenhada maior que o normal: crescer nunca borra a letra


@dataclass(frozen=True)
class Estilo:
    fonte: str
    corpo: float  # altura da letra em fração do menor lado da tela
    entrelinha: float = 1.16
    entre_letras: float = 0.0  # em corpos
    entre_palavras: float = 0.27
    maiusculas: bool = False
    cor: str = "#FFFFFF"
    destaque: str = "#FFE500"
    contorno: float = 0.0  # em corpos
    cor_do_contorno: str = "#0B0B0F"
    sombra: float = 0.0  # 0 a 1
    fundo: str = ""  # "", "faixa" (atrás de cada linha) ou "palavra" (caixa que segue a palavra falada)
    cor_do_fundo: str = "#0B0B0F"
    cresce: float = 0.0  # a palavra falada cresce isto
    linhas: int = 3
    descricao: str = ""


ESTILOS: dict[str, Estilo] = {
    "impacto": Estilo("Anton-Regular.ttf", 0.115, 1.14, 0.01, 0.40, True, contorno=0.075, sombra=0.5, cresce=0.07, linhas=2,
                      descricao="letra alta com contorno, para gancho e fala forte"),
    "caixa": Estilo("Montserrat-ExtraBold.ttf", 0.062, 1.42, 0, 0.36, contorno=0.09, sombra=0.35, fundo="palavra", linhas=2,
                    descricao="caixa colorida que segue a palavra falada"),
    "limpo": Estilo("Inter-SemiBold.ttf", 0.062, 1.28, contorno=0.05, sombra=1.0, linhas=2,
                    descricao="discreto, para entrevista e aula"),
    "revista": Estilo("InstrumentSerif-Regular.ttf", 0.108, 1.02, -0.008, 0.22, contorno=0.01, sombra=0.95, linhas=2,
                      descricao="serifada, alta e fina, para documentário e história"),
    "faixa": Estilo("Montserrat-Bold.ttf", 0.054, 1.52, fundo="faixa", linhas=2, descricao="letra clara numa faixa escura"),
    "titulo": Estilo("Montserrat-ExtraBold.ttf", 0.088, 1.10, -0.02, 0.25, sombra=0.45, linhas=4,
                     descricao="título grande, sem contorno"),
    "cartaz": Estilo("Anton-Regular.ttf", 0.17, 1.02, 0, 0.22, True, sombra=0.0, linhas=5,
                     descricao="as palavras são a imagem: letra gigante"),
    "chapado": Estilo("Montserrat-ExtraBold.ttf", 0.16, 0.98, -0.035, 0.24, linhas=5,
                      descricao="letra larga e lisa, sem sombra, para fundo de uma cor"),
    "miudo": Estilo("Inter-SemiBold.ttf", 0.06, 1.18, -0.01, linhas=4, descricao="o texto pequeno ao lado da letra gigante"),
    "serifa": Estilo("InstrumentSerif-Regular.ttf", 0.16, 0.98, -0.01, 0.22, linhas=5,
                     descricao="letra de revista, alta e fina, para frase e citação"),
    "serifa_italica": Estilo("InstrumentSerif-Italic.ttf", 0.16, 0.98, -0.01, 0.22, linhas=5,
                             descricao="a inclinada da mesma família, para a palavra que importa"),
    "etiqueta": Estilo("Inter-SemiBold.ttf", 0.036, 1.40, 0.01, fundo="faixa", linhas=2, descricao="nome, preço, data"),
    "liso": Estilo("Montserrat-Bold.ttf", 0.058, 1.20, -0.012, 0.25, linhas=4,
                   descricao="sem sombra nem contorno, para escrever sobre cartão e fundo liso"),
    "manchete": Estilo("Anton-Regular.ttf", 0.16, 1.26, 0.004, 0.24, True, linhas=3,
                       descricao="a letra do cartaz com espaço para o acento da linha de baixo"),
    "espacado": Estilo("Inter-SemiBold.ttf", 0.030, 1.55, 0.16, 0.55, True, linhas=2,
                       descricao="maiúsculas pequenas e espaçadas: nome, assinatura, chamada discreta"),
}


# A letra que a pessoa escolheu para o vídeo inteiro: o arquivo dela, ou vazio para a de cada estilo.
_LETRA: ContextVar[str] = ContextVar("letra", default="")


@contextmanager
def com_letra(arquivo: str) -> Iterator[None]:
    """Enquanto dura, todo estilo é medido e desenhado com esta letra. O tamanho e a cor continuam os do estilo."""
    antes = _LETRA.set(arquivo)
    try:
        yield
    finally:
        _LETRA.reset(antes)


def estilo_de(nome: str) -> Estilo:
    letra = _LETRA.get()
    return replace(ESTILOS[nome], fonte=letra) if letra else ESTILOS[nome]


def _luz(cor: str) -> tuple[int, int, int]:
    return rgb(cor)


# --- fontes -----------------------------------------------------------------------------------------------------

# Escritas que as fontes do projeto não têm: as do sistema, na ordem de preferência.
_DO_SISTEMA = {
    "win32": ("YuGothB.ttc", "msyhbd.ttc", "malgunbd.ttf", "msjhbd.ttc", "seguisb.ttf", "segoeuib.ttf"),
    "darwin": ("Hiragino Sans GB.ttc", "AppleSDGothicNeo.ttc", "PingFang.ttc", "HelveticaNeue.ttc"),
    "linux": ("NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc", "NotoSans-Bold.ttf", "DejaVuSans-Bold.ttf"),
}
_PASTAS_DO_SISTEMA = {
    "win32": (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",),
    "darwin": (Path("/System/Library/Fonts"), Path("/Library/Fonts")),
    "linux": (Path("/usr/share/fonts"), Path("/usr/local/share/fonts")),
}
_LIGADAS = re.compile(r"[\u0590-\u08FF\u0900-\u0DFF\u0E00-\u0FFF\u1000-\u109F\u1780-\u17FF\uFB1D-\uFDFF\uFE70-\uFEFF]")
_SEM_ESPACO = re.compile(r"[\u3040-\u30FF\u3400-\u9FFF\uF900-\uFAFF]")


@lru_cache(maxsize=64)
def _caracteres(arquivo: str) -> frozenset[int]:
    """Os caracteres que a fonte desenha, lidos da tabela cmap (formatos 4 e 12, os que importam)."""
    import struct

    dados = Path(arquivo).read_bytes()
    inicio = 0
    if dados[:4] == b"ttcf":
        inicio = struct.unpack(">I", dados[12:16])[0]
    tabelas = {}
    for k in range(struct.unpack(">H", dados[inicio + 4:inicio + 6])[0]):
        nome, _, onde, _ = struct.unpack(">4sIII", dados[inicio + 12 + 16 * k:inicio + 28 + 16 * k])
        tabelas[nome] = onde
    base = tabelas.get(b"cmap")
    if base is None:
        return frozenset()
    achados: set[int] = set()
    for k in range(struct.unpack(">H", dados[base + 2:base + 4])[0]):
        _, _, desvio = struct.unpack(">HHI", dados[base + 4 + 8 * k:base + 12 + 8 * k])
        s = base + desvio
        formato = struct.unpack(">H", dados[s:s + 2])[0]
        if formato == 4:
            n = struct.unpack(">H", dados[s + 6:s + 8])[0] // 2
            fins = struct.unpack(f">{n}H", dados[s + 14:s + 14 + 2 * n])
            comecos = struct.unpack(f">{n}H", dados[s + 16 + 2 * n:s + 16 + 4 * n])
            for a, b in zip(comecos, fins):
                if a != 0xFFFF:
                    achados.update(range(a, b + 1))
        elif formato == 12:
            for g in range(struct.unpack(">I", dados[s + 12:s + 16])[0]):
                a, b, _ = struct.unpack(">III", dados[s + 16 + 12 * g:s + 28 + 12 * g])
                achados.update(range(a, min(b, a + 70000) + 1))
    return frozenset(achados)


def _cobre(arquivo: str, texto: str) -> bool:
    tem = _caracteres(arquivo)
    return all(ord(c) in tem for c in texto if not c.isspace() and unicodedata.category(c) not in ("Cf", "Mn", "Cc"))


@lru_cache(maxsize=1)
def _fontes_do_sistema() -> tuple[str, ...]:
    sistema = "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"
    achadas = []
    for nome in _DO_SISTEMA[sistema]:
        for pasta in _PASTAS_DO_SISTEMA[sistema]:
            direto = pasta / nome
            achado = direto if direto.is_file() else next(iter(pasta.rglob(nome)), None) if pasta.is_dir() and sistema != "win32" else None
            if achado:
                achadas.append(str(achado))
                break
    return tuple(achadas)


@lru_cache(maxsize=2048)
def fonte_para(texto: str, preferida: str) -> str:
    """O arquivo da fonte do estilo ou, se faltar letra nela, a primeira do sistema que tenha todas."""
    propria = str(FONTES / preferida)
    if _cobre(propria, texto):
        return propria
    return next((f for f in _fontes_do_sistema() if _cobre(f, texto)), propria)


@lru_cache(maxsize=256)
def _fonte(arquivo: str, corpo: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(arquivo, corpo)


def liga_as_letras(texto: str) -> bool:
    return bool(_LIGADAS.search(texto))


# --- onde cada palavra fica -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Palavra:
    texto: str
    x: float  # centro, em pixels da tela
    base: float  # linha de base
    largura: float
    linha: int
    indice: int  # posição em `Texto.palavras` (ou na ordem do texto)


@dataclass(frozen=True)
class Disposicao:
    palavras: tuple[Palavra, ...]
    corpo: int
    linhas: tuple[tuple[float, float, float], ...]  # (x inicial, linha de base, largura) de cada linha
    centro: tuple[float, float]
    subida: float  # da linha de base ao alto da maiúscula, já esticada


def _palavras_do_texto(texto: str) -> list[list[str]]:
    """As palavras de cada parágrafo. Japonês e chinês não usam espaço: cada caractere pode começar uma linha."""
    saida = []
    for paragrafo in texto.splitlines() or [texto]:
        pedacos = paragrafo.split()
        if pedacos and any(len(p) > 8 and _SEM_ESPACO.search(p) for p in pedacos):
            pedacos = [c for p in pedacos for c in re.findall(r"[A-Za-z0-9]+|.[、。！？」』）]*", p)]
        if pedacos:
            saida.append(pedacos)
    return saida


def _donas(item: Texto) -> list[int] | None:
    """De que palavra falada é cada pedaço do texto, quando os dois não são divididos igual (japonês e chinês)."""
    pedacos = [p for paragrafo in _palavras_do_texto(item.texto) for p in paragrafo]
    faladas = ["".join(p.texto.split()) for p in item.palavras]
    if not faladas or len(pedacos) == len(faladas) or sum(map(len, pedacos)) != sum(map(len, faladas)):
        return None
    donas, k, ate, posicao = [], 0, len(faladas[0]), 0
    for pedaco in pedacos:
        while posicao >= ate and k + 1 < len(faladas):
            k += 1
            ate += len(faladas[k])
        donas.append(k)
        posicao += len(pedaco)
    return donas


def _medir(texto: str, arquivo: str, corpo: int, entre_letras: float) -> float:
    vezes = AMPLIA if corpo < MIUDA else 1
    return _fonte(fonte_para(texto, arquivo), corpo * vezes).getlength(texto) / vezes + entre_letras * corpo * max(0, len(texto) - 1)


@dataclass(frozen=True)
class Tamanho:
    """O que uma linha de texto ocupa com a letra de altura 1: é só multiplicar pelo corpo."""

    largura: float
    sobe: float  # da linha de base até o ponto mais alto (com acento)
    desce: float  # e até o mais baixo


def medir_linha(texto: str, estilo: str, maiusculas: bool | None = None) -> Tamanho:
    """Para quem monta uma composição com letras de tamanhos diferentes: o tamanho que faz a linha caber num espaço."""
    return _medir_linha(texto, estilo_de(estilo), maiusculas)


@lru_cache(maxsize=4096)
def _medir_linha(texto: str, e: Estilo, maiusculas: bool | None) -> Tamanho:
    corpo = 400
    if e.maiusculas if maiusculas is None else maiusculas:
        texto = texto.upper()
    palavras = [p for paragrafo in _palavras_do_texto(texto) for p in paragrafo]
    if not palavras:
        return Tamanho(0.0, 0.0, 0.0)
    espaco = 0.0 if any(_SEM_ESPACO.search(p) for p in palavras) else e.entre_palavras * corpo
    largura = sum(_medir(p, e.fonte, corpo, e.entre_letras) for p in palavras) + espaco * (len(palavras) - 1)
    caixas = [_fonte(fonte_para(p, e.fonte), corpo).getbbox(p, anchor="ls") for p in palavras]
    return Tamanho(largura / corpo, max(0.0, -min(c[1] for c in caixas)) / corpo, max(0.0, max(c[3] for c in caixas)) / corpo)


def altura_da_maiuscula(estilo: str) -> float:
    return _altura_da_maiuscula(estilo_de(estilo).fonte, 400) / 400


def _quebrar(larguras: list[float], espaco: float, limite: float, q: Quebra | None, desde: int) -> list[tuple[int, int]] | None:
    """As linhas de um parágrafo: o menor número delas e, entre as divisões possíveis, a mais equilibrada, sem deixar
    artigo ou preposição no fim da linha. None: uma palavra sozinha já não cabe."""
    n = len(larguras)
    if max(larguras) > limite:
        return None
    soma = np.concatenate([[0.0], np.cumsum(larguras)])

    def comprimento(i: int, j: int) -> float:
        return soma[j] - soma[i] + espaco * (j - i - 1)

    # poucas[j]: (número de linhas, custo, começo da última linha) para as j primeiras palavras
    alvo = comprimento(0, n)
    poucas: list[tuple[int, float, int]] = [(0, 0.0, 0)]
    for j in range(1, n + 1):
        melhor = None
        for i in range(j - 1, -1, -1):
            usado = comprimento(i, j)
            if usado > limite:
                break
            linhas, custo, _ = poucas[i]
            medio = alvo / max(1, math.ceil(alvo / limite))
            custo += ((usado - medio) / limite) ** 2
            if j < n and q is not None and q.termina_mal(desde + j - 1):
                custo += 0.35
            if melhor is None or (linhas + 1, custo) < melhor[:2]:
                melhor = linhas + 1, custo, i
        poucas.append(melhor)
    partes, j = [], n
    while j:
        i = poucas[j][2]
        partes.append((i, j))
        j = i
    return partes[::-1]


def dispor(item: Texto, largura: int, altura: int, idioma: str = "pt") -> Disposicao:
    """Mede e distribui as palavras na caixa. Se não cabem, a letra diminui até caber (ou até 45% do tamanho)."""
    estilo = estilo_de(item.estilo)
    x, y, w, h = item.caixa.pixels(largura, altura)
    maiusculas = estilo.maiusculas if item.maiusculas is None else item.maiusculas
    texto = item.texto.upper() if maiusculas else item.texto
    paragrafos = _palavras_do_texto(texto)
    todas = [p for paragrafo in paragrafos for p in paragrafo]
    q = Quebra([Falada(p, 0, 0) for p in todas], idioma) if todas else None
    pedido = round((item.tamanho or estilo.corpo) * min(largura, altura))
    sem_espaco = any(_SEM_ESPACO.search(p) for p in todas)
    limite = w - 2 * _folga_da_caixa(estilo, pedido)
    corpo, linhas = pedido, []
    for corpo in range(pedido, max(8, round(pedido * 0.45)) - 1, -max(1, pedido // 40)):
        espaco = 0.0 if sem_espaco else estilo.entre_palavras * corpo
        linhas, desde, coube = [], 0, True
        for paragrafo in paragrafos:
            larguras = [_medir(p, estilo.fonte, corpo, estilo.entre_letras) for p in paragrafo]
            partes = _quebrar(larguras, espaco, limite, q, desde)
            if partes is None:
                coube = False
                partes = [(i, i + 1) for i in range(len(paragrafo))]
            for i, j in partes:
                linhas.append((paragrafo[i:j], larguras[i:j]))
            desde += len(paragrafo)
        if coube and len(linhas) <= max(estilo.linhas, len(paragrafos)) and len(linhas) * estilo.entrelinha * corpo * item.esticada <= h * 1.02:
            break
    espaco = 0.0 if sem_espaco else estilo.entre_palavras * corpo
    passo = estilo.entrelinha * corpo * item.esticada
    subida = _altura_da_maiuscula(estilo.fonte, corpo) * item.esticada
    alto = passo * (len(linhas) - 1) + subida
    base = y + (h - alto) / 2 + subida
    saida, medidas, indice, donas = [], [], 0, _donas(item)
    for n, (palavras, larguras) in enumerate(linhas):
        total = sum(larguras) + espaco * (len(palavras) - 1)
        inicio = {"centro": x + (w - total) / 2, "esquerda": float(x), "direita": x + w - total}[item.alinhar]
        medidas.append((inicio, base + n * passo, total))
        for palavra, tamanho in zip(palavras, larguras):
            saida.append(Palavra(palavra, inicio + tamanho / 2, base + n * passo, tamanho, n, donas[indice] if donas else indice))
            inicio += tamanho + espaco
            indice += 1
    if item.modo == "uma_a_uma" and item.palavras and saida:  # todas no mesmo lugar: a palavra não salta de um lado para o outro
        meio, maior = base + passo * (len(linhas) - 1) / 2, max(p.largura for p in saida)
        no_eixo = {"centro": x + w / 2, "esquerda": float(x), "direita": float(x + w)}[item.alinhar]
        puxa = {"centro": 0.0, "esquerda": 0.5, "direita": -0.5}[item.alinhar]
        saida = [replace(p, x=no_eixo + puxa * p.largura, base=meio, linha=0) for p in saida]
        medidas = [(no_eixo + (puxa - 0.5) * maior, meio, maior)]
    return Disposicao(tuple(saida), corpo, tuple(medidas), (x + w / 2, y + h / 2), subida)


def _folga_da_caixa(estilo: Estilo, corpo: int) -> float:
    """O que o contorno ou o fundo passam da letra."""
    return corpo * (0.34 if estilo.fundo else estilo.contorno)


@lru_cache(maxsize=256)
def _altura_da_maiuscula(arquivo: str, corpo: int) -> float:
    caixa = _fonte(str(FONTES / arquivo), corpo).getbbox("H", anchor="ls")
    return float(-caixa[1])


# --- desenhar as peças ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Peca:
    """Uma imagem com transparência (cor já multiplicada pela opacidade), e onde fica o centro da palavra nela."""

    imagem: np.ndarray  # (h, w, 4) uint8, BGRA pré-multiplicado
    cx: float
    cy: float
    escala: float  # quantas vezes maior que o tamanho na tela


def _pre_multiplicar(imagem: Image.Image) -> np.ndarray:
    pontos = np.asarray(imagem.convert("RGBA")).astype(np.uint16)
    alfa = pontos[..., 3:4]
    cores = (pontos[..., :3] * alfa + 127) // 255
    return np.dstack([cores[..., 2], cores[..., 1], cores[..., 0], pontos[..., 3]]).astype(np.uint8)


def _escrever(desenho: ImageDraw.ImageDraw, x: float, base: float, texto: str, fonte, entre: float, **opcoes) -> None:
    if not entre:
        desenho.text((x, base), texto, font=fonte, anchor="ls", **opcoes)
        return
    for i, letra in enumerate(texto):  # o kerning entra pela medida do pedaço, não de cada letra
        desenho.text((x + fonte.getlength(texto[:i]) + entre * i, base), letra, font=fonte, anchor="ls", **opcoes)


@lru_cache(maxsize=1024)
def _peca(texto: str, arquivo: str, corpo: int, *resto) -> Peca:
    if corpo >= MIUDA or liga_as_letras(texto):
        return _desenhar_peca(texto, arquivo, corpo, *resto)
    import cv2

    alta = _desenhar_peca(texto, arquivo, corpo * AMPLIA, *resto)
    h, w = alta.imagem.shape[:2]
    imagem = cv2.copyMakeBorder(alta.imagem, 0, -h % AMPLIA, 0, -w % AMPLIA, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    imagem = cv2.resize(imagem, (imagem.shape[1] // AMPLIA, imagem.shape[0] // AMPLIA), interpolation=cv2.INTER_AREA)
    # O centro de um ponto grande cai entre os pequenos: meio ponto de diferença.
    return Peca(imagem, (alta.cx + 0.5) / AMPLIA - 0.5, (alta.cy + 0.5) / AMPLIA - 0.5, alta.escala)


def _desenhar_peca(texto: str, arquivo: str, corpo: int, cor: str, contorno: float, cor_do_contorno: str, sombra: float,
          entre_letras: float, camada: str) -> Peca:
    """`camada`: "base" (sombra e contorno), "cara" (a letra) ou "vazada" (só o contorno dela, na cor da letra)."""
    grande = max(8, round(corpo * FOLGA))
    if liga_as_letras(texto):
        mascara = _mascara_do_libass(texto, grande)
        entre = 0.0
    else:
        fonte = _fonte(fonte_para(texto, arquivo), grande)
        entre = entre_letras * grande
    margem = round(grande * (contorno * 1.5 + sombra * 0.35 + 0.12)) + 4
    if liga_as_letras(texto):
        largura = mascara.width
        tela = (largura + 2 * margem, mascara.height + 2 * margem)
        base = margem + round(mascara.height * 0.72)
        letra = Image.new("L", tela, 0)
        letra.paste(mascara, (margem, margem))
    else:
        largura = fonte.getlength(texto) + entre * max(0, len(texto) - 1)
        tela = (math.ceil(largura) + 2 * margem, round(grande * 1.7) + 2 * margem)
        base = margem + round(grande * 1.18)
        letra = Image.new("L", tela, 0)
        _escrever(ImageDraw.Draw(letra), margem, base, texto, fonte, entre, fill=255)
    centro = (margem + largura / 2, float(base))
    if camada == "cara":
        imagem = Image.merge("RGBA", [Image.new("L", tela, c) for c in _luz(cor)] + [letra])
        return Peca(_pre_multiplicar(imagem), *centro, grande / corpo)
    if camada == "vazada":
        import cv2

        lado = 2 * max(1, round(max(contorno, TRACO_DO_VAZADO) * grande / 2)) + 1
        ponta, cheia = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (lado, lado)), np.asarray(letra)
        anel = Image.fromarray(cv2.subtract(cv2.dilate(cheia, ponta), cv2.erode(cheia, ponta)))
        imagem = Image.merge("RGBA", [Image.new("L", tela, c) for c in _luz(cor)] + [anel])
        return Peca(_pre_multiplicar(imagem), *centro, grande / corpo)
    grossa = letra
    traco = round(contorno * grande)
    if traco:
        grossa = Image.new("L", tela, 0)
        if liga_as_letras(texto):
            grossa = letra.filter(ImageFilter.MaxFilter(2 * traco + 1))
        else:
            _escrever(ImageDraw.Draw(grossa), margem, base, texto, fonte, entre, fill=255, stroke_width=traco, stroke_fill=255)
    imagem = Image.new("RGBA", tela, (0, 0, 0, 0))
    if sombra:
        desfeita = grossa.filter(ImageFilter.GaussianBlur(grande * 0.07))
        desfeita = desfeita.point(lambda v: round(v * sombra))
        caida = Image.new("L", tela, 0)
        caida.paste(desfeita, (0, round(grande * 0.05)))
        imagem.putalpha(caida)
    if traco:
        tinta = Image.merge("RGBA", [Image.new("L", tela, c) for c in _luz(cor_do_contorno)] + [grossa])
        imagem = Image.alpha_composite(imagem, tinta)
    return Peca(_pre_multiplicar(imagem), *centro, grande / corpo)


@lru_cache(maxsize=512)
def _peca_esticada(esticada: float, texto: str, arquivo: str, corpo: int, *resto) -> Peca:
    """Desenhada na altura final e apertada na largura: esticar a imagem pronta borraria a letra."""
    if esticada == 1:
        return _peca(texto, arquivo, corpo, *resto)
    import cv2

    alta = _peca(texto, arquivo, max(8, round(corpo * esticada)), *resto)
    h, w = alta.imagem.shape[:2]
    largura = max(1, round(w / esticada))
    jeito = cv2.INTER_AREA if esticada > 1 else cv2.INTER_LINEAR
    return Peca(cv2.resize(alta.imagem, (largura, h), interpolation=jeito), alta.cx * largura / w, alta.cy, alta.escala)


def _mascara_do_libass(texto: str, corpo: int) -> Image.Image:
    """A palavra desenhada pelo libass, que sabe ligar e reordenar as letras. Devolve a máscara recortada no conteúdo."""
    largura, altura = corpo * (len(texto) + 4), corpo * 3
    limpo = texto.replace("\\", "").replace("{", "(").replace("}", ")")
    ass = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {largura}\nPlayResY: {altura}\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, Bold, BorderStyle, Outline, Shadow, Alignment, Encoding\n"
        f"Style: P,Noto Sans,{round(corpo * 1.3)},&H00FFFFFF,-1,1,0,0,5,-1\n\n[Events]\n"
        "Format: Layer, Start, End, Style, Text\n"
        f"Dialogue: 0,0:00:00.00,0:00:10.00,P,{limpo}\n"
    )
    with tempfile.TemporaryDirectory(prefix="clipline-letra-") as pasta:
        (Path(pasta) / "p.ass").write_text(ass, "utf-8")
        feito = subprocess.run(
            [binario("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", f"color=black:s={largura}x{altura}:r=1:d=1,format=gray",
             "-vf", "ass=p.ass", "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
            cwd=pasta, capture_output=True, check=False)
    if feito.returncode or len(feito.stdout) < largura * altura:
        return Image.new("L", (corpo, corpo), 0)
    imagem = Image.fromarray(np.frombuffer(feito.stdout, np.uint8)[:largura * altura].reshape(altura, largura))
    caixa = imagem.getbbox() or (0, 0, corpo, corpo)
    return imagem.crop((caixa[0], round(altura / 2 - corpo * 0.95), caixa[2], round(altura / 2 + corpo * 0.75)))


# --- quadro a quadro --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Estado:
    """Como uma palavra está num quadro."""

    opacidade: float = 1.0
    escala: float = 1.0
    alto: float = 1.0  # só a altura, a partir da linha de base
    dx: float = 0.0
    dy: float = 0.0
    giro: float = 0.0
    desfoque: float = 0.0
    corte: float = 1.0  # quanto da palavra aparece, da esquerda para a direita
    passa: float = 0.0  # 1: ainda atrás da linha, embaixo; 0: no lugar; -1: já saiu por cima
    acesa: float = 0.0


def _entrada(tipo: str, t: float, corpo: int) -> Estado:
    """`t` de 0 a 1: do nada até a palavra no lugar."""
    if t >= 1 or tipo == "nenhuma":
        return Estado()
    solta = 1 - (1 - t) ** 4
    if tipo == "fusao":
        return Estado(opacidade=solta)
    if tipo == "subir":
        return Estado(opacidade=min(1.0, t * 2.2), dy=corpo * 0.55 * (1 - solta))
    if tipo == "pulo":
        return Estado(opacidade=min(1.0, t * 4), escala=0.78 + 0.22 * solta + 0.10 * math.sin(math.pi * min(1, t * 1.15)))
    if tipo == "mola":
        mola = 1 - math.exp(-6 * t) * math.cos(9 * t)
        return Estado(opacidade=min(1.0, t * 5), escala=0.6 + 0.4 * mola)
    if tipo == "revelar":
        return Estado(corte=solta)
    if tipo == "surgir":
        return Estado(passa=1 - solta)
    if tipo == "crescer":
        passa_do_ponto = 1 + 0.10 * math.sin(math.pi * min(1.0, t * 1.2)) * t
        return Estado(alto=max(0.02, solta * passa_do_ponto))
    if tipo == "carimbo":
        return Estado(opacidade=min(1.0, t * 3), escala=1.65 - 0.65 * solta, giro=-4 * (1 - solta))
    if tipo == "desfoque":
        return Estado(opacidade=min(1.0, t * 1.6), desfoque=corpo * 0.22 * (1 - solta), escala=1.06 - 0.06 * solta)
    return Estado()


def estados(item: Texto, disposicao: Disposicao, quadro: int, fps: int) -> list[Estado]:
    """O estado de cada palavra da disposição no quadro `quadro` do item."""
    estilo = estilo_de(item.estilo)
    corpo = disposicao.corpo
    saida_dura = max(1, round((SAIDA_POR_CIMA_S if item.saida == "surgir" else SAIDA_S) * fps))
    resto = item.duracao - 1 - quadro
    apaga, por_cima = 1.0, 0.0
    if item.saida != "nenhuma" and item.duracao > 3 * saida_dura and resto < saida_dura:
        apaga = (resto + 1) / (saida_dura + 1)
        if item.saida == "surgir":
            apaga, por_cima = 1.0, (1 - apaga) ** 3
    saida = []
    escritas = 0
    for p in disposicao.palavras:
        falada = item.palavras[p.indice] if p.indice < len(item.palavras) else None
        espera_a_fala = item.modo in ("uma_a_uma", "acumular") and falada is not None
        # Sem animação de entrada, a frase aparece inteira: palavra pingando só onde alguém pediu.
        # Numa faixa também: a faixa é uma só, e apareceria vazia esperando as últimas palavras.
        inteira = item.entrada == "nenhuma" or (estilo.fundo == "faixa" and item.entrada != "digitar")
        comeca = falada.quadro if espera_a_fala else 0 if inteira else round(p.indice * ATRASO_ENTRE_PALAVRAS * fps)
        if item.entrada == "digitar":
            aparece = (quadro + 1) / fps * LETRAS_POR_SEGUNDO - (0 if espera_a_fala else escritas)
            if espera_a_fala:
                aparece = (quadro - comeca + 1) / fps * LETRAS_POR_SEGUNDO
            escritas += len(p.texto) + 1
            estado = Estado(corte=max(0.0, min(1.0, math.floor(aparece) / max(1, len(p.texto)))))
        else:
            dura = ENTRADA_S.get(item.entrada, 0.0) * fps
            t = 1.0 if dura <= 0 else (quadro - comeca + 1) / dura
            estado = Estado(opacidade=0.0) if quadro < comeca else _entrada(item.entrada, t, corpo)
        if item.modo == "uma_a_uma" and falada is not None:
            seguinte = item.palavras[p.indice + 1].quadro if p.indice + 1 < len(item.palavras) else item.duracao
            if not falada.quadro <= quadro < max(seguinte, falada.quadro + 1):
                estado = Estado(opacidade=0.0)
        if falada is not None and item.modo in ("acesa", "karaoke"):
            acende = max(1.0, ACENDE_S * fps)
            sobe = andamento(quadro + 1, falada.quadro, acende, "sai_rapido")
            if item.modo == "karaoke":
                estado = replace(estado, opacidade=estado.opacidade * (APAGADA + (1 - APAGADA) * sobe), acesa=sobe)
            else:
                seguinte = item.palavras[p.indice + 1].quadro if p.indice + 1 < len(item.palavras) else item.duracao
                desce = andamento(quadro + 1, max(falada.ate, min(seguinte, falada.ate + round(fps * 0.4))), acende, "suave")
                forca = sobe * (1 - desce)
                estado = replace(estado, acesa=forca, escala=estado.escala * (1 + estilo.cresce * forca))
        elif falada is not None and falada.destaque:
            estado = replace(estado, acesa=1.0)
        saida.append(replace(estado, opacidade=estado.opacidade * apaga, passa=-por_cima if por_cima else estado.passa))
    return saida


def palavras_no_tempo(textos: list[str], tempos: list[tuple[int, int]], destaque: set[int] = frozenset()) -> tuple[PalavraNaTela, ...]:
    return tuple(PalavraNaTela(t, a, max(a + 1, b), i in destaque) for i, (t, (a, b)) in enumerate(zip(textos, tempos)))


def _colar(tela: np.ndarray, peca: Peca, x: float, y: float, estado: Estado, giro: float) -> None:
    """A peça na tela, com subpixel: o movimento é liso."""
    import cv2

    opacidade = estado.opacidade
    if opacidade <= 0.004 or estado.corte <= 0 or abs(estado.passa) >= 0.999:
        return
    imagem = peca.imagem
    if estado.passa:
        imagem = _atras_da_linha(imagem, estado.passa)
    if estado.corte < 1:
        imagem = imagem.copy()
        imagem[:, round(imagem.shape[1] * estado.corte):] = 0
    if estado.desfoque > 0.6:
        imagem = cv2.GaussianBlur(imagem, (0, 0), estado.desfoque * peca.escala)
    escala = estado.escala / peca.escala
    h, w = imagem.shape[:2]
    angulo = math.radians(estado.giro + giro)
    a, b = escala * math.cos(angulo), escala * math.sin(angulo)
    c, d = a * estado.alto, b * estado.alto  # o eixo da altura
    x, y = x + estado.dx, y + estado.dy
    cantos = [(a * (u - peca.cx) - d * (v - peca.cy) + x, b * (u - peca.cx) + c * (v - peca.cy) + y)
              for u, v in ((0, 0), (w, 0), (0, h), (w, h))]
    x0 = max(0, math.floor(min(p[0] for p in cantos)))
    y0 = max(0, math.floor(min(p[1] for p in cantos)))
    x1 = min(tela.shape[1], math.ceil(max(p[0] for p in cantos)) + 1)
    y1 = min(tela.shape[0], math.ceil(max(p[1] for p in cantos)) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    matriz = np.float32([[a, -d, x - a * peca.cx + d * peca.cy - x0], [b, c, y - b * peca.cx - c * peca.cy - y0]])
    movida = cv2.warpAffine(
        imagem, matriz, (x1 - x0, y1 - y0), flags=cv2.INTER_AREA if escala < 0.6 else cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    misturar(tela[y0:y1, x0:x1], movida, opacidade)


def _atras_da_linha(imagem: np.ndarray, passa: float) -> np.ndarray:
    """A palavra subindo de trás de uma linha (ou saindo por cima dela): anda dentro do próprio espaço, e o que passa
    da borda não aparece. Feito na peça, e não na tela, vale também para o texto girado."""
    cheias = np.nonzero(imagem[..., 3].any(axis=1))[0]
    if not len(cheias):
        return imagem
    topo, pe = int(cheias[0]), int(cheias[-1]) + 1
    anda = round(abs(passa) * (pe - topo))
    saida = np.zeros_like(imagem)
    if passa > 0:
        saida[topo + anda:pe] = imagem[topo:pe - anda]
    else:
        saida[topo:pe - anda] = imagem[topo + anda:pe]
    return saida


def misturar(alvo: np.ndarray, peca: np.ndarray, opacidade: float = 1.0) -> None:
    """`peca` (BGRA pré-multiplicado) por cima de `alvo` (BGR), no lugar."""
    import cv2

    if opacidade < 0.999:
        peca = cv2.convertScaleAbs(peca, alpha=opacidade)
    resto = cv2.cvtColor(255 - peca[..., 3], cv2.COLOR_GRAY2BGR)
    cv2.add(cv2.multiply(alvo, resto, scale=1 / 255), peca[..., :3], dst=alvo)


def _retangulo(tela: np.ndarray, x0: float, y0: float, x1: float, y1: float, raio: float, cor: str, opacidade: float) -> None:
    largura, altura = max(2, round(x1 - x0)), max(2, round(y1 - y0))
    peca = _caixa_arredondada(largura, altura, max(1, round(min(raio, largura / 2, altura / 2))), cor)
    _colar(tela, Peca(peca, 2, 2, 1.0), x0, y0, Estado(opacidade=opacidade), 0.0)


@lru_cache(maxsize=512)
def _caixa_arredondada(largura: int, altura: int, raio: int, cor: str) -> np.ndarray:
    vezes = 3
    grande = Image.new("L", ((largura + 4) * vezes, (altura + 4) * vezes), 0)
    ImageDraw.Draw(grande).rounded_rectangle(
        (2 * vezes, 2 * vezes, (largura + 2) * vezes - 1, (altura + 2) * vezes - 1), raio * vezes, fill=255)
    mascara = grande.resize((largura + 4, altura + 4), Image.LANCZOS)
    return _pre_multiplicar(Image.merge("RGBA", [Image.new("L", mascara.size, c) for c in _luz(cor)] + [mascara]))


class Letreiro:
    """Um item de texto pronto para desenhar em qualquer quadro."""

    def __init__(self, item: Texto, largura: int, altura: int, fps: int, idioma: str = "pt"):
        self.item, self.fps = item, fps
        self.estilo = estilo_de(item.estilo)
        self.disposicao = dispor(item, largura, altura, idioma)
        self.cor = item.cor or self.estilo.cor
        self.destaque = item.cor_de_destaque or self.estilo.destaque
        self.fundo = item.fundo or (self.destaque if self.estilo.fundo == "palavra" else self.estilo.cor_do_fundo)
        x, y = item.ancora or (item.caixa.x + item.caixa.w / 2, item.caixa.y + item.caixa.h / 2)
        self.ancora, self.tela = (x * largura, y * altura), (largura, altura)

    def _andar(self, quadro: int) -> Olhar:
        """O movimento do bloco. Para os lados, ele só anda: a folga que uma imagem precisa ter não faz sentido aqui."""
        agora = olhar(self.item.movimento, quadro, self.item.duracao, self.fps)
        return replace(agora, zoom=1.0) if self.item.movimento.tipo in ("esquerda", "direita", "subir", "descer") else agora

    def _pecas(self, palavra: Palavra, acesa: float) -> tuple[Peca | None, Peca, Peca | None, float]:
        e, corpo = self.estilo, self.disposicao.corpo

        def desenhada(cor: str, camada: str) -> Peca:
            return _peca_esticada(self.item.esticada, palavra.texto, e.fonte, corpo, cor, e.contorno, e.cor_do_contorno, e.sombra,
                                  e.entre_letras, camada)

        if self.item.vazado:
            return None, desenhada(self.destaque if acesa > 0.5 else self.cor, "vazada"), None, acesa
        base = desenhada(self.cor, "base") if e.contorno or e.sombra else None
        cara = desenhada(self.cor, "cara")
        viva = cor_do_texto(self.fundo) if e.fundo == "palavra" else self.destaque
        outra = desenhada(viva, "cara") if acesa > 0.01 else None
        return base, cara, outra, acesa

    def desenhar(self, tela: np.ndarray, quadro: int) -> None:
        agora = estados(self.item, self.disposicao, quadro, self.fps)
        anda = self._andar(quadro)
        corpo, estilo, giro = self.disposicao.corpo, self.estilo, self.item.giro + anda.giro
        subida = self.disposicao.subida
        (ax, ay), zoom = self.ancora, anda.zoom
        mx, my = anda.dx * self.tela[0], anda.dy * self.tela[1]

        def retangulo(x0: float, y0: float, x1: float, y1: float, raio: float, opacidade: float) -> None:
            _retangulo(tela, ax + (x0 - ax) * zoom + mx, ay + (y0 - ay) * zoom + my, ax + (x1 - ax) * zoom + mx,
                       ay + (y1 - ay) * zoom + my, raio * zoom, self.fundo, opacidade)

        if estilo.fundo == "faixa":
            for n, (x, base, largura) in enumerate(self.disposicao.linhas):
                da_linha = [(e.opacidade, p) for e, p in zip(agora, self.disposicao.palavras) if p.linha == n]
                forca = max((o for o, _ in da_linha), default=0.0)
                if self.item.modo in ("uma_a_uma", "acumular") and forca:  # a faixa cresce com as palavras, e não espera vazia
                    ditas = [(o, p) for o, p in da_linha if o > 0]
                    x = fim = ditas[0][1].x - ditas[0][1].largura / 2
                    for o, p in ditas:
                        fim += (p.x + p.largura / 2 - fim) * o
                    largura = fim - x
                sobra, alto = corpo * 0.34, corpo * 0.36
                retangulo(x - sobra, base - subida - alto, x + largura + sobra, base + alto, corpo * 0.24, forca * 0.88)
        elif estilo.fundo == "palavra":
            for e, p in zip(agora, self.disposicao.palavras):
                if e.acesa > 0.02 and e.opacidade > 0:
                    sobra, alto = corpo * 0.18, corpo * 0.24
                    cresce = 0.9 + 0.1 * e.acesa
                    retangulo(p.x - (p.largura / 2 + sobra) * cresce, p.base - subida - alto,
                              p.x + (p.largura / 2 + sobra) * cresce, p.base + alto, corpo * 0.2, e.acesa * e.opacidade)
        cx, cy = self.disposicao.centro
        cosseno, seno = math.cos(math.radians(giro)), math.sin(math.radians(giro))
        lugares = []
        for e, p in zip(agora, self.disposicao.palavras):
            dx, dy = p.x - cx, p.base - cy
            x, y = cx + dx * cosseno - dy * seno, cy + dx * seno + dy * cosseno
            if e.escala != 1:  # cresce a partir do meio da letra, e não da linha de base
                y += (e.escala - 1) * subida / 2
            lugares.append((ax + (x - ax) * zoom + mx, ay + (y - ay) * zoom + my))
        if zoom != 1:
            agora = [replace(e, escala=e.escala * zoom) for e in agora]
        pecas = [self._pecas(p, e.acesa) if e.opacidade > 0 else None for e, p in zip(agora, self.disposicao.palavras)]
        for feito, e, (x, y) in zip(pecas, agora, lugares):
            if feito and feito[0] is not None and not (estilo.fundo == "palavra" and e.acesa > 0.5):
                _colar(tela, feito[0], x, y, e, giro)
        for feito, e, (x, y) in zip(pecas, agora, lugares):
            if feito:
                _colar(tela, feito[1], x, y, e, giro)
                if feito[2] is not None:
                    _colar(tela, feito[2], x, y, replace(e, opacidade=e.opacidade * feito[3]), giro)

    def caixa_do_texto(self) -> tuple[float, float, float, float]:
        """O retângulo que as letras ocupam, em pixels: (x0, y0, x1, y1)."""
        corpo = self.disposicao.corpo
        subida = self.disposicao.subida
        folga = _folga_da_caixa(self.estilo, corpo)
        linhas = self.disposicao.linhas
        return (min(x for x, _, _ in linhas) - folga, linhas[0][1] - subida - folga,
                max(x + w for x, _, w in linhas) + folga, linhas[-1][1] + corpo * 0.25 + folga)
