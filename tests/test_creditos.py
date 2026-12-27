"""O crédito da foto que está no vídeo entra nos três textos do post.md, cabe em cada rede e nunca se repete."""

import dataclasses
import json

import pytest

from esteira import autoria, config, creditos
from esteira.publicar.post import LIMITE_LEGENDA, Textos, conferir_textos, interpretar_post, ler_post
from esteira.textos import avisos_com_a_fala, conferir_post_do_corte, problemas_com_a_fala

ANA = {"autor": "Ana Souza", "licenca": "CC BY 4.0", "pagina": "https://commons.wikimedia.org/wiki/File:Senado_1.jpg", "titulo": "File:Senado 1.jpg"}
BETO = {"autor": "Beto Lima", "licenca": "CC BY-SA 3.0", "pagina": "https://commons.wikimedia.org/wiki/File:Porto.jpg", "titulo": "File:Porto.jpg"}
LINHA_ANA = "Foto: Ana Souza, CC BY 4.0, https://commons.wikimedia.org/wiki/File:Senado_1.jpg"
LINHA_BETO = "Foto: Beto Lima, CC BY-SA 3.0, https://commons.wikimedia.org/wiki/File:Porto.jpg"
MUSICA = "Música: Leve, de Kevin MacLeod, CC BY 4.0"
POST = f"""# Corte 1

## YouTube
Título: Por que o Senado parou?
Descrição:
A votação parou.

{MUSICA}

## Instagram
Parou. #senado

{MUSICA}

## TikTok
Parou tudo.

{MUSICA}

## Publicação sugerida
Terça.
"""


def _foto(credito, arquivo="0002-senado-1.jpg"):
    return {"tipo": "foto", "arquivo": f"imagens-sugeridas/{arquivo}", "credito": credito}


@pytest.fixture
def corte(tmp_path):
    destino = tmp_path / "01-parou"
    (destino / "trabalho").mkdir(parents=True)
    (destino / "post.md").write_text(POST, "utf-8", newline="\n")
    autoria.registrar(destino, "post.md", base=tmp_path)
    return destino


def _por(corte, *imagens):
    return creditos.atualizar(corte, 1, list(imagens), corte.parent)


def _corpos(corte):
    t = ler_post(corte / "post.md")
    return t.youtube_descricao, t.instagram, t.tiktok


def test_foto_cc_by_no_video_poe_o_autor_nos_tres_textos(corte):
    assert _por(corte, _foto(ANA)) == []
    assert all(corpo.endswith(f"{MUSICA}\n\n{LINHA_ANA}") for corpo in _corpos(corte))
    assert "## Publicação sugerida\nTerça." in (corte / "post.md").read_text("utf-8")  # o resto não muda
    assert autoria.e_nosso(corte, "post.md")  # continua sendo texto da esteira
    assert creditos.faltando_credito_das_fotos(corte, [_foto(ANA)], ler_post(corte / "post.md"), ["youtube", "instagram", "tiktok"]) == []
    assert conferir_textos(ler_post(corte / "post.md"), MUSICA, {"youtube", "instagram", "tiktok"}) == []


def test_montar_de_novo_nao_repete_e_trocar_a_foto_troca_o_credito(corte):
    _por(corte, _foto(ANA))
    uma_vez = (corte / "post.md").read_bytes()
    assert _por(corte, _foto(ANA), _foto(ANA, "0009-senado-1.jpg")) == []  # a mesma foto em dois momentos: uma linha
    assert (corte / "post.md").read_bytes() == uma_vez
    _por(corte, _foto(BETO), _foto(ANA))
    assert all(corpo.endswith(f"\n\n{LINHA_BETO}\n{LINHA_ANA}") for corpo in _corpos(corte))
    _por(corte, _foto(BETO))
    assert all(corpo.count("Foto: ") == 1 and corpo.endswith(f"{MUSICA}\n\n{LINHA_BETO}") for corpo in _corpos(corte))
    _por(corte)  # sem foto no vídeo, o texto volta ao que era
    assert (corte / "post.md").read_text("utf-8") == POST


def test_imagem_de_ia_e_cartao_de_noticia_nao_levam_credito(corte):
    _por(corte, {"tipo": "ia", "arquivo": "a.jpg"}, {"tipo": "noticia", "arquivo": "b.jpg"}, _foto(None))
    assert (corte / "post.md").read_text("utf-8") == POST


def test_sem_credito_na_montagem_vale_o_creditos_json(corte):
    (corte / "trabalho" / "creditos.json").write_text(json.dumps({"0002-senado-1.jpg": ANA}), "utf-8")
    _por(corte, _foto(None))
    assert all(LINHA_ANA in corpo for corpo in _corpos(corte))


