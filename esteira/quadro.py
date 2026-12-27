"""Quadro cheio: qual disposição cada plano usa na tela 9:16 e onde fica o recorte (`[enquadramento] quadro = "cheio"`).

    cheio     uma pessoa ocupa a tela inteira
    medio     recorte 4:5 com as bordas de cima e de baixo dissolvidas no desfoque (fonte sem definição para o cheio)
    dupla     duas pessoas empilhadas, a de baixo um pouco mais alta
    inteiro   a imagem inteira, sem cortar ninguém nem o texto, sobre o desfoque (grupo, slide, tela, desenho)
    faixa     a de sempre: recorte de 1080x1036 sobre a cópia desfocada

Lógica pura, sem ffmpeg nem modelos: quem olha os quadros é o `nitidez.py`; quem escreve o filtro, o `quadro_filtros.py`.

No `enquadramento.json`, a disposição fica em `divisao`, no primeiro quadro: `{"quadro": "cheio", ...}`. Nas de um
quadro só, o recorte é o `x`, `y`, `zoom` e `trajeto` do próprio plano. Plano sem `divisao` é a faixa de sempre.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from esteira.acompanhar import Amostra, Janela, percurso_calmo
from esteira.enquadrar import Cena, Rosto, enquadrar_rosto
from esteira.planos import Plano, centro_em

LARGURA, ALTURA = 1080, 1920
FAIXA, CHEIO, MEDIO, DUPLA, INTEIRO = "faixa", "cheio", "medio", "dupla", "inteiro"
APOIO = "apoio"  # só na montagem, nunca no enquadramento.json: quem fala na parte de baixo, com uma imagem em cima
FUNDO_LIMPO = "limpo"
DIVIDIDA = "dividida"  # a tela dividida de `tela_dividida = true`: duas metades iguais
UM_QUADRO = (CHEIO, MEDIO)

SANGRIA = 0.01  # fração do quadro original que nunca aparece: transmissão costuma ter um fio preto na borda
ZOOM_MINIMO, ZOOM_MAXIMO = 1.03, 1.2
ROSTO_ALVO = 0.30  # altura do rosto na tela (a caixa do detector vai da testa ao queixo)
OLHOS = 1 / 3
CABELO = 0.3  # altura do cabelo acima da caixa do rosto, em alturas de rosto
RESPIRO = 0.03  # espaço mínimo acima do cabelo, fração da tela
FOLGA_DA_LEGENDA = 24  # px entre o queixo e a legenda
ROSTO_LARGO = 0.74  # rosto mais largo que isso no recorte: não sobra lugar para a cabeça se mexer

# Definição: largura das bordas mais fortes do rosto depois de ampliado, em pixels da tela. Medido nos dois episódios de
# teste: 720p de estúdio dá 6 a 8; a mesma imagem reduzida a 480p, 8; a 360p, 9; a 240p, 12, já borrada a olho nu.
BORDA_MAXIMA = 11.0
BORDA_SUPOSTA = 2.6  # px da fonte, quando não deu para medir

ALTURA_MEDIO, TOPO_MEDIO = 1350, 190
ALTURA_DE_CIMA = 884  # a emenda fica acima do meio: de 1440 para baixo o TikTok cobre a tela, e o rosto tem de caber antes
ALTURA_DE_BAIXO = ALTURA - ALTURA_DE_CIMA
OLHOS_DE_CIMA, OLHOS_DE_BAIXO = 0.43, 0.34
QUEIXO_DE_BAIXO = 0.53  # fração da metade de baixo: dali para a frente (y 1440) é a área que o TikTok cobre
ROSTO_NA_DUPLA = 0.32
ZOOM_NA_DUPLA = 2.0
TOPO_DA_FAIXA = 442
AMPLIACAO_NA_FAIXA = 2.5  # num plano aberto de fonte 720p, o zoom 2 da faixa ampliaria 2,9 vezes e a pessoa sairia mole
TOPO_LIVRE = 460  # acima disso ficam as abas dos aplicativos e o cartão de título
PRINCIPAL = 0.45  # rosto menor que isso, em relação ao maior da cena, é figurante, plateia ou intérprete de Libras
ROSTO_PEQUENO = 0.09  # nenhum rosto maior que isso: a cena não é de alguém falando
MARGEM_DO_GRUPO = 1.1  # larguras de rosto de cada lado, para os ombros caberem
LARGURA_DO_GRUPO = 0.78  # fração do quadro original; menos que isso cortaria o cenário sem ganhar tamanho
EM_PE = 0.85  # largura / altura
OLHAR_EM_PE = 0.38  # centro do que se vê de um vídeo em pé quando ele divide a tela com uma imagem
# Câmera parada por muito tempo na mesma pessoa: no fim de uma frase, o recorte aproxima de uma vez; na seguinte, volta.
APROXIMAR = 1.12
CAMERA_PARADA = 8.0  # s
ENTRE_TROCAS = 5.0  # s; nem mais que isso de pressa, nem um pedaço mais curto que PEDACO_MINIMO no fim
PEDACO_MINIMO = 3.0
CENA_CURTA = 1.0  # s; cena sem rosto mais curta que isso segue a disposição da vizinha

Medir = Callable[[Cena, list[Rosto]], "Olhar"]


@dataclass
class Olhar:
    """O que se vê nos quadros de uma cena."""

    grafica: bool = False  # desenho, slide ou tela de computador
    area: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1 da parte com conteúdo
    bordas: dict[str, float] = field(default_factory=dict)  # por pessoa, largura das bordas do rosto em px da fonte


@dataclass(frozen=True)
class Fonte:
    largura: int
    altura: int

    @property
    def proporcao(self) -> float:
        return self.largura / self.altura

    @property
    def em_pe(self) -> bool:
        """Vídeo que já nasceu vertical (9:16, 3:4, 4:5): entra inteiro, sem outro recorte. O quadrado não conta."""
        return self.proporcao <= EM_PE


# --- ler o plano ------------------------------------------------------------------------------------------------


def disposicao(plano: Plano) -> str:
    if not plano.divisao:
        return FAIXA
    primeiro = plano.divisao[0] if isinstance(plano.divisao, list) else None
    nome = primeiro.get("quadro", DIVIDIDA) if isinstance(primeiro, dict) else None
    if nome not in (CHEIO, MEDIO, DUPLA, INTEIRO, DIVIDIDA, APOIO):
        raise ValueError(f"enquadramento.json: quadro {nome!r} não existe (use cheio, medio, dupla ou inteiro)")
    return nome


def rostos_do_plano(plano: Plano) -> list[Rosto]:
    """Os rostos que a disposição enquadrou, como foram medidos na cena (vazio na faixa de sempre)."""
    rostos = []
    for painel in plano.divisao or []:
        caixa = painel.get("rosto") if isinstance(painel, dict) else None
        if isinstance(caixa, list) and len(caixa) == 4:
            rostos.append(Rosto(str(painel.get("pessoa", "")), *(float(v) for v in caixa)))
    return rostos


def area_do_plano(plano: Plano) -> tuple[float, float, float, float]:
    area = plano.divisao[0].get("area") if plano.divisao else None
    if not (isinstance(area, list) and len(area) == 4 and 0 <= area[0] < area[2] <= 1 and 0 <= area[1] < area[3] <= 1):
        return SANGRIA, SANGRIA, 1 - SANGRIA, 1 - SANGRIA
    return tuple(float(v) for v in area)


def caixa_na_folha(plano: Plano, fonte: "Fonte") -> tuple[float, float, float, float]:
    """O recorte das disposições de um quadro só, como (centro x, centro y, largura, altura), para a folha de planos."""
    if disposicao(plano) == INTEIRO:
        x0, y0, x1, y1 = area_do_plano(plano)
        return (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    altura = ALTURA if disposicao(plano) == CHEIO else ALTURA_MEDIO
    janela = tamanho_do_recorte(plano.zoom, fonte, LARGURA, altura)
    return plano.x, plano.y, janela.largura, janela.altura


def emenda(plano: Plano) -> int | None:
    """A altura da emenda das duas pessoas empilhadas (a legenda vai em cima dela), ou None."""
    return {DUPLA: ALTURA_DE_CIMA, APOIO: ALTURA_DE_CIMA, DIVIDIDA: ALTURA // 2}.get(disposicao(plano))


# --- geometria --------------------------------------------------------------------------------------------------


def tamanho_do_recorte(zoom: float, fonte: Fonte, largura: int, altura: int) -> Janela:
    """O recorte de proporção `largura`x`altura`, em fração do quadro original."""
    h = min(1 / max(zoom, 1e-9), 1.0)
    w = h * (largura / altura) / fonte.proporcao
    return Janela(w, h) if w <= 1 else Janela(1.0, h / w)


def ampliacao(zoom: float, fonte: Fonte, largura: int, altura: int) -> float:
    """Quantos pixels da tela cada pixel da fonte vira."""
    return largura / (tamanho_do_recorte(zoom, fonte, largura, altura).largura * fonte.largura)


def _preso(centro: float, tamanho: float) -> float:
    """O centro do recorte sem sair do quadro original nem mostrar a sangria (quando cabe)."""
    margem = SANGRIA if tamanho <= 1 - 2 * SANGRIA else 0.0
    menor, maior = margem + tamanho / 2, 1 - margem - tamanho / 2
    return 0.5 if menor > maior else min(max(centro, menor), maior)


def olhos_de(rosto: Rosto) -> float:
    return rosto.y - rosto.altura * 0.1


def _centro_vertical(rosto: Rosto, h: float, olhos: float, topo_da_legenda: float) -> float:
    """O centro que põe os olhos em `olhos` (fração do recorte). Primeiro o queixo fora da legenda (`topo_da_legenda`,
    fração do recorte), depois o cabelo inteiro na tela."""
    topo = olhos_de(rosto) - olhos * h
    topo = min(topo, rosto.y - (0.5 + CABELO) * rosto.altura - RESPIRO * h)
    topo = max(topo, rosto.y + 0.5 * rosto.altura - topo_da_legenda * h)
    return _preso(topo + h / 2, h)


def _borda(olhar: Olhar, pessoa: str) -> float:
    return olhar.bordas.get(pessoa) or BORDA_SUPOSTA


def zoom_que_aguenta(alvo: float, minimo: float, borda: float, fonte: Fonte, largura: int, altura: int) -> float | None:
    """O maior zoom até `alvo` que não passa de BORDA_MAXIMA; None quando nem o `minimo` serve."""
    teto = BORDA_MAXIMA / (borda * ampliacao(1.0, fonte, largura, altura))
    return min(alvo, teto) if teto >= minimo else None


# --- cada disposição --------------------------------------------------------------------------------------------


def _alvo_do_zoom(altura_do_rosto: float) -> float:
    return min(max(ROSTO_ALVO / max(altura_do_rosto, 1e-9), ZOOM_MINIMO), ZOOM_MAXIMO)


def _folga(rosto: Rosto, janela: Janela) -> tuple[tuple[float, float], tuple[float, float]]:
    """Quanto o rosto anda dentro do recorte antes de o recorte ir atrás: o normal e o máximo, sem encostar na borda."""
    lado = max((janela.largura - rosto.largura) / 2 - 0.05 * janela.largura, 0.02 * janela.largura)
    return (min(lado, 0.13 * janela.largura), 0.08 * janela.altura), (min(lado, 0.24 * janela.largura), 0.14 * janela.altura)


def _seguir(
    painel: tuple[int, int], rosto: Rosto, zoom: float, centro: tuple[float, float], fonte: Fonte,
    amostras: list[Amostra], inicio: float, fim: float,
) -> tuple[float, float, list[list[float]] | None]:
    janela = tamanho_do_recorte(zoom, fonte, *painel)
    return percurso_calmo(
        amostras, inicio, fim, janela, *_folga(rosto, janela), (_preso(rosto.x, janela.largura), centro[1]),
        (0.0, centro[1] - rosto.y), _preso,
    )


def _caixa(rosto: Rosto) -> list[float]:
    return [round(v, 4) for v in (rosto.x, rosto.y, rosto.largura, rosto.altura)]


def plano_de_um(
    inicio: float, fim: float, rosto: Rosto, olhar: Olhar, fonte: Fonte, amostras: list[Amostra], topo_da_legenda: int,
) -> Plano | None:
    """A pessoa na tela inteira ou, se a fonte não aguenta ou o rosto não cabe, no recorte 4:5. None: nenhum serve."""
    borda = _borda(olhar, rosto.pessoa)
    opcoes = (
        (CHEIO, ALTURA, 0, _alvo_do_zoom(rosto.altura), OLHOS),
        (MEDIO, ALTURA_MEDIO, TOPO_MEDIO, ZOOM_MINIMO, 0.34),
    )
    for nome, altura, topo, alvo, olhos in opcoes:
        zoom = zoom_que_aguenta(alvo, ZOOM_MINIMO, borda, fonte, LARGURA, altura)
        if zoom is None:
            continue
        janela = tamanho_do_recorte(zoom, fonte, LARGURA, altura)
        if rosto.largura > ROSTO_LARGO * janela.largura:
            continue
        livre = (topo_da_legenda - FOLGA_DA_LEGENDA - topo) / altura
        y = _centro_vertical(rosto, janela.altura, olhos, livre)
        if rosto.y + rosto.altura / 2 > y - janela.altura / 2 + livre * janela.altura:
            continue  # o queixo ficaria debaixo da legenda
        x, y, trajeto = _seguir((LARGURA, altura), rosto, zoom, (rosto.x, y), fonte, amostras, inicio, fim)
        painel = {"quadro": nome, "pessoa": rosto.pessoa, "rosto": _caixa(rosto), "borda": round(borda, 2)}
        return Plano(inicio, fim, round(x, 4), round(y, 4), round(zoom, 3), trajeto, [painel])
    return None


def _painel_da_dupla(
    rosto: Rosto, embaixo: bool, inicio: float, fim: float, olhar: Olhar, fonte: Fonte, amostras: list[Amostra]
) -> dict | None:
    altura, olhos = (ALTURA_DE_BAIXO, OLHOS_DE_BAIXO) if embaixo else (ALTURA_DE_CIMA, OLHOS_DE_CIMA)
    alvo = min(max(ROSTO_NA_DUPLA / rosto.altura, ZOOM_MINIMO), ZOOM_NA_DUPLA)
    zoom = zoom_que_aguenta(alvo, 1.0, _borda(olhar, rosto.pessoa), fonte, LARGURA, altura)
    if zoom is None:
        return None
    janela = tamanho_do_recorte(zoom, fonte, LARGURA, altura)
    y = _centro_vertical(rosto, janela.altura, olhos, QUEIXO_DE_BAIXO if embaixo else 0.88)
    x, y, trajeto = _seguir((LARGURA, altura), rosto, zoom, (rosto.x, y), fonte, amostras, inicio, fim)
    painel = {"quadro": DUPLA, "pessoa": rosto.pessoa, "x": round(x, 4), "y": round(y, 4), "zoom": round(zoom, 3),
              "rosto": _caixa(rosto)}
    return {**painel, "trajeto": trajeto} if trajeto else painel


def plano_de_dois(
    inicio: float, fim: float, dois: list[Rosto], olhar: Olhar, fonte: Fonte, amostras: dict[str, list[Amostra]],
) -> Plano | None:
    """As duas pessoas empilhadas, a da esquerda em cima. None: a fonte não aguenta, ou as duas estão tão perto que
    cada metade mostraria também um pedaço da outra."""
    cima, baixo = sorted(dois, key=lambda r: r.x)
    paineis = [
        _painel_da_dupla(r, embaixo, inicio, fim, olhar, fonte, amostras.get(r.pessoa, []))
        for r, embaixo in ((cima, False), (baixo, True))
    ]
    if None in paineis:
        return None
    for painel, altura, outro in ((paineis[0], ALTURA_DE_CIMA, baixo), (paineis[1], ALTURA_DE_BAIXO, cima)):
        metade = tamanho_do_recorte(painel["zoom"], fonte, LARGURA, altura).largura / 2
        if abs(outro.x - painel["x"]) - outro.largura / 2 < metade:
            return None
    return Plano(inicio, fim, round((cima.x + baixo.x) / 2, 4), 0.5, 1.0, None, paineis)


def plano_de_apoio(plano: Plano, fonte: Fonte) -> Plano:
    """O mesmo plano na parte de baixo da tela (1080x1036, o tamanho da faixa), para a imagem ocupar a de cima."""
    nome, rostos = disposicao(plano), rostos_do_plano(plano)
    if nome == FAIXA:
        return replace(plano, divisao=[{"quadro": APOIO}])
    if nome == INTEIRO and fonte.em_pe:
        return replace(plano, x=0.5, y=OLHAR_EM_PE, zoom=1.0, trajeto=None, divisao=[{"quadro": APOIO}])
    if nome in UM_QUADRO and rostos:
        return _apoio_de_um(plano, rostos[0], fonte)
    area = area_do_grupo(rostos) if rostos else area_do_plano(plano)
    painel = {"quadro": APOIO, "area": list(area)}
    if (plano.divisao or [{}])[0].get("fundo"):
        painel["fundo"] = plano.divisao[0]["fundo"]
    return replace(plano, trajeto=None, divisao=[painel])


def _apoio_de_um(plano: Plano, rosto: Rosto, fonte: Fonte) -> Plano:
    """A pessoa do quadro cheio ou do 4:5, sem ampliar mais do que ele já ampliava, e seguida do mesmo jeito."""
    de_antes = ampliacao(plano.zoom, fonte, LARGURA, ALTURA if disposicao(plano) == CHEIO else ALTURA_MEDIO)
    alvo = min(max(ROSTO_NA_DUPLA / rosto.altura, ZOOM_MINIMO), ZOOM_NA_DUPLA)
    zoom = max(1.0, min(alvo, de_antes / ampliacao(1.0, fonte, LARGURA, ALTURA_DE_BAIXO)))
    janela = tamanho_do_recorte(zoom, fonte, LARGURA, ALTURA_DE_BAIXO)
    y = _centro_vertical(rosto, janela.altura, OLHOS_DE_BAIXO, QUEIXO_DE_BAIXO)

    def centro(px: float, py: float) -> tuple[float, float]:
        return _preso(px, janela.largura), _preso(y + py - plano.y, janela.altura)

    trajeto = [[t, *centro(px, py)] for t, px, py in plano.trajeto] if plano.trajeto else None
    x, y0 = centro(plano.x, plano.y)
    return replace(plano, x=x, y=y0, zoom=zoom, trajeto=trajeto, divisao=[{**plano.divisao[0], "quadro": APOIO}])


def area_do_grupo(rostos: list[Rosto]) -> tuple[float, float, float, float]:
    """A parte do quadro com todos os rostos e os ombros deles, na altura inteira."""
    folga = MARGEM_DO_GRUPO * max(r.largura for r in rostos)
    esquerda = min(r.x - r.largura / 2 for r in rostos) - folga
    direita = max(r.x + r.largura / 2 for r in rostos) + folga
    metade = min(max(direita - esquerda, LARGURA_DO_GRUPO), 1 - 2 * SANGRIA) / 2
    centro = _preso((esquerda + direita) / 2, 2 * metade)
    return centro - metade, SANGRIA, centro + metade, 1 - SANGRIA


def plano_inteiro(
    inicio: float, fim: float, area: tuple[float, float, float, float] | None, grafica: bool = False
) -> Plano:
    """`grafica`: desenho, slide ou tela de computador; o fundo é uma cor só, para não disputar com o texto."""
    a = area or (SANGRIA, SANGRIA, 1 - SANGRIA, 1 - SANGRIA)
    painel = {"quadro": INTEIRO, "area": [round(v, 4) for v in a]}
    if grafica:
        painel["fundo"] = FUNDO_LIMPO
    return Plano(inicio, fim, round((a[0] + a[2]) / 2, 4), round((a[1] + a[3]) / 2, 4), 1.0, None, [painel])


def caber(area: tuple[float, float, float, float], fonte: Fonte, topo: int, base: int) -> tuple[int, int, int, int]:
    """Onde a `area` da fonte entra na tela, entre `topo` e `base`: largura, altura, x e y (pares), sem deformar."""
    proporcao = (area[2] - area[0]) * fonte.largura / ((area[3] - area[1]) * fonte.altura)
    largura, altura = LARGURA, LARGURA / proporcao
    if altura > base - topo:
        largura, altura = (base - topo) * proporcao, base - topo
    largura, altura = round(largura / 2) * 2, round(altura / 2) * 2
    return largura, altura, (LARGURA - largura) // 4 * 2, (topo + (base - topo - altura) // 2) // 2 * 2


# --- escolher por plano -----------------------------------------------------------------------------------------


def principais(cena: Cena, falando: list[Rosto] | None = None) -> list[Rosto]:
    """Os rostos que contam: sem a plateia, o intérprete no canto nem quem a câmera já cortou na borda. Quem está
    `falando` conta sempre."""
    if falando:
        return falando + [r for r in principais(cena) if r not in falando]
    maior = max((r.altura for r in cena.rostos), default=0.0)
    if maior < ROSTO_PEQUENO:
        return []
    grandes = [r for r in cena.rostos if r.altura >= PRINCIPAL * maior]
    inteiros = [r for r in grandes if r.x - r.largura / 2 > SANGRIA and r.x + r.largura / 2 < 1 - SANGRIA]
    return inteiros or grandes


def plano_em_pe(inicio: float, fim: float) -> Plano:
    return plano_inteiro(inicio, fim, (0.0, 0.0, 1.0, 1.0))


def _rosto_enquadrado(plano: Plano, rostos: list[Rosto]) -> Rosto | None:
    """O rosto que o `enquadrar` escolheu (quem fala). Só o x não basta: numa mesa de três, o centro do plano aberto
    pode cair em cima de quem está no meio."""
    def e_dele(rosto: Rosto) -> bool:
        dele = enquadrar_rosto(rosto)
        return abs(dele.x - plano.x) < 1e-6 and (dele.y, dele.zoom) == (plano.y, plano.zoom)

    return None if plano.divisao else next((r for r in rostos if e_dele(r)), None)


def _na_faixa(plano: Plano, fim: float, rosto: Rosto, area: tuple[float, float, float, float], legenda: int) -> Plano:
    """Nem cheio nem 4:5: a faixa de sempre ou, se nela o queixo também fica debaixo da legenda, a imagem inteira."""
    queixo = (rosto.y + rosto.altura / 2 - _preso(plano.y, 1 / plano.zoom)) * plano.zoom + 0.5
    if TOPO_DA_FAIXA + queixo * ALTURA_DE_BAIXO > legenda - FOLGA_DA_LEGENDA:
        return plano_inteiro(plano.inicio, fim, area)
    return replace(plano, fim=fim, divisao=None)


def _da_cena(
    planos: list[Plano], rostos: list[Rosto], olhar: Olhar, fonte: Fonte, amostras: dict[str, list[Amostra]],
    topo_da_legenda: int,
) -> list[Plano]:
    inicio, fim = planos[0].inicio, planos[-1].fim
    if not rostos or olhar.grafica:
        return [plano_inteiro(inicio, fim, olhar.area, olhar.grafica)]

    def do_grupo(plano: Plano) -> tuple[float, float, float, float]:
        return area_do_grupo(_por_onde_passaram(plano, rostos, amostras))

    def um(de: float, ate: float, rosto: Rosto) -> Plano | None:
        return plano_de_um(de, ate, rosto, olhar, fonte, amostras.get(rosto.pessoa, []), topo_da_legenda)

    if len(rostos) == 1:  # troca de voz não muda o quadro: só há uma pessoa para mostrar
        return [um(inicio, fim, rostos[0]) or _na_faixa(planos[0], fim, rostos[0], do_grupo(planos[0]), topo_da_legenda)]
    resultado = []
    for plano in planos:
        dois = [r for p in plano.divisao or [] for r in rostos if r.pessoa == p.get("pessoa")]
        rosto = _rosto_enquadrado(plano, rostos)
        novo = None
        if rosto is not None:
            novo = um(plano.inicio, plano.fim, rosto)
        elif len(dois) == 2 or len(rostos) == 2:
            dupla = dois if len(dois) == 2 else rostos
            novo = plano_de_dois(plano.inicio, plano.fim, dupla, olhar, fonte, amostras)
        resultado.append(novo or plano_inteiro(plano.inicio, plano.fim, do_grupo(plano)))
    return resultado


def _emprestar(planos: list[Plano], curtas: list[int]) -> list[Plano]:
    """Cena curtíssima sem rosto (uma fusão, um piscar da câmera) não troca de disposição: usa a da vizinha."""
    for i in curtas:
        vizinha = next((planos[j] for j in (i - 1, i + 1) if 0 <= j < len(planos) and disposicao(planos[j]) != INTEIRO), None)
        if vizinha is not None:
            planos[i] = replace(vizinha, inicio=planos[i].inicio, fim=planos[i].fim, trajeto=None)
    return planos


def _juntar_inteiros(planos: list[Plano]) -> list[Plano]:
    """Cenas seguidas com a mesma área inteira são um plano só: nada muda na tela entre elas."""
    juntos: list[Plano] = []
    for plano in planos:
        anterior = juntos[-1] if juntos else None
        if (anterior is not None and disposicao(plano) == disposicao(anterior) == INTEIRO
                and plano.divisao == anterior.divisao and abs(plano.inicio - anterior.fim) < 1e-3):
            juntos[-1] = replace(anterior, fim=plano.fim)
        else:
            juntos.append(plano)
    return juntos


def montar_quadros(
    planos: list[Plano], cenas: list[Cena], amostras: dict[str, list[Amostra]], medir: Medir, fonte: Fonte,
    topo_da_legenda: int,
) -> list[Plano]:
    """Troca os planos da faixa (já com quem fala e a tela dividida decididos) pelas disposições do quadro cheio."""
    if fonte.em_pe:
        return [plano_em_pe(planos[0].inicio, planos[-1].fim)] if planos else []
    resultado: list[Plano] = []
    curtas: list[int] = []
    for cena in cenas:
        da_cena = sorted((p for p in planos if cena.inicio <= (p.inicio + p.fim) / 2 < cena.fim), key=lambda p: p.inicio)
        if not da_cena:
            continue
        falando = [r for r in cena.rostos if any(_rosto_enquadrado(p, [r]) for p in da_cena)]
        rostos = principais(cena, falando)
        olhar = medir(cena, rostos)
        if not rostos and not olhar.grafica and cena.fim - cena.inicio < CENA_CURTA:
            curtas.append(len(resultado))
        dentro = {p: [a for a in lista if cena.inicio <= a.tempo < cena.fim] for p, lista in amostras.items()}
        resultado += _da_cena(da_cena, rostos, olhar, fonte, dentro, topo_da_legenda)
    return _juntar_inteiros(_emprestar(resultado, curtas))


def _mais_perto(plano: Plano, fonte: Fonte, vistos: list[Amostra], topo_da_legenda: int) -> Plano | None:
    """O plano APROXIMAR vezes mais perto, com os olhos na mesma altura da tela. None: a fonte não aguenta, ou o rosto
    encostaria na borda ou na legenda."""
    rosto, borda = rostos_do_plano(plano)[0], float(plano.divisao[0].get("borda") or BORDA_SUPOSTA)
    zoom = plano.zoom * APROXIMAR
    if zoom > ZOOM_MAXIMO or borda * ampliacao(zoom, fonte, LARGURA, ALTURA) > BORDA_MAXIMA:
        return None
    antes = tamanho_do_recorte(plano.zoom, fonte, LARGURA, ALTURA)
    janela = tamanho_do_recorte(zoom, fonte, LARGURA, ALTURA)
    acima = olhos_de(rosto) - plano.y  # os olhos em relação ao centro do recorte

    def centro(x: float, y: float) -> tuple[float, float]:
        return _preso(x, janela.largura), _preso(y + acima * (1 - janela.altura / antes.altura), janela.altura)

    x, y = centro(plano.x, plano.y)
    trajeto = [[t, *(round(v, 4) for v in centro(px, py))] for t, px, py in plano.trajeto] if plano.trajeto else None
    novo = replace(plano, x=round(x, 4), y=round(y, 4), zoom=round(zoom, 3), trajeto=trajeto)
    livre = (topo_da_legenda - FOLGA_DA_LEGENDA) / ALTURA
    for a in vistos:
        cx, cy = centro_em(novo, a.tempo)
        topo = cy - janela.altura / 2
        if (abs(a.x - cx) + rosto.largura / 2 > 0.47 * janela.largura or a.y - rosto.altura / 2 < topo
                or a.y + rosto.altura / 2 > topo + livre * janela.altura):
            return None
    return novo


def alternar_zoom(
    planos: list[Plano], amostras: dict[str, list[Amostra]], fins_de_frase: list[float], fonte: Fonte, topo_da_legenda: int,
) -> list[Plano]:
    """Quebra o plano longo de uma pessoa só: a cada fim de frase, o recorte aproxima ou volta, em corte seco."""
    prontos: list[Plano] = []
    for plano in planos:
        rostos = rostos_do_plano(plano)
        if disposicao(plano) != CHEIO or not rostos or plano.fim - plano.inicio <= CAMERA_PARADA:
            prontos.append(plano)
            continue
        cortes = [plano.inicio]
        for fim in fins_de_frase:
            if fim - cortes[-1] >= ENTRE_TROCAS and plano.fim - fim >= PEDACO_MINIMO:
                cortes.append(fim)
        pedacos: list[Plano] = []
        for a, b in zip(cortes, [*cortes[1:], plano.fim]):
            pedaco = replace(plano, inicio=a, fim=b)
            if pedacos and pedacos[-1].zoom == plano.zoom:
                vistos = [v for v in amostras.get(rostos[0].pessoa, []) if a <= v.tempo < b]
                pedaco = _mais_perto(pedaco, fonte, vistos, topo_da_legenda) if vistos else None
                if pedaco is None:  # não dá para aproximar aqui: continua como estava
                    pedacos[-1] = replace(pedacos[-1], fim=b)
                    continue
            pedacos.append(pedaco)
        prontos += pedacos
    return prontos


def seguir_na_faixa(planos: list[Plano], cenas: list[Cena], amostras: dict[str, list[Amostra]], fonte: Fonte) -> list[Plano]:
    """Na faixa, o recorte vai atrás de quem fala quando a pessoa (ou a câmera) anda; parado, continua parado."""
    prontos = []
    for plano in planos:
        meio = (plano.inicio + plano.fim) / 2
        cena = next((c for c in cenas if c.inicio <= meio < c.fim), None)
        rosto = _rosto_enquadrado(plano, cena.rostos) if cena is not None else None
        if rosto is None or plano.trajeto:
            prontos.append(plano)
            continue
        vistos = [a for a in amostras.get(rosto.pessoa, []) if cena.inicio <= a.tempo < cena.fim]
        zoom = max(1.0, min(plano.zoom, AMPLIACAO_NA_FAIXA / ampliacao(1.0, fonte, LARGURA, ALTURA_DE_BAIXO)))
        altura = tamanho_do_recorte(zoom, fonte, LARGURA, ALTURA_DE_BAIXO).altura
        centro = plano.x, _preso(olhos_de(rosto) + (0.5 - OLHOS) * altura, altura)
        x, y, trajeto = _seguir((LARGURA, ALTURA_DE_BAIXO), rosto, zoom, centro, fonte, vistos, plano.inicio, plano.fim)
        prontos.append(replace(plano, x=round(x, 4), y=round(y, 4), zoom=round(zoom, 3), trajeto=trajeto))
    return prontos


def _por_onde_passaram(plano: Plano, rostos: list[Rosto], amostras: dict[str, list[Amostra]]) -> list[Rosto]:
    """Cada rosto em todos os lugares em que foi visto no plano: com a câmera andando, a média da cena engana."""
    vistos = [
        replace(r, x=a.x, y=a.y) for r in rostos for a in amostras.get(r.pessoa, []) if plano.inicio <= a.tempo < plano.fim
    ]
    return vistos or rostos


def mostrar_todos(
    planos: list[Plano], cenas: list[Cena], amostras: dict[str, list[Amostra]], fonte: Fonte
) -> list[Plano]:
    """Na faixa: quando não se sabe quem fala e o recorte cortaria alguém, a imagem inteira."""
    largura = tamanho_do_recorte(1.0, fonte, LARGURA, ALTURA_DE_BAIXO).largura
    prontos = []
    for plano in planos:
        meio = (plano.inicio + plano.fim) / 2
        cena = next((c for c in cenas if c.inicio <= meio < c.fim), None)
        rostos = principais(cena) if cena is not None else []
        if len(rostos) < 2 or plano.divisao or _rosto_enquadrado(plano, rostos):
            prontos.append(plano)
            continue
        rostos = _por_onde_passaram(plano, rostos, amostras)
        x = _preso(plano.x, largura)
        cabe = all(abs(r.x - x) + r.largura / 2 <= largura / 2 for r in rostos)
        prontos.append(plano if cabe else plano_inteiro(plano.inicio, plano.fim, area_do_grupo(rostos)))
    return _juntar_inteiros(prontos)
