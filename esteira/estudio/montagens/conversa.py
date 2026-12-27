"""O que as montagens com gente falando têm em comum: a pausa achada pela voz, a frase inteira, o volume de cada frase, a
troca de câmera da gravação, duas pessoas empilhadas na tela em pé e o título longe do rosto."""

import math
from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise
from statistics import median

from esteira.estudio import operacoes
from esteira.estudio.analise import PASSO_DO_NIVEL
from esteira.estudio.conferir_linha import AREAS_LIVRES, forma
from esteira.estudio.letreiro import estilo_de
from esteira.estudio.linha import TELA, Caixa, Movimento, Trilha, Visual
from esteira.estudio.montagens import Contexto, Visto, pecas
from esteira.estudio.movimento import foco_no_quadro
from esteira.limpeza import planejar_limpeza, tem_som_pelos_silencios
from esteira.modelos import Palavra
from esteira.quebra import fecha_frase

Faixa = tuple[float, float]

RESPIRO_ANTES_S, RESPIRO_DEPOIS_S = 0.12, 0.28  # em volta da fala escolhida, sem entrar na palavra vizinha
LASCA_S = 0.45  # um pedaço da câmera anterior menor que isto pisca na tela
DIFERENCA_DB = 2.0  # menos que isto mal se ouve
SOBE_ATE_DB, DESCE_ATE_DB = 9.0, 6.0  # quem fala baixo sobe até aqui: além disso, o ruído da sala sobe junto
MANDA = 0.72  # o segundo rosto, menor que isto em relação ao primeiro, é de quem está no fundo
ROSTO_NA_METADE = 0.42  # altura do rosto, em relação à da metade da tela
AMPLIA_ATE = 1.9  # vezes: mais que isto, a imagem perde a nitidez
CABELO = 0.35  # o detector mede da testa ao queixo
CABELO_CURTO = 0.22  # onde a letra já encosta no cabelo da maioria
QUEIXO = 0.47  # do centro do rosto ao queixo, em alturas do rosto
FIXO_S, FIXO_LARGURA = 4.0, 0.14  # o nome e a legenda da gravação: ficam na tela, e são largos; a estampa de uma camisa não
TARJA = 0.03  # o fundo escuro da tarja passa das letras
QUEIXO_ATE = 0.70  # da altura da tela em pé: abaixo disto não sobra lugar para a legenda
SAI_DO_MEIO = 0.12  # quanto o rosto pode sair do meio para o nome aparecer inteiro


# --- as frases e as pausas ----------------------------------------------------------------------------------------------


def frases_inteiras(palavras: Sequence[Palavra]) -> list[tuple[int, int]]:
    """[(da palavra i, até a j)]. Uma pausa no meio não fecha a frase: "sou professor da Universidade do Rio... Grande do
    Norte" é uma só. Sem pontuação na transcrição, vale a pausa."""
    partes = pecas.frases(palavras)
    if sum(fecha_frase(palavras[j - 1].texto) for _, j in partes) < 0.4 * len(partes):
        return partes
    juntas: list[tuple[int, int]] = []
    for i, j in partes:
        if juntas and not fecha_frase(palavras[juntas[-1][1] - 1].texto):
            juntas[-1] = juntas[-1][0], j
        else:
            juntas.append((i, j))
    return juntas


def na_palavra(palavras: Sequence[Palavra], de: float, ate: float, duracao: float) -> Faixa:
    """O trecho com a primeira e a última palavra inteiras. Um tempo arredondado cairia no meio delas."""
    dentro = [k for k, p in enumerate(palavras) if de <= (p.inicio + p.fim) / 2 < ate]
    if not dentro:
        return de, min(ate, duracao)
    i, j = dentro[0], dentro[-1]
    antes = palavras[i - 1].fim if i else 0.0
    depois = palavras[j + 1].inicio if j + 1 < len(palavras) else duracao
    if de > palavras[i].inicio - 0.02:
        de = palavras[i].inicio - RESPIRO_ANTES_S
    if ate < palavras[j].fim + 0.02:
        ate = palavras[j].fim + RESPIRO_DEPOIS_S
    return min(max(de, antes, 0.0), palavras[i].inicio), max(min(ate, depois, duracao), min(palavras[j].fim, duracao))


def vazios_de(visto: Visto, desloca: float = 0.0):
    """Onde ninguém fala entre dois instantes; None numa gravação medida sem o detector de voz."""
    achados = visto.analise.vazios
    if achados is None:
        return None

    def vazios(de: float, ate: float) -> list[Faixa]:
        return [(max(a - desloca, de), min(b - desloca, ate)) for a, b in achados if a - desloca < ate and b - desloca > de]

    return vazios


