"""Onde emendar o áudio de uma frase tirada: o silêncio mais próximo de cada ponta.

O tempo das palavras vem da transcrição e erra alguns centésimos: cortar nele come o fim de uma palavra ou deixa o começo
de outra. Aqui o volume é medido em volta da fronteira e o corte cai na pausa de verdade.
"""

import math
import tempfile
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from esteira.limpeza import PAUSA_MANTIDA
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.modelos import Palavra

BLOCO = 0.01  # segundos por medida
PERTO = 0.25  # até quanto dentro da palavra que fica se procura o silêncio: é o erro comum da transcrição
CURTO = 3  # blocos: menos que isto é a passagem de uma sílaba, não uma pausa
PISO_DB = -96.0
SOLTO_DB = 8.0  # acima do ponto mais quieto ainda conta como silêncio
FUNDO_DB = 12.0  # o silêncio precisa ficar pelo menos isto abaixo da fala em volta

Medir = Callable[[Path, float, float], list[float]]


@dataclass(frozen=True)
class Emenda:
    de: float
    ate: float


def medir_volume(video: Path, de: float, ate: float) -> list[float]:
    """O volume (dB) de cada BLOCO entre `de` e `ate`."""
    import numpy as np

    with tempfile.TemporaryDirectory(prefix="clipline-emenda-") as pasta:
        arquivo = Path(pasta) / "trecho.wav"
        executar_ffmpeg(["-ss", f"{de:.3f}", "-t", f"{ate - de:.3f}", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
                         "-c:a", "pcm_s16le", str(arquivo)])
        with wave.open(str(arquivo)) as som:
            amostras = np.frombuffer(som.readframes(som.getnframes()), dtype="<i2").astype(float) / 32768
            tamanho = int(som.getframerate() * BLOCO)
    blocos = amostras[: len(amostras) // tamanho * tamanho].reshape(-1, tamanho)
    return [20 * math.log10(v) if v > 0 else PISO_DB for v in np.sqrt((blocos**2).mean(axis=1))]


def silencio_perto(volumes: list[float], inicio: float, alvo: float) -> tuple[float, float] | None:
    """O silêncio (começo, fim) mais próximo do `alvo`, dado o volume a partir de `inicio`. None: a fala não para ali."""
    if not volumes:
        return None
    ordem = sorted(volumes)
    quieto, fala = max(ordem[0], PISO_DB), ordem[-CURTO] if len(ordem) >= CURTO else ordem[-1]
    if fala - quieto < FUNDO_DB:
        return None
    # Um zero digital no meio não pode fazer o ruído da sala parecer fala.
    limite = max(quieto + SOLTO_DB, min(fala - FUNDO_DB, -60.0))
    trechos, aberto = [], None
    for i, volume in enumerate([*volumes, 0.0]):
        if volume <= limite and i < len(volumes):
            aberto = i if aberto is None else aberto
        elif aberto is not None:
            if i - aberto >= CURTO:
                trechos.append((inicio + aberto * BLOCO, inicio + i * BLOCO))
            aberto = None
    return min(trechos, key=lambda t: max(t[0] - alvo, alvo - t[1], 0.0), default=None)


def _meio(palavra: Palavra) -> float:
    return (palavra.inicio + palavra.fim) / 2


def _ponta(video: Path, medir: Medir, de: float, ate: float, alvo: float) -> tuple[float, float] | None:
    try:
        return silencio_perto(medir(video, de, ate), de, alvo) if ate - de > CURTO * BLOCO else None
    except (ErroMidia, OSError, ValueError, EOFError, wave.Error):
        return None  # sem conseguir ouvir, vale o tempo da transcrição


def achar(video: Path, antes: Palavra | None, primeira: Palavra, ultima: Palavra, depois: Palavra | None,
          medir: Medir = medir_volume) -> Emenda:
    """O que cortar para tirar de `primeira` a `ultima`. Guarda de cada lado metade da pausa que a limpeza mantém e nunca
    passa do meio de uma palavra: a que fica continua inteira na legenda, e a que sai não deixa resto."""
    folga = PAUSA_MANTIDA / 2
    de, ate = primeira.inicio, ultima.fim
    if antes is not None:
        limite = max(antes.fim - PERTO, _meio(antes))
        silencio = _ponta(video, medir, limite, _meio(primeira), antes.fim)
        de = silencio[0] + min(folga, (silencio[1] - silencio[0]) / 2) if silencio else min(antes.fim + folga, (antes.fim + primeira.inicio) / 2)
        de = min(max(de, limite), _meio(primeira) - BLOCO)
    if depois is not None:
        limite = min(depois.inicio + PERTO, _meio(depois))
        silencio = _ponta(video, medir, _meio(ultima), limite, depois.inicio)
        ate = silencio[1] - min(folga, (silencio[1] - silencio[0]) / 2) if silencio else max(depois.inicio - folga, (ultima.fim + depois.inicio) / 2)
        ate = max(min(ate, limite), _meio(ultima) + BLOCO)
    return Emenda(round(de, 3), round(ate, 3))
