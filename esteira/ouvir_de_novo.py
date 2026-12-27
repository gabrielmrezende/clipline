"""A segunda escuta, só onde a primeira falhou: a fala que sumiu, a palavra partida e o trecho sem nenhum ponto.

O Whisper ouve o episódio em pedaços de até 30 segundos. Na emenda de dois deles, uma palavra sai pela metade ("before you
can p"); às vezes ele pula uma frase inteira; e, em conversa solta, escreve minutos sem um ponto. Ouvir tudo de novo não
resolve: cada escuta erra num lugar diferente. Aqui só se ouve o trecho suspeito, com um pouco de fala conhecida dos dois
lados, e a resposta só entra quando essa fala conhecida volta igual.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher

from esteira import pedacos, som
from esteira.certeza import fracao
from esteira.modelos import Palavra
from esteira.voz_no_som import Escuta

Janela = tuple[float, float]
Blocos = list[list[Palavra]]
Ouvir = Callable[[list[Janela], str], Blocos]  # (janelas, exemplo de escrita) -> as palavras de cada janela

JANELA_MAXIMA = 28.0  # segundos: o Whisper ouve 30 de cada vez

# --- a fala que sumiu -------------------------------------------------------------------------------------------
PAUSA_SUSPEITA = 0.5
CONTEXTO = (4.0, 4.0)  # segundos de fala conhecida para cada lado
# Para confirmar: o que o Whisper inventa muda quando a janela muda. São duas porque ele também pula, conforme a janela, a
# pergunta que a pessoa repetiu, e uma delas pular não desmente a outra.
OUTROS_CONTEXTOS = ((2.5, 6.0), (6.0, 2.5))
CONCORDAM = 0.75  # quanto duas respostas precisam se parecer
DUVIDA_ACEITA = 0.15  # parte das palavras: numa frase inteira, uma ou duas podem vir na dúvida; em poucas, nenhuma
BEIRA = 0.1  # o rabo de uma palavra e o começo da outra não são fala perdida
VOZ_MINIMA = 0.2  # segundos de voz dentro da pausa para valer a pena ouvir
VOZ_MINIMA_SEM_PLACA = 1.5  # no processador, só o que parece uma frase inteira
RESPIRO = 0.1  # sem um silêncio deste tamanho entre eles, dois pedaços foram cortados no meio da fala
CERTEZA_PARA_ENTRAR = 0.7
CERTEZA_PARA_SAIR = 0.7  # a palavra de que o Whisper não duvidou só sai se for uma letra solta
VOZ_POR_LETRA = 0.045  # segundos: menos voz do que isto não dá para dizer o que ele escreveu
PALAVRA_MINIMA = 0.03
TROCAS = 2  # palavras da primeira escuta que uma resposta pode trocar

# --- os pontos ---------------------------------------------------------------------------------------------------
PALAVRAS_PARA_MEDIR = 25
PALAVRAS_POR_PONTO = 40  # a fala mais corrida tem um ponto a cada 25
JANELA_CURTA = 14.0
PAUSA_DE_PONTO = 0.3  # segundos
PONTUACAO = ".,;:?!…"
FIM_DE_FRASE = (".", "?", "!", "…", "。", "？", "！")
# O Whisper imita a escrita do que veio antes: com um exemplo pontuado, volta a pontuar. O exemplo gagueja de propósito. Com
# uma frase limpa, ele também limpa a fala e pula o que a pessoa disse pela metade (28% das palavras num vídeo; com estes, 17%).
EXEMPLOS = {
    "pt": 'É, bom. Então, eu, eu estava dizendo que, tipo, a gente tem isso. Né? E aí, assim, a pessoa vem e pergunta: '
          '"Mas é, é de graça?" É, sim.',
    "en": "Um, okay. So, I was, I was saying that, uh, you know, we have this. Right? And then, like, people come, and they "
          'ask: "Is it, is it free?" Yes, it is.',
    "es": "Eh, bueno. Entonces, yo, yo decía que, o sea, tenemos esto. ¿No? Y luego, pues, la gente viene y pregunta: "
          '"¿Es, es gratis?" Sí, lo es.',
    "fr": "Euh, bon. Alors, je, je disais que, tu vois, on a ça. Non ? Et puis, voilà, les gens viennent et demandent : "
          "« C'est, c'est gratuit ? » Oui, ça l'est.",
    "it": 'Eh, allora. Io, io dicevo che, cioè, abbiamo questo. No? E poi, insomma, la gente viene e chiede: "Ma è, è '
          'gratis?" Sì, lo è.',
    "de": 'Äh, gut. Also, ich, ich habe gesagt, dass, na ja, wir das haben. Oder? Und dann, also, kommen die Leute und '
          'fragen: "Ist das, ist das kostenlos?" Ja, ist es.',
    "ca": 'Eh, bé. Doncs, jo, jo deia que, o sigui, tenim això. No? I després, doncs, la gent ve i pregunta: "És, és '
          'gratis?" Sí, ho és.',
    "gl": 'Eh, bo. Entón, eu, eu dicía que, é dicir, temos isto. Non? E logo, pois, a xente vén e pregunta: "É, é de '
          'balde?" Si, é.',
}


def _chave(texto: str) -> str:
    return re.sub(r"[^\w]", "", texto).casefold()


def _chaves(palavras: Sequence[Palavra]) -> list[str]:
    return [_chave(p.texto) for p in palavras]


def _fecha(texto: str) -> bool:
    return texto.rstrip("\"'”’»)]").endswith(FIM_DE_FRASE)


def ouvinte(modelo, video: str, idioma: str, lotes: Sequence[int]) -> Ouvir:
    """Como ouvir janelas soltas do vídeo com o modelo que já está na memória. `lotes`: quantas de cada vez, e com menos
    quando falta memória."""

    def ouvir(janelas: list[Janela], exemplo: str = "") -> Blocos:
        for lote in lotes:
            try:
                return _nas_janelas(modelo, video, idioma, lote, janelas, exemplo)
            except (RuntimeError, MemoryError):
                if lote == lotes[-1]:
                    raise
        return [[] for _ in janelas]

    return ouvir


def _nas_janelas(modelo, video: str, idioma: str, lote: int, janelas: list[Janela], exemplo: str) -> Blocos:
    """O faster-whisper para com erro quando as janelas de um pedido, que se cruzam, somam mais que o som inteiro. É o que
    acontece num vídeo de meio minuto: ali elas vão em mais de um pedido."""
    amostras = getattr(modelo, "amostras", None)
    inteiro = len(amostras(video)) / som.TAXA if amostras else float("inf")
    grupos: list[list[Janela]] = []
    for a, b in janelas:
        if grupos and sum(y - x for x, y in grupos[-1]) + b - a < inteiro:
            grupos[-1].append((a, b))
        else:
            grupos.append([(a, b)])
    return [bloco for grupo in grupos for bloco in _num_pedido(modelo, video, idioma, lote, grupo, exemplo)]


def _num_pedido(modelo, video: str, idioma: str, lote: int, janelas: list[Janela], exemplo: str) -> Blocos:
    opcoes = {"initial_prompt": exemplo} if exemplo else {}
    segmentos, _ = modelo.transcribe(
        video, language=idioma, word_timestamps=True, vad_filter=False, batch_size=lote,
        clip_timestamps=[{"start": a, "end": b} for a, b in janelas], **opcoes)
    saida: Blocos = [[] for _ in janelas]
    for s in segmentos:
        comeco = s.seek / 100  # o da janela; o do segmento é o da primeira palavra
        dono = min(range(len(janelas)), key=lambda i: abs(janelas[i][0] - comeco))
        saida[dono] += pedacos.juntar(
            [Palavra(p.word, p.start, p.end, certeza=getattr(p, "probability", 1.0)) for p in s.words], idioma)
    return saida


# --- a fala que sumiu e a palavra partida -------------------------------------------------------------------------


def _voz(escuta: Escuta, de: float, ate: float) -> float:
    return sum(b - a for a, b in escuta.vozes(de, ate)) if ate > de else 0.0


def _emendas(blocos: Blocos) -> set[int]:
    """A última palavra de cada bloco, na conta do episódio inteiro."""
    achadas, total = set(), 0
    for bloco in blocos:
        total += len(bloco)
        achadas.add(total - 1)
    return achadas


def suspeitas(blocos: Blocos, escuta: Escuta, voz_minima: float = VOZ_MINIMA) -> list[int]:
    """Depois de quais palavras (na conta do episódio inteiro) pode faltar fala: uma pausa com voz dentro, ou dois
    pedaços colados no meio de uma palavra."""
    palavras, emendas = [p for bloco in blocos for p in bloco], _emendas(blocos)
    achadas = []
    for i, (antes, depois) in enumerate(zip(palavras, palavras[1:])):
        pausa = depois.inicio - antes.fim
        if pausa > PAUSA_SUSPEITA:
            if _voz(escuta, antes.fim + BEIRA, depois.inicio - BEIRA) >= voz_minima:
                achadas.append(i)
        elif i in emendas and not any(b - a >= RESPIRO for a, b in escuta.vazios(antes.fim, depois.inicio)):
            achadas.append(i)
    return achadas


def _janelas_da_pausa(de: float, ate: float, fim: float, contexto: tuple[float, float]) -> list[Janela]:
    """A pausa com a fala dos dois lados; uma pausa comprida vira várias janelas."""
    de, ate = max(0.0, de - contexto[0]), min(fim, ate + contexto[1])
    quantas = max(1, int(-(-(ate - de) // JANELA_MAXIMA)))
    passo = (ate - de) / quantas
    return [(de + k * passo, de + (k + 1) * passo) for k in range(quantas)]


@dataclass
class Achado:
    """O que a segunda escuta diz de uma pausa. Tudo vazio: ela ouviu o mesmo que a primeira."""

    entram: list[Palavra] = field(default_factory=list)
    saem_antes: int = 0  # quantas palavras, da pausa para trás, foram ouvidas pela metade
    saem_depois: int = 0
    antes: str = ""  # como ela escreveu a palavra que fica antes e a que fica depois: o ponto e a maiúscula mudam de lugar
    depois: str = ""


def encaixar(
    antes: Sequence[Palavra], depois: Sequence[Palavra], ouvidas: Sequence[Palavra], voz: float, na_emenda: bool = False,
) -> Achado | None:
    """O que a segunda escuta achou entre `antes` e `depois`. Só `na_emenda` de dois pedaços uma palavra pode ter saído
    partida, e só ali uma escuta corrige a outra.

    None quando não dá para confiar: a fala conhecida não voltou igual dos dois lados, o Whisper está na dúvida, ou não
    há voz bastante para o que ele escreveu."""
    velhas, novas = _chaves([*antes, *depois]), _chaves(ouvidas)
    meio = len(antes)
    a1, b1, a2, b2 = 0, 0, len(velhas), len(novas)  # a primeira escuta de a1 a a2 virou a segunda de b1 a b2
    iguais_antes = iguais_depois = 0
    for a, b, n in SequenceMatcher(None, velhas, novas, autojunk=False).get_matching_blocks()[:-1]:
        if a < meio < a + n:
            return Achado()
        if a + n <= meio:
            a1, b1, iguais_antes = a + n, b + n, iguais_antes + n
        else:
            a2, b2 = min(a2, a), min(b2, b)
            iguais_depois += n
    if iguais_antes < min(2, len(antes)) or iguais_depois < min(2, len(depois)):
        return None
    saem, entram = [*antes, *depois][a1:a2], list(ouvidas[b1:b2])
    if not entram:
        return None if saem else Achado()
    certeza = sum(p.certeza for p in entram) / len(entram)
    if certeza < CERTEZA_PARA_ENTRAR or any(p.fim - p.inicio < 0.02 for p in entram):
        return None
    if saem:
        letra_solta = any(len(k) == 1 and not k.isdigit() for k in _chaves(saem))
        duvida = min(p.certeza for p in saem) < min(CERTEZA_PARA_SAIR, certeza)
        if not na_emenda or len(saem) > TROCAS or len(entram) < len(saem) or not (letra_solta or duvida):
            return None
    elif voz < sum(len(_chave(p.texto)) for p in entram) * VOZ_POR_LETRA:
        return None
    return Achado(entram, meio - a1, a2 - meio, ouvidas[b1 - 1].texto, ouvidas[b2].texto)


def _entre(entram: list[Palavra], de: float, ate: float) -> list[Palavra]:
    """As palavras novas dentro do espaço que há para elas, em ordem."""
    tempos, piso = [], de
    for p in entram:
        inicio = min(max(p.inicio, piso), ate)
        piso = min(max(p.fim, inicio), ate)
        tempos.append((inicio, piso))
    if any(b - a < PALAVRA_MINIMA for a, b in tempos):  # os tempos das duas escutas não se encaixam: divide por igual
        passo = (ate - de) / len(entram)
        tempos = [(de + k * passo, de + (k + 1) * passo) for k in range(len(entram))]
    return [replace(p, inicio=round(a, 3), fim=round(b, 3)) for p, (a, b) in zip(entram, tempos)]


def _achados(palavras: Sequence[Palavra], onde: Sequence[int], emendas: set[int], escuta: Escuta, ouvir: Ouvir,
             contexto: tuple[float, float]) -> dict[int, Achado]:
    """O que se ouve depois de cada palavra de `onde`; ficam de fora as respostas em que não dá para confiar."""
    grupos = [_janelas_da_pausa(palavras[i].fim, palavras[i + 1].inicio, escuta.fim, contexto) for i in onde]
    respostas = iter(ouvir([j for grupo in grupos for j in grupo], "") if grupos else [])
    achados = {}
    for i, grupo in zip(onde, grupos):
        ouvidas = [p for _ in grupo for p in next(respostas)]
        antes = [p for p in palavras[max(0, i - 40):i + 1] if p.inicio >= grupo[0][0]] or [palavras[i]]
        depois = [p for p in palavras[i + 1:i + 41] if p.fim <= grupo[-1][1]] or [palavras[i + 1]]
        achado = encaixar(antes, depois, ouvidas, _voz(escuta, palavras[i].fim, palavras[i + 1].inicio), i in emendas)
        if achado is not None:
            achados[i] = achado
    return achados


def _concordam(um: Achado, outro: Achado | None) -> bool:
    if outro is None or (um.saem_antes, um.saem_depois) != (outro.saem_antes, outro.saem_depois):
        return False
    return SequenceMatcher(None, _chaves(um.entram), _chaves(outro.entram), autojunk=False).ratio() >= CONCORDAM


def _confirmado(achado: Achado, outros: Sequence[Achado | None]) -> bool:
    """Outra escuta trouxe as mesmas palavras, e nenhuma das que concordam ficou na dúvida."""
    iguais = [outro for outro in outros if _concordam(achado, outro)]
    return bool(iguais) and all(fracao(a.entram) <= DUVIDA_ACEITA for a in [achado, *iguais])


def completar(blocos: Blocos, escuta: Escuta, ouvir: Ouvir, voz_minima: float = VOZ_MINIMA) -> tuple[Blocos, list[Janela]]:
    """Os blocos com a fala que faltava, e as pausas em que não havia palavra nenhuma. O que faltava só entra depois de
    ouvido outra vez, em outra janela, com as mesmas palavras."""
    onde = suspeitas(blocos, escuta, voz_minima)
    if not onde:
        return blocos, []
    palavras, emendas = [p for bloco in blocos for p in bloco], _emendas(blocos)
    dono = [k for k, bloco in enumerate(blocos) for _ in bloco]
    achados = _achados(palavras, onde, emendas, escuta, ouvir, CONTEXTO)
    vazias = [(round(palavras[i].fim, 3), round(palavras[i + 1].inicio, 3)) for i, a in achados.items() if not a.entram]
    novidades = [i for i, a in achados.items() if a.entram]
    outras = [_achados(palavras, novidades, emendas, escuta, ouvir, contexto) for contexto in OUTROS_CONTEXTOS]
    fora: set[int] = set()
    novas: dict[int, list[Palavra]] = {}
    for i in novidades:
        achado = achados[i]
        a, b = i - achado.saem_antes, i + 1 + achado.saem_depois  # as duas vizinhas que ficam
        if not _confirmado(achado, [outra.get(i) for outra in outras]) or fora & set(range(a, b + 1)):
            continue
        fora |= set(range(a + 1, b))
        palavras[a] = replace(palavras[a], texto=achado.antes)
        palavras[b] = replace(palavras[b], texto=achado.depois)
        novas[i] = _entre(achado.entram, palavras[a].fim, palavras[b].inicio)
    saida: Blocos = [[] for _ in blocos]
    for i, p in enumerate(palavras):
        if i not in fora:
            saida[dono[i]].append(p)
        saida[dono[i]] += novas.get(i, [])
    return saida, vazias


# --- os pontos que faltam ----------------------------------------------------------------------------------------


def sem_pontos(palavras: Sequence[Palavra]) -> bool:
    return len(palavras) >= PALAVRAS_PARA_MEDIR and sum(_fecha(p.texto) for p in palavras) * PALAVRAS_POR_PONTO < len(palavras)


def _faixas_sem_pontos(bloco: Sequence[Palavra]) -> list[tuple[int, int]]:
    """Os pedaços do bloco com mais de `PALAVRAS_POR_PONTO` palavras sem nenhum ponto: (primeira, depois da última)."""
    saida, de = [], 0
    for i, p in enumerate(bloco):
        if _fecha(p.texto) or i == len(bloco) - 1:
            if i + 1 - de > PALAVRAS_POR_PONTO:
                saida.append((de, i + 1))
            de = i + 1
    return saida


def _dividir(palavras: Sequence[Palavra], de: int, ate: int, maximo: float) -> list[tuple[int, int]]:
    """Em janelas de até `maximo` segundos, cortadas na maior pausa da segunda metade."""
    saida = []
    while de < ate:
        j = de + 1
        while j < ate and palavras[j].fim - palavras[de].inicio <= maximo:
            j += 1
        if j < ate:
            meio = [k for k in range(de + 1, j + 1) if palavras[k - 1].fim - palavras[de].inicio > maximo / 2] or [j]
            j = max(meio, key=lambda k: palavras[k].inicio - palavras[k - 1].fim)
        saida.append((de, j))
        de = j
    return saida


def copiar_pontos(bloco: Sequence[Palavra], de: int, ate: int, ouvidas: Sequence[Palavra]) -> list[Palavra]:
    """O bloco com os pontos e as maiúsculas que a outra escuta pôs nas palavras de `de` a `ate`, onde as duas concordam.

    Com um exemplo de escrita, o Whisper pontua bem e pula frases inteiras. Por isso daqui nenhuma palavra entra nem sai, e
    não vale o ponto que ele pôs na frente de um pedaço que pulou, nem o que pôs só porque a janela acabou."""
    saida, pares = list(bloco), {}
    chaves, outras = _chaves(bloco[de:ate]), _chaves(ouvidas)
    for a, b, n in SequenceMatcher(None, chaves, outras, autojunk=False).get_matching_blocks():
        pares.update({de + a + k: b + k for k in range(n)})
    for i, j in pares.items():
        antiga, nova = bloco[i].texto, ouvidas[j].texto
        if not outras[j]:
            continue
        if i + 1 == ate or j + 1 == len(ouvidas):
            seguida = i + 1 == len(bloco) or bloco[i + 1].inicio - bloco[i].fim >= PAUSA_DE_PONTO
        else:
            seguida = pares.get(i + 1) == j + 1
        if not seguida:
            nova = nova.rstrip(PONTUACAO) + antiga[len(antiga.rstrip(PONTUACAO)):]
        # A maiúscula de começo de frase só vale se a frase de antes também acabou aqui.
        if (j == 0 or _fecha(ouvidas[j - 1].texto)) and i > 0 and not _fecha(saida[i - 1].texto):
            nova = _com_a_caixa_de(nova, antiga)
        saida[i] = replace(bloco[i], texto=nova)
    return saida


def _com_a_caixa_de(texto: str, antiga: str) -> str:
    letra, outra = re.search(r"\w", texto), re.search(r"\w", antiga)
    if not letra or not outra or not outra.group().islower() or re.match(r"I\b", texto[letra.start():]):  # o "I" do inglês
        return texto
    return texto[:letra.start()] + letra.group().lower() + texto[letra.end():]


def pontuar(blocos: Blocos, idioma: str, ouvir: Ouvir) -> Blocos:
    """Os blocos sem pontuação, ouvidos de novo. Primeiro só ouvindo o mesmo trecho inteiro, o que basta quando foi azar de
    um pedaço; depois com um exemplo de escrita; e, no que ainda faltar, em janelas curtas."""
    saida = [list(bloco) for bloco in blocos]
    exemplo = EXEMPLOS.get(idioma, "")
    ruins = [k for k, bloco in enumerate(saida) if sem_pontos(bloco)]
    voltas = [(JANELA_MAXIMA, exemplo), (JANELA_CURTA, exemplo)] if exemplo else []
    if not exemplo or len(ruins) * 2 < len(saida):
        voltas.insert(0, (JANELA_MAXIMA, ""))
    for maximo, escrita in voltas:
        janelas = [(k, i, j) for k in ruins for de, ate in _faixas_sem_pontos(saida[k])
                   for i, j in _dividir(saida[k], de, ate, maximo)]
        if not janelas:
            break
        tempos = [(max(0.0, saida[k][i].inicio - 0.15), saida[k][j - 1].fim + 0.25) for k, i, j in janelas]
        for (k, i, j), ouvidas in zip(janelas, ouvir(tempos, escrita)):
            saida[k] = copiar_pontos(saida[k], i, j, ouvidas)
    return saida
