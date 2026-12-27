"""Os filtros do ffmpeg das disposições do quadro cheio (`quadro.py`). O `render.py` chama só `filtro_do_quadro`."""

from dataclasses import replace

from esteira.planos import PROPORCAO_FAIXA, Plano, _conferir_trajeto, _expressao, _interpolar, paineis
from esteira.quadro import (
    ALTURA, ALTURA_DE_BAIXO, ALTURA_DE_CIMA, ALTURA_MEDIO, APOIO, CHEIO, DIVIDIDA, DUPLA, FAIXA, FUNDO_LIMPO, INTEIRO,
    LARGURA, MEDIO, TOPO_DA_FAIXA, TOPO_LIVRE, TOPO_MEDIO, Fonte, ampliacao, area_do_plano, caber, disposicao, tamanho_do_recorte,
)

FIM_DO_FILTRO = "fps=30,setsar=1,format=yuv420p"
AMPLIACAO_COM_REALCE = 1.4  # daqui para cima, o contorno que a ampliação amacia ganha um realce leve
REALCE = "cas=strength=0.4:planes=1"
DISSOLVER = 110  # px da borda do recorte 4:5 que somem no desfoque
ALTURA_MAXIMA_DO_INTEIRO = 1036  # a da faixa
FOLGA_ACIMA_DA_LEGENDA = 24
LINHA_DA_EMENDA = 6  # px
ABAIXO_DA_EMENDA, BASE_DO_APOIO = 100, 1620  # px; a legenda ocupa até 90 px abaixo da emenda
ACIMA_DO_MEIO = 0.8  # um vídeo 4:5 fica um pouco acima do meio: embaixo é onde os aplicativos cobrem mais


def _par(valor: float) -> int:
    return round(valor / 2) * 2


def _canto(centro: float, tamanho: int, total: int) -> float:
    return min(max(centro * total - tamanho / 2, 0.0), float(total - tamanho))


