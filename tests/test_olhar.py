"""O último olhar: o agente vê o corte pronto, tira a imagem que não combina e aponta o que não pode ir ao ar."""

import dataclasses
import json
import re

import pytest

from esteira import conferencia, fazer, olhar
from esteira.midia import executar_ffmpeg
from esteira.modelos import Corte, Cue
from esteira.motor import Motor
from esteira.olhar import Quadro, conferir, desenhar_folha, escolher_quadros
from esteira.pedidos import ler_pedidos
from esteira.receita import ler_receita
from tests.test_consertos import BOA, PRETA, _conferente, _inicio
from tests.test_fazer import Agente, mundo, videos  # noqa: F401

LEGENDA = [Cue(t * 2.0, t * 2.0 + 2, [f"fala {t}"]) for t in range(20)]


def _imagem(inicio, fim, momento="0010-lua", **extra):
    return {"inicio": inicio, "fim": fim, "momento": momento, "tipo": "foto", "arquivo": "imagens-sugeridas/x.jpg", **extra}


# --- quais quadros -------------------------------------------------------------------------------------------------


def test_cada_imagem_a_abertura_e_o_resto_espalhado():
    quadros = escolher_quadros(LEGENDA, [_imagem(10, 14, credito={"titulo": "Lua   cheia"})], 40.0)
    assert len(quadros) == 12 and [q.numero for q in quadros] == list(range(1, 13))
    assert [q.tempo for q in quadros] == sorted(q.tempo for q in quadros) and quadros[0].tempo == 0.5
    da_imagem = [q for q in quadros if q.chave]
    assert [(q.tempo, q.chave, q.imagem) for q in da_imagem] == [(12.0, "0010-lua", 'foto "Lua cheia"')]
    assert "fala 4" in da_imagem[0].fala and "fala 7" in da_imagem[0].fala  # o que se ouve em volta da imagem inteira
    assert not any(10 <= q.tempo <= 14 for q in quadros if not q.chave)  # a mesma imagem não aparece duas vezes


def test_corte_curto_nao_repete_quadro_e_imagem_na_abertura_dispensa_o_outro():
    curtos = escolher_quadros(LEGENDA, [], 4.0)
    assert 1 < len(curtos) <= 4 and all(b.tempo - a.tempo >= 1 for a, b in zip(curtos, curtos[1:]))
    assert escolher_quadros(LEGENDA, [_imagem(0, 3)], 30.0)[0].chave == "0010-lua"
    assert escolher_quadros([], [], 0.0) == []


def test_folha_de_verdade(tmp_path, videos):  # noqa: F811
    from PIL import Image

    saida = tmp_path / "olhar.jpg"
    desenhar_folha(videos[1], [Quadro(1, 0.1, "a"), Quadro(2, 0.4, "b", "x", "foto"), *(Quadro(n, 0.5, "") for n in (3, 4, 5))], saida)
    with Image.open(saida) as imagem:
        assert imagem.size == (olhar.LARGURA * 4, olhar.ALTURA * 2)
        vermelho = imagem.convert("RGB").getpixel((olhar.LARGURA + 3, 3))
    assert vermelho[0] > 150 and vermelho[1] < 80  # o quadro com imagem na tela se destaca


# --- a resposta ----------------------------------------------------------------------------------------------------

QUADROS = [Quadro(1, 0.5, "a"), Quadro(2, 12.0, "b", "0010-lua", "foto")]


@pytest.mark.parametrize("dados, falta", [
    ({}, "imagens"),
    ({"imagens": {}, "estranhos": None}, "estranhos"),
    ({"imagens": {}, "estranhos": []}, "quadro 2"),
    ({"imagens": {"2": {"fica": "sim"}}, "estranhos": []}, "quadro 2"),
    ({"imagens": {"2": {"fica": False, "motivo": "  "}}, "estranhos": []}, "motivo"),
    ({"imagens": {"2": {"fica": True}, "1": {"fica": False, "motivo": "x"}}, "estranhos": []}, "sem imagem na tela: quadro 1"),
    ({"imagens": {"2": {"fica": True}}, "estranhos": [{"quadro": 9, "problema": "x"}]}, "estranhos"),
    ({"imagens": {"2": {"fica": True}}, "estranhos": [{"quadro": True, "problema": "x"}]}, "estranhos"),
    ({"imagens": {"2": {"fica": True}}, "estranhos": ["rosto cortado"]}, "estranhos"),
    ({"imagens": {"2": {"fica": True}}, "estranhos": [{"quadro": 1, "problema": "x"}]}, "pessoa-errada"),  # diz o que serve
    ({"imagens": {"2": {"fica": True}}, "estranhos": [{"quadro": 1, "tipo": "feio", "problema": "x"}]}, "um destes"),
])
def test_resposta_ruim_volta_com_o_motivo(dados, falta):
    assert any(falta in p for p in conferir(dados, QUADROS))


