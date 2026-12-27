"""As fontes de assets/fonts e as medidas delas, iguais às que o libass usa para desenhar a legenda."""

import struct
from functools import lru_cache

from esteira.caminhos import FONTES

MONTSERRAT_BOLD = "Montserrat-Bold.ttf"
_CORPO_DE_MEDIR = 200


@lru_cache(maxsize=16)
def medidas(arquivo: str) -> tuple[float, float, float]:
    """(subida, descida, altura da maiúscula) em corpos, da tabela OS/2. O Fontsize do .ass é a soma das duas
    primeiras, e não o corpo da letra."""
    dados = (FONTES / arquivo).read_bytes()
    tabelas = {}
    for k in range(struct.unpack(">H", dados[4:6])[0]):
        nome, _, inicio, _ = struct.unpack(">4sIII", dados[12 + 16 * k:28 + 16 * k])
        tabelas[nome] = inicio
    unidade = struct.unpack(">H", dados[tabelas[b"head"] + 18:tabelas[b"head"] + 20])[0]
    os2 = tabelas[b"OS/2"]
    subida, descida = struct.unpack(">HH", dados[os2 + 74:os2 + 78])
    maiuscula = struct.unpack(">h", dados[os2 + 88:os2 + 90])[0]
    return subida / unidade, descida / unidade, maiuscula / unidade


@lru_cache(maxsize=16)
def _fonte(arquivo: str):
    from PIL import ImageFont

    return ImageFont.truetype(str(FONTES / arquivo), _CORPO_DE_MEDIR)


@lru_cache(maxsize=8192)
def largura(texto: str, arquivo: str) -> float:
    """Em corpos."""
    return _fonte(arquivo).getlength(texto) / _CORPO_DE_MEDIR


def corpo_do_fontsize(fontsize: float, arquivo: str) -> float:
    subida, descida, _ = medidas(arquivo)
    return fontsize / (subida + descida)


def fontsize_do_corpo(corpo: float, arquivo: str) -> float:
    subida, descida, _ = medidas(arquivo)
    return corpo * (subida + descida)
