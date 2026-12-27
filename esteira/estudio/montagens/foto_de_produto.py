"""O que uma foto de produto tem: onde ele está, que fundo há atrás dele, que cores são dele e que detalhes valem uma
aproximação. Também prepara a imagem que vai para a tela: o produto recortado, ou o estúdio da foto continuado até as
bordas do vídeo. Tudo por contas na própria imagem: nada é inventado nem redesenhado."""

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from esteira.aparencia import hexa, luminancia, rgb
from esteira.caminhos import gravar_atomico
from esteira.estudio import quadros
from esteira.estudio.linha import Caixa
from esteira.estudio.montagens import Contexto, Visto, pecas

VERSAO = 1  # muda quando as contas mudam: o que está guardado é refeito
PASTA = "produto"
LADO = 700  # o lado maior em que as contas são feitas
LADO_NA_TELA = 2400
RECORTE, LISO, AMBIENTE = "recorte", "liso", "ambiente"
RESIDUO_DO_FUNDO_LISO = 3.5  # em Lab: foto de estúdio dá perto de 1, e foto de ambiente passa de 10
RECORTE_FIRME = 0.982  # quanto três recortes com rigor diferente precisam concordar
DETALHES = 3


@dataclass(frozen=True)
class Detalhe:
    """Uma janela que vale a aproximação: o centro e o lado, em frações da foto."""

    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class Foto:
    arquivo: str  # a imagem inteira, como a pessoa mandou
    largura: int
    altura: int
    tipo: str  # RECORTE, LISO ou AMBIENTE
    produto: Caixa  # onde o produto está na foto
    detalhes: tuple[Detalhe, ...]
    cor: str  # a cor que o produto tem de mais dele
    tom: float  # 0 a 1: escuro ou claro
    fundo: tuple[str, str] = ("", "")  # a cor do fundo da foto, em cima e embaixo
    recortada: str = ""  # PNG só com o produto, na caixa `produto`; vazio: não deu para recortar com segurança
    encosta: bool = False  # o produto sai pela borda da foto: não dá para continuar o fundo
    quando: float = 0.0  # vídeo: o segundo em que a conta foi feita

    @property
    def proporcao(self) -> float:
        return self.largura / self.altura


# --- contas na imagem ---------------------------------------------------------------------------------------------------


def _elipse(raio: int) -> np.ndarray:
    import cv2

    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * raio + 1, 2 * raio + 1))


def _termos(h: int, w: int, y: np.ndarray | None = None, x: np.ndarray | None = None) -> np.ndarray:
    y = np.linspace(-1, 1, h) if y is None else y
    x = np.linspace(-1, 1, w) if x is None else x
    gx, gy = np.meshgrid(x, y)
    return np.stack([np.ones_like(gx), gx, gy, gx * gx, gx * gy, gy * gy], -1).astype(np.float32)


def _borda(h: int, w: int, parte: float = 0.05) -> np.ndarray:
    f = max(4, round(min(h, w) * parte))
    borda = np.ones((h, w), bool)
    borda[f:-f, f:-f] = False
    return borda


def _fundo_liso(lab: np.ndarray) -> tuple[np.ndarray, float, float, np.ndarray]:
    """(coeficientes, resíduo, quanto da borda é fundo, quais pontos da borda são) de uma superfície suave ajustada à
    borda da foto. O que não combina com ela, como um pedaço do produto, sai da conta."""
    h, w = lab.shape[:2]
    borda = _borda(h, w)
    termos, cores = _termos(h, w)[borda], lab[borda]
    dentro = np.ones(len(cores), bool)
    for _ in range(6):
        coeficientes, *_ = np.linalg.lstsq(termos[dentro], cores[dentro], rcond=None)
        erro = np.linalg.norm(cores - termos @ coeficientes, axis=1)
        limite = max(2.5, 2.5 * float(np.median(erro[dentro])))
        novo = erro < limite
        if novo.sum() < 0.3 * len(novo) or (novo == dentro).all():
            break
        dentro = novo
    mapa = np.zeros((h, w), bool)
    mapa[borda] = dentro
    return coeficientes, float(np.sqrt((erro[dentro] ** 2).mean())), float(dentro.mean()), mapa


