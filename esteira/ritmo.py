"""O ritmo da imagem quando a câmera da fonte fica parada: aproxima no fim de uma frase, afasta na seguinte e, no vídeo que
já nasceu em pé, alterna entre o quadro inteiro e quem fala.

Um plano só, do começo ao fim, cansa; um que muda o tempo todo, também. A troca é seca, cai numa pausa da fala e nunca vem
antes de ENTRE_TROCAS segundos. Lógica pura: quem mede a imagem é o `nitidez.py`.
"""

from collections.abc import Callable, Sequence
from dataclasses import replace

from esteira.acompanhar import Amostra
from esteira.enquadrar import Cena, Rosto
from esteira.modelos import Palavra
from esteira.moldura import Parte
from esteira.planos import Plano, centro_em
from esteira.quadro import (
    ALTURA, BORDA_MAXIMA, BORDA_SUPOSTA, CABELO, CHEIO, EM_PE, FOLGA_DA_LEGENDA, LARGURA, OLHOS, ROSTO_LARGO, UM_QUADRO, ZOOM_MINIMO, Fonte,
    Medir, Vez, ampliacao, borda_de, caber, caixa_do_rosto, centro_vertical, disposicao, escolher, fora_ou_dentro, olhos_de,
    painel_de_um, parte_de, plano_em_pe, preso, recorte_local, rostos_do_plano, seguir, sobra_do_queixo, tamanho_do_recorte,
    vezes_da_cena,
)
from esteira.tela import VERTICAL

APROXIMAR = 1.12
APROXIMAR_POUCO = 1.08  # fora da tela em pé a gravação já aparece grande, e às vezes só cabe isto
APROXIMAR_FORTE = 1.25  # [enquadramento] aproximacao = "forte"
DIFERENCA_MINIMA = 1.06  # menos que isso, a troca parece um engasgo e não uma escolha
ROSTO_MAXIMO = VERTICAL.rosto_maximo  # px da tela em pé: mais perto que isso incomoda
ROSTO_ESTREITO = 0.75  # largura / altura do rosto de quem só se conhece pelas amostras
CAMERA_PARADA = 8.0  # s
ENTRE_TROCAS = 5.0  # s; nem mais que isso de pressa, nem um pedaço mais curto que PEDACO_MINIMO no fim
SEM_TROCAR = 9.0  # s; daí em diante, qualquer pausa serve
PEDACO_MINIMO = 3.0
PARADO_DEMAIS = 15.0  # s no mesmo recorte, sem nada para trocar
PAUSA = 0.1  # s entre duas palavras
SEGUNDOS_POR_LETRA = 0.08  # uma palavra dita devagar
MOMENTOS_BONS = 0.95  # dos momentos em que o rosto cabe inteiro no recorte mais fechado

# Vídeo em pé: quanto maior a pessoa fica em relação ao quadro inteiro. Vai do menor ao maior até ninguém sair pela metade.
PERTO = 1.2
PASSOS_DE_PERTO = (1.0, 1.1, 1.2, 1.32, 1.45, 1.6, 1.75)


def fins_de_frase(palavras: Sequence[Palavra]) -> list[float]:
    """O meio do silêncio depois de cada frase."""
    return [
        (p.fim + max(p.fim, seguinte.inicio)) / 2 for p, seguinte in zip(palavras, palavras[1:])
        if p.texto.rstrip("\"'”’)»").endswith((".", "?", "!", "…"))
    ]


def pausas(palavras: Sequence[Palavra]) -> list[tuple[float, float]]:
    """(meio, duração) das pausas entre palavras. É por elas que se corta quando a transcrição quase não tem ponto final.

    Em muitos arquivos o Whisper cola uma palavra na outra, e a pausa fica dentro da palavra de antes, que parece durar
    demais para o tamanho dela: essa também conta, valendo menos."""
    achadas = []
    for p, seguinte in zip(palavras, palavras[1:]):
        vazio, sobra = seguinte.inicio - p.fim, p.fim - p.inicio - SEGUNDOS_POR_LETRA * (len(p.texto) + 1)
        if vazio >= PAUSA:
            achadas.append(((p.fim + seguinte.inicio) / 2, vazio))
        elif sobra >= PAUSA:
            achadas.append((p.fim, sobra / 2))
    return achadas


