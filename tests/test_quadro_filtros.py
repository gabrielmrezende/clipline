"""Os filtros do quadro cheio, medidos nos pixels: um vídeo de mentira com marcas passa pelo ffmpeg de verdade."""

import dataclasses

import numpy as np
import pytest
from PIL import Image, ImageDraw

from esteira import config
from esteira.enquadrar import Rosto
from esteira.midia import executar_ffmpeg, sondar
from esteira.na_tela import janelas, onde_aparece
from esteira.planos import Plano
from esteira.quadro import Fonte, Olhar, plano_de_dois, plano_de_um, plano_em_pe, plano_inteiro
from esteira.render import _filtro_do_plano

LEGENDA = 1250
VERDE, ROXO = (20, 200, 60), (170, 40, 190)


@pytest.fixture(autouse=True)
def cheio(monkeypatch):
    ajustes = dataclasses.replace(config.Config(), enquadramento_quadro="cheio", legenda_altura=LEGENDA)
    monkeypatch.setattr(config, "atual", lambda: ajustes)


def imagem(fonte, marcas, fundo=(90, 110, 140)):
    """Fundo com listras e uma caixa de cor em cada marca (x, y, largura, altura em frações)."""
    quadro = Image.new("RGB", (fonte.largura, fonte.altura), fundo)
    desenho = ImageDraw.Draw(quadro)
    for x in range(0, fonte.largura, 40):
        desenho.line([(x, 0), (x, fonte.altura)], fill=(70, 90, 120), width=2)
    for (x, y, largura, altura), cor in marcas:
        desenho.rectangle([(x - largura / 2) * fonte.largura, (y - altura / 2) * fonte.altura,
                           (x + largura / 2) * fonte.largura, (y + altura / 2) * fonte.altura], fill=cor)
    return quadro


def montar(tmp_path, quadro, plano, fonte, segundos=1.0, ver=0.5):
    """O quadro do instante `ver` do trecho, como sai do filtro de verdade."""
    quadro.save(tmp_path / "f.png")
    saida = tmp_path / "s.mp4"
    grafo = _filtro_do_plano("0:v", "v", plano, fonte.largura, fonte.altura, plano.inicio, plano.fim)
    executar_ffmpeg(["-y", "-loop", "1", "-framerate", "30", "-t", f"{segundos}", "-i", str(tmp_path / "f.png"),
                     "-filter_complex", grafo, "-map", "[v]", "-t", f"{segundos}", "-c:v", "libx264", "-preset", "ultrafast",
                     "-crf", "10", str(saida)])
    midia = sondar(saida)
    assert (midia.largura, midia.altura) == (1080, 1920) and midia.duracao == pytest.approx(segundos, abs=0.05)
    executar_ffmpeg(["-y", "-ss", f"{ver}", "-i", str(saida), "-frames:v", "1", str(tmp_path / "s.png")])
    return np.asarray(Image.open(tmp_path / "s.png").convert("RGB")).astype(int)


def caixa_da_cor(pixels, cor, folga=60):
    perto = np.abs(pixels - np.array(cor)).sum(axis=2) < folga
    ys, xs = np.nonzero(perto)
    assert len(xs), f"a cor {cor} não aparece na tela"
    return np.percentile(xs, 0.5), np.percentile(ys, 0.5), np.percentile(xs, 99.5), np.percentile(ys, 99.5)


def conferir(pixels, cor, rosto, plano, fonte, tempo=None):
    """A marca está na tela exatamente onde a conta da conferência (`na_tela`) diz que está."""
    vistas = janelas(plano, plano.inicio if tempo is None else tempo, fonte, LEGENDA)
    esperado = onde_aparece((rosto.x, rosto.y, rosto.largura, rosto.altura), vistas)
    assert esperado.fracao == pytest.approx(1)
    assert caixa_da_cor(pixels, cor) == pytest.approx(esperado.caixa, abs=8)


@pytest.mark.parametrize("borda, nome", [(2.6, "cheio"), (4.5, "medio")])
def test_uma_pessoa(tmp_path, borda, nome):
    fonte, rosto = Fonte(1280, 720), Rosto("P1", 0.42, 0.36, 0.13, 0.3)
    plano = plano_de_um(0, 1, rosto, Olhar(bordas={"P1": borda}), fonte, [], LEGENDA)
    assert plano.divisao[0]["quadro"] == nome
    pixels = montar(tmp_path, imagem(fonte, [((0.42, 0.36, 0.13, 0.3), VERDE)]), plano, fonte)
    conferir(pixels, VERDE, rosto, plano, fonte)
    if nome == "cheio":  # nada de borrão: as listras chegam nítidas até a última linha
        assert np.abs(np.diff(pixels[-20, :, 0])).max() > 5