def _ligados(forca: np.ndarray, certa: float, talvez: float) -> np.ndarray:
    """Os contornos fortes e os fracos que encostam neles."""
    import cv2

    quantos, rotulos = cv2.connectedComponents((forca > talvez).astype(np.uint8), connectivity=8)
    fica = np.zeros(quantos, bool)
    fica[np.unique(rotulos[forca > certa])] = True
    fica[0] = False
    return fica[rotulos]


def _encher(contorno: np.ndarray, raio: int) -> np.ndarray:
    """O que o contorno fecha, sem as sujeiras soltas."""
    import cv2

    h, w = contorno.shape
    folga = raio + 2
    fechado = cv2.copyMakeBorder(contorno.astype(np.uint8), folga, folga, folga, folga, cv2.BORDER_CONSTANT, value=0)
    fechado = cv2.morphologyEx(fechado, cv2.MORPH_CLOSE, _elipse(raio))[folga:-folga, folga:-folga]
    volta = cv2.copyMakeBorder(fechado, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    cv2.floodFill(volta, np.zeros((h + 4, w + 4), np.uint8), (0, 0), 2)
    cheio = cv2.morphologyEx((volta[1:-1, 1:-1] != 2).astype(np.uint8), cv2.MORPH_OPEN, _elipse(max(2, raio)))
    quantos, rotulos, medidas, _ = cv2.connectedComponentsWithStats(cheio)
    if quantos < 2:
        return cheio
    fica = np.zeros(quantos, bool)
    fica[1:] = medidas[1:, 4] > 0.04 * medidas[1:, 4].max()
    return fica[rotulos].astype(np.uint8)


def _separar(lab: np.ndarray, fundo: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """(o produto, os contornos fortes, quanto três rigores concordam) numa foto de fundo liso. Discordar é sinal de
    borda que se perde no fundo, de sombra ou de furo, e aí é melhor não recortar."""
    import cv2

    h, w = lab.shape[:2]
    dif = lab - fundo
    cor_dela, luz = np.hypot(dif[..., 1], dif[..., 2]), dif[..., 0]
    suave = cv2.GaussianBlur(lab, (0, 0), 1.2)
    gx, gy = cv2.Sobel(suave, cv2.CV_32F, 1, 0) / 8, cv2.Sobel(suave, cv2.CV_32F, 0, 1) / 8
    forca = np.sqrt((gx ** 2 + gy ** 2).sum(-1))
    ruido = float(np.percentile(forca[_borda(h, w)], 80))
    outra = (cor_dela > 9) | (luz > 8) | (luz < -45)
    raio = max(2, round(min(h, w) * 0.008))
    solto, medio, firme = (
        _encher(_ligados(forca, certa, max(minimo, vezes * ruido)) | outra, r)
        for certa, minimo, vezes, r in ((2.4, 0.55, 3, raio), (3.2, 0.8, 4, raio), (4.0, 1.1, 5, 2 * raio)))

    def igual(a, b) -> float:
        return float((a & b).sum() / max(1, (a | b).sum()))

    acordo = min(igual(solto, medio), igual(solto, firme))
    miolo = cv2.erode(medio, _elipse(raio + 2)).astype(bool)
    furo = miolo & (cor_dela < 2.5) & (np.abs(luz) < 4) & (forca < max(0.55, 2 * ruido))
    furo = cv2.morphologyEx(furo.astype(np.uint8), cv2.MORPH_OPEN, _elipse(raio))
    if furo.sum() > 0.004 * max(1, medio.sum()):  # a asa da caneca, ou uma parte lisa da cor do fundo: não há como saber
        acordo = min(acordo, 0.5)
    return (solto if solto.sum() > medio.sum() * 1.02 else medio), forca > 1.9, acordo


def _saliencia(lab: np.ndarray) -> np.ndarray:
    """0 a 1: o que se destaca das cores da borda, está em foco e perto do meio. Serve para achar o produto numa foto de
    ambiente, e não para recortar."""
    import cv2

    h, w = lab.shape[:2]
    borda = lab[_borda(h, w, 0.06)].astype(np.float32)
    amostra = borda[:: max(1, len(borda) // 4000)]
    criterio = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5)
    cv2.setRNGSeed(7)
    _, donos, centros = cv2.kmeans(amostra, min(6, len(amostra)), None, criterio, 2, cv2.KMEANS_PP_CENTERS)
    longe = np.full((h, w), np.inf, np.float32)
    for k, centro in enumerate(centros):
        espalha = max(5.0, float(np.linalg.norm(amostra[donos[:, 0] == k] - centro, axis=1).mean()))
        longe = np.minimum(longe, np.linalg.norm(lab - centro, axis=2) / espalha)
    longe = np.clip(longe / 4, 0, 1)
    foco = cv2.GaussianBlur(np.abs(cv2.Laplacian(lab[..., 0], cv2.CV_32F)), (0, 0), min(h, w) * 0.02)
    foco = foco / max(1e-6, float(np.percentile(foco, 95)))
    gy, gx = np.mgrid[-1:1:h * 1j, -1:1:w * 1j]
    meio = np.exp(-(gx ** 2 * 0.9 + gy ** 2 * 0.9)).astype(np.float32)
    mapa = cv2.GaussianBlur(longe * (0.45 + 0.55 * np.clip(foco, 0, 1)) * meio, (0, 0), min(h, w) * 0.015)
    return mapa / max(1e-6, float(mapa.max()))


def _produto_no_ambiente(bgr: np.ndarray, lab: np.ndarray) -> np.ndarray | None:
    """O produto numa foto de ambiente; None quando a conta não convence, e aí vale a foto inteira."""
    import cv2

    inteiro = lab.shape[1], lab.shape[0]
    bgr, lab = (cv2.resize(i, (inteiro[0] // 2, inteiro[1] // 2), interpolation=cv2.INTER_AREA) for i in (bgr, lab))
    h, w = lab.shape[:2]
    mapa = np.round(_saliencia(lab) * 255).astype(np.uint8)
    corte, _ = cv2.threshold(mapa, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    marcas = np.where(mapa > max(corte * 1.5, 150), cv2.GC_FGD, np.where(mapa > corte, cv2.GC_PR_FGD, cv2.GC_PR_BGD)).astype(np.uint8)
    marcas[_borda(h, w, 0.02) & (mapa < corte)] = cv2.GC_BGD
    if not (marcas == cv2.GC_FGD).any() or not np.isin(marcas, (cv2.GC_BGD, cv2.GC_PR_BGD)).any():
        return None
    cv2.setRNGSeed(7)
    try:
        cv2.grabCut(bgr, marcas, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None
    dentro = np.isin(marcas, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    dentro = cv2.morphologyEx(dentro, cv2.MORPH_OPEN, _elipse(max(2, round(min(h, w) * 0.012))))
    quantos, rotulos, medidas, _ = cv2.connectedComponentsWithStats(dentro)
    if quantos < 2:
        return None
    fica = np.zeros(quantos, bool)
    fica[1:] = medidas[1:, 4] > 0.15 * medidas[1:, 4].max()
    dentro = fica[rotulos].astype(np.uint8)
    return cv2.resize(dentro, inteiro, interpolation=cv2.INTER_NEAREST) if 0.03 < dentro.mean() < 0.8 else None


def _caixa_do(mascara: np.ndarray, folga: float = 0.0) -> Caixa:
    """A caixa que tem o produto, sem deixar um risco solto esticar a conta."""
    h, w = mascara.shape
    colunas, linhas = np.cumsum(mascara.sum(0)), np.cumsum(mascara.sum(1))
    if not colunas[-1]:
        return Caixa(0.05, 0.05, 0.9, 0.9)
    x0, x1 = np.searchsorted(colunas, colunas[-1] * 0.0008), np.searchsorted(colunas, colunas[-1] * 0.9992) + 1
    y0, y1 = np.searchsorted(linhas, linhas[-1] * 0.0008), np.searchsorted(linhas, linhas[-1] * 0.9992) + 1
    x0, y0, x1, y1 = max(0.0, x0 / w - folga), max(0.0, y0 / h - folga), min(1.0, x1 / w + folga), min(1.0, y1 / h + folga)
    return Caixa(*(round(float(v), 4) for v in (x0, y0, x1 - x0, y1 - y0)))


def _detalhes(lab: np.ndarray, mascara: np.ndarray, caixa: Caixa) -> tuple[Detalhe, ...]:
    """As janelas com mais desenho dentro do produto (costura, marca, encaixe), longe uma da outra."""
    import cv2

    h, w = mascara.shape
    lado = round(min(0.46 * math.sqrt(caixa.w * w * caixa.h * h), 0.9 * min(caixa.w * w, caixa.h * h)))
    if lado < 24:
        return ()
    fino = np.abs(lab - cv2.GaussianBlur(lab, (0, 0), 2.2)).sum(-1)
    fino = np.minimum(fino, np.percentile(fino[mascara > 0], 97))  # um reflexo sozinho não decide
    peso = mascara.astype(np.float32)
    desenho = cv2.boxFilter(fino * peso, -1, (lado, lado), normalize=True, borderType=cv2.BORDER_CONSTANT)
    cobre = cv2.boxFilter(peso, -1, (lado, lado), normalize=True, borderType=cv2.BORDER_CONSTANT)
    nota = desenho * np.clip(cobre, 0, 1) ** 1.5
    meio = lado // 2
    nota[:meio], nota[h - meio:], nota[:, :meio], nota[:, w - meio:] = 0, 0, 0, 0
    achados: list[Detalhe] = []
    melhor = float(nota.max())
    while len(achados) < DETALHES and nota.max() > 0.4 * melhor > 0:
        y, x = np.unravel_index(int(nota.argmax()), nota.shape)
        achados.append(Detalhe(*(round(float(v), 4) for v in (x / w, y / h, lado / w, lado / h))))
        cv2.circle(nota, (int(x), int(y)), round(lado * 0.72), 0, -1)
    return tuple(achados)


def _cores_do_produto(bgr: np.ndarray, mascara: np.ndarray) -> tuple[str, float]:
    """(a cor mais viva que ocupa uma parte de verdade dele, o quanto ele é claro)."""
    import cv2

    pontos = bgr[mascara > 0].astype(np.float32)
    if len(pontos) < 50:
        pontos = bgr.reshape(-1, 3).astype(np.float32)
    pontos = pontos[:: max(1, len(pontos) // 6000)]
    cv2.setRNGSeed(7)
    _, donos, centros = cv2.kmeans(pontos, min(6, len(pontos)), None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0), 2,
                                   cv2.KMEANS_PP_CENTERS)
    partes = np.bincount(donos[:, 0], minlength=len(centros)) / len(pontos)

    def vida(cor) -> float:
        return (max(cor) - min(cor)) / 255

    k = max(range(len(centros)), key=lambda i: vida(centros[i]) * min(1.0, partes[i] / 0.06))
    b, g, r = centros[k]
    tom = float((pontos @ np.float32([0.114, 0.587, 0.299])).mean() / 255)
    return hexa(r, g, b), round(tom, 3)


# --- a imagem que vai para a tela -------------------------------------------------------------------------------------


def _guiado(guia: np.ndarray, alfa: np.ndarray, raio: int, eps: float = 2e-4) -> np.ndarray:
    """Encosta a borda do recorte na borda da imagem (filtro guiado)."""
    import cv2

    def media(m):
        return cv2.boxFilter(m, -1, (2 * raio + 1, 2 * raio + 1))

    mg, ma = media(guia), media(alfa)
    a = (media(guia * alfa) - mg * ma) / (media(guia * guia) - mg * mg + eps)
    b = ma - a * mg
    return np.clip(media(a) * guia + media(b), 0, 1)


def _espalhar(cores: np.ndarray, alfa: np.ndarray) -> np.ndarray:
    """A cor da borda do produto continua para fora dele: sem isso, encolher a imagem puxa o fundo antigo para dentro."""
    import cv2

    dentro = (alfa > 0.95).astype(np.float32)
    saida, falta = cores.astype(np.float32), dentro < 1
    for raio in (3, 9, 31):
        soma = cv2.blur(cores.astype(np.float32) * dentro[..., None], (raio, raio))
        peso = cv2.blur(dentro, (raio, raio))
        ok = falta & (peso > 1e-3)
        saida[ok] = soma[ok] / peso[ok][:, None]
        falta &= ~ok
    return saida


def _gravar_png(destino: Path, bgra: np.ndarray) -> None:
    import cv2

    destino.parent.mkdir(parents=True, exist_ok=True)
    ok, dados = cv2.imencode(".png", bgra, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise ValueError(f"não consegui gravar {destino.name}")
    provisorio = destino.with_suffix(".tmp")
    provisorio.write_bytes(dados.tobytes())
    provisorio.replace(destino)


def _lab(bgr: np.ndarray) -> np.ndarray:
    import cv2

    return cv2.cvtColor(bgr.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


def _bgr_do_lab(lab: np.ndarray) -> np.ndarray:
    import cv2

    return np.clip(cv2.cvtColor(lab.astype(np.float32), cv2.COLOR_LAB2BGR), 0, 1) * 255


def _recortada(grande: np.ndarray, mascara: np.ndarray, coeficientes: np.ndarray) -> np.ndarray:
    """O produto num PNG transparente, na caixa dele. Na borda, a cor do fundo antigo é descontada."""
    import cv2

    h, w = grande.shape[:2]
    vezes = max(h, w) / max(mascara.shape)
    fundo = _bgr_do_lab(_termos(h, w) @ coeficientes)
    cheia = (cv2.resize(mascara.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR) > 0.5).astype(np.uint8)
    # O contorno foi fechado com folga: o que ainda é fundo, encostado no lado de fora, sai.
    diferenca = np.linalg.norm(cv2.GaussianBlur(grande.astype(np.float32), (0, 0), 0.8) - fundo, axis=2)
    faixa = cheia - cv2.erode(cheia, _elipse(round(12 * vezes)))
    passa = ((cheia == 0) | ((faixa > 0) & (diferenca < 15))).astype(np.uint8)
    _, rotulos = cv2.connectedComponents(passa, connectivity=4)
    de_fora = np.zeros(int(rotulos.max()) + 1, bool)
    de_fora[np.unique(rotulos[cheia == 0])] = True
    de_fora[0] = False
    justa = (~de_fora[rotulos]).astype(np.uint8)
    justa = cv2.morphologyEx(cv2.morphologyEx(justa, cv2.MORPH_CLOSE, _elipse(round(3 * vezes))), cv2.MORPH_OPEN, _elipse(round(1.5 * vezes)))
    alfa = cv2.GaussianBlur(justa.astype(np.float32), (0, 0), max(0.8, 0.9 * vezes))  # o serrilhado some, e a linha fica lisa
    alfa = np.clip((alfa - 0.5) * 2.6 * max(1.0, 0.6 * vezes) + 0.12, 0, 1)
    alfa = np.minimum(alfa, _guiado(cv2.cvtColor(grande, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255, alfa, max(2, round(vezes))) + 0.25)
    limpa = (grande.astype(np.float32) - (1 - alfa[..., None]) * fundo) / np.maximum(alfa[..., None], 0.35)
    limpa = np.where(alfa[..., None] > 0.35, np.clip(limpa, 0, 255), grande)
    limpa = np.where(alfa[..., None] > 0.95, limpa, _espalhar(limpa, alfa) * 0.6 + limpa * 0.4)
    return np.dstack([np.clip(limpa, 0, 255), alfa * 255]).round().astype(np.uint8)


def _aparar(imagem: np.ndarray, caixa: Caixa) -> np.ndarray:
    x, y, w, h = caixa.pixels(imagem.shape[1], imagem.shape[0])
    return imagem[max(0, y):y + h, max(0, x):x + w]


def _imagem(c: Contexto, visto: Visto) -> tuple[np.ndarray, float]:
    """A foto, ou o melhor quadro do vídeo."""
    caminho = c.projeto.pasta / visto.arquivo
    if not visto.video:
        return quadros.ler_imagem(caminho, LADO_NA_TELA), 0.0
    quando = min(visto.duracao, pecas.melhor_trecho(visto, min(3.0, visto.duracao)) + min(1.0, visto.duracao / 3))
    escala = min(1.0, 960 / max(visto.medidas.largura, visto.medidas.altura))
    largura, altura = (max(2, round(v * escala / 2) * 2) for v in (visto.medidas.largura, visto.medidas.altura))
    lidos = quadros.ler_video(caminho, round(quando * 1e6), 1, c.fps, (largura, altura))
    try:
        return next(iter(lidos)), quando
    finally:
        lidos.close()


def _nome(c: Contexto, visto: Visto) -> str:
    dados = (c.projeto.pasta / visto.arquivo).stat()
    return hashlib.sha256(f"{VERSAO}|{visto.arquivo}|{dados.st_size}|{dados.st_mtime_ns}".encode()).hexdigest()[:12]


def olhar(c: Contexto, visto: Visto) -> Foto:
    """A ficha da foto. Fica guardada na pasta do projeto: a mesma foto não é analisada de novo."""
    guardada = c.projeto.pasta / PASTA / f"{_nome(c, visto)}.json"
    try:
        dados = json.loads(guardada.read_text("utf-8"))
        foto = Foto(**{**dados, "produto": Caixa(**dados["produto"]), "detalhes": tuple(Detalhe(**d) for d in dados["detalhes"]),
                       "fundo": tuple(dados["fundo"])})
        if not foto.recortada or (c.projeto.pasta / foto.recortada).is_file():
            return foto
    except (OSError, ValueError, TypeError, KeyError):
        pass
    foto = _analisar(c, visto)
    guardada.parent.mkdir(parents=True, exist_ok=True)
    gravar_atomico(guardada, json.dumps(asdict(foto), ensure_ascii=False, indent=1))
    return foto


def _analisar(c: Contexto, visto: Visto) -> Foto:
    import cv2

    grande, quando = _imagem(c, visto)
    h, w = grande.shape[:2]
    escala = min(1.0, LADO / max(h, w))
    pequena = cv2.resize(grande, (max(8, round(w * escala)), max(8, round(h * escala))), interpolation=cv2.INTER_AREA)
    recortada = f"{PASTA}/{_nome(c, visto)}.png"
    comum = {"arquivo": visto.arquivo, "largura": w, "altura": h, "quando": round(quando, 3)}

    if grande.shape[2] == 4 and (pequena[..., 3] < 128).mean() > 0.02:
        dentro = (pequena[..., 3] > 100).astype(np.uint8)
        if not dentro.any():
            raise ValueError(f"{visto.material.nome}: a imagem está toda transparente")
        caixa, cores = _caixa_do(dentro), pequena[..., :3]
        alfa = grande[..., 3].astype(np.float32) / 255
        limpa = np.where(alfa[..., None] > 0.95, grande[..., :3], _espalhar(grande[..., :3], alfa))
        _gravar_png(c.projeto.pasta / recortada, _aparar(np.dstack([limpa, grande[..., 3]]).round().astype(np.uint8), caixa))
        cor, tom = _cores_do_produto(cores, dentro)
        return Foto(tipo=RECORTE, produto=caixa, detalhes=_detalhes(_lab(cores), dentro, caixa), cor=cor, tom=tom,
                    recortada=recortada, **comum)

    grande, pequena = np.ascontiguousarray(grande[..., :3]), np.ascontiguousarray(pequena[..., :3])
    lab = cv2.bilateralFilter(_lab(pequena), 7, 6, 4)
    ph, pw = lab.shape[:2]
    coeficientes, residuo, na_borda, e_fundo = _fundo_liso(lab)
    if not visto.video and residuo < RESIDUO_DO_FUNDO_LISO and na_borda > 0.62:
        dentro, contornos, acordo = _separar(lab, _termos(ph, pw) @ coeficientes)
        if 0.01 < dentro.mean() < 0.97:
            # A sombra pode ter entrado na conta, mas não tem contorno forte: a caixa é a do que tem.
            caixa = _caixa_do(dentro & cv2.dilate(contornos.astype(np.uint8), _elipse(3)))
            cor, tom = _cores_do_produto(pequena, dentro)
            a, b = round(min(ph, pw) * 0.012), round(min(ph, pw) * 0.03)  # um risco na beirada do arquivo não é o produto
            miolo = contornos[a:ph - a, a:pw - a]
            beira = np.concatenate([miolo[:b - a].any(0), miolo[a - b:].any(0), miolo[:, :b - a].any(1), miolo[:, a - b:].any(1)])
            encosta = bool(beira.mean() > 0.012)
            firme = acordo >= RECORTE_FIRME and not encosta and na_borda > 0.88
            if firme:
                _gravar_png(c.projeto.pasta / recortada, _aparar(_recortada(grande, dentro, coeficientes), caixa))
            topo, base = (hexa(*_bgr_do_lab(_termos(1, 9, y=np.array([y])) @ coeficientes).mean((0, 1))[::-1]) for y in (-1.0, 1.0))
            return Foto(tipo=LISO, produto=caixa, detalhes=_detalhes(_lab(pequena), dentro, caixa), cor=cor, tom=tom, fundo=(topo, base),
                        recortada=recortada if firme else "", encosta=encosta, **comum)

    dentro = _produto_no_ambiente(pequena, lab)
    caixa = _caixa_do(dentro, 0.015) if dentro is not None else Caixa(0.04, 0.04, 0.92, 0.92)
    if dentro is None:
        dentro = np.zeros((ph, pw), np.uint8)
        dentro[round(ph * 0.12):round(ph * 0.88), round(pw * 0.12):round(pw * 0.88)] = 1
    cor, tom = _cores_do_produto(pequena, dentro)
    topo, base = (hexa(*pequena[a:b].reshape(-1, 3).mean(0)[::-1]) for a, b in ((0, max(1, ph // 12)), (ph - max(1, ph // 12), ph)))
    return Foto(tipo=AMBIENTE, produto=caixa, detalhes=_detalhes(_lab(pequena), dentro, caixa), cor=cor, tom=tom, fundo=(topo, base), **comum)


def _continuar(imagem: np.ndarray, conhecida: np.ndarray) -> np.ndarray:
    """A imagem com o que falta preenchido por uma superfície lisa que parte das cores da beirada, como a luz de um
    estúdio que continua. Resolvida do grosso para o fino."""
    import cv2

    h, w = conhecida.shape
    lisa = cv2.GaussianBlur(imagem, (0, 0), max(h, w) * 0.006)
    cheia = None
    for divisor in (64, 32, 16, 8):
        tamanho = max(4, w // divisor), max(4, h // divisor)
        peso = cv2.resize(conhecida.astype(np.float32), tamanho, interpolation=cv2.INTER_AREA)
        sabe = peso > 0.98
        cores = cv2.resize(lisa, tamanho, interpolation=cv2.INTER_AREA)
        if cheia is None:
            media = cores[sabe].mean(0) if sabe.any() else cores.mean((0, 1))
            cheia = np.broadcast_to(media, cores.shape).astype(np.float32).copy()
        else:
            cheia = cv2.resize(cheia, tamanho, interpolation=cv2.INTER_LINEAR)
        for _ in range(400 if divisor == 64 else 120):
            cheia[sabe] = cores[sabe]
            cheia = cv2.blur(cheia, (3, 3), borderType=cv2.BORDER_REPLICATE)
        cheia[sabe] = cores[sabe]
    return cv2.GaussianBlur(cv2.resize(cheia, (w, h), interpolation=cv2.INTER_CUBIC), (0, 0), 6)


def estudio_continuado(c: Contexto, visto: Visto, foto: Foto, onde: Caixa, tela: tuple[int, int] | None = None, folga: float = 1.12) -> str:
    """A foto de fundo liso com o mesmo fundo até as bordas da `tela` (a do vídeo, ou o tamanho de um cartão), e o produto
    na caixa `onde` dela. A sombra é a da foto. A imagem sai um pouco maior que a tela, para a câmera poder andar."""
    import cv2

    tela = tela or c.tamanho
    largura, altura = (round(v * folga / 2) * 2 for v in tela)
    chave = hashlib.sha256(f"{_nome(c, visto)}|{largura}x{altura}|{onde}".encode()).hexdigest()[:12]
    relativo = f"{PASTA}/estudio-{chave}.png"
    destino = c.projeto.pasta / relativo
    if destino.is_file():
        return relativo
    grande = np.ascontiguousarray(quadros.ler_imagem(c.projeto.pasta / visto.arquivo, LADO_NA_TELA)[..., :3])
    h, w = grande.shape[:2]
    # A tela com folga, em volta da tela de verdade: `onde` é medido na de verdade.
    tw, th = tela
    sobra_x, sobra_y = (largura - tw) / 2, (altura - th) / 2
    p = foto.produto
    escala = min(onde.w * tw / (p.w * w), onde.h * th / (p.h * h))
    x0 = sobra_x + (onde.x + onde.w / 2) * tw - (p.x + p.w / 2) * w * escala
    y0 = sobra_y + (onde.y + onde.h / 2) * th - (p.y + p.h / 2) * h * escala
    matriz = np.float32([[escala, 0, x0], [0, escala, y0]])
    menor = grande
    if escala < 0.6:
        menor = cv2.resize(grande, (max(1, round(w * escala)), max(1, round(h * escala))), interpolation=cv2.INTER_AREA)
        matriz = np.float32([[1, 0, x0], [0, 1, y0]])
    foto_na_tela = cv2.warpAffine(menor, matriz, (largura, altura), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    borda = max(6.0, 0.07 * min(w, h) * escala)
    perto = np.minimum.outer(
        np.clip(np.minimum(np.arange(altura) - y0, y0 + h * escala - np.arange(altura)) / borda, 0, 1),
        np.clip(np.minimum(np.arange(largura) - x0, x0 + w * escala - np.arange(largura)) / borda, 0, 1))
    peso = (perto * perto * (3 - 2 * perto)).astype(np.float32)[..., None]
    fundo = _continuar(foto_na_tela, perto > 0.5)
    ruido = np.random.default_rng(7).normal(0, 0.8, (altura, largura, 1)).astype(np.float32)  # contra faixas no degradê
    pronta = foto_na_tela * peso + (fundo + ruido) * (1 - peso)
    _gravar_png(destino, np.clip(np.round(pronta), 0, 255).astype(np.uint8))
    return relativo


def folha(c: Contexto, vistos: Sequence[Visto], letras: str = "") -> Path:
    """As imagens numeradas numa folha só, para o agente ver o que vai escolher. De um vídeo entra o melhor quadro. Com
    `letras`, os detalhes de cada foto vêm marcados."""
    import cv2

    lado, colunas = 460, 4
    celulas = []
    for n, visto in enumerate(vistos, 1):
        foto, (imagem, _) = olhar(c, visto), _imagem(c, visto)
        if imagem.shape[2] == 4:
            alfa = imagem[..., 3:].astype(np.float32) / 255
            imagem = (imagem[..., :3] * alfa + 235 * (1 - alfa)).astype(np.uint8)
        h, w = imagem.shape[:2]
        escala = (lado - 12) / max(h, w)
        pequena = cv2.resize(imagem, (max(1, round(w * escala)), max(1, round(h * escala))), interpolation=cv2.INTER_AREA)
        h, w = pequena.shape[:2]
        for letra, d in zip(letras, foto.detalhes):
            canto = round((d.x - d.w / 2) * w), round((d.y - d.h / 2) * h)
            cv2.rectangle(pequena, canto, (round((d.x + d.w / 2) * w), round((d.y + d.h / 2) * h)), (0, 0, 255), 2)
            cv2.putText(pequena, letra, (canto[0] + 6, canto[1] + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2, cv2.LINE_AA)
        celula = np.full((lado + 30, lado, 3), 255, np.uint8)
        celula[34:34 + h, (lado - w) // 2:(lado - w) // 2 + w] = pequena[:lado - 4]
        cv2.putText(celula, str(n), (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2, cv2.LINE_AA)
        celulas.append(celula)
    while len(celulas) % colunas and len(celulas) > colunas:
        celulas.append(np.full_like(celulas[0], 255))
    linhas = [np.hstack(celulas[i:i + colunas]) for i in range(0, len(celulas), colunas)]
    destino = c.projeto.pasta / PASTA / "folha.jpg"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(cv2.imencode(".jpg", np.vstack(linhas), [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes())
    return destino


# --- cores ----------------------------------------------------------------------------------------------------------------


def misturar(a: str, b: str, quanto: float) -> str:
    """`a` com um tanto de `b`."""
    return hexa(*(x + (y - x) * quanto for x, y in zip(rgb(a), rgb(b))))


def contraste(a: str, b: str) -> float:
    x, y = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def tinta(sobre: str, escura: str = "#14141A", clara: str = "#FFFFFF") -> str:
    """A cor de letra que se lê melhor em cima desta."""
    return max((escura, clara), key=lambda cor: contraste(cor, sobre))


def matiz(cor: str) -> tuple[float, float, float]:
    """(matiz 0 a 1, luz, vida)."""
    import colorsys

    return colorsys.rgb_to_hls(*(v / 255 for v in rgb(cor)))


def na_luz(cor: str, luz: float, vida: float) -> str:
    """A mesma cor com outra luz e outra vida."""
    import colorsys

    h, _, _ = matiz(cor)
    return hexa(*(v * 255 for v in colorsys.hls_to_rgb(h, luz, vida)))


def sem_cor(cor: str) -> bool:
    """Cinza, preto ou branco: aço, plástico preto, louça branca."""
    r, g, b = rgb(cor)
    return max(r, g, b) - min(r, g, b) < 34


__all__ = ["AMBIENTE", "LISO", "RECORTE", "Detalhe", "Foto", "contraste", "estudio_continuado", "folha", "matiz", "misturar", "na_luz", "olhar",
           "sem_cor", "tinta"]
