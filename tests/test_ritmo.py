"""O ritmo com a câmera parada: onde a imagem troca, e o vídeo que já nasceu em pé."""

import pytest

from esteira.acompanhar import Amostra
from esteira.enquadrar import Cena, Rosto, TrechoVoz, enquadrar_cena
from esteira.modelos import Palavra
from esteira.na_tela import janelas, onde_aparece
from esteira.planos import Plano
from esteira.quadro import CHEIO, INTEIRO, MEDIO, Fonte, Olhar, disposicao, montar_quadros
from esteira.ritmo import alternar_zoom, fins_de_frase, pausas, planos_em_pe, pontos_de_troca

LEGENDA = 1240
HD, EM_PE = Fonte(1280, 720), Fonte(1080, 1920)


def parado(rosto, inicio, fim):
    return {rosto.pessoa: [Amostra(inicio + i / 2, rosto.x, rosto.y, rosto.altura) for i in range(int((fim - inicio) * 2))]}


# --- onde trocar ---


def test_troca_no_primeiro_fim_de_frase_que_da_e_senao_na_maior_pausa():
    assert pontos_de_troca(0, 30, [2.0, 6.0, 8.0, 12.0, 28.5], []) == [6.0, 12.0]  # 28,5 deixaria um pedaço curto demais
    assert pontos_de_troca(0, 14, [], [(5.5, 0.2), (7.0, 0.6), (8.0, 0.3)]) == [7.0]
    assert pontos_de_troca(0, 30, [], []) == []


def test_nunca_troca_depressa_nem_deixa_sobra():
    trocas = pontos_de_troca(10, 70, [10 + 1.7 * i for i in range(36)], [(10 + 0.9 * i, 0.2) for i in range(66)])
    pontos = [10, *trocas, 70]
    pedacos = [b - a for a, b in zip(pontos, pontos[1:])]
    assert min(pedacos[:-1]) >= 5 and pedacos[-1] >= 3 and max(pedacos) <= 12


def test_frases_e_pausas_saem_das_palavras():
    palavras = [Palavra("Olá.", 0.0, 0.5), Palavra("Tudo", 0.9, 1.2), Palavra("bem", 1.2, 1.4), Palavra("aí?", 1.41, 1.8)]
    assert fins_de_frase(palavras) == [pytest.approx(0.7)]
    assert pausas(palavras) == [(pytest.approx(0.7), pytest.approx(0.4))]


def test_pausa_escondida_no_fim_da_palavra():
    """O Whisper cola as palavras: "sim" com um segundo de duração é "sim" e uma pausa."""
    coladas = [Palavra("Eu", 0.0, 0.2), Palavra("sim", 0.2, 1.2), Palavra("gosto", 1.2, 1.6), Palavra("disso", 1.6, 1.9)]
    ((quando, quanto),) = pausas(coladas)
    assert quando == 1.2 and 0.1 < quanto < 0.5


# --- o vídeo deitado com uma pessoa ---


def _de_um(rosto, borda, fim=20):
    cena, vistos = Cena(0, fim, [rosto]), parado(rosto, 0, fim)
    planos, _ = enquadrar_cena(cena, [], {}, None, 1.5, 1.5)
    prontos = montar_quadros(planos, [cena], vistos, lambda c, r: Olhar(bordas={rosto.pessoa: borda}), HD, LEGENDA)
    return prontos, alternar_zoom(prontos, vistos, [6.0, 12.0], HD, LEGENDA)


@pytest.mark.parametrize("borda, nome", [(2.0, CHEIO), (4.2, MEDIO)])
def test_plano_longo_de_uma_pessoa_ganha_aproximacao_nas_frases(borda, nome):
    rosto = Rosto("P1", 0.5, 0.36, 0.1, 0.24)
    antes, depois = _de_um(rosto, borda)
    assert [disposicao(p) for p in antes] == [nome]
    assert [(p.inicio, p.fim) for p in depois] == [(0, 6), (6, 12), (12, 20)]
    assert depois[0].zoom == depois[2].zoom != depois[1].zoom
    for plano in depois:
        visto = onde_aparece((rosto.x, rosto.y, rosto.largura, rosto.altura), janelas(plano, plano.inicio, HD, LEGENDA))
        assert visto.fracao == pytest.approx(1) and visto.caixa[3] < LEGENDA