def test_o_recorte_que_anda_chega_no_lugar_certo(tmp_path):
    fonte, rosto = Fonte(1280, 720), Rosto("P1", 0.65, 0.36, 0.13, 0.3)
    plano = plano_de_um(0, 1, rosto, Olhar(), fonte, [], LEGENDA)
    plano.trajeto = [[0, 0.35, plano.y], [1, 0.65, plano.y]]
    pixels = montar(tmp_path, imagem(fonte, [((0.65, 0.36, 0.13, 0.3), VERDE)]), plano, fonte, ver=0.95)
    vistas = janelas(plano, 0.95, fonte, LEGENDA)
    x0, _, _, _ = onde_aparece((0.65, 0.36, 0.13, 0.3), vistas).caixa
    assert caixa_da_cor(pixels, VERDE)[0] == pytest.approx(x0, abs=40)


def test_duas_pessoas_empilhadas(tmp_path):
    fonte = Fonte(1280, 720)
    ana, bia = Rosto("P1", 0.25, 0.35, 0.09, 0.2), Rosto("P2", 0.75, 0.38, 0.09, 0.2)
    plano = plano_de_dois(0, 1, [ana, bia], Olhar(), fonte, {})
    quadro = imagem(fonte, [((0.25, 0.35, 0.09, 0.2), VERDE), ((0.75, 0.38, 0.09, 0.2), ROXO)])
    pixels = montar(tmp_path, quadro, plano, fonte)
    conferir(pixels, VERDE, ana, plano, fonte)
    conferir(pixels, ROXO, bia, plano, fonte)


def test_slide_inteiro_legivel_e_sem_borrao_no_fundo(tmp_path):
    fonte = Fonte(1920, 1080)
    slide = Image.new("RGB", (1920, 1080), (245, 245, 245))
    desenho = ImageDraw.Draw(slide)
    for x in range(100, 1820, 24):
        desenho.rectangle([x, 300, x + 10, 700], fill=(10, 10, 10))
    desenho.rectangle([60, 60, 140, 140], fill=VERDE)
    desenho.rectangle([1780, 940, 1860, 1020], fill=ROXO)
    pixels = montar(tmp_path, slide, plano_inteiro(0, 1, None, grafica=True), fonte)
    x0, y0, _, _ = caixa_da_cor(pixels, VERDE)
    _, _, x1, y1 = caixa_da_cor(pixels, ROXO)
    assert 0 <= x0 and x1 < 1080 and y1 < LEGENDA  # os dois cantos do slide estão na tela, acima da legenda
    fundo = pixels[1500:1900]
    assert fundo.std(axis=(0, 1)).max() < 2 and fundo.mean() < 170  # uma cor só, mais escura que o slide


@pytest.mark.parametrize("largura, altura", [(720, 1280), (864, 1080)])
def test_video_em_pe_nao_deforma_nem_corta(tmp_path, largura, altura):
    fonte = Fonte(largura, altura)
    canto, outro = Rosto("a", 0.06, 0.04, 0.08, 0.05), Rosto("b", 0.94, 0.96, 0.08, 0.05)
    plano = plano_em_pe(0, 1)
    quadro = imagem(fonte, [((0.06, 0.04, 0.08, 0.05), VERDE), ((0.94, 0.96, 0.08, 0.05), ROXO)])
    pixels = montar(tmp_path, quadro, plano, fonte)
    conferir(pixels, VERDE, canto, plano, fonte)
    conferir(pixels, ROXO, outro, plano, fonte)
    x0, y0, x1, y1 = caixa_da_cor(pixels, VERDE)
    assert (x1 - x0) / (y1 - y0) == pytest.approx(0.08 * largura / (0.05 * altura), rel=0.08)


def test_quadrado_na_faixa_nao_deforma(tmp_path):
    fonte = Fonte(1080, 1080)
    pixels = montar(tmp_path, imagem(fonte, [((0.5, 0.5, 0.3, 0.3), VERDE)]), Plano(0, 1), fonte)
    x0, y0, x1, y1 = caixa_da_cor(pixels, VERDE)
    assert (x1 - x0) / (y1 - y0) == pytest.approx(1, abs=0.02)
    conferir(pixels, VERDE, Rosto("a", 0.5, 0.5, 0.3, 0.3), Plano(0, 1), fonte)


@pytest.mark.parametrize("largura,altura", [(1080, 1080), (1080, 1920), (1440, 1080)])
@pytest.mark.parametrize("plano", [Plano(0, 1), Plano(0, 1, divisao=[{"x": 0.5, "y": 0.5, "zoom": 1.0}, {"x": 0.5, "y": 0.5, "zoom": 1.0}])])
def test_canal_antigo_nao_achata_fonte_estreita(tmp_path, monkeypatch, largura, altura, plano):
    """Sem nenhuma chave nova no clipline.toml: a faixa de sempre e a tela dividida de sempre."""
    monkeypatch.setattr(config, "atual", config.Config)
    fonte = Fonte(largura, altura)
    lado = 0.2 * largura
    quadro = imagem(fonte, [((0.5, 0.5, lado / largura, lado / altura), VERDE)])
    pixels = montar(tmp_path, quadro, plano, fonte)
    x0, y0, x1, y1 = caixa_da_cor(pixels[:960] if plano.divisao else pixels, VERDE)
    assert (x1 - x0) / (y1 - y0) == pytest.approx(1, abs=0.03)
