"""O som que o Whisper e quem separa as vozes escutam: sem estourar e sem um canal anular o outro."""

import wave
from types import SimpleNamespace

import numpy as np
import pytest

from esteira import som
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.transcrever import Ouvinte


def _video(caminho, filtro, segundos=2):
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={segundos}:sample_rate=48000", "-af", filtro,
                     "-c:a", "pcm_f32le", str(caminho)])
    return caminho


def _pureza(ouvido):
    """Quanto da energia está na nota gravada: estourar espalha o som pelas outras frequências."""
    espectro = np.abs(np.fft.rfft(ouvido * np.hanning(len(ouvido)))) ** 2
    nota = round(440 * len(ouvido) / som.TAXA)
    return espectro[nota - 5:nota + 6].sum() / espectro.sum()


def test_som_acima_do_limite_desce_em_vez_de_estourar(tmp_path):
    video = _video(tmp_path / "alto.mkv", "volume=40dB")  # o sine nasce a -18 dB: isto passa 22 dB do limite
    ouvido = som.ler(video)
    assert np.abs(ouvido).max() == pytest.approx(som.TOPO, abs=0.01) and _pureza(ouvido) > 0.999
    som.gravar(video, tmp_path / "alto.wav")
    with wave.open(str(tmp_path / "alto.wav")) as arquivo:
        gravado = np.frombuffer(arquivo.readframes(arquivo.getnframes()), np.int16) / 32768
        assert (arquivo.getframerate(), arquivo.getnchannels()) == (16000, 1)
    assert _pureza(gravado) > 0.999


def test_som_normal_nao_muda_de_volume(tmp_path):
    ouvido = som.ler(_video(tmp_path / "normal.mkv", "pan=stereo|c0=c0|c1=c0"))
    assert np.abs(ouvido).max() == pytest.approx(0.125, rel=0.1)


def test_canal_invertido_nao_vira_silencio(tmp_path):
    ouvido = som.ler(_video(tmp_path / "invertido.mkv", "pan=stereo|c0=c0|c1=-1*c0"))
    assert np.abs(ouvido).max() > 0.1


def test_so_o_trecho_pedido(tmp_path):
    ouvido = som.ler(_video(tmp_path / "v.mkv", "anull", 5), 1.0, 2.5)
    assert len(ouvido) == pytest.approx(2.5 * som.TAXA, abs=200)


def test_video_sem_som_ou_que_nao_existe(tmp_path):
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1", str(tmp_path / "mudo.mp4")])
    for arquivo in ("mudo.mp4", "nada.mp4"):
        with pytest.raises(ErroMidia, match="não consegui ler o som"):
            som.ler(tmp_path / arquivo)


def test_as_duas_escutas_leem_o_arquivo_uma_vez(monkeypatch):
    lidos, ouvidos = [], []
    monkeypatch.setattr(som, "ler", lambda video: lidos.append(video.name) or np.zeros(3))
    lotes = SimpleNamespace(model="modelo", transcribe=lambda audio, **opcoes: ouvidos.append((len(audio), opcoes)))
    ouvinte = Ouvinte(lotes)
    ouvinte.transcribe("a.mp4", language="pt")
    ouvinte.transcribe("a.mp4", hotwords="Ana")
    ouvinte.transcribe("b.mp4")
    assert lidos == ["a.mp4", "b.mp4"] and ouvidos[1] == (3, {"hotwords": "Ana"}) and ouvinte.model == "modelo"