def faixas(c: Contexto, visto: Visto, partes: Sequence) -> list[Faixa]:
    """O que fica da gravação: as partes escolhidas, sem as pausas."""
    palavras = list(visto.analise.palavras)
    saida: list[Faixa] = []
    for de, ate in partes:
        de, ate = na_palavra(palavras, de, ate, visto.duracao)
        if c["corta_pausas"] and palavras:
            saida += planejar_limpeza(
                palavras, de, ate, tem_som_pelos_silencios(list(visto.analise.silencios)), c.idioma, vazios=vazios_de(visto))[0]
        else:
            saida.append((de, ate))
    # Vizinhas que se encostam são a mesma gravação: um corte ali só daria um pulo na imagem.
    juntas: list[Faixa] = []
    for de, ate in saida:
        if ate - de < 0.05:
            continue
        if juntas and de - juntas[-1][1] < 0.02:
            juntas[-1] = juntas[-1][0], ate
        else:
            juntas.append((de, ate))
    return [sem_lasca(visto, de, ate) for de, ate in juntas]


def sem_lasca(visto: Visto, de: float, ate: float) -> Faixa:
    """Quando a câmera troca logo depois do começo do trecho, ou logo antes do fim, a ponta vai para a troca. Só se ninguém
    está falando ali."""
    ditas = [p for p in visto.analise.palavras if p.fim > de and p.inicio < ate]
    primeira, ultima = (ditas[0].inicio, ditas[-1].fim) if ditas else (ate, de)
    for cena in visto.analise.cenas:
        if de < cena <= min(de + LASCA_S, primeira + 0.02) and ate - cena > LASCA_S:
            de = cena
        if max(ate - LASCA_S, ultima - 0.02) <= cena < ate and cena - de > LASCA_S:
            ate = cena
    return de, ate


# --- a câmera da gravação -----------------------------------------------------------------------------------------------


def por_cena(c: Contexto, visto: Visto, pedacos: Sequence[pecas.Pedaco]) -> list[tuple[pecas.Pedaco, bool]]:
    """(pedaço, a câmera acabou de trocar): a gravação que já vem com cortes é enquadrada cena por cena."""
    saida = []
    for p in pedacos:
        marcas = [0]
        for cena in visto.analise.cenas:
            quadro = math.ceil((cena - p.de) / p.velocidade * c.fps - 0.05)  # o primeiro quadro que já é da cena nova
            if marcas[-1] < quadro < p.duracao:
                marcas.append(quadro)
        for n, (a, b) in enumerate(pairwise([*marcas, p.duracao])):
            de = p.de + a / c.fps * p.velocidade
            ate = p.ate if b == p.duracao else p.de + b / c.fps * p.velocidade
            saida.append((pecas.Pedaco(de, ate, p.inicio + a, b - a, p.velocidade), n > 0))
    return saida


def _seguidos(visto: Visto, de: float, ate: float) -> list:
    """Um rosto por instante: o de quem já estava sendo seguido, até aparecer alguém bem maior ou ele sumir."""
    por_tempo: dict[float, list] = {}
    for r in visto.analise.rostos:
        if de - 0.13 <= r.tempo <= ate + 0.13:
            por_tempo.setdefault(r.tempo, []).append(r)
    saida: list = []
    for _, juntos in sorted(por_tempo.items()):
        maior = max(juntos, key=lambda r: r.altura)
        perto = min(juntos, key=lambda r: abs(r.x - saida[-1].x)) if saida else maior
        saida.append(perto if saida and abs(perto.x - saida[-1].x) < 0.2 and perto.altura >= MANDA * maior.altura else maior)
    return saida


def _na_borda(c: Contexto, visto: Visto, de: float, ate: float, zoom: float, olhar: pecas.Foco) -> float:
    """Em que fração dos instantes medidos nenhum dos rostos grandes está inteiro na tela."""
    w = pecas.janela_mostrada(visto, c, TELA, zoom)[0]
    por_tempo: dict[float, list] = {}
    for r in visto.analise.rostos:
        if de <= r.tempo < ate:
            por_tempo.setdefault(r.tempo, []).append(r)
    ruins = 0
    for t, juntos in por_tempo.items():
        x = min(max(foco_no_quadro(olhar.pontos, c.q(t - de))[0] - w / 2, 0.0), 1 - w)
        maior = max(r.altura for r in juntos)
        ruins += not any(x <= r.x - r.largura * 0.45 and r.x + r.largura * 0.45 <= x + w for r in juntos if r.altura >= MANDA * maior)
    return ruins / max(1, len(por_tempo))