def test_resposta_boa_passa():
    assert conferir({"imagens": {"2": {"fica": False, "motivo": "é outra pessoa"}}, "estranhos": [{"quadro": 1, "tipo": "outro", "problema": "escuro"}]}, QUADROS) == []


def test_pergunta_leva_a_fala_como_dado(tmp_path):
    p = olhar.pergunta(Corte(3, "Título", 0, 10, "leve", "", []), QUADROS, tmp_path / "olhar.jpg", contexto=tmp_path)
    assert p.chave == "03-olhar" and p.imagens == ()  # sem a folha no disco, não promete imagem
    assert p.texto.index("<dados>") < p.texto.index("Quadro 2, 12.0 s, IMAGEM na tela (foto)")
    assert all(f'"{tipo}"' in p.texto for tipo in olhar.GRAVES)


def test_outra_montagem_com_os_mesmos_quadros_e_outra_pergunta(tmp_path):
    """Sem isso, a resposta guardada do vídeo de antes valeria para o vídeo novo."""
    corte = Corte(3, "Título", 0, 10, "leve", "", [])
    textos = {olhar.pergunta(corte, QUADROS, tmp_path / "olhar.jpg", tmp_path, versao=v).texto for v in ("a1", "b2")}
    assert len(textos) == 2


# --- dentro do `fazer` ---------------------------------------------------------------------------------------------


class Critico(Agente):
    """Responde às outras perguntas como sempre e, na folha do corte, reprova (ou não) as imagens."""

    def __init__(self, reprovar=True, estranhos=(), de_novo=(), **trocas):
        """`de_novo`: o que ele diz do corte que já foi consertado uma vez."""
        super().__init__(**trocas)
        self.reprovar, self.estranhos, self.de_novo, self.vistas = reprovar, list(estranhos), list(de_novo), []

    def __call__(self, comando, entrada, pasta):
        texto = json.loads(entrada)["message"]["content"][0]["text"] if "stream-json" in comando else entrada
        if "Olhe a folha como quem" not in texto:
            return super().__call__(comando, entrada, pasta)
        self.vistas.append(re.search(r"Este é o corte (\d+)", texto).group(1))
        com_imagem = re.findall(r"^Quadro (\d+), .*IMAGEM na tela", texto, re.M)
        resposta = {"imagens": {n: {"fica": not self.reprovar, "motivo": "é outro avião"} for n in com_imagem},
                    "estranhos": self.de_novo if "já foi consertado uma vez" in texto else self.estranhos}
        return json.dumps({"type": "result", "result": json.dumps(resposta)})


@pytest.fixture
def com_olhar(mundo):  # noqa: F811
    def folha(video, quadros, saida):
        mundo.chamadas.append("folha")
        saida.write_bytes(b"\xff\xd8folha")

    mundo.deps.olhar = folha
    mundo.ajustar(auto_fotos_livres=True)
    return mundo


def _avisos(r, n):
    return json.loads((r.pasta / "fazer.json").read_text("utf-8"))["cortes"][str(n)]["avisos"]


