"""A imagem na parte de cima da tela e quem fala embaixo (`[imagens] disposicao = "dividida"`).

Durante a imagem, o plano do episódio dá lugar ao "apoio" (`quadro.plano_de_apoio`): a mesma pessoa, na parte de baixo. No
vídeo deitado a imagem fica à esquerda e a pessoa à direita (`Tela.apoio`). Daqui também sai a imagem que cobre a tela toda
nos vídeos que não são em pé (`na_tela_toda`): os arquivos de imagens-sugeridas/ são sempre 9:16. A
legenda vai para a emenda, como nas duas pessoas empilhadas. A ideia de manter quem fala na tela, com a legenda na emenda,
vem do guia do herk-edit-kit (MIT); o código é daqui.
"""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from esteira.cartao import ARQUIVO_FONTE, TOPO_TEXTO
from esteira.modelos import Cue
from esteira.pedidos import IMAGEM_MAXIMA, IMAGEM_MINIMA
from esteira.planos import Plano
from esteira.quadro import ALTURA, ALTURA_DE_CIMA, LARGURA, Fonte, plano_de_apoio
from esteira.receita import ImagemNoVideo
from esteira.tela import VERTICAL, Tela

DIVIDIDA = "dividida"
QUADROS = 30
DOBRO = 2  # a imagem é composta no dobro do tamanho: o movimento lento não treme nem amacia
ZOOM = 1.06  # do começo ao fim da imagem
PERDA_MAXIMA = 0.35  # sem saber onde está o assunto, cortar mais que isso o esconde: aí a foto entra inteira
PERDA_COM_ASSUNTO = 0.62  # sabendo onde ele está, até uma foto 9:16 cobre a parte de cima
CABE_DE_LADO, CABE_DE_PE = 0.94, 0.9  # quanto do pedaço o assunto ocupa, para o ZOOM não comer a borda dele
FAIXA_FINA = 1.12  # um pedaço só isto maior que a tela deixaria um fio de desfoque na borda, com cara de defeito
MARGEM_DA_FOTO = 36  # px em volta da foto inteira; maior que o que o ZOOM come
AMPLIAR_NA_JANELA = 1.6  # a foto pequena fica menor na tela, e não borrada
FUNDO_DA_JANELA = 0.5  # a luz do fundo: é a mesma foto, e sem escurecer a janela não se destaca
TOPO_DO_TEXTO, BASE_DO_TEXTO = 130, 780  # entre as abas do aplicativo e a legenda
DETALHE_DO_DESFOQUE = 1.2  # diferença média entre pixels vizinhos; a cópia desfocada fica abaixo disso
FAIXA_MINIMA = 40  # px
PROPORCOES = (16 / 9, 3 / 2, 4 / 3, 1)  # as de quase toda foto

# Segundos até a troca de tela da legenda mais próxima. A foto não entra bem depois da palavra que ela mostra.
ENTRA_ANTES, ENTRA_DEPOIS = 1.5, 0.4
SAI_ANTES, SAI_DEPOIS = 1.5, 1.5

Caixa = tuple[float, float, float, float]  # x0, y0, x1, y1 em frações da foto


def e_dividida(imagem: ImagemNoVideo) -> bool:
    return imagem.disposicao == DIVIDIDA


def na_grade(tempo: float) -> float:
    """O tempo no quadro mais próximo: a troca da imagem e a do plano de baixo caem no mesmo quadro."""
    return round(tempo * QUADROS) / QUADROS


def com_a_legenda(imagens: Sequence[ImagemNoVideo], telas: Sequence[Cue], duracao: float) -> list[ImagemNoVideo]:
    """As imagens divididas entram e saem na troca de tela da legenda. Ela muda de lugar junto com a imagem: no meio de
    uma frase, pulava da parte de baixo para a emenda. Sem troca de tela por perto, a imagem fica no tempo pedido."""

    def trocas(tempo: float, antes: float, depois: float) -> list[float]:
        dentro = next((c for c in telas if c.inicio + 1 / QUADROS < tempo < c.fim - 1 / QUADROS), None)
        pontas = [dentro.inicio, dentro.fim] if dentro else []
        return sorted((p for p in pontas if tempo - antes <= p <= tempo + depois), key=lambda p: abs(p - tempo))

    prontas: list[ImagemNoVideo] = []
    livre = 0.0
    em_ordem = sorted(imagens, key=lambda i: i.inicio)
    for imagem, seguinte in zip(em_ordem, [*em_ordem[1:], None]):
        if e_dividida(imagem):
            ate = min(duracao, seguinte.inicio if seguinte else duracao)
            inicio = next((p for p in trocas(imagem.inicio, ENTRA_ANTES, ENTRA_DEPOIS) if p >= livre), imagem.inicio)
            fim = next((p for p in trocas(imagem.fim, SAI_ANTES, SAI_DEPOIS)
                        if p <= ate and IMAGEM_MINIMA <= p - inicio <= IMAGEM_MAXIMA + 1), imagem.fim)
            if (inicio, fim) != (imagem.inicio, imagem.fim) and fim - inicio >= IMAGEM_MINIMA:
                imagem = replace(imagem, inicio=inicio, fim=fim, pedido=[imagem.inicio, imagem.fim])
        prontas.append(imagem)
        livre = imagem.fim
    return prontas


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


