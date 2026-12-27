"""Dois arquivos que gravaram o mesmo momento: em que ponto de um está o som do outro.

Compara onde o volume de cada faixa de frequência sobe, e não a onda: vale para dois celulares na mesma sala, para a
gravação da chamada e a do microfone, e para o mesmo som com outro volume. Sem um pico que se destaque, a resposta é
"não sei", e quem chamou começa os dois juntos."""

import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from esteira.midia import ErroMidia, binario

TAXA = 8000
PASSO = 80  # 10 ms
JANELA = 256
FAIXAS = 14  # de frequência, de 120 a 3800 Hz
MAXIMO_S = 45 * 60  # memória: acima disto, o começo basta para achar
JUNTOS_S = 4.0  # o mínimo que os dois precisam ter em comum
JUNTOS_PARTE = 0.25  # e desta parte do mais curto: um pedacinho sempre encontra par por acaso
DESTAQUE_MINIMO = 1.8  # quantas vezes o melhor encaixe é melhor que o segundo
SEMELHANCA_MINIMA = 0.07
BLOCO_S = 0.1  # o passo em que o volume dos dois é comparado
ALGUEM_DB = -18.0  # abaixo da voz do dono do microfone: menos que isto é silêncio
FORTE_DB = -10.0  # para comparar os dois microfones, só o que passa do chiado de uma sala barulhenta
MESMO_SOM_DB = 7.0  # variando menos que isto, os dois ouviram a mesma coisa, e tocar os dois faria eco


@dataclass(frozen=True)
class Encontro:
    deslocamento: float = 0.0  # o instante t do primeiro é t + deslocamento no segundo
    certeza: float = 0.0  # 0 a 1; abaixo de 0,5 não vale
    mesmo_som: bool = False
    vantagens: tuple[float, ...] = field(default=(), compare=False, repr=False)

    @property
    def vale(self) -> bool:
        return self.certeza >= 0.5

    def vantagem(self, de: float, ate: float) -> float:
        """Quantos dB o som está mais perto do primeiro microfone que do segundo, num trecho do primeiro."""
        daqui = self.vantagens[max(0, int(de / BLOCO_S)):max(0, int(ate / BLOCO_S)) + 1]
        return float(np.median(daqui)) if daqui else 0.0


def _ler(arquivo: Path) -> np.ndarray:
    feito = subprocess.run(
        [binario("ffmpeg"), "-v", "error", "-nostdin", "-t", str(MAXIMO_S), "-i", str(arquivo), "-map", "0:a:0", "-ac", "1",
         "-af", f"aresample={TAXA}:async=1:first_pts=0", "-f", "s16le", "-"], capture_output=True, check=False)
    if feito.returncode:
        raise ErroMidia(f"não consegui ler o som de {Path(arquivo).name}")
    return np.frombuffer(feito.stdout, np.int16).astype(np.float32) / 32768