def foco_em_quem_aparece(c: Contexto, visto: Visto, de: float, ate: float, zoom: float, junta: bool) -> pecas.Foco:
    """O foco de sempre ou, quando a câmera na mão gira e ele deixa os rostos na borda, o que passa para quem tomou a cena."""
    olhar = pecas.foco(visto, c, de, ate, zoom=zoom, junta=junta)
    if olhar.encaixe != "cobrir" or not olhar.rosto or (antes := _na_borda(c, visto, de, ate, zoom, olhar)) < 0.2:
        return olhar
    outro = pecas.foco(replace(visto, analise=replace(visto.analise, rostos=tuple(_seguidos(visto, de, ate)))), c, de, ate, zoom=zoom, junta=False)
    return outro if _na_borda(c, visto, de, ate, zoom, outro) <= antes - 0.1 else olhar


# --- o volume -----------------------------------------------------------------------------------------------------------


def _nivel(visto: Visto, de: float, ate: float) -> float | None:
    """O volume da fala entre `de` e `ate`, em LUFS; None quando há pouca fala para medir."""
    medidos = []
    for p in visto.analise.palavras:
        if p.fim > de and p.inicio < ate:
            a, b = (round(t / PASSO_DO_NIVEL) for t in (max(p.inicio, de), min(p.fim, ate)))
            medidos += [v for v in visto.analise.niveis[a:b + 1] if v > -60]
    if len(medidos) < 5:
        return None
    centro = median(medidos)
    return median(v for v in medidos if v > centro - 10)


def _acerto(visto: Visto, nivel: float | None) -> float:
    """dB que levam este nível ao da gravação inteira."""
    if nivel is None or visto.analise.lufs is None:
        return 0.0
    falta = visto.analise.lufs - nivel
    return 0.0 if abs(falta) < DIFERENCA_DB else round(min(SOBE_ATE_DB, max(-DESCE_ATE_DB, falta)), 1)


def volume(visto: Visto, de: float, ate: float, alvo: float) -> float | None:
    """O ajuste do trecho, para quem fala longe do microfone chegar no volume de quem fala perto."""
    if not visto.medidas.tem_som:
        return None
    return round(pecas.ajuste_de_volume(visto.analise.lufs, alvo) + _acerto(visto, _nivel(visto, de, ate)), 1)


def acertos_por_frase(visto: Visto) -> list[tuple[float, float]]:
    """[(segundo em que a frase começa, dB)], só onde muda."""
    saida: list[tuple[float, float]] = []
    palavras = visto.analise.palavras
    for i, j in pecas.frases(palavras) if visto.analise.niveis else ():
        db = _acerto(visto, _nivel(visto, palavras[i].inicio, palavras[j - 1].fim))
        if not saida or abs(db - saida[-1][1]) >= DIFERENCA_DB:
            antes = palavras[i - 1].fim if i else 0.0
            saida.append((max(antes, palavras[i].inicio - 0.1), db))
    return saida


# --- duas pessoas numa tela em pé ---------------------------------------------------------------------------------------


def par(visto: Visto, de: float, ate: float) -> tuple[list, list] | None:
    """Os rostos de duas pessoas do mesmo tamanho, a da esquerda primeiro. None: há uma que manda na cena, ou gente demais."""
    grupos = [g for g in pecas._pessoas(visto, de, ate) if len(g) >= 0.45 * max(1, (ate - de) * 4)]
    altura = {id(g): median(r.altura for r in g) for g in grupos}
    maior = max(altura.values(), default=0)
    iguais = [g for g in grupos if altura[id(g)] >= MANDA * maior]
    if len(iguais) != 2:
        return None
    um, outro = sorted(iguais, key=lambda g: median(r.x for r in g))
    return um, outro


def uma_manda(visto: Visto, de: float, ate: float) -> bool:
    """O segundo rosto é bem menor: é alguém no fundo, e a câmera pode seguir só o primeiro."""
    alturas = sorted((median(r.altura for r in g) for g in pecas._pessoas(visto, de, ate) if len(g) >= 0.45 * max(1, (ate - de) * 4)), reverse=True)
    return len(alturas) < 2 or alturas[1] < MANDA * alturas[0]


