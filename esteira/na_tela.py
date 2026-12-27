"""Onde um rosto da imagem do episódio vai parar na tela 1080x1920, para cada disposição de plano.

É a conta da conferência: diz se quem fala está na tela, inteiro e longe da legenda, sem depender de achar o rosto de
novo no vídeo pronto (num plano aberto ele pode ser pequeno demais para o detector)."""

from dataclasses import dataclass

from esteira.planos import Plano, centro_em, paineis
from esteira.quadro import (
    ALTURA, ALTURA_DE_BAIXO, ALTURA_DE_CIMA, ALTURA_MEDIO, APOIO, CARTAO, CHEIO, CONTEUDO, DIVIDIDA, DUPLA, INTEIRO, LARGURA, MEDIO,
    TOPO_DA_FAIXA, Fonte, area_do_plano, disposicao, pessoa_do_conteudo, tamanho_do_recorte, topo_do_medio,
)
from esteira.quadro_filtros import lugar_do_apoio, lugar_do_cartao, lugar_do_conteudo, lugar_do_inteiro

Rosto = tuple[float, float, float, float]  # centro x, centro y, largura e altura, em frações do quadro do episódio
Caixa = tuple[float, float, float, float]  # x0, y0, x1, y1 em pixels da tela


@dataclass(frozen=True)
class NaTela:
    caixa: Caixa  # a parte do rosto que aparece
    fracao: float  # quanto do rosto aparece, de 0 a 1


@dataclass(frozen=True)
class Janela:
    """Uma parte da imagem do episódio (frações) e o retângulo da tela em que ela é desenhada (pixels)."""

    fonte: tuple[float, float, float, float]  # x0, y0, x1, y1
    tela: tuple[float, float, float, float]  # x, y, largura, altura


def _janela(alvo: Plano, tempo: float, fonte: Fonte, largura: int, altura: int, topo: int) -> Janela:
    tamanho = tamanho_do_recorte(alvo.zoom, fonte, largura, altura)
    x, y = centro_em(alvo, tempo)
    x0 = min(max(x - tamanho.largura / 2, 0.0), 1 - tamanho.largura)
    y0 = min(max(y - tamanho.altura / 2, 0.0), 1 - tamanho.altura)
    return Janela((x0, y0, x0 + tamanho.largura, y0 + tamanho.altura), (0, topo, largura, altura))


def janelas(plano: Plano, tempo: float, fonte: Fonte, topo_da_legenda: int) -> list[Janela]:
    """O que se vê da imagem do episódio em `tempo`, sem contar o fundo desfocado."""
    nome = disposicao(plano)
    if nome == APOIO:
        if "area" in plano.divisao[0]:
            largura, altura, x, y = lugar_do_apoio(plano, fonte)
            return [Janela(area_do_plano(plano), (x, y, largura, altura))]
        return [_janela(plano, tempo, fonte, LARGURA, ALTURA_DE_BAIXO, ALTURA_DE_CIMA)]
    if nome == CONTEUDO:
        largura, altura, x, y = lugar_do_conteudo(plano, fonte)
        embaixo = _janela(pessoa_do_conteudo(plano), tempo, fonte, LARGURA, ALTURA_DE_BAIXO, ALTURA_DE_CIMA)
        return [Janela(area_do_plano(plano), (x, y, largura, altura)), embaixo]
    if nome == CARTAO:
        largura, altura, x, y = lugar_do_cartao(plano, fonte, topo_da_legenda)
        return [Janela(area_do_plano(plano), (x, y, largura, altura))]
    if nome == INTEIRO or fonte.em_pe and nome not in (CHEIO, DUPLA, MEDIO):
        largura, altura, x, y = lugar_do_inteiro(plano, fonte, topo_da_legenda)
        return [Janela(area_do_plano(plano), (x, y, largura, altura))]
    if nome in (DUPLA, DIVIDIDA):
        alturas = (ALTURA_DE_CIMA, ALTURA_DE_BAIXO) if nome == DUPLA else (ALTURA // 2, ALTURA // 2)
        cima, baixo = paineis(plano)
        return [_janela(cima, tempo, fonte, LARGURA, alturas[0], 0), _janela(baixo, tempo, fonte, LARGURA, alturas[1], alturas[0])]
    altura, topo = {CHEIO: (ALTURA, 0), MEDIO: (ALTURA_MEDIO, topo_do_medio(plano))}.get(nome, (ALTURA_DE_BAIXO, TOPO_DA_FAIXA))
    return [_janela(plano, tempo, fonte, LARGURA, altura, topo)]


def onde_aparece(rosto: Rosto, vistas: list[Janela]) -> NaTela | None:
    """A melhor aparição do rosto entre as `vistas`; None se ele está fora de todas."""
    x, y, largura, altura = rosto
    melhor: NaTela | None = None
    for vista in vistas:
        fx0, fy0, fx1, fy1 = vista.fonte
        x0, y0 = max(x - largura / 2, fx0), max(y - altura / 2, fy0)
        x1, y1 = min(x + largura / 2, fx1), min(y + altura / 2, fy1)
        if x1 <= x0 or y1 <= y0:
            continue
        fracao = (x1 - x0) * (y1 - y0) / (largura * altura)
        tx, ty, tl, ta = vista.tela
        sx, sy = tl / (fx1 - fx0), ta / (fy1 - fy0)
        caixa = (tx + (x0 - fx0) * sx, ty + (y0 - fy0) * sy, tx + (x1 - fx0) * sx, ty + (y1 - fy0) * sy)
        if melhor is None or fracao > melhor.fracao:
            melhor = NaTela(caixa, fracao)
    return melhor
