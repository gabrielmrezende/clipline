"""Refazer um corte pronto: cada mudança, o pedido em texto livre e o que nunca pode ser tocado."""

import dataclasses
import json

import pytest

from esteira import ajustes, autoria
from esteira.midia import executar_ffmpeg
from esteira.motor import Motor
from esteira.musica import Faixa, credito, gravar_catalogo
from esteira.publicar.post import ler_post
from esteira.receita import gravar_receita, ler_receita
from tests.test_fazer import Agente, mundo, videos  # noqa: F401

CHAVE = "0002-gripen"


@pytest.fixture
def pronto(mundo):  # noqa: F811
    mundo.musicas.mkdir()
    faixas = [("leve/A.mp3", "A", "leve"), ("leve/B.mp3", "B", "leve"), ("tenso/C.mp3", "C", "tenso")]
    for arquivo, _, _ in faixas:
        (mundo.musicas / arquivo).parent.mkdir(exist_ok=True)
        (mundo.musicas / arquivo).write_bytes(b"mp3")
    gravar_catalogo(mundo.musicas, [Faixa(arquivo=a, titulo=t, clima=c, duracao=90, credito=credito(t)) for a, t, c in faixas])
    mundo.ajustar(auto_fotos_livres=True)
    r = mundo.rodar()
    assert r.estado == "pronto", r.mensagem
    mundo.pasta, mundo.destino = r.pasta, r.pasta / "01-o-primeiro"

    def aplicar(ajuste, resposta=None, **opcoes):
        agente = Agente()
        motor = Motor("claude", executar=(lambda *_: json.dumps(resposta)) if resposta else agente)
        return ajustes.aplicar(mundo.pasta, 1, ajuste, motor, mundo.deps, pasta_musicas=mundo.musicas, **opcoes)

    mundo.aplicar = aplicar
    return mundo


def _aprovado(m):
    return json.loads((m.pasta / "aprovados.json").read_text("utf-8"))["cortes"][0]


def test_novo_trecho_cai_na_frase_e_leva_enquadramento_e_imagem(pronto):
    r = pronto.aplicar(ajustes.Ajuste(inicio=3.2, fim=12.4))
    assert r.estado == "pronto", r.mensagem
    assert (_aprovado(pronto)["inicio"], _aprovado(pronto)["fim"]) == (3.0, 12.9) or _aprovado(pronto)["fim"] == 11.9
    planos = json.loads((pronto.destino / "trabalho" / "enquadramento.json").read_text("utf-8"))["planos"]
    assert planos[0]["inicio"] <= 3.0 and planos[-1]["fim"] >= _aprovado(pronto)["fim"]
    assert not any("ficam no centro" in a for a in r.avisos)
    assert autoria.por_que_nao_refazer(pronto.destino, 1) is None  # dá para pedir outra mudança


def test_trecho_que_falha_volta_ao_corte_de_antes(pronto):
    antes = {a: a.read_bytes() for a in (pronto.destino / "trabalho").glob("*.json")}
    aprovados = (pronto.pasta / "aprovados.json").read_bytes()
    pronto.deps.refazer_video = lambda p, n: "erro: sem espaço"
    r = pronto.aplicar(ajustes.Ajuste(inicio=4.0, fim=12.0))
    assert r.estado == "erro" and "sem espaço" in r.mensagem and "voltou" in r.mensagem
    assert (pronto.pasta / "aprovados.json").read_bytes() == aprovados
    assert {a: a.read_bytes() for a in antes} == antes and (pronto.destino / "corte.mp4").is_file()


def test_trecho_impossivel(pronto):
    r = pronto.aplicar(ajustes.Ajuste(inicio=2.0, fim=50.0))
    assert r.estado == "erro" and "não há frase inteira" in r.mensagem


def test_outra_musica_troca_o_credito_do_post(pronto):
    r = pronto.aplicar(ajustes.Ajuste(clima="tenso", volume_db=-22))
    assert r.estado == "pronto", r.mensagem
    musica = ler_receita(pronto.destino / "trabalho").musica
    assert musica.titulo == "C" and musica.volume_db == -22 and _aprovado(pronto)["clima"] == "tenso"
    textos = ler_post(pronto.destino / "post.md")
    assert all(credito("C").rstrip(".") in t for t in (textos.youtube_descricao, textos.instagram, textos.tiktok))


def test_mesmo_clima_escolhe_outra_faixa(pronto):
    antes = ler_receita(pronto.destino / "trabalho").musica.titulo
    assert pronto.aplicar(ajustes.Ajuste(clima="leve")).estado == "pronto"
    assert ler_receita(pronto.destino / "trabalho").musica.titulo != antes


def test_tirar_imagem(pronto):
    r = pronto.aplicar(ajustes.Ajuste(tirar_imagens=(CHAVE,)))
    assert r.estado == "pronto", r.mensagem
    assert json.loads((pronto.destino / "trabalho" / "registro.json").read_text("utf-8"))["imagens"] == []


