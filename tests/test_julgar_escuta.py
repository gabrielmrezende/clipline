"""O que vale da resposta do agente sobre os pontos em que as escutas não combinam."""

import pytest

from esteira import escutas, julgar_escuta
from esteira.julgar_escuta import Trecho, decidir, textos_da_pergunta
from esteira.modelos import Corte, Palavra
from esteira.segunda_escuta import Lugar, Versao


def falar(texto, inicio=10.0):
    return [Palavra(p, round(inicio + i * 0.4, 2), round(inicio + i * 0.4 + 0.3, 2)) for i, p in enumerate(texto.split())]


def corte(fim=60.0):
    return Corte(1, "Um título", 10.0, fim, "calmo")


def trecho(texto, *lugares, idioma="pt", ouviu=5):
    return Trecho(corte(), falar(texto), list(lugares), ouviu, idioma)


def lugar(de, ate, escrito, *versoes, iguais=0, **extra):
    return Lugar(de, ate, escrito, tuple(Versao(t, v, ()) for t, v in versoes), iguais, extra.pop("muda", False), **extra)


POLITICA = lugar(4, 5, "política.", ("do lixo.", 4), ("do luxo.", 1))


def responder(t, pontos=None, **resto):
    return decidir({"pontos": pontos or {}, "outras": [], "duvidas": [], **resto}, t)


def mudancas(decisoes):
    return [(c.era, c.ficou) for c in decisoes.correcoes if c.era != c.ficou]


def test_escolhe_a_versao_pela_letra():
    t = trecho("Ele joga na lata política. E pronto.", POLITICA)
    decisoes, problemas = responder(t, {"1": "b"})
    assert (mudancas(decisoes), problemas) == ([("política.", "do lixo.")], [])
    assert decisoes.correcoes[0].como == "ouvido em 4 de 5 escutas"
    assert mudancas(responder(t, {"1": {"texto": "do lixo"}})[0]) == [("política.", "do lixo.")]


def test_ficar_como_esta_confirma_a_palavra():
    t = trecho("Ele joga na lata política. E pronto.", POLITICA)
    decisoes, _ = responder(t, {"1": "a"})
    assert [(c.era, c.ficou) for c in decisoes.correcoes] == [("política.", "política.")]
    decisoes, _ = responder(t, {"1": "a"}, duvidas=["1: não dá para saber"])
    assert decisoes.correcoes == [] and decisoes.duvidas == ["1: não dá para saber"]


@pytest.mark.parametrize("ponto, dica", [
    (None, "ponto 1: sem resposta"), ("z", "letra de a até c"), ("", "letra de a até c"), ({"texto": " "}, "texto"), (3, "letra de a"),
])
def test_resposta_torta_diz_o_que_falta(ponto, dica):
    t = trecho("Ele joga na lata política. E pronto.", POLITICA)
    decisoes, problemas = responder(t, {} if ponto is None else {"1": ponto})
    assert not decisoes.correcoes and dica in problemas[0]


def test_resposta_sem_os_objetos():
    t = trecho("oi")
    assert "pontos" in decidir({}, t)[1][0] and "listas" in decidir({"pontos": {}, "outras": {"a": 1}}, t)[1][0]


def test_palavra_comum_vale_quando_soa_parecido():
    like = lugar(1, 2, "like", ("lac", 1), iguais=4)
    decisoes, problemas = responder(trecho("we like a lot", like, idioma="en"), {"1": {"texto": "lack"}})
    assert (mudancas(decisoes), problemas) == ([("like", "lack")], [])
    assert decisoes.correcoes[0].como == "soa parecido com o que foi ouvido"


def test_trocar_a_ideia_e_recusado_com_motivo():
    t = trecho("Ele joga na lata política. E pronto.", POLITICA)
    decisoes, problemas = responder(t, {"1": {"texto": "de reciclagem do município"}})
    assert not decisoes.correcoes
    assert "não soa como “política.” ou “do lixo.”" in problemas[0] and "duvidas" in problemas[0]


