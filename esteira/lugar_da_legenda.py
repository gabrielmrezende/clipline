"""A legenda e o texto que já vem na imagem: um não fica por cima do outro.

`texto_na_imagem.py` diz o que há na imagem do episódio; aqui essas áreas vão para a tela do corte, com o enquadramento
de cada plano, e cada tela de legenda ganha a altura dela:

- tarja de nome, logotipo ou slide: a legenda desvia enquanto ele está na tela e volta depois;
- legenda queimada (a que muda com a fala): `[legenda] queimada` escolhe. "cobrir" (o padrão) desfoca a de antes e escreve
  a nova no lugar dela; "desviar" deixa a de antes e põe a nova longe; "original" deixa só a de antes.

Se não há lugar livre, o que ficaria atrás da legenda é desfocado: nunca dois textos misturados.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from esteira import legenda_animada, letras, texto_na_imagem
from esteira.aparencia import Visual
from esteira.legenda import FONTSIZE_PADRAO, _tempo_ass, fontsize_das_linhas
from esteira.modelos import Cue
from esteira.na_tela import Janela, janelas
from esteira.planos import Plano
from esteira.quadro import Fonte
from esteira.tela import VERTICAL, Tela
from esteira.texto_na_imagem import LEGENDA, Area

COBRIR, DESVIAR, ORIGINAL = "cobrir", "desviar", "original"
# Entre o cartão do gancho e o texto do post dos aplicativos, no vídeo em pé.
TOPO_LIVRE, BASE_LIVRE = VERTICAL.topo_da_legenda, VERTICAL.fim_da_legenda
FOLGA, FOLGA_MINIMA = 24, 10  # px entre a legenda e outro texto: o bom, e o que ainda serve para ela não ir para longe
FOLGA_DO_ROSTO = 12
FOLGA_FORA_DO_EM_PE = 40  # px do rosto: numa chamada inteira na tela, a legenda passa entre as pessoas, e elas se mexem
PASSO_DA_ALTURA = 10
PASSO_DO_TEMPO = 0.5  # s entre os momentos em que o enquadramento é olhado
MENOR_LETRA = 10  # px de altura na tela: menos que isso ninguém lê
EM_CIMA_DO_TEXTO, EM_CIMA_DO_ROSTO, APERTADA, MUDAR = 1000.0, 400.0, 4.0, 3.0  # custo; andar 100 px do lugar de sempre custa 1
BORDA_DA_TAMPA = (22, 16)  # px que a cobertura passa da legenda queimada, dos lados e em cima
PASSAGEM = 1.6  # s: a cobertura não pisca na troca de uma frase para a outra

Caixa = tuple[float, float, float, float]  # x0, y0, x1, y1 em pixels da tela
Segmento = tuple[float, float, Plano]


@dataclass(frozen=True)
class NaTela:
    """Um texto da imagem do episódio onde ele aparece no corte, dos segundos `inicio` a `fim` do corte."""

    inicio: float
    fim: float
    caixa: Caixa
    tipo: str


def _projetar(area: Area, janela: Janela) -> Caixa | None:
    fx0, fy0, fx1, fy1 = janela.fonte
    x0, y0, x1, y1 = max(area.x0, fx0), max(area.y0, fy0), min(area.x1, fx1), min(area.y1, fy1)
    if x1 <= x0 or y1 <= y0:
        return None
    x, y, largura, altura = janela.tela
    sx, sy = largura / (fx1 - fx0), altura / (fy1 - fy0)
    caixa = (x + (x0 - fx0) * sx, y + (y0 - fy0) * sy, x + (x1 - fx0) * sx, y + (y1 - fy0) * sy)
    return caixa if caixa[3] - caixa[1] >= MENOR_LETRA and caixa[2] - caixa[0] >= MENOR_LETRA else None


def _juntar(a: Caixa, b: Caixa) -> Caixa:
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def no_corte(areas: Sequence[Area], segmentos: Sequence[Segmento], fonte: Fonte, topo_da_legenda: int) -> list[NaTela]:
    """Cada área onde ela aparece na tela. Num recorte que anda, vale tudo o que ela percorreu no trecho."""
    saida: list[NaTela] = []
    comeco = 0.0
    for de, ate, plano in segmentos:
        for area in areas:
            a, b = max(de, area.inicio), min(ate, area.fim)
            if b - a < 0.02:
                continue
            quantos = max(1, round((b - a) / PASSO_DO_TEMPO)) if plano.trajeto else 1
            lugares: dict[int, Caixa] = {}
            for k in range(quantos):
                for n, janela in enumerate(janelas(plano, a + (k + 0.5) * (b - a) / quantos, fonte, topo_da_legenda)):
                    caixa = _projetar(area, janela)
                    if caixa:
                        lugares[n] = _juntar(lugares[n], caixa) if n in lugares else caixa
            saida += [NaTela(comeco + a - de, comeco + b - de, caixa, area.tipo) for caixa in lugares.values()]
        comeco += ate - de
    return saida


def sem_os_cobertos(textos: Sequence[NaTela], cobertos: Sequence[tuple[float, float]]) -> list[NaTela]:
    """`textos` só enquanto se veem: uma foto na tela inteira esconde o que está na imagem do episódio."""
    saida = list(textos)
    for de, ate in cobertos:
        saida = [replace(t, inicio=a, fim=b) for t in saida
                 for a, b in ((t.inicio, min(t.fim, de)), (max(t.inicio, ate), t.fim)) if b - a > 0.02]
    return saida


# --- a altura de cada tela ------------------------------------------------------------------------------------------


def caixa_da_tela(cue: Cue, visual: Visual, emenda: float | None = None) -> Caixa:
    """O bloco que a legenda ocupa na tela, com o contorno."""
    if visual.nova:
        return legenda_animada.montar_tela(cue, visual, emenda).caixa
    arquivo = letras.MONTSERRAT_BOLD
    fontsize = fontsize_das_linhas(cue.linhas, visual.tamanho, visual.tela)
    largura = max(letras.largura(linha, arquivo) for linha in cue.linhas) * letras.corpo_do_fontsize(fontsize, arquivo)
    topo = visual.altura if emenda is None else emenda - fontsize
    meio = visual.tela.largura / 2
    return meio - largura / 2, topo, meio + largura / 2, topo + fontsize * len(cue.linhas)


def encosta(a: Caixa, b: Caixa, folga: float = 0.0) -> bool:
    return a[0] - folga < b[2] and b[0] < a[2] + folga and a[1] - folga < b[3] and b[1] < a[3] + folga


def _perto_do_texto(caixa: Caixa, texto: Caixa) -> float:
    """O custo de ficar aí: nenhum com a folga boa, pouco com menos que ela, e o maior de todos encostando."""
    livre = max(caixa[0] - texto[2], texto[0] - caixa[2], caixa[1] - texto[3], texto[1] - caixa[3])
    return EM_CIMA_DO_TEXTO if livre < FOLGA_MINIMA else APERTADA * max(0.0, 1 - livre / FOLGA)


def alturas(
    telas: Sequence[Cue], visual: Visual, textos: Sequence[NaTela], rostos: Callable[[float], list[Caixa]] | None = None,
    trocas: Sequence[float] = (), fora: Callable[[Cue], bool] = lambda cue: False, do_rosto: bool = False,
) -> list[int]:
    """A altura de cada tela (o `visual.altura` dela). `textos`: os que continuam à vista. `trocas`: os instantes em que
    o enquadramento muda, e a legenda pode mudar de lugar junto. `fora`: as telas que ficam na emenda da tela dividida.
    `do_rosto`: desvia do rosto mesmo sem texto por perto.

    É a combinação de menor custo: longe do texto e do rosto primeiro, depois perto do lugar de sempre e sem pular."""
    padrao, livre = visual.altura, visual.tela
    if not telas or not textos and not do_rosto:
        return [padrao] * len(telas)
    base = replace(visual, altura=0)
    blocos = [caixa_da_tela(c, base) for c in telas]
    folga = FOLGA_DO_ROSTO if livre.em_pe else FOLGA_FORA_DO_EM_PE
    limite = max(livre.fim_da_legenda, padrao + 2 * FONTSIZE_PADRAO * livre.letra if padrao > livre.altura_da_legenda else 0)
    lugares = sorted({padrao, *range(livre.topo_da_legenda, livre.fim_da_legenda, PASSO_DA_ALTURA)})
    antes: dict[int, tuple[float, list[int]]] = {}
    for n, (cue, bloco) in enumerate(zip(telas, blocos)):
        perto = [] if fora(cue) else [t.caixa for t in textos if t.inicio < cue.fim - 0.05 and t.fim > cue.inicio + 0.05]
        caras = rostos((cue.inicio + cue.fim) / 2) if (perto or do_rosto and not fora(cue)) and rostos else []
        agora: dict[int, tuple[float, list[int]]] = {}
        trocou = n > 0 and any(telas[n - 1].inicio < t <= cue.inicio + 0.05 for t in trocas)
        for y in lugares:
            caixa = (bloco[0], bloco[1] + y, bloco[2], bloco[3] + y)
            if y != padrao and caixa[3] > limite:
                continue
            custo = 0.0 if fora(cue) else abs(y - padrao) / 100
            custo += sum(_perto_do_texto(caixa, t) for t in perto)
            custo += sum(EM_CIMA_DO_ROSTO for r in caras if encosta(caixa, r, folga))
            if antes:
                de, (total, caminho) = min(
                    antes.items(), key=lambda i: i[1][0] + (0 if i[0] == y or trocou else MUDAR + abs(i[0] - y) / 100))
                custo += total + (0 if de == y or trocou else MUDAR + abs(de - y) / 100)
            else:
                caminho = []
            agora[y] = custo, [*caminho, y]
        antes = agora
    escolhidas = min(antes.values(), key=lambda i: i[0])[1]
    return [padrao if fora(c) else y for c, y in zip(telas, escolhidas)]


# --- cobrir ---------------------------------------------------------------------------------------------------------


def coberturas(textos: Sequence[NaTela], trocas: Sequence[float], largura: int = VERTICAL.largura) -> list[NaTela]:
    """As faixas que escondem a legenda queimada: uma por plano, do tamanho da maior frase dele. Uma por frase mudaria de
    tamanho a cada dois segundos, e a troca de uma para a outra deixaria ver as letras de antes."""
    faixas: list[NaTela] = []
    for texto in sorted((t for t in textos if t.tipo == LEGENDA), key=lambda t: t.inicio):
        dx, dy = BORDA_DA_TAMPA
        x0, y0, x1, y1 = texto.caixa
        caixa = max(0.0, x0 - dx), y0 - dy, min(float(largura), x1 + dx), y1 + dy
        for k in range(len(faixas) - 1, -1, -1):
            f = faixas[k]
            mesma = not any(f.inicio < t - 0.02 and t <= texto.inicio + 0.02 for t in trocas)
            if mesma and texto.inicio - f.fim <= PASSAGEM and min(caixa[3], f.caixa[3]) > max(caixa[1], f.caixa[1]) - 2 * dy:
                faixas[k] = NaTela(f.inicio, max(f.fim, texto.fim), _juntar(f.caixa, caixa), LEGENDA)
                break
        else:
            faixas.append(NaTela(texto.inicio, texto.fim, caixa, LEGENDA))
    return faixas


MASCARA = """[Script Info]
ScriptType: v4.00+
PlayResX: {largura}
PlayResY: {altura}
WrapStyle: 2
YCbCr Matrix: None

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Faixa,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00FFFFFF,&H00FFFFFF,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
RAIO = 26
ESCURECE = 0.62  # do brilho: a legenda branca se lê em cima da faixa


