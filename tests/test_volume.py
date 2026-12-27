"""Volume por pessoa: mede o som que sai, não o texto do filtro."""
import subprocess

import numpy as np
import pytest

from esteira import config, montar, render, volume
from esteira.enquadrar import TrechoVoz
from esteira.midia import executar_ffmpeg
from esteira.receita import Musica, Receita

TAXA = 48000


def _tom(segundos, volume_db, frequencia=300.0):
    """Sílabas de um tom, com 0,1 s de pausa a cada 0,5 s: mais parecido com fala do que um tom contínuo."""
    t = np.arange(int(segundos * TAXA)) / TAXA
    return np.sin(2 * np.pi * frequencia * t) * 10 ** (volume_db / 20) * (t % 0.5 < 0.4)


def _gravar(caminho, som, video=False):
    entrada = ["-f", "lavfi", "-i", "color=gray:s=320x180:r=30"] if video else []
    codigos = ["-c:v", "libx264", "-preset", "ultrafast", "-shortest"] if video else []
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *entrada, "-f", "f32le", "-ar", str(TAXA), "-ac", "1", "-i", "-", *codigos,
         "-c:a", "pcm_f32le", str(caminho)], input=som.astype(np.float32).tobytes(), check=True)
    return caminho


def _nivel(arquivo, de, ate):
    cru = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(arquivo), "-af", "pan=mono|c0=c0", "-ar", str(TAXA), "-f", "f32le", "-"],
        capture_output=True, check=True).stdout
    som = np.frombuffer(cru, np.float32)[int(de * TAXA):int(ate * TAXA)]
    return 20 * np.log10(np.sqrt(np.mean(som**2)))


def _nivelado(tmp_path, som, faixas, vozes):
    origem = _gravar(tmp_path / "fala.wav", som)
    curva = volume.nivelar(origem, faixas, vozes)
    saida = tmp_path / "nivelada.wav"
    executar_ffmpeg(["-y", "-i", str(origem), "-filter_complex",
                     ";".join([*render._filtro_das_falas([(a, b, None) for a, b in faixas], 0, "s"),
                               volume.filtro_por_pessoa("s", "o", curva)]), "-map", "[o]", str(saida)])
    return saida


ANA_BIA = [TrechoVoz(0, 6, "V1"), TrechoVoz(6, 12, "V2"), TrechoVoz(12, 18, "V1"), TrechoVoz(18, 24, "V2")]


def _ana_alta_bia_baixa(diferenca):
    return np.concatenate([_tom(6, -20), _tom(6, -20 - diferenca)] * 2)


def test_quem_fala_12_db_mais_baixo_chega_no_mesmo_volume(tmp_path):
    saida = _nivelado(tmp_path, _ana_alta_bia_baixa(12), [(1.0, 11.0), (13.0, 23.0)], ANA_BIA)
    ana, bia = _nivel(saida, 0.5, 4.5), _nivel(saida, 5.5, 9.5)
    assert abs(ana - bia) < 1
    assert abs(_nivel(saida, 10.5, 14.5) - _nivel(saida, 15.5, 19.5)) < 1  # depois da emenda também


def test_um_segundo_da_pessoa_alta_no_turno_errado_nao_estraga_a_medida(tmp_path):
    som = _ana_alta_bia_baixa(12)
    som[7 * TAXA:8 * TAXA] = _tom(1, -20)  # a Ana falou aqui, mas o vozes.json diz que foi a Bia
    saida = _nivelado(tmp_path, som, [(0.0, 24.0)], ANA_BIA)
    assert abs(_nivel(saida, 0.5, 5.5) - _nivel(saida, 9.0, 11.5)) < 1
    assert _nivel(saida, 7.1, 7.9) - _nivel(saida, 0.5, 5.5) < 5  # e ela não sobe os 12 dB junto


def test_ninguem_fala_mais_alto_por_causa_da_vizinha():
    ganhos = {"V1": 0.0, "V2": 12.0}
    juntas = volume.ganho_no_tempo([(0, 5, "V1"), (4, 9, "V2"), (11, 14, "V1")], ganhos)
    assert [(round(t, 2), g) for t, g in juntas if g == 12.0] == [(5.1, 12.0)]  # só depois de a V1 terminar
    assert volume._ganho_em(juntas, 4.5) == 0.0  # as duas falando
    assert volume._ganho_em(juntas, 10.0) == 0.0  # a pausa antes de a V1 voltar


def test_ganho_tem_teto_e_diferenca_pequena_fica():
    assert volume.ganhos_por_pessoa({"V1": -20.0, "V2": -40.0, "V3": -20.6}) == {"V1": 0.0, "V2": 12.0, "V3": 0.0}


@pytest.mark.parametrize("vozes", [[], [TrechoVoz(0, 24, "V1")]])
def test_sem_vozes_ou_com_uma_pessoa_nada_muda(tmp_path, vozes):
    assert volume.nivelar(_gravar(tmp_path / "f.wav", _ana_alta_bia_baixa(12)), [(0.0, 24.0)], vozes) == []


