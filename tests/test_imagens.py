import numpy as np
import pytest
from PIL import Image, ImageDraw

from esteira.imagens import PROPORCAO_TELA_CHEIA, _cabeca, prefixo_tempo, preparar_foto, recorte_do_assunto


def test_proporcao():
    assert PROPORCAO_TELA_CHEIA == 1.5


def test_preparar_foto_vertical(tmp_path):
    Image.new("RGB", (600, 1200), (10, 200, 10)).save(tmp_path / "v.png")
    saida = preparar_foto(tmp_path / "v.png", tmp_path / "v.jpg")
    with Image.open(saida) as foto:
        assert foto.size == (1080, 1920) and foto.format == "JPEG" and foto.mode == "RGB"


def test_preparar_foto_horizontal_sem_cortar(tmp_path):
    original = Image.new("RGB", (1600, 900), (255, 255, 255))
    ImageDraw.Draw(original).rectangle((0, 0, 1599, 899), outline=(255, 0, 0), width=12)
    original.save(tmp_path / "h.png")
    with Image.open(preparar_foto(tmp_path / "h.png", tmp_path / "h.jpg")) as foto:
        assert foto.size == (1080, 1920)
        topo = (1920 - 607) // 2
        for y in range(topo + 10, topo + 597, 50):
            for x in (0, 1079):
                r, g, b = foto.getpixel((x, y))
                assert r > 180 and g < 90 and b < 90, (x, y, (r, g, b))


def test_preparar_foto_paleta_vira_rgb(tmp_path):
    Image.new("P", (900, 900)).save(tmp_path / "p.png")
    with Image.open(preparar_foto(tmp_path / "p.png", tmp_path / "p.jpg")) as foto:
        assert foto.mode == "RGB" and foto.size == (1080, 1920)


def test_prefixo_tempo():
    assert prefixo_tempo(72.4) == "0112"
    assert prefixo_tempo(5) == "0005"


# --- o recorte em volta do assunto ---

VERMELHO, VERDE = (220, 20, 20), (20, 200, 20)


def _cena_com_cabecas(caminho, cabecas, tamanho=(2000, 1200)):
    """Uma foto cinza com uma elipse de cor por cabeça: a cabeça inteira, bem maior que a caixa do detector."""
    foto = Image.new("RGB", tamanho, (120, 120, 120))
    for (x, y, largura, altura), cor in cabecas:
        x0, y0, x1, y1 = _cabeca((x, y, largura, altura))
        caixa = (x0 * tamanho[0], y0 * tamanho[1], x1 * tamanho[0], y1 * tamanho[1])
        ImageDraw.Draw(foto).ellipse(caixa, fill=cor)
    foto.save(caminho, quality=95)
    return caminho


def _onde_esta(foto, cor):
    """(esquerda, topo, direita, base) dos pixels desta cor, em pixels da tela."""
    pixels = np.asarray(foto).astype(int)
    ys, xs = np.where(np.abs(pixels - np.array(cor)).max(axis=2) < 50)
    return (xs.min(), ys.min(), xs.max(), ys.max()) if len(xs) else None


def test_o_rosto_fica_inteiro_no_terco_de_cima(tmp_path):
    rosto = (0.70, 0.25, 0.07, 0.17)
    recorte = recorte_do_assunto(2000, 1200, [rosto], pessoa=True)
    _cena_com_cabecas(tmp_path / "a.jpg", [(rosto, VERMELHO)])
    with Image.open(preparar_foto(tmp_path / "a.jpg", tmp_path / "b.jpg", recorte)) as final:
        assert final.size == (1080, 1920)
        x0, y0, x1, y1 = _onde_esta(final, VERMELHO)
    # longe das bordas o bastante para o zoom de 8%, e a cabeça ocupa a tela em vez de sumir nela
    assert x0 > 1080 * 0.04 and x1 < 1080 * 0.96 and y0 > 1920 * 0.04
    assert 1920 * 0.2 < y1 - y0 < 1920 * 0.6 and (y0 + y1) / 2 < 1920 * 0.45


def test_a_janela_anda_para_nao_partir_a_cabeca_do_lado(tmp_path):
    principal, vizinho = (0.40, 0.25, 0.08, 0.2), (0.56, 0.28, 0.06, 0.15)
    recorte = recorte_do_assunto(2000, 1200, [principal, vizinho], pessoa=True)
    _cena_com_cabecas(tmp_path / "a.jpg", [(principal, VERMELHO), (vizinho, VERDE)])
    with Image.open(preparar_foto(tmp_path / "a.jpg", tmp_path / "b.jpg", recorte)) as final:
        assert _onde_esta(final, VERMELHO)
        caixa = _onde_esta(final, VERDE)
    assert caixa is None or (caixa[0] > 5 and caixa[2] < 1075)


def test_rosto_grande_demais_para_a_vertical_deixa_a_foto_inteira():
    assert recorte_do_assunto(2000, 1000, [(0.3, 0.1, 0.35, 0.8)], pessoa=True) is None


def test_o_objeto_marcado_por_quem_escolheu_cabe_inteiro(tmp_path):
    foto = Image.new("RGB", (1800, 1200), (120, 120, 120))
    ImageDraw.Draw(foto).rectangle((1200, 300, 1700, 900), fill=VERMELHO)
    foto.save(tmp_path / "a.jpg", quality=95)
    recorte = recorte_do_assunto(1800, 1200, [], onde=(1200 / 1800, 0.25, 1700 / 1800, 0.75))
    with Image.open(preparar_foto(tmp_path / "a.jpg", tmp_path / "b.jpg", recorte)) as final:
        x0, y0, x1, y1 = _onde_esta(final, VERMELHO)
        assert x0 > 0 and x1 < 1079 and (x1 - x0) / (y1 - y0) == pytest.approx(500 / 600, abs=0.03)  # sem esticar


def test_assunto_largo_ou_desconhecido_deixa_a_foto_inteira():
    assert recorte_do_assunto(2000, 1000, [], onde=(0.05, 0.1, 0.95, 0.9)) is None
    assert recorte_do_assunto(2000, 1000, []) is None and recorte_do_assunto(0, 0, [(0.1, 0.1, 0.1, 0.1)]) is None


def test_sem_recorte_a_foto_sai_igual_a_antes(tmp_path):
    """Quem não ligou a chave não vê diferença: deitada inteira sobre ela mesma, em pé cobrindo a tela."""
    _cena_com_cabecas(tmp_path / "a.jpg", [((0.4, 0.25, 0.08, 0.2), VERMELHO)])
    with Image.open(preparar_foto(tmp_path / "a.jpg", tmp_path / "b.jpg")) as final, Image.open(tmp_path / "a.jpg") as foto:
        esperada = foto.convert("RGB").resize((1080, 648), Image.Resampling.LANCZOS)
        do_meio = final.crop((0, (1920 - 648) // 2, 1080, (1920 - 648) // 2 + 648))
        assert np.abs(np.asarray(do_meio).astype(int) - np.asarray(esperada).astype(int)).mean() < 2
