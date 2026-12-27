"""Um quadro da timeline: cada imagem no seu lugar, com foco, movimento, transição e máscara, e o texto por cima."""

import math
from collections.abc import Callable
from functools import lru_cache

import numpy as np

from esteira.aparencia import rgb
from esteira.estudio import cor
from esteira.estudio.letreiro import misturar
from esteira.estudio.linha import Linha, Mascara, Transicao, Visual
from esteira.estudio.movimento import andamento, caixa_no_quadro, foco_no_quadro, olhar, pulso_na_batida

DESFOQUE_DO_FUNDO = 0.035  # do fundo desfocado, em fração da largura
ESCURO_DO_FUNDO = 0.62  # o fundo desfocado escurece: quem manda é a imagem inteira, no meio


def _bgr(texto: str) -> tuple[int, int, int]:
    r, g, b = rgb(texto)
    return b, g, r


def _bgra(texto: str) -> tuple[int, int, int, int]:
    """"#rrggbb" ou "#rrggbbaa": os dois últimos dizem quanto a cor cobre o que está embaixo."""
    return *_bgr(texto), int(texto[7:9], 16) if len(texto) == 9 else 255


@lru_cache(maxsize=32)
def _lisa(texto: str, largura: int, altura: int) -> tuple[np.ndarray, np.ndarray | None]:
    """(cor, opacidade) de uma cor lisa ou de um degradê, com ruído fino contra as faixas.

    "#a": uma cor. "#a,#b": de cima para baixo. "#a,#b,redondo": do meio para as bordas. "#a,#b,mancha": igual,
    e já é a segunda cor quando chega às bordas. "#a,#b,de_lado": da esquerda para a direita."""
    cores = [c.strip() for c in texto.split(",")]
    if len(cores) == 1:
        *cor_dela, opaca = _bgra(cores[0])
        return np.full((altura, largura, 3), cor_dela, np.uint8), None if opaca == 255 else np.full((altura, largura), opaca, np.uint8)
    if cores[2:] == ["redondo"]:
        y, x = np.ogrid[-1:1:altura * 1j, -1:1:largura * 1j]
        lado = max(largura, altura)
        t = np.sqrt((x * largura / lado) ** 2 + (y * altura / lado) ** 2).astype(np.float32)
        t = np.clip(t / math.hypot(largura / lado, altura / lado) * 1.15, 0, 1)[..., None]
        t = t * t * (3 - 2 * t)
    elif cores[2:] == ["mancha"]:
        y, x = np.ogrid[-1:1:altura * 1j, -1:1:largura * 1j]
        t = np.clip(np.sqrt(x ** 2 + y ** 2).astype(np.float32), 0, 1)[..., None]
        t = t * t * (3 - 2 * t)
    elif cores[2:] == ["de_lado"]:
        t = np.repeat(np.linspace(0, 1, largura, dtype=np.float32)[None, :, None], altura, axis=0)
        t = t * t * (3 - 2 * t)
    else:
        t = np.linspace(0, 1, altura, dtype=np.float32)[:, None, None]
    a, b = np.float32(_bgra(cores[0])), np.float32(_bgra(cores[1]))
    ruido = np.random.default_rng(7).uniform(-0.5, 0.5, (altura, largura, 1)).astype(np.float32)
    pontos = np.clip(np.round(a + (b - a) * t + ruido), 0, 255).astype(np.uint8)
    return pontos[..., :3].copy(), None if a[3] == b[3] == 255 else pontos[..., 3].copy()


def fundo(linha: Linha, largura: int, altura: int) -> np.ndarray:
    return _lisa(linha.fundo, largura, altura)[0].copy()


