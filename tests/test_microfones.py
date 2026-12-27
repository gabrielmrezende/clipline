"""Voz num lado só: o que sai em cada ouvido, medido no arquivo final."""
import subprocess

import numpy as np
import pytest

from esteira import config, microfones, render
from esteira.receita import Receita

TAXA = 48000
RUIDO = np.random.default_rng(1)


def _fala(segundos, semente, volume_db=-20.0):
    """Ruído de fala: voz diferente por semente, em sílabas."""
    ruido = np.random.default_rng(semente).normal(0, 1, int(segundos * TAXA))
    som = np.convolve(ruido, np.ones(40) / 40, "same")
    t = np.arange(len(som)) / TAXA
    return som / som.std() * 10 ** (volume_db / 20) * (t % 0.5 < 0.4)


def _duas_pessoas(vazamento_db, cada=4):
    """A Ana no esquerdo e depois a Bia no direito, `cada` segundos, uma vazando para o microfone da outra."""
    zero, vaza = np.zeros(cada * TAXA), 10 ** (-vazamento_db / 20)
    ana, bia = np.r_[_fala(cada, 1), zero], np.r_[zero, _fala(cada, 2)]
    return np.stack([ana + vaza * np.roll(bia, 96), bia + vaza * np.roll(ana, 96)], 1)


def _um_canal(ruido_db=None):
    voz = _fala(8, 1)
    outro = np.zeros(len(voz)) if ruido_db is None else RUIDO.normal(0, 10 ** (ruido_db / 20), len(voz))
    return np.stack([voz, outro], 1)


def _sala_em_estereo():
    """Duas pessoas, uma mais para cada lado, com o eco da sala diferente em cada microfone."""
    def eco(som, semente):
        cauda = np.random.default_rng(semente).normal(0, 0.05, 4000) * np.exp(-np.arange(4000) / 1200)
        cauda[0] = 1
        return np.convolve(som, cauda)[:len(som)]

    zero = np.zeros(4 * TAXA)
    ana, bia = np.r_[_fala(4, 1), zero], np.r_[zero, _fala(4, 2)]
    return np.stack([eco(ana + 0.6 * bia, 3), eco(0.6 * ana + bia, 4)], 1)


@pytest.mark.parametrize(("som", "esperado"), [
    (_duas_pessoas(60), microfones.SOMA),
    (_duas_pessoas(10), microfones.SOMA),
    (_um_canal(), microfones.SO_ESQUERDO),
    (_um_canal(ruido_db=-50), microfones.SO_ESQUERDO),
    (_um_canal()[:, ::-1], microfones.SO_DIREITO),
    (_um_canal()[:, [0, 0]] * [1, -1], microfones.DESINVERTE),
    (_um_canal()[:, [0, 0]], ""),
    (_sala_em_estereo(), ""),
    (np.zeros((8 * TAXA, 2)), ""),
    (np.zeros((10, 2)), ""),
], ids=["duas", "duas com vazamento", "canal mudo", "canal com chiado", "mudo à esquerda", "invertido", "mono", "sala",
        "silêncio", "curto"])
def test_escolha_do_filtro(som, esperado):
    assert microfones.filtro_dos_lados(som[::6]) == esperado


def _video(caminho, som):
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30", "-f", "f32le", "-ar", str(TAXA),
         "-ac", "2", "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-shortest", "-c:a", "pcm_f32le", str(caminho)],
        input=som.astype(np.float32).tobytes(), check=True)
    return caminho


def _lados(arquivo, de, ate):
    cru = subprocess.run(["ffmpeg", "-v", "error", "-i", str(arquivo), "-ar", str(TAXA), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    som = np.frombuffer(cru, np.float32).reshape(-1, 2)[int(de * TAXA):int(ate * TAXA)]
    return 10 * np.log10((som**2).mean(0) + 1e-12)


@pytest.mark.parametrize("ligada", [False, True])
def test_no_corte_cada_pessoa_sai_nos_dois_lados_no_volume_dela(tmp_path, monkeypatch, ligada):
    monkeypatch.setattr(config, "atual", lambda: config.Config(voz_juntar_lados=ligada))
    fonte = _video(tmp_path / "fonte.mov", _duas_pessoas(20, cada=2))
    saida = tmp_path / "corte.mp4"
    render.renderizar_final(Receita([(0.0, 4.0)], [], [], encerramento=False), fonte, None, tmp_path, saida)
    for de, ate, lado in ((0.5, 1.5, 0), (2.5, 3.5, 1)):
        volume, original = _lados(saida, de, ate), _lados(fonte, de, ate)
        if ligada:
            assert abs(volume[0] - volume[1]) < 0.5
            assert volume[lado] == pytest.approx(original[lado], abs=1)  # nem 6 dB mais baixo, nem mais alto
        else:
            assert volume == pytest.approx(original, abs=1)  # sem a chave, o som de sempre
