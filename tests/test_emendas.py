"""Emendas do corte: som, imagem e legenda juntos do começo ao fim, 30 quadros constantes e nenhum estalo."""
import json
import math
import random
import subprocess

import numpy as np
import pytest

from esteira import render
from esteira.midia import executar_ffmpeg, sondar, versao_ffmpeg
from esteira.planos import Plano
from esteira.receita import Receita
from esteira.render import opcao_filtro_em_arquivo, quadros_dos_segmentos, renderizar_final

UM_QUADRO = 1 / 30


def _som(arquivo):
    cru = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(arquivo), "-ac", "1", "-ar", "44100", "-f", "f32le", "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(cru, np.float32)


def _brilho(arquivo):
    cru = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(arquivo), "-vf", "crop=600:600:240:660,scale=8:8,format=gray",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(cru, np.uint8).reshape(-1, 64).mean(1)


def _comecos(instantes):
    return instantes[np.r_[True, np.diff(instantes) > 0.1]]


def _faixas_e_marcas(fps, quantas=45):
    """Trechos de tamanhos quebrados e, 0,15 s depois do começo de cada um, o instante de um quadro da fonte."""
    sorte, t, faixas, marcas = random.Random(3), 1.0, [], []
    for _ in range(quantas):
        inicio, tamanho = round(t, 3), round(sorte.uniform(0.5, 0.9), 3)
        faixas.append((inicio, round(inicio + tamanho, 3)))
        marcas.append(math.ceil((inicio + 0.15) * fps) / fps)
        t = inicio + tamanho + round(sorte.uniform(0.1, 0.4), 3)
    return faixas, marcas


def _fonte_com_bipes_e_claroes(pasta, fps, marcas, duracao):
    claroes = "+".join(f"between(t,{m - 0.002:.4f},{m + 1 / fps - 0.003:.4f})" for m in marcas)
    bipes = "+".join(f"between(t,{m:.4f},{m + 0.05:.4f})" for m in marcas)
    (pasta / "fonte.txt").write_text(
        f"color=black:s=320x180:r={fps}:d={duracao:.2f},drawbox=c=white:t=fill:enable='{claroes}'[v];"
        f"aevalsrc='0.5*sin(2*PI*1000*t)*({bipes})':s=48000:d={duracao:.2f}[a]", "utf-8")
    fonte = pasta / "fonte.mov"
    executar_ffmpeg(["-y", opcao_filtro_em_arquivo(versao_ffmpeg()), str(pasta / "fonte.txt"), "-map", "[v]", "-map", "[a]",
                     "-c:v", "libx264", "-qp", "10", "-preset", "ultrafast", "-c:a", "pcm_s16le", str(fonte)])
    return fonte


@pytest.mark.parametrize("fps", [25, 30])
def test_quarenta_e_cinco_emendas_nao_separam_som_imagem_e_legenda(tmp_path, fps):
    faixas, marcas = _faixas_e_marcas(fps)
    fonte = _fonte_com_bipes_e_claroes(tmp_path, fps, marcas, faixas[-1][1] + 1)
    saida = tmp_path / "corte.mp4"
    planos = [Plano(b - 0.2, b, zoom=1.35) for _, b in faixas[::3]]  # trocas de plano no meio da fala também contam
    renderizar_final(Receita(faixas, planos, [], encerramento=False), fonte, None, tmp_path, saida)

    esperado, passado = [], 0.0  # o tempo da legenda: a soma exata das durações
    for (inicio, fim), marca in zip(faixas, marcas):
        esperado.append(passado + marca - inicio)
        passado += fim - inicio
    bipes = _comecos(np.flatnonzero(np.abs(_som(saida)) > 0.1) / 44100)
    claroes = _comecos(np.flatnonzero(_brilho(saida) > 110) / 30)
    assert len(bipes) == len(claroes) == 45
    assert np.abs(bipes - esperado).max() < UM_QUADRO
    assert np.abs(claroes - esperado).max() < UM_QUADRO
    assert np.abs(bipes - claroes).max() < UM_QUADRO

    video = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=avg_frame_rate,nb_frames", "-of",
         "json", str(saida)], capture_output=True, text=True, check=True).stdout)["streams"][0]
    assert video["avg_frame_rate"] == "30/1"
    assert int(video["nb_frames"]) == round(passado * 30)


def test_emenda_no_meio_de_um_tom_nao_estala(tmp_path):
    """O degrau entre duas amostras vizinhas na emenda não passa de duas vezes o normal do próprio som."""
    fonte = tmp_path / "fonte.mov"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=8", "-f", "lavfi", "-i",
                     "sine=frequency=220:sample_rate=48000:duration=8,volume=12dB", "-c:v", "libx264",
                     "-preset", "ultrafast", "-c:a", "pcm_s16le", str(fonte)])
    faixas = [(0.5, 1.5007), (1.9023, 3.1), (3.5031, 4.4), (5.0012, 6.0)]
    saida = tmp_path / "corte.mp4"
    renderizar_final(Receita(faixas, [], [], encerramento=False), fonte, None, tmp_path, saida)
    degraus = np.abs(np.diff(_som(saida)[4410:-4410]))
    assert degraus.max() <= 2 * np.percentile(degraus, 99)


def test_corte_com_muitas_emendas_cabe_na_linha_de_comando(tmp_path, monkeypatch):
    """O Windows recusa comando com mais de 32767 caracteres; 80 emendas passam disso, e o filtro vai num arquivo."""
    fonte = tmp_path / "fonte.mov"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=26", "-f", "lavfi", "-i",
                     "sine=duration=26", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", str(fonte)])
    comandos = []
    original = render.executar_ffmpeg
    monkeypatch.setattr(render, "executar_ffmpeg", lambda args, cwd=None: (comandos.append(args), original(args, cwd)))
    faixas = [(round(k * 0.3, 3), round(k * 0.3 + 0.2, 3)) for k in range(80)]
    saida = tmp_path / "corte.mp4"
    render.renderizar_final(Receita(faixas, [], [], encerramento=False), fonte, None, tmp_path, saida)
    assert sum(len(a) + 3 for a in comandos[0]) < 32767
    assert sondar(saida).duracao == pytest.approx(16, abs=0.1)


def test_quadros_somam_o_total_mesmo_com_pedacos_menores_que_um_quadro():
    faixas = [(0.0, 0.01), (1.0, 1.013), (2.0, 2.011), (3.0, 4.0)]
    quadros = quadros_dos_segmentos([(a, b, None) for a, b in faixas])
    assert sum(quadros) == round(sum(b - a for a, b in faixas) * 30) and min(quadros) >= 0