def escrever_mascara(faixas: Sequence[NaTela], caminho: Path, tela: Tela = VERTICAL) -> None:
    """Em branco, o que `filtro_da_cobertura` desfoca; as bordas são macias."""
    eventos = []
    for f in faixas:
        x0, y0, x1, y1 = f.caixa
        eventos.append(
            f"Dialogue: 0,{_tempo_ass(f.inicio)},{_tempo_ass(f.fim)},Faixa,,0,0,0,,"
            rf"{{\an7\pos({x0:.0f},{y0:.0f})\bord0\shad0\blur4\p1}}" + legenda_animada._retangulo(x1 - x0, y1 - y0, RAIO))
    cabecalho = MASCARA.format(largura=tela.largura, altura=tela.altura)
    Path(caminho).write_text(cabecalho + "\n".join(eventos) + "\n", "utf-8", newline="\n")


def filtro_da_cobertura(entrada: str, saida: str, mascara: str, duracao: float, tela: Tela = VERTICAL) -> list[str]:
    """`entrada` com as faixas da máscara desfocadas e escurecidas. É um desfoque à vista, e não um retoque: nada é
    desenhado no lugar do que estava ali."""
    largura, altura = tela.tamanho
    pequena = f"{round(largura / 32) * 2}:{round(altura / 32) * 2}"
    return [
        f"[{entrada}]split=2[{saida}a][{saida}b]",
        f"[{saida}b]scale={pequena}:flags=area,gblur=sigma=3.6,scale={largura}:{altura}:flags=bicubic,"
        f"lutyuv=y='16+(val-16)*{ESCURECE}'[{saida}c]",
        f"color=c=black:s={largura}x{altura}:r=30:d={duracao + 1:.3f},format=yuv420p,ass={mascara},extractplanes=y,"
        f"lut=y='clip((val-16)*255/219,0,255)'[{saida}m]",
        f"[{saida}c][{saida}m]alphamerge[{saida}d]",
        f"[{saida}a][{saida}d]overlay=eof_action=pass,format=yuv420p[{saida}]",
    ]