def test_rosto_que_ja_enche_o_quadro_so_respira():
    """Nem mais perto (incomoda) nem mais longe (a fonte acaba): um movimento lento, em vez de um minuto parado."""
    _, depois = _de_um(Rosto("P1", 0.5, 0.42, 0.235, 0.62), 2.0)
    assert len(depois) == 1 and disposicao(depois[0]) == MEDIO and depois[0].divisao[0]["lento"] is True


def test_sem_definicao_para_aproximar_afasta():
    rosto = Rosto("P1", 0.5, 0.36, 0.09, 0.2)
    _, depois = _de_um(rosto, 3.2)
    assert len(depois) == 3 and depois[1].zoom < depois[0].zoom


# --- o vídeo em pé ---


def em_pe(rostos, vozes=(), ligacao=None, fim=24, olhar=None, frases=(6.0, 12.0, 18.0), fonte=EM_PE):
    cena, vistos = Cena(0, fim, rostos), {}
    for rosto in rostos:
        vistos |= parado(rosto, 0, fim)
    planos, _ = enquadrar_cena(cena, list(vozes), ligacao or {}, None, 1.5, 1.5)
    medir = lambda c, r: olhar or Olhar(bordas={x.pessoa: 1.6 for x in rostos})  # noqa: E731
    return planos_em_pe(planos, [cena], vistos, medir, fonte, LEGENDA, frases)


def test_em_pe_alterna_o_quadro_inteiro_e_quem_fala():
    planos = em_pe([Rosto("P1", 0.5, 0.35, 0.24, 0.16)])
    assert [disposicao(p) for p in planos] == [INTEIRO, CHEIO, INTEIRO, CHEIO]
    assert (planos[0].inicio, planos[-1].fim) == (0, 24)
    assert all(a.fim == b.inicio for a, b in zip(planos, planos[1:]))


def test_em_pe_sem_definicao_fica_como_esta():
    planos = em_pe([Rosto("P1", 0.5, 0.35, 0.24, 0.16)], olhar=Olhar(bordas={"P1": 12.0}))
    assert [disposicao(p) for p in planos] == [INTEIRO]


def test_em_pe_a_cena_curta_nao_ganha_troca():
    assert len(em_pe([Rosto("P1", 0.5, 0.35, 0.24, 0.16)], fim=7, frases=(5.5,))) == 1


def test_em_pe_quem_ouve_aparece_inteiro_ou_nao_aparece():
    ana, bia = Rosto("P1", 0.27, 0.35, 0.2, 0.13), Rosto("P2", 0.75, 0.36, 0.2, 0.13)
    planos = em_pe([ana, bia], [TrechoVoz(0, 24, "V1")], {"V1": "P1"})
    de_perto = [p for p in planos if disposicao(p) == CHEIO]
    assert de_perto and all(p.divisao[0]["pessoa"] == "P1" for p in de_perto)
    for plano in de_perto:
        caixa = onde_aparece((bia.x, bia.y, bia.largura, bia.altura), janelas(plano, plano.inicio, EM_PE, LEGENDA))
        assert caixa is None or caixa.fracao == pytest.approx(1) or caixa.fracao < 0.02


def test_em_pe_sem_saber_quem_fala_mostra_todos():
    planos = em_pe([Rosto("P1", 0.27, 0.35, 0.2, 0.13), Rosto("P2", 0.75, 0.36, 0.2, 0.13)])
    assert [disposicao(p) for p in planos] == [INTEIRO]


def test_video_deitado_com_tarjas_dentro_de_um_em_pe():
    """O 16:9 postado em pé, com preto em cima e embaixo: enquadra a imagem de dentro, e não a tela com as tarjas."""
    miolo = (0.0, 0.342, 1.0, 0.658)
    rosto = Rosto("P1", 0.5, 0.46, 0.16, 0.1)
    planos = em_pe([rosto], olhar=Olhar(bordas={"P1": 1.2}, util=miolo))
    assert planos and disposicao(planos[0]) in (CHEIO, MEDIO)
    (janela, *_) = janelas(planos[0], 0, EM_PE, LEGENDA)
    assert janela.fonte[1] >= miolo[1] - 0.002 and janela.fonte[3] <= miolo[3] + 0.002


def test_nada_para_planejar():
    assert planos_em_pe([], [], {}, lambda c, r: Olhar(), EM_PE, LEGENDA, []) == []
    assert alternar_zoom([Plano(0, 30)], {}, [6.0], HD, LEGENDA) == [Plano(0, 30)]
