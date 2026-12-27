"""Refazer a aparência de um corte pronto: o que fica no montagem.json, a legenda no estilo novo e a volta quando falha."""

import json

import pytest

from esteira import ajustes, autoria, cli, mudar_visual
from esteira.receita import gravar_receita, ler_receita
from tests.test_ajustes import pronto  # noqa: F401
from tests.test_fazer import mundo, videos  # noqa: F401


def _receita(m):
    return ler_receita(m.destino / "trabalho")


def test_legenda_maior_sem_perguntar_ao_agente(pronto):  # noqa: F811
    antes = _receita(pronto)
    r = pronto.aplicar("legenda maior e mais para cima", {"nao_da": "o agente não devia ter sido chamado"})
    assert r.estado == "pronto", r.mensagem
    depois = _receita(pronto)
    assert depois.visual == {"tamanho": 115, "altura": 1410}
    assert depois.legenda == antes.legenda and depois.musica == antes.musica
    assert autoria.por_que_nao_refazer(pronto.destino, 1) is None
    assert pronto.aplicar("bigger captions").estado == "pronto" and _receita(pronto).visual["tamanho"] == 130


def test_estilo_novo_escreve_a_legenda_com_a_caixa_da_fala_e_volta(pronto):  # noqa: F811
    antes = _receita(pronto).legenda
    assert pronto.aplicar("muda o estilo para sóbrio").estado == "pronto"
    novas = _receita(pronto)
    assert novas.visual == {"estilo": "sobrio"}
    assert not any(c.linhas[-1].endswith(".") for c in antes) and any(c.linhas[-1].endswith(".") for c in novas.legenda)
    assert "." in (pronto.destino / "trabalho" / "legenda.srt").read_text("utf-8").split("-->")[-1]
    assert pronto.aplicar("estilo clássico").estado == "pronto"
    assert [c.linhas for c in _receita(pronto).legenda] == [c.linhas for c in antes]


def test_a_correcao_da_pessoa_continua_no_estilo_novo(pronto):  # noqa: F811
    receita = _receita(pronto)
    palavras = " ".join(receita.legenda[0].linhas).split()
    receita.legenda[0].linhas = [" ".join(["Gripen", *palavras[1:]])]
    gravar_receita(pronto.destino / "trabalho", receita)
    r = pronto.aplicar(ajustes.Ajuste(visual={"estilo": "impacto"}), dono=True)
    assert r.estado == "pronto", r.mensagem
    assert "Gripen" in " ".join(linha for c in _receita(pronto).legenda for linha in c.linhas)


def test_montagem_que_falha_volta_a_aparencia_de_antes(pronto):  # noqa: F811
    arquivos = [pronto.destino / "trabalho" / n for n in ("montagem.json", "legenda.srt")]
    antes = [a.read_bytes() for a in arquivos]
    pronto.deps.remontar = lambda p, n: "erro: sem espaço"
    r = pronto.aplicar("estilo impacto")
    assert r.estado == "erro" and "sem espaço" in r.mensagem
    assert [a.read_bytes() for a in arquivos] == antes


def test_o_visual_sobrevive_a_outro_trecho_e_a_outra_musica(pronto):  # noqa: F811
    assert pronto.aplicar("estilo impacto, sem gancho").estado == "pronto"
    assert pronto.aplicar(ajustes.Ajuste(inicio=3.2, fim=12.4)).estado == "pronto"
    assert pronto.aplicar(ajustes.Ajuste(clima="tenso")).estado == "pronto"
    assert _receita(pronto).visual == {"estilo": "impacto", "gancho": False}


def test_pedir_o_que_ja_esta(pronto):  # noqa: F811
    assert pronto.aplicar(ajustes.Ajuste(visual={"gancho": False})).mensagem == "o corte já está assim"


def test_o_agente_ve_a_aparencia_e_pode_escrever_o_gancho(pronto):  # noqa: F811
    r = pronto.aplicar("põe na tela uma frase que chame mais atenção", {"visual": {"gancho": True, "gancho_texto": "O caça que ninguém viu"}})
    assert r.estado == "pronto", r.mensagem
    assert _receita(pronto).visual["gancho_texto"] == "O caça que ninguém viu"
    pedido = (pronto.pasta / "agente" / "01-refazer.pedido.md").read_text("utf-8")
    assert "Aparência: estilo classico" in pedido and "Gancho escrito na tela: desligado" in pedido and '"visual"' in pedido


@pytest.mark.parametrize("visual, trecho", [
    ({"estilo": "neon"}, "estilo"), ({"tamanho": 300}, "tamanho"), ({"altura": "alta"}, "altura"), ({"gancho_texto": "x" * 61}, "60"),
    ({"gancho_texto": " "}, "60"), ({"cor": "azul"}, "cor"), ("impacto", "objeto"),
])
def test_visual_mal_formado(visual, trecho):
    with pytest.raises(ajustes.ErroAjuste, match=trecho):
        ajustes.ler_ajuste({"visual": visual}, set())


def test_pela_linha_de_comando(pronto, monkeypatch, capsys):  # noqa: F811
    pedidos = []
    monkeypatch.setattr(ajustes, "aplicar", lambda pasta, n, ajuste, motor, avisar=None: pedidos.append((ajuste, motor)) or
                        ajustes.Resultado("pronto", "ok"))
    monkeypatch.setattr(cli, "garantir_escrita", lambda p, **k: p)
    base = ["refazer", str(pronto.pasta), "--numero", "1"]
    assert cli.principal([*base, "--estilo", "podcast", "--legenda-tamanho", "110", "--gancho", "Olha isso"]) == 0
    assert pedidos[-1][0].visual == {"estilo": "podcast", "tamanho": 110, "gancho": True, "gancho_texto": "Olha isso"}
    assert cli.principal([*base, "--sem-gancho"]) == 0 and pedidos[-1][0].visual == {"gancho": False}
    assert cli.principal([*base, "no hook"]) == 0 and pedidos[-1][0].visual == {"gancho": False} and pedidos[-1][1].nome == "sessao"
    assert cli.principal([*base, "--legenda-tamanho", "500"]) == 1 and "tamanho" in capsys.readouterr().err


def test_a_receita_guardada_e_lida_pelo_visual_do_corte(pronto):  # noqa: F811
    dados = json.loads((pronto.destino / "trabalho" / "montagem.json").read_text("utf-8"))
    assert "visual" not in dados
    assert mudar_visual.visual_do_corte(pronto.pasta, 1).estilo == "classico"
