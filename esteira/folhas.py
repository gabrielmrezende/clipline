import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from esteira.cartao import ARQUIVO_FONTE
from esteira.wikimedia import Candidata

COLUNAS = 3
LINHAS = 2  # no mínimo; uma terceira aparece com mais de 6 fotos
MAXIMO_DE_LINHAS = 3
CELULA = 400
LEGENDA = 156
MARGEM = 8
ALTURA_CABECALHO = 80
LARGURA_FOLHA = COLUNAS * CELULA
ALTURA_FOLHA = ALTURA_CABECALHO + LINHAS * (CELULA + LEGENDA)
MAXIMO_AUTOR = 45
LINHAS_DA_DESCRICAO = 2
QUALIDADE_JPEG = 85
FUNDO = (24, 24, 24)
CINZA = (90, 90, 90)
BRANCO = (255, 255, 255)
DESTAQUE = (230, 40, 40)
QUASE_QUADRADA = 0.08  # diferença entre os lados


def _fonte(tamanho: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(ARQUIVO_FONTE), tamanho)


def _truncar(texto: str, maximo: int) -> str:
    return texto if len(texto) <= maximo else texto[: maximo - 1].rstrip() + "…"


def _texto_ajustado(desenho: ImageDraw.ImageDraw, texto: str, tamanho: int, largura: int) -> ImageFont.FreeTypeFont:
    fonte = _fonte(tamanho)
    while tamanho > 10 and desenho.textlength(texto, font=fonte) > largura:
        tamanho -= 1
        fonte = _fonte(tamanho)
    return fonte


def _caber(desenho: ImageDraw.ImageDraw, texto: str, fonte: ImageFont.FreeTypeFont, largura: int) -> str:
    while texto and desenho.textlength(texto, font=fonte) > largura:
        texto = texto[:-2].rstrip("…") + "…" if len(texto) > 2 else ""
    return texto


def _abrir_miniatura(caminho: Path | None) -> Image.Image | None:
    if caminho is None:
        return None
    try:
        with Image.open(caminho) as original:
            miniatura = original.convert("RGB")
    except (OSError, ValueError):
        return None
    miniatura.thumbnail((CELULA - 2 * MARGEM, CELULA - 2 * MARGEM))
    return miniatura


def _orientacao(candidata: Candidata) -> str:
    if abs(candidata.altura - candidata.largura) <= QUASE_QUADRADA * max(candidata.altura, candidata.largura):
        return "quadrada"
    return "vertical" if candidata.altura > candidata.largura else "horizontal"


def _descricao(desenho: ImageDraw.ImageDraw, texto: str, fonte: ImageFont.FreeTypeFont, largura: int) -> list[str]:
    """A descrição em até LINHAS_DA_DESCRICAO linhas; o que não cabe termina em reticências."""
    linhas, palavras = [""], texto.split()
    for i, palavra in enumerate(palavras):
        junto = f"{linhas[-1]} {palavra}".strip()
        if desenho.textlength(junto, font=fonte) <= largura:
            linhas[-1] = junto
        elif len(linhas) < LINHAS_DA_DESCRICAO:
            linhas.append(palavra)
        else:
            linhas[-1] += "…"
            break
    return linhas


def _legenda(numero: int, candidata: Candidata) -> list[str]:
    return [
        f"{numero} · {_orientacao(candidata)} · {candidata.data or 'sem data'}",
        _truncar(candidata.autor, MAXIMO_AUTOR),
        candidata.licenca,
    ]


