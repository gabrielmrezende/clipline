"""Nome próprio errado na legenda: só ele muda, só com outra fonte confirmando, e nada que mude a fala passa.

As falas são de um episódio de verdade (NASA, domínio público) e as respostas da Wikipédia, as que ela deu em 27/12/2026."""

import json
from pathlib import Path

import pytest

from esteira import nomes
from esteira.legenda import montar_cues
from esteira.modelos import Cue, Palavra
from esteira.nomes import Conferente, Par, em_ordem, trocar_na_legenda, trocar_no_texto
from esteira.receita import Receita, ler_receita

DADOS = json.loads((Path(__file__).parent / "dados_nomes_nasa.json").read_text("utf-8"))
FALA = [Palavra(*p) for parte in ("Johnny sozinho", "Chell Lindgren", "Johnny Kim") for p in DADOS[parte]]
KJELL = {"ouvido": "Chell Lindgren", "certo": "Kjell Lindgren", "completo": "Kjell Lindgren"}
JONNY = {"ouvido": "Johnny Kim", "certo": "Jonny Kim", "completo": "Jonny Kim"}
SO_JONNY = {"ouvido": "Johnny", "certo": "Jonny", "completo": "Jonny Kim"}

ARTIGOS = {"Kjell N. Lindgren", "Jonny Kim", "Reid Wiseman", "Mark Kelly", "Scott Kelly", "Maria Silva", "Mario Silva", "Stared", "Fourteen"}
DESVIOS = {"Kjell Lindgren": "Kjell N. Lindgren", "Johnny Kim": "Jonny Kim"}


class Wikipedia:
    def __init__(self):
        self.perguntas = []

    def __call__(self, idioma, parametros):
        self.perguntas.append((idioma, parametros["titles"]))
        titulos = parametros["titles"].split("|")
        finais = dict.fromkeys(DESVIOS.get(t, t) for t in titulos)
        return {"query": {"redirects": [{"from": t, "to": DESVIOS[t]} for t in titulos if t in DESVIOS],
                          "pages": [{"title": t} if t in ARTIGOS else {"title": t, "missing": True} for t in finais]}}


def _legenda(palavras=FALA):
    return montar_cues(palavras, [(palavras[0].inicio, palavras[-1].fim)])


def _decidir(*pares, palavras=FALA, fontes=(), consultar=None, idioma="en", **extra):
    conferente = Conferente(_legenda(palavras), palavras, fontes, idioma, consultar or Wikipedia(), **extra)
    return conferente.decidir({"nomes": list(pares)})


def _aplicar(legenda, decisoes):
    for par in em_ordem(decisoes):
        legenda, _ = trocar_na_legenda(legenda, par)
    return legenda


def _palavras(cues):
    return [p for c in cues for linha in c.linhas for p in linha.split(" ")]


def _tempos(cues):
    return [(c.inicio, c.fim, c.palavras) for c in cues]


def _frase(texto, inicio=0.0):
    return [Palavra(p, inicio + i * 0.5, inicio + i * 0.5 + 0.4) for i, p in enumerate(texto.split())]


# --- os dois casos do episódio de verdade -----------------------------------------------------------------------


def test_os_dois_nomes_saem_certos_e_o_resto_fica_igual_palavra_por_palavra():
    antes = _legenda()
    decisoes = _decidir(KJELL, JONNY)
    depois = _aplicar(antes, decisoes)
    texto = " ".join(_palavras(depois))
    assert "then Kjell Lindgren started laughing" in texto and "Jonny Kim" in texto
    assert "Chell" not in texto and "Johnny" not in texto  # o "Johnny" sozinho é o mesmo Jonny Kim
    mudaram = [(a, b) for a, b in zip(_palavras(antes), _palavras(depois), strict=True) if a != b]
    assert set(mudaram) == {("Chell", "Kjell"), ("Johnny", "Jonny")}
    assert _tempos(antes) == _tempos(depois)
    assert {d.link for d in decisoes} == {"https://en.wikipedia.org/wiki/Kjell_N._Lindgren", "https://en.wikipedia.org/wiki/Jonny_Kim"}


