"""Comparar pelo som: os pares são erros de verdade da transcrição, achados em vídeos de teste."""

import pytest

from esteira.pronuncia import nega_com_prefixo, parecido, sons


@pytest.mark.parametrize("idioma, ouvido, certo", [
    ("en", "like", "lack"), ("en", "micrograms", "micro grants"), ("en", "commerce", "Commons"), ("en", "yuna", "Una"),
    ("fr", "salle", "sale"), ("fr", "toilettes", "toilette"), ("pt", "IC Projeto", "wikiprojeto"), ("es", "titulle", "titubee"),
    ("es", "les cuesta", "nos cuestiona"), ("es", "muestran", "muéstranos"), ("es", "no estás", "uno estás"),
    ("de", "Rat", "Rad"), ("it", "c'è", "ce"), ("pt", "sessão", "seção"), ("pt", "conserto", "concerto"),
])
def test_o_que_foi_mal_ouvido_soa_parecido(idioma, ouvido, certo):
    assert parecido(ouvido, certo, idioma) >= 0.6


@pytest.mark.parametrize("idioma, a, b", [
    ("pt", "sempre", "nunca"), ("pt", "ganhar", "perder"), ("pt", "proposta", "pesquisa"), ("en", "good", "bad"), ("en", "won", "lost"),
    ("en", "right", "wrong"), ("es", "bien", "mal"), ("es", "siempre", "también"), ("fr", "jamais", "toujours"),
])
def test_trocar_a_ideia_nao_soa_parecido(idioma, a, b):
    assert parecido(a, b, idioma) < 0.6


def test_escrita_igual_no_som_fica_igual():
    assert sons("casa", "pt") == sons("caza", "pt") and sons("sale", "fr") == sons("salle", "fr")


def test_idioma_sem_regra_compara_pelas_gerais():
    assert parecido("filosofia", "philosophia", "xx") > 0.9 and parecido("casa", "livro", "xx") < 0.5


def test_ideograma_nao_mostra_o_som():
    assert parecido("東京", "東京", "ja") == 1.0 and parecido("東京", "京都", "ja") == 0.0


def test_sem_letra_nenhuma_nao_ha_o_que_comparar():
    assert parecido("", "casa", "pt") == 0.0 and parecido("...", "!", "pt") == 0.0


@pytest.mark.parametrize("a, b, nega", [
    ("possível", "impossível", True), ("legal", "illegal", True), ("like", "dislike", True), ("possível", "possíveis", False),
    ("tende", "entende", False), ("casa", "casa", False),
])
def test_o_prefixo_que_vira_o_sentido(a, b, nega):
    assert nega_com_prefixo(a, b) is nega