def test_trocar_foto_busca_escolhe_e_baixa_de_novo(pronto):
    pedidas = pronto.chamadas.count("fotos 1")
    r = pronto.aplicar(ajustes.Ajuste(trocar_fotos={CHAVE: "Brasília"}), {"escolhas": {"1": [1]}})
    assert r.estado == "pronto", r.mensagem
    momento = json.loads((pronto.destino / "trabalho" / "pedidos.json").read_text("utf-8"))["momentos"][0]
    assert momento["busca"] == "Brasília" and momento["escolhas"] == [1] and pronto.chamadas.count("fotos 1") == pedidas + 1


def test_pedir_outra_foto_no_painel_ja_e_o_ok_para_baixar(pronto):
    pronto.ajustar(auto_fotos_livres=False)
    pedidas = pronto.chamadas.count("fotos 1")
    troca = ajustes.Ajuste(trocar_fotos={CHAVE: "Brasília"}), {"escolhas": {"1": [1]}}
    r = pronto.aplicar(*troca)  # pedido pelo agente, sem clique do dono: a foto fica esperando
    assert pronto.chamadas.count("fotos 1") == pedidas and any("o seu ok" in a for a in r.avisos)
    pronto.aplicar(ajustes.Ajuste(trocar_fotos={CHAVE: "Senado"}), troca[1], dono=True)
    assert pronto.chamadas.count("fotos 1") == pedidas + 1
def _so_a_musica_abaixou(pasta, arquivo_antes, credito_antes):
    musica = ler_receita(pasta / "trabalho").musica
    assert (musica.arquivo, musica.credito, musica.volume_db) == (arquivo_antes, credito_antes, -30.0)
    textos = ler_post(pasta / "post.md")
    assert all(credito_antes in t for t in (textos.youtube_descricao, textos.instagram, textos.tiktok))


def test_so_o_volume_nao_mexe_na_faixa_nem_no_credito(pronto):
    """Vale também para a faixa que saiu do catálogo e para o crédito em outro idioma."""
    receita = ler_receita(pronto.destino / "trabalho")
    em_ingles = credito(receita.musica.titulo, "en")
    _passar_para_o_ingles(pronto, receita, em_ingles)
    gravar_catalogo(pronto.musicas, [])
    assert pronto.aplicar(ajustes.Ajuste(volume_db=-30)).estado == "pronto"
    _so_a_musica_abaixou(pronto.destino, receita.musica.arquivo, em_ingles)


def test_conserto_do_volume_fala_o_idioma_do_episodio(pronto):
    """O defeito real: o vídeo em inglês saía com "Música: ..., licença CC BY 4.0" depois do conserto."""
    from esteira.conferencia import ARQUIVO, FALHA, OK, Item
    from tests.test_consertos import _conferente

    receita = ler_receita(pronto.destino / "trabalho")
    em_ingles = credito(receita.musica.titulo, "en")
    _passar_para_o_ingles(pronto, receita, em_ingles)
    (pronto.destino / "trabalho" / ARQUIVO).unlink(missing_ok=True)
    _conferente(pronto, {1: [[Item("palavras", FALHA, "a música cobre a fala", "abaixe", acao="volume")], [Item("som", OK, "bom")]]})
    assert pronto.rodar(pronto.pasta).estado == "pronto"
    musica = ler_receita(pronto.destino / "trabalho").musica
    assert musica.volume_db == receita.musica.volume_db - 4 and musica.credito == em_ingles
    assert "licença" not in (pronto.destino / "post.md").read_text("utf-8")


def _passar_para_o_ingles(m, receita, em_ingles):
    m.ajustar(transcricao_idioma="auto")
    (m.pasta / "transcricao" / "idioma.json").write_text(json.dumps({"idioma": "en", "certeza": 0.99}), "utf-8")
    post = m.destino / "post.md"
    post.write_text(post.read_text("utf-8").replace(receita.musica.credito, em_ingles), "utf-8")
    gravar_receita(m.destino / "trabalho", dataclasses.replace(receita, musica=dataclasses.replace(receita.musica, credito=em_ingles)))
    autoria.registrar(m.destino, *autoria.VIGIADOS, "corte.mp4", base=m.pasta)


def test_credito_da_foto_acompanha_o_video_nos_tres_textos(pronto):
    """Com a montagem de verdade: trocar a foto, a música e o texto não perde nem repete o crédito."""
    pronto.montador = pronto.montar_de_verdade
    for faixa in pronto.musicas.glob("*/*.mp3"):  # as do `pronto` são de mentira, e o ffmpeg precisa abrir
        executar_ffmpeg(["-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=5", str(faixa)])

    def creditos():
        t = ler_post(pronto.destino / "post.md")
        return [[l for l in corpo.splitlines() if l.startswith("Foto: ")] for corpo in (t.youtube_descricao, t.instagram, t.tiktok)]

    r = pronto.aplicar(ajustes.Ajuste(trocar_fotos={CHAVE: "Brasília"}), {"escolhas": {"1": [1]}})
    assert r.estado == "pronto", r.mensagem
    primeiro = creditos()
    foto = json.loads((pronto.destino / "trabalho" / "registro.json").read_text("utf-8"))["imagens"][0]["credito"]
    assert primeiro == [[f"Foto: {foto['autor']}, {foto['licenca']}, {foto['pagina']}"]] * 3
    for ajuste in (ajustes.Ajuste(clima="tenso"), ajustes.Ajuste(textos={"tiktok": "Texto novo."})):
        r = pronto.aplicar(ajuste)
        assert r.estado == "pronto" and not any("crédito" in a for a in r.avisos), r
        assert creditos() == primeiro
    assert ler_post(pronto.destino / "post.md").tiktok.startswith("Texto novo.")
    assert pronto.aplicar(ajustes.Ajuste(sem_imagens=True)).estado == "pronto" and creditos() == [[], [], []]