def test_o_primeiro_nome_sozinho_vale_se_o_episodio_diz_o_sobrenome():
    assert [d.vale for d in _decidir(SO_JONNY)] == [True]
    sem_sobrenome = [Palavra(*p) for p in DADOS["Johnny sozinho"]]
    assert "o episódio não fala" in _decidir(SO_JONNY, palavras=sem_sobrenome)[0].motivo
    com_outro = FALA + _frase("Then I met Johnny Cash in Nashville.", 3000)
    assert _decidir(SO_JONNY, palavras=com_outro)[0].motivo == "há mais de um “Johnny” no episódio"


# --- o agente tentando mudar a fala -----------------------------------------------------------------------------


@pytest.mark.parametrize(("ouvido", "certo"), [
    ("started", "stared"),  # verbo; "Stared" existe na Wikipédia de mentira
    ("Chell Lindgren started", "Kjell Lindgren stopped"),  # verbo pendurado no nome
    ("Chell Lindgren started", "Kjell Lindgren"),  # apaga o verbo
    ("But then Chell Lindgren", "Kjell Lindgren"),  # apaga o "mas"
    ("Chell Lindgren", "Kjell Lindgren not"),  # acrescenta uma negação
    ("Chell Lindgren", "Reid Wiseman"),  # outra pessoa, que existe
    ("Everyone", "Everett"),
])
def test_o_agente_nao_consegue_mudar_a_fala(ouvido, certo):
    wikipedia = Wikipedia()
    decisao = _decidir({"ouvido": ouvido, "certo": certo, "completo": certo}, consultar=wikipedia)[0]
    assert not decisao.vale and wikipedia.perguntas == []  # recusado antes de perguntar a alguém
    assert _aplicar(_legenda(), [decisao]) == _legenda()


@pytest.mark.parametrize(("fala", "ouvido", "certo", "idioma"), [
    ("Foram Quarenta pessoas ali. Vi Quarenta de novo.", "Quarenta", "Quatorze", "pt"),
    ("Ele foi na Apollo 13 mesmo.", "Apollo 13", "Apollo 11", "pt"),
    ("Eles viram Não Fui ontem.", "Não Fui", "Nao Foi", "pt"),
    ("He spent Forty days there with Forty men.", "Forty", "Fourteen", "en"),
])
def test_numero_e_negacao_nunca_mudam(fala, ouvido, certo, idioma):
    decisao = _decidir({"ouvido": ouvido, "certo": certo}, palavras=_frase(fala), idioma=idioma, fontes=[("o glossário", certo)])[0]
    assert not decisao.vale


@pytest.mark.parametrize(("ouvido", "certo", "motivo"), [
    ("Doutor Lindgrin", "Lindgren", "não soa parecido"),  # tiraria o "Doutor", que foi dito
    ("Mark Kelly", "Scott Kelly", "não soa parecido"),
    ("Maria Silva", "Mario Silva", "os dois nomes existem"),
    ("João Pontes", "José Pontes", "não soa parecido"),
])
def test_trocar_a_pessoa_e_recusado(ouvido, certo, motivo):
    palavras = _frase(f"Ontem falei com {ouvido} de novo.")
    assert motivo in _decidir({"ouvido": ouvido, "certo": certo}, palavras=palavras, idioma="pt")[0].motivo


def test_palavra_que_so_aparece_em_comeco_de_frase_nao_e_nome():
    palavras = _frase("Marcos saiu. Marcos voltou.")
    assert "começo de frase" in _decidir({"ouvido": "Marcos", "certo": "Marcus"}, palavras=palavras, idioma="pt")[0].motivo


# --- a segunda fonte --------------------------------------------------------------------------------------------


