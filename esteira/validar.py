from collections.abc import Sequence

from esteira import config, fala
from esteira.citacoes import citacoes_falsas
from esteira.modelos import Corte, Palavra
from esteira.musica import CLIMAS_VALIDOS

DURACAO_MIN = 60
DURACAO_MAX = 120
TOLERANCIA = 0.25
INTERVALO_DE_FRASE = 0.7
VOZ_FIRME = 3  # palavras seguidas de cada pessoa: menos do que isto é o tremor da diarização, ou um "aham" no meio


def _termina_frase(palavra: Palavra) -> bool:
    return palavra.texto.rstrip('"”\'').endswith((".", "?", "!"))


def muda_de_voz(palavras: Sequence[Palavra], i: int) -> bool:
    """Outra pessoa toma a palavra em `i`? Com um ponto por perto a resposta é não: a frase acaba no ponto, e a
    diarização erra a troca por uma ou duas palavras."""
    antes, depois = palavras[max(0, i - VOZ_FIRME):i], palavras[i:i + VOZ_FIRME]
    if len(antes) < VOZ_FIRME or len(depois) < VOZ_FIRME or any(_termina_frase(p) for p in [*antes, *depois]):
        return False
    de_antes, de_depois = {p.voz for p in antes}, {p.voz for p in depois}
    return len(de_antes) == len(de_depois) == 1 and de_antes != de_depois and "" not in de_antes | de_depois


def parou(palavras: Sequence[Palavra], i: int) -> bool:
    """Depois da palavra `i` vem uma pausa de frase, ou outra pessoa começa a falar."""
    return palavras[i + 1].inicio - palavras[i].fim > INTERVALO_DE_FRASE or muda_de_voz(palavras, i + 1)


def acaba_frase(palavras: Sequence[Palavra], i: int) -> bool:
    return i + 1 >= len(palavras) or _termina_frase(palavras[i]) or parou(palavras, i)


def validar_trecho(palavras: list[Palavra], corte: Corte, duracao_video: float) -> list[str]:
    problemas: list[str] = []
    if corte.inicio < 0 or corte.fim > duracao_video:
        problemas.append("tempos fora da duração do vídeo")
    minimo, maximo = config.atual().duracao_minima, config.atual().duracao_maxima  # padrão: 60 e 120 (clipline.toml)
    if not minimo <= corte.fim - corte.inicio <= maximo:
        problemas.append(f"duração fora de {minimo:g} a {maximo:g} segundos")
    if corte.clima not in CLIMAS_VALIDOS:
        problemas.append(f"clima fora de {', '.join(CLIMAS_VALIDOS)}")

    indices = [
        i for i, p in enumerate(palavras)
        if p.fim > corte.inicio - TOLERANCIA and p.inicio < corte.fim + TOLERANCIA
    ]
    if not indices:
        return problemas + ["trecho sem palavras na transcrição"]

    if corte.gancho:
        dito = " ".join(palavras[i].texto for i in indices)
        problemas += [f"gancho: {p}" for p in citacoes_falsas(corte.gancho, dito, fala.idioma())]

    primeira = min(indices, key=lambda i: abs(palavras[i].inicio - corte.inicio))
    ultima = min(indices, key=lambda i: abs(palavras[i].fim - corte.fim))
    if abs(palavras[primeira].inicio - corte.inicio) > TOLERANCIA:
        problemas.append("início não bate com uma palavra da transcrição")
    elif primeira > 0 and not acaba_frase(palavras, primeira - 1):
        problemas.append("início no meio da frase")

    if abs(palavras[ultima].fim - corte.fim) > TOLERANCIA:
        problemas.append("fim não bate com uma palavra da transcrição")
    elif not acaba_frase(palavras, ultima):
        problemas.append("fim no meio da frase")
    return problemas