def _desenhar_celula(folha: Image.Image, desenho: ImageDraw.ImageDraw, indice: int, candidata: Candidata, caminho: Path | None) -> None:
    x = (indice % COLUNAS) * CELULA
    y = ALTURA_CABECALHO + (indice // COLUNAS) * (CELULA + LEGENDA)
    miniatura = _abrir_miniatura(caminho)
    if miniatura is None:
        desenho.rectangle((x + MARGEM, y + MARGEM, x + CELULA - MARGEM - 1, y + CELULA - MARGEM - 1), fill=CINZA)
        fonte = _fonte(26)
        texto = "sem miniatura"
        desenho.text((x + CELULA / 2, y + CELULA / 2), texto, font=fonte, fill=BRANCO, anchor="mm")
    else:
        folha.paste(miniatura, (x + (CELULA - miniatura.width) // 2, y + (CELULA - miniatura.height) // 2))
    desenho.rectangle((x + 8, y + 8, x + 78, y + 78), fill=DESTAQUE)
    desenho.text((x + 43, y + 43), str(indice + 1), font=_fonte(52), fill=BRANCO, anchor="mm")
    orientacao, autor, licenca = _legenda(indice + 1, candidata)
    desenho.text((x + 10, y + CELULA + 4), orientacao, font=_fonte(24), fill=BRANCO)
    for linha, texto in enumerate((autor, licenca)):
        fonte = _texto_ajustado(desenho, texto, 20, CELULA - 20)
        desenho.text((x + 10, y + CELULA + 36 + linha * 26), texto, font=fonte, fill=(200, 200, 200))
    fonte = _fonte(18)
    for linha, texto in enumerate(_descricao(desenho, candidata.descricao, fonte, CELULA - 20)):
        desenho.text((x + 10, y + CELULA + 92 + linha * 24), _caber(desenho, texto, fonte, CELULA - 20), font=fonte, fill=(235, 220, 160))


def montar_folha(titulo: str, candidatas: list[Candidata], miniaturas: list[Path | None], saida: Path) -> Path:
    linhas = min(MAXIMO_DE_LINHAS, max(LINHAS, math.ceil(len(candidatas) / COLUNAS)))
    folha = Image.new("RGB", (LARGURA_FOLHA, ALTURA_CABECALHO + linhas * (CELULA + LEGENDA)), FUNDO)
    desenho = ImageDraw.Draw(folha)
    cabecalho = _texto_ajustado(desenho, titulo, 34, LARGURA_FOLHA - 40)
    desenho.text((20, ALTURA_CABECALHO / 2), titulo, font=cabecalho, fill=BRANCO, anchor="lm")
    if not candidatas:
        desenho.text((LARGURA_FOLHA / 2, ALTURA_FOLHA / 2), "nenhuma", font=_fonte(60), fill=BRANCO, anchor="mm")
    for indice, candidata in enumerate(candidatas[: COLUNAS * linhas]):
        caminho = miniaturas[indice] if indice < len(miniaturas) else None
        _desenhar_celula(folha, desenho, indice, candidata, caminho)
    saida.parent.mkdir(parents=True, exist_ok=True)
    folha.save(saida, "JPEG", quality=QUALIDADE_JPEG)
    return saida


def montar_quadros(titulo: str, quadros: list[Path], saida: Path) -> Path:
    """As fotos escolhidas de um momento já como vão aparecer na tela, lado a lado."""
    altura = CELULA * 16 // 9
    folha = Image.new("RGB", (LARGURA_FOLHA, ALTURA_CABECALHO + altura + MARGEM), FUNDO)
    desenho = ImageDraw.Draw(folha)
    fonte = _texto_ajustado(desenho, titulo, 34, LARGURA_FOLHA - 40)
    desenho.text((20, ALTURA_CABECALHO / 2), titulo, font=fonte, fill=BRANCO, anchor="lm")
    for i, caminho in enumerate(quadros[:COLUNAS]):
        with Image.open(caminho) as quadro:
            pequeno = quadro.convert("RGB").resize((CELULA - 2 * MARGEM, altura - 2 * MARGEM))
        folha.paste(pequeno, (i * CELULA + MARGEM, ALTURA_CABECALHO + MARGEM))
        desenho.rectangle((i * CELULA + 8, ALTURA_CABECALHO + 8, i * CELULA + 78, ALTURA_CABECALHO + 78), fill=DESTAQUE)
        desenho.text((i * CELULA + 43, ALTURA_CABECALHO + 43), str(i + 1), font=_fonte(52), fill=BRANCO, anchor="mm")
    saida.parent.mkdir(parents=True, exist_ok=True)
    folha.save(saida, "JPEG", quality=QUALIDADE_JPEG)
    return saida
