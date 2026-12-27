"""As tarjas lisas em volta da imagem e o quadrinho de cada pessoa numa chamada dividida ou gravação de tela."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from esteira.enquadrar import Rosto
from esteira.moldura import INTEIRA, Parte, area_util, parte_que_muda, quadrinho, separar_quadrinhos
from esteira.planos import Plano

LARGURA, ALTURA = 640, 360
AZUL, VERMELHO, VERDE = (40, 70, 150), (170, 70, 60), (60, 140, 80)


def camera(largura, altura, cor, momento):
    """Uma câmera de mentira: manchas suaves em volta de `cor`, diferentes em cada momento."""
    sorteio = np.random.default_rng([momento, *cor])
    manchas = np.clip(np.array(cor) + sorteio.integers(-24, 24, (5, 8, 3)), 0, 255).astype(np.uint8)
    return Image.fromarray(manchas).resize((largura, altura), Image.Resampling.BICUBIC)


def colar(fundo, *pecas):
    """Três momentos de um quadro: `pecas` são (x0, y0, x1, y1, cor) em pixels, cada uma uma câmera."""
    quadros = []
    for momento in range(3):
        quadro = fundo.copy() if isinstance(fundo, Image.Image) else Image.new("RGB", (LARGURA, ALTURA), fundo)
        for x0, y0, x1, y1, cor in pecas:
            quadro.paste(camera(x1 - x0, y1 - y0, cor, momento), (x0, y0))
        quadros.append(np.asarray(quadro).astype(np.int16))
    return quadros


def em_pixels(area):
    return tuple(round(v * lado) for v, lado in zip(area, (LARGURA, ALTURA, LARGURA, ALTURA)))


# --- tarjas ---


@pytest.mark.parametrize("peca", [(80, 0, 560, 360), (60, 0, 640, 360), (0, 45, 640, 315), (100, 40, 540, 320)])
def test_tarja_lisa_sai_dos_lados_em_que_existe(peca):
    achada = em_pixels(area_util(colar((128, 128, 128), (*peca, AZUL))))
    assert achada == pytest.approx(peca, abs=4)


def test_legenda_por_cima_da_tarja_nao_esconde_a_tarja():
    quadros = colar((0, 0, 0), (80, 0, 560, 360, AZUL))
    for quadro in quadros:
        quadro[300:340, 20:620] = 255
    assert em_pixels(area_util(quadros)) == pytest.approx((80, 0, 560, 360), abs=4)


def test_fundo_escuro_de_verdade_nao_e_tarja():
    """Um palco escuro clareia aos poucos: não há uma borda reta de cima a baixo."""
    subida = np.clip((np.arange(LARGURA) - 160) / 200, 0, 1)[None, :, None]
    quadros = [np.asarray(camera(LARGURA, ALTURA, AZUL, m)).astype(np.int16) * subida for m in range(3)]
    assert area_util([q.astype(np.int16) for q in quadros]) == INTEIRA


def test_a_tarja_vale_so_se_esta_em_todos_os_momentos():
    com, sem = colar((0, 0, 0), (80, 0, 560, 360, AZUL)), colar((0, 0, 0), (0, 0, 640, 360, AZUL))
    assert area_util([com[0], sem[1], com[2]]) == INTEIRA


def test_imagem_toda_lisa_fica_inteira():
    assert area_util(colar((0, 0, 0))) == INTEIRA and area_util([]) == INTEIRA


# --- o quadrinho de cada um ---

ANA, BIA = Rosto("P1", 0.25, 0.45, 0.08, 0.18), Rosto("P2", 0.75, 0.45, 0.08, 0.18)


def test_chamada_com_duas_janelas_coladas_e_tarjas():
    quadros = colar((0, 0, 0), (0, 90, 320, 270, AZUL), (320, 90, 640, 270, VERMELHO))
    achados, conteudo = separar_quadrinhos(quadros, [ANA, BIA], area_util(quadros))
    assert em_pixels(achados["P1"]) == pytest.approx((0, 90, 320, 270), abs=5)
    assert em_pixels(achados["P2"]) == pytest.approx((320, 90, 640, 270), abs=5)
    assert conteudo is None
    assert achados["P1"][2] < 0.5 < achados["P2"][0]  # nem um fio da janela do vizinho


def test_mosaico_dentro_de_um_fundo_desenhado():
    quadros = colar((20, 30, 60), (30, 90, 300, 260, AZUL), (340, 20, 610, 170, VERMELHO), (340, 190, 610, 340, VERDE))
    rostos = [Rosto("P1", 0.26, 0.5, 0.06, 0.14), Rosto("P2", 0.74, 0.27, 0.06, 0.14), Rosto("P3", 0.74, 0.74, 0.06, 0.14)]
    achados, _ = separar_quadrinhos(quadros, rostos, INTEIRA)
    assert {p: em_pixels(a) for p, a in achados.items()} == {
        "P1": pytest.approx((30, 90, 300, 260), abs=5), "P2": pytest.approx((340, 20, 610, 170), abs=5),
        "P3": pytest.approx((340, 190, 610, 340), abs=5)}


def test_camera_no_canto_de_um_slide_acha_a_pessoa_e_o_slide():
    slide = Image.new("RGB", (LARGURA, ALTURA), (240, 240, 235))
    desenho = ImageDraw.Draw(slide)
    for linha in range(8):
        desenho.rectangle((40, 40 + 36 * linha, 300 + 20 * (linha % 3), 52 + 36 * linha), fill=(40, 40, 50))
    quadros = colar(slide, (480, 230, 630, 330, AZUL))
    pessoa = Rosto("P1", 555 / 640, 280 / 360, 0.05, 0.1)
    achados, conteudo = separar_quadrinhos(quadros, [pessoa], INTEIRA)
    assert em_pixels(achados["P1"]) == pytest.approx((480, 230, 630, 330), abs=5)
    assert conteudo is not None and conteudo[2] <= 480 / 640 and Parte(conteudo, 1, 1).contem(Rosto("", 0.3, 0.4, 0, 0))


def test_batente_de_porta_numa_camera_so_nao_vira_quadrinho():
    quadros = [np.asarray(camera(LARGURA, ALTURA, AZUL, m)).astype(np.int16).copy() for m in range(3)]
    for quadro in quadros:
        quadro[:, 318:322] = 230
    assert separar_quadrinhos(quadros, [ANA, BIA], INTEIRA) == ({}, None) or all(
        a[1] == 0 and a[3] == 1 for a in separar_quadrinhos(quadros, [ANA, BIA], INTEIRA)[0].values())
    assert separar_quadrinhos(quadros, [ANA], INTEIRA)[0] == {}


def test_um_quadro_so_nao_prova_que_a_divisa_e_fixa():
    assert quadrinho(colar((0, 0, 0), (0, 90, 320, 270, AZUL))[:1], ANA) is None


def test_imagem_parada_e_imagem_que_muda():
    parada = colar((90, 90, 90))
    assert parte_que_muda(parada) == 0
    assert parte_que_muda(colar((0, 0, 0), (0, 0, 640, 360, AZUL))) > 0.12


# --- as medidas de dentro e de fora ---


def test_ida_e_volta_das_medidas():
    parte = Parte((0.5, 0.25, 1.0, 0.75), 1280, 720)
    plano = Plano(0, 5, 0.4, 0.6, 2.0, [[0, 0.4, 0.6], [5, 0.5, 0.6]])
    fora = parte.plano_de_volta(plano, 0.5)
    assert (fora.x, fora.y, fora.zoom) == (pytest.approx(0.7), pytest.approx(0.55), pytest.approx(4.0))
    dentro = parte.plano_para_dentro(fora, 1 / fora.zoom)
    assert (dentro.x, dentro.y, dentro.zoom) == pytest.approx((plano.x, plano.y, plano.zoom), abs=1e-3)
    assert dentro.trajeto[1][1:] == pytest.approx([0.5, 0.6], abs=1e-3)
    assert Parte(INTEIRA, 1280, 720).plano_de_volta(plano, 0.5) == plano


def test_foto_de_gente_e_gente_de_verdade():
    from esteira.moldura import rostos_parados

    foto = colar(camera(LARGURA, ALTURA, VERDE, 9))
    viva = [q.copy() for q in foto]
    for i, quadro in enumerate(viva):
        quadro[120 + 25 * i:170 + 25 * i, 145:180] = 250  # só o rosto se mexe
    assert rostos_parados(foto, [ANA]) and not rostos_parados(viva, [ANA]) and not rostos_parados(viva, [ANA, BIA])
    assert not rostos_parados(foto, []) and not rostos_parados(foto[:1], [ANA])