def empilhar(c: Contexto, visto: Visto, itens: Sequence[Visual]) -> tuple[list[Visual], list[Visual]]:
    """(a câmera, a metade de baixo). Duas pessoas longe uma da outra não cabem juntas em pé: cada uma ganha metade da
    tela, com o rosto grande, no lugar da imagem inteira pequena no meio de um borrão."""
    em_cima, embaixo = [], []
    for item in itens:
        de = item.entrada_us / 1e6
        ate = de + item.duracao / c.fps * item.velocidade
        dupla = par(visto, de, ate) if item.encaixe == "desfocado" and c.orientacao == "em pé" and item.arquivo == visto.arquivo else None
        if dupla is None:
            em_cima.append(item)
            continue
        area, fio = item.caixa, 3 / c.tamanho[1]
        metades = (Caixa(area.x, area.y, area.w, round(area.h / 2 - fio, 5)),
                   Caixa(area.x, round(area.y + area.h / 2 + fio, 5), area.w, round(area.h / 2 - fio, 5)))
        for n, (rostos, caixa) in enumerate(zip(dupla, metades)):
            so_dela = replace(visto, analise=replace(visto.analise, rostos=tuple(rostos)))
            w, h = pecas.janela_mostrada(so_dela, c, caixa)
            longe = abs(median(r.x for r in dupla[0]) - median(r.x for r in dupla[1])) - max(r.largura for r in dupla[1 - n]) / 2
            pede = max(ROSTO_NA_METADE * h / median(r.altura for r in rostos), 0.5 * w / max(0.05, longe))  # a outra fica fora
            nitida = AMPLIA_ATE * w * visto.medidas.largura / (caixa.w * c.tamanho[0])
            zoom = round(max(1.0, min(pede, 2.4, nitida)) * (1.06 if len(em_cima) % 2 else 1.0), 3)
            olhar = pecas.foco(so_dela, c, de, ate, caixa, zoom)
            meia = replace(item, caixa=caixa, encaixe="cobrir", foco=olhar.pontos, zoom=zoom, movimento=Movimento())
            if n:
                embaixo.append(replace(meia, id=f"{item.id}-embaixo", volume_db=None, motivo="quem conversa também aparece, na outra metade"))
            else:
                em_cima.append(replace(meia, motivo=f"{item.motivo}; as duas pessoas, uma em cima da outra"))
    return em_cima, embaixo


def legenda_na_emenda(c: Contexto, trilha: Trilha, em_cima: Sequence[Visual], embaixo: Sequence[Visual], vistos: dict[str, Visto]) -> Trilha:
    """Com a tela em duas metades, a legenda fica entre elas, longe dos dois rostos e do cabelo de quem está embaixo."""
    itens = []
    for i in trilha.itens:
        # Basta um pedaço dela com a tela dividida: no lugar de costume, ela cairia no rosto de quem está embaixo.
        baixo = next((b for b in embaixo if min(i.fim, b.fim) - max(i.inicio, b.inicio) >= min(c.q(0.1), i.duracao)), None)
        itens.append(replace(i, caixa=replace(i.caixa, y=round(baixo.caixa.y - i.caixa.h / 2, 4))) if baixo else i)
    na_emenda = [i for i, antes in zip(itens, trilha.itens) if i is not antes]
    if na_emenda:
        divididas = {b.inicio for b in embaixo}
        rostos = [r for _, r in rostos_na_tela(c, vistos, [*(i for i in em_cima if i.inicio in divididas), *embaixo])]
        novos = {i.id: i for i in legenda_entre_os_dois(c, na_emenda, rostos, embaixo[0].caixa.y)}
        itens = [novos.get(i.id, i) for i in itens]
    return replace(trilha, itens=tuple(itens))


# --- o título e o rosto --------------------------------------------------------------------------------------------------

# (a faixa, o título nela) de quando o rosto está no alto da tela.
FAIXAS = {
    "em pé": (Caixa(0, 0, 1, .235), Caixa(.07, .105, .86, .115)), "retrato": (Caixa(0, 0, 1, .235), Caixa(.07, .105, .86, .115)),
    "quadrado": (Caixa(0, 0, 1, .205), Caixa(.06, .052, .88, .135)), "deitado": (Caixa(0, 0, 1, .205), Caixa(.08, .052, .84, .135)),
}
AO_LADO = (Caixa(.05, .16, .29, .52), Caixa(.66, .16, .29, .52))  # na tela deitada, com a pessoa no meio


def tela(c: Contexto) -> str:
    largura, altura = c.tamanho
    return "retrato" if c.orientacao == "em pé" and largura / altura > 0.7 else c.orientacao


def lugar_do_titulo(c: Contexto, visuais: Sequence[Visual], ate: int) -> Caixa | None:
    """Um lugar em que o título não cobre rosto nem o que já está escrito na imagem; None quando não há."""
    from esteira.estudio.montagens.desvio import _cruzam, _em_volta

    textos, rostos = _em_volta(c, visuais, {v.arquivo: v for v in c.materiais if v.medidas and v.medidas.largura}, 0, ate)
    cheios = [*textos, *((x0, y0 - CABELO * (y1 - y0), x1, y1) for x0, y0, x1, y1 in rostos)]
    lugares = [pecas.lugar(c, "titulo"), *(AO_LADO if c.orientacao == "deitado" else ())]
    return next((x for x in lugares if not any(_cruzam((x.x, x.y + 0.02, x.x + x.w, x.y + x.h - 0.02), a) for a in cheios)), None)