def _juntas(caixas: Sequence[Caixa]) -> Caixa:
    return (min(c[0] for c in caixas), min(c[1] for c in caixas), max(c[2] for c in caixas), max(c[3] for c in caixas))


def _corte(
    foto: Image.Image, rostos: list[Caixa], onde: Caixa | None = None, tela: tuple[int, int] = (LARGURA, ALTURA_DE_CIMA),
) -> tuple[int, int, int, int]:
    """O pedaço da foto que vai para a parte de cima: o que a cobre, se o assunto cabe nele; senão, o menor que tem o
    assunto inteiro. Sem saber qual é o assunto, a foto toda, se cobrir a tela custasse demais dela.

    O assunto é a caixa `onde`, de quem olhou a foto, com os rostos se couberem juntos; sem ela, os rostos."""
    largura, altura = foto.size
    alvo = tela[0] / tela[1]
    proporcao = largura / altura
    perda = 1 - min(proporcao, alvo) / max(proporcao, alvo)
    w, h = (round(altura * alvo), altura) if proporcao > alvo else (largura, round(largura / alvo))
    assuntos = [_juntas([onde, *rostos]), onde] if onde else [_juntas(rostos)] if rostos else []
    if assuntos:
        x0, y0, x1, y1 = next(
            (a for a in assuntos if (a[2] - a[0]) * largura <= CABE_DE_LADO * w and (a[3] - a[1]) * altura <= CABE_DE_PE * h),
            assuntos[0])
        if proporcao > alvo:
            preciso = max((x1 - x0) * largura / CABE_DE_LADO, (1 - PERDA_COM_ASSUNTO) * largura)
            w = w if preciso <= FAIXA_FINA * w else min(largura, round(preciso))
        else:
            preciso = max((y1 - y0) * altura / CABE_DE_PE, (1 - PERDA_COM_ASSUNTO) * altura)
            h = h if preciso <= FAIXA_FINA * h else min(altura, round(preciso))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    elif perda > PERDA_MAXIMA:
        return 0, 0, largura, altura
    else:
        cx, cy = _onde_ha_detalhe(foto), 0.42  # o assunto de uma foto vertical costuma estar acima do meio
    x = min(max(round(cx * largura - w / 2), 0), largura - w)
    y = min(max(round(cy * altura - h / 2), 0), altura - h)
    return x, y, x + w, y + h