def test_video_refeito_ganha_quadros_novos_para_a_capa(pronto):
    pedidas = []
    pronto.deps.capas = lambda destino: pedidas.append(destino.name)
    assert pronto.aplicar(ajustes.Ajuste(textos={"tiktok": "Texto novo."})).estado == "pronto" and pedidas == []
    assert pronto.aplicar(ajustes.Ajuste(sem_imagens=True)).estado == "pronto" and pedidas == ["01-o-primeiro"]


def test_textos_sem_montar_de_novo(pronto):
    montagens = len([c for c in pronto.chamadas if c.startswith("montar")])
    r = pronto.aplicar(ajustes.Ajuste(textos={"youtube_titulo": "Outro título?", "tiktok": "Texto novo."}))
    assert r.estado == "pronto", r.mensagem
    textos = ler_post(pronto.destino / "post.md")
    assert textos.youtube_titulo == "Outro título?" and textos.tiktok.startswith("Texto novo.")
    assert credito("A")[:20] in textos.tiktok or credito("B")[:20] in textos.tiktok
    assert len([c for c in pronto.chamadas if c.startswith("montar")]) == montagens


def test_pedido_em_texto_livre(pronto):
    r = pronto.aplicar("tira a foto do avião e muda o título", {"tirar_imagens": [CHAVE], "textos": {"youtube_titulo": "Novo?"}})
    assert r.estado == "pronto", r.mensagem
    assert ler_post(pronto.destino / "post.md").youtube_titulo == "Novo?"
    pedido = (pronto.pasta / "agente" / "01-refazer.pedido.md").read_text("utf-8")
    assert "tira a foto do avião" in pedido and CHAVE in pedido and "[" in pedido


def test_pedido_que_nao_da_explica(pronto):
    r = pronto.aplicar("troca a voz dele", {"nao_da": "Trocar a voz não é permitido."})
    assert r.estado == "erro" and r.mensagem == "Trocar a voz não é permitido."


@pytest.mark.parametrize("dados, trecho", [
    ({"clima": "eufórico"}, "clima"), ({"volume_db": 0}, "volume_db"), ({"inicio": "2"}, "número"),
    ({"tirar_imagens": ["9999-x"]}, "desconhecida"), ({"trocar_fotos": {CHAVE: " "}}, "busca"),
    ({"textos": {"legenda": "x"}}, "textos"), ({"tirar_imagens": "x"}, "lista"),
])
def test_ajuste_mal_formado(dados, trecho):
    with pytest.raises(ajustes.ErroAjuste, match=trecho):
        ajustes.ler_ajuste(dados, {CHAVE})


def test_nao_toca_no_que_a_pessoa_mudou_a_nao_ser_que_ela_peca(pronto):
    (pronto.destino / "post.md").write_text(
        (pronto.destino / "post.md").read_text("utf-8").replace("Um título?", "Meu título"), "utf-8")
    r = pronto.aplicar(ajustes.Ajuste(tirar_imagens=(CHAVE,)))
    assert r.estado == "erro" and "foi mudado depois de pronto (post.md)" in r.mensagem
    r = pronto.aplicar(ajustes.Ajuste(tirar_imagens=(CHAVE,)), dono=True)
    assert r.estado == "pronto", r.mensagem
    assert ler_post(pronto.destino / "post.md").youtube_titulo == "Meu título"
    assert "post.md" in autoria.por_que_nao_refazer(pronto.destino, 1)  # o clique não transforma o texto dela em nosso


def test_pela_linha_de_comando(pronto, monkeypatch, capsys):
    from esteira import cli

    monkeypatch.setattr(cli, "garantir_escrita", lambda p, base_extra=None: p)
    monkeypatch.setattr(ajustes, "Dependencias", lambda: pronto.deps)
    assert cli.principal(["refazer", str(pronto.pasta), "--numero", "1", "--tirar-imagem", CHAVE]) == 0
    assert "Corte 1 refeito" in capsys.readouterr().out
    assert cli.principal(["refazer", str(pronto.pasta), "--numero", "1", "--tirar-imagem", "9999-nada"]) == 1
    assert "desconhecida" in capsys.readouterr().err
    assert cli.principal(["refazer", str(pronto.pasta), "--numero", "7", "--sem-imagens"]) == 1
