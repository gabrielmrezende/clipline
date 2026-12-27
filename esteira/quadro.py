"""Quadro cheio: qual disposição cada plano usa na tela 9:16 e onde fica o recorte (`[enquadramento] quadro = "cheio"`).

    cheio     uma pessoa ocupa a tela inteira
    medio     recorte 4:5 com as bordas de cima e de baixo dissolvidas no desfoque (fonte sem definição para o cheio)
    dupla     duas pessoas empilhadas, a de baixo um pouco mais alta
    conteudo  o slide ou a tela em cima e quem fala, tirado do quadrinho dele, embaixo
    inteiro   a imagem inteira, sem cortar ninguém nem o texto, sobre o desfoque (grupo, slide, tela, desenho)
    cartao    o corte todo é uma imagem parada (a capa de um programa em áudio): ela inteira, num cartão, com a onda da voz
    faixa     a de sempre: recorte de 1080x1036 sobre a cópia desfocada

Lógica pura, sem ffmpeg nem modelos: quem olha os quadros é o `nitidez.py`; quem escreve o filtro, o `quadro_filtros.py`.

No `enquadramento.json`, a disposição fica em `divisao`, no primeiro quadro: `{"quadro": "cheio", ...}`. Nas de um
quadro só, o recorte é o `x`, `y`, `zoom` e `trajeto` do próprio plano. Plano sem `divisao` é a faixa de sempre.

A disposição é escolhida pelo corte, não por cena: a mesma pessoa falando fica sempre do mesmo jeito, e a tela só muda
quando muda a voz ou o que está sendo mostrado. As tarjas lisas em volta da imagem saem antes de tudo (`moldura.py`).
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from esteira.acompanhar import Amostra, Janela, percurso_calmo
from esteira.enquadrar import Cena, Rosto, enquadrar_rosto
from esteira.moldura import INTEIRA, Area, Parte
from esteira.planos import ZOOM_MAXIMO_DA_FAIXA, Plano, centro_em

LARGURA, ALTURA = 1080, 1920
FAIXA, CHEIO, MEDIO, DUPLA, INTEIRO = "faixa", "cheio", "medio", "dupla", "inteiro"
CONTEUDO, CARTAO = "conteudo", "cartao"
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
FOLGA_DA_BORDA = 1.15  # quanto o limite cede para a pessoa ficar do mesmo jeito em todas as cenas do corte

ALTURA_MEDIO, TOPO_MEDIO = 1350, 190
TOPOS_DO_MEDIO = (TOPO_MEDIO, 130, 70)  # rosto baixo na imagem: o recorte sobe na tela até o queixo sair da legenda
QUEIXO_LIVRE = 0.95  # fração dos momentos em que o queixo fica acima da legenda
ALTURA_DE_CIMA = 884  # a emenda fica acima do meio: de 1440 para baixo o TikTok cobre a tela, e o rosto tem de caber antes
ALTURA_DE_BAIXO = ALTURA - ALTURA_DE_CIMA
OLHOS_DE_CIMA, OLHOS_DE_BAIXO = 0.43, 0.34
QUEIXO_DE_BAIXO = 0.53  # fração da metade de baixo: dali para a frente (y 1440) é a área que o TikTok cobre
ROSTO_NA_DUPLA = 0.32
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
EM_PE = 0.85  # largura / altura
QUASE_9X16 = (0.5, 0.63)  # largura / altura; o que falta para encher a tela se corta sem ninguém notar
OLHAR_EM_PE = 0.38  # centro do que se vê de um vídeo em pé quando ele divide a tela com uma imagem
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
    altura = ALTURA if disposicao(plano) == CHEIO else ALTURA_MEDIO
    janela = tamanho_do_recorte(plano.zoom, fonte, LARGURA, altura)
    return plano.x, plano.y, janela.largura, janela.altura


def emenda(plano: Plano) -> int | None:
    """A altura da emenda das duas pessoas empilhadas (a legenda vai em cima dela), ou None."""
    return {DUPLA: ALTURA_DE_CIMA, APOIO: ALTURA_DE_CIMA, CONTEUDO: ALTURA_DE_CIMA, DIVIDIDA: ALTURA // 2}.get(disposicao(plano))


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


def _alvo_do_zoom(altura_do_rosto: float) -> float:
    return min(max(ROSTO_ALVO / max(altura_do_rosto, 1e-9), ZOOM_MINIMO), ZOOM_MAXIMO)


def _folga(rosto: Rosto, janela: Janela) -> tuple[tuple[float, float], tuple[float, float]]:
    """Quanto o rosto anda dentro do recorte antes de o recorte ir atrás: o normal e o máximo, sem encostar na borda."""
    lado = max((janela.largura - rosto.largura) / 2 - 0.05 * janela.largura, 0.02 * janela.largura)
    return (min(lado, 0.13 * janela.largura), 0.08 * janela.altura), (min(lado, 0.24 * janela.largura), 0.14 * janela.altura)


def seguir(
    painel: tuple[int, int], rosto: Rosto, zoom: float, centro: tuple[float, float], fonte: Fonte,
    amostras: list[Amostra], inicio: float, fim: float,
) -> tuple[float, float, list[list[float]] | None]:
    janela = tamanho_do_recorte(zoom, fonte, *painel)
    return percurso_calmo(
        amostras, inicio, fim, janela, *_folga(rosto, janela), (preso(rosto.x, janela.largura), centro[1]),
        (0.0, centro[1] - rosto.y), preso,
    )


def caixa_do_rosto(rosto: Rosto) -> list[float]:
    return [round(v, 4) for v in (rosto.x, rosto.y, rosto.largura, rosto.altura)]


def parte_de(olhar: Olhar, pessoa: str, fonte: Fonte) -> Parte:
    """De onde sai o recorte de `pessoa`: o quadrinho dela, se houver; senão, a imagem sem as tarjas."""
    return Parte(olhar.quadrinhos.get(pessoa, olhar.util), fonte.largura, fonte.altura)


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
    so: tuple[str, ...] = UM_QUADRO, borda_maxima: float = BORDA_MAXIMA,
) -> Plano | None:
    """A pessoa na tela inteira ou, se a fonte não aguenta ou o rosto não cabe, no recorte 4:5. None: nenhum serve."""
    parte, borda = parte_de(olhar, rosto.pessoa, fonte), borda_de(olhar, rosto.pessoa)
    dentro, local = Fonte(*parte.tamanho), parte.rosto(rosto)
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


def plano_do_grupo(
    inicio: float, fim: float, rostos: list[Rosto], olhar: Olhar, fonte: Fonte, topo_da_legenda: int
) -> Plano:
    """Todos na tela. Quem está junto o bastante cabe no 4:5, bem maior; senão, a imagem na largura da tela."""
    parte = parte_de(olhar, "", fonte)
    dentro, locais = Fonte(*parte.tamanho), [parte.rosto(r) for r in rostos]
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
    mais_perto: float = 1.0,
) -> dict | None:
    altura, olhos = (ALTURA_DE_BAIXO, OLHOS_DE_BAIXO) if embaixo else (ALTURA_DE_CIMA, OLHOS_DE_CIMA)
    parte = parte_de(olhar, rosto.pessoa, fonte)
    dentro, local = Fonte(*parte.tamanho), parte.rosto(rosto)
    alvo = min(max(ROSTO_NA_DUPLA / local.altura, ZOOM_MINIMO) * mais_perto, ZOOM_NA_DUPLA)
    zoom = zoom_que_aguenta(alvo, 1.0, borda_de(olhar, rosto.pessoa), dentro, LARGURA, altura)
    if zoom is None:
        return None
    janela = tamanho_do_recorte(zoom, dentro, LARGURA, altura)
    if local.largura > ROSTO_LARGO * janela.largura:
        return None
    y = centro_vertical(local, janela.altura, olhos, QUEIXO_DE_BAIXO if embaixo else 0.88)
    x, y, trajeto = seguir((LARGURA, altura), local, zoom, (local.x, y), dentro, parte.amostras(amostras), inicio, fim)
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
    maior. None: a fonte não aguenta, ou as duas estão tão perto que cada metade mostraria também um pedaço da outra."""
    cima, baixo = sorted(dois, key=lambda r: (r.pessoa == embaixo, r.x))
    for mais_perto in MAIS_PERTO_NA_DUPLA:
        paineis = [
            _painel_da_dupla(r, de_baixo, inicio, fim, olhar, fonte, amostras.get(r.pessoa, []), mais_perto)
            for r, de_baixo in ((cima, False), (baixo, True))
        ]
        if None in paineis:
            return None
        sozinhos = all(
            abs(outro.x - painel["x"]) - outro.largura / 2
            >= tamanho_do_recorte(painel["zoom"], fonte, LARGURA, altura).largura / 2 or _fora_na_vertical(outro, painel, fonte, altura)
            for painel, altura, outro in ((paineis[0], ALTURA_DE_CIMA, baixo), (paineis[1], ALTURA_DE_BAIXO, cima))
        )
        if sozinhos:
            return Plano(inicio, fim, round((cima.x + baixo.x) / 2, 4), 0.5, 1.0, None, paineis)
    return None


