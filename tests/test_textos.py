"""Os textos das redes contra a fala do corte, com exemplos bons e ruins em português e em inglês."""

import dataclasses
from pathlib import Path

import pytest

from esteira import config, julgamento
from esteira.citacoes import citacoes_falsas
from esteira.textos import avisos_com_a_fala, conferir_post_do_corte, fala_da_legenda, problemas_com_a_fala

FALA_PT = ("Eu não votei a favor disso, hum, eu avisei: a ponte custou quarenta milhões e nunca abriu. "
           "Faltou uma assinatura. Uma. E o prefeito disse que ia resolver em 2019.")
FALA_EN = ("And I was so nervous that I would get the call. I missed it by four minutes. And my boss said, call them back. "
           "You can't call that number back. I said, don't make any jokes, and then I made one.")
BONS_PT = {"youtube_titulo": "A ponte de 40 milhões parou por uma assinatura",
           "instagram": "Uma assinatura parou uma obra de 40 milhões.\n\nEle diz que “a ponte custou quarenta milhões e nunca abriu”.\n\n#ponte #obras",
           "tiktok": "A obra parou por falta de uma assinatura. #obras"}
BONS_EN = {"youtube_titulo": "NASA called, and she missed it by four minutes",
           "instagram": "She was told to “call them back”. She couldn't.\n\nThe number doesn't take calls. #NASA #astronaut",
           "tiktok": "NASA called. She missed it by 4 minutes. #NASA"}


@pytest.mark.parametrize("campos, fala, idioma", [(BONS_PT, FALA_PT, "pt"), (BONS_EN, FALA_EN, "en")])
def test_textos_bons_passam_sem_nada_a_dizer(campos, fala, idioma):
    assert problemas_com_a_fala(campos, fala, idioma) == []
    assert avisos_com_a_fala(campos, fala, idioma) == []


@pytest.mark.parametrize("texto, fala, idioma, trecho", [
    ('Ele disse: "eu votei contra a ponte".', FALA_PT, "pt", "não está na fala"),
    ("Ele disse: «a ponte custou… nunca abriu»", FALA_PT, "pt", "não está na fala"),  # juntou dois pedaços
    ("Ele diz que “votei a favor disso”", FALA_PT, "pt", "deixou de fora a negação"),
    ("Ele disse: “faltou uma assinatura", FALA_PT, "pt", "aspas sem par"),
    ("Você não vai acreditar no preço da ponte", FALA_PT, "pt", "promete o que o corte não diz"),
    ("The bridge was closed and the mayor is to blame for it", FALA_PT, "pt", "parece estar em inglês"),
    ("She said \"I missed the call of my life\"", FALA_EN, "en", "não está na fala"),
    ("She said 'I was not nervous' and left", FALA_EN, "en", "não está na fala"),
    ("Her rule was “make any jokes”", FALA_EN, "en", "deixou de fora a negação"),
    ("You won't believe who called her", FALA_EN, "en", "promete o que o corte não diz"),
    ("Ela perdeu a ligação da NASA e não pôde ligar de volta, isso é sério", FALA_EN, "en", "parece estar em português"),
])
def test_textos_ruins_voltam_com_o_motivo(texto, fala, idioma, trecho):
    problemas = problemas_com_a_fala({"tiktok": texto}, fala, idioma)
    assert len(problemas) == 1 and trecho in problemas[0], problemas


@pytest.mark.parametrize("texto, fala, idioma", [
    ("Ele diz: “Eu avisei: a ponte custou”", FALA_PT, "pt"),  # sem o "hum": hesitação não conta
    ("Ele não “votei a favor disso”", FALA_PT, "pt"),  # o "não" está no texto
    ("The astronauts' rule: don't joke. It's the pilots' rule too, isn't it?", FALA_EN, "en"),  # apóstrofo não é aspas
    ('Uma tela de 5" na ponte', FALA_PT, "pt"),
])
def test_o_que_nao_e_erro_nao_e_barrado(texto, fala, idioma):
    assert citacoes_falsas(texto, fala, idioma) == []


def test_isca_que_a_pessoa_disse_mesmo_passa():
    assert problemas_com_a_fala({"tiktok": "Você não vai acreditar"}, "Olha, você não vai acreditar nisso.", "pt") == []