def test_texto_que_a_pessoa_editou_fica_como_esta_e_ela_e_avisada(corte):
    meu = POST.replace("Parou tudo.", "Meu texto.").replace("\n", "\r\n").encode()
    (corte / "post.md").write_bytes(meu)
    avisos = _por(corte, _foto(ANA))
    assert (corte / "post.md").read_bytes() == meu
    assert avisos == [f"falta o crédito de uma foto (youtube, instagram, tiktok): {LINHA_ANA} (você mudou o texto e deixei como está)"]
    (corte / "post.md").write_text(POST.replace(MUSICA, f"{MUSICA}\nFoto da Ana Souza"), "utf-8")
    assert _por(corte, _foto(ANA)) == []  # ela já pôs, do jeito dela


def test_corte_agendado_nao_muda_o_texto(corte):
    (corte.parent / "postagens.json").write_text(json.dumps({"itens": [{"numero": 1, "estado": "agendado"}]}), "utf-8")
    assert "agendado" in _por(corte, _foto(ANA))[0] and (corte / "post.md").read_text("utf-8") == POST


def _com_instagram(corte, tamanho):
    base = f"{'a' * (tamanho - len(MUSICA) - 2)}\n\n{MUSICA}"
    (corte / "post.md").write_text(POST.replace(f"Parou. #senado\n\n{MUSICA}", base), "utf-8", newline="\n")
    autoria.registrar(corte, "post.md", base=corte.parent)


def test_perto_do_limite_o_link_sai_e_no_limite_so_avisa(corte):
    _com_instagram(corte, LIMITE_LEGENDA - 40)
    assert _por(corte, _foto(ANA)) == []
    _, instagram, tiktok = _corpos(corte)
    assert instagram.endswith("\n\nFoto: Ana Souza, CC BY 4.0") and len(instagram) <= LIMITE_LEGENDA and tiktok.endswith(LINHA_ANA)
    _com_instagram(corte, LIMITE_LEGENDA)
    avisos = _por(corte, _foto(ANA))
    _, instagram, tiktok = _corpos(corte)
    assert len(avisos) == 1 and avisos[0].startswith("instagram: ") and "não coube" in avisos[0]
    assert len(instagram) == LIMITE_LEGENDA and "Ana" not in instagram and tiktok.endswith(LINHA_ANA)


def test_autor_desconhecido_leva_o_link_e_autor_estranho_nao_marca_ninguem(corte):
    _por(corte, _foto({**ANA, "autor": "desconhecido"}))
    assert all("Foto: autor desconhecido, CC BY 4.0, https://" in corpo for corpo in _corpos(corte))
    _por(corte, _foto({**ANA, "autor": "<b>@fulano</b>\n## TikTok #viral"}))
    textos = ler_post(corte / "post.md")
    assert conferir_textos(textos, MUSICA, {"youtube", "instagram", "tiktok"}) == []
    assert "@" not in textos.instagram and "#viral" not in textos.instagram and "fulano" in textos.instagram


def test_no_idioma_do_canal(corte, monkeypatch):
    ingles = dataclasses.replace(config.Config(), transcricao_idioma="en")
    monkeypatch.setattr(config, "atual", lambda: ingles)
    _por(corte, _foto(ANA))
    assert _corpos(corte)[2].endswith(LINHA_ANA.replace("Foto:", "Photo:"))


def test_o_credito_nao_conta_como_fala_nem_como_numero(corte):
    _por(corte, _foto({**ANA, "autor": "Ana “Nita” Souza"}), _foto(BETO))
    campos = dataclasses.asdict(ler_post(corte / "post.md"))
    assert problemas_com_a_fala(campos, "A votação parou", "pt", MUSICA) == []
    assert avisos_com_a_fala(campos, "A votação parou", "pt", MUSICA) == []
    falso = {"instagram": "Foto: ele disse “renuncio”"}  # parece crédito, mas não tem licença
    assert problemas_com_a_fala(falso, "A votação parou", "pt")


def test_o_painel_avisa_quando_o_credito_e_apagado(corte):
    (corte / "trabalho" / "legenda.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nA votação parou.\n", "utf-8")
    registro = {"resultado": "ok", "imagens": [_foto(ANA)]}
    (corte / "trabalho" / "registro.json").write_text(json.dumps(registro), "utf-8")
    sem = interpretar_post(POST)
    avisos = conferir_post_do_corte(corte, MUSICA, sem)[1]
    assert avisos == [f"falta o crédito de uma foto (youtube, instagram, tiktok): {LINHA_ANA}"]
    com = Textos(sem.youtube_titulo, *(f"{t}\n\n{LINHA_ANA}" for t in (sem.youtube_descricao, sem.instagram, sem.tiktok)))
    assert conferir_post_do_corte(corte, MUSICA, com) == ([], [])


def test_sem_post_ou_com_post_estragado(corte):
    (corte / "post.md").write_text("nada aqui", "utf-8")
    assert "não pus o crédito" in _por(corte, _foto(ANA))[0]
    (corte / "post.md").unlink()
    assert _por(corte, _foto(ANA)) == []