def test_o_glossario_confirma_sem_internet():
    def sem_internet(idioma, parametros):
        raise OSError("sem rede")

    decisao = _decidir(KJELL, consultar=sem_internet, fontes=[("o glossário", "Kjell Lindgren")])[0]
    assert decisao.vale and decisao.fonte == "confere com o glossário"
    recusado = _decidir(KJELL, consultar=sem_internet)[0]
    assert not recusado.vale and "não consegui consultar" in recusado.motivo
    assert recusado.suspeita.startswith("Chell Lindgren: conferir 'Kjell Lindgren'")


def test_quando_o_titulo_escreve_como_na_legenda_nada_muda():
    decisao = _decidir(KJELL, fontes=[("o título do vídeo", "Uma conversa com Chell Lindgren")])[0]
    assert decisao.motivo == "o título do vídeo escreve como está na legenda"


def test_nome_que_ninguem_confirma_so_e_avisado():
    par = {"ouvido": "Chell Lindgren", "certo": "Chelle Lindgren"}
    assert "nem a Wikipédia" in _decidir(par)[0].motivo


def test_a_grafia_errada_que_a_wikipedia_so_desvia_nao_vale():
    palavras = _frase("We met Jonny Kim yesterday.")
    assert not _decidir({"ouvido": "Jonny Kim", "certo": "Johnny Kim"}, palavras=palavras)[0].vale


def test_legenda_que_a_pessoa_mudou_so_e_avisada():
    wikipedia = Wikipedia()
    decisao = _decidir(KJELL, parado="você mexeu", consultar=wikipedia)[0]
    assert decisao.motivo == "você mexeu" and wikipedia.perguntas == []


def test_nome_que_nao_esta_no_corte_e_resposta_malfeita_sao_ignorados():
    assert _decidir({"ouvido": "Neil Armstrong", "certo": "Neil Armstrongue"}) == []
    assert Conferente(_legenda(), FALA, (), "en", Wikipedia()).decidir({"nomes": ["Chell"]}) == []
    assert nomes.problemas_de_formato({"nomes": ["Chell"]}) and nomes.problemas_de_formato({}) == []


# --- a troca ----------------------------------------------------------------------------------------------------


def test_duas_palavras_que_viram_uma_ficam_com_o_tempo_das_duas():
    cue = Cue(1.0, 3.0, ["then Kay Jell", "Lindgren said"], palavras=[[1.0, 1.2], [1.3, 1.5], [1.5, 1.8], [2.0, 2.4], [2.5, 3.0]])
    novas, tempos = trocar_na_legenda([cue], Par("Kay Jell Lindgren", "Kjell Lindgren", "Kjell Lindgren"))
    assert novas[0].linhas == ["then Kjell", "Lindgren said"] and tempos == [1.0]
    assert novas[0].palavras == [[1.0, 1.2], [1.3, 1.8], [2.0, 2.4], [2.5, 3.0]] and (novas[0].inicio, novas[0].fim) == (1.0, 3.0)


def test_nome_partido_entre_duas_telas_e_possessivo():
    cues = [Cue(0.0, 1.0, ["and then Chell"]), Cue(1.0, 2.0, ["Lindgren's team"], destaque="Lindgren's")]
    novas, _ = trocar_na_legenda(cues, Par("Chell Lindgren", "Kjell Lindgren", "Kjell Lindgren"))
    assert [c.linhas for c in novas] == [["and then Kjell"], ["Lindgren's team"]] and novas[1].destaque == "Lindgren's"
    assert trocar_na_legenda([Cue(0.0, 1.0, ["and Kay"]), Cue(1.0, 2.0, ["Jell left"])], Par("Kay Jell", "Kjell", "Kjell")) is None


def test_nome_certo_maior_que_a_linha_reparte_a_tela_ou_e_recusado():
    novas, _ = trocar_na_legenda([Cue(0.0, 1.0, ["ontem à noite com Schwarzeneger"])], Par("Schwarzeneger", "Schwarzenegger", "Schwarzenegger"))
    assert " ".join(novas[0].linhas) == "ontem à noite com Schwarzenegger" and max(map(len, novas[0].linhas)) <= 28
    no_limite = "Llanfairpwllgwyngyllgogeryc"
    assert trocar_na_legenda([Cue(0.0, 1.0, [no_limite])], Par(no_limite, f"{no_limite}he", "x")) is None


