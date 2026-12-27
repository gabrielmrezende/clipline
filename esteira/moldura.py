"""Onde, no quadro do episódio, está a imagem de verdade: sem as tarjas lisas em volta e, numa chamada dividida ou gravação
de tela, só o quadrinho de cada pessoa.

O enquadramento trabalha dentro dessa parte como se ela fosse o vídeo inteiro (`Parte`), e no fim devolve as medidas para
o quadro original. Lógica pura em cima de imagens já abertas (numpy, RGB): quem abre os quadros é o `nitidez.py`.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from esteira.acompanhar import Amostra
from esteira.enquadrar import Rosto
from esteira.planos import Plano

Area = tuple[float, float, float, float]  # x0, y0, x1, y1 em frações do quadro
INTEIRA: Area = (0.0, 0.0, 1.0, 1.0)

LARGURA_DE_OLHAR = 640
MESMA_COR = 10  # níveis de diferença: a tarja é uma cor só, mesmo depois de comprimida
LISA = 0.8  # fração da linha ou coluna com a cor da tarja; o resto pode ser uma legenda ou um logotipo por cima dela
TARJA_MINIMA = 0.02  # do lado do quadro
SOBRA_MINIMA = 0.2  # a imagem de verdade não é mais estreita que isso
DEGRAU = 16  # níveis entre a tarja e a imagem
BORDA_RETA = 0.5  # fração da borda em que a imagem começa de uma vez; parede escura ou fundo de estúdio não tem isso
SIMETRICA = 0.02  # tarjas do mesmo tamanho dos dois lados: basta uma ter a borda reta
CONTORNO = 0.004  # some da borda da imagem, onde a compressão mistura as duas cores

LINHA_RETA = 0.9  # fração dos lados do quadrinho em que a divisa aparece. Entre dois vídeos ela vai de ponta a ponta
LADO_FRACO = 0.5  # um lado sozinho pode ter menos: uma blusa preta encostada no fundo preto
FUNDO_LISO = 0.05  # fração da faixa entre duas divisas que tem algum detalhe
DETALHE = 6
FORCA_DA_LINHA = 12
MOLDURA = 0.22  # do lado do quadrinho: quanto a moldura desenhada em volta dele pode ocupar
DENTRO_DA_LINHA = 2  # px para dentro da divisa
QUADRINHO_MINIMO = 0.1  # do quadro
PROPORCOES_DO_QUADRINHO = (0.5, 2.0)  # largura / altura
CONTEUDO_MINIMO = 0.4  # do lado do quadro: menos que isso ao lado do quadrinho não é o slide
ROSTO_PARADO = 0.05  # fração da área do rosto que muda
SLIDE_PARADO = 0.05  # fração do slide que muda entre dois quadros: o cursor, um item novo


@dataclass(frozen=True)
class Parte:
    """Um pedaço do quadro tratado como se fosse o vídeo inteiro. `largura` e `altura`: do quadro original, em pixels."""

    area: Area
    largura: int
    altura: int

    @property
    def tamanho(self) -> tuple[int, int]:
        x0, y0, x1, y1 = self.area
        return max(2, round((x1 - x0) * self.largura)), max(2, round((y1 - y0) * self.altura))

    def _x(self, x: float) -> float:
        return (x - self.area[0]) / (self.area[2] - self.area[0])

    def _y(self, y: float) -> float:
        return (y - self.area[1]) / (self.area[3] - self.area[1])

    def rosto(self, r: Rosto) -> Rosto:
        x0, y0, x1, y1 = self.area
        return Rosto(r.pessoa, self._x(r.x), self._y(r.y), r.largura / (x1 - x0), r.altura / (y1 - y0))

    def amostras(self, lista: list[Amostra]) -> list[Amostra]:
        y0, y1 = self.area[1], self.area[3]
        return [Amostra(a.tempo, self._x(a.x), self._y(a.y), a.altura / (y1 - y0)) for a in lista]

    def contem(self, r: Rosto) -> bool:
        x0, y0, x1, y1 = self.area
        return x0 <= r.x <= x1 and y0 <= r.y <= y1

    def _ponto(self, x: float, y: float) -> tuple[float, float]:
        x0, y0, x1, y1 = self.area
        return round(x0 + x * (x1 - x0), 5), round(y0 + y * (y1 - y0), 5)

    def _zoom(self, altura_do_recorte: float) -> float:
        return round(1 / max(altura_do_recorte * (self.area[3] - self.area[1]), 1e-6), 4)

    def de_volta(self, medidas: dict, altura_do_recorte: float) -> dict:
        """`x`, `y`, `zoom` e `trajeto` de um recorte feito aqui dentro, nas medidas do quadro original."""
        if self.area == INTEIRA:
            return medidas
        prontas = dict(medidas)
        prontas["x"], prontas["y"] = (round(v, 4) for v in self._ponto(medidas["x"], medidas["y"]))
        prontas["zoom"] = self._zoom(altura_do_recorte)
        if medidas.get("trajeto"):
            prontas["trajeto"] = [[t, *(round(v, 4) for v in self._ponto(x, y))] for t, x, y in medidas["trajeto"]]
        return prontas

    def area_de_volta(self, area: Area) -> Area:
        (x0, y0), (x1, y1) = self._ponto(area[0], area[1]), self._ponto(area[2], area[3])
        return round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)

    def plano_para_dentro(self, plano: Plano, altura_do_recorte: float) -> Plano:
        """O contrário de `plano_de_volta`: um plano do quadro original, nas medidas daqui. `altura_do_recorte`: a que
        ele tem no quadro original."""
        if self.area == INTEIRA:
            return plano
        trajeto = [[t, self._x(x), self._y(y)] for t, x, y in plano.trajeto] if plano.trajeto else None
        zoom = (self.area[3] - self.area[1]) / altura_do_recorte
        return replace(plano, x=self._x(plano.x), y=self._y(plano.y), zoom=zoom, trajeto=trajeto)

    def plano_de_volta(self, plano: Plano, altura_do_recorte: float) -> Plano:
        medidas = {"x": plano.x, "y": plano.y, "zoom": plano.zoom, "trajeto": plano.trajeto}
        return replace(plano, **self.de_volta(medidas, altura_do_recorte))


def reduzir(imagem):
    """A imagem (PIL) na largura de olhar, como numpy RGB."""
    import numpy as np

    if imagem.width > LARGURA_DE_OLHAR:
        imagem = imagem.resize((LARGURA_DE_OLHAR, max(2, round(imagem.height * LARGURA_DE_OLHAR / imagem.width))))
    return np.asarray(imagem.convert("RGB")).astype(np.int16)


# --- tarjas -----------------------------------------------------------------------------------------------------------


def _tarja(quadro) -> tuple[int, float]:
    """(quantas colunas a tarja da esquerda ocupa, quanto da borda dela é reta). Os outros lados chegam aqui virados."""
    import numpy as np

    largura = quadro.shape[1]
    cor = np.median(quadro[:, :max(2, largura // 100)].reshape(-1, 3), axis=0)
    diferenca = np.abs(quadro - cor).max(axis=2)
    lisas = (diferenca <= MESMA_COR).mean(axis=0) >= LISA
    fim = int(np.argmin(lisas)) if not lisas.all() else largura
    if fim in (0, largura):
        return (0 if fim == 0 else largura), 0.0
    dentro = diferenca[:, fim:fim + max(3, largura // 100)].max(axis=1)
    return fim, float((dentro >= DEGRAU).mean())


def _dois_lados(quadros: list) -> tuple[float, float]:
    """As tarjas da esquerda e da direita, em fração da largura. A menor de todos os quadros: tarja não muda de tamanho no
    meio da cena, e uma parte escura de verdade aparece em algum deles."""
    largura = quadros[0].shape[1]
    medidas = [[_tarja(q), _tarja(q[:, ::-1])] for q in quadros]
    tarjas = [min(m[lado][0] for m in medidas) / largura for lado in (0, 1)]
    retas = [sorted(m[lado][1] for m in medidas)[len(medidas) // 2] >= BORDA_RETA for lado in (0, 1)]
    iguais = abs(tarjas[0] - tarjas[1]) <= SIMETRICA and any(retas)
    prontas = [t if t >= TARJA_MINIMA and (reta or iguais) else 0.0 for t, reta in zip(tarjas, retas)]
    return (prontas[0], prontas[1]) if sum(prontas) <= 1 - SOBRA_MINIMA else (0.0, 0.0)


def area_util(quadros: list) -> Area:
    """A parte do quadro sem as tarjas lisas dos lados, de cima e de baixo. Sem tarja, o quadro inteiro."""
    if not quadros:
        return INTEIRA
    esquerda, direita = _dois_lados(quadros)
    largura = quadros[0].shape[1]
    # as de cima e as de baixo são procuradas já sem as laterais, que esconderiam a borda reta delas
    miolo = [q[:, int(esquerda * largura):largura - int(direita * largura)].transpose(1, 0, 2) for q in quadros]
    cima, baixo = _dois_lados(miolo)
    lados = (esquerda, cima, 1 - direita, 1 - baixo)
    if lados == INTEIRA:
        return INTEIRA
    return tuple(round(v + sinal * CONTORNO if v not in (0.0, 1.0) else v, 4) for v, sinal in zip(lados, (1, 1, -1, -1)))


# --- o quadrinho de cada pessoa ---------------------------------------------------------------------------------------


def _bordas_firmes(quadros: list):
    """(verticais, horizontais): onde a cor muda de uma vez, no mesmo lugar em todos os quadros. A emenda entre dois
    vídeos não se mexe; quase tudo o que há dentro deles, sim."""
    import numpy as np

    firmes = [None, None]
    for quadro in quadros:
        for eixo in (1, 0):
            salto = np.zeros(quadro.shape[:2], dtype=bool)
            forte = np.abs(np.diff(quadro, axis=eixo)).max(axis=2) >= FORCA_DA_LINHA
            if eixo == 1:
                salto[:, 1:] = forte
                salto[:, :-1] |= forte
            else:
                salto[1:] = forte
                salto[:-1] |= forte
            anterior = firmes[1 - eixo]
            firmes[1 - eixo] = salto if anterior is None else anterior & salto
    return firmes[0], firmes[1]


def _retas(borda, de: int, ate: int, menor: float, maior: float, minimo: float) -> tuple[list[int], list[int]]:
    """As bordas entre as linhas `de` e `ate`: as que ficam antes de `menor` e as que ficam depois de `maior`. De colunas
    vizinhas vale só uma: das mais firmes, a de dentro, a mais perto do rosto."""
    import numpy as np

    forca = borda[de:ate].mean(axis=0).round(2)
    colunas = np.flatnonzero(forca >= minimo)
    antes, depois = colunas[colunas <= menor], colunas[colunas >= maior]
    grupos = [[g for g in np.split(lado, np.flatnonzero(np.diff(lado) > 1) + 1) if len(g)] for lado in (antes, depois)]
    return [int(g[forca[g] == forca[g].max()][-1]) for g in grupos[0]], [int(g[forca[g].argmax()]) for g in grupos[1]]


def _forca_dos_lados(borda, colunas: list[int], linhas: list[tuple[int, int]], fim: int):
    """[coluna][(de, ate)] -> fração da coluna que é borda; NaN na margem da imagem, que não precisa de borda."""
    import numpy as np

    soma = np.vstack([np.zeros(borda.shape[1]), np.cumsum(borda, axis=0)])
    de, ate = np.array([a for a, _ in linhas]), np.array([b for _, b in linhas])
    tudo = [np.full(len(linhas), np.nan) if x in (0, fim) else (soma[ate, x] - soma[de, x]) / (ate - de)
            for x in colunas]
    return np.array(tudo)


def _retangulos(em_pe, deitada, rosto: Rosto, outros: Sequence[Rosto], minimo: float) -> list[tuple[int, int, int, int]]:
    """Os retângulos com o rosto, e sem o rosto de mais ninguém, em que cada lado tem ao menos `minimo` de borda."""
    import numpy as np

    altura, largura = em_pe.shape
    x0, x1 = (rosto.x - rosto.largura / 2) * largura, (rosto.x + rosto.largura / 2) * largura
    y0, y1 = (rosto.y - rosto.altura / 2) * altura, (rosto.y + rosto.altura / 2) * altura
    esquerdas, direitas = _retas(em_pe, max(0, int(y0)), min(altura, int(y1) + 1), x0, x1, minimo)
    cimas, baixos = _retas(deitada.T, max(0, int(x0)), min(largura, int(x1) + 1), y0, y1, minimo)
    esquerdas, direitas = sorted({0, *esquerdas}), sorted({largura, *direitas})
    cimas, baixos = sorted({0, *cimas}), sorted({altura, *baixos})
    colunas = [(a, b) for a in esquerdas for b in direitas]
    linhas = [(a, b) for a in cimas for b in baixos]
    pela_esquerda = _forca_dos_lados(em_pe, esquerdas, linhas, largura)
    pela_direita = _forca_dos_lados(em_pe, direitas, linhas, largura)
    por_cima = _forca_dos_lados(deitada.T, cimas, colunas, altura)
    por_baixo = _forca_dos_lados(deitada.T, baixos, colunas, altura)
    achados = []
    for c, (esquerda, direita) in enumerate(colunas):
        for n, (cima, baixo) in enumerate(linhas):
            w, h = direita - esquerda, baixo - cima
            if min(w / largura, h / altura) < QUADRINHO_MINIMO or w * h == largura * altura:
                continue
            if not PROPORCOES_DO_QUADRINHO[0] <= w / h <= PROPORCOES_DO_QUADRINHO[1]:
                continue
            if any(esquerda < o.x * largura < direita and cima < o.y * altura < baixo for o in outros):
                continue
            lados = [pela_esquerda[esquerdas.index(esquerda), n], pela_direita[direitas.index(direita), n],
                     por_cima[cimas.index(cima), c], por_baixo[baixos.index(baixo), c]]
            if np.nanmin(lados) >= minimo and np.nanmean(lados) >= LINHA_RETA:
                achados.append((esquerda, cima, direita, baixo))
    return achados


def quadrinho(quadros: list, rosto: Rosto, outros: Sequence[Rosto] = ()) -> Area | None:
    """O retângulo de `rosto` numa imagem feita de vários vídeos (chamada, câmera no canto da tela). None: não há.

    É o maior retângulo com o rosto, sem o rosto de mais ninguém, em que cada lado é uma borda reta de ponta a ponta ou a
    margem da imagem. O fundo liso e a moldura desenhada em volta do vídeo ficam de fora."""
    if len(quadros) < 2:
        return None
    altura, largura = quadros[0].shape[:2]
    em_pe, deitada = _bordas_firmes(quadros)
    achados = (_retangulos(em_pe, deitada, rosto, outros, LINHA_RETA)
               or _retangulos(em_pe, deitada, rosto, outros, LADO_FRACO))
    if not achados:
        return None
    x0, y0, x1, y1 = _sem_moldura(achados, quadros[0])
    folga = DENTRO_DA_LINHA
    return (round((x0 + folga * (x0 > 0)) / largura, 4), round((y0 + folga * (y0 > 0)) / altura, 4),
            round((x1 - folga * (x1 < largura)) / largura, 4), round((y1 - folga * (y1 < altura)) / altura, 4))


def _lisa(faixa) -> bool:
    import numpy as np

    saltos = [np.abs(np.diff(faixa, axis=eixo)).max(axis=2) for eixo in (0, 1) if faixa.shape[eixo] > 1]
    return all(float((s >= DETALHE).mean()) <= FUNDO_LISO for s in saltos)


def _sem_moldura(achados: list[tuple[int, int, int, int]], quadro) -> tuple[int, int, int, int]:
    """O maior dos retângulos, ou um dentro dele: se o que sobra de um lado é um fundo liso, ou se os quatro lados entram só
    um pouco, que é a moldura desenhada."""
    def sobra_lisa(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
        lados = [i for i in range(4) if a[i] != b[i]]
        if len(lados) != 1 or tamanho(b) >= tamanho(a):
            return False
        faixa = [(a[0], a[1], b[0], a[3]), (a[0], a[1], a[2], b[1]),
                 (b[2], a[1], a[2], a[3]), (a[0], b[3], a[2], a[3])][lados[0]]
        borda = 3  # a transição entre a divisa e o fundo não é detalhe
        x0, y0, x1, y1 = (v + borda * s for v, s in zip(faixa, (1, 1, -1, -1)))
        return x1 - x0 < 2 or y1 - y0 < 2 or _lisa(quadro[y0:y1, x0:x1])

    def tamanho(a: tuple[int, int, int, int]) -> int:
        return (a[2] - a[0]) * (a[3] - a[1])

    fora, moldura = max(achados, key=tamanho), False
    while True:
        w, h = (fora[2] - fora[0]) * MOLDURA, (fora[3] - fora[1]) * MOLDURA
        entram = {a: (a[0] - fora[0], a[1] - fora[1], fora[2] - a[2], fora[3] - a[3]) for a in achados if a != fora}
        pouco = {a: e for a, e in entram.items() if min(e) >= 0 and max(e[0], e[2]) <= w and max(e[1], e[3]) <= h}
        # achada a moldura, a plaquinha com o nome da pessoa, que fica de um lado só, sai junto
        dentro = list(pouco) if moldura else [a for a, e in pouco.items() if min(e) > 0]
        moldura = moldura or bool(dentro)
        dentro = dentro or [a for a in achados if sobra_lisa(fora, a)]
        if not dentro:
            return fora
        fora = max(dentro, key=tamanho)


def separar_quadrinhos(quadros: list, rostos: list[Rosto], util: Area) -> tuple[dict[str, Area], Area | None]:
    """({pessoa: quadrinho dela}, onde está o slide ou a tela). Vazio e None: é uma câmera só.

    Uma linha reta sozinha pode ser um batente ou um painel do estúdio. Só vale o quadrinho cercado nos dois sentidos,
    o que tem outra pessoa no quadrinho vizinho ou o que está ao lado de uma imagem que não muda."""
    achados = {}
    # numa imagem com tarjas, uma blusa preta some na tarja preta: aí a divisa que falta é a borda da parte útil
    for parte in dict.fromkeys((Parte(INTEIRA, 1, 1), Parte(util, 1, 1))):
        cortados = [_pedaco(q, parte.area) for q in quadros]
        dentro = [r for r in rostos if parte.contem(r)]
        for r in dentro:
            if r.pessoa in achados:
                continue
            area = quadrinho(cortados, parte.rosto(r), [parte.rosto(o) for o in dentro if o is not r])
            if area is not None:
                achados[r.pessoa] = parte.area_de_volta(area)
    if not achados:
        return {}, None
    areas = list(achados.values())
    altura, largura = quadros[0].shape[:2]
    fio_x, fio_y = 2 * DENTRO_DA_LINHA / largura, 2 * DENTRO_DA_LINHA / altura  # o quadrinho entrou esse tanto na câmera
    ao_lado = _maior_sobra([(a[0] - fio_x, a[1] - fio_y, a[2] + fio_x, a[3] + fio_y) for a in areas], util)
    conteudo = _sem_tarjas_em(quadros, ao_lado) if ao_lado is not None else None
    fora = [r for r in rostos if r.pessoa not in achados]
    if conteudo is not None and any(Parte(conteudo, 1, 1).contem(r) for r in fora):
        conteudo = None  # é outra pessoa, não um slide
    cercados = {p: a for p, a in achados.items() if (a[0] > 0 or a[2] < 1) and (a[1] > 0 or a[3] < 1)}
    separados = len(achados) > 1 and all(_disjuntas(a, b) for i, a in enumerate(areas) for b in areas[i + 1:])
    parado = conteudo is not None and parte_que_muda([_pedaco(q, conteudo) for q in quadros]) <= SLIDE_PARADO
    if separados or parado:
        return achados, conteudo
    return (cercados, conteudo) if cercados and conteudo is not None else ({}, None)


def _disjuntas(a: Area, b: Area) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) <= 0.01 or min(a[3], b[3]) - max(a[1], b[1]) <= 0.01


def _pedaco(quadro, area: Area):
    altura, largura = quadro.shape[:2]
    return quadro[int(area[1] * altura):int(area[3] * altura), int(area[0] * largura):int(area[2] * largura)]


def _sem_tarjas_em(quadros: list, area: Area) -> Area:
    return Parte(area, 1, 1).area_de_volta(area_util([_pedaco(q, area) for q in quadros]))


def _maior_sobra(areas: list[Area], util: Area) -> Area | None:
    """O maior retângulo de `util` ao lado, em cima ou embaixo de todos os quadrinhos."""
    x0, y0 = min(a[0] for a in areas), min(a[1] for a in areas)
    x1, y1 = max(a[2] for a in areas), max(a[3] for a in areas)
    ux0, uy0, ux1, uy1 = util
    lados = [(ux0, uy0, x0, uy1), (x1, uy0, ux1, uy1), (ux0, uy0, ux1, y0), (ux0, y1, ux1, uy1)]
    lado = max(lados, key=lambda a: max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1]))
    largura, altura = lado[2] - lado[0], lado[3] - lado[1]
    return lado if min(largura, altura) >= CONTEUDO_MINIMO else None


# --- imagem parada ----------------------------------------------------------------------------------------------------

MUDOU = 14  # níveis
PARADA = 0.12  # fração da imagem que muda entre dois quadros quaisquer: uma onda de áudio, umas formas flutuando


def rostos_parados(quadros: list, rostos: Sequence[Rosto]) -> bool:
    """É uma foto: nem os rostos mudam de um momento para o outro. Medido em 38 cenas: numa foto não muda nada; em gente
    de verdade, mesmo quieta e pequena no quadro, muda mais de um quarto."""
    if len(quadros) < 2 or not rostos:
        return False
    areas = [(max(0.0, r.x - 0.7 * r.largura), max(0.0, r.y - 0.7 * r.altura),
              min(1.0, r.x + 0.7 * r.largura), min(1.0, r.y + 0.6 * r.altura)) for r in rostos]
    return all(parte_que_muda([_pedaco(q, area) for q in quadros]) <= ROSTO_PARADO for area in areas)


def parte_que_muda(quadros: list) -> float:
    """A maior fração da imagem que mudou entre um quadro e o seguinte."""
    import numpy as np

    pares = zip(quadros, quadros[1:])
    return max((float((np.abs(a - b).max(axis=2) > MUDOU).mean()) for a, b in pares), default=0.0)
