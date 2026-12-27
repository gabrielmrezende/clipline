import json

import pytest

from esteira.legenda import montar_cues
from esteira.modelos import Palavra
from esteira.pedacos import consertar, gruda, juntar
from esteira.transcrever import ler_palavras


def _cruas(*textos, certezas=None):
    """Como o Whisper entrega: com o espaço na frente de quem começa palavra."""
    return [Palavra(t, i * 0.3, i * 0.3 + 0.3, certeza=(certezas or [1.0] * len(textos))[i]) for i, t in enumerate(textos)]


def _textos(palavras):
    return [p.texto for p in palavras]


@pytest.mark.parametrize(("idioma", "cruas", "certo"), [
    ("fr", [" Quand", " j", "'étais", " petit,"], ["Quand", "j'étais", "petit,"]),
    ("fr", [" un", " verre", " d", "'eau", " ?"], ["un", "verre", "d'eau?"]),
    ("it", [" l", "'acqua", " dell", "'anno"], ["l'acqua", "dell'anno"]),
    ("ca", [" l", "'aigua"], ["l'aigua"]),
    ("pt", [" um", " copo", " d", "'água"], ["um", "copo", "d'água"]),
    ("en", [" the", " yuna", ".com", " site"], ["the", "yuna.com", "site"]),
    ("es", [" el", " 100", "%", " de", " 3", ",5"], ["el", "100%", "de", "3,5"]),
    ("en", [" R", "&D", " and", " AT", "&T"], ["R&D", "and", "AT&T"]),
    ("pt", [" pós", "-crise", " de", " 2", ".000"], ["pós-crise", "de", "2.000"]),
])
def test_obedece_ao_espaco_que_o_whisper_pos(idioma, cruas, certo):
    assert _textos(juntar(_cruas(*cruas), idioma)) == certo


def test_junta_o_tempo_e_a_certeza_dos_pedacos():
    inteira = juntar(_cruas(" j", "'étais", certezas=[0.2, 0.8]), "fr")[0]
    assert (inteira.inicio, inteira.fim) == (0.0, 0.6)
    assert inteira.certeza == pytest.approx((0.2 * 1 + 0.8 * 5) / 6)


def test_palavra_com_espaco_proprio_nunca_e_colada():
    assert _textos(juntar(_cruas(" get", " 'em", " until", " 'cause"), "en")) == ["get", "'em", "until", "'cause"]


@pytest.mark.parametrize("idioma", ["ja", "zh", "xx"])
def test_lingua_que_nao_usa_espaco_fica_como_veio(idioma):
    assert _textos(juntar(_cruas("今日", "は", "いい", "天気"), idioma)) == ["今日", "は", "いい", "天気"]


@pytest.mark.parametrize(("idioma", "antes", "depois"), [
    ("fr", "j", "'étais"), ("fr", "qu", "’il"), ("fr", "aujourd", "'hui"), ("fr", "D", "'accord,"), ("it", "dell", "'arte"),
    ("pt", "d", "'água"), ("en", "yuna", ".com"), ("en", "3", ",000"), ("en", "v2", ".0"), ("es", "100", "%"), ("pt", "pós", "-crise"),
    ("fr", "ça", "?"), ("en", "R", "&D"),
])
def test_a_transcricao_antiga_volta_a_ficar_inteira(idioma, antes, depois):
    assert gruda(antes, depois, idioma)


@pytest.mark.parametrize(("idioma", "antes", "depois"), [
    ("en", "just", "'cause"), ("en", "of", "'em"), ("en", "said", "'hello"), ("pt", "disse", "'não"), ("pt", "sim.", "-não"),
    ("en", "word", "word"), ("pt", "casa", "1,5"), ("de", "ich", "'ne"),
])
def test_na_duvida_a_transcricao_antiga_fica_como_esta(idioma, antes, depois):
    assert not gruda(antes, depois, idioma)


def test_com_uma_pausa_no_meio_sao_duas_falas():
    assert len(consertar([Palavra("d", 0, 0.2), Palavra("'eau", 1.4, 1.8)], "fr")) == 2


def test_ler_palavras_conserta_no_idioma_do_episodio(tmp_path):
    pasta = tmp_path / "transcricao"
    pasta.mkdir()
    (pasta / "idioma.json").write_text('{"idioma": "fr"}', "utf-8")
    dados = [{"texto": "j", "inicio": 1.0, "fim": 1.1}, {"texto": "'étais", "inicio": 1.1, "fim": 1.5, "certeza": 0.4}]
    (pasta / "palavras.json").write_text(json.dumps(dados), "utf-8")
    assert ler_palavras(tmp_path) == [Palavra("j'étais", 1.0, 1.5)]


@pytest.mark.parametrize("quebra", ["simples", "equilibrada"])
def test_a_legenda_nao_separa_os_pedacos(quebra):
    palavras = [Palavra(t, i * 0.3, i * 0.3 + 0.3) for i, t in enumerate(["Je", "bois", "l", "'eau", "à", "100", "%."])]
    telas = montar_cues(palavras, [(0.0, 3.0)], quebra=quebra, frase=True, idioma="fr")
    escrito = " ".join(linha for c in telas for linha in c.linhas).lower()
    assert "l'eau" in escrito and "100%" in escrito
