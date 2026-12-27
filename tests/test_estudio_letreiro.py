"""O que as composições de texto pedem ao letreiro: letra esticada, em contorno, girada, que surge e que anda em bloco."""

import json
from dataclasses import replace

import numpy as np
import pytest

from esteira.estudio import letreiro, operacoes, renderizar
from esteira.estudio.conferir_linha import conferir, erros
from esteira.estudio.linha import Caixa, Linha, Movimento, PalavraNaTela, Texto, Trilha, Visual, de_dict, para_json
from esteira.estudio.movimento import caixa_no_quadro

L, A = 360, 640


def _texto(**campos) -> Texto:
    base = Texto("t", 0, 60, texto="HE", estilo="cartaz", caixa=Caixa(0.1, 0.3, 0.8, 0.4), tamanho=0.4, entrada="nenhuma", saida="nenhuma")
    return replace(base, **campos)


def _linha(texto: Texto) -> Linha:
    return Linha(duracao=60, largura=L, altura=A, fundo="#000000", trilhas=(Trilha("t", "texto", "titulo", (texto,)),))


def _letras(texto: Texto, quadro: int = 30) -> np.ndarray:
    return renderizar.desenhar(_linha(texto), ".", quadro).max(axis=2) > 128


def _limites(mascara: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mascara)
    return xs.min(), ys.min(), xs.max(), ys.max()


def test_a_letra_esticada_cresce_so_na_altura():
    x0, y0, x1, y1 = _limites(_letras(_texto()))
    a0, b0, a1, b1 = _limites(_letras(_texto(esticada=2.0, caixa=Caixa(0.1, 0.1, 0.8, 0.8))))
    assert (a1 - a0) == pytest.approx(x1 - x0, abs=3)
    assert (b1 - b0) == pytest.approx(2 * (y1 - y0), abs=5)


def test_a_palavra_cresce_a_partir_da_linha_de_base():
    texto = _texto(entrada="crescer", modo="acumular", palavras=(PalavraNaTela("HE", 10, 60),))
    assert not _letras(texto, 9).any()
    comeco, pronta = _limites(_letras(texto, 11)), _limites(_letras(texto, 40))
    assert comeco[3] == pytest.approx(pronta[3], abs=3)  # o pé não sai do lugar
    assert comeco[3] - comeco[1] < 0.8 * (pronta[3] - pronta[1])


def test_surgir_sobe_de_tras_da_linha_e_sai_por_cima():
    texto = _texto(entrada="surgir", saida="surgir")
    x0, y0, x1, y1 = _limites(_letras(texto, 30))
    entrando, saindo = _limites(_letras(texto, 2)), _limites(_letras(texto, 57))
    assert entrando[1] > y0 + 5 and entrando[3] <= y1 + 1  # só a parte de cima da letra, embaixo
    assert saindo[1] >= y0 - 1 and saindo[3] < y1 - 5
    acesa = _texto(texto="HE HE", saida="surgir", modo="acesa", palavras=(PalavraNaTela("HE", 0, 30), PalavraNaTela("HE", 30, 60)))
    assert _letras(acesa, 20).sum() == pytest.approx(_letras(_texto(texto="HE HE"), 20).sum(), rel=0.02)  # acender não é sair


def test_letra_vazada_e_so_o_contorno():
    cheia, vazada = _letras(_texto()), _letras(_texto(vazado=True))
    assert 0.05 * cheia.sum() < vazada.sum() < 0.5 * cheia.sum()
    assert _limites(vazada) == pytest.approx(_limites(cheia), abs=4)


def test_o_bloco_anda_em_volta_do_ponto_pedido():
    parado = _limites(_letras(_texto()))
    anda = _texto(movimento=Movimento("aproximar", 0.2, "reta"), ancora=(0.5, 0.5))
    agora = _limites(_letras(anda, 59))
    assert agora[0] < parado[0] - 5 and agora[2] > parado[2] + 5
    assert _limites(_letras(anda, 0)) == pytest.approx(parado, abs=1)
    # Dois textos com a mesma âncora crescem como se fossem um só.
    embaixo = replace(anda, caixa=Caixa(0.1, 0.6, 0.8, 0.2), tamanho=0.2)
    assert _limites(_letras(embaixo, 59))[1] > _limites(_letras(replace(embaixo, movimento=Movimento()), 59))[1]


def test_medir_a_linha_diz_o_tamanho_que_ela_vai_ter():
    m = letreiro.medir_linha("uma linha só", "cartaz")
    item = _texto(texto="uma linha só", tamanho=0.12)
    disposicao = letreiro.dispor(item, L, A)
    assert disposicao.linhas[0][2] == pytest.approx(m.largura * disposicao.corpo, rel=0.03)
    x0, y0, x1, y1 = _limites(_letras(item))
    assert y1 - y0 == pytest.approx((m.sobe + m.desce) * disposicao.corpo, abs=3)


def test_texto_em_pe_e_conferido_como_aparece(tmp_path):
    # 0.9 da altura de comprimento: deitado não caberia, girado cabe.
    comprido = _texto(texto="HEHEHE", caixa=Caixa(-0.2, 0.45, 1.4, 0.1), tamanho=0.14, giro=-90.0)
    assert erros(conferir(_linha(comprido), tmp_path)) == []
    assert erros(conferir(_linha(replace(comprido, giro=0.0)), tmp_path)) != []


def test_a_caixa_anda_do_lugar_antigo_ao_novo_e_continua_depois_de_aparada(tmp_path):
    cheia, metade = Caixa(0, 0, 1, 1), Caixa(0, 0.5, 1, 0.5)
    item = Visual("v", 0, 60, cor_lisa="#00FF00", caixa=metade, vem_de=cheia, vem_em=20)
    assert caixa_no_quadro(item, 0).h > 0.9 and caixa_no_quadro(item, 20) == metade
    linha = Linha(duracao=60, largura=L, altura=A, trilhas=(Trilha("v", "visual", "principal", (item,)),))
    assert de_dict(json.loads(para_json(linha))) == linha
    assert renderizar.desenhar(linha, tmp_path, 0)[int(A * 0.2), L // 2, 1] > 200
    assert renderizar.desenhar(linha, tmp_path, 40)[int(A * 0.2), L // 2, 1] < 50
    resto = operacoes.aparar(item, 10, 60, linha.fps)
    assert caixa_no_quadro(resto, 0).h == pytest.approx(caixa_no_quadro(item, 10).h, abs=0.02)
