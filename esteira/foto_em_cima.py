"""A imagem na parte de cima da tela e quem fala embaixo (`[imagens] disposicao = "dividida"`).

Durante a imagem, o plano do episódio dá lugar ao "apoio" (`quadro.plano_de_apoio`): a mesma pessoa, na parte de baixo. A
legenda vai para a emenda, como nas duas pessoas empilhadas. A ideia de manter quem fala na tela, com a legenda na emenda,
vem do guia do herk-edit-kit (MIT); o código é daqui.
"""

from collections.abc import Sequence
from pathlib import Path

from PIL import Image, ImageFilter

from esteira.cartao import TOPO_TEXTO
from esteira.planos import Plano
from esteira.quadro import ALTURA, ALTURA_DE_CIMA, LARGURA, Fonte, plano_de_apoio
from esteira.receita import ImagemNoVideo

DIVIDIDA = "dividida"
QUADROS = 30
DOBRO = 2  # a imagem é composta no dobro do tamanho: o movimento lento não treme nem amacia
ZOOM = 1.06  # do começo ao fim da imagem
PERDA_MAXIMA = 0.35  # cortar mais que isso da foto esconde o assunto: aí ela entra inteira
MARGEM_DA_FOTO = 36  # px em volta da foto inteira; maior que o que o ZOOM come
TOPO_DO_TEXTO, BASE_DO_TEXTO = 130, 780  # entre as abas do aplicativo e a legenda
DETALHE_DO_DESFOQUE = 1.2  # diferença média entre pixels vizinhos; a cópia desfocada fica abaixo disso
FAIXA_MINIMA = 40  # px
PROPORCOES = (16 / 9, 3 / 2, 4 / 3, 1)  # as de quase toda foto

Caixa = tuple[float, float, float, float]  # x0, y0, x1, y1 em frações da foto


def e_dividida(imagem: ImagemNoVideo) -> bool:
    return imagem.disposicao == DIVIDIDA


def na_grade(tempo: float) -> float:
    """O tempo no quadro mais próximo: a troca da imagem e a do plano de baixo caem no mesmo quadro."""
    return round(tempo * QUADROS) / QUADROS


def abrir_espaco(
    segmentos: list[tuple[float, float, Plano]], imagens: Sequence[ImagemNoVideo], fonte: Fonte
) -> list[tuple[float, float, Plano]]:
    """Os segmentos com quem fala embaixo durante cada imagem dividida. Sem imagem assim, os mesmos segmentos."""
    trocas = [(na_grade(i.inicio), na_grade(i.fim)) for i in imagens if e_dividida(i)]
    if not trocas:
        return segmentos
    prontos: list[tuple[float, float, Plano]] = []
    tempo = 0.0
    for de, ate, plano in segmentos:
        cortes = sorted({de, ate, *(de + t - tempo for troca in trocas for t in troca if tempo < t < tempo + ate - de)})
        for a, b in zip(cortes, cortes[1:]):
            meio = tempo + (a + b) / 2 - de
            coberto = any(inicio <= meio < fim for inicio, fim in trocas)
            prontos.append((a, b, plano_de_apoio(plano, fonte) if coberto else plano))
        tempo += ate - de
    return prontos


