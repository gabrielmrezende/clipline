import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from esteira import aparencia, config, fala, idiomas
from esteira.caminhos import FONTES, LOGO
from esteira.midia import ErroMidia
from esteira.tela import VERTICAL, Tela

LARGURA = 1080
ALTURA = 1920
MARGEM = 80
LARGURA_TEXTO = LARGURA - 2 * MARGEM
ALTURA_TEXTO = 1000
TOPO_TEXTO = 620
TAMANHOS = range(96, 31, -4)
ARQUIVO_FONTE = FONTES / "Montserrat-Bold.ttf"


def linha_fonte(veiculo: str, data: str, idioma: str | None = None) -> str:
    idioma = idioma or fala.idioma()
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


def gerar_sobreposicao(saida: Path, tela: Tela = VERTICAL) -> Path:
    """Logo no topo e "SIGA @arroba" embaixo, em fundo transparente: vai por cima do vídeo de encerramento.

    Um dos dois pode faltar."""
    arroba, altura_da_logo = config.atual().arroba, 0
    if not arroba and not LOGO.is_file():
        raise ErroMidia(f"sem logo ({LOGO}) nem [canal] arroba: não há o que pôr por cima do encerramento")
    imagem = Image.new("RGBA", tela.tamanho, (0, 0, 0, 0))
    lado = 500 if tela.em_pe else round(0.28 * tela.altura)
    if LOGO.is_file():
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((lado, lado))
        imagem.alpha_composite(logo, ((tela.largura - logo.width) // 2, 70))
        altura_da_logo = logo.height + 30
    if arroba:  # sem arroba no clipline.toml, só a logo
        desenho = ImageDraw.Draw(imagem)
        siga = idiomas.texto_fixo(fala.idioma(), "siga") + " "
        for tamanho in range(66, 29, -4):  # arroba comprida encolhe para caber
            fonte = ImageFont.truetype(str(ARQUIVO_FONTE), tamanho)
            largura = fonte.getlength(siga + arroba)
            if largura <= LARGURA_TEXTO:
                break
        x = (tela.largura - largura) / 2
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


# --- o gancho escrito na tela nos primeiros segundos --------------------------------------------------------------

GANCHO_MAXIMO = 60  # caracteres; mais que isto ninguém lê em 3 segundos
FOLGA_DA_SOMBRA = 26  # pixels de folga em volta do cartão, para a sombra


@dataclass(frozen=True)
class EstiloDoCartao:
    fonte: str
    maiusculas: bool
    tamanhos: range
    entrelinha: float
    respiro: tuple[int, int]  # dos lados, e em cima e embaixo


CARTOES = {
    "bloco": EstiloDoCartao("Anton-Regular.ttf", True, range(82, 41, -4), 1.33, (24, 0)),
    "papel": EstiloDoCartao("Montserrat-ExtraBold.ttf", False, range(66, 35, -2), 1.22, (40, 30)),
    "vidro": EstiloDoCartao("Inter-SemiBold.ttf", False, range(62, 35, -2), 1.26, (40, 30)),
}


def texto_do_gancho(texto: str) -> str:
    """Numa linha, sem o ponto final (o "?" e o "!" ficam)."""
    return re.sub(r"(?<!\.)\.$", "", " ".join(texto.split()))


def linhas_do_gancho(
    texto: str, fonte: ImageFont.FreeTypeFont, largura: float, idioma: str, em_tres: bool = False,
) -> list[str] | None:
    """O gancho em uma ou duas linhas parecidas, sem terminar em artigo ou preposição. None: não cabe. `em_tres`: numa
    coluna estreita, três linhas de letra grande se leem melhor que duas de letra pequena."""
    if fonte.getlength(texto) <= largura:
        return [texto]
    palavras, presas = texto.split(), idiomas.quebra(idioma).presas
    opcoes = []
    for corte in range(1, len(palavras)):
        linhas = [" ".join(palavras[:corte]), " ".join(palavras[corte:])]
        medidas = [fonte.getlength(linha) for linha in linhas]
        if max(medidas) <= largura:
            feio = palavras[corte - 1].casefold() in presas
            opcoes.append((abs(medidas[0] - medidas[1]) + 0.35 * largura * feio, linhas))
    if opcoes or not em_tres:
        return min(opcoes)[1] if opcoes else None
    for a in range(1, len(palavras) - 1):
        for b in range(a + 1, len(palavras)):
            linhas = [" ".join(palavras[:a]), " ".join(palavras[a:b]), " ".join(palavras[b:])]
            medidas = [fonte.getlength(linha) for linha in linhas]
            if max(medidas) <= largura:
                feio = sum(palavras[corte - 1].casefold() in presas for corte in (a, b))
                opcoes.append((max(medidas) - min(medidas) + 0.35 * largura * feio, linhas))
    return min(opcoes)[1] if opcoes else None


def _arrumar(
    texto: str, estilo: EstiloDoCartao, largura: float, idioma: str, tela: Tela = VERTICAL,
) -> tuple[list[str], ImageFont.FreeTypeFont]:
    for tamanho in estilo.tamanhos:
        fonte = ImageFont.truetype(str(FONTES / estilo.fonte), round(tamanho * tela.letra_do_gancho))
        linhas = linhas_do_gancho(texto, fonte, largura - 2 * estilo.respiro[0], idioma, tela.ao_lado)
        if linhas:
            return linhas, fonte
    raise ValueError(f"o gancho não cabe em duas linhas: \"{texto}\"")


def desenhar_gancho(texto: str, cartao: str, cor: str, largura: int, idioma: str, tela: Tela = VERTICAL) -> Image.Image:
    """O cartão, com a sombra, em fundo transparente. A imagem tem FOLGA_DA_SOMBRA pixels a mais de cada lado."""
    estilo = CARTOES[cartao]
    texto = texto_do_gancho(texto)
    linhas, fonte = _arrumar(texto.upper() if estilo.maiusculas else texto, estilo, largura, idioma, tela)
    if cartao == "bloco":
        return _com_sombra(_cartao_em_blocos(linhas, fonte, estilo, cor))
    return _com_sombra(_cartao_inteiro(linhas, fonte, estilo, cartao, cor))


def _altura_da_maiuscula(fonte: ImageFont.FreeTypeFont) -> tuple[int, int]:
    _, topo, _, base = fonte.getbbox("H")
    return topo, base


def _escrever_linha(desenho: ImageDraw.ImageDraw, x: float, meio: float, linha: str, fonte, cor: str) -> None:
    """A linha com o meio das maiúsculas em `meio`: é o que o olho vê como centro."""
    topo, base = _altura_da_maiuscula(fonte)
    desenho.text((x, round(meio - (topo + base) / 2)), linha, font=fonte, fill=cor)


def _cartao_em_blocos(linhas: list[str], fonte, estilo: EstiloDoCartao, cor: str) -> Image.Image:
    """Uma tarja na cor do canal atrás de cada linha."""
    lado, passo = estilo.respiro[0], round(fonte.size * estilo.entrelinha)
    larguras = [round(fonte.getlength(linha)) + 2 * lado for linha in linhas]
    imagem = Image.new("RGBA", (max(larguras), passo * len(linhas)), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(imagem)
    raio, escrita = round(0.16 * fonte.size), aparencia.cor_do_texto(cor)
    for n, (linha, w) in enumerate(zip(linhas, larguras)):
        x = (imagem.width - w) // 2
        desenho.rounded_rectangle((x, n * passo, x + w - 1, (n + 1) * passo - 1), raio, fill=cor)
    for n, (linha, w) in enumerate(zip(linhas, larguras)):
        _escrever_linha(desenho, (imagem.width - w) // 2 + lado, (n + 0.5) * passo, linha, fonte, escrita)
    return imagem


def _cartao_inteiro(linhas: list[str], fonte, estilo: EstiloDoCartao, cartao: str, cor: str) -> Image.Image:
    """Um cartão só: branco ("papel") ou escuro e quase opaco, com um filete na cor do canal ("vidro")."""
    lado, borda = estilo.respiro
    passo = round(fonte.size * estilo.entrelinha)
    topo, base = _altura_da_maiuscula(fonte)
    filete = 10 if cartao == "vidro" else 0
    larguras = [fonte.getlength(linha) for linha in linhas]
    largura = round(max(larguras)) + 2 * lado + filete
    altura = base - topo + passo * (len(linhas) - 1) + 2 * borda
    fundo, escrita = ("#FFFFFF", aparencia.PRETO) if cartao == "papel" else ((11, 11, 15, 222), "#FFFFFF")
    imagem = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    mascara = Image.new("L", (largura * 4, altura * 4), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, largura * 4 - 1, altura * 4 - 1), 4 * (28 if cartao == "papel" else 18), fill=255)
    mascara = mascara.resize((largura, altura), Image.LANCZOS)
    cheio = Image.new("RGBA", (largura, altura), fundo)
    if filete:
        ImageDraw.Draw(cheio).rectangle((0, 0, filete - 1, altura), fill=aparencia.cor_acesa(cor, aparencia.PRETO, 4.5))
    cheio.putalpha(ImageChops.multiply(cheio.getchannel("A"), mascara))
    imagem.alpha_composite(cheio)
    desenho = ImageDraw.Draw(imagem)
    for n, (linha, w) in enumerate(zip(linhas, larguras)):
        x = filete + lado if filete else (largura - w) / 2
        _escrever_linha(desenho, x, borda + (base - topo) / 2 + n * passo, linha, fonte, escrita)
    return imagem


def _com_sombra(cartao: Image.Image) -> Image.Image:
    tamanho = (cartao.width + 2 * FOLGA_DA_SOMBRA, cartao.height + 2 * FOLGA_DA_SOMBRA)
    forma = Image.new("L", tamanho, 0)
    forma.paste(cartao.getchannel("A").point(lambda v: v * 95 // 255), (FOLGA_DA_SOMBRA, FOLGA_DA_SOMBRA + 6))
    sombra = Image.new("RGBA", tamanho, (0, 0, 0, 0))
    sombra.putalpha(forma.filter(ImageFilter.GaussianBlur(11)))
    sombra.alpha_composite(cartao, (FOLGA_DA_SOMBRA, FOLGA_DA_SOMBRA))
    return sombra
