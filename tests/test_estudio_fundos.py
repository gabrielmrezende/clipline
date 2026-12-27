"""Fundos e sombras que não são um retângulo de uma cor só: o que uma peça de produto precisa por baixo da foto."""

import numpy as np
import pytest

from esteira.estudio import renderizar
from esteira.estudio.linha import Caixa, Linha, Texto, Trilha, Visual


def _tela(pasta, *itens, fundo="#FFFFFF", textos=()):
    linha = Linha(duracao=10, largura=360, altura=640, fundo=fundo, trilhas=(
        *(Trilha(f"v{n}", "visual", "principal", (i,)) for n, i in enumerate(itens)), Trilha("t", "texto", "titulo", textos)))
    return renderizar.desenhar(linha, pasta, 5).astype(int)


@pytest.fixture
def bola(tmp_path):
    """Um disco vermelho num PNG transparente."""
    import cv2

    imagem = np.zeros((400, 400, 4), np.uint8)
    cv2.circle(imagem, (200, 200), 120, (0, 0, 255, 255), -1, cv2.LINE_AA)
    cv2.imwrite(str(tmp_path / "bola.png"), imagem)
    return tmp_path


def test_o_degrade_redondo_vai_do_meio_para_as_bordas(tmp_path):
    tela = _tela(tmp_path, fundo="#FFFFFF,#000000,redondo")[..., 0]
    assert tela[320, 180] > 245 and tela[5, 5] < 10 and tela[635, 355] < 10
    assert abs(tela[320, 40] - tela[320, 320]) < 6 and tela[320, 180] > tela[320, 300] > tela[320, 355]


def test_a_cor_com_opacidade_escurece_sem_esconder_o_que_esta_embaixo(tmp_path):
    veu = Visual("veu", 0, 10, cor_lisa="#00000000,#000000FF")
    tela = _tela(tmp_path, Visual("a", 0, 10, cor_lisa="#FF0000"), veu)
    assert tela[2, 180, 2] > 245 and 100 < tela[320, 180, 2] < 155 and tela[637, 180, 2] < 10
    meia = _tela(tmp_path, Visual("a", 0, 10, cor_lisa="#FF0000"), Visual("b", 0, 10, cor_lisa="#0000FF80"))
    assert abs(meia[100, 100, 2] - 127) < 4 and abs(meia[100, 100, 0] - 128) < 4


def test_a_sombra_da_imagem_recortada_segue_a_forma_e_nao_a_caixa(bola):
    caixa = Caixa(0.1, 0.275, 0.8, 0.45)
    tela = _tela(bola, Visual("p", 0, 10, arquivo="bola.png", caixa=caixa, encaixe="caber", sombra=0.6))[..., 0]
    assert tela[320 + 95, 180] < 225  # logo abaixo do disco
    canto = tela[int(640 * 0.275) + 3:int(640 * 0.275) + 9, 39:45]  # canto da caixa, longe do disco
    assert canto.min() > 250


def test_as_letras_lisas_nao_deixam_sombra_no_fundo(tmp_path):
    texto = Texto("t", 0, 10, texto="Produto novo", estilo="liso", caixa=Caixa(0.1, 0.4, 0.8, 0.2), cor="#000000",
                  entrada="nenhuma", saida="nenhuma")
    tela = _tela(tmp_path, textos=(texto,), fundo="#808080")[..., 0]
    assert tela.min() < 20 and tela.max() <= 130  # a letra escura, e nada mais claro nem borrado em volta
    assert (np.abs(tela - 128) > 8).mean() < 0.06
