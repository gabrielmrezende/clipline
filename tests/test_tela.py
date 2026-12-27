"""O tamanho do vídeo pronto: como se pede, onde fica guardado e o corte antigo, que não tem a chave e é 9:16."""

import dataclasses
import json

import pytest

from esteira import aparencia, cli, config, fazer, mudar_visual, tela
from esteira.config import Config, ErroConfig
from esteira.cortar import pasta_do_corte
from esteira.modelos import Corte
from esteira.pedidos_visuais import juntar
from esteira.receita import Receita, gravar_receita
from esteira.tela import DEITADA, FORMATOS, QUADRADA, RETRATO, VERTICAL

CORTE = Corte(1, "Um", 1.0, 20.0, "leve")


@pytest.fixture
def canal(monkeypatch):
    """Muda o clipline.toml do canal só neste teste."""
    def usar(**campos):
        ajustes = dataclasses.replace(Config(), **campos)
        monkeypatch.setattr(config, "atual", lambda: ajustes)

    usar()
    return usar


@pytest.fixture
def episodio(tmp_path, canal):
    pasta = tmp_path / "Ep 01"
    pasta.mkdir()
    (pasta / "aprovados.json").write_text(json.dumps({"cortes": [CORTE.__dict__]}), "utf-8")
    return pasta


def _opcoes(pasta, **opcoes):
    (pasta / "fazer.json").write_text(json.dumps({"opcoes": opcoes}), "utf-8")


def _trabalho(pasta):
    trabalho = pasta_do_corte(pasta, CORTE) / "trabalho"
    trabalho.mkdir(parents=True, exist_ok=True)
    return trabalho


def _montagem(pasta, visual):
    receita = Receita([(1.0, 20.0)], [], [])
    receita.visual = visual
    gravar_receita(_trabalho(pasta), receita)


# --- o nome -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("escrito, certa", [
    ("9:16", VERTICAL), ("16:9", DEITADA), ("1:1", QUADRADA), ("4:5", RETRATO), ("16x9", DEITADA), ("16X9", DEITADA),
    ("16/9", DEITADA), (" 16 : 9 ", DEITADA),
])
def test_o_nome_vale_de_varios_jeitos(escrito, certa):
    assert tela.por_nome(escrito) is certa


@pytest.mark.parametrize("escrito", ["", " ", None, 169, "3:2", "16-9", "vertical", "1080x1920"])
def test_nome_que_nao_existe_diz_quais_existem(escrito):
    with pytest.raises(ValueError, match="use 9:16, 16:9, 1:1, 4:5"):
        tela.por_nome(escrito)


def test_so_o_de_sempre_nao_deixa_marca_no_corte():
    assert VERTICAL.no_visual == {} and VERTICAL.medidas == {"formato": "9:16", "largura": 1080, "altura": 1920}
    assert DEITADA.no_visual == {"formato": "16:9"} and DEITADA.medidas == {"formato": "16:9", "largura": 1920, "altura": 1080}
    assert [t.nome for t in FORMATOS.values() if t.em_pe] == ["9:16"]
    assert [t.nome for t in FORMATOS.values() if t.deitada] == ["16:9"]


@pytest.mark.parametrize("t", FORMATOS.values(), ids=list(FORMATOS))
def test_cada_tela_cabe_nela_mesma(t):
    largura, altura = (int(n) for n in t.nome.split(":"))
    assert t.largura * altura == t.altura * largura and t.largura % 2 == t.altura % 2 == 0
    for paineis in (t.dupla, t.apoio):
        assert all(p.x >= 0 and p.y >= 0 and p.x + p.largura <= t.largura and p.y + p.altura <= t.altura for p in paineis)
        assert sum(p.largura * p.altura for p in paineis) == t.largura * t.altura  # as duas enchem a tela
    assert t.altura_minima <= t.topo_da_legenda < t.altura_da_legenda < t.fim_da_legenda < t.altura
    assert t.altura_da_fixa <= t.altura_maxima < t.altura
    assert tela.do_tamanho(*t.tamanho) is t and set(tela.DESCRICOES) == set(FORMATOS)
    assert abs(t.reduzida(300)[0] * t.reduzida(300)[1] - 300 * 533) < 1000  # a miniatura tem a área da de sempre


def test_tamanho_que_a_esteira_nao_faz_conta_como_o_de_sempre():
    assert tela.do_tamanho(1280, 720) is VERTICAL


