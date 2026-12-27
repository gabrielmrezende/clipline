import numpy as np
import pytest
from tests.auxiliares_voz import escuta

from esteira import voz_no_som
from esteira.voz_no_som import PASSO


def _perto(trechos, certos):
    assert len(trechos) == len(certos), trechos
    for achado, certo in zip(trechos, certos):
        assert achado == pytest.approx(certo, abs=PASSO)


def test_a_pausa_com_ruido_alto_continua_vazia():
    # Rua, música ou ventilador: o som é alto, e ninguém fala.
    som = escuta(10, [(0, 4), (6, 10)], fundo=-22, voz=-12)
    _perto(som.vazios(3.5, 6.0), [(4, 6)])


def test_um_estalo_nao_e_voz():
    som = escuta(10, [(0, 4), (6, 10)], sons=[(5, 5.06, 0.9, -10)])
    _perto(som.vazios(4, 6), [(4, 6)])


def test_a_risada_fica_mesmo_quando_o_detector_duvida():
    som = escuta(10, [(0, 4), (7, 10)], sons=[(5, 6, 0.3, -20)])
    _perto(som.vazios(4, 7), [(4, 5), (6, 7)])
    assert not som.tem_voz(5, 6)  # mas não é uma palavra


def test_musica_alta_sem_voz_e_vazia():
    som = escuta(10, [(0, 4), (7, 10)], sons=[(4.2, 6.8, 0.05, -12)])
    _perto(som.vazios(4, 7), [(4, 7)])


def test_com_a_fala_no_volume_do_ruido_a_duvida_conta_como_voz():
    som = escuta(20, [(0, 4), (7, 20)], sons=[(5, 6, 0.4, -44)], fundo=-46, voz=-42)
    assert som.fala_baixa(4, 7)
    _perto(som.vazios(4, 7), [(4, 5), (6, 7)])
    som.vazias = [(4.0, 7.0)]  # ouvido de novo, sem nenhuma palavra: era ruído
    _perto(som.vazios(4, 7), [(4, 7)])


def test_o_que_foi_ouvido_de_novo_nao_apaga_voz_clara():
    som = escuta(20, [(0, 4), (5, 6), (7, 20)], fundo=-46, voz=-42, vazias=[(4.0, 7.0)])
    _perto(som.vazios(4, 7), [(4, 5), (6, 7)])


def test_guarda_e_le_de_novo(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"som")
    antes = escuta(5, [(1, 3)], vazias=[(3.0, 4.0)])
    voz_no_som.guardar(tmp_path, video, antes)
    depois = voz_no_som.ler(tmp_path, video)
    assert depois.vazias == [(3.0, 4.0)]
    assert np.abs(depois.chance - antes.chance).max() < 0.01 and np.abs(depois.volume - antes.volume).max() <= 0.5
    video.write_bytes(b"outra gravacao")
    assert voz_no_som.ler(tmp_path, video) is None


def test_escuta_estragada_e_como_se_nao_houvesse(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"som")
    (tmp_path / "transcricao").mkdir()
    (tmp_path / "transcricao" / voz_no_som.ARQUIVO).write_bytes(b"nada disso")
    assert voz_no_som.ler(tmp_path, video) is None


def test_sem_o_detector_devolve_none(monkeypatch, tmp_path):
    monkeypatch.setattr(voz_no_som, "_detector", lambda: None)
    assert voz_no_som.medir(np.zeros(16000, np.float32)) is None
    assert voz_no_som.do_trecho(tmp_path, tmp_path / "v.mp4", 0, 1) is None


def test_mede_o_volume_e_a_chance_de_cada_passo(monkeypatch):
    monkeypatch.setattr(voz_no_som, "_detector", lambda: lambda som: np.linspace(0, 1, len(som) // 512))
    tom = np.full(512 * 4 + 100, 0.1, np.float32)
    som = voz_no_som.medir(tom, inicio=30.0)
    assert len(som.chance) == len(som.volume) == 4
    assert som.volume == pytest.approx([-20.0] * 4, abs=0.01)
    assert som.fim == pytest.approx(30 + 4 * PASSO)
