"""O tempo das palavras conferido na voz.

O Whisper acerta as palavras e erra as pontas perto das pausas: dá a palavra por acabada até meio segundo antes da hora e põe
a primeira de uma frase no silêncio que vem antes dela ("A ... Wikipédia tem"). No corte, isso come o fim da última palavra,
abre com um segundo e meio só de música e acende a legenda antes da voz. Lógica pura: quem mede é o voz_no_som.py.
"""

from collections.abc import Sequence
from dataclasses import replace

from esteira.legenda import PONTUACAO_FINAL
from esteira.modelos import Palavra
from esteira.voz_no_som import PASSO, Escuta

ENCOSTA = 0.1  # segundos: a voz que recomeça até aqui depois da palavra ainda é dela
CAUDA = 0.6  # quanto a voz pode passar do fim marcado e ainda ser a mesma palavra; mais do que isso é outra fala
SAIDA = 0.12  # depois que a voz acaba, para a palavra não morrer seca
ENTRADA = 0.08  # antes de a voz começar
ANTES = 0.3  # até onde procurar o começo da voz antes da primeira palavra
VAZIO_ANTES = 0.25  # menos do que isto de espera no começo não se percebe
SEM_ENCOSTAR = 0.02  # a distância mínima da palavra que ficou de fora
PALAVRA_MINIMA = 0.12
PALAVRA_SOLTA = 0.35  # quanto dura, no máximo, a palavra trazida para perto da frase dela
SILENCIO_DENTRO = 0.4  # nenhuma sílaba tem um silêncio deste tamanho no meio: ali há uma pausa que a transcrição não viu
TEMPO_POR_LETRA = 0.06
UM_PASSO = PASSO + 0.001
PONTUACAO = tuple(PONTUACAO_FINAL)


def _fim_da_voz(escuta: Escuta, fim: float, teto: float) -> float:
    """Até onde vai a voz que está soando em `fim`; `teto` quando ela emenda na palavra seguinte."""
    for a, b in escuta.vozes(max(escuta.inicio, fim - 0.2), teto):
        if a <= fim + ENCOSTA and b >= fim:
            return b
    return fim


def _mais_baixo(escuta: Escuta, de: float, ate: float) -> float:
    """O ponto mais quieto entre duas palavras ditas sem parar."""
    quieto = escuta.mais_baixo(de, ate)
    return ate if quieto is None else min(max(quieto, de), ate)


def fim_do_corte(palavras: Sequence[Palavra], ultima: int, escuta: Escuta | None) -> float:
    """Onde o corte acaba para a última palavra sair inteira, sempre antes da palavra seguinte."""
    fim = palavras[ultima].fim
    tem_seguinte = ultima + 1 < len(palavras)
    teto = palavras[ultima + 1].inicio - SEM_ENCOSTAR if tem_seguinte else fim + CAUDA + SAIDA
    if escuta is None:
        return fim
    teto = min(teto, fim + CAUDA + SAIDA, escuta.fim)
    if teto <= fim:
        return fim
    voz = _fim_da_voz(escuta, fim, teto)
    if voz > fim + CAUDA or (tem_seguinte and voz >= teto - UM_PASSO):
        return _mais_baixo(escuta, fim, min(teto, fim + CAUDA))
    return max(fim, min(voz + SAIDA, teto))


def comeco_do_corte(palavras: Sequence[Palavra], primeira: int, escuta: Escuta | None) -> float:
    """Onde o corte começa: um instante antes da voz, sem música sozinha e sem comer a primeira sílaba."""
    palavra = palavras[primeira]
    inicio = palavra.inicio
    if escuta is None:
        return inicio
    antes = palavras[primeira - 1].fim if primeira else 0.0
    chao = max(inicio - ANTES, antes + SEM_ENCOSTAR if primeira else 0.0, escuta.inicio)
    depois = palavras[primeira + 1].fim if primeira + 1 < len(palavras) else palavra.fim
    # Sem o meio da primeira palavra dentro do corte, ela sumiria da legenda.
    limite = max(inicio, (inicio + palavra.fim) / 2 - 0.05)
    for a, b in escuta.vozes(min(antes, chao), max(depois, palavra.fim)):
        da_anterior = primeira and a <= antes + UM_PASSO
        if da_anterior and b >= inicio:  # alguém já falava, e a voz não para: não há um começo aqui
            return _mais_baixo(escuta, max(chao, inicio - ENCOSTA), inicio) if b >= palavra.fim - ENCOSTA else min(b, limite)
        if da_anterior or b < inicio - 2 * PASSO:
            continue
        if a <= inicio + VAZIO_ANTES:
            return min(inicio, max(a - ENTRADA, chao))
        return min(a - ENTRADA, limite)
    return inicio