def _marcas(som: np.ndarray) -> np.ndarray:
    """(faixas, passos): onde cada faixa de frequência fica mais forte, a cada 10 ms."""
    passos = max(0, (len(som) - JANELA) // PASSO + 1)
    if passos < 2:
        return np.zeros((FAIXAS, 0), np.float32)
    janela, bordas = np.hanning(JANELA).astype(np.float32), np.geomspace(120, 3800, FAIXAS + 1) / (TAXA / JANELA)
    saida = np.empty((FAIXAS, passos), np.float32)
    for desde in range(0, passos, 20_000):  # aos pedaços: uma hora de som não cabe de uma vez
        ate = min(passos, desde + 20_000)
        quadros = np.lib.stride_tricks.sliding_window_view(som, JANELA)[desde * PASSO:(ate - 1) * PASSO + 1:PASSO]
        forca = np.abs(np.fft.rfft(quadros * janela, axis=1)) ** 2
        for f in range(FAIXAS):
            a = int(bordas[f])
            saida[f, desde:ate] = forca[:, a:max(a + 1, int(bordas[f + 1]))].sum(axis=1)
    # Acima do chiado de cada faixa: o silêncio de um microfone ruim não pode parecer um acontecimento.
    chao = np.percentile(saida, 30, axis=1, keepdims=True) + 1e-7
    saida = np.log1p(saida / chao)
    saida = np.maximum(0, np.diff(saida, axis=1, prepend=saida[:, :1]))
    saida -= saida.mean(axis=1, keepdims=True)
    return saida / (saida.std(axis=1, keepdims=True) + 1e-6)


def _encaixes(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """A semelhança em cada deslocamento: a posição k é b adiantado de k - (passos de a - 1)."""
    tamanho = 1
    while tamanho < a.shape[1] + b.shape[1]:
        tamanho *= 2
    soma = np.zeros(tamanho // 2 + 1, np.complex64)
    for fa, fb in zip(a, b):
        soma += np.conj(np.fft.rfft(fa, tamanho)) * np.fft.rfft(fb, tamanho)
    cru = np.fft.irfft(soma, tamanho)
    ordem = np.concatenate([cru[-(a.shape[1] - 1):], cru[:b.shape[1]]]) / len(a)
    k = np.arange(len(ordem)) - (a.shape[1] - 1)
    comum = np.minimum(a.shape[1], b.shape[1] - k) - np.maximum(0, -k)
    minimo = max(JUNTOS_S * 100, JUNTOS_PARTE * min(a.shape[1], b.shape[1]))
    # Um encaixe de poucos segundos bate por acaso: ele vale menos.
    return np.where(comum >= minimo, ordem / np.sqrt(np.maximum(comum, 1)) / np.sqrt(np.maximum(comum, 1500)), 0)


def _afinar(a: np.ndarray, b: np.ndarray, desloca: float) -> float:
    """O deslocamento com precisão de uma amostra, pela própria onda, nos 20 s mais fortes em comum."""
    k = round(desloca * TAXA)
    de, ate = max(0, -k), min(len(a), len(b) - k)
    tamanho = min(20 * TAXA, ate - de)
    if tamanho < TAXA:
        return desloca
    blocos = range(de, ate - tamanho + 1, TAXA * 5)
    onde = max(blocos, key=lambda i: float(np.abs(a[i:i + tamanho:7]).mean()))
    folga = round(0.06 * TAXA)
    x = a[onde:onde + tamanho]
    y0 = onde + k - folga
    y = np.zeros(tamanho + 2 * folga, np.float32)
    trecho = b[max(0, y0):y0 + len(y)]
    y[max(0, -y0):max(0, -y0) + len(trecho)] = trecho
    n = 1
    while n < len(x) + len(y):
        n *= 2
    cruzada = np.fft.irfft(np.conj(np.fft.rfft(x, n)) * np.fft.rfft(y, n), n)[:2 * folga + 1]
    melhor = int(np.argmax(np.abs(cruzada)))
    parte = y[melhor:melhor + len(x)]
    igual = float(abs(cruzada[melhor]) / (np.linalg.norm(x) * np.linalg.norm(parte) + 1e-9))
    return desloca if igual < 0.12 else (k - folga + melhor) / TAXA


def _volumes(som: np.ndarray, de: int, quantos: int) -> np.ndarray:
    """O volume de cada bloco, em dB."""
    n = round(BLOCO_S * TAXA)
    cheio = np.zeros(quantos * n, np.float32)
    trecho = som[max(0, de):max(0, de + len(cheio))][:len(cheio) - max(0, -de)]
    cheio[max(0, -de):max(0, -de) + len(trecho)] = trecho
    return 20 * np.log10(np.sqrt((cheio.reshape(quantos, n) ** 2).mean(axis=1)) + 1e-6)


def _comparar(a: np.ndarray, b: np.ndarray, desloca: float) -> tuple[bool, tuple[float, ...]]:
    """(os dois ouviram a mesma coisa?, a vantagem do primeiro em cada bloco).

    Dois celulares na mesma mesa ouvem todos por igual. Numa chamada, cada microfone ouve alto só o dono, mesmo quando
    a voz do outro vaza pela caixa de som."""
    quantos = max(1, len(a) // round(BLOCO_S * TAXA))
    inicio = min(quantos - 1, max(0, int(-desloca / BLOCO_S) + 1))
    comum = slice(inicio, max(inicio + 1, int((len(b) / TAXA - desloca) / BLOCO_S)))
    va, vb = _volumes(a, 0, quantos), _volumes(b, round(desloca * TAXA), quantos)
    # O zero de cada um é a voz de quem está perto do microfone.
    va, vb = va - np.percentile(va[comum], 95), vb - np.percentile(vb[comum], 95)
    diferenca = va - vb
    ha_som = np.maximum(va, vb)[comum] > FORTE_DB
    varia = np.percentile(np.abs(diferenca[comum][ha_som]), 80) if ha_som.any() else 99.0
    return bool(varia < MESMO_SOM_DB), tuple(np.round(np.where(np.maximum(va, vb) > ALGUEM_DB, diferenca, 0), 1).tolist())


@lru_cache(maxsize=16)
def _achar(a: str, b: str, _marca: tuple) -> Encontro:
    som_a, som_b = _ler(Path(a)), _ler(Path(b))
    marcas_a, marcas_b = _marcas(som_a), _marcas(som_b)
    if min(marcas_a.shape[1], marcas_b.shape[1]) < JUNTOS_S * 100:
        return Encontro()
    encaixes = _encaixes(marcas_a, marcas_b)
    pico = int(np.argmax(encaixes))
    longe = encaixes.copy()
    longe[max(0, pico - 40):pico + 41] = 0
    destaque = float(encaixes[pico] / max(1e-6, longe.max()))
    if encaixes[pico] < SEMELHANCA_MINIMA or destaque <= 1:
        return Encontro()
    certeza = min(1.0, 0.5 * (destaque - 1) / (DESTAQUE_MINIMO - 1))
    if certeza < 0.5:
        return Encontro(certeza=round(certeza, 3))
    desloca = _afinar(som_a, som_b, (pico - (marcas_a.shape[1] - 1)) * PASSO / TAXA)
    return Encontro(round(desloca, 4), round(certeza, 3), *_comparar(som_a, som_b, desloca))


def achar(a: Path, b: Path) -> Encontro:
    """Onde o som de `a` está em `b`. Sem certeza, `vale` é falso."""
    marca = tuple((d.st_mtime_ns, d.st_size) for d in (Path(a).stat(), Path(b).stat()))
    return _achar(str(a), str(b), marca)