def _inteira(foto: Image.Image, tela: tuple[int, int], margem: int = MARGEM_DA_FOTO) -> Image.Image:
    """A foto inteira sobre ela mesma desfocada e mais escura."""
    pequena = ImageOps.fit(foto, (tela[0] // 8, tela[1] // 8), Image.Resampling.LANCZOS)
    fundo = pequena.filter(ImageFilter.GaussianBlur(9)).resize(tela, Image.Resampling.BICUBIC)
    fundo = ImageEnhance.Brightness(fundo).enhance(0.62)
    margem *= DOBRO
    escala = min((tela[0] - 2 * margem) / foto.width, (tela[1] - 2 * margem) / foto.height)
    frente = foto.resize((round(foto.width * escala), round(foto.height * escala)), Image.Resampling.LANCZOS)
    fundo.paste(frente, ((tela[0] - frente.width) // 2, (tela[1] - frente.height) // 2))
    return fundo


def _cartao(texto: Image.Image, tela: tuple[int, int], topo: int = TOPO_DO_TEXTO * DOBRO, base: int = BASE_DO_TEXTO * DOBRO) -> Image.Image:
    """O texto do cartão de notícia, inteiro, entre as abas do aplicativo e a legenda."""
    alto = base - topo
    escala = min(tela[0] / texto.width, alto / texto.height)
    frente = texto.resize((round(texto.width * escala), round(texto.height * escala)), Image.Resampling.LANCZOS)
    quadro = Image.new("RGB", tela, texto.getpixel((2, 2)))
    quadro.paste(frente, ((tela[0] - frente.width) // 2, topo + (alto - frente.height) // 2))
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


def compor(
    arquivo: Path, tipo: str, saida: Path, achar_rostos=_achar_rostos, onde: Sequence[float] | None = None,
    baixada: bool = False, do_video: Tela = VERTICAL,
) -> Path:
    """A parte de cima da tela, no DOBRO do tamanho: a foto cobrindo tudo, a foto inteira sobre o desfoque ou o cartão.

    `baixada`: o arquivo é a foto como veio, e não a tela de 1080x1920 que a esteira gravou."""
    tela = tuple(lado * DOBRO for lado in do_video.apoio[0].tamanho)
    with Image.open(arquivo) as aberta:
        foto = aberta.convert("RGB") if baixada else miolo(aberta.convert("RGB"), tipo)
    if tipo == "noticia":
        # Com a legenda na emenda de baixo, a fonte da notícia precisa de mais espaço embaixo que no painel do lado.
        base = 0.86 if do_video.deitada else 0.77
        quadro = _cartao(foto, tela) if do_video.em_pe else _cartao(foto, tela, 2 * MARGEM_DA_FOTO * DOBRO, round(base * tela[1]))
    else:
        corte = _corte(foto, achar_rostos(foto), tuple(onde) if onde else None, tela)
        pedaco = foto.crop(corte)
        cobre = abs(pedaco.width * tela[1] - pedaco.height * tela[0]) <= 2 * max(tela)  # a menos do arredondamento
        margem = MARGEM_DA_FOTO if pedaco.size == foto.size else 0  # o pedaço já tem folga em volta do assunto
        quadro = pedaco.resize(tela, Image.Resampling.LANCZOS) if cobre else _inteira(pedaco, tela, margem)
    quadro.save(saida)
    return saida


def _da_baixada(pasta: Path, imagem: ImagemNoVideo) -> Path | None:
    """A foto como foi baixada, se o arquivo dela em imagens-sugeridas/ ainda é o que a esteira gravou."""
    original = Path(pasta) / imagem.original
    ainda = imagem.original and original.is_file() and original.stat().st_mtime_ns >= imagem.modificado_ns
    return original if ainda else None


def da_imagem(pasta: Path, imagem: ImagemNoVideo, saida: Path, tela: Tela = VERTICAL) -> Path:
    """A parte de cima para uma imagem do corte."""
    original = _da_baixada(pasta, imagem)
    if original:
        return compor(original, imagem.tipo, saida, onde=imagem.onde, baixada=True, do_video=tela)
    return compor(Path(pasta) / imagem.arquivo, imagem.tipo, saida, do_video=tela)


def na_tela_toda(pasta: Path, imagem: ImagemNoVideo, saida: Path, tela: Tela, topo_da_legenda: int) -> Path:
    """A imagem cobrindo a tela de um vídeo que não é em pé."""
    original = _da_baixada(pasta, imagem)
    return encher(original or Path(pasta) / imagem.arquivo, imagem.tipo, saida, tela, topo_da_legenda,
                  imagem.onde if original else None, baixada=original is not None)


def encher(
    arquivo: Path, tipo: str, saida: Path, tela: Tela, topo_da_legenda: int, onde: Sequence[float] | None = None,
    baixada: bool = False, achar_rostos=_achar_rostos,
) -> Path:
    """A foto cobrindo a tela, quando isso não custa um pedaço grande dela nem o assunto; senão, inteira numa janela sobre
    ela mesma escura, acima da legenda. O cartão de notícia vai sempre inteiro."""
    with Image.open(arquivo) as aberta:
        foto = aberta.convert("RGB") if baixada else miolo(aberta.convert("RGB"), tipo)
    if tipo == "noticia":
        quadro = _cartao(foto, tela.tamanho, 2 * MARGEM_DA_FOTO, topo_da_legenda - MARGEM_DA_FOTO)
    else:
        pedaco = foto.crop(_corte(foto, achar_rostos(foto), tuple(onde) if onde else None, tela.tamanho))
        cobre = abs(pedaco.width * tela.altura - pedaco.height * tela.largura) <= 2 * max(tela.tamanho)
        quadro = pedaco.resize(tela.tamanho, Image.Resampling.LANCZOS) if cobre else _numa_janela(foto, tela, topo_da_legenda)
    quadro.save(saida)
    return saida


def _numa_janela(foto: Image.Image, tela: Tela, base: int) -> Image.Image:
    livre = base - 2 * MARGEM_DA_FOTO
    escala = min((tela.largura - 2 * MARGEM_DA_FOTO) / foto.width, livre / foto.height, AMPLIAR_NA_JANELA)
    frente = foto.resize((round(foto.width * escala), round(foto.height * escala)), Image.Resampling.LANCZOS)
    pequena = ImageOps.fit(foto, (tela.largura // 8, tela.altura // 8), Image.Resampling.LANCZOS)
    fundo = pequena.filter(ImageFilter.GaussianBlur(9)).resize(tela.tamanho, Image.Resampling.BICUBIC)
    fundo = ImageEnhance.Brightness(fundo).enhance(FUNDO_DA_JANELA)
    fundo.paste(frente, ((tela.largura - frente.width) // 2, MARGEM_DA_FOTO + (livre - frente.height) // 2))
    return fundo


def _previa_no_formato(foto: Path, saida: Path, onde: Sequence[float] | None, tela: Tela) -> Path:
    da_foto, de_quem_fala = tela.apoio
    compor(foto, "foto", saida, onde=onde, baixada=True, do_video=tela)
    with Image.open(saida) as aberta:
        pronta = aberta.convert("RGB").resize(da_foto.tamanho, Image.Resampling.LANCZOS)
    quadro = Image.new("RGB", tela.tamanho, (58, 58, 62))
    quadro.paste(pronta, (da_foto.x, da_foto.y))
    desenho, meio, legenda = ImageDraw.Draw(quadro), tela.largura // 2, tela.altura_da_legenda
    desenho.rounded_rectangle((meio - 300, legenda, meio + 300, legenda + 90), 20, fill=(0, 0, 0))
    fonte = ImageFont.truetype(str(ARQUIVO_FONTE), 44)
    centro = (de_quem_fala.x + de_quem_fala.largura / 2, de_quem_fala.y + de_quem_fala.altura * 0.4)
    for onde_vai, texto in (((meio, legenda + 45), "aqui vai a legenda"), (centro, "aqui fica quem fala")):
        desenho.text(onde_vai, texto, font=fonte, fill=(235, 235, 235), anchor="mm")
    quadro.save(saida)
    return saida


def previa(foto: Path, saida: Path, onde: Sequence[float] | None = None, tela: Tela = VERTICAL) -> Path:
    """A tela do corte com esta foto, para quem escolhe: ela em cima, a legenda na emenda e o lugar de quem fala."""
    if not tela.em_pe:
        return _previa_no_formato(foto, saida, onde, tela)
    compor(foto, "foto", saida, onde=onde, baixada=True)
    with Image.open(saida) as aberta:
        de_cima = aberta.convert("RGB").resize((LARGURA, ALTURA_DE_CIMA), Image.Resampling.LANCZOS)
    tela = Image.new("RGB", (LARGURA, ALTURA), (58, 58, 62))
    tela.paste(de_cima, (0, 0))
    desenho = ImageDraw.Draw(tela)
    desenho.rounded_rectangle((140, ALTURA_DE_CIMA - 60, LARGURA - 140, ALTURA_DE_CIMA + 60), 20, fill=(0, 0, 0))
    fonte = ImageFont.truetype(str(ARQUIVO_FONTE), 56)
    for y, texto in ((ALTURA_DE_CIMA, "aqui vai a legenda"), ((ALTURA_DE_CIMA + ALTURA) // 2, "aqui fica quem fala")):
        desenho.text((LARGURA / 2, y), texto, font=fonte, fill=(235, 235, 235), anchor="mm")
    tela.save(saida)
    return saida


def filtro_da_foto(entrada: int, saida: str, ordem: int, imagem: ImagemNoVideo, tela: Tela = VERTICAL) -> str:
    """A foto composta, com aproximação lenta na posição par e afastamento na ímpar, no tamanho da parte de cima.

    Ela começa um quadro antes, escondida: o `concat` arredonda o tempo de cada trecho para baixo, e o quadro da troca
    passava antes de ela chegar. Quem a mostra na hora certa é o `colar`."""
    inicio, fim = na_grade(imagem.inicio), na_grade(imagem.fim)
    passo = f"{ZOOM - 1:.4f}*in/{max(round((fim - inicio) * QUADROS) - 1, 1)}"
    z = f"(1+{passo})" if ordem % 2 == 0 else f"({ZOOM}-{passo})"
    x0, y0, x1, y1 = f"W/2-W/2/{z}", f"H/2-H/2/{z}", f"W/2+W/2/{z}", f"H/2+H/2/{z}"
    return (
        f"[{entrada}:v]format=yuv444p,perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{y1}':x3='{x1}':y3='{y1}'"
        f":interpolation=linear:eval=frame,scale={tela.apoio[0].largura}:{tela.apoio[0].altura}:flags=area:out_range=tv,setsar=1,format=yuv420p,"
        f"setpts=PTS-STARTPTS+{max(0, inicio - 1 / QUADROS):.3f}/TB[{saida}]"
    )


def colar(fundo: str, foto: str, saida: str, imagem: ImagemNoVideo) -> str:
    """Do quadro do começo ao último antes do fim: nem um quadro sem foto, nem um com a foto sobrando."""
    inicio, fim = na_grade(imagem.inicio) - 0.5 / QUADROS, na_grade(imagem.fim) - 0.5 / QUADROS
    return f"[{fundo}][{foto}]overlay=0:0:enable='between(t,{inicio:.3f},{fim:.3f})':eof_action=pass[{saida}]"