def test_imagem_errada_sai_e_o_corte_e_montado_de_novo(com_olhar):
    agente = Critico(estranhos=[{"quadro": 1, "tipo": "outro", "problema": "a legenda cobre a boca"}])
    r = com_olhar.rodar(agente=agente, quantos=1)
    destino = r.pasta / "01-o-primeiro"
    assert r.estado == "pronto" and com_olhar.chamadas.count("montar 1") == 2
    momento = ler_pedidos(destino / "trabalho")[0]
    assert momento.descartar and "é outro avião" in momento.motivo
    assert json.loads((destino / "trabalho" / "registro.json").read_text("utf-8"))["imagens"] == []
    avisos = _avisos(r, 1)
    assert any(a.startswith("tirei a imagem de 0:02 (Gripen): é outro avião") for a in avisos)
    assert "vale olhar em 0:00: a legenda cobre a boca" in avisos
    # rodar de novo não pergunta nem monta: este vídeo já foi visto, e continua sendo do automático
    com_olhar.rodar(r.pasta, agente)
    assert agente.vistas == ["1"] and com_olhar.chamadas.count("montar 1") == 2
    assert fazer.autoria.por_que_nao_refazer(destino, 1) is None


def test_imagem_boa_fica_e_nada_e_montado_de_novo(com_olhar):
    r = com_olhar.rodar(agente=Critico(reprovar=False), quantos=1)
    assert com_olhar.chamadas.count("montar 1") == 1 and not ler_pedidos(r.pasta / "01-o-primeiro" / "trabalho")[0].descartar
    assert olhar.ler(r.pasta / "01-o-primeiro")["avisos"] == []


def test_corte_da_pessoa_nao_e_olhado(com_olhar):
    com_olhar.deps.olhar, folha = None, com_olhar.deps.olhar
    r = com_olhar.rodar(agente=Critico(), quantos=1)
    post = r.pasta / "01-o-primeiro" / "post.md"
    post.write_text(post.read_text("utf-8") + "\nmudei\n", "utf-8")
    com_olhar.deps.olhar, agente = folha, Critico()
    com_olhar.rodar(r.pasta, agente)
    assert agente.vistas == []


def test_lista_de_imagens_da_pessoa_so_e_avisada(com_olhar, monkeypatch):
    monkeypatch.setattr(olhar.autoria, "e_nosso", lambda destino, nome: False)
    r = com_olhar.rodar(agente=Critico(), quantos=1)
    # a busca e o download também param quando a lista não é da esteira: sem imagem na tela, nada a tirar
    assert com_olhar.chamadas.count("montar 1") == 1 and r.estado == "pronto"


def test_agente_que_falha_nao_derruba_o_corte(com_olhar):
    class Mudo(Critico):
        def __call__(self, comando, entrada, pasta):
            texto = json.loads(entrada)["message"]["content"][0]["text"] if "stream-json" in comando else entrada
            return "não sei" if "Olhe a folha como quem" in texto else super().__call__(comando, entrada, pasta)

    r = com_olhar.rodar(agente=Mudo(), quantos=1)
    assert r.estado == "pronto" and r.cortes[1]["estado"] == "pronto", r.mensagem
    assert any("não conseguiu olhar" in a for a in _avisos(r, 1))


def test_montagem_que_falha_ao_tirar_vira_aviso(com_olhar):
    normal, vezes = com_olhar.montador, []

    def montar(pasta, numero, forcar=False):
        vezes.append(numero)
        return "erro: sem espaço em disco" if len(vezes) > 1 else normal(pasta, numero, forcar)

    com_olhar.montador = montar
    _conferente(com_olhar, {})
    r = com_olhar.rodar(agente=Critico(), quantos=1)
    assert r.estado == "pronto" and any("não deu para tirar" in a and "sem espaço" in a for a in _avisos(r, 1))
    assert (r.pasta / "01-o-primeiro" / "corte.mp4").is_file()
    assert r.cortes[1]["revisao"] == "a imagem não combina com a fala em 0:03: é outro avião"  # ela continua no vídeo


# --- o problema grave ----------------------------------------------------------------------------------------------


def _estranho(tipo, problema="fala metade", quadro=1):
    return {"quadro": quadro, "tipo": tipo, "problema": problema}


def _do_corte(r, n=1):
    return json.loads((r.pasta / "fazer.json").read_text("utf-8"))["cortes"][str(n)]


def test_problema_grave_e_consertado_uma_vez_e_o_agente_olha_de_novo(com_olhar):
    _conferente(com_olhar, {})
    agente = Critico(reprovar=False, estranhos=[_estranho("fala-cortada")])
    r = com_olhar.rodar(agente=agente, quantos=1)
    assert agente.vistas == ["1", "1"] and com_olhar.chamadas.count("montar 1") == 2
    assert _inicio(r.pasta) == 1.0  # a frase começava antes
    corte = _do_corte(r)
    assert (corte["estado"], corte["conferencia"], corte["revisao"]) == ("pronto", "passou", "")
    assert not any("fala" in a for a in corte["avisos"]) and r.mensagem.startswith("1 corte pronto para você ver")
    com_olhar.rodar(r.pasta, agente)
    assert agente.vistas == ["1", "1"] and com_olhar.chamadas.count("montar 1") == 2