# --- onde fica guardado -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("visual", [None, {}, {"formato": None}, {"formato": ""}, {"estilo": "podcast"}])
def test_corte_sem_a_chave_e_em_pe(visual):
    assert tela.do_visual(visual) is VERTICAL


def test_o_episodio_segue_o_pedido_e_o_antigo_nao_muda_com_o_canal(episodio, canal):
    assert tela.do_episodio(episodio) is VERTICAL
    canal(video_formato="16:9")
    assert tela.do_episodio(episodio) is DEITADA  # ainda não começou: vale o do canal
    _opcoes(episodio, quantos=3)
    assert tela.do_episodio(episodio) is VERTICAL and aparencia.do_episodio(episodio) == {}  # feito antes de haver formato
    _opcoes(episodio, formato="4:5", estilo="podcast")
    assert tela.do_episodio(episodio) is tela.do_episodio(pasta_do_corte(episodio, CORTE)) is RETRATO
    assert aparencia.do_episodio(episodio) == {"estilo": "podcast", "formato": "4:5"}
    (episodio / "fazer.json").write_text("{", "utf-8")
    assert tela.do_episodio(episodio) is VERTICAL


def test_o_que_esta_gravado_com_o_corte_vale_mais_que_o_episodio(episodio):
    destino = pasta_do_corte(episodio, CORTE)
    _opcoes(episodio, formato="16:9")
    assert tela.do_corte(destino) is DEITADA
    (_trabalho(episodio) / "enquadramento.json").write_text(json.dumps({"formato": "1:1", "planos": []}), "utf-8")
    assert tela.do_corte(destino) is QUADRADA
    _montagem(episodio, {"formato": "4:5"})
    assert tela.do_corte(destino) is RETRATO
    _montagem(episodio, {"estilo": "podcast"})
    assert tela.do_corte(destino) is VERTICAL  # montagem.json antigo, num episódio que hoje pede outro formato


@pytest.mark.parametrize("texto", ["{", "[]", '{"visual": []}', '{"visual": {"formato": "3:2"}}', '{"visual": {"formato": 7}}'])
def test_montagem_ilegivel_nao_derruba_quem_so_quer_o_tamanho(episodio, texto):
    (_trabalho(episodio) / "montagem.json").write_text(texto, "utf-8")
    assert tela.do_corte(pasta_do_corte(episodio, CORTE)) is VERTICAL


# --- a linha de comando e o clipline.toml -----------------------------------------------------------------------


@pytest.mark.parametrize("comando", [["fazer", "video.mp4"], ["refazer", "Ep 01", "--numero", "1"]])
def test_formato_na_linha_de_comando(comando, capsys):
    ler = cli.criar_parser().parse_args
    assert ler(comando).formato is None
    assert [ler([*comando, "--formato", f]).formato for f in ("16:9", "16x9", "16/9", "1X1")] == ["16:9", "16:9", "16:9", "1:1"]
    for errado in ("", "3:2", "vertical"):
        with pytest.raises(SystemExit):
            ler([*comando, "--formato", errado])
        assert "use 9:16, 16:9, 1:1, 4:5" in capsys.readouterr().err


def test_formato_no_clipline_toml(tmp_path):
    arquivo = tmp_path / "clipline.toml"

    def ler(texto):
        arquivo.write_text(texto, "utf-8")
        return config.ler(arquivo).video_formato

    assert ler('[canal]\ncor = "#7C3AED"\n') == "9:16"  # o arquivo antigo, sem [video]
    assert ler('[video]\nformato = "16:9"\n') == "16:9"
    for errado in ('""', '"3:2"', '"16x9"', "169"):
        with pytest.raises(ErroConfig, match=r"\[video\] formato|video.*formato"):
            ler(f"[video]\nformato = {errado}\n")


# --- o fazer ----------------------------------------------------------------------------------------------------


def _conferir(pasta, formato=""):
    """As opções que iriam para o fazer.json e o que a pessoa leu."""
    falas = []
    andamento = fazer.Andamento(falas.append, lambda: None)
    fazer._conferir_formato(pasta, fazer.Opcoes(formato=formato), andamento)
    return andamento.dados["opcoes"], falas


def test_o_formato_do_canal_so_entra_no_episodio_que_comeca(episodio, canal):
    assert _conferir(episodio) == ({}, [])
    canal(video_formato="16:9")
    assert _conferir(episodio) == ({"formato": "16:9"}, [])
    _opcoes(episodio)
    assert _conferir(episodio) == ({}, [])  # já tinha começado em pé


