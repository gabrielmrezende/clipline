"""Barulho de fundo (`[voz] limpar_ruido`): rua, ar-condicionado e chiado baixam quando atrapalham a fala.

O modelo é o DPDFNet (Ceva, Apache-2.0), rodado aqui mesmo pelo sherpa-onnx, o mesmo pacote que separa as vozes.

Limpar sempre faz mal: numa gravação de estúdio, a voz sai com 15 dB de diferença da original sem ganho nenhum. Por isso
o som é medido antes, e só é limpo quando a fala está menos de FALA_SOBRE_O_BARULHO acima do fundo. Medido com fala de
estúdio somada a barulho de rua gravado: até ali a versão limpa fica mais perto da fala original do que a suja; dali em
diante, fica mais longe. Música de fundo também não é barulho: se o que sairia tem notas, nada é tirado."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from esteira.midia import ErroMidia, som_cru
from esteira.vozes import ErroVozes
from esteira.vozes_locais import MODELOS, VERSOES, baixar_conferido, disponivel

TAXA = 48000
MODELO = "dpdfnet2_48khz_hr.onnx"
URL = f"{VERSOES}/speech-enhancement-models/{MODELO}"
SHA = "0b399f8a58dc4d70d8cd97541f5c39869406145193b957d00a03b66070944928"
TAMANHO = 10_600_000

PAUSA_LIMPA = 24.0  # dB entre a fala e as pausas: daqui para cima não há barulho, e o modelo nem é aberto
FALA_SOBRE_O_BARULHO = 15.0  # dB
SEM_FALA = 0.0  # dB; abaixo disso o modelo não reconheceu a fala (gravação antiga, canto) e a tiraria junto
TEM_NOTAS = 0.24  # barulho mede até 0,19; música, de 0,28 para cima (14 faixas)
SOBRA = 0.2  # quanto do barulho fica (-14 dB): zero soa abafado e, medido, não é melhor
AMOSTRA, AMOSTRAS = 4.0, 3  # segundos de cada pedaço ouvido antes de decidir, e quantos
BLOCO = TAXA // 10


@dataclass(frozen=True)
class Limpo:
    """O som do corte, de `inicio` em diante, num arquivo mono. `acima`: quantos dB a fala estava acima do barulho."""

    arquivo: Path
    acima: float


def _db(potencia: float) -> float:
    return 10 * float(np.log10(potencia + 1e-12))


def _niveis(som: np.ndarray) -> np.ndarray:
    return (som[: len(som) // BLOCO * BLOCO].reshape(-1, BLOCO) ** 2).mean(axis=1)


def folga_das_pausas(som: np.ndarray) -> float:
    """dB entre a fala (os momentos altos) e as pausas (os baixos). Alta: a sala é silenciosa."""
    niveis = _niveis(som)
    return _db(np.percentile(niveis, 80)) - _db(np.percentile(niveis, 5)) if len(niveis) else 99.0


def fala_sobre_o_barulho(limpo: np.ndarray, tirado: np.ndarray) -> float:
    fala = _niveis(limpo)
    falando = fala[fala >= np.percentile(fala, 60)]
    return _db(float(np.median(falando))) - _db(float(np.median(_niveis(tirado))))


def notas(som: np.ndarray) -> float:
    """De 0 a 1: quanto os picos do espectro continuam no mesmo lugar de uma janela para a outra, como em nota musical."""
    janela = 8192
    if len(som) < 4 * janela:
        return 0.0
    pedacos = np.stack([som[i:i + janela] * np.hanning(janela) for i in range(0, len(som) - janela, janela // 2)])
    frequencias = np.fft.rfftfreq(janela, 1 / TAXA)
    faixa = (frequencias > 150) & (frequencias < 3000)
    espectro = np.log(np.abs(np.fft.rfft(pedacos, axis=1))[:, faixa] + 1e-9)
    media = np.ones(41) / 41
    picos = espectro - np.apply_along_axis(lambda linha: np.convolve(linha, media, "same"), 1, espectro)
    picos -= picos.mean(axis=1, keepdims=True)
    picos /= np.linalg.norm(picos, axis=1, keepdims=True) + 1e-9
    return float(np.median((picos[:-2] * picos[2:]).sum(axis=1)))  # de duas em duas: janelas sem som em comum


def garantir_modelo(pasta: Path | None = None) -> Path:
    destino = Path(pasta or MODELOS) / MODELO
    if not destino.is_file():
        destino.parent.mkdir(parents=True, exist_ok=True)
        solto = destino.with_name(f"ruido-{os.getpid()}.tmp")
        try:
            baixar_conferido(URL, solto, SHA)
            solto.replace(destino)
        except OSError as erro:
            raise ErroVozes(f"não consegui baixar o modelo que tira o barulho: {erro}") from None
        finally:
            solto.unlink(missing_ok=True)
    return destino


def criar_limpador(pasta: Path | None = None):
    """Uma função que recebe o som mono a 48 kHz e devolve só a voz, do mesmo tamanho e sem atraso."""
    import sherpa_onnx as s

    modelo = s.OfflineSpeechDenoiserModelConfig(
        dpdfnet=s.OfflineSpeechDenoiserDpdfNetModelConfig(model=str(garantir_modelo(pasta))),
        num_threads=min(4, os.cpu_count() or 1), provider="cpu")
    motor = s.OfflineSpeechDenoiser(s.OfflineSpeechDenoiserConfig(model=modelo))

    def limpador(som: np.ndarray) -> np.ndarray:
        voz = np.asarray(motor(som, TAXA).samples, np.float32)[: len(som)]
        return np.pad(voz, (0, len(som) - len(voz)))

    return limpador


def ler_som(video: Path, inicio: float, fim: float, lados: str = "") -> np.ndarray:
    filtro = f"aresample={TAXA},aformat=channel_layouts=stereo,{lados + ',' if lados else ''}pan=mono|c0=0.5*c0+0.5*c1"
    cru = som_cru(["-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video), "-vn", "-af", filtro,
                             "-f", "f32le", "-"])
    return np.frombuffer(cru, np.float32)


def _amostra(som: np.ndarray) -> list[np.ndarray]:
    tamanho = int(AMOSTRA * TAXA)
    if len(som) <= tamanho * AMOSTRAS:
        return [som]
    passo = (len(som) - tamanho) // (AMOSTRAS - 1)
    return [som[i * passo:i * passo + tamanho] for i in range(AMOSTRAS)]


def precisa(som: np.ndarray, limpador) -> float | None:
    """Quantos dB a fala está acima do barulho, se for caso de limpar; None quando é melhor não mexer."""
    pedacos = _amostra(som)
    vozes = [limpador(p) for p in pedacos]
    voz, tirado = np.concatenate(vozes), np.concatenate([p - v for p, v in zip(pedacos, vozes)])
    acima = fala_sobre_o_barulho(voz, tirado)
    if not SEM_FALA <= acima < FALA_SOBRE_O_BARULHO or max(notas(p - v) for p, v in zip(pedacos, vozes)) >= TEM_NOTAS:
        return None
    return round(acima, 1)


def limpar(video: Path, inicio: float, fim: float, pasta: Path, lados: str = "", criar=criar_limpador) -> Limpo | None:
    """O som de `inicio` a `fim` com o barulho baixo, gravado em `pasta`; None quando não há barulho que atrapalhe.

    A decisão e o arquivo ficam guardados: montar o corte de novo não limpa de novo."""
    video = Path(video)
    dados = video.stat()
    chave = f"{video.name}|{dados.st_size}|{dados.st_mtime_ns}|{inicio:.3f}|{fim:.3f}|{lados}|{SHA}|{SOBRA}|{FALA_SOBRE_O_BARULHO}"
    base = Path(pasta) / f"som-limpo-{hashlib.sha256(chave.encode()).hexdigest()[:12]}"
    destino, decisao = base.with_suffix(".wav"), base.with_suffix(".txt")
    if decisao.is_file():
        guardada = decisao.read_text("utf-8").strip()
        if not guardada:
            return None
        if destino.is_file():
            return Limpo(destino, float(guardada))
    som = ler_som(video, inicio, fim, lados)
    acima = None
    if len(som) >= TAXA and folga_das_pausas(som) < PAUSA_LIMPA:
        if not disponivel():
            raise ErroVozes("falta o pacote que tira o barulho: rode clipline preparar")
        limpador = criar()
        acima = precisa(som, limpador)
    base.parent.mkdir(parents=True, exist_ok=True)
    for velho in base.parent.glob("som-limpo-*"):
        velho.unlink(missing_ok=True)
    if acima is not None:
        voz = limpador(som)
        _gravar(voz + SOBRA * (som - voz), destino)
    decisao.write_text("" if acima is None else f"{acima:.1f}", "utf-8")
    return None if acima is None else Limpo(destino, acima)


def _gravar(som: np.ndarray, destino: Path) -> None:
    import wave

    inteiro = (np.clip(som, -1, 1) * 32767).astype("<i2")
    try:
        with wave.open(str(destino), "wb") as arquivo:
            arquivo.setnchannels(1)
            arquivo.setsampwidth(2)
            arquivo.setframerate(TAXA)
            arquivo.writeframes(inteiro.tobytes())
    except OSError as erro:
        raise ErroMidia(f"não consegui gravar o som limpo: {erro}") from None