@pytest.mark.parametrize("campo, texto, trecho", [
    ("youtube_titulo", "A ponte " * 9, "caracteres, e a rede pode mostrar só o começo"),
    ("instagram", "Neste corte, a ponte que não abriu.", "a primeira linha não diz o assunto"),
    ("instagram", "A ponte " * 20, "a primeira linha passa de 125"),
    ("tiktok", "A ponte. #fyp #obras", "hashtag que não diz o assunto (#fyp)"),
    ("tiktok", "A ponte. #a #b #c #d #e #f", "o app do TikTok hoje aceita até 5"),
    ("tiktok", "A ponte custou 90 milhões.", "o número 90 não está na fala"),
])
def test_o_que_so_vira_aviso(campo, texto, trecho):
    avisos = avisos_com_a_fala({campo: texto}, FALA_PT, "pt")
    assert len(avisos) == 1 and trecho in avisos[0], avisos


def _pasta(tmp_path: Path, tiktok: str) -> Path:
    (tmp_path / "trabalho").mkdir()
    (tmp_path / "trabalho" / "legenda.srt").write_text(
        "1\n00:00:00,000 --> 00:00:01,000\nA ponte custou\nquarenta milhões\n\n2\n00:00:01,000 --> 00:00:02,000\n2019\n", "utf-8")
    (tmp_path / "post.md").write_text(
        f"## YouTube\nTítulo: A ponte\n\nDescrição:\nObra.\n\n## Instagram\nObra.\n\n## TikTok\n{tiktok}\n", "utf-8")
    return tmp_path


def test_o_credito_da_musica_nao_conta_como_citacao(tmp_path):
    credito = 'Música: "Ice Flow" de Kevin MacLeod, licença CC BY 4.0.'
    pasta = _pasta(tmp_path, f"A ponte.\n\n{credito.rstrip('.')}")
    assert conferir_post_do_corte(pasta, credito) == ([], [])
    assert "Ice Flow" in conferir_post_do_corte(pasta)[0][0]


def test_a_fala_da_legenda_nao_leva_numero_nem_tempo(tmp_path):
    srt = (_pasta(tmp_path, "x") / "trabalho" / "legenda.srt").read_text("utf-8")
    assert fala_da_legenda(srt) == "A ponte custou quarenta milhões 2019"


def _dados(**textos):
    return {"momentos": [], "youtube_titulo": "A ponte", "youtube_descricao": "Obra.", "instagram": "Obra.", "tiktok": "Obra.", **textos}


def test_a_resposta_do_agente_com_citacao_inventada_volta(monkeypatch):
    srt = f"1\n00:00:00,000 --> 00:00:09,000\n{FALA_PT}\n"
    corte = julgamento.DadosDoCorte(1, "A ponte", srt, 60.0, None, [])
    assert julgamento.conferir_corte(_dados(**BONS_PT), corte) == []
    problemas = julgamento.conferir_corte(_dados(tiktok="“Eu roubei a ponte”"), corte)
    assert len(problemas) == 1 and problemas[0].startswith("tiktok: a citação “Eu roubei a ponte”")


def test_o_automatico_leva_o_mesmo_guia_da_skill(tmp_path, monkeypatch):
    ajustes = dataclasses.replace(config.Config(), transcricao_idioma="en")
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    texto = julgamento.pergunta_corte(julgamento.DadosDoCorte(1, "T", "", 60.0, None, []), tmp_path).texto
    guia = julgamento.ler_skill(julgamento.GUIA_DE_TEXTOS)
    assert guia and guia in texto and "references/textos.md" in julgamento.ler_skill("textos-e-calendario")
    assert "termina com o crédito da música" not in texto and "subagente" not in texto


def test_credito_em_outro_idioma_nao_vira_numero_fora_da_fala():
    """A receita de um corte antigo pode ter o crédito em português, com o post em inglês."""
    from esteira.musica import credito

    texto = {"tiktok": f"Nigeria trains new editors.\n\n{credito('Rains Will Fall', 'en')}"}
    assert avisos_com_a_fala(texto, "Nigeria trains new editors", "en", credito("Rains Will Fall")) == []


def test_numero_do_episodio_nao_precisa_estar_na_fala(tmp_path):
    episodio = tmp_path / "Mesa 04 - Ana"
    (episodio / "01-a").mkdir(parents=True), (episodio / "02-b").mkdir()
    (episodio / "episodio.json").write_text('{"quadro": "Mesa 360", "numero": 4}', "utf-8")
    assert conferir_post_do_corte(_pasta(episodio / "01-a", "Episódio 4 do Mesa 360.")) == ([], [])
    avisos = conferir_post_do_corte(_pasta(episodio / "02-b", "A ponte. São 7 obras."))[1]
    assert avisos == ["tiktok: o número 7 não está na fala do corte; confira"]
