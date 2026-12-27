"""O que o quadro cheio mede na imagem: definição, desenho ou câmera, a parte com conteúdo e as fusões."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from esteira import nitidez
from esteira.midia import executar_ffmpeg


def listras(largura=320, altura=200, passo=24):
    colunas = (np.arange(largura) // passo % 2) * 180 + 30
    return np.tile(colunas.astype(np.uint8), (altura, 1))


def borrar(cinza, raio):
    return np.asarray(Image.fromarray(cinza).filter(ImageFilter.GaussianBlur(raio)))


def test_borda_cresce_com_o_borrao():
    nitida, media, borrada = (nitidez.largura_das_bordas(borrar(listras(), r)) for r in (0.5, 1.5, 3))
    assert nitida < 2.5 < media < borrada


def test_imagem_lisa_nao_tem_medida():
    assert nitidez.largura_das_bordas(np.full((100, 100), 90, np.uint8)) is None


def test_ampliar_a_mesma_imagem_dobra_a_borda():
    """É o que faz a medida valer para o recorte: ampliar duas vezes dobra o borrão na tela."""
    pequena = borrar(listras(), 1.2)
    grande = np.asarray(Image.fromarray(pequena).resize((640, 400), Image.LANCZOS))
    assert nitidez.largura_das_bordas(grande) == pytest.approx(2 * nitidez.largura_das_bordas(pequena), rel=0.2)


def _tela(tamanho=(1280, 720)):
    tela = Image.new("RGB", tamanho, (250, 250, 250))
    desenho = ImageDraw.Draw(tela)
    for y in range(120, 620, 26):
        for x in range(160, 1100, 12):
            desenho.rectangle([x, y, x + 6, y + 14], fill=(20, 20, 20))
    return tela


def test_tela_de_computador_e_desenho_e_camera_nao():
    ruido = np.random.default_rng(1).normal(0, 12, (720, 1280, 3))
    degrade = np.linspace(40, 200, 1280)[None, :, None] * np.array([1.0, 0.8, 0.6])
    camera = Image.fromarray(np.clip(degrade + ruido, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))
    assert nitidez.e_grafica(_tela()) and not nitidez.e_grafica(camera)


def test_area_com_conteudo_tira_so_as_margens():
    x0, y0, x1, y1 = nitidez.area_com_conteudo(np.asarray(_tela().convert("L")))
    assert x0 <= 160 / 1280 and x1 >= 1100 / 1280 and y0 <= 120 / 720 and y1 >= 610 / 720  # o texto inteiro
    assert x0 > 0.05 and x1 < 0.95


def test_fusao_e_troca_de_camera_e_camera_andando_nao():
    parado = [5.0] * 20
    assert nitidez.achar_transicoes([*parado, 50, 70, 80, 80, 70, 50, *parado], 100.0) == [pytest.approx(105.0, abs=0.3)]
    assert nitidez.achar_transicoes([*parado, *[60.0] * 25, *parado], 0.0) == []


def test_fusao_num_video_de_verdade(tmp_path):
    video = tmp_path / "v.mp4"
    executar_ffmpeg([
        "-y", "-f", "lavfi", "-i", "color=c=0x204080:s=320x180:r=25:d=6", "-f", "lavfi", "-i", "color=c=0xE0C040:s=320x180:r=25:d=6",
        "-filter_complex", "[0][1]xfade=transition=fade:duration=0.6:offset=4", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)])
    (troca,) = nitidez.transicoes(video, 0, 9)
    assert troca == pytest.approx(4.3, abs=0.35)
    assert nitidez.com_transicoes([0.0, 4.2], [troca]) == [0.0, 4.2]  # já havia um corte seco ali