def test_no_texto_so_o_nome_muda():
    texto = "“Chell Lindgren started laughing”\n\nChell's joke, com Chell Lindgren. #nasa"
    pares = [Par("Chell Lindgren", "Kjell Lindgren", "Kjell Lindgren"), Par("Chell", "Kjell", "Kjell Lindgren")]
    assert trocar_no_texto(texto, pares) == "“Kjell Lindgren started laughing”\n\nKjell's joke, com Kjell Lindgren. #nasa"


def test_hashtag_arroba_e_link_ficam_como_estao():
    texto = "A wikipedia mudou. (Wikipedia, e a wikipedia's.)\n#wikipedia #Wikipedia, @wikipedia https://pt.wikipedia.org/wiki " \
            "wikipedia.org ajuda@wikipedia.org www.wikipedia/x"
    certo = trocar_no_texto(texto, [Par("wikipedia", "Wikipédia", "Wikipédia")])
    assert certo == texto.replace("A wikipedia mudou. (Wikipedia, e a wikipedia's.)",
                                  "A Wikipédia mudou. (Wikipédia, e a Wikipédia's.)")
    partes = trocar_no_texto("fui à Wiki #Pedia", [Par("Wiki Pedia", "Wikipédia", "Wikipédia")])
    assert partes == "fui à Wiki #Pedia"


def test_corte_preparado_de_novo_continua_com_o_nome_certo(tmp_path):
    receita = Receita([(FALA[0].inicio, FALA[-1].fim)], [], _legenda())
    nomes.corrigir(tmp_path, receita, _decidir(KJELL), base=tmp_path)
    (tmp_path / "edicoes.md").write_text("# Edições automáticas\n", "utf-8")  # o preparar escreve o arquivo do zero
    refeita = Receita(receita.faixas, [], _legenda())
    nomes.reaplicar_no_corte(tmp_path, refeita)
    assert [c.linhas for c in refeita.legenda] == [c.linhas for c in receita.legenda] != [c.linhas for c in _legenda()]
    assert (tmp_path / "edicoes.md").read_text("utf-8").count("virou") == 1
    sem_o_nome = Receita(receita.faixas, [], [])
    nomes.reaplicar_no_corte(tmp_path, sem_o_nome)
    assert sem_o_nome.legenda == [] and nomes.ja_trocados(tmp_path)  # a frase que volta depois traz o nome certo


def test_corrigir_grava_a_legenda_e_deixa_escrito_o_porque(tmp_path):
    (tmp_path / "edicoes.md").write_text("# Edições automáticas\n\n- 1.00s a 2.00s: pausa\n", "utf-8")
    recusado = _decidir({"ouvido": "started", "certo": "stared"})
    receita = Receita([(FALA[0].inicio, FALA[-1].fim)], [], _legenda())
    for _ in range(2):  # rodar de novo não repete a anotação nem esquece o que foi trocado
        nomes.corrigir(tmp_path, receita, _decidir(KJELL) + recusado, base=tmp_path)
        assert nomes.ja_trocados(tmp_path) == [Par("Chell Lindgren", "Kjell Lindgren", "Kjell Lindgren")]
    assert "Kjell Lindgren" in (tmp_path / "legenda.srt").read_text("utf-8")
    assert "Kjell Lindgren" in " ".join(_palavras(ler_receita(tmp_path).legenda))
    gravado = json.loads((tmp_path / "nomes.json").read_text("utf-8"))
    assert gravado["recusadas"][0]["ouvido"] == "started"
    edicoes = (tmp_path / "edicoes.md").read_text("utf-8")
    assert "- 1.00s a 2.00s: pausa" in edicoes and edicoes.count("virou") == 1 and "wikipedia.org/wiki/Kjell_N._Lindgren" in edicoes
