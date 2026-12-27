"""Os filtros do ffmpeg das disposições do quadro cheio (`quadro.py`). O `render.py` chama só `filtro_do_quadro`."""

from esteira.planos import PROPORCAO_FAIXA, Plano, _conferir_trajeto, _expressao, _interpolar, paineis
from esteira.quadro import (
    ALTURA, ALTURA_DE_BAIXO, ALTURA_MEDIO, APOIO, CARTAO, CHEIO, CONTEUDO, DIVIDIDA, DUPLA, EM_PE, FAIXA, FUNDO_LIMPO, INTEIRO,
    LARGURA, MEDIO, TOPO_DA_FAIXA, Fonte, ampliacao, area_do_plano, caber, caber_no, disposicao, paineis_da_tela,
    pessoa_do_conteudo, proporcao_da_area, tamanho_do_recorte, topo_do_medio,
)
from esteira.tela import VERTICAL, Painel, Tela

FIM_DO_FILTRO = "fps=30,setsar=1,format=yuv420p"
AMPLIACAO_COM_REALCE = 1.4  # daqui para cima, o contorno que a ampliação amacia ganha um realce leve
REALCE = "cas=strength=0.4:planes=1"
DISSOLVER = 110  # px da borda do recorte 4:5 que somem no desfoque
QUASE_QUADRADA = 1.45  # largura / altura; precisa de altura para não encolher nos lados (`Tela.topo_do_quadrado`)
TOPO_DO_CONTEUDO = 130  # abaixo das abas dos aplicativos
MARGEM_DA_IMAGEM = 40  # px até a borda, nas telas em que os aplicativos não cobrem nada
ACIMA_DA_EMENDA = 96  # px; a legenda na emenda ocupa isso para cima
FOLGA_ACIMA_DA_LEGENDA = 24
LINHA_DA_EMENDA = 6  # px
ABAIXO_DA_EMENDA, BASE_DO_APOIO = 100, 1620  # px; a legenda ocupa até 90 px abaixo da emenda
APROXIMACAO_LENTA = 0.05  # quanto uma imagem parada cresce, devagar, antes de voltar
VAIVEM = (10.0, 20.0)  # s de ida e volta: o dobro do plano, dentro destes limites
CANTO_DO_CARTAO = 30
FUNDO_SEM_LETRAS = 30  # força do desfoque: um título grande na capa não pode ser lido atrás dela
FUNDO_DO_CARTAO = 0.55  # quanto sobra da luz do fundo: a imagem é a mesma do cartão, e sem isso ele some nela
FUNDO_DO_EM_PE = 0.7  # o mesmo, dos dois lados de um vídeo em pé na tela deitada
ALTURA_DA_ONDA, VAO_DA_ONDA = VERTICAL.onda[1], 52  # a onda da voz fica entre o cartão e a legenda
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


def _escurecer(sobra: float) -> str:
    return f"colorchannelmixer=rr={sobra}:gg={sobra}:bb={sobra}"


def desfocar(largura: int = LARGURA, altura: int = ALTURA, forca: int = 11) -> str:
    """O fundo: a própria imagem cobrindo a tela, desfocada e mais escura. Desfoca pequeno e amplia: fica igual ao
    desfoque em tamanho cheio e custa uma fração do tempo."""
    pequena = f"{_par(largura / 4)}:{_par(altura / 4)}"
    return (
        f"scale={pequena}:force_original_aspect_ratio=increase,crop={pequena},gblur=sigma={forca},"
        f"scale={largura}:{altura}:flags=bicubic,eq=brightness=-0.09:saturation=1.15"
    )


def cor_da_imagem(largura: int = LARGURA, altura: int = ALTURA) -> str:
    """O fundo limpo: a cor média da própria imagem, escura e sem textura."""
    return f"scale=1:1:flags=area,scale={largura}:{altura}:flags=neighbor,eq=brightness=-0.3:contrast=0.55:saturation=0.8"


def vaivem(plano: Plano, de: float) -> str:
    """O movimento lento de uma imagem parada: aproxima e volta, sem começar nem parar de uma vez. `de` é o tempo do
    episódio em que este pedaço começa: o movimento continua de um pedaço do plano para o outro."""
    periodo = min(max(2 * (plano.fim - plano.inicio), VAIVEM[0]), VAIVEM[1])
    z = f"(1+{APROXIMACAO_LENTA / 2}*(1-cos(2*PI*({de - plano.inicio:.3f}+in/30)/{periodo:.2f})))"
    x0, y0, x1, y1 = f"W/2-W/2/{z}", f"H/2-H/2/{z}", f"W/2+W/2/{z}", f"H/2+H/2/{z}"
    return (
        f"perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{y1}':x3='{x1}':y3='{y1}'"
        ":interpolation=cubic:eval=frame"
    )


