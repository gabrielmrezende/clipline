"""Efeitos de som feitos aqui, por conta: nenhum arquivo de terceiro, nenhuma licença para conferir.

Cada um é curto, sem estalo nas pontas e com o ponto forte num instante conhecido (`ATAQUE`), para cair no quadro certo."""

import wave
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import numpy as np

TAXA = 48000
PICO = 0.5  # -6 dBFS: o volume de cada um na mistura é decidido por quem usa


def _tempo(segundos: float) -> np.ndarray:
    return np.arange(round(segundos * TAXA), dtype=np.float32) / TAXA


def _ruido(quantos: int, semente: int = 3) -> np.ndarray:
    return np.random.default_rng(semente).uniform(-1, 1, quantos).astype(np.float32)


def _faixa(som: np.ndarray, de: np.ndarray | float, ate: np.ndarray | float) -> np.ndarray:
    """Filtro passa-faixa que pode andar com o tempo, por janelas de Fourier sobrepostas."""
    tamanho, passo = 1024, 256
    janela = np.hanning(tamanho).astype(np.float32)
    frequencias = np.fft.rfftfreq(tamanho, 1 / TAXA)
    cheio = np.pad(som, (tamanho, tamanho))
    saida, peso = np.zeros_like(cheio), np.zeros_like(cheio)
    for i in range(0, len(cheio) - tamanho, passo):
        k = min(max(i - tamanho // 2, 0), len(som) - 1)
        baixo = de[k] if isinstance(de, np.ndarray) else de
        alto = ate[k] if isinstance(ate, np.ndarray) else ate
        ganho = 1 / (1 + (baixo / np.maximum(frequencias, 1)) ** 6) / (1 + (frequencias / alto) ** 6)
        saida[i:i + tamanho] += np.fft.irfft(np.fft.rfft(cheio[i:i + tamanho] * janela) * ganho, tamanho).astype(np.float32) * janela
        peso[i:i + tamanho] += janela ** 2
    return (saida / np.maximum(peso, 1e-3))[tamanho:tamanho + len(som)]


def _descendo(t: np.ndarray, de: float, ate: float, rapidez: float) -> np.ndarray:
    """Seno que desce de uma frequência para outra."""
    return np.sin(2 * np.pi * np.cumsum(ate + (de - ate) * np.exp(-t * rapidez)) / TAXA)


def _sopro() -> np.ndarray:
    t = _tempo(0.42)
    forca = np.exp(-((t - 0.17) / 0.085) ** 2)
    centro = 500 + 4200 * np.exp(-((t - 0.17) / 0.12) ** 2)
    return _faixa(_ruido(len(t)), centro * 0.5, centro * 1.6) * forca


def _estalo() -> np.ndarray:
    t = _tempo(0.09)
    return _descendo(t, 1500, 420, 60) * np.exp(-t * 55) + 0.25 * _faixa(_ruido(len(t)), 2000, 9000) * np.exp(-t * 260)


def _impacto() -> np.ndarray:
    t = _tempo(0.9)
    corpo = _descendo(t, 150, 42, 22) * np.exp(-t * 5.2)
    batida = _faixa(_ruido(len(t), 5), 80, 1800) * np.exp(-t * 38)
    return np.tanh(1.8 * (corpo + 0.7 * batida))


def _subida() -> np.ndarray:
    t = _tempo(1.6)
    x = t / t[-1]
    vento = _faixa(_ruido(len(t), 7), 250 + 2500 * x ** 2, 900 + 9000 * x ** 2) * x ** 2.2
    tom = np.sin(2 * np.pi * np.cumsum(180 * 2 ** (2.2 * x)) / TAXA) * x ** 3 * 0.25
    fim = np.clip((t[-1] - t) / 0.03, 0, 1)
    return (vento + tom) * fim


def _sino() -> np.ndarray:
    t = _tempo(1.3)
    parciais = ((1, 1, 3.2), (2.0, 0.45, 4.5), (2.99, 0.3, 6.5), (4.2, 0.14, 9))
    return sum(f * np.sin(2 * np.pi * 1318.5 * m * t) * np.exp(-t * q) for m, f, q in parciais)


def _camera() -> np.ndarray:
    t = _tempo(0.16)
    saida = np.zeros_like(t)
    for inicio, forca in ((0.0, 1.0), (0.062, 0.7)):
        k = round(inicio * TAXA)
        resto = t[:len(t) - k]
        saida[k:] += forca * _faixa(_ruido(len(resto), 11 + k), 1200, 8500) * np.exp(-resto * 120)
    return saida


def _tique() -> np.ndarray:
    t = _tempo(0.05)
    return np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 170) + 0.3 * _faixa(_ruido(len(t), 13), 3000, 10000) * np.exp(-t * 400)


def _batida() -> np.ndarray:
    """Duas batidas de coração: a tensão antes da revelação."""
    t = _tempo(0.75)
    saida = np.zeros_like(t)
    for inicio, forca in ((0.0, 1.0), (0.26, 0.75)):
        k = round(inicio * TAXA)
        resto = t[:len(t) - k]
        saida[k:] += forca * _descendo(resto, 90, 46, 30) * np.exp(-resto * 15)
    return saida


SONS: dict[str, Callable[[], np.ndarray]] = {
    "sopro": _sopro, "estalo": _estalo, "impacto": _impacto, "subida": _subida, "sino": _sino, "camera": _camera,
    "tique": _tique, "batida": _batida,
}
# Quantos segundos depois do começo está o ponto forte: é ele que cai no quadro do corte.
ATAQUE = {"sopro": 0.17, "subida": 1.55}
NOMES = tuple(SONS)


@lru_cache(maxsize=16)
def onda(nome: str) -> np.ndarray:
    som = np.asarray(SONS[nome](), np.float32)
    borda = min(96, len(som) // 4)
    som[:borda] *= np.linspace(0, 1, borda, dtype=np.float32) if nome in ("sopro", "subida") else np.linspace(0, 1, borda) ** 0.25
    som[-borda * 4:] *= np.linspace(1, 0, borda * 4, dtype=np.float32) ** 2
    som *= PICO / np.abs(som).max()
    som.setflags(write=False)
    return som


def duracao(nome: str) -> float:
    return len(onda(nome)) / TAXA


def garantir(nome: str, pasta: Path) -> Path:
    """O arquivo do efeito em `pasta`, gerado se ainda não existe."""
    arquivo = Path(pasta) / f"{nome}.wav"
    if not arquivo.is_file():
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        provisorio = arquivo.with_suffix(".tmp")
        with wave.open(str(provisorio), "wb") as saida:
            saida.setnchannels(1)
            saida.setsampwidth(2)
            saida.setframerate(TAXA)
            saida.writeframes(np.round(onda(nome) * 32767).astype("<i2").tobytes())
        provisorio.replace(arquivo)
    return arquivo
