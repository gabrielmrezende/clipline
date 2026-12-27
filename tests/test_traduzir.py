import json

import pytest

from esteira import cli, montar, traduzir
from esteira.modelos import Cue
from esteira.motor import Motor
from esteira.receita import Receita
from tests.auxiliares import preparar_episodio_teste, preparar_teste


def _tela(inicio, fim, texto, vozes=None):
    palavras = texto.split()
    passo = (fim - inicio) / len(palavras)
    return Cue(inicio, fim, [texto.lower().rstrip(".")], palavras=[[inicio + i * passo, inicio + (i + 1) * passo] for i in range(len(palavras))],
               originais=palavras, vozes=vozes and vozes.split())


FALA = [_tela(0, 1, "O juro não"), _tela(1, 2.4, "caiu este ano."), _tela(2.5, 4, "Foram 12 meses,"), _tela(4, 5, "um a um.")]
TEXTOS = ["Interest rates didn't fall this year.", "It was 12 months, one by one."]


def test_a_frase_inteira_vai_para_o_agente_e_nao_a_tela():
    ditas = traduzir.frases(FALA)
    assert [f.texto for f in ditas] == ["O juro não caiu este ano.", "Foram 12 meses, um a um."]
    assert (ditas[0].inicio, ditas[0].fim) == (0, 2.4) and ditas[0].cabem == 48


def test_troca_de_pessoa_e_pausa_longa_separam_as_frases():
    telas = [_tela(0, 1, "eu acho que", "V1 V1 V1"), _tela(1, 2, "discordo de você", "V2 V2 V2"), _tela(4, 5, "por que não", "V2 V2 V2")]
    assert [(f.texto, f.voz) for f in traduzir.frases(telas)] == [("eu acho que", "V1"), ("discordo de você", "V2"), ("por que não", "V2")]


def test_fala_sem_ponto_nenhum_se_divide():
    ditas = traduzir.frases([_tela(i, i + 1, "palavra comprida aqui") for i in range(30)])
    assert len(ditas) > 3 and all(len(f.texto) <= traduzir.FRASE_MAXIMA + 10 for f in ditas)


def test_tela_mudada_a_mao_vale_como_a_pessoa_escreveu():
    tela = Cue(0, 2, ["juros", "não caíram"], palavras=[[0, 1], [1, 2]], originais=["O", "juro"])
    assert traduzir.frases([tela])[0].texto == "juros não caíram"


@pytest.mark.parametrize(("frases", "trecho"), [
    (["uma só"], "são 2 frases"), (["", "It was 12 months."], "frase 1 ficou vazia"), ([1, 2], "lista de textos"),
    (["x" * 80, TEXTOS[1]], "encurte"), ([TEXTOS[0], "It was months, one by one."], "perdeu um número")])
def test_a_resposta_que_nao_serve_volta_com_o_motivo(frases, trecho):
    assert trecho in traduzir.conferir({"frases": frases}, traduzir.frases(FALA), "", "en")[0]


def test_resposta_boa_passa_e_o_gancho_e_cobrado():
    ditas = traduzir.frases(FALA)
    assert traduzir.conferir({"frases": TEXTOS}, ditas, "", "en") == []
    assert "gancho" in traduzir.conferir({"frases": TEXTOS}, ditas, "O juro não caiu", "en")[0]


def test_negacao_que_sumiu_vira_aviso():
    ditas = traduzir.frases(FALA)
    assert traduzir._avisos(TEXTOS, ditas, "pt", "en") == []
    assert "negação" in traduzir._avisos(["Interest rates fell this year.", TEXTOS[1]], ditas, "pt", "en")[0]


def test_as_palavras_novas_ficam_dentro_do_tempo_da_frase():
    ditas = traduzir.frases(FALA)
    palavras = traduzir.palavras_no_tempo(TEXTOS, ditas)
    assert palavras[0].inicio == 0 and palavras[5].fim == pytest.approx(2.4) and palavras[6].inicio == 2.5
    assert all(a.fim <= b.inicio + 1e-6 for a, b in zip(palavras, palavras[1:]))


