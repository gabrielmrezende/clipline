"""Microfone de um lado só (`[voz] juntar_lados`): uma pessoa no canal esquerdo e a outra no direito, um canal mudo ou
um canal invertido. No fone a voz sai de um ouvido; com um canal invertido, some no alto-falante do celular.

Estéreo de verdade não muda. Medido (diferença mediana entre os lados): 40 músicas em estéreo, até 3,5 dB; sala
gravada em estéreo, 4,2 dB; duas pessoas com um microfone em cada lado, de 8 dB para cima, conforme o vazamento."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

from esteira.midia import ErroMidia, binario

TAXA = 8000
JANELA = 0.4  # segundos
UM_LADO_SO = 7.0  # dB de diferença mediana entre os lados
INVERTIDO = -0.8  # correlação mediana; a música mais "aberta" medida deu -0,54
LIDERA = 3.0  # dB: janela em que o lado fraco é o mais alto tem fala só nele
ABAIXO_DA_FALA = 25.0  # dB abaixo das janelas mais altas: pausa, não conta
SO_ESQUERDO, SO_DIREITO = "pan=stereo|c0=c0|c1=c0", "pan=stereo|c0=c1|c1=c1"
SOMA = "pan=stereo|c0=c0+c1|c1=c0+c1"  # cada pessoa está inteira no lado dela: a média a deixaria 6 dB mais baixa
DESINVERTE = "pan=stereo|c0=c0|c1=-1*c1"


def _ler_lados(video: Path, inicio: float, fim: float):
    """O som em dois canais, amostras por canal nas linhas."""
    import numpy as np

    comando = [binario("ffmpeg"), "-v", "error", "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video),
               "-vn", "-ac", "2", "-ar", str(TAXA), "-f", "f32le", "-"]
    resultado = subprocess.run(comando, capture_output=True)
    if resultado.returncode != 0:
        raise ErroMidia(f"ffmpeg falhou: {resultado.stderr.decode('utf-8', 'replace')[-400:]}")
    return np.frombuffer(resultado.stdout, np.float32).reshape(-1, 2)


def filtro_dos_lados(som) -> str:
    """O filtro `pan` que põe a voz nos dois lados; vazio quando o estéreo está certo."""
    import numpy as np

    tamanho = round(JANELA * TAXA)
    janelas = som[:len(som) // tamanho * tamanho].reshape(-1, tamanho, 2).astype(np.float64)
    if not len(janelas):
        return ""
    energia = (janelas**2).mean(axis=1)
    volume = 10 * np.log10(energia + 1e-12)
    mais_alto = volume.max(axis=1)
    com_fala = mais_alto > max(-60.0, np.percentile(mais_alto, 95) - ABAIXO_DA_FALA)
    if not com_fala.any():
        return ""
    diferenca = (volume[:, 0] - volume[:, 1])[com_fala]
    if np.median(np.abs(diferenca)) >= UM_LADO_SO:
        if (diferenca < -LIDERA).sum() < 2:
            return SO_ESQUERDO
        if (diferenca > LIDERA).sum() < 2:
            return SO_DIREITO
        return SOMA
    produto = (janelas[..., 0] * janelas[..., 1]).mean(axis=1)[com_fala]
    correlacao = produto / np.sqrt(energia[com_fala].prod(axis=1) + 1e-24)
    return DESINVERTE if np.median(correlacao) < INVERTIDO else ""


def juntar_lados(video: Path, faixas: Sequence[tuple[float, float]]) -> str:
    """O filtro para este corte, medido do primeiro ao último segundo dele."""
    return filtro_dos_lados(_ler_lados(video, faixas[0][0], faixas[-1][1]))
