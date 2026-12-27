"""Curvas de tempo e o movimento de uma imagem ao longo do item. Só contas: nada aqui lê arquivo nem desenha."""

import math
from dataclasses import dataclass

from esteira.estudio.linha import Caixa, Movimento, Visual


def _mola(t: float) -> float:
    """Passa um pouco do ponto e volta, como um objeto com peso: 8% além, uma vez só."""
    return 1 - math.exp(-6.5 * t) * math.cos(8.2 * t) if t < 1 else 1.0


CURVAS = {
    "reta": lambda t: t,
    "suave": lambda t: t * t * (3 - 2 * t),
    "sai_rapido": lambda t: 1 - (1 - t) ** 4,  # começa rápido e assenta: é a de quem entra na tela
    "chega_suave": lambda t: 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2,
    "mola": _mola,
}


def andamento(quadro: float, inicio: float, duracao: float, curva: str = "suave") -> float:
    """De 0 a 1 entre `inicio` e `inicio + duracao`; antes é 0 e depois é 1."""
    if duracao <= 0:
        return 1.0 if quadro >= inicio else 0.0
    t = (quadro - inicio) / duracao
    return 0.0 if t <= 0 else 1.0 if t >= 1 else CURVAS[curva](t)


@dataclass(frozen=True)
class Olhar:
    """Onde a câmera está num quadro: aproximação e desvio do foco, em frações da imagem visível."""

    zoom: float = 1.0
    dx: float = 0.0
    dy: float = 0.0
    giro: float = 0.0


PARADO = Olhar()


def olhar(movimento: Movimento, quadro: int, duracao: int, fps: int = 30) -> Olhar:
    forca = movimento.forca
    if movimento.tipo == "parado" or forca <= 0:
        return PARADO
    quadro += movimento.fase
    t = andamento(quadro, 0, max(1, (movimento.inteiro or duracao) - 1), movimento.curva)
    segundos = quadro / fps
    if movimento.tipo == "aproximar":
        return Olhar(zoom=1 + forca * t)
    if movimento.tipo == "afastar":
        return Olhar(zoom=1 + forca * (1 - t))
    if movimento.tipo in ("esquerda", "direita", "subir", "descer"):
        # Aproxima o bastante para a imagem ter para onde andar sem mostrar a borda.
        passo = forca * (t - 0.5)
        sinal = 1 if movimento.tipo in ("direita", "descer") else -1
        horizontal = movimento.tipo in ("esquerda", "direita")
        return Olhar(zoom=1 + forca, dx=sinal * passo if horizontal else 0.0, dy=0.0 if horizontal else sinal * passo)
    if movimento.tipo == "pulso":
        return Olhar(zoom=1 + forca * math.exp(-segundos * 5.5))
    if movimento.tipo == "flutuar":  # câmera na mão, lenta: três ondas que não se repetem juntas
        return Olhar(
            zoom=1 + forca * 0.6, dx=forca * 0.22 * math.sin(segundos * 0.9), dy=forca * 0.18 * math.sin(segundos * 0.7 + 1),
            giro=forca * 6 * math.sin(segundos * 0.5 + 2))
    if movimento.tipo == "tremor":  # impacto: sacode forte e assenta em meio segundo
        resto = math.exp(-segundos * 7)
        return Olhar(
            zoom=1 + forca * 0.5, dx=forca * 0.3 * resto * math.sin(segundos * 71), dy=forca * 0.3 * resto * math.cos(segundos * 57))
    return PARADO


def caixa_no_quadro(item: Visual, quadro: int) -> Caixa:
    """Onde a imagem está na tela: parada, ou a caminho do lugar novo quando o arranjo muda."""
    if item.vem_de is None or quadro >= item.vem_em:
        return item.caixa
    t = andamento(quadro + 1, 0, item.vem_em + 1, "chega_suave")
    return Caixa(*(getattr(item.vem_de, lado) + (getattr(item.caixa, lado) - getattr(item.vem_de, lado)) * t for lado in "xywh"))


def foco_no_quadro(pontos: tuple[tuple[int, float, float], ...], quadro: int) -> tuple[float, float]:
    """O ponto da imagem que fica no centro, andando em linha suave entre os pontos marcados."""
    if quadro <= pontos[0][0]:
        return pontos[0][1:]
    for (q0, x0, y0), (q1, x1, y1) in zip(pontos, pontos[1:]):
        if quadro < q1:
            t = andamento(quadro, q0, q1 - q0, "suave")
            return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
    return pontos[-1][1:]


def pulso_na_batida(batidas: tuple[int, ...], quadro: int, fps: int, forca: float = 0.045) -> float:
    """Quanto a imagem cresce por causa da última batida: sobe na hora e some em um terço de segundo."""
    ultima = max((b for b in batidas if b <= quadro), default=None)
    return 0.0 if ultima is None else forca * math.exp(-(quadro - ultima) / fps * 9)