@pytest.mark.parametrize("base, onde, certo, idioma", [
    ("eles vão votar hoje", lugar(1, 2, "vão", ("vam", 1), iguais=4), "não vão", "pt"),
    ("são 13 reais", lugar(1, 2, "13", ("treze,", 1), iguais=4), "30", "pt"),
    ("isso é legal", lugar(2, 3, "legal", ("legau", 1), iguais=4), "ilegal", "pt"),
])
def test_negacao_e_numero_so_com_alguma_escuta(base, onde, certo, idioma):
    decisoes, problemas = responder(trecho(base, onde, idioma=idioma), {"1": {"texto": certo}})
    assert not decisoes.correcoes and "negação ou um número" in problemas[0]


def test_negacao_que_uma_escuta_ouviu_vale_e_fica_marcada():
    onde = lugar(1, 2, "vão", ("não vão", 1), iguais=4, muda=True)
    decisoes, _ = responder(trecho("eles vão votar", onde), {"1": "b"})
    assert mudancas(decisoes) == [("vão", "não vão")] and decisoes.correcoes[0].muda_sentido


def test_no_sem_firmeza_pode_ser_outra_palavra_de_som_quase_igual():
    firme, incerto = lugar(1, 2, "no", iguais=5, muda=True), lugar(1, 2, "no", iguais=5, muda=True, negacao_incerta=True)
    fala = "proyecto no estás haciendo bien"
    assert "negação" in responder(trecho(fala, firme, idioma="es"), {"1": {"texto": "uno"}})[1][0]
    decisoes, problemas = responder(trecho(fala, incerto, idioma="es"), {"1": {"texto": "uno"}})
    assert mudancas(decisoes) == [("no", "uno")] and not problemas and decisoes.correcoes[0].muda_sentido
    assert responder(trecho(fala, incerto, idioma="es"), {"1": {"texto": "siempre"}})[1]


def test_o_que_todas_ouviram_nao_sai_da_legenda():
    decisoes, problemas = responder(trecho("eu disse que não", lugar(3, 4, "não", iguais=5)), {"1": {"texto": "."}})
    assert not decisoes.correcoes and problemas


def test_fala_que_ninguem_disse_sai_quando_uma_escuta_nao_ouviu():
    onde = lugar(0, 3, "MARTIN SPLITT -", ("", 4), iguais=1)
    assert mudancas(responder(trecho("MARTIN SPLITT - isso existe", onde), {"1": "b"})[0]) == [("MARTIN SPLITT -", "")]


def test_nome_novo_e_assunto_da_pergunta_dos_nomes():
    decisoes, problemas = responder(trecho("falei com yuna ontem", lugar(2, 3, "yuna", ("iuna", 2))), {"1": {"texto": "a Una"}})
    assert not decisoes.correcoes and "nome" in problemas[0]


# --- fora dos pontos --------------------------------------------------------------------------------------------


def outras(ouvido, certo):
    return [{"ouvido": ouvido, "certo": certo}]


def test_corrige_fora_dos_pontos_o_que_soa_parecido():
    t = trecho("bueno que no titulle. O sea, siempre", idioma="es")
    decisoes, problemas = responder(t, outras=outras("que no titulle.", "que no titubee"))
    assert (mudancas(decisoes), problemas) == ([("titulle.", "titubee.")], [])


@pytest.mark.parametrize("ouvido, certo, dica", [
    ("isso não está aí", "x", "não está na fala"), ("de", "da", "mais de uma vez"), ("de novo", "de velho antigo", "não soa como"),
    ("", "x", "precisa de"), ("lata política.", "lata do lixo", "já é um ponto marcado"),
])
def test_fora_dos_pontos_recusa_com_motivo(ouvido, certo, dica):
    t = trecho("Ele joga na lata política. E de novo de casa.", POLITICA)
    decisoes, problemas = responder(t, {"1": "b"}, outras=outras(ouvido, certo))
    assert not decisoes.correcoes and dica in problemas[0]