# --- o arranjo do corte ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Arranjo:
    """A legenda do corte com o texto da imagem levado em conta. O render desenha isto e a conferência mede isto."""

    telas: list[Cue]
    alturas: list[int]
    coberturas: list[NaTela]
    textos: list[NaTela]  # todos os da imagem do episódio, onde aparecem no corte
    alertas: list[str]
    da_imagem: list[tuple[float, float]] = field(default_factory=list)  # onde só a legenda que já vinha aparece


def trocas_de(segmentos: Sequence[Segmento]) -> list[float]:
    trocas, tempo = [], 0.0
    for de, ate, _ in segmentos:
        tempo += ate - de
        trocas.append(tempo)
    return trocas[:-1]


def arranjar(
    telas: Sequence[Cue], visual: Visual, textos: Sequence[NaTela], trocas: Sequence[float],
    divididos: Sequence[tuple[float, float]] = (), rostos: Callable[[float], list[Caixa]] | None = None, do_rosto: bool = False,
) -> Arranjo:
    """`telas`: as que o render ia desenhar. `divididos`: os trechos em que a legenda fica na emenda das duas metades."""
    from esteira.dividida import partir_legenda

    telas, textos, alertas = list(telas), list(textos), []
    queimada = [t for t in textos if t.tipo == LEGENDA]
    if not textos and not do_rosto:
        return Arranjo(telas, [visual.altura] * len(telas), [], [], [])
    faixas: list[NaTela] = []
    da_imagem: list[tuple[float, float]] = []
    if queimada and visual.queimada == ORIGINAL:
        da_imagem = [(f.inicio, f.fim) for f in coberturas(queimada, (), visual.tela.largura)]
        telas = [c for c in telas if not any(a <= (c.inicio + c.fim) / 2 < b for a, b in da_imagem)]
        alertas.append(ALERTAS[ORIGINAL])
    elif queimada and visual.queimada == COBRIR and telas:
        faixas = coberturas(queimada, trocas, visual.tela.largura)
        telas = partir_legenda(telas, [(f.inicio, f.fim) for f in faixas])
        alertas.append(ALERTAS[COBRIR])
    elif queimada and telas:
        alertas.append(ALERTAS[DESVIAR])
    a_vista = [t for t in textos if not (faixas and t.tipo == LEGENDA)]

    def na_emenda(cue: Cue) -> bool:
        return any(d[0] <= (cue.inicio + cue.fim) / 2 < d[1] for d in divididos)

    if not visual.tela.em_pe:  # a frase que atravessa a troca do close para a chamada inteira muda de lugar com ela
        telas = partir_legenda(telas, [(t, t) for t in trocas])
    lugares = alturas(telas, visual, a_vista, rostos, trocas, na_emenda, do_rosto)
    if not visual.tela.em_pe:
        telas, lugares = _sem_corte_a_toa(telas, lugares)
    for n, cue in enumerate(telas):
        faixa = next((f for f in faixas if f.inicio <= (cue.inicio + cue.fim) / 2 < f.fim), None)
        if faixa is not None and not na_emenda(cue):
            lugares[n] = _dentro_da_faixa(cue, visual, faixa, a_vista) or lugares[n]
    # O que não teve para onde ir: o texto que ficou atrás da legenda sai desfocado, em vez de misturado com ela.
    for n, cue in enumerate(telas):
        caixa = caixa_da_tela(cue, replace(visual, altura=lugares[n]), _emenda(cue, divididos))
        atras = [t for t in a_vista if t.inicio < cue.fim - 0.05 and t.fim > cue.inicio + 0.05 and encosta(caixa, t.caixa, 4)]
        if atras:
            dx, dy = BORDA_DA_TAMPA
            faixas.append(NaTela(cue.inicio, cue.fim, (max(0, caixa[0] - dx), caixa[1] - dy / 2,
                                                       min(visual.tela.largura, caixa[2] + dx), caixa[3] + dy / 2), atras[0].tipo))
    return Arranjo(telas, lugares, faixas, textos, alertas, da_imagem)