def _fora_na_vertical(outro: Rosto, painel: dict, fonte: Fonte, altura: int) -> bool:
    """Numa chamada, a outra pessoa pode estar no quadrinho de cima ou de baixo, na mesma coluna."""
    metade = tamanho_do_recorte(painel["zoom"], fonte, LARGURA, altura).altura / 2
    return abs(outro.y - painel["y"]) - outro.altura / 2 >= metade


def plano_de_conteudo(
    inicio: float, fim: float, rosto: Rosto, olhar: Olhar, fonte: Fonte, amostras: list[Amostra]
) -> Plano | None:
    """O slide em cima e quem fala embaixo, enchendo a metade dele. O quadrinho de uma gravação de tela é pequeno, e
    ampliado perde definição: ainda assim vale mais que um selo no canto, porque o texto fica com a metade de cima."""
    if olhar.conteudo is None or rosto.pessoa not in olhar.quadrinhos:
        return None
    sem_limite = replace(olhar, bordas={rosto.pessoa: 0.01})
    pessoa = _painel_da_dupla(rosto, True, inicio, fim, sem_limite, fonte, amostras)
    if pessoa is None:
        return None
    pessoa.pop("quadro")
    cima = {"quadro": CONTEUDO, "area": [round(v, 4) for v in olhar.conteudo], "lento": True}
    return Plano(inicio, fim, round(rosto.x, 4), 0.5, 1.0, None, [cima, pessoa])