def miolo(imagem: Image.Image, tipo: str = "") -> Image.Image:
    """A foto de verdade dentro do arquivo de 1080x1920 que a esteira gravou.

    A foto horizontal foi gravada numa faixa nítida no meio dela mesma desfocada (`imagens.preparar_foto`); o cartão de
    notícia tem a logo em cima e o texto a partir de TOPO_TEXTO."""
    import numpy as np

    if imagem.size != (LARGURA, ALTURA):
        return imagem
    cinza = np.asarray(imagem.convert("L")).astype(np.int16)
    if tipo == "noticia":
        linhas = np.nonzero(cinza[TOPO_TEXTO:].max(axis=1) > 60)[0]
        return imagem.crop((0, TOPO_TEXTO, LARGURA, TOPO_TEXTO + int(linhas[-1]) + 12)) if len(linhas) else imagem
    detalhe = np.abs(np.diff(cinza, axis=1)).mean(axis=1)
    nitidas = np.nonzero(detalhe >= DETALHE_DO_DESFOQUE)[0]
    if not len(nitidas):
        return imagem
    limite = min(int(nitidas[0]), ALTURA - 1 - int(nitidas[-1]))
    if limite < FAIXA_MINIMA:
        return imagem
    # A foto pode ter céu liso na borda: a emenda com o desfoque é o maior degrau igual em cima e embaixo.
    degraus = np.abs(np.diff(cinza, axis=0)).mean(axis=1)
    candidatos = [min(degraus[y - 1], degraus[ALTURA - y - 1]) for y in range(1, limite + 1)]
    melhor = max(range(len(candidatos)), key=candidatos.__getitem__) + 1
    if candidatos[melhor - 1] >= 2:
        topo = melhor
    else:  # borda lisa e igual ao desfoque: a menor proporção comum em que todo o detalhe cabe
        topo = max((t for t in ((ALTURA - round(LARGURA / p)) // 2 for p in PROPORCOES) if t <= limite), default=limite)
    return imagem.crop((0, topo, LARGURA, ALTURA - topo))


def _onde_ha_detalhe(foto: Image.Image) -> float:
    """O centro horizontal do que há de detalhe na foto, de 0 a 1."""
    import numpy as np

    cinza = np.asarray(foto.convert("L").resize((160, 120))).astype(np.int16)
    colunas = np.abs(np.diff(cinza, axis=1)).sum(axis=0).astype(float)
    return float((colunas * np.arange(len(colunas))).sum() / max(colunas.sum(), 1) / len(colunas))


def _corte(foto: Image.Image, rostos: list[Caixa]) -> tuple[int, int, int, int] | None:
    """O pedaço da foto que cobre a parte de cima, com os rostos dentro. None: perderia demais; mostre inteira."""
    largura, altura = foto.size
    alvo = LARGURA / ALTURA_DE_CIMA
    proporcao = largura / altura
    if 1 - min(proporcao, alvo) / max(proporcao, alvo) > PERDA_MAXIMA:
        return None
    w, h = (round(altura * alvo), altura) if proporcao > alvo else (largura, round(largura / alvo))
    if rostos:
        x0, y0 = min(r[0] for r in rostos), min(r[1] for r in rostos)
        x1, y1 = max(r[2] for r in rostos), max(r[3] for r in rostos)
        if (x1 - x0) * largura > 0.94 * w or (y1 - y0) * altura > 0.9 * h:
            return None
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    else:
        cx, cy = _onde_ha_detalhe(foto), 0.42  # o assunto de uma foto vertical costuma estar acima do meio
    x = min(max(round(cx * largura - w / 2), 0), largura - w)
    y = min(max(round(cy * altura - h / 2), 0), altura - h)
    return x, y, x + w, y + h


def _inteira(foto: Image.Image, tela: tuple[int, int]) -> Image.Image:
    """A foto inteira sobre ela mesma desfocada e mais escura."""
    from PIL import ImageEnhance, ImageOps

    pequena = ImageOps.fit(foto, (tela[0] // 8, tela[1] // 8), Image.Resampling.LANCZOS)
    fundo = pequena.filter(ImageFilter.GaussianBlur(9)).resize(tela, Image.Resampling.BICUBIC)
    fundo = ImageEnhance.Brightness(fundo).enhance(0.62)
    margem = MARGEM_DA_FOTO * DOBRO
    escala = min((tela[0] - 2 * margem) / foto.width, (tela[1] - 2 * margem) / foto.height)
    frente = foto.resize((round(foto.width * escala), round(foto.height * escala)), Image.Resampling.LANCZOS)
    fundo.paste(frente, ((tela[0] - frente.width) // 2, (tela[1] - frente.height) // 2))
    return fundo


def _cartao(texto: Image.Image, tela: tuple[int, int]) -> Image.Image:
    """O texto do cartão de notícia, inteiro, entre as abas do aplicativo e a legenda."""
    alto = (BASE_DO_TEXTO - TOPO_DO_TEXTO) * DOBRO
    escala = min(tela[0] / texto.width, alto / texto.height)
    frente = texto.resize((round(texto.width * escala), round(texto.height * escala)), Image.Resampling.LANCZOS)
    quadro = Image.new("RGB", tela, texto.getpixel((2, 2)))
    quadro.paste(frente, ((tela[0] - frente.width) // 2, TOPO_DO_TEXTO * DOBRO + (alto - frente.height) // 2))
    return quadro


def _achar_rostos(foto: Image.Image) -> list[Caixa]:
    """Os rostos da foto; nenhum se o modelo não está no computador."""
    import numpy as np

    from esteira import rostos

    if not (rostos.MODELOS / rostos.MODELO_DETECTOR).is_file():
        return []
    pequena = foto.copy()
    pequena.thumbnail((640, 640))
    largura, altura = pequena.size
    achados = rostos._detector_opencv(reconhecer=False)(np.asarray(pequena))
    caixas = [(x / largura, (y - 0.3 * h) / altura, (x + w) / largura, (y + h) / altura) for (x, y, w, h), _, _ in achados]
    maior = max((c[3] - c[1] for c in caixas), default=0)
    return [c for c in caixas if c[3] - c[1] >= 0.5 * maior]


def compor(arquivo: Path, tipo: str, saida: Path, achar_rostos=_achar_rostos) -> Path:
    """A parte de cima da tela, no DOBRO do tamanho: a foto cobrindo tudo, a foto inteira ou o cartão."""
    tela = (LARGURA * DOBRO, ALTURA_DE_CIMA * DOBRO)
    with Image.open(arquivo) as aberta:
        foto = miolo(aberta.convert("RGB"), tipo)
    if tipo == "noticia":
        quadro = _cartao(foto, tela)
    else:
        corte = _corte(foto, achar_rostos(foto))
        quadro = foto.crop(corte).resize(tela, Image.Resampling.LANCZOS) if corte else _inteira(foto, tela)
    quadro.save(saida)
    return saida


def filtro_da_foto(entrada: int, saida: str, ordem: int, imagem: ImagemNoVideo) -> str:
    """A foto composta, com aproximação lenta na posição par e afastamento na ímpar, no tamanho da parte de cima."""
    inicio, fim = na_grade(imagem.inicio), na_grade(imagem.fim)
    passo = f"{ZOOM - 1:.4f}*in/{max(round((fim - inicio) * QUADROS) - 1, 1)}"
    z = f"(1+{passo})" if ordem % 2 == 0 else f"({ZOOM}-{passo})"
    x0, y0, x1, y1 = f"W/2-W/2/{z}", f"H/2-H/2/{z}", f"W/2+W/2/{z}", f"H/2+H/2/{z}"
    return (
        f"[{entrada}:v]format=yuv444p,perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{y1}':x3='{x1}':y3='{y1}'"
        f":interpolation=linear:eval=frame,scale={LARGURA}:{ALTURA_DE_CIMA}:flags=area:out_range=tv,setsar=1,format=yuv420p,"
        f"setpts=PTS-STARTPTS+{inicio:.3f}/TB[{saida}]"
    )


def colar(fundo: str, foto: str, saida: str, imagem: ImagemNoVideo) -> str:
    """Do quadro do começo ao último antes do fim: nem um quadro sem foto, nem um com a foto sobrando."""
    inicio, fim = na_grade(imagem.inicio) - 0.5 / QUADROS, na_grade(imagem.fim) - 0.5 / QUADROS
    return f"[{fundo}][{foto}]overlay=0:0:enable='between(t,{inicio:.3f},{fim:.3f})':eof_action=pass[{saida}]"