def test_o_srt_tem_no_maximo_duas_linhas_e_fica_tempo_de_ler():
    longa = "This is a rather long sentence that somebody said without ever stopping to breathe, and it goes on and on"
    telas = traduzir.legenda_de_arquivo([longa, "Yes."], [traduzir.Frase(0, 7, longa), traduzir.Frase(7.1, 7.3, "Sim.")])
    assert all(len(t.linhas) <= 2 and max(map(len, t.linhas)) <= traduzir.LINHA for t in telas)
    assert " ".join(" ".join(t.linhas) for t in telas) == longa + " Yes."
    assert telas[-1].fim - telas[-1].inicio == pytest.approx(traduzir.NA_TELA)


@pytest.mark.parametrize(("escrito", "certo"), [("EN", "en"), ("en-US", "en"), ("pt_BR", "pt")])
def test_codigo_do_idioma(escrito, certo):
    assert traduzir.codigo(escrito) == certo


def test_idioma_que_nao_existe_e_dito():
    with pytest.raises(traduzir.ErroTraducao, match="duas letras"):
        traduzir.codigo("inglês")


@pytest.fixture
def episodio(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "garantir_escrita", lambda p, base_extra=None: p)
    pasta, _ = preparar_episodio_teste(tmp_path, [{"numero": 1, "titulo": "A fala", "inicio": 10.0, "fim": 70.0, "clima": "leve"}])
    assert preparar_teste(pasta)[1].startswith("ok")
    return pasta


def _responder(pasta):
    pedido = next((pasta / "agente").glob("*.pedido.md"))
    dados = json.loads(pedido.read_text("utf-8").split("<dados>")[-1].split("</dados>")[0])
    resposta = {"frases": ["Speech."] * len(dados["frases"]), "gancho": "Speech" if dados["gancho"] else ""}
    pedido.with_name(pedido.name.replace("pedido.md", "resposta.json")).write_text(json.dumps(resposta), "utf-8")


def test_do_pedido_ao_video_sem_mudar_o_corte(episodio, monkeypatch, capsys):
    antes = {a: a.read_bytes() for a in episodio.rglob("montagem.json")}
    comando = ["traduzir", str(episodio), "--para", "en", "--video", "--motor", "sessao"]
    assert cli.principal(comando) == 3
    assert "rode de novo" in capsys.readouterr().out
    _responder(episodio)
    montadas = []
    monkeypatch.setattr(montar, "renderizar_final", lambda receita, *a, **k: montadas.append((receita, a)) or [])
    assert cli.principal(comando) == 0
    receita, argumentos = montadas[0]
    assert {" ".join(c.linhas).split()[0].lower().rstrip(".") for c in receita.legenda} == {"speech"}
    assert argumentos[3].name == "corte.en.mp4"
    legendas = {a.name: a.read_text("utf-8") for a in episodio.rglob("legendas/*.srt")}
    assert set(legendas) == {"en.srt", "pt.srt"} and "Speech." in legendas["en.srt"] and "fala." in legendas["pt.srt"]
    assert antes == {a: a.read_bytes() for a in episodio.rglob("montagem.json")}


def test_o_mesmo_idioma_e_letra_sem_fonte_sao_recusados(episodio, capsys):
    assert cli.principal(["traduzir", str(episodio), "--para", "pt", "--motor", "sessao"]) == 1
    assert "já está em" in capsys.readouterr().err
    assert cli.principal(["traduzir", str(episodio), "--para", "ja", "--video", "--motor", "sessao"]) == 1
    assert "só o .srt" in capsys.readouterr().err


def test_a_legenda_da_receita_ganha_o_gancho_traduzido():
    receita = Receita([(10.0, 15.0)], [], FALA, visual={"gancho_texto": "O juro não caiu"})
    ditas = traduzir.frases(FALA)
    nova = traduzir.receita_traduzida(receita, TEXTOS, ditas, "Rates didn't fall", "en")
    assert nova.visual["gancho_texto"] == "Rates didn't fall" and receita.visual["gancho_texto"] == "O juro não caiu"
    assert nova.legenda[0].inicio == 0 and nova.legenda[-1].fim == pytest.approx(5)


def test_palavra_mal_ouvida_vira_aviso_e_numero_estranho_e_ignorado():
    ditas = traduzir.frases(FALA)
    avisos = traduzir._mal_ouvidas({"duvidas": [2, 9, "x"]}, TEXTOS, ditas)
    assert len(avisos) == 1 and "Foram 12 meses" in avisos[0]
    assert traduzir._mal_ouvidas({"duvidas": "nenhuma"}, TEXTOS, ditas) == traduzir._mal_ouvidas({}, TEXTOS, ditas) == []