def reenquadrar(c: Contexto, item: Visual, vistos: dict[str, Visto], caixa: Caixa, zoom: float = 1.0, **campos) -> Visual:
    """O mesmo pedaço da gravação noutra caixa, com o rosto no lugar certo dela."""
    visto, de = vistos[item.arquivo], item.entrada_us / 1e6
    ate = de + item.duracao / c.fps * item.velocidade
    olhar = pecas.foco(visto, c, de, ate, caixa, zoom, junta=not uma_manda(visto, de, ate))
    return replace(item, caixa=caixa, zoom=round(zoom if olhar.encaixe == "cobrir" else 1.0, 3), foco=olhar.pontos, encaixe=olhar.encaixe, **campos)


def faixa_do_titulo(c: Contexto, camera: list[Visual], vistos: dict[str, Visto], dura: float) -> tuple[list[Visual], int]:
    """(a câmera, até que quadro vai a faixa). Com o rosto no alto da tela, o título fica numa faixa em cima, e o vídeo
    desce para caber embaixo dela; depois ele toma a tela toda, na troca de plano mais próxima."""
    trocas = [i.inicio for i in camera if c.q(1.8) <= i.inicio <= c.q(dura + 1.0)]
    ate = min(trocas, key=lambda q: abs(q - c.q(dura)), default=min(c.q(dura), camera[-1].fim))
    faixa, saida = FAIXAS[tela(c)][0], []
    embaixo = Caixa(0, faixa.h, 1, round(1 - faixa.h, 4))
    for item in camera:
        antes = operacoes.aparar(item, item.inicio, min(ate, item.fim), c.fps) if item.inicio < ate else None
        depois = operacoes.aparar(item, max(ate, item.inicio), item.fim, c.fps) if item.fim > ate else None
        if antes is not None:
            saida.append(reenquadrar(c, antes, vistos, embaixo, 1 + (item.zoom - 1) * 0.5))
        if depois is not None:
            saida.append(replace(depois, id=f"{item.id}-depois") if antes is not None else depois)
    return saida, ate


def legenda_sob_a_faixa(c: Contexto, trilha: Trilha, ate: int) -> Trilha:
    """Enquanto a faixa do título empurra o rosto para baixo, a legenda desce até o limite, um pouco menor e numa linha só,
    para não cobrir a boca nem o queixo. Na tela deitada, o rosto não chega nela."""
    if not ate or c.orientacao != "em pé" or c.ajustes.get("lugar_da_legenda") == "meio":
        return trilha
    from esteira.estudio.montagens.desvio import _letras

    base = AREAS_LIVRES[forma(*c.tamanho)][3] - 0.004
    na_faixa = [p for i in trilha.itens if i.inicio < ate
                for p in em_uma_linha(c, replace(i, tamanho=round((i.tamanho or estilo_de(i.estilo).corpo) * 0.8, 4)))]
    letras = [a for i in na_faixa if (a := _letras(i, c))]
    if not letras:
        return trilha
    anda = base - max(a[3] for a in letras)
    return replace(trilha, itens=(*(_noutra_altura(c, i, anda) for i in na_faixa),
                                  *(i for i in trilha.itens if i.inicio >= ate)))


def em_uma_linha(c: Contexto, item) -> list:
    """Uma tela de duas linhas vira duas de uma linha, cada palavra no mesmo instante. Curta demais para dividir, ela fica."""
    from esteira.estudio.letreiro import dispor

    def linhas(i) -> int:
        return len(dispor(i, *c.tamanho, c.idioma).linhas)

    if len(item.palavras) < 2 or linhas(item) < 2:
        return [item]
    opcoes = []
    for k in range(1, len(item.palavras)):
        antes, depois, corte = item.palavras[:k], item.palavras[k:], item.palavras[k].quadro
        if min(corte, item.duracao - corte) < c.q(0.3):
            continue
        um = replace(item, duracao=corte, texto=" ".join(p.texto for p in antes), palavras=tuple(replace(p, ate=min(p.ate, corte)) for p in antes))
        outro = replace(item, id=f"{item.id}-b", inicio=item.inicio + corte, duracao=item.duracao - corte, texto=" ".join(p.texto for p in depois),
                        palavras=tuple(replace(p, quadro=p.quadro - corte, ate=p.ate - corte) for p in depois))
        if linhas(um) == linhas(outro) == 1:
            opcoes.append((abs(len(um.texto) - len(outro.texto)), k, [um, outro]))
    return min(opcoes, key=lambda o: o[:2])[2] if opcoes else [item]