def acertar(palavras: Sequence[Palavra], escuta: Escuta) -> list[Palavra]:
    """As mesmas palavras, na mesma ordem, com a ponta de cada uma na voz. Só mexe em quem está ao lado de uma pausa."""
    saida = _sem_pausa_dentro(palavras, escuta)
    for i in range(len(saida) - 1, -1, -1):
        p = saida[i]
        seguinte = saida[i + 1] if i + 1 < len(saida) else None
        teto = seguinte.inicio if seguinte else escuta.fim
        if teto - p.fim > ENCOSTA:
            if seguinte and not escuta.tem_voz(p.inicio, p.fim):
                saida[i] = p = _perto_da_frase(p, seguinte, escuta)
            else:
                voz = _fim_da_voz(escuta, p.fim, min(teto, p.fim + CAUDA))
                saida[i] = p = replace(p, fim=round(min(voz, teto), 3))
        if i == 0 or p.inicio - saida[i - 1].fim > ENCOSTA:
            saida[i] = _sem_silencio_na_frente(p, saida[i - 1].fim if i else 0.0, escuta)
    return saida


def _sem_pausa_dentro(palavras: Sequence[Palavra], escuta: Escuta) -> list[Palavra]:
    """A palavra que a transcrição esticou por cima de uma pausa ("projeto. [Isso .........] foi") fica de um lado só dela."""
    saida = list(palavras)
    for i, p in enumerate(saida):
        antes = saida[i - 1].fim if i else escuta.inicio
        seguinte = saida[i + 1] if i + 1 < len(saida) else None
        teto = min(p.fim + ENCOSTA, seguinte.fim if seguinte else escuta.fim)
        a, b = max(escuta.vazios(min(antes, p.inicio), teto), key=lambda v: v[1] - v[0], default=(0.0, 0.0))
        if b - a < SILENCIO_DENTRO or min(b, p.fim) - max(a, p.inicio) < ENCOSTA:
            continue
        if _dita_antes(p, saida[i - 1] if i else None, a, b):
            saida[i] = replace(p, fim=round(a, 3))
        elif p.fim >= b - ENCOSTA:
            inicio = max(p.inicio, b - 0.03)
            fim = max(p.fim, inicio)
            if seguinte and fim - inicio < PALAVRA_MINIMA:  # a voz das duas ficou toda na palavra seguinte
                fim = max(fim, min(inicio + PALAVRA_MINIMA, (inicio + seguinte.fim) / 2))
                saida[i + 1] = replace(seguinte, inicio=round(max(seguinte.inicio, fim), 3))
            saida[i] = replace(p, inicio=round(inicio, 3), fim=round(fim, 3))
    return saida


def _dita_antes(p: Palavra, anterior: Palavra | None, a: float, b: float) -> bool:
    """A palavra é a voz de antes do silêncio (a, b), e não a de depois? A vírgula e o ponto dizem de que lado está a pausa."""
    voz = a - p.inicio
    if voz < PALAVRA_MINIMA:
        return False
    if anterior is not None and anterior.texto.endswith(PONTUACAO):
        return False
    letras = sum(c.isalnum() for c in p.texto) * TEMPO_POR_LETRA
    return p.texto.endswith(PONTUACAO) or voz >= letras or voz >= p.fim - b


def _perto_da_frase(p: Palavra, seguinte: Palavra, escuta: Escuta) -> Palavra:
    """A palavra marcada no silêncio, trazida para onde a voz começa: ela é dita junto com a frase, não segundos antes."""
    voz = next((a for a, b in escuta.vozes(p.fim, max(seguinte.fim, seguinte.inicio + 0.3)) if b > p.fim + ENCOSTA), None)
    if voz is None or voz - p.fim <= ENCOSTA:
        return p
    # Quando a voz só começa junto com a palavra seguinte, as duas dividem o começo dela.
    inicio = max(p.inicio, min(voz, seguinte.inicio - PALAVRA_MINIMA))
    fim = min(seguinte.inicio, inicio + max(PALAVRA_MINIMA, min(PALAVRA_SOLTA, p.fim - p.inicio)))
    return replace(p, inicio=round(inicio, 3), fim=round(max(fim, inicio), 3))


def _sem_silencio_na_frente(p: Palavra, antes: float, escuta: Escuta) -> Palavra:
    """A palavra que começa no silêncio e termina na voz passa a começar com ela."""
    for a, b in escuta.vozes(antes, p.fim):
        if (antes and a <= antes + UM_PASSO) or b <= p.inicio:
            continue  # o resto da palavra de antes
        if a - p.inicio <= ENCOSTA or p.fim - a < UM_PASSO:
            return p
        return replace(p, inicio=round(max(p.inicio, min(a - 0.03, p.fim - PALAVRA_MINIMA)), 3))
    return p
