"""Que palavra foi dita com mais força: no máximo uma a cada 8 segundos ganha destaque na legenda.

A escolha é medida no áudio, e não adivinhada pelo texto. Cada palavra tem o volume e o tom comparados com os da
própria pessoa que fala; ganha destaque a que mais sobe acima do normal dela, quando sobe o bastante. Numa fala sem
variação, nenhuma palavra é destacada.
"""

import math
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from esteira import idiomas
from esteira.legenda import _chave
from esteira.limpeza import remapear
from esteira.midia import ErroMidia, binario
from esteira.modelos import Cue, Palavra
from esteira.quebra import chave

TAXA = 16000
INTERVALO = 8.0  # s entre duas palavras destacadas
MINIMO = 1.7  # desvios acima do normal da pessoa
PESO_DO_TOM = 0.7
LETRAS_MINIMAS = 4
DURACAO_MINIMA = 0.16
AMOSTRA_MINIMA = 12  # palavras medidas da mesma voz para dizer o que é normal
TOM_MINIMO, TOM_MAXIMO = 70.0, 400.0  # Hz, de voz falada
QUADRO, PASSO = 640, 160  # amostras: 40 ms a cada 10 ms


@dataclass(frozen=True)
class Medida:
    volume: float  # dB
    tom: float | None  # semitons sobre 100 Hz; None: a palavra não tem vogal que se meça