# --- o que já está escrito na imagem --------------------------------------------------------------------------------------


def zoom_sem_cortar_texto(c: Contexto, visto: Visto, de: float, ate: float, zoom: float, caixa: Caixa = TELA, sem: float = 1.0) -> float:
    """O zoom pedido, ou `sem`, quando ele cortaria pelo meio um nome ou uma legenda que aparece inteira sem ele."""
    escritos = [t for t in visto.analise.textos if t[0] < ate and t[1] > de]
    if zoom <= sem or not escritos:
        return zoom

    def inteiros(vezes: float) -> set[tuple[int, str]]:
        """(qual texto, em que lado ele cabe)."""
        olhar = pecas.foco(visto, c, de, ate, caixa, vezes)
        w, h = pecas.janela_mostrada(visto, c, caixa, vezes)
        dentro = []
        for _, fx, fy in olhar.pontos:
            x, y = (min(max(f - lado / 2, 0.0), 1 - lado) for f, lado in ((fx, w), (fy, h)))
            dentro.append({(n, eixo) for n, t in enumerate(escritos) for eixo, a, b, lado, cabe in (("x", t[2], t[4], x, w), ("y", t[3], t[5], y, h))
                           if a >= lado and b <= lado + cabe})
        return set.intersection(*dentro)

    antes = inteiros(sem)
    return next((round(z, 3) for z in (zoom, sem + (zoom - sem) / 2) if antes <= inteiros(z)), sem)


def _fixos(visto: Visto, de: float, ate: float) -> list[tuple[float, float, float, float]]:
    """O nome e a legenda que a gravação já traz no alto ou embaixo, com o fundo da tarja."""
    return [(x0 - 0.01, y0 - TARJA, x1 + 0.02, y1 + 0.01) for a, b, x0, y0, x1, y1 in visto.analise.textos
            if a < ate and b > de and b - a >= min(FIXO_S, 0.6 * visto.duracao) and x1 - x0 >= FIXO_LARGURA and (y0 > 0.68 or y1 < 0.24)]


