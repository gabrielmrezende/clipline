from dataclasses import replace
from pathlib import Path

from PIL import Image

import pytest

from esteira.folhas import ALTURA_CABECALHO, ALTURA_FOLHA, CELULA, LARGURA_FOLHA, LEGENDA, _legenda, montar_folha, montar_quadros
from esteira.wikimedia import Candidata


def cand(i: int, autor: str = "Fulano de Tal", licenca: str = "CC BY-SA 4.0", largura: int = 2000, altura: int = 1000) -> Candidata:
    return Candidata(
        titulo=f"File:Foto {i}.jpg",
        pagina=f"https://commons.wikimedia.org/wiki/File:Foto_{i}.jpg",
        miniatura=f"https://upload.wikimedia.org/foto{i}.jpg",
        largura=largura,
        altura=altura,
        autor=autor,
        licenca=licenca,
    )


def mini(tmp_path: Path, i: int) -> Path:
    tamanho = (300, 600) if i % 2 else (640, 360)
    caminho = tmp_path / f"mini{i}.jpg"
    Image.new("RGB", tamanho, (40 * i % 255, 120, 200)).save(caminho)
    return caminho


def test_folha_com_seis(tmp_path):
    saida = montar_folha("01-1 Yas Marina", [cand(i) for i in range(6)], [mini(tmp_path, i) for i in range(6)], tmp_path / "f.jpg")
    with Image.open(saida) as img:
        assert img.size == (LARGURA_FOLHA, ALTURA_FOLHA) == (1200, ALTURA_FOLHA)
        assert img.format == "JPEG"


def test_miniatura_ausente_ou_quebrada(tmp_path):
    ruim = tmp_path / "ruim.jpg"
    ruim.write_bytes(b"<html>")
    saida = montar_folha("x", [cand(0), cand(1)], [None, ruim], tmp_path / "f.jpg")
    assert saida.exists()


def test_sem_candidatas(tmp_path):
    assert montar_folha("x", [], [], tmp_path / "f.jpg").exists()


def test_autor_longo_nao_quebra(tmp_path):
    longa = cand(0, autor="A" * 200)
    saida = montar_folha("x", [longa], [mini(tmp_path, 0)], tmp_path / "f.jpg")
    with Image.open(saida) as img:
        assert img.size == (LARGURA_FOLHA, ALTURA_FOLHA)


def test_legenda_autor_longo_mantem_licenca_inteira():
    orientacao, autor, licenca = _legenda(3, cand(0, autor="A" * 200, licenca="CC BY-SA 4.0"))
    assert orientacao.startswith("3 · ")
    assert len(autor) <= 45
    assert licenca == "CC BY-SA 4.0"


@pytest.mark.parametrize(("largura", "altura", "esperado"), [(1000, 1500, "vertical"), (1000, 1300, "vertical"), (3000, 4000, "vertical"), (1000, 1050, "quadrada"),
                                                        (1000, 1000, "quadrada"), (1100, 1000, "horizontal"), (2000, 1000, "horizontal")])
def test_legenda_orientacao(largura, altura, esperado):
    assert _legenda(1, cand(0, largura=largura, altura=altura))[0] == f"1 · {esperado} · sem data"


def test_folha_mostra_a_data_e_a_descricao(tmp_path):
    """Quem escolhe vê na própria folha se a foto é antiga e o que a página diz dela."""
    com = replace(cand(0), data="2010-04-29", descricao="Então deputado, discursando em plenário " * 5)
    assert _legenda(1, com)[0] == "1 · horizontal · 2010-04-29" and _legenda(1, cand(0))[0].endswith("sem data")
    folhas = [montar_folha("x", [c], [mini(tmp_path, 0)], tmp_path / f"{n}.jpg") for n, c in enumerate((com, cand(0)))]
    area = (0, ALTURA_CABECALHO + CELULA + 88, CELULA, ALTURA_CABECALHO + CELULA + LEGENDA)
    claros = []
    for folha in folhas:
        with Image.open(folha) as img:
            claros.append(sum(img.convert("L").crop(area).histogram()[121:]))
    assert claros[0] > 500 and claros[1] == 0


def test_folha_cresce_para_nove(tmp_path):
    nove = montar_folha("x", [cand(i) for i in range(9)], [mini(tmp_path, i) for i in range(9)], tmp_path / "f.jpg")
    with Image.open(nove) as img:
        assert img.width == LARGURA_FOLHA and img.height > ALTURA_FOLHA


def test_quadros_prontos_lado_a_lado_e_em_ordem(tmp_path):
    cores = [(200, 30, 30), (30, 200, 30)]
    for i, cor in enumerate(cores):
        Image.new("RGB", (1080, 1920), cor).save(tmp_path / f"q{i}.jpg")
    saida = montar_quadros("Corte 01", [tmp_path / "q0.jpg", tmp_path / "q1.jpg"], tmp_path / "f.jpg")
    with Image.open(saida) as img:
        for i, cor in enumerate(cores):
            pixel = img.getpixel((i * CELULA + CELULA // 2, ALTURA_CABECALHO + CELULA))
            assert max(abs(a - b) for a, b in zip(pixel, cor)) < 12