def plano_de_apoio(plano: Plano, fonte: Fonte) -> Plano:
    """O mesmo plano na parte de baixo da tela (1080x1036, o tamanho da faixa), para a imagem ocupar a de cima."""
    nome, rostos = disposicao(plano), rostos_do_plano(plano)
    if nome == FAIXA:
        return replace(plano, divisao=[{"quadro": APOIO}])
    if nome == INTEIRO and fonte.em_pe:
        return replace(plano, x=0.5, y=OLHAR_EM_PE, zoom=1.0, trajeto=None, divisao=[{"quadro": APOIO}])
    if nome in UM_QUADRO and rostos:
        return _apoio_de_um(plano, rostos[0], fonte)
    if nome == CONTEUDO or nome == DUPLA and "parte" in plano.divisao[1]:
        # numa chamada, a metade de baixo já é o quadrinho de quem fala, sem o vizinho: fica onde está
        baixo = pessoa_do_conteudo(plano)
        return replace(baixo, divisao=[{**plano.divisao[1], "quadro": APOIO}])
    area = area_do_grupo(rostos) if rostos else area_do_plano(plano)
    painel = {"quadro": APOIO, "area": list(area)}
    if (plano.divisao or [{}])[0].get("fundo"):
        painel["fundo"] = plano.divisao[0]["fundo"]
    return replace(plano, trajeto=None, divisao=[painel])


def _apoio_de_um(plano: Plano, rosto: Rosto, fonte: Fonte) -> Plano:
    """A pessoa do quadro cheio ou do 4:5, sem ampliar mais do que ele já ampliava, e seguida do mesmo jeito."""
    parte, local = recorte_local(plano, fonte)
    dentro, rosto = Fonte(*parte.tamanho), parte.rosto(rosto)
    de_antes = ampliacao(local.zoom, dentro, LARGURA, ALTURA if disposicao(plano) == CHEIO else ALTURA_MEDIO)
    alvo = min(max(ROSTO_NA_DUPLA / rosto.altura, ZOOM_MINIMO), ZOOM_NA_DUPLA)
    zoom = max(1.0, min(alvo, de_antes / ampliacao(1.0, dentro, LARGURA, ALTURA_DE_BAIXO)))
    janela = tamanho_do_recorte(zoom, dentro, LARGURA, ALTURA_DE_BAIXO)
    y = centro_vertical(rosto, janela.altura, OLHOS_DE_BAIXO, QUEIXO_DE_BAIXO)

    def centro(px: float, py: float) -> tuple[float, float]:
        return preso(px, janela.largura), preso(y + py - local.y, janela.altura)

    trajeto = [[t, *centro(px, py)] for t, px, py in local.trajeto] if local.trajeto else None
    x, y0 = centro(local.x, local.y)
    novo = replace(plano, x=x, y=y0, zoom=zoom, trajeto=trajeto, divisao=[{**plano.divisao[0], "quadro": APOIO}])
    return parte.plano_de_volta(novo, janela.altura)