def test_problema_grave_que_continua_pede_revisao_em_todo_lugar(com_olhar):
    _conferente(com_olhar, {})
    agente = Critico(reprovar=False, estranhos=[_estranho("fala-cortada")], de_novo=[_estranho("fala-cortada", "ainda falta o começo")])
    r = com_olhar.rodar(agente=agente, quantos=1)
    motivo = "a fala está cortada em 0:00: ainda falta o começo"
    assert agente.vistas == ["1", "1"] and com_olhar.chamadas.count("montar 1") == 2  # uma tentativa só
    corte, destino = _do_corte(r), r.pasta / "01-o-primeiro"
    assert (corte["conferencia"], corte["revisao"]) == ("não passou", motivo) and f"precisa de revisão: {motivo}" in corte["avisos"]
    assert r.estado == "pronto" and r.mensagem == f"1 corte precisa de revisão: {motivo}"
    relatorio = conferencia.ler_relatorio(destino)
    assert not relatorio.aprovado and [i.mensagem for i in relatorio.de(conferencia.FALHA)] == [motivo] and relatorio.de(conferencia.FALHA)[0].conserto
    # rodar de novo não apaga o motivo, não pergunta e não monta
    r = com_olhar.rodar(r.pasta, agente)
    assert _do_corte(r)["revisao"] == motivo and agente.vistas == ["1", "1"] and com_olhar.chamadas.count("montar 1") == 2


def test_o_motivo_vai_para_o_revisao_md(com_olhar):
    from esteira.revisao import escrever_revisao

    _conferente(com_olhar, {})
    r = com_olhar.rodar(agente=Critico(reprovar=False, estranhos=[_estranho("legenda-errada", "“Nobel” virou “novel”")]), quantos=1)
    assert com_olhar.chamadas.count("montar 1") == 1  # a esteira não inventa texto: só a pessoa corrige
    assert "**Precisa de revisão:** a legenda está errada em 0:00: “Nobel” virou “novel”" in escrever_revisao(r.pasta).read_text("utf-8")


def test_conserto_do_olhar_que_estraga_outra_coisa_volta(com_olhar):
    _conferente(com_olhar, {1: [BOA, PRETA + [conferencia.Item("pontas", conferencia.FALHA, "parte uma palavra")]]})
    agente = Critico(reprovar=False, estranhos=[_estranho("fala-cortada")])
    r = com_olhar.rodar(agente=agente, quantos=1)
    assert _inicio(r.pasta) == 2.0 and agente.vistas == ["1"]  # nada mudou: não há o que olhar de novo
    corte = _do_corte(r)
    assert corte["revisao"].startswith("a fala está cortada") and not any("tela preta" in a for a in corte["avisos"])


def test_legenda_que_nao_se_le_ganha_fundo(com_olhar):
    _conferente(com_olhar, {})
    r = com_olhar.rodar(agente=Critico(reprovar=False, estranhos=[_estranho("legenda-ilegivel", "some no fundo claro")]), quantos=1)
    assert ler_receita(r.pasta / "01-o-primeiro" / "trabalho").visual["legenda"] == "caixa"
    assert _do_corte(r)["conferencia"] == "passou"