def sem_texto_pela_metade(
    c: Contexto, visto: Visto, de: float, ate: float, caixa: Caixa, zoom: float, olhar: pecas.Foco, mostra: bool = True,
) -> tuple[float, pecas.Foco]:
    """(zoom, foco) em que o nome escrito na gravação aparece inteiro ou não aparece: nunca cortado no meio. A câmera anda um
    pouco para o lado e, se não basta ou sem `mostra`, fecha até ele sair do quadro. Sem saída boa, fica como estava."""
    fixos, rostos = _fixos(visto, de, ate), [r for r in visto.analise.rostos if de - 0.3 <= r.tempo <= ate + 0.3]
    if olhar.encaixe != "cobrir" or not fixos or not rostos:
        return zoom, olhar
    w, h = pecas.janela_mostrada(visto, c, caixa, zoom)

    def canto(p) -> tuple[float, float]:
        return min(max(p[1] - w / 2, 0.0), 1 - w), min(max(p[2] - h / 2, 0.0), 1 - h)

    def fora(x: float, y: float) -> bool:
        return all(x >= t[2] or x + w <= t[0] or y >= t[3] or y + h <= t[1] for t in fixos)

    if all(fora(*canto(p)) for p in olhar.pontos):
        return zoom, olhar
    if mostra:
        x0, y0, x1, y1 = max(0.0, min(t[0] for t in fixos)), max(0.0, min(t[1] for t in fixos)), min(1.0, max(t[2] for t in fixos)), min(1.0, max(t[3] for t in fixos))
        if x1 - x0 <= w and y1 - y0 <= h:
            pontos = []
            for p in olhar.pontos:
                x, y = canto(p)
                pontos.append((p[0], round(min(max(x, x1 - w), x0) + w / 2, 4), round(min(max(y, y1 - h), y0) + h / 2, 4)))
            if all(abs(b[1] - w / 2 - canto(a)[0]) <= SAI_DO_MEIO * w and abs(b[2] - h / 2 - canto(a)[1]) <= SAI_DO_MEIO * h for a, b in zip(olhar.pontos, pontos)):
                return zoom, replace(olhar, pontos=tuple(pontos))
    teto, chao = max((t[3] for t in fixos if t[3] < 0.5), default=0.0), min((t[1] for t in fixos if t[1] > 0.5), default=1.0)
    altos, baixos = (sorted(r.y + lado * r.altura for r in rostos) for lado in (-0.5 - CABELO_CURTO, QUEIXO))
    if altos[len(altos) // 5] < teto or baixos[len(baixos) * 4 // 5] > chao - 0.04:
        return zoom, olhar  # o que está escrito passa pelo rosto
    if c.orientacao == "em pé" and caixa.h > 0.6 and caixa.y + caixa.h * baixos[len(baixos) // 2] / (chao - teto) > QUEIXO_ATE:
        return zoom, olhar  # o rosto ficaria tão grande que a legenda cairia nele: `sombra_na_tarja` resolve
    fecha = round(max(zoom, pecas.janela_mostrada(visto, c, caixa)[1] / (chao - teto) + 0.001), 3)
    novo = pecas.foco(visto, c, de, ate, caixa, fecha, junta=not uma_manda(visto, de, ate))
    if novo.encaixe != "cobrir":
        return zoom, olhar
    h = pecas.janela_mostrada(visto, c, caixa, fecha)[1]
    return fecha, replace(novo, pontos=tuple((q, x, round(min(max(y, teto + h / 2), chao - h / 2), 4)) for q, x, y in novo.pontos))


def escritos_na_tela(c: Contexto, visto: Visto, item: Visual) -> list[Caixa]:
    """Onde o nome e a legenda da gravação aparecem enquanto o item está na tela."""
    from esteira.estudio.montagens.desvio import na_tela

    de = item.entrada_us / 1e6
    achados = (na_tela(c, visto, item, 0, t) for t in _fixos(visto, de, de + item.duracao / c.fps * item.velocidade))
    return [Caixa(a[0], a[1], a[2] - a[0], a[3] - a[1]) for a in achados if a]


def sombra_na_tarja(c: Contexto, vistos: dict[str, Visto], itens: Sequence[Visual]) -> list[Trilha]:
    """Na tela em pé, o nome da gravação que sai cortado no pé da imagem some num escuro que cresce para baixo. Um nome pela
    metade parece um erro, e ali os aplicativos já põem os botões e o texto deles."""
    from esteira.estudio.montagens.desvio import na_tela

    if c.orientacao != "em pé":
        return []
    achados = []
    for item in itens:
        visto = vistos.get(item.arquivo)
        if visto is None or not visto.analise.rostos or item.encaixe != "cobrir" or item.caixa.w < 0.99 or item.caixa.y + item.caixa.h < 0.99:
            continue
        de = item.entrada_us / 1e6
        w = pecas.janela_mostrada(visto, c, item.caixa, item.zoom)[0]
        for x0, y0, x1, y1 in _fixos(visto, de, de + item.duracao / c.fps * item.velocidade):
            cantos = [min(max(x - w / 2, 0.0), 1 - w) for _, x, _ in item.foco]
            cortado = any(x0 + 0.02 < x < x1 - 0.02 or x0 + 0.02 < x + w < x1 - 0.02 for x in cantos)
            if y0 > 0.5 and cortado and (a := na_tela(c, visto, item, 0, (0, y0, 1, y1))) and a[1] > AREAS_LIVRES[forma(*c.tamanho)][3]:
                achados.append((item, a[1]))
    if not achados:
        return []
    topo, partes = min(y for _, y in achados), []
    for item in sorted(dict.fromkeys(i for i, _ in achados), key=lambda i: i.inicio):
        if partes and partes[-1][1] == item.inicio:
            partes[-1][1] = item.fim
        else:
            partes.append([item.inicio, item.fim])

    def faixa(nome: str, cor: str, y: float, alto: float) -> Trilha:
        return Trilha(nome, "visual", "apoio", tuple(Visual(
            f"{nome}-{n}", a, b - a, cor_lisa=cor, caixa=Caixa(0, round(y, 4), 1, round(alto, 4)), motivo="esconde o nome da gravação, que sairia cortado")
            for n, (a, b) in enumerate(partes)))

    return [faixa("sombra-da-tarja", "#08090B00,#08090BFF", topo - 0.13, 0.13), faixa("tarja", "#08090B", topo, 1 - topo)]


# --- a legenda e o rosto -------------------------------------------------------------------------------------------------


def rostos_na_tela(c: Contexto, vistos: dict[str, Visto], itens: Sequence[Visual]) -> list[tuple[int, tuple[float, float, float, float]]]:
    """[(quadro, x0, y0, x1, y1 na tela)] de cada rosto medido que o enquadramento mostra, da testa ao queixo."""
    from esteira.estudio.montagens.desvio import na_tela

    saida = []
    for item in itens:
        if (visto := vistos.get(item.arquivo)) is None:
            continue
        for r in visto.analise.rostos:
            k = c.q((r.tempo - item.entrada_us / 1e6) / item.velocidade)
            if 0 <= k < item.duracao and (a := na_tela(c, visto, item, k, (r.x - r.largura / 2, r.y - r.altura / 2, r.x + r.largura / 2, r.y + r.altura / 2))):
                saida.append((item.inicio + k, a))
    return saida


def _noutra_altura(c: Contexto, item, anda: float):
    """O texto mais em cima ou mais embaixo. A caixa encolhe em volta das letras quando a sobra dela entraria na área dos
    botões, que é o que `conferir_linha` avisa. Se a letra fosse diminuir com isso, a caixa fica do tamanho que era."""
    from esteira.estudio.letreiro import dispor

    _, topo, _, base = AREAS_LIVRES[forma(*c.tamanho)]
    antes, meio = item.caixa, item.caixa.y + item.caixa.h / 2 + anda
    solto = replace(item, caixa=replace(antes, y=round(min(antes.y + anda, 1 - antes.h), 4)))
    h = min(antes.h, 2 * (meio - topo), 2 * (base - meio))
    if h <= 0 or h == antes.h:
        return solto
    justo = replace(item, caixa=replace(antes, y=round(meio - h / 2, 4), h=round(h, 4)))
    return justo if dispor(justo, *c.tamanho, c.idioma).corpo == dispor(solto, *c.tamanho, c.idioma).corpo else solto


def encaixar_legenda(c: Contexto, itens: Sequence, teto: float, base: float, sobra: str = "base") -> tuple:
    """Todas as telas da legenda entre as duas alturas: andam juntas o mínimo, e diminuem um pouco se for preciso. Quando nem
    assim cabem, valem o limite de baixo ou, com `sobra` em "teto", o de cima."""
    from esteira.estudio.montagens.desvio import TAMANHOS, _letras, _menor

    limite = AREAS_LIVRES[forma(*c.tamanho)][3]  # um rosto muito baixo não empurra a legenda para baixo dos botões
    anda, menores, base = 0.0, tuple(itens), min(base, limite)
    for tamanho in TAMANHOS:
        menores = tuple(_menor(i, tamanho) for i in itens)
        letras = [a for i in menores if (a := _letras(i, c))]
        if not letras:
            return tuple(itens)
        alto, baixo = min(a[1] for a in letras), max(a[3] for a in letras)
        anda = min(max(0.0, teto - alto), base - baixo)
        if baixo - alto <= base - teto:
            break
        anda = min(teto - alto, limite - baixo) if sobra == "teto" else anda
    if abs(anda) < 0.002 and menores == tuple(itens):
        return tuple(itens)
    return tuple(_noutra_altura(c, i, anda) for i in menores)


def legenda_entre_os_dois(c: Contexto, itens: Sequence, rostos: Sequence[tuple[float, float, float, float]], emenda: float) -> tuple:
    """Com um em cima e o outro embaixo, a legenda fica entre o queixo do primeiro e o cabelo do segundo."""
    queixos = sorted(y0 + (0.5 + QUEIXO) * (y1 - y0) for _, y0, _, y1 in rostos if (y0 + y1) / 2 < emenda)
    cabelos = sorted(y0 - CABELO_CURTO * (y1 - y0) for _, y0, _, y1 in rostos if (y0 + y1) / 2 >= emenda)
    if not cabelos:
        return tuple(itens)
    teto = queixos[int(len(queixos) * 0.9)] + 0.004 if queixos else 0.0
    return encaixar_legenda(c, itens, teto, cabelos[len(cabelos) // 10] - 0.004, "teto")


def legenda_sob_o_queixo(c: Contexto, trilha: Trilha, vistos: dict[str, Visto], itens: Sequence[Visual], de: int = 0) -> Trilha:
    """Um rosto que toma a tela põe o queixo na altura da legenda: ela desce até onde os aplicativos deixam. `de`: o quadro
    em que a faixa do título já saiu."""
    if c.ajustes.get("lugar_da_legenda") == "meio":
        return trilha
    queixos = sorted(a[1] + (0.5 + QUEIXO) * (a[3] - a[1]) for q, a in rostos_na_tela(c, vistos, itens) if q >= de and a[3] - a[1] > 0.4)
    depois = [i for i in trilha.itens if i.inicio >= de]
    if len(queixos) < 4 or not depois:
        return trilha
    base = AREAS_LIVRES[forma(*c.tamanho)][3]
    novos = {i.id: i for i in encaixar_legenda(c, depois, min(base, queixos[int(len(queixos) * 0.85)] + 0.004), base)}
    return replace(trilha, itens=tuple(novos.get(i.id, i) for i in trilha.itens))
