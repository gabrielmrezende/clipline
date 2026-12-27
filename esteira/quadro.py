"""Quadro cheio: qual disposição cada plano usa na tela e onde fica o recorte (`[enquadramento] quadro = "cheio"`).

    cheio     uma pessoa ocupa a tela inteira
    medio     recorte 4:5 com as bordas de cima e de baixo dissolvidas no desfoque (fonte sem definição para o cheio)
    dupla     duas pessoas empilhadas, a de baixo um pouco mais alta
    conteudo  o slide ou a tela em cima e quem fala, tirado do quadrinho dele, embaixo
    inteiro   a imagem inteira, sem cortar ninguém nem o texto, sobre o desfoque (grupo, slide, tela, desenho)
    cartao    o corte todo é uma imagem parada (a capa de um programa em áudio): ela inteira, num cartão, com a onda da voz
    faixa     a de sempre: recorte de 1080x1036 sobre a cópia desfocada

`medio` e `faixa` só existem na tela em pé. No 16:9, no 1:1 e no 4:5 (`tela.py`), quem fala ocupa sempre a tela toda, as
duas pessoas ficam nos painéis de `Tela.dupla` e quem está ao lado aparece inteiro ou não aparece.

Lógica pura, sem ffmpeg nem modelos: quem olha os quadros é o `nitidez.py`; quem escreve o filtro, o `quadro_filtros.py`.

No `enquadramento.json`, a disposição fica em `divisao`, no primeiro quadro: `{"quadro": "cheio", ...}`. Nas de um
quadro só, o recorte é o `x`, `y`, `zoom` e `trajeto` do próprio plano. Plano sem `divisao` é a faixa de sempre.

A disposição é escolhida pelo corte, não por cena: a mesma pessoa falando fica sempre do mesmo jeito, e a tela só muda
quando muda a voz ou o que está sendo mostrado. As tarjas lisas em volta da imagem saem antes de tudo (`moldura.py`).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from esteira.acompanhar import Amostra, Janela, percurso_calmo
from esteira.enquadrar import Cena, Rosto, enquadrar_rosto
from esteira.moldura import INTEIRA, Area, Parte
from esteira.planos import ZOOM_MAXIMO_DA_FAIXA, Plano, centro_em, paineis
from esteira.tela import VERTICAL, Painel, Tela

# As medidas da tela em pé; as das outras estão em tela.py.
LARGURA, ALTURA = VERTICAL.tamanho
FAIXA, CHEIO, MEDIO, DUPLA, INTEIRO = "faixa", "cheio", "medio", "dupla", "inteiro"
CONTEUDO, CARTAO = "conteudo", "cartao"
APOIO = "apoio"  # só na montagem, nunca no enquadramento.json: quem fala na parte de baixo, com uma imagem em cima
FUNDO_LIMPO = "limpo"
DIVIDIDA = "dividida"  # a tela dividida de `tela_dividida = true`: duas metades iguais
UM_QUADRO = (CHEIO, MEDIO)

SANGRIA = 0.01  # fração do quadro original que nunca aparece: transmissão costuma ter um fio preto na borda
ZOOM_MINIMO, ZOOM_MAXIMO = 1.03, VERTICAL.zoom_maximo
OLHOS = 1 / 3
CABELO = 0.3  # altura do cabelo acima da caixa do rosto, em alturas de rosto
RESPIRO = 0.03  # espaço mínimo acima do cabelo, fração da tela
FOLGA_DA_LEGENDA = 24  # px entre o queixo e a legenda
ROSTO_LARGO = 0.74  # rosto mais largo que isso no recorte: não sobra lugar para a cabeça se mexer

# Definição: largura das bordas mais fortes do rosto depois de ampliado, em pixels da tela. Medido nos dois episódios de
# teste: 720p de estúdio dá 6 a 8; a mesma imagem reduzida a 480p, 8; a 360p, 9; a 240p, 12, já borrada a olho nu.
BORDA_MAXIMA = 11.0
BORDA_SUPOSTA = 2.6  # px da fonte, quando não deu para medir
FOLGA_DA_BORDA = 1.15  # quanto o limite cede para a pessoa ficar do mesmo jeito em todas as cenas do corte

ALTURA_MEDIO, TOPO_MEDIO = 1350, 190
TOPOS_DO_MEDIO = (TOPO_MEDIO, 130, 70)  # rosto baixo na imagem: o recorte sobe na tela até o queixo sair da legenda
QUEIXO_LIVRE = 0.95  # fração dos momentos em que o queixo fica acima da legenda
# A emenda fica acima do meio: de 1440 para baixo o TikTok cobre a tela, e o rosto e o queixo têm de caber antes.
ALTURA_DE_CIMA, ALTURA_DE_BAIXO = (painel.altura for painel in VERTICAL.dupla)
ZOOM_NA_DUPLA = 2.0
MAIS_PERTO_NA_DUPLA = (1.0, 1.2, 1.45)  # sentadas lado a lado: aproxima até cada metade ter uma pessoa só
TOPO_DA_FAIXA = 442
AMPLIACAO_NA_FAIXA = 2.5  # num plano aberto de fonte 720p, o zoom 2 da faixa ampliaria 2,9 vezes e a pessoa sairia mole
TOPO_LIVRE = 460  # acima disso ficam as abas dos aplicativos e o cartão de título
PRINCIPAL = 0.45  # rosto menor que isso, em relação ao maior da cena, é figurante, plateia ou intérprete de Libras
ROSTO_PEQUENO = 0.09  # nenhum rosto maior que isso: a cena não é de alguém falando
ROSTO_NO_QUADRINHO = 0.035  # numa gravação de tela, a câmera de quem fala é pequena
MARGEM_DO_GRUPO = 1.1  # larguras de rosto de cada lado, para os ombros caberem
LARGURA_DO_GRUPO = 0.78  # fração do quadro original; menos que isso cortaria o cenário sem ganhar tamanho
MARGEM_DO_GRUPO_JUNTO = 0.35  # larguras de rosto de cada lado, quando o grupo inteiro cabe no 4:5
MARGEM_NA_TELA = 0.9  # larguras de rosto de cada lado, quando o grupo ocupa a tela toda (fora do vídeo em pé)
CABECA = 0.8  # larguras de rosto do centro até o fim do cabelo e do ombro de quem fica de fora
QUASE_QUADRADO = 1.15  # largura / altura: daí para baixo, encher a tela deitada com um pedaço mostraria só o rosto, borrado
BORDA_DO_QUADRINHO = 0.015  # do lado dele: a divisa achada erra por alguns pixels, e um fio do fundo ficaria no canto da tela
FOLGA_DO_VIZINHO = 0.3
PASSOS_DE_ZOOM = 8  # quantos tamanhos são tentados até quem está ao lado não sair pela metade
DESVIOS = (0.0, 0.07, 0.14)  # quanto o recorte anda para o lado, em larguras dele, pelo mesmo motivo
EM_PE = 0.85  # largura / altura
QUASE_9X16 = (0.5, 0.63)  # largura / altura; o que falta para encher a tela se corta sem ninguém notar
QUASE_A_TELA = (0.88, 1.12)  # o mesmo, em relação à proporção das outras telas
OLHAR_EM_PE = 0.38  # centro do que se vê de um vídeo em pé quando ele divide a tela com uma imagem
FUNDO_DA_TARJA = 0.55  # alturas de letra: o fundo escuro passa das letras
TARJA_LARGA = 0.14  # da largura da imagem; mais estreita que isso é estampa, número de camisa, placa
TARJA_NO_ALTO, TARJA_EMBAIXO = 0.24, 0.68  # onde ela fica, na altura da imagem
TARJA_BAIXA = 0.35  # da altura da imagem: um texto maior que isso é o assunto, e não um nome
SAI_DO_MEIO = 0.12  # do recorte: quanto o rosto sai do lugar para a tarja caber
CABELO_CURTO = 0.22  # alturas de rosto: onde o cabelo da maioria acaba
LINHA_DA_LEGENDA = 80  # px na tela em pé, com o contorno
DESCE_NA_DUPLA = 0.1  # do painel: quanto o queixo desce para a tarja sair, na metade em que a legenda não passa
FORA_DO_LUGAR = 0.05  # fração dos momentos em que o rosto pode passar do limite
MESMO_TAMANHO = 1.35  # o rosto de uma pessoa, na mesma câmera, não varia mais que isso
QUASE_TODO = 0.8  # do tempo de fala da pessoa
VEZ_CURTA = 2.5  # s
CENA_CURTA = 1.0  # s; cena sem rosto mais curta que isso segue a disposição da vizinha

Medir = Callable[[Cena, list[Rosto]], "Olhar"]


@dataclass
class Olhar:
    """O que se vê nos quadros de uma cena."""

    grafica: bool = False  # desenho, slide ou tela de computador
    area: Area | None = None  # a parte com conteúdo
    bordas: dict[str, float] = field(default_factory=dict)  # por pessoa, largura das bordas do rosto em px da fonte
    util: Area = INTEIRA  # a imagem de verdade, sem as tarjas lisas em volta
    quadrinhos: dict[str, Area] = field(default_factory=dict)  # chamada ou gravação de tela: só o vídeo de cada pessoa
    conteudo: Area | None = None  # o slide ou a tela que aparece ao lado dos quadrinhos
    parada: bool = False  # uma foto: nada se mexe na cena, nem os rostos
    escritos: list[Area] = field(default_factory=list)  # as tarjas de nome da gravação: `texto_na_imagem.tarjas_em`
    a_mostrar: dict[str, Area] = field(default_factory=dict)  # por pessoa, a tarja que o recorte dela mostra inteira
    sem_borda: tuple[str, ...] = ()  # de quem a imagem perdeu a borda em que a tarja estava


@dataclass(frozen=True)
class Fonte:
    """A gravação do episódio e a tela em que ela vai aparecer."""

    largura: int
    altura: int
    tela: Tela = VERTICAL

    @property
    def proporcao(self) -> float:
        return self.largura / self.altura

    @property
    def em_pe(self) -> bool:
        """Vídeo que já nasceu vertical (9:16, 3:4, 4:5): entra inteiro, sem outro recorte. O quadrado não conta. No 1:1 e
        no 4:5 ele é recortado em volta de quem fala, como os outros."""
        return self.proporcao <= EM_PE and (self.tela.em_pe or self.tela.deitada)

    def dentro(self, parte: Parte) -> "Fonte":
        """Um pedaço da gravação, na mesma tela."""
        return Fonte(*parte.tamanho, self.tela)

    def enche(self, area: Area = INTEIRA) -> bool:
        """A `area` tem a forma da tela, a menos de uma sobra que ninguém nota."""
        return QUASE_A_TELA[0] <= proporcao_da_area(area, self) / self.tela.proporcao <= QUASE_A_TELA[1]


# --- ler o plano ------------------------------------------------------------------------------------------------


def disposicao(plano: Plano) -> str:
    if not plano.divisao:
        return FAIXA
    primeiro = plano.divisao[0] if isinstance(plano.divisao, list) else None
    nome = primeiro.get("quadro", DIVIDIDA) if isinstance(primeiro, dict) else None
    if nome not in (CHEIO, MEDIO, DUPLA, CONTEUDO, INTEIRO, CARTAO, DIVIDIDA, APOIO):
        raise ValueError(
            f"enquadramento.json: quadro {nome!r} não existe (use cheio, medio, dupla, conteudo, inteiro ou cartao)")
    return nome


def rostos_do_plano(plano: Plano) -> list[Rosto]:
    """Os rostos que a disposição enquadrou, como foram medidos na cena (vazio na faixa de sempre)."""
    rostos = []
    for painel in plano.divisao or []:
        caixa = painel.get("rosto") if isinstance(painel, dict) else None
        if isinstance(caixa, list) and len(caixa) == 4:
            rostos.append(Rosto(str(painel.get("pessoa", "")), *(float(v) for v in caixa)))
    return rostos


def pessoa_do_conteudo(plano: Plano) -> Plano:
    """Quem fala, na metade de baixo do `conteudo`, como um plano comum."""
    try:
        p = plano.divisao[1]
        return Plano(plano.inicio, plano.fim, float(p["x"]), float(p["y"]), float(p["zoom"]), p.get("trajeto"))
    except (IndexError, KeyError, TypeError, ValueError):
        raise ValueError("enquadramento.json: o conteudo precisa da area do slide e do x, y e zoom de quem fala") from None


def area_do_plano(plano: Plano) -> tuple[float, float, float, float]:
    area = plano.divisao[0].get("area") if plano.divisao else None
    if not (isinstance(area, list) and len(area) == 4 and 0 <= area[0] < area[2] <= 1 and 0 <= area[1] < area[3] <= 1):
        return SANGRIA, SANGRIA, 1 - SANGRIA, 1 - SANGRIA
    return tuple(float(v) for v in area)


def caixa_na_folha(plano: Plano, fonte: "Fonte") -> tuple[float, float, float, float]:
    """O recorte das disposições de um quadro só, como (centro x, centro y, largura, altura), para a folha de planos."""
    if disposicao(plano) in (INTEIRO, CARTAO, CONTEUDO):
        x0, y0, x1, y1 = area_do_plano(plano)
        return (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    janela = tamanho_do_recorte(plano.zoom, fonte, *painel_de_um(plano, fonte.tela).tamanho)
    return plano.x, plano.y, janela.largura, janela.altura


def painel_de_um(plano: Plano, tela: Tela = VERTICAL) -> Painel:
    """Onde fica, na tela, o recorte de um plano de uma pessoa só."""
    if tela.em_pe and disposicao(plano) == MEDIO:
        return Painel(0, topo_do_medio(plano), LARGURA, ALTURA_MEDIO)
    if tela.em_pe and disposicao(plano) == FAIXA:
        return Painel(0, TOPO_DA_FAIXA, LARGURA, ALTURA_DE_BAIXO)
    return Painel(0, 0, *tela.tamanho)


def paineis_da_tela(plano: Plano, tela: Tela = VERTICAL) -> tuple[Painel, Painel] | None:
    """Os dois pedaços da tela dividida; None quando ela não se divide."""
    nome = disposicao(plano)
    if nome == DIVIDIDA and tela.em_pe:
        return Painel(0, 0, LARGURA, ALTURA // 2), Painel(0, ALTURA // 2, LARGURA, ALTURA // 2)
    return {DUPLA: tela.dupla, DIVIDIDA: tela.dupla, APOIO: tela.apoio, CONTEUDO: tela.apoio}.get(nome)


def emenda(plano: Plano, tela: Tela = VERTICAL) -> int | None:
    """A altura da emenda das duas metades empilhadas (a legenda vai em cima dela). None: não há, ou estão lado a lado."""
    metades = paineis_da_tela(plano, tela)
    return (metades[1].y or None) if metades else None


def topo_do_medio(plano: Plano) -> int:
    topo = plano.divisao[0].get("topo", TOPO_MEDIO) if plano.divisao else TOPO_MEDIO
    return int(topo) // 2 * 2 if isinstance(topo, (int, float)) and 0 <= topo <= ALTURA - ALTURA_MEDIO else TOPO_MEDIO


# --- geometria --------------------------------------------------------------------------------------------------


def tamanho_do_recorte(zoom: float, fonte: Fonte, largura: int, altura: int) -> Janela:
    """O recorte de proporção `largura`x`altura`, em fração do quadro original."""
    h = min(1 / max(zoom, 1e-9), 1.0)
    w = h * (largura / altura) / fonte.proporcao
    return Janela(w, h) if w <= 1 else Janela(1.0, h / w)


def ampliacao(zoom: float, fonte: Fonte, largura: int, altura: int) -> float:
    """Quantos pixels da tela cada pixel da fonte vira."""
    return largura / (tamanho_do_recorte(zoom, fonte, largura, altura).largura * fonte.largura)


def preso(centro: float, tamanho: float) -> float:
    """O centro do recorte sem sair do quadro original nem mostrar a sangria (quando cabe)."""
    margem = SANGRIA if tamanho <= 1 - 2 * SANGRIA else 0.0
    menor, maior = margem + tamanho / 2, 1 - margem - tamanho / 2
    return 0.5 if menor > maior else min(max(centro, menor), maior)


def olhos_de(rosto: Rosto) -> float:
    return rosto.y - rosto.altura * 0.1


def centro_vertical(rosto: Rosto, h: float, olhos: float, topo_da_legenda: float) -> float:
    """O centro que põe os olhos em `olhos` (fração do recorte). Primeiro o queixo fora da legenda (`topo_da_legenda`,
    fração do recorte), depois o cabelo inteiro na tela."""
    topo = olhos_de(rosto) - olhos * h
    topo = min(topo, rosto.y - (0.5 + CABELO) * rosto.altura - RESPIRO * h)
    topo = max(topo, rosto.y + 0.5 * rosto.altura - topo_da_legenda * h)
    return preso(topo + h / 2, h)


def borda_de(olhar: Olhar, pessoa: str) -> float:
    return olhar.bordas.get(pessoa) or BORDA_SUPOSTA


def zoom_que_aguenta(
    alvo: float, minimo: float, borda: float, fonte: Fonte, largura: int, altura: int, maxima: float = BORDA_MAXIMA
) -> float | None:
    """O maior zoom até `alvo` que não passa da borda `maxima`; None quando nem o `minimo` serve."""
    teto = maxima / (borda * ampliacao(1.0, fonte, largura, altura))
    return min(alvo, teto) if teto >= minimo else None


# --- cada disposição --------------------------------------------------------------------------------------------


def _alvo_do_zoom(altura_do_rosto: float, tela: Tela = VERTICAL) -> float:
    return min(max(tela.rosto_alvo / max(altura_do_rosto, 1e-9), ZOOM_MINIMO), tela.zoom_maximo)


def _folga(rosto: Rosto, janela: Janela) -> tuple[tuple[float, float], tuple[float, float]]:
    """Quanto o rosto anda dentro do recorte antes de o recorte ir atrás: o normal e o máximo, sem encostar na borda."""
    lado = max((janela.largura - rosto.largura) / 2 - 0.05 * janela.largura, 0.02 * janela.largura)
    return (min(lado, 0.13 * janela.largura), 0.08 * janela.altura), (min(lado, 0.24 * janela.largura), 0.14 * janela.altura)


def seguir(
    painel: tuple[int, int], rosto: Rosto, zoom: float, centro: tuple[float, float], fonte: Fonte,
    amostras: list[Amostra], inicio: float, fim: float, desvio: float = 0.0,
) -> tuple[float, float, list[list[float]] | None]:
    """`desvio`: quanto o recorte fica ao lado do rosto, em fração do quadro."""
    janela = tamanho_do_recorte(zoom, fonte, *painel)
    return percurso_calmo(
        amostras, inicio, fim, janela, *_folga(rosto, janela), (preso(rosto.x + desvio, janela.largura), centro[1]),
        (desvio, centro[1] - rosto.y), preso,
    )


def fora_ou_dentro(outro: Rosto, x: float, y: float, largura: float, altura: float, folga: float = 0.0) -> bool:
    """Quem não fala aparece inteiro ou não aparece: meio rosto na borda parece erro. `folga`: larguras de rosto que têm de
    sobrar até a borda, para o cabelo e a orelha."""
    dx, dy = abs(outro.x - x), abs(outro.y - y)
    dentro = dx + (0.5 + folga) * outro.largura <= largura / 2 and dy + outro.altura / 2 <= altura / 2
    fora = dx - CABECA * outro.largura >= largura / 2 or dy - outro.altura >= altura / 2
    return dentro or fora


def caixa_do_rosto(rosto: Rosto) -> list[float]:
    return [round(v, 4) for v in (rosto.x, rosto.y, rosto.largura, rosto.altura)]


def parte_de(olhar: Olhar, pessoa: str, fonte: Fonte) -> Parte:
    """De onde sai o recorte de `pessoa`: o quadrinho dela, se houver; senão, a imagem sem as tarjas."""
    area = olhar.quadrinhos.get(pessoa, olhar.util)
    if pessoa in olhar.quadrinhos and not fonte.tela.em_pe and pessoa not in (*olhar.a_mostrar, *olhar.sem_borda):  # em pé o recorte é estreito e quase nunca chega na divisa
        dx, dy = (BORDA_DO_QUADRINHO * (area[i + 2] - area[i]) for i in (0, 1))
        area = tuple(round(v, 4) for v in (area[0] + dx, area[1] + dy, area[2] - dx, area[3] - dy))
    return Parte(area, fonte.largura, fonte.altura)


def parte_do_painel(painel: dict, fonte: Fonte) -> Parte:
    """A mesma parte, guardada no plano: quem recorta de novo mais tarde também não pode mostrar a tarja nem o vizinho."""
    area = painel.get("parte")
    boa = isinstance(area, list) and len(area) == 4 and 0 <= area[0] < area[2] <= 1 and 0 <= area[1] < area[3] <= 1
    return Parte(tuple(area) if boa else INTEIRA, fonte.largura, fonte.altura)


def _com_a_parte(painel: dict, parte: Parte) -> dict:
    return painel if parte.area == INTEIRA else {**painel, "parte": list(parte.area)}


def sobra_do_queixo(plano: Plano, vistos: list[Amostra], janela: Janela, livre: float) -> float:
    """Quanto o queixo passa do limite `livre` (fração do recorte), em fração do quadro, sem contar os piores 5%."""
    if not vistos:
        return 0.0
    sobras = sorted(
        a.y + a.altura / 2 - (centro_em(plano, a.tempo)[1] + (livre - 0.5) * janela.altura) for a in vistos)
    return max(0.0, sobras[int(QUEIXO_LIVRE * (len(sobras) - 1))])


def plano_de_um(
    inicio: float, fim: float, rosto: Rosto, olhar: Olhar, fonte: Fonte, amostras: list[Amostra], topo_da_legenda: int,
    so: tuple[str, ...] = UM_QUADRO, borda_maxima: float = BORDA_MAXIMA, outros: list[Rosto] = (),
) -> Plano | None:
    """A pessoa na tela inteira ou, se a fonte não aguenta ou o rosto não cabe, no recorte 4:5. None: nenhum serve.
    `outros`: quem mais está na imagem, para o recorte das telas que não são em pé não cortar ninguém ao meio."""
    if not fonte.tela.em_pe:
        return _um_na_tela(inicio, fim, rosto, olhar, fonte, amostras, topo_da_legenda, outros) if CHEIO in so else None
    parte, borda = parte_de(olhar, rosto.pessoa, fonte), borda_de(olhar, rosto.pessoa)
    dentro, local = fonte.dentro(parte), parte.rosto(rosto)
    vistos = [a for a in parte.amostras(amostras) if inicio <= a.tempo < fim]
    opcoes = [(CHEIO, ALTURA, 0, _alvo_do_zoom(local.altura), OLHOS)]
    opcoes += [(MEDIO, ALTURA_MEDIO, topo, ZOOM_MINIMO, 0.34) for topo in TOPOS_DO_MEDIO]
    for nome, altura, topo, alvo, olhos in opcoes:
        zoom = zoom_que_aguenta(alvo, ZOOM_MINIMO, borda, dentro, LARGURA, altura, borda_maxima) if nome in so else None
        if zoom is None:
            continue
        janela = tamanho_do_recorte(zoom, dentro, LARGURA, altura)
        if local.largura > ROSTO_LARGO * janela.largura:
            continue
        livre = (topo_da_legenda - FOLGA_DA_LEGENDA - topo) / altura
        y = centro_vertical(local, janela.altura, olhos, livre)
        for _ in range(2):  # na segunda vez, o recorte desce o que o queixo passou da legenda
            if local.y + local.altura / 2 > y - janela.altura / 2 + livre * janela.altura:
                break  # nem na média o queixo ficaria livre
            x, y1, trajeto = seguir((LARGURA, altura), local, zoom, (local.x, y), dentro, vistos, inicio, fim)
            painel = {"quadro": nome, "pessoa": rosto.pessoa, "rosto": caixa_do_rosto(rosto), "borda": round(borda, 2)}
            if nome == MEDIO and topo != TOPO_MEDIO:
                painel["topo"] = topo
            painel = _com_a_parte(painel, parte)
            plano = Plano(inicio, fim, round(x, 4), round(y1, 4), round(zoom, 3), trajeto, [painel])
            sobra = sobra_do_queixo(plano, vistos, janela, livre)
            if sobra <= 0.002:
                return parte.plano_de_volta(plano, janela.altura)
            y = preso(y + sobra, janela.altura)
    return None


def _um_na_tela(
    inicio: float, fim: float, rosto: Rosto, olhar: Olhar, fonte: Fonte, amostras: list[Amostra], topo_da_legenda: int,
    outros: list[Rosto],
) -> Plano | None:
    """Quem fala enchendo a tela deitada, a quadrada ou a 4:5. A gravação deitada já tem quase a forma delas: ela aparece
    como foi feita, e o recorte só aproxima até o rosto ficar de bom tamanho, a imagem aguentar e ninguém sair pela metade."""
    parte, borda, tela = parte_de(olhar, rosto.pessoa, fonte), borda_de(olhar, rosto.pessoa), fonte.tela
    dentro, local = fonte.dentro(parte), parte.rosto(rosto)
    if tela.deitada and dentro.proporcao <= QUASE_QUADRADO:
        return plano_inteiro(inicio, fim, parte.area)
    ao_lado = [parte.rosto(r) for r in outros if r.pessoa != rosto.pessoa and parte.contem(r)]
    vistos = [a for a in parte.amostras(amostras) if inicio <= a.tempo < fim]
    alvo = _alvo_do_zoom(local.altura, tela)
    if alvo <= ZOOM_MINIMO and rosto.pessoa in olhar.sem_borda:
        alvo = 1.0  # a imagem dela já fechou o que precisava
    alvo = zoom_que_aguenta(alvo, 1.0, borda, dentro, *tela.tamanho) or 1.0
    passo = (alvo - 1.0) / PASSOS_DE_ZOOM
    zooms = [alvo - k * passo for k in range(PASSOS_DE_ZOOM + 1)] if passo > 0.01 and ao_lado else [alvo]
    livre = (topo_da_legenda - FOLGA_DA_LEGENDA) / tela.altura
    escolhido = None
    for zoom in zooms:
        janela = tamanho_do_recorte(zoom, dentro, *tela.tamanho)
        if local.largura > ROSTO_LARGO * janela.largura:
            continue
        y = centro_vertical(local, janela.altura, OLHOS, livre)
        for desvio in DESVIOS if ao_lado else DESVIOS[:1]:
            # Para longe de quem está mais perto: é o lado em que o rosto do vizinho sai da tela.
            perto = min(ao_lado, key=lambda r: abs(r.x - local.x)).x if ao_lado else local.x
            lado = desvio * janela.largura * (1 if perto < local.x else -1)
            x, y1, trajeto = seguir(tela.tamanho, local, zoom, (local.x, y), dentro, vistos, inicio, fim, lado)
            escolhido = escolhido or (zoom, janela, x, y1, trajeto)
            if all(fora_ou_dentro(r, x, y1, janela.largura, janela.altura, FOLGA_DO_VIZINHO) for r in ao_lado):
                break
        else:
            continue
        escolhido = zoom, janela, x, y1, trajeto
        break
    if escolhido is None:
        return None
    zoom, janela, x, y, trajeto = escolhido
    painel = {"quadro": CHEIO, "pessoa": rosto.pessoa, "rosto": caixa_do_rosto(rosto), "borda": round(borda, 2)}
    plano = Plano(inicio, fim, round(x, 4), round(y, 4), round(zoom, 3), trajeto, [_com_a_parte(painel, parte)])
    return parte.plano_de_volta(plano, janela.altura)


def _grupo_na_tela(
    inicio: float, fim: float, rostos: list[Rosto], olhar: Olhar, fonte: Fonte, topo_da_legenda: int
) -> Plano:
    """Todos na tela deitada, quadrada ou 4:5, sem faixa quando a gravação tem a forma dela: o recorte vai até onde
    ninguém encosta na borda. Numa chamada, os quadrinhos ficam como estavam."""
    parte, tela = parte_de(olhar, "", fonte), fonte.tela
    dentro, locais = fonte.dentro(parte), [parte.rosto(r) for r in rostos]
    folga, maior = MARGEM_NA_TELA * max(r.largura for r in locais), max(r.altura for r in locais)
    x0, x1 = min(r.x - r.largura / 2 for r in locais), max(r.x + r.largura / 2 for r in locais)
    y0, y1 = min(r.y - r.altura / 2 for r in locais) - CABELO * maior, max(r.y + r.altura / 2 for r in locais)
    inteira = tamanho_do_recorte(1.0, dentro, *tela.tamanho)
    if not olhar.quadrinhos and x1 - x0 <= inteira.largura and y1 - y0 <= inteira.altura:
        livre = (topo_da_legenda - FOLGA_DA_LEGENDA) / tela.altura
        preciso = max((x1 - x0 + 2 * folga) / inteira.largura, (y1 - y0) / inteira.altura / livre)
        alvo = max(1.0, min(1 / max(preciso, 1e-9), _alvo_do_zoom(maior, tela)))
        borda = max(borda_de(olhar, r.pessoa) for r in rostos)
        zoom = zoom_que_aguenta(alvo, 1.0, borda, dentro, *tela.tamanho) or 1.0
        janela = tamanho_do_recorte(zoom, dentro, *tela.tamanho)
        topo = max(min(y0 - RESPIRO * janela.altura, (y0 + y1) / 2 - 0.42 * janela.altura), y1 - livre * janela.altura)
        x, y = preso((x0 + x1) / 2, janela.largura), preso(topo + janela.altura / 2, janela.altura)
        plano = Plano(inicio, fim, round(x, 4), round(y, 4), round(zoom, 3), None, [{"quadro": CHEIO, "pessoa": ""}])
        return parte.plano_de_volta(plano, janela.altura)
    if tela.deitada and fonte.enche() and not fonte.enche(parte.area):
        return plano_inteiro(inicio, fim, encher_a_tela(INTEIRA, fonte))  # sem as tarjas ela sairia numa faixa
    area = parte.area if olhar.quadrinhos or fonte.enche(parte.area) else parte.area_de_volta(area_do_grupo(locais))
    return plano_inteiro(inicio, fim, encher_a_tela(area, fonte))


def plano_do_grupo(
    inicio: float, fim: float, rostos: list[Rosto], olhar: Olhar, fonte: Fonte, topo_da_legenda: int
) -> Plano:
    """Todos na tela. Quem está junto o bastante cabe no 4:5, bem maior; senão, a imagem na largura da tela."""
    if not fonte.tela.em_pe:
        return _grupo_na_tela(inicio, fim, rostos, olhar, fonte, topo_da_legenda)
    parte = parte_de(olhar, "", fonte)
    dentro, locais = fonte.dentro(parte), [parte.rosto(r) for r in rostos]
    folga = MARGEM_DO_GRUPO_JUNTO * max(r.largura for r in locais)
    x0, x1 = min(r.x - r.largura / 2 for r in locais) - folga, max(r.x + r.largura / 2 for r in locais) + folga
    y0, y1 = min(r.y - r.altura / 2 for r in locais), max(r.y + r.altura / 2 for r in locais)
    maior = max(r.altura for r in locais)
    borda = max(borda_de(olhar, r.pessoa) for r in rostos)
    janela = tamanho_do_recorte(ZOOM_MINIMO, dentro, LARGURA, ALTURA_MEDIO)
    livre = (topo_da_legenda - FOLGA_DA_LEGENDA - TOPO_MEDIO) / ALTURA_MEDIO
    cabe = x1 - x0 <= janela.largura and y1 - y0 + CABELO * maior <= livre * janela.altura
    if cabe and zoom_que_aguenta(ZOOM_MINIMO, ZOOM_MINIMO, borda, dentro, LARGURA, ALTURA_MEDIO):
        x = preso((x0 + x1) / 2, janela.largura)
        topo = min(y0 - CABELO * maior - RESPIRO * janela.altura, y0 - OLHOS * janela.altura + 0.4 * maior)
        y = preso(max(topo, y1 - livre * janela.altura) + janela.altura / 2, janela.altura)
        if x - janela.largura / 2 <= x0 + folga and x1 - folga <= x + janela.largura / 2:
            plano = Plano(inicio, fim, round(x, 4), round(y, 4), ZOOM_MINIMO, None, [{"quadro": MEDIO, "pessoa": ""}])
            return parte.plano_de_volta(plano, janela.altura)
    return plano_inteiro(inicio, fim, parte.area_de_volta(area_do_grupo(locais)))


def _painel_da_dupla(
    rosto: Rosto, embaixo: bool, inicio: float, fim: float, olhar: Olhar, fonte: Fonte, amostras: list[Amostra],
    mais_perto: float = 1.0, no_apoio: bool = False,
) -> dict | None:
    onde = fonte.tela.apoio[1] if no_apoio else fonte.tela.dupla[embaixo]
    parte = parte_de(olhar, rosto.pessoa, fonte)
    dentro, local = fonte.dentro(parte), parte.rosto(rosto)
    minimo = 1.0 if rosto.pessoa in olhar.sem_borda else ZOOM_MINIMO
    alvo = min(max(onde.rosto / local.altura, minimo) * mais_perto, ZOOM_NA_DUPLA)
    zoom = zoom_que_aguenta(alvo, 1.0, borda_de(olhar, rosto.pessoa), dentro, *onde.tamanho)
    if zoom is None:
        return None
    janela = tamanho_do_recorte(zoom, dentro, *onde.tamanho)
    if local.largura > ROSTO_LARGO * janela.largura:
        return None
    y = centro_vertical(local, janela.altura, onde.olhos, onde.queixo)
    x, y, trajeto = seguir(onde.tamanho, local, zoom, (local.x, y), dentro, parte.amostras(amostras), inicio, fim)
    medidas = {"x": round(x, 4), "y": round(y, 4), "zoom": round(zoom, 3), "trajeto": trajeto}
    medidas = parte.de_volta(medidas, janela.altura)
    if not trajeto:
        del medidas["trajeto"]
    return _com_a_parte({"quadro": DUPLA, "pessoa": rosto.pessoa, **medidas, "rosto": caixa_do_rosto(rosto)}, parte)


def plano_de_dois(
    inicio: float, fim: float, dois: list[Rosto], olhar: Olhar, fonte: Fonte, amostras: dict[str, list[Amostra]],
    embaixo: str = "",
) -> Plano | None:
    """As duas pessoas empilhadas, a da esquerda em cima ou, com `embaixo`, essa pessoa na metade de baixo, que é a
    maior. Nas telas em que elas ficam lado a lado, cada uma no lado em que estava. None: a fonte não aguenta, ou as duas
    estão tão perto que cada metade mostraria também um pedaço da outra."""
    empilhadas = fonte.tela.dupla[1].y > 0
    cima, baixo = sorted(dois, key=lambda r: (empilhadas and r.pessoa == embaixo, r.x))
    for mais_perto in MAIS_PERTO_NA_DUPLA:
        paineis = [
            _painel_da_dupla(r, de_baixo, inicio, fim, olhar, fonte, amostras.get(r.pessoa, []), mais_perto)
            for r, de_baixo in ((cima, False), (baixo, True))
        ]
        if None in paineis:
            return None
        sozinhos = all(
            abs(outro.x - painel["x"]) - outro.largura / 2
            >= tamanho_do_recorte(painel["zoom"], fonte, *onde.tamanho).largura / 2 or _fora_na_vertical(outro, painel, fonte, onde)
            for painel, onde, outro in zip(paineis, fonte.tela.dupla, (baixo, cima))
        )
        if sozinhos:
            return Plano(inicio, fim, round((cima.x + baixo.x) / 2, 4), 0.5, 1.0, None, paineis)
    return None


def _fora_na_vertical(outro: Rosto, painel: dict, fonte: Fonte, onde: Painel) -> bool:
    """Numa chamada, a outra pessoa pode estar no quadrinho de cima ou de baixo, na mesma coluna."""
    metade = tamanho_do_recorte(painel["zoom"], fonte, *onde.tamanho).altura / 2
    return abs(outro.y - painel["y"]) - outro.altura / 2 >= metade


def plano_de_conteudo(
    inicio: float, fim: float, rosto: Rosto, olhar: Olhar, fonte: Fonte, amostras: list[Amostra]
) -> Plano | None:
    """O slide em cima e quem fala embaixo, enchendo a metade dele. O quadrinho de uma gravação de tela é pequeno, e
    ampliado perde definição: ainda assim vale mais que um selo no canto, porque o texto fica com a metade de cima. Na tela
    deitada a gravação já é assim, com o texto no maior tamanho que ele tem: ela entra inteira."""
    if olhar.conteudo is None or rosto.pessoa not in olhar.quadrinhos or fonte.tela.deitada:
        return None
    sem_limite = replace(olhar, bordas={rosto.pessoa: 0.01})
    pessoa = _painel_da_dupla(rosto, True, inicio, fim, sem_limite, fonte, amostras, no_apoio=True)
    if pessoa is None:
        return None
    pessoa.pop("quadro")
    cima = {"quadro": CONTEUDO, "area": [round(v, 4) for v in olhar.conteudo], "lento": True}
    return Plano(inicio, fim, round(rosto.x, 4), 0.5, 1.0, None, [cima, pessoa])


def plano_de_apoio(plano: Plano, fonte: Fonte) -> Plano:
    """O mesmo plano na parte de baixo da tela (na deitada, na metade da direita), para a imagem ocupar a outra."""
    nome, rostos = disposicao(plano), rostos_do_plano(plano)
    if nome == FAIXA:
        return replace(plano, divisao=[{"quadro": APOIO}])
    if nome == INTEIRO and fonte.em_pe:
        return replace(plano, x=0.5, y=OLHAR_EM_PE, zoom=1.0, trajeto=None, divisao=[{"quadro": APOIO}])
    if nome in UM_QUADRO and rostos:
        return _apoio_de_um(plano, rostos[0], fonte, painel_de_um(plano, fonte.tela))
    if nome == DUPLA and "parte" in plano.divisao[1] and fonte.tela.dupla[1].tamanho != fonte.tela.apoio[1].tamanho:
        do_lado = replace(pessoa_do_conteudo(plano), divisao=[plano.divisao[1]])
        return _apoio_de_um(do_lado, rostos[1], fonte, fonte.tela.dupla[1])
    if nome == CONTEUDO or nome == DUPLA and "parte" in plano.divisao[1]:
        # numa chamada, a metade de baixo já é o quadrinho de quem fala, sem o vizinho: fica onde está
        baixo = pessoa_do_conteudo(plano)
        return replace(baixo, divisao=[{**plano.divisao[1], "quadro": APOIO}])
    area = area_do_grupo(rostos) if rostos else area_do_plano(plano)
    painel = {"quadro": APOIO, "area": list(area)}
    if (plano.divisao or [{}])[0].get("fundo"):
        painel["fundo"] = plano.divisao[0]["fundo"]
    return replace(plano, trajeto=None, divisao=[painel])


def _apoio_de_um(plano: Plano, rosto: Rosto, fonte: Fonte, onde_estava: Painel) -> Plano:
    """A pessoa do quadro cheio ou do 4:5, sem ampliar mais do que ele já ampliava, e seguida do mesmo jeito."""
    onde = fonte.tela.apoio[1]
    parte, local = recorte_local(plano, fonte, onde_estava)
    dentro, rosto = fonte.dentro(parte), parte.rosto(rosto)
    de_antes = ampliacao(local.zoom, dentro, *onde_estava.tamanho)
    alvo = min(max(onde.rosto / rosto.altura, ZOOM_MINIMO), ZOOM_NA_DUPLA)
    zoom = max(1.0, min(alvo, de_antes / ampliacao(1.0, dentro, *onde.tamanho)))
    janela = tamanho_do_recorte(zoom, dentro, *onde.tamanho)
    y = centro_vertical(rosto, janela.altura, onde.olhos, onde.queixo)

    def centro(px: float, py: float) -> tuple[float, float]:
        return preso(px, janela.largura), preso(y + py - local.y, janela.altura)

    trajeto = [[t, *centro(px, py)] for t, px, py in local.trajeto] if local.trajeto else None
    x, y0 = centro(local.x, local.y)
    novo = replace(plano, x=x, y=y0, zoom=zoom, trajeto=trajeto, divisao=[{**plano.divisao[0], "quadro": APOIO}])
    return parte.plano_de_volta(novo, janela.altura)


def recorte_local(plano: Plano, fonte: Fonte, onde: Painel | None = None) -> tuple[Parte, Plano]:
    """(de onde sai o recorte de um plano cheio ou 4:5, o plano nas medidas dessa parte)."""
    parte, onde = parte_do_painel(plano.divisao[0], fonte), onde or painel_de_um(plano, fonte.tela)
    return parte, parte.plano_para_dentro(plano, tamanho_do_recorte(plano.zoom, fonte, *onde.tamanho).altura)


def area_do_grupo(rostos: list[Rosto]) -> tuple[float, float, float, float]:
    """A parte do quadro com todos os rostos e os ombros deles, na altura inteira."""
    folga = MARGEM_DO_GRUPO * max(r.largura for r in rostos)
    esquerda = min(r.x - r.largura / 2 for r in rostos) - folga
    direita = max(r.x + r.largura / 2 for r in rostos) + folga
    metade = min(max(direita - esquerda, LARGURA_DO_GRUPO), 1 - 2 * SANGRIA) / 2
    centro = preso((esquerda + direita) / 2, 2 * metade)
    return centro - metade, SANGRIA, centro + metade, 1 - SANGRIA


def plano_inteiro(
    inicio: float, fim: float, area: tuple[float, float, float, float] | None, grafica: bool = False, parada: bool = False,
) -> Plano:
    """`grafica`: desenho, slide ou tela de computador; o fundo é uma cor só, para não disputar com o texto. `parada`: uma
    foto; ganha um movimento lento."""
    a = area or (SANGRIA, SANGRIA, 1 - SANGRIA, 1 - SANGRIA)
    painel = {"quadro": INTEIRO, "area": [round(v, 4) for v in a]}
    if grafica:
        painel["fundo"] = FUNDO_LIMPO
    if parada:
        painel["lento"] = True
    return Plano(inicio, fim, round((a[0] + a[2]) / 2, 4), round((a[1] + a[3]) / 2, 4), 1.0, None, [painel])


def plano_de_cartao(inicio: float, fim: float, area: Area = INTEIRA) -> Plano:
    """Uma imagem parada no corte inteiro: ela toda num cartão, com movimento lento e a onda da voz embaixo."""
    painel = {"quadro": CARTAO, "area": [round(v, 4) for v in area], "lento": True}
    return Plano(inicio, fim, round((area[0] + area[2]) / 2, 4), round((area[1] + area[3]) / 2, 4), 1.0, None, [painel])


def proporcao_da_area(area: Area, fonte: Fonte) -> float:
    return (area[2] - area[0]) * fonte.largura / ((area[3] - area[1]) * fonte.altura)


def encher_a_tela(area: Area, fonte: Fonte) -> Area:
    """Uma imagem quase da forma da tela perde a sobra e a ocupa toda, sem um fio de fundo em volta."""
    proporcao, tela = proporcao_da_area(area, fonte), fonte.tela.proporcao
    quase = QUASE_9X16[0] <= proporcao <= QUASE_9X16[1] if fonte.tela.em_pe else fonte.enche(area)
    if not quase:
        return area
    x0, y0, x1, y1 = area
    if proporcao > tela:
        sobra = (x1 - x0) * (1 - tela / proporcao) / 2
        return x0 + sobra, y0, x1 - sobra, y1
    sobra = (y1 - y0) * (1 - proporcao / tela) / 2
    return x0, y0 + sobra, x1, y1 - sobra


def caber(area: tuple[float, float, float, float], fonte: Fonte, topo: int, base: int) -> tuple[int, int, int, int]:
    """Onde a `area` da fonte entra na tela, entre `topo` e `base`: largura, altura, x e y (pares), sem deformar."""
    return caber_no(area, fonte, Painel(0, topo, fonte.tela.largura, base - topo))


def caber_no(area: Area, fonte: Fonte, onde: Painel) -> tuple[int, int, int, int]:
    """O mesmo, dentro de um pedaço da tela."""
    proporcao = proporcao_da_area(area, fonte)
    largura, altura = onde.largura, onde.largura / proporcao
    if altura > onde.altura:
        largura, altura = onde.altura * proporcao, onde.altura
    largura, altura = round(largura / 2) * 2, round(altura / 2) * 2
    return largura, altura, onde.x + (onde.largura - largura) // 4 * 2, (onde.y + (onde.altura - altura) // 2) // 2 * 2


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


def plano_em_pe(inicio: float, fim: float, parada: bool = False) -> Plano:
    return plano_inteiro(inicio, fim, INTEIRA, parada=parada)


def plano_com_titulo(inicio: float, fim: float, titulo: str, area: Area = INTEIRA) -> Plano:
    """Um programa em áudio sem capa: o fundo de `fonte.py` e, no meio dele, o título do corte, escrito na montagem.
    `area`: fora do 9:16, o pedaço liso desse fundo, e a onda também é escrita na montagem."""
    plano = plano_inteiro(inicio, fim, area)
    return replace(plano, divisao=[{**plano.divisao[0], "titulo": titulo}])


def _rosto_enquadrado(plano: Plano, rostos: list[Rosto]) -> Rosto | None:
    """O rosto que o `enquadrar` escolheu (quem fala). Só o x não basta: numa mesa de três, o centro do plano aberto
    pode cair em cima de quem está no meio."""
    def e_dele(rosto: Rosto) -> bool:
        dele = enquadrar_rosto(rosto)
        return abs(dele.x - plano.x) < 1e-6 and (dele.y, dele.zoom) == (plano.y, plano.zoom)

    return None if plano.divisao else next((r for r in rostos if e_dele(r)), None)


@dataclass
class Vez:
    """Um pedaço do corte com a mesma câmera e a mesma pessoa falando: é o que ganha uma disposição."""

    plano: Plano  # como a faixa o mostraria
    cena: Cena
    rostos: list[Rosto]  # os que contam
    quem: Rosto | None  # quem fala; None: não se sabe, ou não aparece
    dois: list[Rosto]  # os dois que conversam depressa
    olhar: Olhar
    amostras: dict[str, list[Amostra]]

    @property
    def duracao(self) -> float:
        return self.plano.fim - self.plano.inicio


@dataclass
class _Tela:
    """O que vale para o corte inteiro."""

    fonte: Fonte
    topo_da_legenda: int
    quem_mais_fala: str = ""


def _na_faixa(vez: Vez, tela: _Tela) -> Plano:
    """Nem cheio nem 4:5: a faixa de sempre ou, se nela o queixo também fica debaixo da legenda, a imagem inteira."""
    rosto, plano = vez.quem, vez.plano
    parte = parte_de(vez.olhar, rosto.pessoa, tela.fonte)
    if not tela.fonte.tela.em_pe:
        return _todos(vez, tela)  # a faixa é da tela em pé
    if parte.area != INTEIRA:  # sem as tarjas, o quadro é outro: a faixa é calculada de novo dentro dele
        local = enquadrar_rosto(parte.rosto(rosto))
        dentro = tela.fonte.dentro(parte)
        janela = tamanho_do_recorte(local.zoom, dentro, LARGURA, ALTURA_DE_BAIXO)
        local = replace(plano, x=preso(local.x, janela.largura), y=preso(local.y, janela.altura), zoom=local.zoom)
        plano = parte.plano_de_volta(local, janela.altura)
        plano = replace(plano, zoom=min(plano.zoom, ZOOM_MAXIMO_DA_FAIXA))
    queixo = (rosto.y + rosto.altura / 2 - preso(plano.y, 1 / plano.zoom)) * plano.zoom + 0.5
    coberto = TOPO_DA_FAIXA + queixo * ALTURA_DE_BAIXO > tela.topo_da_legenda - FOLGA_DA_LEGENDA
    if coberto or tela.fonte.em_pe:
        return _todos(vez, tela)
    return replace(plano, divisao=None)


def _todos(vez: Vez, tela: _Tela) -> Plano:
    vistos = _por_onde_passaram(vez.plano, vez.rostos, vez.amostras)
    plano = plano_do_grupo(vez.plano.inicio, vez.plano.fim, vistos, vez.olhar, tela.fonte, tela.topo_da_legenda)
    return _com_os_nomes(plano, vez.olhar) if vez.olhar.escritos and tela.fonte.tela.em_pe else plano


def _um(vez: Vez, tela: _Tela, so: tuple[str, ...] = UM_QUADRO, borda: float = BORDA_MAXIMA) -> Plano | None:
    vistos = vez.amostras.get(vez.quem.pessoa, [])
    plano = plano_de_um(
        vez.plano.inicio, vez.plano.fim, vez.quem, vez.olhar, tela.fonte, vistos, tela.topo_da_legenda, so, borda, vez.cena.rostos)
    if plano is not None and vez.quem.pessoa in vez.olhar.a_mostrar:
        return _com_a_tarja(plano, vez, tela) or plano
    return plano


# --- a tarja de nome da gravação ----------------------------------------------------------------------------------


def _na_janela(plano: Plano, tempo: float, fonte: Fonte, onde: Painel) -> Area:
    """O pedaço do quadro original que se vê em `tempo`."""
    janela = tamanho_do_recorte(plano.zoom, fonte, *onde.tamanho)
    x, y = centro_em(plano, tempo)
    x0, y0 = (min(max(c - lado / 2, 0.0), 1 - lado) for c, lado in ((x, janela.largura), (y, janela.altura)))
    return x0, y0, x0 + janela.largura, y0 + janela.altura


def _recortes(plano: Plano, tela: Tela) -> list[tuple[Plano, Painel, str]]:
    """(o recorte, onde ele fica na tela, de quem é), das disposições em que uma pessoa é recortada."""
    nome = disposicao(plano)
    if nome in UM_QUADRO:
        return [(plano, painel_de_um(plano, tela), str(plano.divisao[0].get("pessoa", "")))]
    if nome == DUPLA:
        return [(p, onde, str(q.get("pessoa", "")))
                for p, onde, q in zip(paineis(plano), paineis_da_tela(plano, tela), plano.divisao)]
    if nome == CONTEUDO:
        return [(pessoa_do_conteudo(plano), tela.apoio[1], str(plano.divisao[1].get("pessoa", "")))]
    return []


def _momentos(plano: Plano, amostras: list[Amostra] = ()) -> list[float]:
    vistos = [a.tempo for a in amostras if plano.inicio <= a.tempo < plano.fim]
    return vistos or [t for t, _, _ in plano.trajeto or [] if plano.inicio <= t <= plano.fim] or [(plano.inicio + plano.fim) / 2]


def _pela_metade(tarja: Area, janela: Area) -> bool:
    """A tarja aparece, mas não inteira. O detector passa um pouco das letras: a sobra dele não conta."""
    folga = 0.15 * (tarja[3] - tarja[1])
    x0, y0, x1, y1 = janela
    fundo = FUNDO_DA_TARJA * (tarja[3] - tarja[1])
    fora = tarja[2] <= x0 or tarja[0] >= x1 or tarja[3] + fundo <= y0 + 1e-4 or tarja[1] - fundo >= y1 - 1e-4
    dentro = tarja[0] + folga >= x0 and tarja[1] + folga >= y0 and tarja[2] - folga <= x1 and tarja[3] - folga <= y1
    return not fora and not dentro


def corta_tarja(plano: Plano, tarjas: Sequence[Area], fonte: Fonte, pessoa: str | None = None) -> bool:
    """Alguma tarja sai cortada na borda do recorte (de `pessoa`, ou de qualquer uma)."""
    return any(_pela_metade(t, _na_janela(p, quando, fonte, onde)) for p, onde, dono in _recortes(plano, fonte.tela)
               if pessoa in (None, dono) for quando in _momentos(p) for t in tarjas)


def _tarjas_da(area: Area, escritos: Sequence[Area]) -> tuple[list[Area], list[Area]]:
    """(as do alto, as de baixo) que ficam na borda de `area`, a imagem de uma pessoa."""
    largura, altura = area[2] - area[0], area[3] - area[1]
    alto, baixo = [], []
    for t in escritos:
        meio = (t[0] + t[2]) / 2, (t[1] + t[3]) / 2
        nela = area[0] <= meio[0] <= area[2] and area[1] <= meio[1] <= area[3]
        if nela and t[2] - t[0] >= TARJA_LARGA * largura and t[3] - t[1] <= TARJA_BAIXA * altura:
            if (t[3] - area[1]) / altura < TARJA_NO_ALTO:
                alto.append(t)
            elif (t[1] - area[1]) / altura > TARJA_EMBAIXO:
                baixo.append(t)
    return alto, baixo


def _sem_a_borda(area: Area, alto: Sequence[Area], baixo: Sequence[Area]) -> Area:
    """`area` sem a faixa em que as tarjas estão, com o fundo delas."""
    y0 = max([area[1], *(t[3] + FUNDO_DA_TARJA * (t[3] - t[1]) for t in alto)])
    y1 = min([area[3], *(t[1] - FUNDO_DA_TARJA * (t[3] - t[1]) for t in baixo)])
    return area[0], round(y0, 4), area[2], round(y1, 4)


def _queixo_ate(plano: Plano, onde: Painel, tela: _Tela, era: float = 0.0) -> float:
    """Até onde o queixo pode descer, em fração do recorte. `era`: onde ele ficava."""
    na_tela = tela.fonte.tela
    if disposicao(plano) not in UM_QUADRO and onde.altura < na_tela.altura:  # a legenda fica na emenda das duas metades
        return max(onde.queixo, era + DESCE_NA_DUPLA) if onde.y else onde.queixo
    if na_tela.em_pe:
        return (tela.topo_da_legenda - FOLGA_DA_LEGENDA - onde.y) / onde.altura
    # Sem a tarja, a legenda pode descer até o pé da tela: `lugar_da_legenda.py` a tira de cima do queixo.
    linhas = LINHA_DA_LEGENDA * na_tela.letra * (1 if na_tela.deitada else 2)
    return max(tela.topo_da_legenda, na_tela.fim_da_legenda - linhas) / onde.altura


def _rosto_livre(novo: Plano, antes: Plano, vez: Vez, tela: _Tela, rosto: Rosto, parte: Parte) -> bool:
    """No recorte novo, o rosto de `rosto` continua inteiro, longe da legenda e de um tamanho que não incomoda. `parte`: a
    imagem da pessoa antes de perder a borda."""
    fonte = tela.fonte
    achar = {dono: (p, onde) for p, onde, dono in _recortes(novo, fonte.tela)}
    de_antes = {dono: (p, onde) for p, onde, dono in _recortes(antes, fonte.tela)}
    if rosto.pessoa not in achar or rosto.pessoa not in de_antes:
        return False
    (p, onde), (velho, _) = achar[rosto.pessoa], de_antes[rosto.pessoa]
    dois = disposicao(novo) not in UM_QUADRO
    inteira = parte.area[3] - parte.area[1]
    teto = ZOOM_NA_DUPLA if dois else fonte.tela.zoom_maximo
    if p.zoom * inteira > max(teto, velho.zoom * inteira) + 0.005:
        return False
    vistos = [a for a in vez.amostras.get(rosto.pessoa, []) if novo.inicio <= a.tempo < novo.fim]
    vistos = vistos or [Amostra((novo.inicio + novo.fim) / 2, rosto.x, rosto.y, rosto.altura)]
    if rosto.altura * p.zoom * onde.altura > max(1.01 * fonte.tela.rosto_maximo, rosto.altura * velho.zoom * onde.altura):
        return False

    def lugares(plano: Plano) -> list[tuple[float, float, float]]:
        """(cabelo, queixo, lado) de cada momento, em frações do recorte."""
        saida = []
        for a in vistos:
            x0, y0, x1, y1 = _na_janela(plano, a.tempo, fonte, onde)
            saida.append(((a.y - (0.5 + CABELO_CURTO) * a.altura - y0) / (y1 - y0), (a.y + a.altura / 2 - y0) / (y1 - y0),
                          min(a.x - rosto.largura / 2 - x0, x1 - a.x - rosto.largura / 2) / (x1 - x0)))
        return saida

    def quase_todos(valores: list[float]) -> float:
        """O pior valor, sem contar os poucos momentos em que a pessoa se mexeu demais."""
        return sorted(valores, reverse=True)[int(FORA_DO_LUGAR * len(valores))]

    agora, era = lugares(p), lugares(velho)
    queixo_de_antes = quase_todos([q for _, q, _ in era])
    livre = _queixo_ate(novo, onde, tela, queixo_de_antes)
    return (quase_todos([-c for c, _, _ in agora]) <= max(0.0, quase_todos([-c for c, _, _ in era]))
            and quase_todos([q for _, q, _ in agora]) <= max(livre, queixo_de_antes)
            and quase_todos([-lado for _, _, lado in agora]) <= max(0.0, quase_todos([-lado for _, _, lado in era])))


def _com_a_tarja(plano: Plano, vez: Vez, tela: _Tela) -> Plano | None:
    """O mesmo plano de uma pessoa, um pouco mais aberto ou mais para o lado, com a tarja inteira. None: não cabe."""
    pessoa, fonte, onde = vez.quem.pessoa, tela.fonte, painel_de_um(plano, tela.fonte.tela)
    parte, tarja = parte_de(vez.olhar, pessoa, fonte), vez.olhar.a_mostrar[pessoa]
    area = parte.area
    maior = tamanho_do_recorte(1.0, fonte.dentro(parte), *onde.tamanho).altura * (area[3] - area[1])
    menor = min(1 / plano.zoom, maior)
    for k in range(PASSOS_DE_ZOOM + 1):
        zoom = 1 / (menor + (maior - menor) * k / PASSOS_DE_ZOOM)
        janela = tamanho_do_recorte(zoom, fonte, *onde.tamanho)
        lados = (janela.largura, janela.altura)
        if any(tarja[i + 2] - tarja[i] > lados[i] for i in (0, 1)):
            continue
        centro = []
        for i, c in enumerate((plano.x, plano.y)):
            de = max(area[i], tarja[i + 2] - lados[i])
            ate = min(area[i + 2] - lados[i], tarja[i])
            centro.append(None if de > ate + 0.002 else min(max(c - lados[i] / 2, de), max(de, ate)) + lados[i] / 2)
        if None in centro or any(abs(c - v) > SAI_DO_MEIO * lado for c, v, lado in zip(centro, (plano.x, plano.y), lados)):
            continue
        novo = replace(plano, x=round(centro[0], 4), y=round(centro[1], 4), zoom=round(zoom, 4), trajeto=None)
        if not corta_tarja(novo, [tarja], fonte) and _rosto_livre(novo, plano, vez, tela, vez.quem, parte):
            return novo
    return None


def _sem_tarja_cortada(vez: Vez, tela: _Tela) -> Vez:
    """A tarja de nome que a gravação já traz aparece inteira ou não aparece. Ou a imagem da pessoa perde a borda em que
    a tarja está, e o recorte fecha um pouco, ou o recorte abre até a tarja caber. Se as duas saídas estragam o rosto, a vez
    fica como estava. Sem tarja, nada muda."""
    if not vez.olhar.escritos or vez.olhar.parada:
        return vez
    antes = _melhor(vez, tela)
    for _, _, pessoa in _recortes(antes, tela.fonte.tela):
        rosto = next((r for r in vez.rostos if r.pessoa == pessoa), None)
        olhar, parte = vez.olhar, parte_de(vez.olhar, pessoa, tela.fonte)
        alto, baixo = _tarjas_da(olhar.quadrinhos.get(pessoa, olhar.util), olhar.escritos)
        if rosto is None or not corta_tarja(antes, [*alto, *baixo], tela.fonte, pessoa):
            continue
        sem = _sem_a_borda(parte.area, alto, baixo)
        if pessoa in olhar.quadrinhos:
            fechado = replace(olhar, quadrinhos={**olhar.quadrinhos, pessoa: sem}, sem_borda=(*olhar.sem_borda, pessoa))
        else:
            fechado = replace(olhar, util=sem, sem_borda=(*olhar.sem_borda, pessoa))
        aberto = replace(olhar, a_mostrar={**olhar.a_mostrar, pessoa: _em_volta([*alto, *baixo])})
        # Na tela deitada a gravação já tem a forma dela: mostrar o nome quase não muda a imagem.
        for outro in (aberto, fechado) if tela.fonte.tela.deitada else (fechado, aberto):
            if outro is fechado and sem[3] - sem[1] < (parte.area[3] - parte.area[1]) / 2:
                continue
            tentativa = replace(vez, olhar=outro)
            novo = _melhor(tentativa, tela)
            if (disposicao(novo) == disposicao(antes) and not corta_tarja(novo, olhar.escritos, tela.fonte, pessoa)
                    and _rosto_livre(novo, antes, vez, tela, rosto, parte)):
                vez, antes = tentativa, novo
                break
    return vez


def _com_os_nomes(plano: Plano, olhar: Olhar) -> Plano:
    """O grupo na largura da tela em pé: a área cresce para os lados até os nomes que ela cortava caberem."""
    if disposicao(plano) != INTEIRO:
        return plano
    area = area_do_plano(plano)
    nomes = [t for a in olhar.quadrinhos.values() or [olhar.util] for lado in _tarjas_da(a, olhar.escritos) for t in lado]
    cortados = [t for t in nomes if _pela_metade(t, area) and area[1] <= t[1] and t[3] <= area[3]]
    if not cortados:
        return plano
    x0, _, x1, _ = _em_volta([area, *((t[0] - SANGRIA, t[1], t[2] + SANGRIA, t[3]) for t in cortados)])
    return plano_inteiro(plano.inicio, plano.fim, (max(0.0, x0), area[1], min(1.0, x1), area[3]))


def _em_volta(areas: Sequence[Area]) -> Area:
    return min(a[0] for a in areas), min(a[1] for a in areas), max(a[2] for a in areas), max(a[3] for a in areas)


def _subir(plano: Plano, tarjas: Sequence[Area], amostras: dict[str, list[Amostra]], tela: _Tela) -> Plano | None:
    """O pedaço aproximado, um pouco mais para cima, até a tarja de baixo sair dele. None: o cabelo ou o queixo não deixam."""
    fonte, onde, painel = tela.fonte, painel_de_um(plano, tela.fonte.tela), plano.divisao[0]
    parte, janela = parte_do_painel(painel, fonte), tamanho_do_recorte(plano.zoom, fonte, *onde.tamanho)
    baixo = _tarjas_da(parte.area, tarjas)[1]
    if not baixo:
        return None
    ate = _sem_a_borda(parte.area, (), baixo)[3]
    sobe = max(_na_janela(plano, t, fonte, onde)[3] for t in _momentos(plano)) - ate
    if not 0 < sobe <= SAI_DO_MEIO * janela.altura:
        return None
    trajeto = [[t, x, round(y - sobe, 4)] for t, x, y in plano.trajeto] if plano.trajeto else None
    novo = replace(plano, y=round(plano.y - sobe - 5e-5, 4), trajeto=trajeto)
    if min(_na_janela(novo, t, fonte, onde)[1] for t in _momentos(novo)) < parte.area[1] or corta_tarja(novo, tarjas, fonte):
        return None
    livre = _queixo_ate(novo, onde, tela)
    vistos = [a for a in amostras.get(str(painel.get("pessoa", "")), []) if plano.inicio <= a.tempo < plano.fim]
    queixos = sorted((a.y + a.altura / 2 - _na_janela(novo, a.tempo, fonte, onde)[1]) / janela.altura for a in vistos)
    return novo if queixos and queixos[int((1 - FORA_DO_LUGAR) * (len(queixos) - 1))] <= livre else None


def manter_a_tarja(
    antes: list[Plano], depois: list[Plano], tarjas_em: Callable[[float, float], list[Area]], amostras: dict[str, list[Amostra]],
    fonte: Fonte, topo_da_legenda: int,
) -> list[Plano]:
    """`depois`: os planos com o zoom que aproxima e afasta. O pedaço que passou a cortar uma tarja que antes aparecia
    inteira sobe até ela sair ou, se não dá, volta a ser como era."""
    tela = _Tela(fonte, topo_da_legenda)
    prontos: list[Plano] = []
    for plano in depois:
        tarjas = tarjas_em(plano.inicio, plano.fim)
        pai = next((p for p in antes if p.inicio <= (plano.inicio + plano.fim) / 2 < p.fim), None) if tarjas else None
        if pai is not None and disposicao(pai) in UM_QUADRO:
            alto, baixo = _tarjas_da(parte_do_painel(pai.divisao[0], fonte).area, tarjas)
            # Se o plano de antes já cortava outro texto, voltar a ele não conserta nada.
            tarjas = [] if corta_tarja(replace(pai, inicio=plano.inicio, fim=plano.fim), tarjas, fonte) else [*alto, *baixo]
        if pai is not None and tarjas and disposicao(pai) in UM_QUADRO:
            a_vista = any(_sobra(t, _na_janela(pai, (plano.inicio + plano.fim) / 2, fonte, painel_de_um(pai, fonte.tela))) for t in tarjas)
            subido = _subir(plano, tarjas, amostras, tela) if corta_tarja(plano, tarjas, fonte) else None
            if subido is not None:
                plano = subido
            elif corta_tarja(plano, tarjas, fonte) or a_vista and plano.divisao[0].get("lento"):
                plano = replace(pai, inicio=plano.inicio, fim=plano.fim)
                if prontos and prontos[-1].fim == plano.inicio and replace(prontos[-1], fim=plano.fim) == replace(plano, inicio=prontos[-1].inicio):
                    prontos[-1] = replace(prontos[-1], fim=plano.fim)
                    continue
        prontos.append(plano)
    return prontos


def _sobra(tarja: Area, janela: Area) -> bool:
    return tarja[0] < janela[2] and tarja[2] > janela[0] and tarja[1] < janela[3] and tarja[3] > janela[1]


def _melhor(vez: Vez, tela: _Tela) -> Plano:
    """A disposição que esta vez de falar teria sozinha, sem olhar para o resto do corte."""
    de, ate = vez.plano.inicio, vez.plano.fim
    if vez.quem is not None and _com_a_tela(vez, tela):
        juntas = [vez.olhar.conteudo, *vez.olhar.quadrinhos.values()]  # sem os quadrinhos, a tarja lisa deles seria tirada
        area = (*(min(a[i] for a in juntas) for i in (0, 1)), *(max(a[i] for a in juntas) for i in (2, 3)))
        if tela.fonte.enche(INTEIRA):
            area = INTEIRA
        return plano_inteiro(de, ate, encher_a_tela(area, tela.fonte), vez.olhar.grafica)
    if vez.quem is not None and vez.olhar.conteudo is not None:
        com_slide = plano_de_conteudo(de, ate, vez.quem, vez.olhar, tela.fonte, vez.amostras.get(vez.quem.pessoa, []))
        if com_slide is not None:
            return com_slide
    if not vez.rostos or vez.olhar.grafica and not vez.olhar.quadrinhos:
        area = vez.olhar.area or (vez.olhar.util if vez.olhar.util != INTEIRA else None)
        if tela.fonte.tela.deitada and tela.fonte.enche(vez.olhar.util):
            area = vez.olhar.util  # a gravação deitada já tem a forma da tela: entra como foi feita
        area = encher_a_tela(area, tela.fonte) if area else None
        return plano_inteiro(de, ate, area, vez.olhar.grafica, vez.olhar.parada)
    if vez.olhar.parada:
        return _foto(vez, tela)
    if vez.quem is not None:
        return _um(vez, tela) or _na_faixa(vez, tela)
    dupla = vez.dois or (vez.rostos if len(vez.rostos) == 2 else [])
    if dupla and _cabem_juntos(dupla, vez, tela):
        return _todos(vez, tela)
    novo = plano_de_dois(de, ate, dupla, vez.olhar, tela.fonte, vez.amostras, tela.quem_mais_fala) if dupla else None
    return novo or _todos(vez, tela)


def _com_a_tela(vez: Vez, tela: _Tela) -> bool:
    """Quem fala está no quadrinho de uma gravação de tela, e o vídeo é deitado: o slide já aparece no maior tamanho."""
    return tela.fonte.tela.deitada and vez.olhar.conteudo is not None and vez.quem.pessoa in vez.olhar.quadrinhos


def _cabem_juntos(dois: list[Rosto], vez: Vez, tela: _Tela) -> bool:
    """Fora da tela em pé, os dois da mesma câmera ficam na mesma imagem, sem dividir a tela, quando cabem nela."""
    if tela.fonte.tela.em_pe or any(r.pessoa in vez.olhar.quadrinhos for r in dois):
        return False
    return disposicao(_todos(vez, tela)) == CHEIO


def _foto(vez: Vez, tela: _Tela) -> Plano:
    """Uma foto de gente no meio do vídeo: o retrato de uma pessoa enche a tela; com mais gente, ou com a pessoa pequena
    ao lado do que ela mostra, a foto aparece toda, porque ninguém nela está falando."""
    if len(vez.rostos) == 1:
        parte = parte_de(vez.olhar, vez.rostos[0].pessoa, tela.fonte)
        grande = parte.rosto(vez.rostos[0]).altura >= ROSTO_PEQUENO
        plano = _um(replace(vez, quem=vez.rostos[0]), tela) if grande else None
        if plano is not None:
            return replace(plano, divisao=[{**plano.divisao[0], "lento": True}])
    return plano_inteiro(vez.plano.inicio, vez.plano.fim, encher_a_tela(vez.olhar.util, tela.fonte), parada=True)


def _do_mesmo_jeito(vezes: list[Vez], planos: list[Plano], tela: _Tela) -> list[Plano]:
    """A mesma pessoa falando fica com a disposição que serve a quase todo o corte: a tela inteira ou, se em boa parte
    dele ela não dá, o 4:5. Sem isso, um rosto que passa um pouco do limite numa das cenas faria a tela pular de um jeito
    para outro sem a voz nem o assunto mudar."""
    tempos: dict[str, dict[str, float]] = {}
    soltos = (*UM_QUADRO, FAIXA, INTEIRO)
    for vez, plano in zip(vezes, planos):
        if vez.quem is not None and not vez.olhar.parada and disposicao(plano) in soltos and not _com_a_tela(vez, tela):
            dela = tempos.setdefault(vez.quem.pessoa, {"": 0.0, CHEIO: 0.0, MEDIO: 0.0})
            dela[""] += vez.duracao
            for nome in UM_QUADRO:
                dela[nome] += vez.duracao if disposicao(plano) == nome or _um(vez, tela, (nome,)) else 0.0
    alvos = {}
    for pessoa, dela in tempos.items():
        cheia = dela[CHEIO] >= QUASE_TODO * dela[""] or dela[CHEIO] >= dela[MEDIO] > 0
        alvos[pessoa] = CHEIO if cheia else MEDIO if dela[MEDIO] else ""
    prontos = []
    for vez, plano in zip(vezes, planos):
        alvo = alvos.get(vez.quem.pessoa, "") if vez.quem is not None and not vez.olhar.parada else ""
        if alvo and disposicao(plano) in soltos and disposicao(plano) != alvo and not _com_a_tela(vez, tela):
            plano = _um(vez, tela, (alvo,), BORDA_MAXIMA * FOLGA_DA_BORDA) or plano
        prontos.append(plano)
    return prontos


def _emprestar(vezes: list[Vez], planos: list[Plano]) -> list[Plano]:
    """Cena curtíssima sem rosto (uma fusão, um piscar da câmera) não troca de disposição: usa a da vizinha."""
    prontos = list(planos)
    for i, vez in enumerate(vezes):
        if vez.rostos or vez.olhar.grafica or vez.cena.fim - vez.cena.inicio >= CENA_CURTA:
            continue
        vizinha = next((prontos[j] for j in (i - 1, i + 1) if 0 <= j < len(prontos) and disposicao(prontos[j]) != INTEIRO
                        and vezes[j].olhar.util == vez.olhar.util), None)
        if vizinha is not None:
            prontos[i] = replace(vizinha, inicio=planos[i].inicio, fim=planos[i].fim, trajeto=None)
    return prontos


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
    return escolher([v for cena in cenas for v in vezes_da_cena(cena, planos, amostras, medir)], fonte, topo_da_legenda)


def _mesma_definicao(vezes: list[Vez]) -> list[Vez]:
    """A definição é da câmera, não da cena: numa cena curta a pessoa pode só ter se mexido. Vale a das melhores cenas em
    que ela aparece do mesmo tamanho, no mesmo lugar da imagem."""
    medidas: dict[tuple[str, Area], list[tuple[float, float]]] = {}
    for olhar, rostos in {id(v.olhar): (v.olhar, v.rostos) for v in vezes}.values():
        for r in rostos:
            if r.pessoa in olhar.bordas:
                medidas.setdefault((r.pessoa, _onde(olhar, r.pessoa)), []).append((r.altura, olhar.bordas[r.pessoa]))
    prontas = []
    for vez in vezes:
        bordas = dict(vez.olhar.bordas)
        for r in vez.rostos:
            iguais = sorted(b for altura, b in medidas.get((r.pessoa, _onde(vez.olhar, r.pessoa)), [])
                            if max(altura, r.altura) <= MESMO_TAMANHO * min(altura, r.altura))
            if iguais:
                bordas[r.pessoa] = min(bordas.get(r.pessoa, iguais[-1]), iguais[len(iguais) // 4])
        prontas.append(replace(vez, olhar=replace(vez.olhar, bordas=bordas)))
    return prontas


def _sem_piscar(vezes: list[Vez]) -> list[Vez]:
    """Um instante sem saber quem fala, colado na fala de alguém que também está na imagem, continua sendo dessa pessoa:
    mostrar todos por um segundo e voltar parece defeito."""
    prontas = list(vezes)
    for i, vez in enumerate(vezes):
        if vez.quem is not None or vez.dois or vez.duracao >= VEZ_CURTA:
            continue
        vizinhas = [prontas[j].quem.pessoa for j in (i - 1, i + 1) if 0 <= j < len(vezes) and prontas[j].quem is not None]
        quem = next((r for p in vizinhas for r in vez.rostos if r.pessoa == p), None)
        prontas[i] = replace(vez, quem=quem)
    return prontas


def _onde(olhar: Olhar, pessoa: str) -> Area:
    return tuple(round(v, 1) for v in olhar.quadrinhos.get(pessoa, olhar.util))


def escolher(vezes: list[Vez], fonte: Fonte, topo_da_legenda: int) -> list[Plano]:
    """A disposição de cada vez de falar, com o corte inteiro à vista."""
    vezes = _mesma_definicao(_sem_piscar(vezes))
    tempos: dict[str, float] = {}
    for vez in vezes:
        if vez.quem is not None:
            tempos[vez.quem.pessoa] = tempos.get(vez.quem.pessoa, 0.0) + vez.duracao
    tela = _Tela(fonte, topo_da_legenda, max(tempos, key=tempos.get, default=""))
    vezes = [_sem_tarja_cortada(vez, tela) for vez in vezes]
    escolhidos = _do_mesmo_jeito(vezes, [_melhor(vez, tela) for vez in vezes], tela)
    return _juntar_inteiros(_emprestar(vezes, escolhidos))


def vezes_da_cena(cena: Cena, planos: list[Plano], amostras: dict[str, list[Amostra]], medir: Medir) -> list[Vez]:
    da_cena = sorted((p for p in planos if cena.inicio <= (p.inicio + p.fim) / 2 < cena.fim), key=lambda p: p.inicio)
    if not da_cena:
        return []
    falando = [r for r in cena.rostos if any(_rosto_enquadrado(p, [r]) for p in da_cena)]
    rostos = principais(cena, falando)
    olhar = medir(cena, rostos or [r for r in cena.rostos if r.altura >= ROSTO_NO_QUADRINHO])
    if not rostos and olhar.quadrinhos:  # a câmera pequena no canto de uma gravação de tela
        rostos = [r for r in cena.rostos if r.pessoa in olhar.quadrinhos]
    elif not rostos and cena.rostos:
        olhar = medir(cena, [])
    if olhar.util != INTEIRA:  # um rosto na legenda queimada ou no logotipo que passa da imagem não conta
        rostos = [r for r in rostos if r.pessoa in olhar.quadrinhos or Parte(olhar.util, 1, 1).contem(r)]
    dentro = {p: [a for a in lista if cena.inicio <= a.tempo < cena.fim] for p, lista in amostras.items()}
    if len(rostos) < 2 or olhar.grafica and not olhar.quadrinhos:  # não há outra pessoa para mostrar: a voz não troca nada
        da_cena = [replace(da_cena[0], fim=da_cena[-1].fim)]
    vezes = []
    for plano in da_cena:
        dois = [r for p in plano.divisao or [] for r in rostos if r.pessoa == p.get("pessoa")]
        quem = rostos[0] if len(rostos) == 1 else _rosto_enquadrado(plano, rostos)
        vezes.append(Vez(plano, cena, rostos, quem, dois if len(dois) == 2 else [], olhar, dentro))
    return vezes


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
        centro = plano.x, preso(olhos_de(rosto) + (0.5 - OLHOS) * altura, altura)
        x, y, trajeto = seguir((LARGURA, ALTURA_DE_BAIXO), rosto, zoom, centro, fonte, vistos, plano.inicio, plano.fim)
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
        x = preso(plano.x, largura)
        cabe = all(abs(r.x - x) + r.largura / 2 <= largura / 2 for r in rostos)
        prontos.append(plano if cabe else plano_inteiro(plano.inicio, plano.fim, area_do_grupo(rostos)))
    return _juntar_inteiros(prontos)
