"""Onde alguém fala no som, medido no som e não na transcrição.

O volume sozinho não responde: na rua ou com música no fundo, a pausa é quase tão alta quanto a fala, e a palavra dita baixo
some no ruído. Quem responde é o Silero, o detector de voz que já vem com o faster-whisper e roda no processador (2 a 3
segundos para dez minutos). O volume entra para o que o detector não chama de voz e a pessoa quer ouvir, como a risada.

Sem o faster-whisper instalado, `medir` devolve None e quem chamou volta ao jeito antigo, pelo volume.
"""

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from esteira import som

AMOSTRAS = 512  # o que o detector lê de cada vez
PASSO = AMOSTRAS / som.TAXA  # 32 ms
ARQUIVO = "voz.npz"  # na pasta transcricao/ do episódio
VERSAO = 1

VOZ = 0.5  # a chance de um trecho de voz precisa chegar aqui em algum ponto
SEGUE = 0.35  # e pode cair até aqui sem terminar
# Com a fala quase no volume do ruído, o detector fica na dúvida no meio de palavras ditas: ali ele vale com menos.
POUCA_FOLGA_DB = 8.0
VOZ_BAIXA, SEGUE_BAIXA = 0.35, 0.2
TALVEZ = 0.2  # risada, respiração forte, "hm": pouca voz para o detector, mas bem acima do fundo
ACIMA_DO_FUNDO_DB = 10.0
MINIMO = 3  # passos: menos do que isto é um estalo
VIZINHANCA = 15.0  # segundos para cada lado, para saber o volume do fundo
AQUECER = 1.0  # segundos ouvidos antes do trecho: o detector precisa de um pouco de som para acertar
PISO_DB = -96.0

Trecho = tuple[float, float]


def _detector():
    """O Silero do faster-whisper; None quando ele não está instalado ou não abre neste computador."""
    try:
        from faster_whisper.vad import get_vad_model

        return get_vad_model()
    except Exception:  # sem o pacote, sem o onnxruntime ou com uma versão que mudou de lugar
        return None


def disponivel() -> bool:
    return _detector() is not None


@dataclass
class Escuta:
    """A chance de voz e o volume de cada passo de 32 ms, a partir de `inicio` (segundos do episódio)."""

    inicio: float
    chance: object  # numpy, de 0 a 1
    volume: object  # numpy, em dB
    vazias: Sequence[Trecho] = ()  # ouvidas de novo pela transcrição, sem nenhuma palavra
    da_transcricao: bool = False  # veio junto com as palavras, e o tempo delas já foi conferido nela

    @property
    def fim(self) -> float:
        return self.inicio + len(self.chance) * PASSO

    def _passo(self, t: float) -> int:
        return min(max(round((t - self.inicio) / PASSO), 0), len(self.chance))

    def tempo(self, passo: int) -> float:
        return self.inicio + passo * PASSO

    def chances(self, de: float, ate: float):
        a = self._passo(de)
        return self.chance[a:max(a + 1, self._passo(ate))]

    def fundo(self, de: float, ate: float) -> float:
        """O volume do que sobra quando ninguém fala, perto deste trecho."""
        import numpy as np

        a, b = self._passo(de - VIZINHANCA), self._passo(ate + VIZINHANCA)
        quietos = self.volume[a:b][self.chance[a:b] < TALVEZ]
        if len(quietos) < 10:
            quietos = self.volume[self.chance < TALVEZ]
        return float(np.percentile(quietos, 30)) if len(quietos) else PISO_DB

    def fala_baixa(self, de: float, ate: float) -> bool:
        """A voz mal passa do ruído neste pedaço do vídeo?"""
        import numpy as np

        a, b = self._passo(de - VIZINHANCA), self._passo(ate + VIZINHANCA)
        faladas = self.volume[a:b][self.chance[a:b] >= VOZ]
        return len(faladas) >= 10 and float(np.median(faladas)) - self.fundo(de, ate) < POUCA_FOLGA_DB

    def vozes(self, de: float, ate: float) -> list[Trecho]:
        """Os trechos, entre `de` e `ate`, em que alguém fala."""
        a, b = self._passo(de), self._passo(ate)
        chance = self.chance[a:b]
        if not len(chance):
            return []
        baixa = self.fala_baixa(de, ate)
        voz, segue = (VOZ_BAIXA, SEGUE_BAIXA) if baixa else (VOZ, SEGUE)
        achados = [(self.tempo(a + i), self.tempo(a + j)) for i, j in _seguidos(chance >= segue, lambda i, j: chance[i:j].max() >= voz)]
        # O detector duvidou, a transcrição ouviu de novo e não achou nada: era ruído.
        return [t for t in achados if not self._so_ruido(*t)] if baixa else achados

    def ocupados(self, de: float, ate: float) -> list[Trecho]:
        """Onde há voz ou um som que pode ser da pessoa: a risada, a respiração forte, o "hm"."""
        a, b = self._passo(de), self._passo(ate)
        if b <= a:
            return []
        talvez = (self.chance[a:b] >= TALVEZ) & (self.volume[a:b] >= self.fundo(de, ate) + ACIMA_DO_FUNDO_DB)
        sons = [(self.tempo(a + i), self.tempo(a + j)) for i, j in _seguidos(talvez, lambda i, j: True)]
        return _unir([*self.vozes(de, ate), *sons])

    def _so_ruido(self, de: float, ate: float) -> bool:
        ouvida = any(a <= de + PASSO and ate - PASSO <= b for a, b in self.vazias)
        return ouvida and bool((self.chances(de, ate) >= VOZ).sum() < MINIMO)

    def vazios(self, de: float, ate: float) -> list[Trecho]:
        """O contrário de `ocupados`."""
        livres, cursor = [], de
        for a, b in self.ocupados(de, ate):
            if a > cursor:
                livres.append((cursor, min(a, ate)))
            cursor = max(cursor, b)
        if cursor < ate:
            livres.append((cursor, ate))
        return livres

    def mais_baixo(self, de: float, ate: float) -> float | None:
        """O instante mais quieto entre os dois, no meio do passo dele; None quando não cabe nem um passo."""
        a, b = self._passo(de), self._passo(ate)
        return self.tempo(a + int(self.volume[a:b].argmin())) + PASSO / 2 if b > a else None

    def tem_voz(self, de: float, ate: float) -> bool:
        return bool(self.vozes(de, ate))