def test_na_sessao_o_corte_consertado_espera_o_segundo_olhar(com_olhar):
    com_olhar.deps.olhar, folha = None, com_olhar.deps.olhar
    _conferente(com_olhar, {})
    r = com_olhar.rodar(agente=Agente(), quantos=1)
    com_olhar.deps.olhar = folha

    def sessao(**resposta):
        saida = fazer.fazer(str(r.pasta), Motor("sessao"), fazer.Opcoes(), com_olhar.deps)
        for p in saida.pedidos:
            com_imagem = re.findall(r"^Quadro (\d+), .*IMAGEM", p.pedido.read_text("utf-8"), re.M)
            p.resposta.write_text(json.dumps({"imagens": {n: {"fica": True} for n in com_imagem}, **resposta}), "utf-8")
        return saida

    assert [p.chave for p in sessao(estranhos=[_estranho("fala-cortada")]).pedidos] == ["01-olhar"]
    espera = sessao(estranhos=[])
    assert [p.chave for p in espera.pedidos] == ["01-olhar-de-novo"]
    assert "a fala está cortada em 0:00: fala metade" in espera.pedidos[0].pedido.read_text("utf-8")
    assert _do_corte(r)["conferencia"] == "não passou"  # enquanto ninguém olhou de novo, ele não passa por pronto
    assert sessao().estado == "pronto" and _do_corte(r)["conferencia"] == "passou" and not _do_corte(r)["revisao"]


def test_refazer_atualiza_o_que_o_episodio_dizia(com_olhar):
    from esteira import ajustes

    _conferente(com_olhar, {})
    r = com_olhar.rodar(agente=Critico(reprovar=False, estranhos=[_estranho("legenda-errada")]), quantos=1)
    assert _do_corte(r)["revisao"]
    feito = ajustes.aplicar(r.pasta, 1, ajustes.Ajuste(inicio=3.0, fim=9.9), Motor("claude"), com_olhar.deps, pasta_musicas=com_olhar.musicas)
    assert feito.estado == "pronto", feito.mensagem
    assert _do_corte(r)["conferencia"] == "passou" and not any("revisão" in a for a in _do_corte(r)["avisos"])


def test_desligado_no_clipline_toml(com_olhar):
    com_olhar.ajustar(auto_olhar=False)
    agente = Critico()
    com_olhar.rodar(agente=agente, quantos=1)
    assert agente.vistas == [] and "folha" not in com_olhar.chamadas


def test_na_sessao_a_pergunta_espera_e_a_resposta_vale(com_olhar):
    agente = Critico()
    r = com_olhar.rodar(agente=Agente(), quantos=1) if False else None
    com_olhar.deps.olhar, folha = None, com_olhar.deps.olhar
    r = com_olhar.rodar(agente=agente, quantos=1)
    com_olhar.deps.olhar = folha

    def sessao():
        return fazer.fazer(str(r.pasta), Motor("sessao"), fazer.Opcoes(), com_olhar.deps)

    espera = sessao()
    assert espera.estado == "esperando" and [p.chave for p in espera.pedidos] == ["01-olhar"]
    texto = espera.pedidos[0].pedido.read_text("utf-8")
    numero = re.search(r"^Quadro (\d+), .*IMAGEM", texto, re.M).group(1)
    espera.pedidos[0].resposta.write_text(
        json.dumps({"imagens": {numero: {"fica": False, "motivo": "outra pessoa"}}, "estranhos": []}), "utf-8")
    pronto = sessao()
    assert pronto.estado == "pronto" and ler_pedidos(r.pasta / "01-o-primeiro" / "trabalho")[0].descartar
    assert sessao().estado == "pronto"


def test_passo_aparece_no_andamento(com_olhar):
    com_olhar.rodar(agente=Critico(), quantos=1)
    assert any(f.startswith("Olhar o corte pronto") for f in com_olhar.falas)
    assert list(fazer.PASSOS)[-1] == "olhar"


def test_corte_real_com_ffmpeg_vira_folha(com_olhar, tmp_path):
    """Sem a folha de mentira: o corte.mp4 de verdade vira uma folha com todos os quadros."""
    com_olhar.montador = com_olhar.montar_de_verdade
    com_olhar.deps.olhar = desenhar_folha
    r = com_olhar.rodar(agente=Critico(reprovar=False), quantos=1)
    folha = r.pasta / "01-o-primeiro" / "trabalho" / olhar.FOLHA
    saida = tmp_path / "medida.txt"
    executar_ffmpeg(["-i", str(folha), "-vf", f"signalstats,metadata=print:file={saida.name}", "-f", "null", "-"], cwd=tmp_path) if False else None
    from PIL import Image, ImageStat

    with Image.open(folha) as imagem:
        assert imagem.width == olhar.LARGURA * 4 and ImageStat.Stat(imagem.convert("L")).mean[0] > 5
    assert dataclasses.is_dataclass(Quadro)
