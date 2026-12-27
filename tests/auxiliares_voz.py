"""Escutas montadas à mão, para testar as pausas e as pontas sem o detector de voz nem um vídeo."""

import numpy as np

from esteira.voz_no_som import PASSO, Escuta


def escuta(duracao: float, falas, sons=(), fundo: float = -50.0, voz: float = -15.0, vazias=()) -> Escuta:
    """`falas`: (de, até) com voz clara. `sons`: (de, até, chance, volume), para risada, ruído e estalo."""
    passos = round(duracao / PASSO)
    chance, volume = np.full(passos, 0.02, np.float32), np.full(passos, fundo, np.float32)
    for de, ate, quanto, alto in [*((a, b, 0.98, voz) for a, b in falas), *sons]:
        trecho = slice(round(de / PASSO), round(ate / PASSO))
        chance[trecho], volume[trecho] = quanto, alto
    return Escuta(0.0, chance, volume, vazias)