def recortar(alvo: Plano, painel: tuple[int, int], fonte: Fonte, de: float, ate: float) -> str:
    """O recorte de `alvo` (x, y, zoom, trajeto) no tamanho do `painel`, como uma corrente de filtros.

    Com trajeto, amplia primeiro e recorta depois: o crop só anda de pixel em pixel, e um pixel da fonte ampliado duas
    ou três vezes faria a imagem andar aos trancos."""
    janela = tamanho_do_recorte(alvo.zoom, fonte, *painel)
    w, h = min(_par(janela.largura * fonte.largura), fonte.largura), min(_par(janela.altura * fonte.altura), fonte.altura)
    realce = f",{REALCE}" if ampliacao(alvo.zoom, fonte, *painel) >= AMPLIACAO_COM_REALCE else ""
    if not alvo.trajeto:
        x, y = _canto(alvo.x, w, fonte.largura), _canto(alvo.y, h, fonte.altura)
        return f"crop={w}:{h}:{int(x) // 2 * 2}:{int(y) // 2 * 2},scale={painel[0]}:{painel[1]}:flags=lanczos{realce}"
    _conferir_trajeto(alvo.trajeto)
    dentro = [(t, px, py) for t, px, py in alvo.trajeto if de < t < ate]
    pontos = [(de, *_interpolar(alvo.trajeto, de)), *dentro, (ate, *_interpolar(alvo.trajeto, ate))]
    xs = [_canto(px, w, fonte.largura) for _, px, _ in pontos]
    ys = [_canto(py, h, fonte.altura) for _, _, py in pontos]
    x0, y0 = int(min(xs)) // 2 * 2, int(min(ys)) // 2 * 2
    w0 = min(-int(-(max(xs) - x0 + w) // 2) * 2, fonte.largura - x0)
    h0 = min(-int(-(max(ys) - y0 + h) // 2) * 2, fonte.altura - y0)
    escala_x, escala_y = painel[0] / w, painel[1] / h
    grande = _par(w0 * escala_x), _par(h0 * escala_y)

    def andar(valores: list[float], origem: int, escala: float, sobra: int) -> int | str:
        return _expressao([
            (t - de, min(max(round((v - origem) * escala), 0), sobra)) for (t, _, _), v in zip(pontos, valores)
        ])

    x, y = andar(xs, x0, escala_x, grande[0] - painel[0]), andar(ys, y0, escala_y, grande[1] - painel[1])
    return (
        f"crop={w0}:{h0}:{x0}:{y0},scale={grande[0]}:{grande[1]}:flags=lanczos,format=yuv444p,"
        f"crop={painel[0]}:{painel[1]}:{x}:{y}:exact=1,format=yuv420p{realce}"
    )


def desfocar(largura: int = LARGURA, altura: int = ALTURA) -> str:
    """O fundo: a própria imagem cobrindo a tela, desfocada e mais escura. Desfoca pequeno e amplia: fica igual ao
    desfoque em tamanho cheio e custa uma fração do tempo."""
    pequena = f"{_par(largura / 4)}:{_par(altura / 4)}"
    return (
        f"scale={pequena}:force_original_aspect_ratio=increase,crop={pequena},gblur=sigma=11,"
        f"scale={largura}:{altura}:flags=bicubic,eq=brightness=-0.09:saturation=1.15"
    )


def cor_da_imagem(largura: int = LARGURA, altura: int = ALTURA) -> str:
    """O fundo limpo: a cor média da própria imagem, escura e sem textura."""
    return f"scale=1:1:flags=area,scale={largura}:{altura}:flags=neighbor,eq=brightness=-0.3:contrast=0.55:saturation=0.8"


def _medio(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    mascara = (
        f"color=c=white:s={LARGURA}x{ALTURA_MEDIO}:r=30:d=0.04,format=gray,"
        f"geq=lum='255*min(1,min(Y,{ALTURA_MEDIO - 1}-Y)/{DISSOLVER})',loop=loop=-1:size=1:start=0"
    )
    return (
        f"[{entrada}]fps=30,{recortar(plano, (LARGURA, ALTURA_MEDIO), fonte, de, ate)},split=2[{saida}a][{saida}b];"
        f"[{saida}a]{desfocar()}[{saida}f];{mascara}[{saida}m];"
        f"[{saida}b][{saida}m]alphamerge=shortest=1[{saida}c];"
        f"[{saida}f][{saida}c]overlay=0:{TOPO_MEDIO}:shortest=1,{FIM_DO_FILTRO}[{saida}]"
    )


def _recorte_da_area(plano: Plano, fonte: Fonte) -> str:
    x0, y0, x1, y1 = area_do_plano(plano)
    x, y = int(x0 * fonte.largura) // 2 * 2, int(y0 * fonte.altura) // 2 * 2
    return f"crop={_par((x1 - x0) * fonte.largura)}:{_par((y1 - y0) * fonte.altura)}:{x}:{y}"


def lugar_do_inteiro(plano: Plano, fonte: Fonte, topo_da_legenda: int) -> tuple[int, int, int, int]:
    """Largura, altura, x e y da imagem inteira na tela: acima da legenda e abaixo do título. A de um vídeo que já é
    vertical usa a tela toda, com a legenda por cima, como no vídeo de quem gravou em pé."""
    if fonte.em_pe:
        largura, altura, x, y = caber(area_do_plano(plano), fonte, 0, ALTURA)
        return largura, altura, x, round(y * ACIMA_DO_MEIO / 2) * 2
    base = topo_da_legenda - FOLGA_ACIMA_DA_LEGENDA
    topo = max(TOPO_LIVRE, (TOPO_LIVRE + base - ALTURA_MAXIMA_DO_INTEIRO) // 2) if base - TOPO_LIVRE >= 400 else 0
    return caber(area_do_plano(plano), fonte, topo, max(base, topo + 400))


def _inteiro(entrada: str, saida: str, plano: Plano, fonte: Fonte, topo_da_legenda: int) -> str:
    largura, altura, x, y = lugar_do_inteiro(plano, fonte, topo_da_legenda)
    if (largura, altura) == (LARGURA, ALTURA):
        return f"[{entrada}]{_recorte_da_area(plano, fonte)},scale={LARGURA}:{ALTURA}:flags=lanczos,{FIM_DO_FILTRO}[{saida}]"
    limpo = fonte.em_pe or (plano.divisao or [{}])[0].get("fundo") == FUNDO_LIMPO
    fundo = cor_da_imagem() if limpo else desfocar()
    return (
        f"[{entrada}]{_recorte_da_area(plano, fonte)},split=2[{saida}a][{saida}b];[{saida}a]{fundo}[{saida}f];"
        f"[{saida}b]scale={largura}:{altura}:flags=lanczos[{saida}c];"
        f"[{saida}f][{saida}c]overlay={x}:{y},{FIM_DO_FILTRO}[{saida}]"
    )


def _dupla(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    cima, baixo = paineis(plano)
    linha = f"drawbox=x=0:y={ALTURA_DE_CIMA - LINHA_DA_EMENDA // 2}:w={LARGURA}:h={LINHA_DA_EMENDA}:color=black:t=fill"
    return (
        f"[{entrada}]split=2[{saida}c][{saida}b];"
        f"[{saida}c]{recortar(cima, (LARGURA, ALTURA_DE_CIMA), fonte, de, ate)},setsar=1[{saida}c2];"
        f"[{saida}b]{recortar(baixo, (LARGURA, ALTURA_DE_BAIXO), fonte, de, ate)},setsar=1[{saida}b2];"
        f"[{saida}c2][{saida}b2]vstack=inputs=2,{linha},{FIM_DO_FILTRO}[{saida}]"
    )


def lugar_do_apoio(plano: Plano, fonte: Fonte) -> tuple[int, int, int, int]:
    """Onde a imagem inteira (grupo, slide) entra na parte de baixo: entre a legenda da emenda e a área que o TikTok cobre."""
    return caber(area_do_plano(plano), fonte, ALTURA_DE_CIMA + ABAIXO_DA_EMENDA, BASE_DO_APOIO)


def _apoio(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    """Quem fala na parte de baixo. A de cima sai preta: é onde entra a foto (`foto_em_cima.py`)."""
    fim = f"pad={LARGURA}:{ALTURA}:0:{ALTURA_DE_CIMA}:black,{FIM_DO_FILTRO}[{saida}]"
    painel = plano.divisao[0]
    if "area" not in painel:
        return f"[{entrada}]fps=30,{recortar(plano, (LARGURA, ALTURA_DE_BAIXO), fonte, de, ate)},{fim}"
    largura, altura, x, y = lugar_do_apoio(plano, fonte)
    lados = LARGURA, ALTURA_DE_BAIXO
    fundo = cor_da_imagem(*lados) if painel.get("fundo") == FUNDO_LIMPO else desfocar(*lados)
    return (
        f"[{entrada}]{_recorte_da_area(plano, fonte)},split=2[{saida}a][{saida}b];[{saida}a]{fundo}[{saida}f];"
        f"[{saida}b]scale={largura}:{altura}:flags=lanczos[{saida}c];[{saida}f][{saida}c]overlay={x}:{y - ALTURA_DE_CIMA},{fim}"
    )


def _faixa_estreita(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    """A faixa de um vídeo quadrado: o recorte certo é mais baixo que o quadro, senão a imagem sairia achatada."""
    return (
        f"[{entrada}]fps=30,split=2[{saida}a][{saida}b];[{saida}a]{desfocar()}[{saida}f];"
        f"[{saida}b]{recortar(plano, (LARGURA, ALTURA_DE_BAIXO), fonte, de, ate)}[{saida}c];"
        f"[{saida}f][{saida}c]overlay=0:{TOPO_DA_FAIXA},{FIM_DO_FILTRO}[{saida}]"
    )


def so_no_quadro(plano: Plano, largura: int, altura: int, acha_quem_fala: bool) -> bool:
    """O plano é das disposições daqui. Com quem fala achado sozinho, também a faixa de uma fonte estreita demais para
    ela (quadrada ou em pé), que a conta de sempre achata; sem isso, o corte sai como sempre saiu."""
    nome = disposicao(plano)
    return nome not in (FAIXA, DIVIDIDA) or acha_quem_fala and nome == FAIXA and largura / altura < PROPORCAO_FAIXA


def filtro_do_quadro(
    entrada: str, saida: str, plano: Plano, largura: int, altura: int, de: float, ate: float, topo_da_legenda: int
) -> str:
    nome, fonte = disposicao(plano), Fonte(largura, altura)
    if nome == CHEIO:
        return f"[{entrada}]{recortar(plano, (LARGURA, ALTURA), fonte, de, ate)},{FIM_DO_FILTRO}[{saida}]"
    if nome == MEDIO:
        return _medio(entrada, saida, plano, fonte, de, ate)
    if nome == APOIO:
        return _apoio(entrada, saida, plano, fonte, de, ate)
    if nome == DUPLA:
        return _dupla(entrada, saida, plano, fonte, de, ate)
    if nome != INTEIRO and not fonte.em_pe:
        return _faixa_estreita(entrada, saida, plano, fonte, de, ate)
    return _inteiro(entrada, saida, plano, fonte, topo_da_legenda)
