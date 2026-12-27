import pytest
from tests.auxiliares_voz import escuta

from esteira.modelos import Palavra
from esteira.tempos_da_voz import SAIDA, acertar, comeco_do_corte, fim_do_corte


def _palavras(*dados):
    return [Palavra(texto, de, ate) for texto, de, ate in dados]


def test_a_ultima_palavra_sai_inteira():
    # "também" acaba em 2,0 na transcrição, e a voz segue até 2,4.
    p = _palavras(("também.", 1.6, 2.0), ("Oi,", 5.0, 5.4))
    assert fim_do_corte(p, 0, escuta(8, [(1.5, 2.4), (5, 8)])) == pytest.approx(2.4 + SAIDA, abs=0.04)


def test_para_antes_da_palavra_seguinte():
    p = _palavras(("site.", 1.6, 2.0), ("Yeah,", 2.3, 2.6))
    fim = fim_do_corte(p, 0, escuta(8, [(1.5, 2.2), (2.3, 8)]))
    assert 2.15 <= fim < 2.3


def test_sem_pausa_entre_as_duas_corta_no_ponto_mais_quieto():
    p = _palavras(("emocionante.", 1.0, 2.0), ("Sí,", 2.4, 2.8))
    som = escuta(8, [(1, 8)])
    som.volume[68:70] = -30  # 2,18 a 2,24
    assert fim_do_corte(p, 0, som) == pytest.approx(2.19, abs=0.03)


def test_a_voz_de_outra_fala_nao_entra_no_fim():
    p = _palavras(("know", 1.6, 2.0), ("placing", 5.0, 5.4))
    assert fim_do_corte(p, 0, escuta(8, [(1.5, 3.5), (5, 8)])) <= 2.0 + 0.6 + 0.01


def test_ultima_palavra_do_episodio():
    p = _palavras(("fim.", 1.6, 2.0))
    assert fim_do_corte(p, 0, escuta(2.1, [(1.5, 2.1)])) == pytest.approx(2.1, abs=0.04)


def test_o_corte_nao_abre_so_com_musica():
    p = _palavras(("caso.", 1.0, 1.5), ("Wikipédia", 2.0, 4.0), ("tem", 4.0, 4.3))
    som = escuta(8, [(0.5, 1.6), (3.0, 8)], sons=[(1.8, 3.0, 0.04, -14)])
    assert comeco_do_corte(p, 1, som) == pytest.approx(2.92, abs=0.04)


def test_a_primeira_silaba_marcada_tarde_entra():
    p = _palavras(("quiso.", 1.0, 1.5), ("¿Qué", 2.0, 2.3), ("consejo", 2.3, 2.8))
    assert comeco_do_corte(p, 1, escuta(8, [(0.5, 1.5), (1.82, 2.1), (2.3, 8)])) == pytest.approx(1.74, abs=0.04)


def test_o_resto_da_palavra_de_antes_fica_de_fora():
    p = _palavras(("informação.", 1.0, 1.5), ("Uma", 2.0, 2.6), ("taça", 2.6, 3.0))
    comeco = comeco_do_corte(p, 1, escuta(8, [(0.5, 2.06), (2.55, 8)]))
    assert 2.04 < comeco <= 2.3  # e o meio de "Uma" fica dentro, senão ela sumiria da legenda


def test_sem_a_escuta_as_pontas_ficam_onde_estavam():
    p = _palavras(("um", 1.0, 1.5), ("dois", 2.0, 2.3), ("três", 4.0, 4.3))
    assert (comeco_do_corte(p, 1, None), fim_do_corte(p, 1, None)) == (2.0, 2.3)


def test_a_palavra_marcada_no_silencio_vai_para_perto_da_frase():
    p = _palavras(("atrasadas.", 1.0, 1.6), ("A", 2.0, 2.5), ("Wikipédia", 4.0, 4.8))
    certas = acertar(p, escuta(8, [(0.9, 1.7), (3.95, 8)]))
    assert [q.texto for q in certas] == ["atrasadas.", "A", "Wikipédia"]
    assert 3.8 <= certas[1].inicio < certas[1].fim <= 4.0


def test_o_fim_e_o_comeco_de_quem_esta_ao_lado_de_uma_pausa_vao_para_a_voz():
    p = _palavras(("então", 0.5, 1.0), ("foi.", 1.0, 1.3), ("Depois", 2.0, 3.4), ("veio", 3.4, 8.0))
    certas = acertar(p, escuta(8, [(0.5, 1.6), (3.0, 8)]))
    assert certas[1].fim == pytest.approx(1.6, abs=0.04)
    assert certas[2].inicio == pytest.approx(2.97, abs=0.04)
    assert (certas[0], certas[3]) == (p[0], p[3])  # quem não encosta em pausa não muda


def test_as_palavras_continuam_em_ordem_e_sem_uma_por_cima_da_outra():
    p = _palavras(("a", 0.2, 0.4), ("b", 1.0, 1.1), ("c", 1.15, 1.2), ("d", 3.0, 3.1), ("e", 3.9, 4.4))
    certas = acertar(p, escuta(8, [(0.1, 0.9), (1.1, 1.5), (3.8, 8)]))
    tempos = [t for q in certas for t in (q.inicio, q.fim)]
    assert tempos == sorted(tempos)


def test_a_palavra_esticada_por_cima_da_pausa_fica_junto_da_frase_dela():
    p = [Palavra("projeto.", 0, 1), Palavra("Isso", 1, 1.9), Palavra("foi", 1.9, 2.3)]
    a, b, c = acertar(p, escuta(3, [(0, 1.2), (1.9, 2.3)]))
    assert a.fim == pytest.approx(1.2, abs=0.04)  # o resto da voz é da palavra de antes
    assert b.inicio == pytest.approx(1.87, abs=0.04) and b.fim - b.inicio >= 0.1
    assert b.fim <= c.inicio < c.fim


def test_a_palavra_dita_antes_da_pausa_acaba_onde_a_voz_acaba():
    p = [Palavra("para", 0, 0.5), Palavra("ele", 0.5, 2.0), Palavra("vai", 2.05, 2.4)]
    a, b, c = acertar(p, escuta(3, [(0, 1.0), (2.0, 2.4)]))
    assert (b.inicio, b.fim) == (0.5, pytest.approx(1.0, abs=0.04)) and c.inicio == pytest.approx(2.05, abs=0.06)


def test_a_silaba_presa_no_meio_da_palavra_nao_a_divide():
    p = [Palavra("a", 0, 0.2), Palavra("apto", 0.2, 1.0), Palavra("vai", 1.0, 1.4)]
    assert acertar(p, escuta(2, [(0, 0.45), (0.65, 1.4)]))[1] == p[1]