def ler_audio(video: Path, inicio: float, fim: float):
    """O som do trecho em 16 kHz mono, como vetor de -1 a 1."""
    import numpy as np

    comando = [
        binario("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{inicio:.3f}", "-t", f"{max(0.0, fim - inicio):.3f}",
        "-i", str(video), "-vn", "-ac", "1", "-ar", str(TAXA), "-f", "f32le", "-",
    ]
    feito = subprocess.run(comando, capture_output=True, check=False)
    if feito.returncode != 0:
        raise ErroMidia(f"não consegui ler o áudio: {feito.stderr.decode('utf-8', 'replace')[-200:]}")
    return np.frombuffer(feito.stdout, dtype=np.float32)


def _quadros(som):
    import numpy as np

    if len(som) < QUADRO:
        return np.empty((0, QUADRO), dtype=np.float32)
    return np.lib.stride_tricks.sliding_window_view(som, QUADRO)[::PASSO]


def _tons(quadros) -> list[float]:
    """O tom de cada quadro com voz, em Hz, pelo pico da autocorrelação."""
    import numpy as np

    if not len(quadros):
        return []
    centrados = (quadros - quadros.mean(axis=1, keepdims=True)) * np.hanning(QUADRO)
    espectro = np.fft.rfft(centrados, 2 * QUADRO)
    correlacao = np.fft.irfft(np.abs(espectro) ** 2)[:, :QUADRO]
    menor, maior = int(TAXA / TOM_MAXIMO), int(TAXA / TOM_MINIMO)
    atrasos = menor + np.argmax(correlacao[:, menor:maior], axis=1)
    altura = correlacao[np.arange(len(quadros)), atrasos] / np.maximum(correlacao[:, 0], 1e-9)
    return [TAXA / a for a, h in zip(atrasos, altura) if h > 0.4]


def medir(som, de: float, ate: float) -> Medida | None:
    """O volume e o tom entre dois instantes de `som` (segundos a partir do começo dele)."""
    import numpy as np

    quadros = _quadros(som[max(0, int(de * TAXA)):max(0, int(ate * TAXA))])
    if not len(quadros):
        return None
    forca = np.sqrt((quadros ** 2).mean(axis=1))
    volume = 20 * math.log10(max(float(np.percentile(forca, 80)), 1e-5))
    tons = _tons(quadros[forca > 0.25 * forca.max()])
    return Medida(volume, 12 * math.log2(float(np.median(tons)) / 100) if len(tons) >= 4 else None)


def _desvios(valores: dict[int, float]) -> dict[int, float]:
    """Quantos desvios cada valor está acima do normal, com mediana e quartis: um grito não muda o normal."""
    import numpy as np

    if len(valores) < AMOSTRA_MINIMA:
        return {}
    lista = np.array(list(valores.values()))
    q1, meio, q3 = np.percentile(lista, [25, 50, 75])
    espalha = max(float(q3 - q1) / 1.35, 0.8)  # numa voz quase constante, um tiquinho não é ênfase
    return {k: (v - float(meio)) / espalha for k, v in valores.items()}


def pontuar(palavras: Sequence[Palavra], medidas: Sequence[Medida | None]) -> dict[int, float]:
    """O quanto cada palavra saiu do normal de quem a disse."""
    notas: dict[int, float] = {}
    for voz in {p.voz for p in palavras}:
        da_voz = [k for k, p in enumerate(palavras) if p.voz == voz and medidas[k] is not None]
        volumes = _desvios({k: medidas[k].volume for k in da_voz})
        tons = _desvios({k: medidas[k].tom for k in da_voz if medidas[k].tom is not None})
        for k, volume in volumes.items():
            notas[k] = volume + PESO_DO_TOM * max(0.0, min(tons.get(k, 0.0), 3.0))
    return notas


def _serve(palavras: Sequence[Palavra], k: int, idioma: str) -> bool:
    palavra = palavras[k]
    lista, texto = idiomas.quebra(idioma), chave(palavra.texto)
    if palavra.fim - palavra.inicio < DURACAO_MINIMA:
        return False
    if k and (chave(palavras[k - 1].texto), texto) in lista.pares:
        return False  # "you know", "às vezes": expressão feita não é a palavra forte da frase
    if any(c.isdigit() for c in texto):
        return True
    comuns = lista.presas | lista.penduradas | lista.abrem | lista.interjeicoes
    return len(texto) >= LETRAS_MINIMAS and texto not in comuns


def escolher(palavras: Sequence[Palavra], medidas: Sequence[Medida | None], idioma: str) -> list[int]:
    """As posições das palavras com destaque, da mais forte para a mais fraca, com INTERVALO entre elas."""
    notas = pontuar(palavras, medidas)
    candidatas = sorted((k for k, n in notas.items() if n >= MINIMO and _serve(palavras, k, idioma)),
                        key=lambda k: notas[k], reverse=True)
    escolhidas: list[int] = []
    for k in candidatas:
        if all(abs(palavras[k].inicio - palavras[e].inicio) >= INTERVALO for e in escolhidas):
            escolhidas.append(k)
    return sorted(escolhidas)


def destacar(cues: list[Cue], instantes: Sequence[tuple[str, float]]) -> list[Cue]:
    """Marca nas telas as palavras (texto, segundo do corte). A palavra que aparece antes na mesma tela não serve:
    a legenda acende a primeira que encontra."""
    resultado = []
    for cue in cues:
        textos = [_chave(p) for linha in cue.linhas for p in linha.split()]
        destaque = None
        for texto, t in instantes:
            alvo = _chave(texto)
            if not alvo or not cue.palavras or len(cue.palavras) != len(textos) or alvo not in textos:
                continue
            if abs(cue.palavras[textos.index(alvo)][0] - t) < 0.05:
                destaque = " ".join(linha for linha in cue.linhas).split()[textos.index(alvo)].strip(".,;:!?…\"“”'()")
        resultado.append(replace(cue, destaque=destaque) if destaque else cue)
    return resultado


def marcar(
    cues: list[Cue], palavras: Sequence[Palavra], faixas: list[tuple[float, float]], video: Path, idioma: str,
    ler=ler_audio,
) -> list[Cue]:
    """As telas do corte com as palavras de ênfase marcadas. `palavras`: as do trecho, no tempo do episódio."""
    if not palavras or not faixas:
        return cues
    inicio, fim = faixas[0][0], faixas[-1][1]
    som = ler(video, inicio, fim)
    medidas = [medir(som, p.inicio - inicio, p.fim - inicio) for p in palavras]
    instantes = []
    for k in escolher(palavras, medidas, idioma):
        t = remapear(palavras[k].inicio, faixas)
        if t is not None:
            instantes.append((palavras[k].texto, t))
    return destacar(cues, instantes)