def pontos_de_troca(inicio: float, fim: float, frases: Sequence[float], silencios: Sequence[tuple[float, float]]) -> list[float]:
    """Onde a imagem pode mudar entre `inicio` e `fim`: no primeiro fim de frase depois de ENTRE_TROCAS ou, se não vem
    nenhum até SEM_TROCAR, na maior pausa desse intervalo."""
    trocas: list[float] = []
    ultima, limite = inicio, fim - PEDACO_MINIMO
    while True:
        de, ate = ultima + ENTRE_TROCAS, min(limite, ultima + SEM_TROCAR)
        depois = sorted([t for t in frases if de <= t <= limite] + [t for t, _ in silencios if ate < t <= limite])
        na_hora = [(-duracao, t) for t, duracao in silencios if de <= t <= ate]
        if depois and depois[0] <= ate:
            ultima = depois[0]
        elif na_hora:
            ultima = min(na_hora)[1]
        elif depois:
            ultima = depois[0]
        else:
            return trocas
        trocas.append(ultima)


def _a_outra_distancia(
    plano: Plano, vezes: float, fonte: Fonte, vistos: list[Amostra], topo_da_legenda: int, ao_lado: Sequence[Amostra] = (),
) -> Plano | None:
    """O plano `vezes` mais perto (ou mais longe), com os olhos na mesma altura da tela. None: a fonte não aguenta, a
    diferença seria pequena demais, ou o rosto encostaria na borda ou na legenda. `ao_lado`: onde estavam os outros, que
    fora da tela em pé também não podem sair cortados ao meio."""
    onde, na_tela = painel_de_um(plano, fonte.tela), fonte.tela
    altura = onde.altura
    parte, local = recorte_local(plano, fonte)
    dentro, rosto = fonte.dentro(parte), parte.rosto(rostos_do_plano(plano)[0])
    borda = float(plano.divisao[0].get("borda") or BORDA_SUPOSTA)
    zoom = max(local.zoom * vezes, ZOOM_MINIMO)
    antes, janela = (tamanho_do_recorte(z, dentro, *onde.tamanho) for z in (local.zoom, zoom))
    if max(antes.altura / janela.altura, janela.altura / antes.altura) < DIFERENCA_MINIMA:
        return None
    borrado = borda * ampliacao(zoom, dentro, *onde.tamanho) > BORDA_MAXIMA
    if vezes > 1 and (borrado or rosto.altura / janela.altura * altura > na_tela.rosto_maximo):
        return None
    acima = olhos_de(rosto) - local.y  # os olhos em relação ao centro do recorte
    cabelo = 0.0 if na_tela.em_pe else CABELO * rosto.altura
    locais = parte.amostras(vistos)

    def centro(x: float, y: float, sobe: float = 0.0) -> tuple[float, float]:
        return preso(x, janela.largura), preso(y + acima * (1 - janela.altura / antes.altura) - sobe, janela.altura)

    x, y = centro(local.x, local.y)
    sobe = 0.0
    if cabelo and locais:  # fora da tela em pé sobra menos altura: o recorte sobe até o cabelo caber
        cortes = sorted(centro(*centro_em(local, a.tempo))[1] - janela.altura / 2 - (a.y - rosto.altura / 2 - cabelo) for a in locais)
        sobe = max(0.0, cortes[-1 - len(cortes) // 20])
        x, y = centro(local.x, local.y, sobe)
    trajeto = [[t, *(round(v, 4) for v in centro(px, py, sobe))] for t, px, py in local.trajeto] if local.trajeto else None
    novo = replace(plano, x=round(x, 4), y=round(y, 4), zoom=round(zoom, 3), trajeto=trajeto)
    livre = (topo_da_legenda - FOLGA_DA_LEGENDA - onde.y) / altura

    def cabe(a: Amostra) -> bool:
        cx, cy = centro_em(novo, a.tempo)
        de = cy - janela.altura / 2
        return (abs(a.x - cx) + rosto.largura / 2 <= 0.47 * janela.largura and a.y - rosto.altura / 2 - cabelo >= de
                and a.y + rosto.altura / 2 <= de + livre * janela.altura)

    if not locais or sum(map(cabe, locais)) < MOMENTOS_BONS * len(locais):
        return None
    if not na_tela.em_pe and not all(
            fora_ou_dentro(_rosto_da_amostra(a, dentro), *centro_em(novo, a.tempo), janela.largura, janela.altura)
            for a in parte.amostras(list(ao_lado))):
        return None
    return parte.plano_de_volta(novo, janela.altura)


def _rosto_da_amostra(amostra: Amostra, fonte: Fonte) -> Rosto:
    return Rosto("", amostra.x, amostra.y, amostra.altura * ROSTO_ESTREITO / fonte.proporcao, amostra.altura)


def alternar_zoom(
    planos: list[Plano], amostras: dict[str, list[Amostra]], frases: Sequence[float], fonte: Fonte, topo_da_legenda: int,
    silencios: Sequence[tuple[float, float]] = (), vezes: float = APROXIMAR,
) -> list[Plano]:
    """Quebra o plano longo de uma pessoa só: numa pausa da fala o recorte aproxima, na outra volta. Onde a fonte não tem
    definição para aproximar, ele afasta; onde nada disso dá (o rosto já enche o quadro), o recorte respira devagar."""
    prontos: list[Plano] = []
    for plano in planos:
        rostos = rostos_do_plano(plano)
        if disposicao(plano) not in UM_QUADRO or not rostos or plano.fim - plano.inicio <= CAMERA_PARADA:
            prontos.append(plano)
            continue
        trocas = pontos_de_troca(plano.inicio, plano.fim, frases, silencios)
        pedacos: list[Plano] = []
        for a, b in zip([plano.inicio, *trocas], [*trocas, plano.fim]):
            pedaco = replace(plano, inicio=a, fim=b)
            if pedacos and pedacos[-1].zoom == plano.zoom:
                vistos = [v for v in amostras.get(rostos[0].pessoa, []) if a <= v.tempo < b]
                ao_lado = [v for p, lista in amostras.items() if p != rostos[0].pessoa for v in lista if a <= v.tempo < b]
                # Onde a troca forte não cabe (o rosto sairia do quadro, a imagem borraria), vale a leve.
                leves = () if fonte.tela.em_pe else (APROXIMAR_POUCO,)
                pedaco = next(filter(None, (
                    _a_outra_distancia(pedaco, v, fonte, vistos, topo_da_legenda, ao_lado)
                    for v in dict.fromkeys((vezes, APROXIMAR, *leves, 1 / vezes, 1 / APROXIMAR)))), None)
                if pedaco is None:  # não dá para mudar aqui: continua como estava
                    pedacos[-1] = replace(pedacos[-1], fim=b)
                    continue
            pedacos.append(pedaco)
        prontos += pedacos if len(pedacos) > 1 else [_respirar(plano)]
    return prontos


def _respirar(plano: Plano) -> Plano:
    if plano.fim - plano.inicio <= PARADO_DEMAIS:
        return plano
    return replace(plano, divisao=[{**plano.divisao[0], "lento": True}, *plano.divisao[1:]])


# --- o vídeo que já nasceu em pé --------------------------------------------------------------------------------------


def _de_perto(vez: Vez, fonte: Fonte, topo_da_legenda: int) -> Plano | None:
    """Quem fala, maior do que no quadro inteiro. None: não se sabe quem é, ou não dá sem cortar ninguém nem borrar. Na
    tela deitada nunca dá: um pedaço deitado de um vídeo em pé tem um terço da altura dele."""
    if not fonte.tela.em_pe or vez.quem is None or vez.olhar.grafica:
        return None
    de, ate = vez.plano.inicio, vez.plano.fim
    parte: Parte = parte_de(vez.olhar, vez.quem.pessoa, fonte)
    dentro, local, borda = fonte.dentro(parte), parte.rosto(vez.quem), borda_de(vez.olhar, vez.quem.pessoa)
    outros = [parte.rosto(r) for r in vez.cena.rostos if r.pessoa != vez.quem.pessoa and parte.contem(r)]
    vistos = [a for a in parte.amostras(vez.amostras.get(vez.quem.pessoa, [])) if de <= a.tempo < ate]
    inteira = caber((0.0, 0.0, 1.0, 1.0), dentro, 0, ALTURA)[1] / ALTURA
    livre = (topo_da_legenda - FOLGA_DA_LEGENDA) / ALTURA
    for passo in PASSOS_DE_PERTO:
        zoom = max(ZOOM_MINIMO, PERTO * inteira * passo)
        janela = tamanho_do_recorte(zoom, dentro, LARGURA, ALTURA)
        borrado = borda * ampliacao(zoom, dentro, LARGURA, ALTURA) > BORDA_MAXIMA
        grande = local.largura > ROSTO_LARGO * janela.largura or local.altura / janela.altura * ALTURA > ROSTO_MAXIMO
        if borrado or grande:
            return None
        y = centro_vertical(local, janela.altura, OLHOS, livre)
        x, y, trajeto = seguir((LARGURA, ALTURA), local, zoom, (local.x, y), dentro, vistos, de, ate)
        if not all(fora_ou_dentro(o, x, y, janela.largura, janela.altura) for o in outros):
            continue
        painel = {"quadro": CHEIO, "pessoa": vez.quem.pessoa, "rosto": caixa_do_rosto(vez.quem), "borda": round(borda, 2)}
        plano = Plano(de, ate, round(x, 4), round(y, 4), round(zoom, 3), trajeto, [painel])
        if sobra_do_queixo(plano, vistos, janela, livre) <= 0.002:
            return parte.plano_de_volta(plano, janela.altura)
    return None


def planos_em_pe(
    planos: list[Plano], cenas: list[Cena], amostras: dict[str, list[Amostra]], medir: Medir, fonte: Fonte,
    topo_da_legenda: int, frases: Sequence[float], silencios: Sequence[tuple[float, float]] = (),
    de_perto: Callable[[Vez, Fonte, int], Plano | None] = _de_perto,
) -> list[Plano]:
    """O vídeo em pé: o quadro inteiro e, na troca de frase ou de voz, uma aproximação em quem fala. A cena curta fica
    como está: quem editou o vídeo já trocou de câmera."""
    if not planos:
        return []
    vezes = [vez for cena in cenas for vez in vezes_da_cena(cena, planos, amostras, medir)]
    deitado = sum(v.duracao for v in vezes if fonte.dentro(parte_de(v.olhar, "", fonte)).proporcao > EM_PE)
    if deitado > sum(v.duracao for v in vezes) / 2:  # um vídeo deitado com tarjas em cima e embaixo
        return escolher(vezes, fonte, topo_da_legenda)
    prontos: list[Plano] = []
    for vez in vezes:
        parada = vez.cena.fim - vez.cena.inicio > CAMERA_PARADA
        trocas = pontos_de_troca(vez.plano.inicio, vez.plano.fim, frases, silencios) if parada else []
        for a, b in zip([vez.plano.inicio, *trocas], [*trocas, vez.plano.fim]):
            antes = prontos[-1] if prontos else None
            na_mesma = antes is not None and disposicao(antes) == CHEIO and vez.quem is not None and (
                antes.divisao[0]["pessoa"] == vez.quem.pessoa)
            perto = None
            if parada and antes is not None and not na_mesma and b - a >= PEDACO_MINIMO:
                perto = de_perto(replace(vez, plano=replace(vez.plano, inicio=a, fim=b)), fonte, topo_da_legenda)
            if perto is None and antes is not None and disposicao(antes) != CHEIO:
                prontos[-1] = replace(antes, fim=b)
            else:
                prontos.append(perto or plano_em_pe(a, b))
    return prontos
