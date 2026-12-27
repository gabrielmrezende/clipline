"""Reenquadrar à mão: as cenas do corte para a tela e a mudança da janela de cada uma.

Quem desenha continua sendo a montagem. Aqui só se lê e se grava o `enquadramento.json`: a pessoa arrasta a janela sobre o
quadro do vídeo original, e o corte é montado de novo com ela. A partir daí o arquivo é da pessoa (ver `autoria.py`).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from esteira.acompanhar import Janela
from esteira.planos import PROPORCAO_FAIXA, PROPORCAO_PAINEL, Plano, centro_em, dividir_em_segmentos, paineis
from esteira.quadro import (
    ALTURA, ALTURA_DE_BAIXO, ALTURA_DE_CIMA, ALTURA_MEDIO, CHEIO, DIVIDIDA, DUPLA, FAIXA, INTEIRO, LARGURA, MEDIO, SANGRIA,
    TOPO_DA_FAIXA, TOPO_MEDIO, Fonte, disposicao, plano_inteiro, tamanho_do_recorte,
)
from esteira.tela import Painel, Tela

ZOOM = (1.0, 2.0)  # os limites da montagem
VISIVEL = 0.2  # segundos: cena mais curta que isso ninguém chega a ver
MESMA_PESSOA = 0.5  # larguras da janela: arrastada mais que isso, ela foi para outra pessoa, e o caminho de antes não vale
APOIO_AO_REDOR = 0.98  # com uma foto em cima, quem fala aparece embaixo quase na altura inteira do quadro
# Onde cada janela fica na tela em pé: (topo, altura) em pixels de 1920.
LUGARES: dict[str, tuple[tuple[int, int], ...]] = {
    CHEIO: ((0, ALTURA),), MEDIO: ((TOPO_MEDIO, ALTURA_MEDIO),), FAIXA: ((TOPO_DA_FAIXA, round(LARGURA / PROPORCAO_FAIXA)),),
    DUPLA: ((0, ALTURA_DE_CIMA), (ALTURA_DE_CIMA, ALTURA_DE_BAIXO)), INTEIRO: (),
    DIVIDIDA: ((0, round(LARGURA / PROPORCAO_PAINEL)), (ALTURA // 2, round(LARGURA / PROPORCAO_PAINEL))),
}


@dataclass(frozen=True)
class Cena:
    """Um plano do jeito que ele aparece no corte."""

    plano: Plano
    em: float  # segundo do corte em que aparece pela primeira vez
    dura: float  # quanto tempo fica na tela, somado
    instante: float  # segundo do episódio do quadro que a tela mostra


@dataclass(frozen=True)
class Mudanca:
    numero: int  # a cena, contada de 1
    tela: str  # CHEIO ou INTEIRO troca a disposição; "" mantém
    janelas: tuple[tuple[float, float, float], ...] = ()  # centro x, centro y e zoom de cada janela, de cima para baixo


def cenas(faixas: Sequence[tuple[float, float]], planos: Sequence[Plano]) -> list[Cena]:
    """As cenas do corte, na ordem. Um trecho sem plano entra como a cena de centro que a montagem inventa para ele."""
    juntas: list[tuple[Plano, list[tuple[float, float, float]]]] = []
    passado = 0.0
    for de, ate, plano in dividir_em_segmentos(list(faixas), list(planos)):
        partes = next((p for outro, p in juntas if outro is plano), None)
        if partes is None:
            juntas.append((plano, partes := []))
        partes.append((de, ate, passado))
        passado += ate - de
    saida = []
    for plano, partes in juntas:
        dura = sum(ate - de for de, ate, _ in partes)
        if dura < VISIVEL:
            continue
        maior = max(partes, key=lambda p: p[1] - p[0])
        saida.append(Cena(plano, round(partes[0][2], 2), round(dura, 2), round((maior[0] + maior[1]) / 2, 3)))
    return saida


def _lugares(nome: str, tela: Tela) -> tuple[Painel, ...]:
    """Onde cada janela da disposição fica na tela. Vazio: não há janela para mover (a imagem inteira, um slide)."""
    if tela.em_pe:
        return tuple(Painel(0, topo, LARGURA, altura) for topo, altura in LUGARES.get(nome, ()))
    if nome in (CHEIO, FAIXA, MEDIO):
        return (Painel(0, 0, *tela.tamanho),)
    return tela.dupla if nome in (DUPLA, DIVIDIDA) else ()


def _proporcao(onde: Painel, fonte: Fonte) -> float:
    """Largura da janela dividida pela altura dela, contando a forma do quadro original."""
    return onde.largura / onde.altura / fonte.proporcao


def janelas(cena: Cena, fonte: Fonte) -> list[dict]:
    """Cada janela da cena sobre o quadro original (centro e zoom no instante mostrado) e o lugar dela na tela."""
    nome = disposicao(cena.plano)
    alvos = paineis(cena.plano) if nome in (DUPLA, DIVIDIDA) else [cena.plano]
    saida, tela = [], fonte.tela
    for alvo, onde in zip(alvos, _lugares(nome, tela)):
        x, y = centro_em(alvo, cena.instante)
        saida.append({"x": round(x, 4), "y": round(y, 4), "zoom": round(alvo.zoom, 3), "proporcao": round(_proporcao(onde, fonte), 4),
                      "topo": round(onde.y / tela.altura, 4), "altura": round(onde.altura / tela.altura, 4),
                      "esquerda": round(onde.x / tela.largura, 4), "largura": round(onde.largura / tela.largura, 4)})
    return saida


def para_a_tela(lista: Sequence[Cena], fonte: Fonte) -> list[dict]:
    return [{"numero": k, "em": c.em, "dura": c.dura, "tela": disposicao(c.plano), "segue": _segue(c.plano),
             "janelas": janelas(c, fonte)} for k, c in enumerate(lista, 1)]


def _segue(plano: Plano) -> bool:
    return bool(plano.trajeto) or any(isinstance(p, dict) and p.get("trajeto") for p in plano.divisao or [])


# --- mudar --------------------------------------------------------------------------------------------------------


def _preso(centro: float, tamanho: float) -> float:
    metade = min(tamanho, 1.0) / 2
    return round(min(max(centro, metade), 1 - metade), 4)


def _mover(alvo: Plano, instante: float, nova: tuple[float, float, float], onde: Painel, fonte: Fonte) -> Plano:
    """`alvo` com o centro e o zoom novos no `instante` mostrado. Se ele segue a pessoa, o caminho anda junto."""
    x, y, zoom = nova
    zoom = min(max(zoom, ZOOM[0]), max(ZOOM[1], alvo.zoom))
    janela = tamanho_do_recorte(zoom, fonte, *onde.tamanho)
    x, y = _preso(x, janela.largura), _preso(y, janela.altura)
    antes = centro_em(alvo, instante)
    dx, dy = x - antes[0], y - antes[1]
    if not alvo.trajeto or abs(dx) > MESMA_PESSOA * janela.largura:
        return replace(alvo, x=x, y=y, zoom=round(zoom, 3), trajeto=None)
    trajeto = [[t, _preso(px + dx, janela.largura), _preso(py + dy, janela.altura)] for t, px, py in alvo.trajeto]
    return replace(alvo, x=_preso(alvo.x + dx, janela.largura), y=_preso(alvo.y + dy, janela.altura), zoom=round(zoom, 3), trajeto=trajeto)


def _mostra(rosto: Sequence[float], x: float, y: float, janela: Janela) -> bool:
    return abs(rosto[0] - x) < janela.largura / 2 and abs(rosto[1] - y) < janela.altura / 2


def _um_quadro(plano: Plano, instante: float, nova: tuple[float, float, float], nome: str, fonte: Fonte) -> Plano:
    onde, igual = _lugares(nome, fonte.tela)[0], disposicao(plano) == nome
    movido = _mover(plano if igual else replace(plano, trajeto=None, divisao=None), instante, nova, onde, fonte)
    if nome == FAIXA:
        return movido
    antes = plano.divisao[0] if igual else {}
    x, y = centro_em(movido, instante)
    janela = tamanho_do_recorte(movido.zoom, fonte, *onde.tamanho)
    rosto = antes.get("rosto")
    if isinstance(rosto, list) and len(rosto) == 4 and _mostra(rosto, x, y, janela):
        painel = dict(antes)
    else:  # a foto dividida precisa saber que parte do quadro mostrar embaixo, e o rosto medido era de outra pessoa
        metade = min(_proporcao(fonte.tela.apoio[1], fonte) * APOIO_AO_REDOR, 1 - 2 * SANGRIA) / 2
        meio = min(max(x, SANGRIA + metade), 1 - SANGRIA - metade)
        painel = {"quadro": nome, "area": [round(v, 4) for v in (meio - metade, SANGRIA, meio + metade, 1 - SANGRIA)]}
    return replace(movido, divisao=[painel])


def mudar(cena: Cena, mudanca: Mudanca, fonte: Fonte) -> Plano:
    """O plano da cena com o que a pessoa pediu. ValueError diz o que não dá."""
    plano, atual = cena.plano, disposicao(cena.plano)
    nome = mudanca.tela or atual
    if nome not in (atual, CHEIO, INTEIRO):
        raise ValueError(f"a cena {mudanca.numero} não pode virar {nome!r}")
    if nome == INTEIRO:
        return plano if atual == INTEIRO else plano_inteiro(plano.inicio, plano.fim, None)
    lugares = _lugares(nome, fonte.tela)
    if not lugares:
        raise ValueError(f"a cena {mudanca.numero} mostra a imagem inteira e não tem janela para mover")
    if len(mudanca.janelas) != len(lugares):
        raise ValueError(f"a cena {mudanca.numero} precisa de {len(lugares)} janela(s)")
    if nome not in (DUPLA, DIVIDIDA):
        return _um_quadro(plano, cena.instante, mudanca.janelas[0], nome, fonte)
    novos = []
    for metade, antes, nova, onde in zip(paineis(plano), plano.divisao, mudanca.janelas, lugares):
        movida = _mover(metade, cena.instante, nova, onde, fonte)
        painel = {**antes, "x": movida.x, "y": movida.y, "zoom": movida.zoom}
        painel.pop("trajeto", None)
        novos.append({**painel, "trajeto": movida.trajeto} if movida.trajeto else painel)
    return replace(plano, divisao=novos)


def aplicar(lista: Sequence[Cena], planos: Sequence[Plano], mudancas: Sequence[Mudanca], fonte: Fonte) -> list[Plano]:
    """Todos os planos do arquivo com as cenas mudadas no lugar das de antes."""
    novos = {}
    for m in mudancas:
        if not 1 <= m.numero <= len(lista) or m.numero in novos:
            raise ValueError(f"a cena {m.numero} não existe neste corte")
        novos[m.numero] = (lista[m.numero - 1].plano, mudar(lista[m.numero - 1], m, fonte))
    trocas = [par for par in novos.values() if par[1] != par[0]]
    if not trocas:
        raise ValueError("o enquadramento já está assim")
    ficam = [next((novo for antes, novo in trocas if antes is p), p) for p in planos]
    inventados = [novo for antes, novo in trocas if not any(antes is p for p in planos)]
    return sorted([*ficam, *inventados], key=lambda p: p.inicio)