# --- a pergunta -------------------------------------------------------------------------------------------------


def test_a_pergunta_mostra_a_fala_as_versoes_e_o_que_vem_em_volta():
    palavras = [*falar("antes disso", 5.0), *falar("Ele joga na lata política. E pronto."), *falar("depois disso", 70.0)]
    onde = Lugar(6, 7, "política.", (Versao("do lixo.", 4, ()), Versao("", 1, ())), 0, False)
    tarefa, resposta, dados = textos_da_pergunta(Trecho(corte(20.0), palavras, [onde], 5, "pt"))
    assert "Ele joga na lata [1: política.] E pronto." in dados
    assert "b) do lixo. | 4 de 5 escutas" in dados and "c) (nada: ninguém fala aqui) | 1 de 5 escutas" in dados
    assert "<antes>\nantes disso\n</antes>" in dados and "<depois>\ndepois disso\n</depois>" in dados
    assert "5 vezes" in tarefa and '"pontos"' in resposta


def test_acerta_o_ponto_que_partia_a_frase():
    t = trecho("e eu fico. Bastante orgulhoso, sim")
    decisoes, problemas = responder(t, outras=outras("eu fico. Bastante orgulhoso,", "eu fico bastante orgulhoso,"))
    assert problemas == [] and mudancas(decisoes) == [("fico. Bastante", "fico bastante")]


def test_as_escutas_guardadas_dao_a_mesma_pergunta(tmp_path):
    palavras = [*falar("antes", 5.0), *falar("Ele joga na lata política. E pronto."), *falar("depois", 70.0)]
    ouvidas = [falar("Ele joga na lata do lixo. E pronto.")] * 3
    c = corte(20.0)
    t = escutas.juntar(c, escutas.palavras_perto(palavras, c), ouvidas, "pt")
    assert [x.escrito for x in t.lugares] == ["política."]
    escutas.guardar(tmp_path / "trabalho", t, tmp_path)
    lido = escutas.ler(tmp_path / "trabalho", c, palavras, "pt")
    assert textos_da_pergunta(lido) == textos_da_pergunta(t) and lido.lugares == t.lugares
    assert not escutas.concluida(tmp_path / "trabalho", c)
    escutas.concluir(tmp_path / "trabalho", tmp_path)
    assert escutas.concluida(tmp_path / "trabalho", c)
    outro = Corte(1, "Um título", 10.8, 20.0, "calmo")  # a pessoa mudou o começo: falta ouvir
    assert escutas.ler(tmp_path / "trabalho", outro, palavras, "pt") is None and not escutas.concluida(tmp_path / "trabalho", outro)
    assert julgar_escuta.CHAVE == "escuta"


def test_so_pergunta_o_que_esta_dentro_do_corte():
    palavras = falar("um dois três quatro cinco seis sete oito nove dez")
    c = Corte(1, "x", palavras[3].inicio, palavras[6].fim, "calmo")
    ouvidas = [falar("hum dois três quatro cinquenta seis sete oito nove treze")] * 3
    assert [x.escrito for x in escutas.juntar(c, palavras, ouvidas, "pt").lugares] == ["cinco"]
    assert escutas.juntar(Corte(1, "x", 900.0, 910.0, "calmo"), [], ouvidas, "pt").lugares == []


def test_a_fala_que_faltava_antes_do_corte_nao_vira_pergunta():
    """No vídeo 10, o "Il y avait" da frase anterior aparecia como fala que faltava na abertura do corte."""
    palavras = falar("Quand j'étais jeune", 1.5)
    c, antes, dentro = Corte(1, "x", 1.0, palavras[-1].fim, "calmo"), falar("Il y", 0.2), falar("Bon", 1.1)
    assert escutas.juntar(c, palavras, [antes + palavras] * 3, "fr").lugares == []
    achado, = escutas.juntar(c, palavras, [dentro + palavras] * 3, "fr").lugares
    assert achado.versoes[0].texto == "Bon"
