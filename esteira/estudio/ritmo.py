"""A batida de uma música, medida no som: o andamento e o instante de cada tempo. Só numpy.

O caminho é o clássico: o quanto o som muda a cada instante, o intervalo que mais se repete, e a sequência de batidas
que melhor junta as duas coisas (Ellis, "Beat Tracking by Dynamic Programming", 2007). Quando a música não tem batida
clara, a resposta é uma lista vazia, e não uma batida inventada."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

TAXA = 22050
JANELA, PASSO = 1024, 220  # quase 10 ms por passo
POR_SEGUNDO = TAXA / PASSO
ANDAMENTO = (60.0, 180.0)
PREFERIDO = 118.0
APERTO = 280.0  # quanto custa uma batida fora do intervalo
CERTEZA_MINIMA = 0.16
RAPIDO = 138.0  # acima disto, confere se não é o dobro


@dataclass(frozen=True)
class Ritmo:
    andamento: float = 0.0  # batidas por minuto; 0: sem batida clara
    batidas: tuple[float, ...] = ()  # segundos
    fortes: tuple[float, ...] = ()  # a primeira de cada quatro
    certeza: float = 0.0


SEM_RITMO = Ritmo()


def novidade(som: np.ndarray) -> np.ndarray:
    """O quanto o som cresce a cada passo, somado por faixas de frequência."""
    if len(som) < JANELA * 2:
        return np.zeros(0, np.float32)
    quantos = 1 + (len(som) - JANELA) // PASSO
    janela = np.hanning(JANELA).astype(np.float32)
    faixas = np.unique(np.round(np.geomspace(2, JANELA // 2, 40)).astype(int))
    anterior, saida = None, np.zeros(quantos, np.float32)
    for de in range(0, quantos, 2048):  # em partes, para uma música longa não encher a memória
        ate = min(quantos, de + 2048)
        indices = np.arange(de, ate)[:, None] * PASSO + np.arange(JANELA)
        espectro = np.abs(np.fft.rfft(som[indices] * janela, axis=1)).astype(np.float32)
        energia = np.log1p(100 * np.add.reduceat(espectro, faixas, axis=1))
        antes = np.vstack([energia[:1] if anterior is None else anterior, energia[:-1]])
        saida[de:ate] = np.maximum(energia - antes, 0).sum(axis=1)
        anterior = energia[-1:]
    media = np.convolve(saida, np.ones(41) / 41, "same")
    saida = np.maximum(saida - media, 0)
    return saida / (saida.std() + 1e-9)


def _intervalo(forca: np.ndarray) -> tuple[float, float]:
    """(passos entre batidas, certeza de 0 a 1)."""
    centrada = forca - forca.mean()
    tamanho = 2 ** int(np.ceil(np.log2(2 * len(centrada))))
    espectro = np.fft.rfft(centrada, tamanho)
    repete = np.fft.irfft(espectro * np.conj(espectro), tamanho)[:len(centrada)]
    if repete[0] <= 0:
        return 0.0, 0.0
    repete = repete / repete[0]
    minimo, maximo = int(60 / ANDAMENTO[1] * POR_SEGUNDO), int(np.ceil(60 / ANDAMENTO[0] * POR_SEGUNDO))
    if len(repete) < maximo * 2:
        return 0.0, 0.0
    passos = np.arange(minimo, maximo + 1)
    gosto = np.exp(-0.5 * (np.log2(60 * POR_SEGUNDO / passos / PREFERIDO) / 0.9) ** 2)
    # O intervalo certo também se repete no dobro: somar as duas voltas evita escolher um terço ou dois terços dele.
    pontos = (repete[passos] + 0.5 * np.maximum(repete[2 * passos - 1], np.maximum(
        repete[2 * passos], repete[np.minimum(2 * passos + 1, len(repete) - 1)]))) * gosto
    k = int(np.argmax(pontos))
    melhor = float(passos[k])
    if 0 < k < len(passos) - 1:  # o topo entre dois passos
        a, b, c = pontos[k - 1:k + 2]
        if a - 2 * b + c < 0:
            melhor += float(0.5 * (a - c) / (a - 2 * b + c))
    return melhor, float(max(0.0, repete[passos[k]]))


def _seguir(forca: np.ndarray, intervalo: float) -> list[int]:
    """A sequência de batidas de maior soma, com cada passo perto do intervalo."""
    suave = np.convolve(forca, np.exp(-0.5 * (np.arange(-4, 5) / 1.6) ** 2), "same")
    total = suave.copy()
    de_onde = np.full(len(suave), -1)
    voltas = np.arange(-int(round(2 * intervalo)), -int(round(intervalo / 2)) + 1)
    custo = -APERTO * np.log(-voltas / intervalo) ** 2
    primeiro = suave.max() * 0.01
    comecou = False
    for i in range(len(suave)):
        candidatos = i + voltas
        validos = candidatos >= 0
        if validos.any():
            pontos = total[candidatos[validos]] + custo[validos]
            k = int(np.argmax(pontos))
            if pontos[k] > 0 or comecou:
                total[i] = suave[i] + pontos[k]
                if comecou or suave[i] >= primeiro:
                    de_onde[i], comecou = candidatos[validos][k], True
    ultima = len(total) - int(round(intervalo)) + int(np.argmax(total[-int(round(intervalo)):]))
    batidas = [ultima]
    while de_onde[batidas[-1]] >= 0:
        batidas.append(int(de_onde[batidas[-1]]))
    return batidas[::-1]


def _sem_o_contratempo(forca: np.ndarray, batidas: list[int]) -> list[int]:
    """Um andamento rápido demais costuma ser o dobro do certo: uma batida forte, uma fraca. Ficam só as fortes."""
    pesos = [float(np.mean([forca[max(0, b - 2):b + 3].max() for b in batidas[k::2]] or [0])) for k in (0, 1)]
    return batidas if min(pesos) > 0.9 * max(pesos) else batidas[int(np.argmax(pesos))::2]


def _acentos(forca: np.ndarray, batidas: list[int]) -> int:
    """Qual das quatro primeiras batidas é o tempo forte: a que, de quatro em quatro, muda mais o som."""
    pesos = [float(np.mean([forca[max(0, b - 2):b + 3].max() for b in batidas[k::4]] or [0])) for k in range(4)]
    return int(np.argmax(pesos))


def medir(som: np.ndarray) -> Ritmo:
    """`som`: mono em 22.050 Hz, de -1 a 1."""
    forca = novidade(som)
    if len(forca) < 3 * POR_SEGUNDO:
        return SEM_RITMO
    intervalo, certeza = _intervalo(forca)
    if intervalo <= 0 or certeza < CERTEZA_MINIMA:
        return Ritmo(certeza=round(certeza, 3))
    batidas = _seguir(forca, intervalo)
    if 60 * POR_SEGUNDO / intervalo > RAPIDO:
        batidas = _sem_o_contratempo(forca, batidas)
    atraso = JANELA / 2 / TAXA
    tempos = tuple(round(b * PASSO / TAXA + atraso, 3) for b in batidas)
    if len(tempos) < 4:
        return Ritmo(certeza=round(certeza, 3))
    andamento = 60 / float(np.median(np.diff(tempos)))
    return Ritmo(round(andamento, 1), tempos, tempos[_acentos(forca, batidas)::4], round(certeza, 3))


def da_musica(arquivo: Path) -> Ritmo:
    import subprocess

    from esteira.midia import ErroMidia, binario

    feito = subprocess.run(
        [binario("ffmpeg"), "-v", "error", "-nostdin", "-i", str(arquivo), "-map", "0:a:0", "-ac", "1", "-ar", str(TAXA),
         "-f", "f32le", "-"], capture_output=True, check=False)
    if feito.returncode:
        raise ErroMidia(f"não consegui ouvir {Path(arquivo).name}: {feito.stderr.decode('utf-8', 'replace')[-200:]}")
    return medir(np.frombuffer(feito.stdout, np.float32))