def test_formato_pedido_fica_no_episodio(episodio):
    assert _conferir(episodio, "16x9") == ({"formato": "16:9"}, [])
    with pytest.raises(fazer.Parado, match="não existe"):
        _conferir(episodio, "3:2")


@pytest.mark.parametrize("arquivo", ["montagem.json", "enquadramento.json"])
def test_corte_que_ja_tem_tamanho_nao_muda_calado(episodio, arquivo):
    _opcoes(episodio)
    (_trabalho(episodio) / arquivo).write_text("{}", "utf-8")
    opcoes, falas = _conferir(episodio, "16:9")
    assert opcoes == {"formato": "16:9"} and len(falas) == 1 and "--numero 1 --formato 16:9" in falas[0]
    assert _conferir(episodio, "9:16")[1] == []


# --- mudar o de um corte ----------------------------------------------------------------------------------------


def test_formato_novo_esquece_a_altura_da_outra_tela():
    antes = {"altura": 1500, "tamanho": 115}
    assert juntar(antes, {"formato": "16x9"}) == {"tamanho": 115, "formato": "16:9"}
    assert juntar(antes, {"formato": "16:9", "altura": 800}) == {"tamanho": 115, "altura": 800, "formato": "16:9"}
    assert juntar(antes, {"formato": "9:16"}) == antes
    assert juntar({"formato": "16:9", "altura": 800}, {"formato": "9:16"}) == {}


@pytest.mark.parametrize("formato", [None, "", [], 169, "3:2"])
def test_formato_vazio_ou_errado_e_recusado(formato):
    """Vazio não pode virar 9:16: o corte deitado mudaria de tamanho sem ninguém pedir."""
    assert any("visual.formato" in p for p in mudar_visual.problemas({"formato": formato}))


def test_a_altura_da_legenda_segue_o_formato_do_corte(episodio):
    assert mudar_visual.problemas({"altura": 100}) == []  # sem saber o corte, serve num deitado
    assert mudar_visual.problemas({"altura": 100, "formato": "9:16"}) == ["visual.altura vai de 200 a 1700"]
    assert mudar_visual.problemas({"altura": 1800}) == ["visual.altura vai de 200 a 1700"]
    _montagem(episodio, {"formato": "16:9"})
    assert mudar_visual.problemas_no_corte(episodio, 1, {"altura": 100}) == []
    assert mudar_visual.problemas_no_corte(episodio, 1, {"altura": 1240}) == ["visual.altura vai de 40 a 960"]
    _montagem(episodio, {})
    assert mudar_visual.problemas_no_corte(episodio, 1, {"altura": 100}) == ["visual.altura vai de 200 a 1700"]


def test_refazer_recusa_a_altura_da_outra_tela_antes_de_mudar_qualquer_coisa(episodio, monkeypatch, capsys):
    from esteira import ajustes

    pedidos = []
    monkeypatch.setattr(cli, "garantir_escrita", lambda pasta: pasta)
    monkeypatch.setattr(ajustes, "aplicar", lambda pasta, n, pedido, motor, avisar: pedidos.append(pedido.visual) or ajustes.Resultado("pronto", "ok"))
    comando = ["refazer", str(episodio), "--numero", "1", "--legenda-altura", "100"]
    _montagem(episodio, {})
    args = cli.criar_parser().parse_args(comando)
    assert args.funcao(args) == 1 and "de 200 a 1700" in capsys.readouterr().err and pedidos == []
    _montagem(episodio, {"formato": "16:9"})
    assert args.funcao(args) == 0 and pedidos == [{"altura": 100}]


def test_aprender_estilo_so_compara_os_cortes_em_pe(episodio, monkeypatch, capsys):
    from esteira import estilo

    medidos = []
    monkeypatch.setattr(estilo, "aprender", lambda alvo, cortes, quantos: medidos.append(len(cortes)) or (estilo.Estilo("", [], [], ""), "x.md"))
    args = cli.criar_parser().parse_args(["aprender-estilo", "publicados", "--cortes", str(episodio)])
    for visual in ({}, {"formato": "16:9"}):
        _montagem(episodio, visual)
        (pasta_do_corte(episodio, CORTE) / "corte.mp4").write_bytes(b"")
        assert args.funcao(args) == 0
    assert medidos == [1, 0] and "Corte 1 fica fora" in capsys.readouterr().out
