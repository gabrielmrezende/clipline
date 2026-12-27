import wave

import numpy as np
import pytest

from esteira import config, render, ruido
from esteira.receita import Receita
from esteira.vozes import ErroVozes
from tests.test_volume import _gravar, _nivel, _tom

TAXA = ruido.TAXA
SEGUNDOS = 6


def _fala(segundos=SEGUNDOS):
    """Sílabas: um zumbido que liga e desliga, com um segundo de pausa a cada três."""
    t = np.arange(int(segundos * TAXA)) / TAXA
    abre = (np.sin(2 * np.pi * 4 * t) > -0.2) & (t % 3 < 2)
    return (0.3 * abre * np.sign(np.sin(2 * np.pi * 140 * t)) * np.exp(-((t * 140 % 1) * 3))).astype(np.float32)


def _chiado(volume, segundos=SEGUNDOS):
    return (volume * np.random.default_rng(1).normal(size=int(segundos * TAXA))).astype(np.float32)


def _acorde(volume, segundos=SEGUNDOS):
    t = np.arange(int(segundos * TAXA)) / TAXA
    return (volume * sum(np.sin(2 * np.pi * f * t) for f in (262, 330, 392, 523))).astype(np.float32)


@pytest.fixture
def limpar(monkeypatch, tmp_path):
    """`limpar` com o som na memória e um limpador que sabe a resposta: devolve a fala sem o fundo."""
    vezes = []

    def rodar(fundo, fala=None):
        fala = _fala() if fala is None else fala
        som = fala + fundo
        monkeypatch.setattr(ruido, "ler_som", lambda *a: som)
        monkeypatch.setattr(ruido, "disponivel", lambda: True)

        def limpador(pedaco):
            vezes.append(len(pedaco))
            onde = 0 if len(pedaco) == len(som) else next(i for i in range(0, len(som)) if som[i] == pedaco[0])
            return fala[onde:onde + len(pedaco)]

        video = tmp_path / "v.mkv"
        if not video.exists():
            video.write_bytes(b"x")
        return ruido.limpar(video, 0, SEGUNDOS, tmp_path / "trabalho", criar=lambda: limpador)

    rodar.vezes = vezes
    return rodar


def _ler(arquivo):
    with wave.open(str(arquivo)) as aberto:
        return np.frombuffer(aberto.readframes(aberto.getnframes()), "<i2") / 32767


def test_o_barulho_que_atrapalha_baixa_14_db_e_a_fala_fica(limpar):
    fundo = _chiado(0.05)
    limpo = limpar(fundo)
    assert limpo.acima < ruido.FALA_SOBRE_O_BARULHO
    sobrou = _ler(limpo.arquivo) - _fala()
    assert 20 * np.log10(np.std(sobrou) / np.std(fundo)) == pytest.approx(-14, abs=0.3)


def test_sala_silenciosa_nem_abre_o_modelo(limpar):
    assert limpar(_chiado(0.0005)) is None and limpar.vezes == []


def test_musica_de_fundo_nao_e_barulho(limpar):
    assert limpar(_acorde(0.03)) is None and limpar.vezes


def test_montar_de_novo_nao_limpa_de_novo(limpar):
    primeiro = limpar(_chiado(0.05))
    quantas = len(limpar.vezes)
    assert limpar(_chiado(0.05)) == primeiro and len(limpar.vezes) == quantas


def test_a_medida_acompanha_o_barulho():
    fala = _fala()
    medidas = [ruido.fala_sobre_o_barulho(fala, _chiado(v)) for v in (0.01, 0.02, 0.04)]
    assert np.diff(medidas) == pytest.approx([-6, -6], abs=0.2)


def test_sem_o_pacote_o_corte_sai_e_o_aviso_diz_o_que_fazer(monkeypatch, tmp_path):
    monkeypatch.setattr(ruido, "ler_som", lambda *a: _fala() + _chiado(0.05))
    monkeypatch.setattr(ruido, "disponivel", lambda: False)
    (tmp_path / "v.mkv").write_bytes(b"x")
    arquivo, aviso = render._sem_barulho(tmp_path / "v.mkv", 0, 6, tmp_path, "")
    assert arquivo is None and "clipline preparar" in aviso


def test_o_corte_usa_o_som_limpo_so_com_a_chave_ligada(monkeypatch, tmp_path):
    fonte = _gravar(tmp_path / "fonte.mov", _tom(4, -20), video=True)
    baixo = _gravar(tmp_path / "limpo.wav", _tom(4, -40))
    monkeypatch.setattr(ruido, "limpar", lambda *a: ruido.Limpo(baixo, 5.0))
    receita = Receita([(0.5, 3.5)], [], [], encerramento=False)
    niveis = {}
    for ligada in (False, True):
        monkeypatch.setattr(config, "atual", lambda ligada=ligada: config.Config(voz_limpar_ruido=ligada))
        saida = tmp_path / f"{ligada}.mp4"
        render.renderizar_final(receita, fonte, None, tmp_path, saida)
        niveis[ligada] = _nivel(saida, 0.5, 2.5)
    assert niveis[False] - niveis[True] == pytest.approx(20, abs=1)


def test_modelo_baixado_com_outra_soma_nao_e_usado(monkeypatch, tmp_path):
    monkeypatch.setattr(ruido, "baixar_conferido", lambda url, destino, sha: (_ for _ in ()).throw(ErroVozes("SHA-256 diferente")))
    with pytest.raises(ErroVozes, match="SHA-256"):
        ruido.garantir_modelo(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_se_o_modelo_nao_reconhece_a_fala_o_som_fica_como_esta(limpar):
    assert limpar(_chiado(0.5)) is None and limpar.vezes