def _sem_corte_a_toa(telas: Sequence[Cue], lugares: Sequence[int]) -> tuple[list[Cue], list[int]]:
    """Os dois pedaços da mesma frase voltam a ser um quando ficaram na mesma altura."""
    juntas: list[Cue] = []
    alturas_delas: list[int] = []
    for cue, y in zip(telas, lugares):
        antes = juntas[-1] if juntas else None
        if antes and antes.fim == cue.inicio and antes.palavras and antes.palavras == cue.palavras and alturas_delas[-1] == y:
            juntas[-1] = replace(antes, fim=cue.fim)
        else:
            juntas.append(cue)
            alturas_delas.append(y)
    return juntas, alturas_delas


ALERTAS = {
    COBRIR: "o vídeo já vinha com legenda na imagem: ela foi desfocada, e a do canal ficou no lugar dela; para deixar a "
            "original, peça \"deixa a legenda original\" em Refazer ou ponha queimada = \"original\" em [legenda]",
    DESVIAR: "o vídeo já vinha com legenda na imagem, e as duas aparecem, uma longe da outra; para esconder a original, "
             "ponha queimada = \"cobrir\" em [legenda]",
    ORIGINAL: "o vídeo já vinha com legenda na imagem, e só ela aparece nesses trechos; para escrever a do canal no lugar, "
              "ponha queimada = \"cobrir\" em [legenda]",
}


