"""Os efeitos de som e a batida da música, medidos no próprio som."""

import numpy as np
import pytest

from esteira.estudio import ritmo, sons


@pytest.mark.parametrize("nome", sons.NOMES)
def test_cada_efeito_e_curto_nao_estoura_e_nao_estala(nome):
    onda = sons.onda(nome)
    assert 0.03 < sons.duracao(nome) < 2
    assert np.abs(onda).max() == pytest.approx(sons.PICO, abs=1e-3)
    assert abs(onda[0]) < 0.02 and abs(onda[-1]) < 0.002
    assert abs(onda.mean()) < 0.02  # sem corrente contínua, que faria um baque


@pytest.mark.parametrize("nome", sons.ATAQUE)
def test_o_ponto_forte_esta_onde_se_diz(nome):
    onda = np.convolve(np.abs(sons.onda(nome)), np.ones(960) / 960, "same")
    assert np.argmax(onda) / sons.TAXA == pytest.approx(sons.ATAQUE[nome], abs=0.05)


def test_o_arquivo_e_gravado_uma_vez(tmp_path):
    arquivo = sons.garantir("sopro", tmp_path / "sons")
    marca = arquivo.stat().st_mtime_ns
    assert sons.garantir("sopro", tmp_path / "sons").stat().st_mtime_ns == marca
    assert [a.name for a in (tmp_path / "sons").iterdir()] == ["sopro.wav"]


def _musica(andamento: float, segundos: float = 20, inicio: float = 0.4) -> np.ndarray:
    """Bumbo em cada tempo (mais forte no primeiro de quatro), chimbal no meio e um acorde de fundo."""
    t = np.arange(round(segundos * ritmo.TAXA)) / ritmo.TAXA
    som = 0.05 * (np.sin(2 * np.pi * 220 * t) + np.sin(2 * np.pi * 277 * t))
    passo = 60 / andamento
    for n in range(int((segundos - inicio) / passo)):
        for quando, frequencia, forca, some in ((n * passo, 60, 0.9 if n % 4 == 0 else 0.5, 18), ((n + 0.5) * passo, 6000, 0.12, 60)):
            k = round((inicio + quando) * ritmo.TAXA)
            resto = t[:max(0, len(t) - k)][:8000]
            som[k:k + len(resto)] += forca * np.sin(2 * np.pi * frequencia * resto) * np.exp(-resto * some)
    return som.astype(np.float32)


@pytest.mark.parametrize("andamento", [72, 84, 96, 120, 128])
def test_acha_o_andamento_e_cada_batida(andamento):
    medido = ritmo.medir(_musica(andamento))
    assert medido.andamento == pytest.approx(andamento, rel=0.02)
    certas = 0.4 + np.arange(200) * 60 / andamento
    erros = [np.abs(certas - b).min() for b in medido.batidas if 1 < b < 18]
    assert np.median(erros) < 0.02 and max(erros) < 0.05  # menos de dois quadros
    forte = [round((b - 0.4) / (60 / andamento)) % 4 for b in medido.fortes if 1 < b < 18]
    assert set(forte) == {0}


def test_sem_batida_clara_nao_inventa_batida():
    chiado = np.random.default_rng(1).normal(0, 0.1, 15 * ritmo.TAXA).astype(np.float32)
    assert ritmo.medir(chiado).batidas == ()
    assert ritmo.medir(np.zeros(15 * ritmo.TAXA, np.float32)).batidas == ()
    assert ritmo.medir(np.zeros(100, np.float32)) == ritmo.SEM_RITMO