def _seguidos(marcas, vale) -> list[tuple[int, int]]:
    """(primeiro, depois do último) de cada fila de marcas com o tamanho mínimo."""
    trechos, aberto = [], None
    for i, marca in enumerate([*marcas, False]):
        if marca:
            aberto = i if aberto is None else aberto
        elif aberto is not None:
            if i - aberto >= MINIMO and vale(aberto, i):
                trechos.append((aberto, i))
            aberto = None
    return trechos


def _unir(trechos: list[Trecho]) -> list[Trecho]:
    saida: list[Trecho] = []
    for a, b in sorted(trechos):
        if saida and a <= saida[-1][1]:
            saida[-1] = (saida[-1][0], max(saida[-1][1], b))
        else:
            saida.append((a, b))
    return saida


def medir(amostras, inicio: float = 0.0) -> Escuta | None:
    """A escuta de um som de 16 kHz; None sem o detector ou quando ele não conseguiu."""
    import numpy as np

    detector = _detector()
    if detector is None or len(amostras) < AMOSTRAS:
        return None
    inteiras = len(amostras) // AMOSTRAS * AMOSTRAS
    blocos = np.asarray(amostras[:inteiras], np.float32)
    try:
        chance = np.asarray(detector(blocos), np.float32).reshape(-1)
    except Exception:  # erro do onnxruntime: sem o detector, vale o jeito antigo
        return None
    quadros = blocos.reshape(-1, AMOSTRAS)
    potencia = np.einsum("ij,ij->i", quadros, quadros, dtype=np.float64) / AMOSTRAS  # sem copiar um episódio de 3 h
    volume = np.maximum(10 * np.log10(np.maximum(potencia, 1e-12)), PISO_DB).astype(np.float32)
    return Escuta(inicio, chance[:len(volume)], volume)


def medir_trecho(video: Path, de: float, ate: float) -> Escuta | None:
    if not disponivel():
        return None
    inicio = max(0.0, de - AQUECER)
    return medir(som.ler(video, inicio, ate - inicio + AQUECER), inicio)


def _de_qual(video: Path) -> str:
    """Muda quando o arquivo muda: a voz de uma gravação não serve para outra com o mesmo nome."""
    estado = Path(video).stat()
    return json.dumps([VERSAO, Path(video).name, estado.st_size, estado.st_mtime_ns])


def guardar(pasta: Path, video: Path, escuta: Escuta) -> None:
    """A escuta do episódio inteiro, um byte por medida: três horas dão menos de 1 MB."""
    import numpy as np

    arquivo = Path(pasta) / "transcricao" / ARQUIVO
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_name("voz.tmp.npz")
    np.savez_compressed(
        temporario, de=np.array(_de_qual(video)), inicio=np.array(escuta.inicio),
        chance=np.round(np.clip(escuta.chance, 0, 1) * 255).astype(np.uint8),
        volume=np.round(np.clip(-np.asarray(escuta.volume), 0, 127)).astype(np.uint8),
        vazias=np.array(list(escuta.vazias), np.float64).reshape(-1, 2))
    temporario.replace(arquivo)


def ler(pasta: Path, video: Path) -> Escuta | None:
    """A escuta guardada na transcrição; None quando não há, está estragada ou é de outro arquivo."""
    import zipfile

    import numpy as np

    try:
        with np.load(Path(pasta) / "transcricao" / ARQUIVO, allow_pickle=False) as dados:
            if str(dados["de"]) != _de_qual(video):
                return None
            return Escuta(float(dados["inicio"]), dados["chance"].astype(np.float32) / 255, -dados["volume"].astype(np.float32),
                          [(float(a), float(b)) for a, b in dados["vazias"]], da_transcricao=True)
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
        return None


def do_trecho(pasta: Path | None, video: Path, de: float, ate: float) -> Escuta | None:
    """A escuta guardada ou, num episódio de antes dela, a medida só deste trecho."""
    return (ler(pasta, video) if pasta is not None else None) or medir_trecho(video, de, ate)
