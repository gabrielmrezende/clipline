from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

PROPORCAO_TELA_CHEIA = 1.5
LARGURA = 1080
ALTURA = 1920
DESFOQUE = 40
QUALIDADE_JPEG = 90
FOLGA = 0.04  # de cada lado da janela: o zoom de 8% enquanto a foto está na tela come isto
ROSTO_NA_TELA = 0.20  # altura do rosto que se procura, em fração da tela
ALTURA_DO_ROSTO = 0.38  # onde o centro do rosto fica, de cima para baixo: longe dos botões e do texto dos aplicativos
AMPLIACAO_MAXIMA = 2.0  # além disto a foto ampliada fica borrada
MAIOR_DOWNLOAD = 3840  # a largura da maior versão que se baixa
Caixa = tuple[float, float, float, float]


def preparar_foto(origem: Path, saida: Path, recorte: Caixa | None = None) -> Path:
    """Foto vertical cobre a tela; horizontal ou quadrada fica inteira sobre ela mesma desfocada.

    `recorte` (de `recorte_do_assunto`): a parte da foto que cobre a tela, em vez das duas regras acima."""
    with Image.open(origem) as aberta:
        foto = ImageOps.exif_transpose(aberta).convert("RGB")
    tela = (LARGURA, ALTURA)
    if recorte is not None:
        x0, y0, x1, y1 = recorte
        pedaco = (round(x0 * foto.width), round(y0 * foto.height), round(x1 * foto.width), round(y1 * foto.height))
        final = ImageOps.fit(foto.crop(pedaco), tela, Image.Resampling.LANCZOS)
    elif foto.height / foto.width >= PROPORCAO_TELA_CHEIA:
        final = ImageOps.fit(foto, tela, Image.Resampling.LANCZOS)
    else:
        final = ImageOps.fit(foto, tela, Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(DESFOQUE))
        altura = round(LARGURA * foto.height / foto.width)
        frente = foto.resize((LARGURA, altura), Image.Resampling.LANCZOS)
        final.paste(frente, (0, (ALTURA - altura) // 2))
    final.save(saida, "JPEG", quality=QUALIDADE_JPEG)
    return Path(saida)


def _cabeca(rosto: Caixa) -> Caixa:
    """O detector marca da testa ao queixo, de orelha a orelha; a cabeça inteira, com cabelo e queixo, é maior."""
    x, y, largura, altura = rosto
    return x - 0.2 * largura, y - 0.45 * altura, x + 1.2 * largura, y + 1.2 * altura


def recorte_do_assunto(
    largura: int, altura: int, rostos: list[Caixa], onde: Caixa | None = None, pessoa: bool = False,
) -> Caixa | None:
    """A janela 9:16 da foto que guarda o assunto inteiro, em frações da foto. None: não cabe, e a foto vai inteira.

    `rostos`: (x, y, largura, altura), o principal primeiro. `onde`: a caixa do assunto (x0, y0, x1, y1), quando ele não
    é um rosto. A janela nunca corta uma cabeça ao meio: anda para o lado ou desiste."""
    if largura <= 0 or altura <= 0:
        return None
    cabecas = [_cabeca(r) for r in rostos]
    proporcao = (LARGURA / ALTURA) * altura / largura  # a largura da janela para cada fração de altura
    maior = min(1.0, 1.0 / proporcao)
    if rostos and (pessoa or not onde):
        x, y, largura_do_rosto, altura_do_rosto = rostos[0]
        assunto, outras = cabecas[0], cabecas[1:]
        centro, topo, desejado = x + largura_do_rosto / 2, y + altura_do_rosto / 2, altura_do_rosto / ROSTO_NA_TELA
        onde_na_janela = ALTURA_DO_ROSTO
    elif onde:
        assunto, outras = onde, []
        centro, topo, desejado, onde_na_janela = (onde[0] + onde[2]) / 2, (onde[1] + onde[3]) / 2, maior, 0.5
    else:
        return None
    pixels = altura * min(1.0, MAIOR_DOWNLOAD / largura)
    alto = min(maior, max(desejado, ALTURA / AMPLIACAO_MAXIMA / pixels))
    largo = alto * proporcao
    esquerda = _encaixar(centro - largo / 2, largo, assunto[0], assunto[2])
    acima = _encaixar(topo - alto * onde_na_janela, alto, assunto[1], assunto[3])
    if esquerda is None or acima is None:
        return None
    esquerda = _sem_cortar(esquerda, largo, assunto, outras)
    return None if esquerda is None else tuple(round(v, 4) for v in (esquerda, acima, esquerda + largo, acima + alto))


def _encaixar(inicio: float, tamanho: float, de: float, ate: float) -> float | None:
    """O começo da janela mais perto de `inicio` que guarda o trecho [de, ate] com a folga do zoom; None se não cabe.

    Na borda da foto não há o que dar de folga: vale o que a foto tem."""
    folga = tamanho * FOLGA
    menor, maior = max(0.0, min(1.0 - tamanho, ate + folga - tamanho)), min(1.0 - tamanho, max(0.0, de - folga))
    return None if menor > maior + 1e-9 else min(max(inicio, menor), maior)


def _sem_cortar(inicio: float, largo: float, assunto: Caixa, outras: list[Caixa]) -> float | None:
    """Desloca a janela para nenhuma outra cabeça ficar pela metade; None se não há lugar assim."""
    def serve(x: float) -> bool:
        fim = x + largo
        inteiras = all(c[2] <= x + 1e-6 or c[0] >= fim - 1e-6 or (c[0] >= x and c[2] <= fim) for c in outras)
        return inteiras and _encaixar(x, largo, assunto[0], assunto[2]) == x

    lugares = [inicio, *(p for c in outras for p in (c[2], c[0] - largo, c[0], c[2] - largo))]
    return next((p for p in sorted(lugares, key=lambda p: abs(p - inicio)) if serve(p)), None)


def prefixo_tempo(segundos: float) -> str:
    """72.4 -> "0112" (minutos e segundos do início no corte.mp4)."""
    minutos, resto = divmod(int(segundos), 60)
    return f"{minutos:02d}{resto:02d}"
