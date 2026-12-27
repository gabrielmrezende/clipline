from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from esteira import config, idiomas
from esteira.caminhos import FONTES, LOGO
from esteira.midia import ErroMidia

LARGURA = 1080
ALTURA = 1920
MARGEM = 80
LARGURA_TEXTO = LARGURA - 2 * MARGEM
ALTURA_TEXTO = 1000
TOPO_TEXTO = 620
TAMANHOS = range(96, 31, -4)
ARQUIVO_FONTE = FONTES / "Montserrat-Bold.ttf"


def linha_fonte(veiculo: str, data: str, idioma: str | None = None) -> str:
    idioma = idioma or config.atual().transcricao_idioma
    return f"{idiomas.texto_fixo(idioma, 'fonte')}: {veiculo}, {data}"


def _quebrar(texto: str, fonte: ImageFont.FreeTypeFont) -> list[str]:
    linhas: list[str] = []
    atual = ""
    for palavra in texto.split():
        tentativa = f"{atual} {palavra}".strip()
        if fonte.getlength(tentativa) <= LARGURA_TEXTO:
            atual = tentativa
        else:
            linhas.append(atual)
            atual = palavra
    return linhas + [atual]


def ajustar_manchete(manchete: str) -> tuple[list[str], ImageFont.FreeTypeFont]:
    for tamanho in TAMANHOS:
        fonte = ImageFont.truetype(str(ARQUIVO_FONTE), tamanho)
        linhas = _quebrar(manchete, fonte)
        if len(linhas) * tamanho * 1.25 <= ALTURA_TEXTO and all(
            fonte.getlength(l) <= LARGURA_TEXTO for l in linhas
        ):
            return linhas, fonte
    return linhas, fonte


def gerar_sobreposicao(saida: Path) -> Path:
    """Logo no topo e "SIGA @arroba" embaixo, em fundo transparente: vai por cima do vídeo de encerramento.

    Um dos dois pode faltar."""
    arroba, altura_da_logo = config.atual().arroba, 0
    if not arroba and not LOGO.is_file():
        raise ErroMidia(f"sem logo ({LOGO}) nem [canal] arroba: não há o que pôr por cima do encerramento")
    imagem = Image.new("RGBA", (LARGURA, ALTURA), (0, 0, 0, 0))
    if LOGO.is_file():
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((500, 500))
        imagem.alpha_composite(logo, ((LARGURA - logo.width) // 2, 70))
        altura_da_logo = logo.height + 30
    if arroba:  # sem arroba no clipline.toml, só a logo
        desenho = ImageDraw.Draw(imagem)
        siga = idiomas.texto_fixo(config.atual().transcricao_idioma, "siga") + " "
        for tamanho in range(66, 29, -4):  # arroba comprida encolhe para caber
            fonte = ImageFont.truetype(str(ARQUIVO_FONTE), tamanho)
            largura = fonte.getlength(siga + arroba)
            if largura <= LARGURA_TEXTO:
                break
        x = (LARGURA - largura) / 2
        y = 70 + altura_da_logo
        desenho.text((x, y), siga, font=fonte, fill=config.atual().cor, stroke_width=3, stroke_fill="#000000")
        desenho.text(
            (x + fonte.getlength(siga), y), arroba, font=fonte, fill="#FFFFFF",
            stroke_width=3, stroke_fill="#000000",
        )
    imagem.save(saida)
    return Path(saida)


def gerar_cartao(manchete: str, veiculo: str, data: str, saida: Path) -> Path:
    imagem = Image.new("RGB", (LARGURA, ALTURA), "#000000")
    if LOGO.exists():
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((560, 560))
        imagem.paste(logo, ((LARGURA - logo.width) // 2, 120), logo)

    desenho = ImageDraw.Draw(imagem)
    linhas, fonte = ajustar_manchete(manchete)
    y = TOPO_TEXTO
    for linha in linhas:
        desenho.text((MARGEM, y), linha, font=fonte, fill="#FFFFFF")
        y += int(fonte.size * 1.25)
    menor = ImageFont.truetype(str(ARQUIVO_FONTE), 36)
    desenho.text((MARGEM, y + 40), linha_fonte(veiculo, data), font=menor, fill="#B8C4D6")
    imagem.save(saida, format="PNG")
    return Path(saida)
