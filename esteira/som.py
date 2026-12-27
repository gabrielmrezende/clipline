"""O som do vídeo para as máquinas ouvirem: 16 kHz, um canal só, sem estourar e sem um canal anular o outro.

O Opus e o AAC guardam som acima do limite dos arquivos comuns. Uma entrevista real chegou a +14 dB: convertida direto, a voz
virava ruído, e a transcrição trocava uma palavra em cada oito. Aqui a conta é feita com folga e só depois o volume desce.
"""

import subprocess
import wave
from pathlib import Path

from esteira.midia import ErroMidia, binario

TAXA = 16000
BLOCO = 20 * TAXA  # amostras lidas de cada vez: um episódio de 3 h nunca fica inteiro em dois canais na memória
ANULADO = 0.2  # parte do volume do lado mais alto: com menos do que isto na soma, um canal está invertido
TOPO = 0.9


def _um_canal(bloco):
    """A média dos dois lados ou, quando um anula o outro, o mais alto."""
    import numpy as np

    media = bloco.mean(axis=1)
    lados = np.sqrt((bloco.astype(np.float64) ** 2).mean(axis=0))
    if lados.max() > 1e-4 and lados.min() > lados.max() / 2 and np.sqrt((media.astype(np.float64) ** 2).mean()) < ANULADO * lados.max():
        return bloco[:, int(lados.argmax())]
    return media


def ler(video: Path, inicio: float = 0.0, duracao: float | None = None):
    """Vetor de -1 a 1 (float32)."""
    import numpy as np

    trecho = [*(["-ss", f"{inicio:.3f}"] if inicio else []), *(["-t", f"{duracao:.3f}"] if duracao is not None else [])]
    comando = [binario("ffmpeg"), "-v", "error", "-nostdin", *trecho, "-i", str(video),
               "-vn", "-ac", "2", "-ar", str(TAXA), "-f", "f32le", "-"]
    partes = []
    try:
        with subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as processo:
            while dados := processo.stdout.read(BLOCO * 8):
                partes.append(_um_canal(np.frombuffer(dados[:len(dados) // 8 * 8], np.float32).reshape(-1, 2)))
    except OSError as erro:
        raise ErroMidia(f"não consegui ler o som de {video}: {erro}") from None
    if processo.returncode != 0 or not partes:
        raise ErroMidia(f"não consegui ler o som de {video}")
    som = np.concatenate(partes)
    pico = float(np.abs(som).max(initial=0.0))
    return som * (TOPO / pico) if pico > 1 else som


def gravar(video: Path, destino: Path, inicio: float = 0.0, duracao: float | None = None) -> None:
    """O mesmo, num .wav de 16 bits."""
    import numpy as np

    som = ler(video, inicio, duracao)
    with wave.open(str(destino), "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(TAXA)
        arquivo.writeframes((np.clip(som, -1, 1) * 32767).astype(np.int16).tobytes())