def _lento(plano: Plano, de: float) -> str:
    return f",{vaivem(plano, de)}" if (plano.divisao or [{}])[0].get("lento") else ""


def _medio(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    mascara = (
        f"color=c=white:s={LARGURA}x{ALTURA_MEDIO}:r=30:d=0.04,format=gray,"
        f"geq=lum='255*min(1,min(Y,{ALTURA_MEDIO - 1}-Y)/{DISSOLVER})'"
    )  # um quadro só, que o alphamerge repete: em laço com shortest=1, cada trecho perdia o último quadro
    return (
        f"[{entrada}]fps=30,{recortar(plano, (LARGURA, ALTURA_MEDIO), fonte, de, ate)}{_lento(plano, de)},split=2[{saida}a][{saida}b];"
        f"[{saida}a]{desfocar()}[{saida}f];{mascara}[{saida}m];"
        f"[{saida}b][{saida}m]alphamerge[{saida}c];"
        f"[{saida}f][{saida}c]overlay=0:{topo_do_medio(plano)}:shortest=1,{FIM_DO_FILTRO}[{saida}]"
    )


def _recorte_da_area(plano: Plano, fonte: Fonte) -> str:
    x0, y0, x1, y1 = area_do_plano(plano)
    w, h = _par((x1 - x0) * fonte.largura), _par((y1 - y0) * fonte.altura)
    x, y = min(_par(x0 * fonte.largura), fonte.largura - w), min(_par(y0 * fonte.altura), fonte.altura - h)
    return f"crop={w}:{h}:{max(0, x)}:{max(0, y)}"


def lugar_do_inteiro(plano: Plano, fonte: Fonte, topo_da_legenda: int) -> tuple[int, int, int, int]:
    """Largura, altura, x e y da imagem inteira na tela: acima da legenda e abaixo do título. A de um vídeo que já é
    vertical usa a tela toda, com a legenda por cima, como no vídeo de quem gravou em pé. Na tela deitada, qualquer uma."""
    proporcao, tela = proporcao_da_area(area_do_plano(plano), fonte), fonte.tela
    if fonte.em_pe or proporcao <= EM_PE or tela.deitada or not tela.em_pe and fonte.enche(area_do_plano(plano)):
        largura, altura, x, y = caber(area_do_plano(plano), fonte, 0, tela.altura)
        return largura, altura, x, round(y * ACIMA_DO_MEIO / 2) * 2
    base = topo_da_legenda - FOLGA_ACIMA_DA_LEGENDA
    livre = tela.topo_do_quadrado if proporcao < QUASE_QUADRADA else tela.topo_livre
    topo = max(livre, (livre + base - tela.altura_do_inteiro) // 2) if base - livre >= 400 else 0
    return caber(area_do_plano(plano), fonte, topo, max(base, topo + 400))


def _inteiro(entrada: str, saida: str, plano: Plano, fonte: Fonte, topo_da_legenda: int, de: float) -> str:
    largura, altura, x, y = lugar_do_inteiro(plano, fonte, topo_da_legenda)
    painel, lento = (plano.divisao or [{}])[0], _lento(plano, de)
    antes = "fps=30," if lento else ""
    tela = fonte.tela
    if (largura, altura) == tela.tamanho:
        cheia = f"scale={tela.largura}:{tela.altura}:flags=lanczos"
        return f"[{entrada}]{antes}{_recorte_da_area(plano, fonte)},{cheia}{lento},{FIM_DO_FILTRO}[{saida}]"
    limpo = fonte.em_pe or painel.get("fundo") == FUNDO_LIMPO
    fundo = cor_da_imagem(*tela.tamanho) if limpo else desfocar(*tela.tamanho)
    if tela.deitada and painel.get("fundo") != FUNDO_LIMPO:  # sobra muita tela dos lados: uma cor lisa pareceria um defeito
        fundo = f"{desfocar(*tela.tamanho, forca=FUNDO_SEM_LETRAS)},{_escurecer(FUNDO_DO_EM_PE)}"
    return (
        f"[{entrada}]{antes}{_recorte_da_area(plano, fonte)},split=2[{saida}a][{saida}b];[{saida}a]{fundo}[{saida}f];"
        f"[{saida}b]scale={largura}:{altura}:flags=lanczos{lento}[{saida}c];"
        f"[{saida}f][{saida}c]overlay={x}:{y},{FIM_DO_FILTRO}[{saida}]"
    )


def lugar_do_cartao(plano: Plano, fonte: Fonte, topo_da_legenda: int) -> tuple[int, int, int, int]:
    """Onde a imagem parada entra: com margem dos lados, no meio do que sobra entre o título e a legenda, com a onda."""
    tela = fonte.tela
    topo, maior = tela.cartao
    base = max(topo_da_legenda - FOLGA_ACIMA_DA_LEGENDA, topo + tela.altura * 5 // 16)
    onda = VAO_DA_ONDA + tela.onda[1]
    proporcao = proporcao_da_area(area_do_plano(plano), fonte)
    largura = min(maior, (base - topo - onda) * proporcao)
    largura, altura = _par(largura), _par(largura / proporcao)
    return largura, altura, (tela.largura - largura) // 4 * 2, _par(topo + (base - topo - onda - altura) / 2)


def _cartao(entrada: str, saida: str, plano: Plano, fonte: Fonte, topo_da_legenda: int, de: float) -> str:
    """A imagem inteira num cartão de cantos redondos, sobre ela mesma grande e escura. A onda entra depois, com o som do
    corte (`audiograma.py`)."""
    largura, altura, x, y = lugar_do_cartao(plano, fonte, topo_da_legenda)
    r = CANTO_DO_CARTAO
    longe = f"hypot(max(abs(X-{(largura - 1) / 2})-{(largura - 1) / 2 - r},0),max(abs(Y-{(altura - 1) / 2})-{(altura - 1) / 2 - r},0))"
    mascara = (
        f"color=c=white:s={largura}x{altura}:r=30:d=0.04,format=gray,geq=lum='255*clip({r}-{longe}+0.5,0,1)'"
    )
    return (
        f"[{entrada}]fps=30,{_recorte_da_area(plano, fonte)},split=2[{saida}a][{saida}b];"
        f"[{saida}a]{desfocar(*fonte.tela.tamanho, forca=FUNDO_SEM_LETRAS)},{_escurecer(FUNDO_DO_CARTAO)}[{saida}f];{mascara}[{saida}m];"
        f"[{saida}b]scale={largura}:{altura}:flags=lanczos,{vaivem(plano, de)},setsar=1[{saida}c];"
        f"[{saida}c][{saida}m]alphamerge[{saida}d];"
        f"[{saida}f][{saida}d]overlay={x}:{y}:shortest=1,{FIM_DO_FILTRO}[{saida}]"
    )


def _juntar(baixo: Painel) -> str:
    """O filtro que põe a segunda metade no lugar: embaixo ou à direita."""
    return "vstack" if baixo.y else "hstack"


def _linha_da_emenda(tela: Tela, baixo: Painel) -> str:
    x, y, w, h = (0, baixo.y - LINHA_DA_EMENDA // 2, tela.largura, LINHA_DA_EMENDA) if baixo.y else (
        baixo.x - LINHA_DA_EMENDA // 2, 0, LINHA_DA_EMENDA, tela.altura)
    return f"drawbox=x={x}:y={y}:w={w}:h={h}:color=black:t=fill"


def _dupla(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    cima, baixo = paineis(plano)
    em_cima, embaixo = paineis_da_tela(plano, fonte.tela)
    return (
        f"[{entrada}]split=2[{saida}c][{saida}b];"
        f"[{saida}c]{recortar(cima, em_cima.tamanho, fonte, de, ate)},setsar=1[{saida}c2];"
        f"[{saida}b]{recortar(baixo, embaixo.tamanho, fonte, de, ate)},setsar=1[{saida}b2];"
        f"[{saida}c2][{saida}b2]{_juntar(embaixo)}=inputs=2,{_linha_da_emenda(fonte.tela, embaixo)},{FIM_DO_FILTRO}[{saida}]"
    )


def lugar_do_conteudo(plano: Plano, fonte: Fonte) -> tuple[int, int, int, int]:
    """Onde o slide entra na parte de cima: entre as abas do aplicativo e a legenda da emenda."""
    onde, baixo = fonte.tela.apoio
    topo = TOPO_DO_CONTEUDO if fonte.tela.em_pe else MARGEM_DA_IMAGEM
    base = onde.altura - (ACIMA_DA_EMENDA if baixo.y else MARGEM_DA_IMAGEM)
    return caber_no(area_do_plano(plano), fonte, Painel(0, topo, onde.largura, base - topo))


def _conteudo(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    """O slide sobre um fundo liso da cor dele, em cima; quem fala embaixo, sem um pedaço do slide junto."""
    largura, altura, x, y = lugar_do_conteudo(plano, fonte)
    lento, (cima, baixo) = _lento(plano, de), fonte.tela.apoio
    return (
        f"[{entrada}]fps=30,split=3[{saida}a][{saida}b][{saida}p];"
        f"[{saida}a]{_recorte_da_area(plano, fonte)},{cor_da_imagem(*cima.tamanho)},setsar=1[{saida}f];"
        f"[{saida}b]{_recorte_da_area(plano, fonte)},scale={largura}:{altura}:flags=lanczos{lento},setsar=1[{saida}c];"
        f"[{saida}f][{saida}c]overlay={x}:{y},setsar=1[{saida}s];"
        f"[{saida}p]{recortar(pessoa_do_conteudo(plano), baixo.tamanho, fonte, de, ate)},setsar=1[{saida}q];"
        f"[{saida}s][{saida}q]{_juntar(baixo)}=inputs=2,{FIM_DO_FILTRO}[{saida}]"
    )


def lugar_do_apoio(plano: Plano, fonte: Fonte) -> tuple[int, int, int, int]:
    """Onde a imagem inteira (grupo, slide) entra na parte de baixo: entre a legenda da emenda e a área que o TikTok cobre."""
    onde, tela = fonte.tela.apoio[1], fonte.tela
    topo = onde.y + (ABAIXO_DA_EMENDA if onde.y else 0)
    base = BASE_DO_APOIO if tela.em_pe else tela.altura - (MARGEM_DA_IMAGEM if onde.y else 0)
    return caber_no(area_do_plano(plano), fonte, Painel(onde.x, topo, onde.largura, base - topo))


def _apoio(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    """Quem fala na parte de baixo. A de cima sai preta: é onde entra a foto (`foto_em_cima.py`)."""
    onde, tela = fonte.tela.apoio[1], fonte.tela
    fim = f"pad={tela.largura}:{tela.altura}:{onde.x}:{onde.y}:black,{FIM_DO_FILTRO}[{saida}]"
    painel = plano.divisao[0]
    if "area" not in painel:
        return f"[{entrada}]fps=30,{recortar(plano, onde.tamanho, fonte, de, ate)},{fim}"
    largura, altura, x, y = lugar_do_apoio(plano, fonte)
    fundo = (cor_da_imagem if painel.get("fundo") == FUNDO_LIMPO else desfocar)(*onde.tamanho)
    return (
        f"[{entrada}]{_recorte_da_area(plano, fonte)},split=2[{saida}a][{saida}b];[{saida}a]{fundo}[{saida}f];"
        f"[{saida}b]scale={largura}:{altura}:flags=lanczos[{saida}c];[{saida}f][{saida}c]overlay={x - onde.x}:{y - onde.y},{fim}"
    )


def _faixa_estreita(entrada: str, saida: str, plano: Plano, fonte: Fonte, de: float, ate: float) -> str:
    """A faixa de um vídeo quadrado: o recorte certo é mais baixo que o quadro, senão a imagem sairia achatada."""
    return (
        f"[{entrada}]fps=30,split=2[{saida}a][{saida}b];[{saida}a]{desfocar()}[{saida}f];"
        f"[{saida}b]{recortar(plano, (LARGURA, ALTURA_DE_BAIXO), fonte, de, ate)}[{saida}c];"
        f"[{saida}f][{saida}c]overlay=0:{TOPO_DA_FAIXA},{FIM_DO_FILTRO}[{saida}]"
    )


def so_no_quadro(plano: Plano, largura: int, altura: int, tela: Tela = VERTICAL) -> bool:
    """O plano é das disposições daqui, ou é a faixa de uma fonte estreita demais para ela (quadrada ou em pé), que a
    conta de sempre achataria. Fora da tela em pé, todos são."""
    if not tela.em_pe:
        return True
    nome = disposicao(plano)
    return nome not in (FAIXA, DIVIDIDA) or nome == FAIXA and largura / altura < PROPORCAO_FAIXA


def filtro_do_quadro(
    entrada: str, saida: str, plano: Plano, largura: int, altura: int, de: float, ate: float, topo_da_legenda: int,
    tela: Tela = VERTICAL,
) -> str:
    nome, fonte = disposicao(plano), Fonte(largura, altura, tela)
    if nome == CHEIO or not tela.em_pe and nome in (FAIXA, MEDIO) and not fonte.em_pe:
        antes = "fps=30," if _lento(plano, de) else ""
        return f"[{entrada}]{antes}{recortar(plano, tela.tamanho, fonte, de, ate)}{_lento(plano, de)},{FIM_DO_FILTRO}[{saida}]"
    if nome == MEDIO:
        return _medio(entrada, saida, plano, fonte, de, ate)
    if nome == APOIO:
        return _apoio(entrada, saida, plano, fonte, de, ate)
    if nome == DUPLA or nome == DIVIDIDA and not tela.em_pe:
        return _dupla(entrada, saida, plano, fonte, de, ate)
    if nome == CONTEUDO:
        return _conteudo(entrada, saida, plano, fonte, de, ate)
    if nome == CARTAO:
        return _cartao(entrada, saida, plano, fonte, topo_da_legenda, de)
    if nome != INTEIRO and not fonte.em_pe:
        return _faixa_estreita(entrada, saida, plano, fonte, de, ate)
    return _inteiro(entrada, saida, plano, fonte, topo_da_legenda, de)
