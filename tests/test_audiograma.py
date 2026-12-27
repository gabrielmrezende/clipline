"""A onda da voz e o título na tela de um corte sem imagem que se mexa."""

import numpy as np
import pytest
from PIL import Image

from esteira import audiograma
from esteira.audiograma import com_a_onda, desenhar_titulo, filtro_do_titulo, intervalos, quebrar, titulo_dos_planos
from esteira.midia import executar_ffmpeg, sondar
from esteira.planos import Plano
from esteira.quadro import Fonte, disposicao, plano_com_titulo, plano_de_cartao, plano_em_pe
from esteira.quadro_filtros import ALTURA_DA_ONDA, VAO_DA_ONDA, filtro_do_quadro, lugar_do_cartao

HD, LEGENDA = Fonte(1280, 720), 1240


def test_intervalos_no_tempo_do_corte_pronto():
    """Um trecho tirado do meio do cartão não abre um buraco na onda; a foto que cobre a tela, sim."""
    cartao, outro = plano_de_cartao(100, 130), Plano(130, 140)
    segmentos = [(100, 105, cartao), (107, 110, cartao), (130, 134, outro), (110, 112, cartao)]
    assert [(a, b) for a, b, _ in intervalos(segmentos)] == [(0, 8), (12, 14)]
    assert intervalos([(0, 5, outro)]) == []


def test_sem_cartao_o_filtro_continua_o_mesmo():
    partes = ["[0:a]anull[aprin]"]
    assert com_a_onda(partes, "vprin", [(0, 5, Plano(0, 5))], HD, LEGENDA, "0xFFCC00") == "vprin"
    assert partes == ["[0:a]anull[aprin]"]


def test_o_cartao_mostra_a_imagem_inteira_e_a_onda_da_voz(tmp_path):
    Image.new("RGB", (1280, 720), (30, 60, 200)).save(tmp_path / "capa.png")
    plano = plano_de_cartao(0, 2)
    partes = [filtro_do_quadro("0:v", "vprin", plano, 1280, 720, 0, 2, LEGENDA), "[1:a]anull[aprin]"]
    video = com_a_onda(partes, "vprin", [(0, 2, plano)], HD, LEGENDA, "0xFFCC00")
    executar_ffmpeg(["-y", "-loop", "1", "-framerate", "30", "-t", "2", "-i", str(tmp_path / "capa.png"), "-f", "lavfi", "-t", "2",
                     "-i", "sine=frequency=300", "-filter_complex", ";".join(partes), "-map", f"[{video}]", "-map", "[aprin]",
                     "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", str(tmp_path / "s.mp4")])
    executar_ffmpeg(["-y", "-ss", "1", "-i", str(tmp_path / "s.mp4"), "-frames:v", "1", str(tmp_path / "q.png")])
    tela = np.asarray(Image.open(tmp_path / "q.png").convert("RGB")).astype(int)
    largura, altura, x, y = lugar_do_cartao(plano, HD, LEGENDA)
    assert y + altura + VAO_DA_ONDA + ALTURA_DA_ONDA < LEGENDA
    assert tela[y + altura // 2, x + largura // 2, 2] > 170  # a capa
    assert tela[y + 2, x + 2, 2] < 150  # o canto é redondo: ali já é o fundo
    onda = tela[y + altura + VAO_DA_ONDA:y + altura + VAO_DA_ONDA + ALTURA_DA_ONDA]
    amarelo = (onda[..., 0] > 180) & (onda[..., 2] < 110)
    assert 0.05 < amarelo.mean() < 0.6
    colunas = np.flatnonzero(amarelo.any(axis=0))
    assert abs((colunas[0] + colunas[-1]) / 2 - 540) < 12  # no meio da tela


def test_titulo_do_corte_e_o_do_plano():
    plano = plano_com_titulo(0, 60, " Quanto custa? ")
    assert disposicao(plano) == "inteiro" and titulo_dos_planos([plano]) == "Quanto custa?"
    assert titulo_dos_planos([plano_em_pe(0, 60), Plano(0, 5)]) == ""


@pytest.mark.parametrize("texto", [
    "Quanto?", "O erro que quase fechou a empresa", "Otorrinolaringologistas desaconselham",
    "Por que ninguém explica direito quanto custa mesmo manter uma empresa aberta no Brasil hoje em dia",
])
def test_titulo_cabe_centralizado(tmp_path, texto):
    with Image.open(desenhar_titulo(texto, tmp_path / "t.png")) as imagem:
        largura, altura = imagem.size
        x0, y0, x1, y1 = imagem.getchannel("A").getbbox()
    assert x0 >= 0 and x1 <= largura and y0 >= 0 and y1 <= altura
    assert abs((x0 + x1) / 2 - largura / 2) < 12 and abs((y0 + y1) / 2 - altura / 2) < 45
    assert x1 - x0 > largura * 0.4  # grande


def test_linhas_equilibradas():
    medir = len
    assert quebrar("a bb ccc", medir, 4) == ["a bb", "ccc"] and quebrar("", medir, 4) == [""]
    linhas = audiograma._equilibrar("um dois três quatro cinco seis sete oito nove dez", medir, 34)
    assert len(linhas) == 2 and abs(len(linhas[0]) - len(linhas[1])) < 10


def test_o_titulo_fica_na_tela_ate_o_fim(tmp_path):
    """O filtro certo no papel já deixou o título transparente o corte inteiro: aqui se olha a imagem."""
    titulo, video, quadro = desenhar_titulo("Quanto custa?", tmp_path / "t.png"), tmp_path / "v.mp4", tmp_path / "q.png"
    executar_ffmpeg([
        "-y", "-f", "lavfi", "-i", "color=black:s=1080x1920:r=30:d=2", "-i", str(titulo), "-filter_complex",
        filtro_do_titulo(1, "0:v", "v"), "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        str(video)])
    for segundo in ("0.8", "1.8"):
        executar_ffmpeg(["-y", "-ss", segundo, "-i", str(video), "-frames:v", "1", str(quadro)])
        with Image.open(quadro) as imagem:
            assert np.asarray(imagem.convert("L")).max() > 230
    assert sondar(video).duracao == pytest.approx(2, abs=0.1)
