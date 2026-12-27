"""O trecho do corte ouvido de novo, de outros jeitos, para achar onde a transcrição errou.

A transcrição do episódio ouve cada pedaço uma vez só. Quando ela troca uma palavra, a legenda sai com a frase errada
e às vezes com o sentido contrário. Aqui o mesmo modelo ouve só o trecho do corte mais algumas vezes, e o que muda de
uma escuta para outra é onde ele não tem certeza. Este módulo só aponta os lugares e as versões; quem decide é o
agente (`julgar_escuta.py`).
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from esteira import certeza, idiomas, sentido, som
from esteira.modelos import Palavra
from esteira.pronuncia import nega_com_prefixo

PARTE_QUE_DISCORDA = 0.4  # das escutas, para o lugar virar pergunta: duas de cinco
VIZINHAS = 1  # duas mudanças com até esta quantidade de palavras iguais entre elas são o mesmo lugar
# Certeza média das escutas num "não". Só decide se vale perguntar: em 29 negações medidas, a única errada ("no" por
# "uno") ficou em 0,94, e 9 das 28 certas também ficam abaixo deste limite.
NEGACAO_FIRME = 0.97
PULADAS = 4  # palavras: a escuta que não ouviu nada num trecho deste tamanho pulou o trecho, e não conta
PERDIDA = 6  # palavras: num trecho deste tamanho, a escuta que trocou metade sozinha se perdeu ali, e não conta
ACERTOS_NO_MEIO = 3  # palavras iguais seguidas que a escuta perdida ainda acerta por acaso

VOLUME_DA_FALA, GANHO_MAXIMO = 0.1, 4.0  # nível médio procurado; mais do que 12 dB sobe chiado
SEM_ESPACOS = frozenset({"zh", "ja", "th", "lo", "my", "yue"})  # aqui, nenhuma palavra vem com espaço antes

Mudanca = tuple[int, int, int, int]  # [i1, i2) da transcrição virou [j1, j2) da escuta


@dataclass(frozen=True)
class Versao:
    texto: str
    votos: int  # quantas escutas ouviram isto
    palavras: tuple[Palavra, ...] = ()  # com os tempos do episódio


@dataclass(frozen=True)
class Lugar:
    """Um ponto da fala em que as escutas não combinam, ou em que a transcrição quase não teve certeza."""

    de: int  # posições na transcrição do trecho: [de, ate)
    ate: int
    escrito: str  # vazio: as outras escutas ouviram algo que a transcrição não tem
    versoes: tuple[Versao, ...]  # diferentes do escrito, da mais ouvida para a menos
    iguais: int  # escutas que ouviram o que está escrito
    muda_sentido: bool  # negação ou número diferente em alguma versão
    negacao_incerta: bool = False  # tem um "não" que as escutas ouviram sem firmeza: pode ser outra palavra


# --- comparar duas falas ----------------------------------------------------------------------------------------


def _letras(texto: str) -> str:
    """Sem caixa, acento, espaço nem pontuação: "Passa -se" e "passa-se" são a mesma fala."""
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return re.sub(r"[\W_]", "", "".join(c for c in texto if not unicodedata.combining(c)))


def _fichas(palavras: Sequence[str], idioma: str) -> list[str]:
    numeros = {_letras(nome): str(valor) for nome, valor in idiomas.NUMEROS.get(idioma, {}).items()}
    return [numeros.get(f, f) for f in map(_letras, palavras)]


def _da_frase(texto: str, idioma: str) -> tuple[int, Counter]:
    """O que vira a frase: quantas negações e quais números."""
    # "um", "uno" e "one" são quase sempre artigo ou pronome.
    numeros = Counter(f for f in _fichas(texto.split(), idioma) if any(c.isdigit() for c in f) and f != "1")
    return len(sentido.negacoes(texto, idioma)), numeros


def nega_por_prefixo(a: str, b: str) -> bool:
    """Uma palavra de um é o contrário de uma palavra do outro: "legal" e "ilegal"."""
    x, y = a.split(), b.split()
    return any(nega_com_prefixo(_letras(p), _letras(q)) for p in x for q in y if p not in y and q not in x)


def muda_o_sentido(a: str, b: str, idioma: str) -> bool:
    """Uma negação ou um número que está em um e não está no outro."""
    return _da_frase(a, idioma) != _da_frase(b, idioma) or nega_por_prefixo(a, b)


def mesma_fala(a: str, b: str, idioma: str) -> bool:
    """Igual para quem ouve: só muda a caixa, a pontuação, o acento, o espaço, o algarismo ou um "hum" no meio."""
    soltas = {_letras(h) for h in idiomas.hesitacoes(idioma)}
    x, y = ("".join(f for f in _fichas(t.split(), idioma) if f not in soltas) for t in (a, b))
    return x == y


# --- achar os lugares -------------------------------------------------------------------------------------------


def _texto(palavras: Sequence[Palavra]) -> str:
    return " ".join(p.texto for p in palavras)


def _mudancas(base: list[str], escuta: list[str]) -> list[Mudanca]:
    blocos = SequenceMatcher(None, base, escuta, autojunk=False).get_opcodes()
    return [(i1, i2, j1, j2) for operacao, i1, i2, j1, j2 in blocos if operacao != "equal"]


def _na_escuta(de: int, ate: int, mudancas: list[Mudanca]) -> tuple[int, int]:
    """Onde o trecho [de, ate) da transcrição cai na escuta, com o que ela ouviu a mais nas duas pontas."""
    antes = depois = 0
    for i1, i2, _, j2 in mudancas:
        if i2 < de or i1 < i2 == de:
            antes = j2 - i2
        if i2 <= ate:
            depois = j2 - i2
    return de + antes, ate + depois


def _juntar(trechos: list[tuple[int, int]], todas: list[Mudanca]) -> list[tuple[int, int]]:
    """Os lugares, com as mudanças vizinhas juntas. Nenhum começa nem termina no meio de uma mudança de outra escuta."""
    juntos: list[list[int]] = []
    for de, ate in sorted(trechos):
        for _ in todas:
            partidas = [(i1, i2) for i1, i2, _, _ in todas if i1 < de < i2 or i1 < ate < i2]
            if not partidas:
                break
            de, ate = min(de, *(i for i, _ in partidas)), max(ate, *(i for _, i in partidas))
        if juntos and de <= juntos[-1][1] + VIZINHAS:
            juntos[-1] = [min(juntos[-1][0], de), max(juntos[-1][1], ate)]
        else:
            juntos.append([de, ate])
    return [(de, ate) for de, ate in juntos]


def _onde_se_perdeu(todas: list[list[Mudanca]]) -> list[list[tuple[int, int]]]:
    """De cada escuta, os trechos longos da transcrição que ela trocou quase inteiros e a maioria das outras ouviu como
    está escrito. Um sorteio ruim inventa uma frase, e ela esconderia num ponto enorme a palavra que vale perguntar."""
    trocadas = [{i for i1, i2, _, _ in mudancas for i in range(i1, i2)} for mudancas in todas]
    perdidas: list[list[tuple[int, int]]] = []
    for qual, mudancas in enumerate(todas):
        regioes: list[list[int]] = []
        for i1, i2, _, _ in mudancas:
            if regioes and i1 - regioes[-1][1] <= ACERTOS_NO_MEIO:
                regioes[-1][1] = i2
            else:
                regioes.append([i1, i2])

        def trocou(escuta: set[int], de: int, ate: int) -> bool:
            return 2 * len(escuta & set(range(de, ate))) >= ate - de

        outras = trocadas[:qual] + trocadas[qual + 1:]
        perdidas.append([(de, ate) for de, ate in regioes if ate - de >= PERDIDA and trocou(trocadas[qual], de, ate)
                         and 2 * sum(not trocou(o, de, ate) for o in outras) > len(outras)])
    return perdidas


def _lugar(de: int, ate: int, base: list[Palavra], ouvidas: list[tuple[Palavra, ...]], idioma: str) -> Lugar | None:
    escrito = _texto(base[de:ate])
    if ate - de >= PULADAS and any(ouvidas):
        ouvidas = [o for o in ouvidas if o]
    iguais, versoes = 0, {}
    for palavras in ouvidas:
        if mesma_fala(escrito, _texto(palavras), idioma):
            iguais += 1
        else:
            versoes.setdefault("".join(_fichas([p.texto for p in palavras], idioma)), []).append(palavras)
    achadas = sorted((Versao(_texto(v[0]), len(v), v[0]) for v in versoes.values()), key=lambda v: -v.votos)
    if not achadas:
        return None
    muda = any(muda_o_sentido(escrito, v.texto, idioma) for v in achadas)
    return Lugar(de, ate, escrito, tuple(achadas), iguais, muda)


def comparar(
    base: list[Palavra], escutas: list[list[Palavra]], idioma: str, parte: float = PARTE_QUE_DISCORDA,
) -> list[Lugar]:
    """Os lugares em que vale perguntar, na ordem da fala. Onde o sentido muda, basta uma escuta discordar."""
    fichas = _fichas([p.texto for p in base], idioma)
    por_escuta = [_mudancas(fichas, _fichas([p.texto for p in escuta], idioma)) for escuta in escutas]
    perdidas = _onde_se_perdeu(por_escuta)
    valem = [[m for m in mudancas if not any(de <= m[0] and m[1] <= ate for de, ate in fora)]
             for mudancas, fora in zip(por_escuta, perdidas)]
    diferentes = [(i1, i2) for escuta, mudancas in zip(escutas, valem) for i1, i2, j1, j2 in mudancas
                  if not mesma_fala(_texto(base[i1:i2]), _texto(escuta[j1:j2]), idioma)]
    lugares = []
    for de, ate in _juntar(diferentes, [m for mudancas in valem for m in mudancas]):
        ouvidas = []
        for escuta, mudancas, fora in zip(escutas, por_escuta, perdidas):
            if any(i1 <= ate and de <= i2 for i1, i2 in fora):
                continue
            a, b = _na_escuta(de, ate, mudancas)
            ouvidas.append(tuple(escuta[a:b]))
        lugar = _lugar(de, ate, base, ouvidas, idioma)
        if lugar is None:
            continue
        discordam = sum(v.votos for v in lugar.versoes)
        if lugar.muda_sentido or discordam >= parte * (lugar.iguais + discordam):
            lugares.append(lugar)
    return lugares


def _negacoes_incertas(base: list[Palavra], escutas: list[list[Palavra]], idioma: str) -> set[int]:
    """Onde o "não" escrito pode ser outra palavra ("no estás" era "uno estás"): às vezes todas as escutas repetem o
    erro, e só a certeza delas cai um pouco. Isso não prova o erro. Paga uma pergunta, porque um "não" a mais inverte a
    frase."""
    achadas = set()
    for i, p in enumerate(base):
        if not sentido.negacoes(p.texto, idioma):
            continue
        notas = [o.certeza for escuta in escutas for o in escuta
                 if _letras(o.texto) == _letras(p.texto) and abs(o.inicio - p.inicio) < 1]
        if notas and sum(notas) / len(notas) < NEGACAO_FIRME:
            achadas.add(i)
    return achadas


def duvidosas(base: list[Palavra], escutas: list[list[Palavra]], lugares: list[Lugar], idioma: str) -> list[Lugar]:
    """Os lugares, mais as palavras em que nenhuma escuta mudou nada e mesmo assim vale perguntar: a transcrição quase
    não confiou nela, ou é uma negação ouvida sem firmeza."""
    incertas = _negacoes_incertas(base, escutas, idioma)
    achados = [replace(x, muda_sentido=True, negacao_incerta=True) if incertas & set(range(x.de, x.ate)) else x
               for x in lugares]
    for i, p in enumerate(base):
        if any(x.de <= i < x.ate for x in lugares):
            continue
        if i in incertas or p.certeza < certeza.MUITA_DUVIDA and len(_letras(p.texto)) >= certeza.LETRAS:
            achados.append(Lugar(i, i + 1, p.texto, (), len(escutas), i in incertas, i in incertas))
    return sorted(achados, key=lambda x: (x.de, x.ate))


# --- ouvir ------------------------------------------------------------------------------------------------------


class SemEscuta(Exception):
    """Não deu para ouvir de novo neste computador. A mensagem diz o motivo a quem não programa."""


@dataclass(frozen=True)
class Jeito:
    """Um modo de ouvir o mesmo trecho. O que muda de um para o outro é o que faz o modelo errar diferente."""

    folga: float = 2.0  # segundos ouvidos antes e depois: muda onde o modelo divide a fala
    nivelar: bool = False  # aproxima as partes baixas das altas
    sorteio: float = 0.0  # acima de zero, sorteia entre as palavras prováveis em vez de ficar só com a primeira


# Medido em nove cortes de quatro línguas (docs/conferencia.md): repetindo a busca comum, o modelo repete quase sempre o
# mesmo erro. Sorteando, ele se divide justo nas palavras que não entendeu.
NA_PLACA = (Jeito(nivelar=True), *(Jeito(nivelar=n, sorteio=0.5) for n in (False, True, False, True)))
NO_PROCESSADOR = (Jeito(nivelar=True),)


# Memória livre na placa, em MB, para ouvir um trecho de cada vez: medido em 2,7 a 3,2 GB no large-v3 com int8. A
# transcrição pede mais porque ouve oito pedaços juntos.
MEMORIA_DO_LEVE = 3300


@lru_cache(maxsize=1)
def modos_da_escuta() -> tuple:
    """Só o melhor modelo que está no computador, na placa ou no processador. Um mais fraco que o da transcrição erra
    mais do que ela, e as escutas dele, juntas, ganhariam da palavra certa.

    Uma vez por programa: o modelo carregado ocupa a placa, e a conta seguinte mandaria trocar por um menor."""
    from esteira import pesos, transcrever

    na_placa, na_cpu = transcrever.MODOS, transcrever.MODOS_CPU
    nomes = dict.fromkeys(nome for nome, _, _ in na_placa)
    com_placa = transcrever.cuda_disponivel()
    melhor = next((nome for nome in nomes if pesos.prontos(nome)), (na_placa if com_placa else na_cpu)[0][0])
    livre = transcrever.memoria_livre() if com_placa else None
    memoria = {**transcrever.MEMORIA, ("large-v3", "cuda", "int8_float16"): MEMORIA_DO_LEVE}
    cabem = [m for m in na_placa if m[0] == melhor and (livre is None or memoria[m] <= livre)] if com_placa else []
    return *cabem, (melhor, "cpu", "int8")


@lru_cache(maxsize=1)
def whisper(modo):
    """O modelo, carregado uma vez: a conferência do corte pronto usa o mesmo."""
    from esteira.transcrever import criar_whisper

    return criar_whisper(modo)


def nivelar(ondas):
    """Volume parecido do começo ao fim: a palavra dita baixo no meio de uma frase alta é a que mais se perde."""
    import numpy as np

    passo = som.TAXA // 2
    total = len(ondas) // passo + 1
    volumes = np.array([np.sqrt((ondas[i * passo:(i + 1) * passo].astype(np.float64) ** 2).mean() + 1e-12)
                        if len(ondas[i * passo:(i + 1) * passo]) else 1e-6 for i in range(total)])
    piso = np.percentile(volumes, 60) / 4  # mais baixo do que isto é silêncio, e subir o silêncio só traz chiado
    ganhos = np.clip(VOLUME_DA_FALA / np.maximum(volumes, piso), 1 / GANHO_MAXIMO, GANHO_MAXIMO)
    ganhos = np.convolve(np.pad(ganhos, 1, mode="edge"), np.ones(3) / 3, "valid")
    curva = np.interp(np.arange(len(ondas)), (np.arange(total) + 0.5) * passo, ganhos)
    return np.clip(ondas * curva, -1, 1).astype(np.float32)


def _sem_rotulos(palavras: list[Palavra]) -> list[Palavra]:
    """Sem os nomes de quem fala que o modelo inventa ("LESLIE KENDRICK- That"), mania de legenda de palestra."""
    saida, fila = [], []
    for p in palavras:
        if p.texto.isupper() and len(_letras(p.texto)) > 1:
            fila.append(p)
            if len(fila) > 1 and p.texto.endswith(("-", ":")):
                fila = []
            continue
        saida += fila + [p]
        fila = []
    return saida + fila


def _inteiras(pedacos: Iterable, desvio: float, idioma: str) -> list[Palavra]:
    """As palavras no tempo do episódio. O modelo às vezes parte uma palavra ("s" e "'en"): os pedaços se juntam."""
    palavras: list[Palavra] = []
    for p in pedacos:
        colado = palavras and not p.word.startswith(" ") and idioma not in SEM_ESPACOS
        novo = Palavra(p.word.strip(), round(p.start + desvio, 2), round(p.end + desvio, 2),
                       certeza=getattr(p, "probability", 1.0))
        if colado:
            ultima = palavras[-1]
            palavras[-1] = replace(ultima, texto=ultima.texto + novo.texto, fim=novo.fim,
                                   certeza=min(ultima.certeza, novo.certeza))
        elif novo.texto:
            palavras.append(novo)
    return palavras


def _uma_escuta(modelo, ondas, desvio: float, idioma: str, jeito: Jeito) -> list[Palavra]:
    from esteira.transcrever import sem_inventadas

    ondas = nivelar(ondas) if jeito.nivelar else ondas
    opcoes = {"beam_size": 1, "best_of": 1, "temperature": jeito.sorteio} if jeito.sorteio else {"beam_size": 5}
    trechos, _ = modelo.transcribe(ondas, language=idioma, word_timestamps=True, condition_on_previous_text=False,
                                   **opcoes)
    return _sem_rotulos(sem_inventadas([p for t in trechos for p in _inteiras(t.words or [], desvio, idioma)]))


def _com_modelo(ouvir_com: Callable[[object, Sequence[Jeito]], list[list[Palavra]]]) -> list[list[Palavra]]:
    """Carrega o modelo que cabe na placa e ouve. Sem memória, tenta o modo mais leve."""
    from importlib.util import find_spec

    from esteira.transcrever import _falta_memoria

    if find_spec("faster_whisper") is None:
        raise SemEscuta("o programa que transcreve não está instalado neste computador")
    modos = modos_da_escuta()
    for posicao, modo in enumerate(modos):
        try:
            return ouvir_com(whisper(modo).model, NA_PLACA if modo[1] == "cuda" else NO_PROCESSADOR)
        except (RuntimeError, MemoryError) as erro:
            whisper.cache_clear()
            if posicao == len(modos) - 1 or not _falta_memoria(erro):
                raise SemEscuta(f"o programa que transcreve parou ({' '.join(str(erro).split())[:120]})") from None
    raise SemEscuta("não há como rodar o programa que transcreve")


def ouvir(video: Path, inicio: float, fim: float, idioma: str) -> list[list[Palavra]]:
    """O que cada escuta ouviu entre `inicio` e `fim` do vídeo (com a folga de cada uma), no tempo do vídeo."""
    def todas(modelo, jeitos: Sequence[Jeito]) -> list[list[Palavra]]:
        lidas: dict[float, tuple] = {}
        for folga in {j.folga for j in jeitos}:
            de = max(0.0, inicio - folga)
            lidas[folga] = de, som.ler(video, de, fim + folga - de)
        return [_uma_escuta(modelo, lidas[j.folga][1], lidas[j.folga][0], idioma, j) for j in jeitos]

    return _com_modelo(todas)


def ouvir_ondas(ondas, idioma: str) -> list[str]:
    """Um pedaço curto de som, com o volume como está e nivelado: o que se ouviu de cada jeito."""
    return [_texto(escuta) for escuta in _com_modelo(
        lambda modelo, _: [_uma_escuta(modelo, ondas, 0.0, idioma, Jeito(nivelar=n)) for n in (False, True)])]
