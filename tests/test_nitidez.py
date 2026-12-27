"""O que o quadro cheio mede na imagem: definição, desenho ou câmera, a parte com conteúdo e as fusões."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from esteira import nitidez
from esteira.enquadrar import Cena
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
    tela, da_camera = nitidez.cores_e_tracos(_tela()), nitidez.cores_e_tracos(camera)
    assert nitidez.e_grafica([tela]) and not nitidez.e_grafica([da_camera]) and not nitidez.e_grafica([])
    assert nitidez.e_grafica([(0.95, 0.008), (0.75, 0.036)])  # o desenho no começo ainda quase não tem traços
    assert not nitidez.e_grafica([(0.7, 0.005), (0.7, 0.005)])  # câmera em fundo escuro e liso


def test_area_do_desenho_conta_o_que_aparece_no_fim(tmp_path):
    """O traço da direita só entra nos últimos 20% da cena: a área não pode cortá-lo."""
    video = tmp_path / "desenho.mp4"
    caixas = ",".join(f"drawbox=x={150 + 22 * k}:y={120 + 9 * k}:w=10:h=300:color=black:t=fill" for k in range(20))
    executar_ffmpeg([
        "-y", "-f", "lavfi", "-i", "color=c=white:s=1280x720:r=25:d=10", "-vf",
        f"{caixas},drawbox=x=1150:y=200:w=12:h=200:color=black:t=fill:enable='gt(t,8)'",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)])
    olhar = nitidez.olhar_cena(video, {}, Cena(0, 10, []), [])
    assert olhar.grafica and olhar.area[2] >= 1162 / 1280 and olhar.area[0] > 0.05


def test_area_com_conteudo_tira_so_as_margens():
    x0, y0, x1, y1 = nitidez.area_com_conteudo([np.asarray(_tela().convert("L"))])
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


def _fotos(*cenas):
    """Miniaturas a 5 por segundo: cada cena é (cor da mancha, quadros, quanto treme)."""
    sorteio, quadros = np.random.default_rng(1), []
    for semente, quantos, treme in cenas:
        base = np.repeat(np.repeat(np.random.default_rng(semente).integers(40, 200, (9, 16, 3)), 4, axis=0), 4, axis=1)
        quadros += [(base + sorteio.normal(0, treme, base.shape)).astype(np.float32) for _ in range(quantos)]
    return quadros


def test_fotos_que_se_trocam_devagar_tem_uma_troca_so():
    a, b = _fotos((1, 15, 2)), _fotos((2, 15, 2))
    meio = [(a[-1] * (1 - k) + b[0] * k) for k in (0.25, 0.5, 0.75)]
    (troca,) = nitidez.achar_degraus([*a, *meio, *b], 100.0)
    assert troca == pytest.approx(103.3, abs=0.3)


def test_camera_que_aparece_pouco_entre_duas_fotos_tem_as_duas_trocas():
    trocas = nitidez.achar_degraus(_fotos((1, 15, 1), (2, 7, 4), (3, 15, 1)), 0.0)
    assert trocas == [pytest.approx(3.0, abs=0.4), pytest.approx(4.4, abs=0.4)]


def test_tranco_na_camera_da_mao_nao_e_troca():
    imagem = np.random.default_rng(5).integers(0, 255, (36, 70, 3)).astype(np.float32)
    quadros = [imagem[:, 2:66]] * 15 + [imagem[:, 5:69]] * 15  # a mesma cena, três pontos para o lado
    assert float(np.abs(quadros[0] - quadros[-1]).mean()) > nitidez.DEGRAU_DA_IMAGEM
    assert nitidez.achar_degraus(quadros, 0.0) == []


def test_limites_que_se_encostam_viram_um():
    assert nitidez.com_transicoes([0.0, 10.0], [3.0, 3.4, 9.5]) == [0.0, 3.0, 10.0]


def _corte(monkeypatch, imagens):
    monkeypatch.setattr(nitidez, "_abrir_quadros", lambda v, tempos, largura=0: [
        (t, Image.fromarray(imagens(i))) for i, t in enumerate(tempos)])


def test_corte_parado_e_a_capa_e_nao_gente_quieta(monkeypatch):
    capa = np.random.default_rng(3).integers(0, 255, (180, 320, 3)).astype(np.uint8)
    _corte(monkeypatch, lambda i: capa)
    assert nitidez.corte_parado("v", 0, 60, []) == (0.0, 0.0, 1.0, 1.0)
    assert nitidez.corte_parado("v", 0, 60, [[t, 0, 0.004] for t in range(50)]) is not None  # o rosto da foto não fala
    assert nitidez.corte_parado("v", 0, 60, [[t, 0, 0.12] for t in range(50)]) is None
    _corte(monkeypatch, lambda i: np.roll(capa, 40 * i, axis=1))
    assert nitidez.corte_parado("v", 0, 60, []) is None