def recorte_local(plano: Plano, fonte: Fonte) -> tuple[Parte, Plano]:
    """(de onde sai o recorte de um plano cheio ou 4:5, o plano nas medidas dessa parte)."""
    parte = parte_do_painel(plano.divisao[0], fonte)
    altura = ALTURA if disposicao(plano) == CHEIO else ALTURA_MEDIO
    return parte, parte.plano_para_dentro(plano, tamanho_do_recorte(plano.zoom, fonte, LARGURA, altura).altura)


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
    """Uma imagem quase 9:16 perde a sobra e ocupa a tela toda, sem um fio de fundo em volta."""
    proporcao, tela = proporcao_da_area(area, fonte), LARGURA / ALTURA
    if not QUASE_9X16[0] <= proporcao <= QUASE_9X16[1]:
        return area
    x0, y0, x1, y1 = area
    if proporcao > tela:
        sobra = (x1 - x0) * (1 - tela / proporcao) / 2
        return x0 + sobra, y0, x1 - sobra, y1
    sobra = (y1 - y0) * (1 - proporcao / tela) / 2
    return x0, y0 + sobra, x1, y1 - sobra


def caber(area: tuple[float, float, float, float], fonte: Fonte, topo: int, base: int) -> tuple[int, int, int, int]:
    """Onde a `area` da fonte entra na tela, entre `topo` e `base`: largura, altura, x e y (pares), sem deformar."""
    proporcao = proporcao_da_area(area, fonte)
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


def plano_em_pe(inicio: float, fim: float, parada: bool = False) -> Plano:
    return plano_inteiro(inicio, fim, INTEIRA, parada=parada)


def plano_com_titulo(inicio: float, fim: float, titulo: str) -> Plano:
    """Um programa em áudio sem capa: o fundo de `fonte.py` e, no meio dele, o título do corte, escrito na montagem."""
    plano = plano_em_pe(inicio, fim)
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
    if parte.area != INTEIRA:  # sem as tarjas, o quadro é outro: a faixa é calculada de novo dentro dele
        local = enquadrar_rosto(parte.rosto(rosto))
        dentro = Fonte(*parte.tamanho)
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
    return plano_do_grupo(vez.plano.inicio, vez.plano.fim, vistos, vez.olhar, tela.fonte, tela.topo_da_legenda)


def _um(vez: Vez, tela: _Tela, so: tuple[str, ...] = UM_QUADRO, borda: float = BORDA_MAXIMA) -> Plano | None:
    vistos = vez.amostras.get(vez.quem.pessoa, [])
    return plano_de_um(
        vez.plano.inicio, vez.plano.fim, vez.quem, vez.olhar, tela.fonte, vistos, tela.topo_da_legenda, so, borda)


def _melhor(vez: Vez, tela: _Tela) -> Plano:
    """A disposição que esta vez de falar teria sozinha, sem olhar para o resto do corte."""
    de, ate = vez.plano.inicio, vez.plano.fim
    if vez.quem is not None and vez.olhar.conteudo is not None:
        com_slide = plano_de_conteudo(de, ate, vez.quem, vez.olhar, tela.fonte, vez.amostras.get(vez.quem.pessoa, []))
        if com_slide is not None:
            return com_slide
    if not vez.rostos or vez.olhar.grafica and not vez.olhar.quadrinhos:
        area = vez.olhar.area or (vez.olhar.util if vez.olhar.util != INTEIRA else None)
        area = encher_a_tela(area, tela.fonte) if area else None
        return plano_inteiro(de, ate, area, vez.olhar.grafica, vez.olhar.parada)
    if vez.olhar.parada:
        return _foto(vez, tela)
    if vez.quem is not None:
        return _um(vez, tela) or _na_faixa(vez, tela)
    dupla = vez.dois or (vez.rostos if len(vez.rostos) == 2 else [])
    novo = plano_de_dois(de, ate, dupla, vez.olhar, tela.fonte, vez.amostras, tela.quem_mais_fala) if dupla else None
    return novo or _todos(vez, tela)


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
        if vez.quem is not None and not vez.olhar.parada and disposicao(plano) in soltos:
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
        if alvo and disposicao(plano) in soltos and disposicao(plano) != alvo:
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