def _borrado(imagem: np.ndarray, largura: int, altura: int) -> np.ndarray:
    """A própria imagem cobrindo a caixa, desfocada e escura. Encolher antes deixa o desfoque barato."""
    import cv2

    h, w = imagem.shape[:2]
    pequeno_w, pequeno_h = max(8, largura // 12), max(8, altura // 12)
    escala = max(pequeno_w / w, pequeno_h / h)
    menor = cv2.resize(imagem[..., :3], (max(pequeno_w, round(w * escala)), max(pequeno_h, round(h * escala))), interpolation=cv2.INTER_AREA)
    y, x = (menor.shape[0] - pequeno_h) // 2, (menor.shape[1] - pequeno_w) // 2
    menor = cv2.GaussianBlur(menor[y:y + pequeno_h, x:x + pequeno_w], (0, 0), max(1.0, pequeno_w * DESFOQUE_DO_FUNDO * 1.6))
    return cv2.convertScaleAbs(cv2.resize(menor, (largura, altura), interpolation=cv2.INTER_CUBIC), alpha=ESCURO_DO_FUNDO)


def _efeito(transicao: Transicao, t: float, largura: int, altura: int) -> tuple[float, float, float, float, float]:
    """(opacidade, dx, dy, escala, borrão) de quem entra, com t de 0 (fora) a 1 (no lugar)."""
    falta = 1 - t
    if transicao.tipo == "fusao":
        return t, 0, 0, 1, 0
    if transicao.tipo in ("esquerda", "direita"):
        return 1, (falta if transicao.tipo == "esquerda" else -falta) * largura, 0, 1, 0
    if transicao.tipo in ("subir", "descer"):
        return 1, 0, (falta if transicao.tipo == "subir" else -falta) * altura, 1, 0
    if transicao.tipo == "zoom":
        return min(1.0, t * 1.8), 0, 0, 1 + 0.22 * falta, 0
    if transicao.tipo == "chicote":  # entra correndo, com o borrão do movimento
        return min(1.0, t * 3), falta * largura * 0.7, 0, 1.06, falta * largura * 0.09
    return 1, 0, 0, 1, 0


def _parte_visivel(mascara: Mascara, quadro: int, largura: int, altura: int) -> tuple[int, int, int, int, int]:
    """(x0, y0, x1, y1, posição da borda que anda) da parte que a cortina mostra."""
    t = andamento(quadro, mascara.inicio, mascara.duracao, mascara.curva)
    corte = mascara.de + (mascara.ate - mascara.de) * t
    if mascara.eixo == "x":
        borda = round(corte * largura)
        return 0, 0, borda, altura, borda
    borda = round(corte * altura)
    return 0, 0, largura, borda, borda


def _mascara_redonda(largura: int, altura: int, raio: int) -> np.ndarray:
    return _cantos(largura, altura, raio)


@lru_cache(maxsize=64)
def _cantos(largura: int, altura: int, raio: int) -> np.ndarray:
    from PIL import Image, ImageDraw

    grande = Image.new("L", (largura * 2, altura * 2), 0)
    ImageDraw.Draw(grande).rounded_rectangle((0, 0, largura * 2 - 1, altura * 2 - 1), raio * 2, fill=255)
    return np.asarray(grande.resize((largura, altura), Image.LANCZOS))


@lru_cache(maxsize=16)
def _sombra(largura: int, altura: int, raio: int, forca: float) -> np.ndarray:
    """A sombra da caixa, com folga em volta de uma vez o desfoque de cada lado."""
    from PIL import Image, ImageDraw, ImageFilter

    borrao = max(4, round(min(largura, altura) * 0.05))
    tela = Image.new("L", (largura + 4 * borrao, altura + 4 * borrao), 0)
    ImageDraw.Draw(tela).rounded_rectangle((2 * borrao, 2 * borrao, 2 * borrao + largura, 2 * borrao + altura), raio, fill=255)
    alfa = np.asarray(tela.filter(ImageFilter.GaussianBlur(borrao)), np.float32) * forca
    saida = np.zeros((*alfa.shape, 4), np.uint8)
    saida[..., 3] = np.round(alfa)
    return saida


def _sombra_da_forma(alfa: np.ndarray, forca: float) -> tuple[np.ndarray, int]:
    """(a sombra, a folga em volta) de uma imagem recortada ou que não enche a caixa: segue o contorno dela, e não a
    caixa. É desfocada pequena, que é onde não faz diferença."""
    import cv2

    h, w = alfa.shape
    borrao = max(4, round(min(w, h) * 0.035))
    folga, menos = 3 * borrao, max(1, borrao // 4)
    cheia = cv2.copyMakeBorder(alfa, folga, folga, folga, folga, cv2.BORDER_CONSTANT, value=0)
    tamanho = cheia.shape[1], cheia.shape[0]
    pequena = cv2.resize(cheia, (max(1, tamanho[0] // menos), max(1, tamanho[1] // menos)), interpolation=cv2.INTER_AREA)
    pequena = cv2.GaussianBlur(pequena, (0, 0), borrao / menos)
    saida = np.zeros((*cheia.shape, 4), np.uint8)
    saida[..., 3] = cv2.convertScaleAbs(cv2.resize(pequena, tamanho, interpolation=cv2.INTER_LINEAR), alpha=forca)
    return saida, folga


def _encaixar(item: Visual, imagem: np.ndarray, quadro: int, fps: int, w: int, h: int, crescer: float) -> tuple[np.ndarray, np.ndarray | None]:
    """A imagem no tamanho da caixa: (cor, opacidade). Opacidade None: cobre a caixa inteira."""
    import cv2

    ih, iw = imagem.shape[:2]
    camera = olhar(item.movimento, quadro, item.duracao, fps)
    aproxima = item.zoom * camera.zoom * crescer * (1 + pulso_na_batida(item.cresce_na_batida, quadro, fps))
    cobre = item.encaixe == "cobrir"
    escala = (max if cobre else min)(w / iw, h / ih) * aproxima
    fx, fy = foco_no_quadro(item.foco, quadro)
    meio_w, meio_h = w / 2 / escala, h / 2 / escala  # metade do que a caixa mostra, em pontos da imagem
    cx, cy = fx * iw + camera.dx * 2 * meio_w, fy * ih + camera.dy * 2 * meio_h
    # Sem mostrar a borda: onde a imagem sobra, o centro para na beirada; onde falta, ela fica no meio.
    cx = min(max(cx, meio_w), iw - meio_w) if meio_w * 2 <= iw else iw / 2
    cy = min(max(cy, meio_h), ih - meio_h) if meio_h * 2 <= ih else ih / 2
    giro = math.radians(item.giro + camera.giro)
    if giro and cobre:  # girada, a imagem precisa crescer para os cantos não aparecerem
        escala *= abs(math.cos(giro)) + abs(math.sin(giro)) * max(w / h, h / w)
    a, b = escala * math.cos(giro), escala * math.sin(giro)
    matriz = np.float32([[a, -b, w / 2 - a * cx + b * cy], [b, a, h / 2 - b * cx - a * cy]])
    if escala < 0.55:  # muito menor que a original: encolhe antes, senão as linhas finas cintilam
        imagem = cv2.resize(imagem, (max(1, round(iw * escala)), max(1, round(ih * escala))), interpolation=cv2.INTER_AREA)
        razao = np.float32([iw / imagem.shape[1], ih / imagem.shape[0]])
        matriz = matriz.copy()
        matriz[:, 0] *= razao[0]
        matriz[:, 1] *= razao[1]
    transparente = imagem.shape[2] == 4
    completa = cobre and not transparente
    cores = cv2.warpAffine(
        imagem, matriz, (w, h), flags=cv2.INTER_CUBIC if escala > 1.25 else cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE if completa else cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    if completa:
        return cores, None
    if transparente:
        alfa = cores[..., 3]
    else:
        alfa = cv2.warpAffine(np.full(imagem.shape[:2], 255, np.uint8), matriz, (w, h), flags=cv2.INTER_LINEAR)
    if item.encaixe == "desfocado":
        base = _borrado(imagem, w, h)
        _por_cima(base, cores[..., :3], alfa)
        return base, None
    return cores[..., :3], alfa


def _por_cima(alvo: np.ndarray, cores: np.ndarray, alfa: np.ndarray) -> None:
    import cv2

    tres = cv2.cvtColor(alfa, cv2.COLOR_GRAY2BGR)
    cv2.add(cv2.multiply(alvo, 255 - tres, scale=1 / 255), cv2.multiply(cores, tres, scale=1 / 255), dst=alvo)


def _aplicar_vinheta(imagem: np.ndarray, item: Visual) -> np.ndarray:
    import cv2

    tratamento = cor.TRATAMENTOS.get(item.cor)
    if not tratamento or item.forca_da_cor <= 0:
        return imagem
    h, w = imagem.shape[:2]
    if tratamento.vinheta:
        imagem = cv2.multiply(imagem, _vinheta(w, h, round(tratamento.vinheta * item.forca_da_cor, 3)), scale=1 / 255)
    return imagem


@lru_cache(maxsize=16)
def _vinheta(largura: int, altura: int, forca: float) -> np.ndarray:
    return np.dstack([cor.vinheta(largura, altura, forca)] * 3)


@lru_cache(maxsize=8)
def _ruido(largura: int, altura: int, semente: int) -> np.ndarray:
    fino = np.random.default_rng(semente).normal(0, 1, (altura // 2 + 1, largura // 2 + 1)).astype(np.float32)
    return fino


def _aplicar_grao(imagem: np.ndarray, item: Visual, quadro: int) -> np.ndarray:
    import cv2

    tratamento = cor.TRATAMENTOS.get(item.cor)
    if not tratamento or not tratamento.grao or item.forca_da_cor <= 0:
        return imagem
    h, w = imagem.shape[:2]
    forca = tratamento.grao * item.forca_da_cor * 255
    grao = cv2.resize(_ruido(w, h, quadro // 2 % 8), (w, h), interpolation=cv2.INTER_LINEAR) * forca
    claro = cv2.convertScaleAbs(cv2.max(grao, 0))
    escuro = cv2.convertScaleAbs(cv2.max(-grao, 0))
    return cv2.subtract(cv2.add(imagem, cv2.cvtColor(claro, cv2.COLOR_GRAY2BGR)), cv2.cvtColor(escuro, cv2.COLOR_GRAY2BGR))


def desenhar_visual(tela: np.ndarray, item: Visual, imagem: np.ndarray | None, quadro: int, fps: int) -> None:
    """`quadro` é contado do começo do item. `imagem` None: a cor lisa dele."""
    import cv2

    altura, largura = tela.shape[:2]
    x, y, w, h = caixa_no_quadro(item, quadro).pixels(largura, altura)
    opacidade, dx, dy, crescer, borrao = item.opacidade, 0.0, 0.0, 1.0, 0.0
    flash, circulo = 0.0, None
    cortina = 1.0
    for transicao, t in (
        (item.entrada, andamento(quadro + 1, 0, item.entrada.duracao + 1, item.entrada.curva) if item.entrada.duracao else 1.0),
        (item.saida, andamento(item.duracao - quadro, 0, item.saida.duracao + 1, item.saida.curva) if item.saida.duracao else 1.0),
    ):
        if t >= 1:
            continue
        if transicao.tipo == "flash":
            flash = max(flash, 1 - t)
        elif transicao.tipo == "circulo":
            circulo = t
        elif transicao.tipo == "cortina":
            cortina = t
        o, ex, ey, e, b = _efeito(transicao, t, w, h)
        opacidade, dx, dy, crescer, borrao = opacidade * o, dx + ex, dy + ey, crescer * e, max(borrao, b)
    if opacidade <= 0.002:
        return
    if imagem is None:
        cores, alfa = _lisa(item.cor_lisa or "#000000", w, h)
    else:
        cores, alfa = _encaixar(item, imagem, quadro, fps, w, h, crescer)
    if borrao > 1:
        cores = cv2.blur(cores, (max(1, round(borrao)) | 1, 1))
    cores = _aplicar_grao(_aplicar_vinheta(cores, item), item, quadro)
    if flash:
        cores = cv2.addWeighted(cores, 1 - flash * 0.92, np.full_like(cores, 255), flash * 0.92, 0)
    forma = alfa if imagem is not None else None  # recortada, ou menor que a caixa
    raio = round(item.raio * min(largura, altura))
    if raio:
        cantos = _mascara_redonda(w, h, raio)
        alfa = cantos if alfa is None else cv2.multiply(alfa, cantos, scale=1 / 255)
    if circulo is not None:
        disco = np.zeros((h, w), np.uint8)
        cv2.circle(disco, (w // 2, h // 2), round(math.hypot(w, h) / 2 * circulo), 255, -1, cv2.LINE_AA)
        alfa = disco if alfa is None else cv2.multiply(alfa, disco, scale=1 / 255)
    if item.sombra and forma is not None:
        sombra, folga = _sombra_da_forma(forma, item.sombra)
        _colar_recortado(tela, sombra, round(x + dx) - folga, round(y + dy) - folga + folga // 3, opacidade)
    elif item.sombra:
        folga = 2 * max(4, round(min(w, h) * 0.05))
        _colar_recortado(tela, _sombra(w, h, raio, item.sombra), round(x + dx) - folga, round(y + dy) - folga + folga // 3, opacidade)
    x0, y0, x1, y1 = 0, 0, w, h
    borda = None
    if item.mascara is not None:
        x0, y0, x1, y1, borda = _parte_visivel(item.mascara, quadro, w, h)
    if cortina < 1:
        x1 = min(x1, round(w * cortina))
    _por_na_tela(tela, cores[y0:y1, x0:x1], None if alfa is None else alfa[y0:y1, x0:x1], round(x + dx) + x0, round(y + dy) + y0, opacidade)
    grossura = max(2, round(min(largura, altura) * 0.006))  # encostada na beirada, a linha sobraria como um fio parado
    if borda is not None and item.mascara.linha and grossura < borda < (w if item.mascara.eixo == "x" else h) - grossura:
        if item.mascara.eixo == "x":
            cv2.rectangle(tela, (x + borda - grossura // 2, y), (x + borda + (grossura - 1) // 2, y + h - 1), _bgr(item.mascara.linha), -1)
        else:
            cv2.rectangle(tela, (x, y + borda - grossura // 2), (x + w - 1, y + borda + (grossura - 1) // 2), _bgr(item.mascara.linha), -1)


def _recorte(tela: np.ndarray, h: int, w: int, x: int, y: int) -> tuple[slice, slice, slice, slice] | None:
    x0, y0, x1, y1 = max(0, x), max(0, y), min(tela.shape[1], x + w), min(tela.shape[0], y + h)
    if x1 <= x0 or y1 <= y0:
        return None
    return slice(y0, y1), slice(x0, x1), slice(y0 - y, y1 - y), slice(x0 - x, x1 - x)


def _por_na_tela(tela: np.ndarray, cores: np.ndarray, alfa: np.ndarray | None, x: int, y: int, opacidade: float) -> None:
    import cv2

    partes = _recorte(tela, *cores.shape[:2], x, y)
    if partes is None:
        return
    ty, tx, cy, cx = partes
    alvo, cores = tela[ty, tx], cores[cy, cx]
    if alfa is None:
        if opacidade >= 0.999:
            alvo[...] = cores
        else:
            cv2.addWeighted(cores, opacidade, alvo, 1 - opacidade, 0, dst=alvo)
        return
    parte = alfa[cy, cx]
    _por_cima(alvo, cores, parte if opacidade >= 0.999 else cv2.convertScaleAbs(parte, alpha=opacidade))


def _colar_recortado(tela: np.ndarray, peca: np.ndarray, x: int, y: int, opacidade: float) -> None:
    partes = _recorte(tela, *peca.shape[:2], x, y)
    if partes is not None:
        ty, tx, cy, cx = partes
        misturar(tela[ty, tx], peca[cy, cx], opacidade)


Imagem = Callable[[Visual, int], np.ndarray | None]


def quadro(linha: Linha, numero: int, largura: int, altura: int, imagem: Imagem, letreiros: dict) -> np.ndarray:
    """O quadro `numero` da linha. `imagem(item, k)` dá a imagem do item no quadro k dele; `letreiros`, por id."""
    tela = fundo(linha, largura, altura)
    for _, item in linha.itens():
        if not item.inicio <= numero < item.fim:
            continue
        k = numero - item.inicio
        if isinstance(item, Visual):
            desenhar_visual(tela, item, imagem(item, k) if item.arquivo else None, k, linha.fps)
        elif item.id in letreiros:
            letreiros[item.id].desenhar(tela, k)
    return tela