def fora_do_lugar(arranjo: Arranjo, visual: Visual, ate: float) -> list[Caixa]:
    """As telas que subiram, até o segundo `ate`: o cartão do gancho, que só conta com a altura de sempre, desvia delas."""
    return [caixa_da_tela(c, replace(visual, altura=y)) for c, y in zip(arranjo.telas, arranjo.alturas)
            if c.inicio < ate and y < visual.altura]


def _emenda(cue: Cue, divididos: Sequence[tuple[float, float]]) -> float | None:
    return legenda_animada.emenda_da_tela(cue, [(d[0], d[1], getattr(d, "y", VERTICAL.altura // 2)) for d in divididos])


def _dentro_da_faixa(cue: Cue, visual: Visual, faixa: NaTela, a_vista: Sequence[NaTela]) -> int | None:
    """A altura que centra a tela na faixa desfocada, sem sair da área livre dos aplicativos. None: a faixa está longe."""
    bloco = caixa_da_tela(cue, replace(visual, altura=0))
    alto = bloco[3] - bloco[1]
    y = (faixa.caixa[1] + faixa.caixa[3]) / 2 - alto / 2 - bloco[1]
    y = round(min(visual.tela.fim_da_legenda - bloco[3], max(visual.tela.topo_da_legenda - bloco[1], y)))
    caixa = (bloco[0], bloco[1] + y, bloco[2], bloco[3] + y)
    perto = [t.caixa for t in a_vista if t.inicio < cue.fim - 0.05 and t.fim > cue.inicio + 0.05]
    return y if encosta(caixa, faixa.caixa, 4) and not any(encosta(caixa, t, FOLGA) for t in perto) else None


def _rostos(pasta: Path, segmentos: Sequence[Segmento], fonte: Fonte, topo: int) -> Callable[[float], list[Caixa]] | None:
    """Os rostos na tela em cada segundo do corte, pelo que o `planos` mediu (`trabalho/falas.json`)."""
    from esteira.conferir_quadro import rostos_na_tela
    from esteira.cortar import TRABALHO
    from esteira.leitura import FALAS, QuemOnde

    try:
        dados = json.loads((Path(pasta) / TRABALHO / FALAS).read_text("utf-8"))
        quem = QuemOnde([], dados["lugares"], dados["limites"])
    except (OSError, ValueError, KeyError, TypeError):
        return None

    def em(tempo: float) -> list[Caixa]:
        for de, ate, plano in segmentos:
            if tempo < ate - de:
                return [r.caixa for r in rostos_na_tela(quem, plano, de + tempo, fonte, topo).values()]
            tempo -= ate - de
        return []

    return em


def do_corte(
    telas: Sequence[Cue], visual: Visual, video: Path | None, segmentos: Sequence[Segmento], fonte: Fonte,
    divididos: Sequence[tuple[float, float]], cobertos: Sequence[tuple[float, float]], pasta: Path, com_gancho: bool = False,
) -> Arranjo:
    """O arranjo do corte em `pasta`: acha o texto na imagem (ou lê o que já foi achado) e põe a legenda longe dele.
    `cobertos`: os tempos em que uma foto cobre a tela inteira. Sem `video`, vale só o que já foi achado: é como a
    conferência sabe o que a montagem fez."""
    from esteira.cortar import TRABALHO

    areas = []
    if (telas or com_gancho) and segmentos:
        guardar = Path(pasta) / TRABALHO
        trecho = segmentos[0][0], segmentos[-1][1]
        areas = (texto_na_imagem.ler(video, *trecho, guardar) if video else texto_na_imagem.guardadas(guardar, *trecho)) or []
    textos = sem_os_cobertos(no_corte(areas, segmentos, fonte, visual.altura), cobertos)
    # Onde a tarja de nome da gravação saiu do quadro, o recorte fechou e o queixo desceu: a legenda desce com ele.
    fechou = bool(not visual.tela.em_pe and segmentos and texto_na_imagem.tarjas_em(areas, segmentos[0][0], segmentos[-1][1]))
    return arranjar(telas, visual, textos, trocas_de(segmentos), divididos, _rostos(pasta, segmentos, fonte, visual.altura), fechou)
