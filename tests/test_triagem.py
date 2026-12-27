"""O que chega à folha: foto de verdade, sem repetida, com as melhores na frente."""

from dataclasses import replace

import numpy as np
from PIL import Image, ImageDraw

from esteira import triagem
from esteira.wikimedia import Candidata


def _c(titulo: str, **extra) -> Candidata:
    base = Candidata(titulo, f"https://c/{titulo}", "https://c/m.jpg", 2000, 1500, "Fulano", "CC BY 4.0")
    return replace(base, fonte=extra.pop("fonte", "texto"), **extra)


def _cena(caminho, semente: int, brilho: int = 0):
    """Uma "foto": manchas grandes e sempre iguais para a mesma semente, com ruído fino."""
    sorteio = np.random.default_rng(semente)
    manchas = Image.fromarray(sorteio.integers(30, 220, (6, 8, 3), dtype=np.uint8)).resize((500, 375), Image.Resampling.BICUBIC)
    ruido = np.random.default_rng(99).integers(-8, 8, (375, 500, 3))
    Image.fromarray(np.clip(np.asarray(manchas) + ruido + brilho, 0, 255).astype(np.uint8)).save(caminho, quality=90)
    return caminho


def test_logotipo_mapa_e_estatua_saem_e_o_que_o_pedido_cita_fica():
    for titulo in ("File:Petrobras logo.jpg", "File:Mapa do Recife.png", "File:Statue of Senna.jpg", "File:Poster 1950.jpg"):
        assert not triagem.parece_foto(_c(titulo))
    assert triagem.parece_foto(_c("File:Plataforma P-51.jpg"))
    assert not triagem.parece_foto(_c("File:P-51.jpg", categorias="Maps of oil fields"))
    assert triagem.parece_foto(_c("File:Statue of Liberty.jpg"), "Statue of Liberty New York")


def test_quase_iguais_viram_uma_e_desenho_liso_sai(tmp_path):
    logo = Image.new("RGB", (500, 375), "white")
    ImageDraw.Draw(logo).ellipse((150, 90, 350, 290), fill=(0, 120, 60))
    logo.save(tmp_path / "logo.jpg")
    minis = [_cena(tmp_path / "a.jpg", 1), _cena(tmp_path / "a2.jpg", 1, brilho=12), tmp_path / "logo.jpg",
             _cena(tmp_path / "b.jpg", 2)]
    ficam = triagem.sem_repetidas([_c(n) for n in ("A", "A de novo", "logo sem nome", "B")], minis)
    assert [c.titulo for c, _ in ficam] == ["A", "B"]


def test_miniatura_quebrada_nao_derruba(tmp_path):
    (tmp_path / "ruim.jpg").write_bytes(b"<html>")
    assert triagem.sem_repetidas([_c("A")], [tmp_path / "ruim.jpg"]) == []


def test_a_mesma_foto_em_duas_fontes_conta_uma_vez_com_a_prova_mais_forte():
    a = _c("File:A.jpg", fonte="principal")
    assert triagem.ordenar([[a], [replace(a, fonte="categoria")]], "a") == [a]


def test_foto_da_epoca_vem_antes_da_antiga():
    velha, nova = _c("File:Plenário.jpg", data="1998"), _c("File:Plenário do Senado.jpg", data="2025-03-01")
    assert triagem.ordenar([[velha, nova]], "plenário", 2025)[0] is nova
    assert triagem.ordenar([[velha, nova]], "plenário", 1997)[0] is velha


def test_num_grupo_ninguem_e_a_pessoa():
    grande, pequeno = (0.4, 0.2, 0.2, 0.3), (0.1, 0.4, 0.05, 0.08)
    assert triagem.uma_pessoa_so([grande, pequeno]) and triagem.uma_pessoa_so([])
    assert not triagem.uma_pessoa_so([grande, (0.7, 0.2, 0.19, 0.28)])