def test_curva_com_centenas_de_mudancas_passa_no_ffmpeg(tmp_path):
    origem = _gravar(tmp_path / "f.wav", _tom(4, -20))
    curva = [(k * 0.01, 6.0 * (k % 2)) for k in range(400)]
    executar_ffmpeg(["-y", "-i", str(origem), "-filter_complex", volume.filtro_por_pessoa("0:a", "o", curva), "-map",
                     "[o]", str(tmp_path / "o.wav")])


@pytest.mark.parametrize("lufs", [None, -14.0])
def test_corte_montado_sai_com_as_pessoas_a_no_maximo_3_db(tmp_path, lufs):
    fonte = _gravar(tmp_path / "fonte.mov", np.concatenate([_tom(3, -20), _tom(3, -32)]), video=True)
    receita = Receita([(0.0, 6.0)], [], [], encerramento=False, lufs=lufs)
    niveis = {}
    for nome, vozes in (("sem", ()), ("com", [TrechoVoz(0, 3, "V1"), TrechoVoz(3, 6, "V2")])):
        saida = tmp_path / f"{nome}.mp4"
        render.renderizar_final(receita, fonte, None, tmp_path, saida, vozes=vozes)
        niveis[nome] = abs(_nivel(saida, 0.5, 2.5) - _nivel(saida, 3.5, 5.5))
    assert niveis["sem"] > 6
    assert niveis["com"] < 3


def test_montar_so_usa_as_vozes_com_a_chave_ligada(tmp_path, monkeypatch):
    (tmp_path / "transcricao").mkdir()
    (tmp_path / "transcricao" / "vozes.json").write_text('{"trechos": [{"inicio": 0, "fim": 1, "voz": "V1"}]}', "utf-8")
    assert montar._vozes_para_nivelar(tmp_path) == []  # sem a chave, o som de sempre
    monkeypatch.setattr(config, "atual", lambda: config.Config(voz_por_pessoa=True))
    assert montar._vozes_para_nivelar(tmp_path) == [TrechoVoz(0, 1, "V1")]
    assert montar._vozes_para_nivelar(tmp_path / "outra") == []  # separar as vozes é opcional


# --- o corte pronto no alvo ---------------------------------------------------------------------------------------


def test_o_ganho_se_acerta_medindo_de_novo_com_o_limitador():
    """Perto do teto, cada dB que se sobe rende menos: uma conta só ficaria abaixo do alvo."""
    pedidos = []

    def medir(ganho):
        pedidos.append(ganho)
        return -17.0 + ganho * 0.7

    ganho = volume.ganho_que_falta(medir, -14.0)
    assert abs(medir(ganho) + 14.0) <= 0.3 and len(pedidos) <= volume.PASSADAS + 1


@pytest.mark.parametrize("medida, esperado", [(float("-inf"), 0.0), (-70.0, 0.0), (-14.1, 0.0)])
def test_corte_mudo_ou_no_alvo_nao_ganha_nada(medida, esperado):
    assert volume.ganho_que_falta(lambda _: medida, -14.0) == esperado


def test_ganho_tem_teto_e_fica_com_o_mais_perto():
    assert volume.ganho_que_falta(lambda g: -40.0 + g, -14.0) == volume.ACERTO_MAXIMO


@pytest.mark.parametrize("com_musica", [False, True])
def test_fala_com_picos_altos_sai_no_alvo_e_sem_estourar(tmp_path, com_musica):
    """Sílabas com um estalo em cima, como um microfone de lapela: numa passada só, o loudnorm deixava 2 LU abaixo."""
    from esteira.conferencia import medir_som

    t = np.arange(40 * TAXA) / TAXA
    fala = _tom(40, -30) * (0.4 + 0.6 * np.abs(np.sin(1.3 * t))) * (t % 7 < 4.5)
    episodio = _gravar(tmp_path / "v.mov", fala + 0.8 * np.sin(2 * np.pi * 900 * t) * (t % 1.3 < 0.004), video=True)
    musica = None
    if com_musica:
        executar_ffmpeg(["-y", "-f", "lavfi", "-i", "sine=f=330:d=10", str(tmp_path / "m.mp3")])
        musica = Musica(str(tmp_path / "m.mp3"), -26.0, "M", "")
    receita = Receita([(1.0, 36.0)], [], [], encerramento=False, lufs=-14.0, musica=musica)
    render.renderizar_final(receita, episodio, tmp_path / "x", tmp_path, tmp_path / "corte.mp4")
    som = medir_som(tmp_path / "corte.mp4", 35.0)
    assert abs(som["lufs"] + 14) <= 0.5 and som["pico"] <= -1.0
    assert not (tmp_path / ".legenda_tmp").exists()
