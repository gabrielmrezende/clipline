"""O que o julgamento aceita do agente: o lugar exato do corte, a barra do gancho e os textos das redes."""

import dataclasses
import json
from pathlib import Path

import pytest

from esteira import config, julgamento
from esteira.citacoes import achar, fichas
from esteira.modelos import Palavra
from esteira.pedidos import Momento

NASA = json.loads((Path(__file__).parent / "dados_fala_nasa.json").read_text("utf-8"))
NOTAS = {"gancho": 8, "autonomia": 8, "clareza": 8, "contexto": 9, "interesse": 8}


def _palavras(nome):
    return [Palavra(*p) for p in NASA[nome]]


def _fala(texto, inicio=0.0, passo=0.5, pausa=0.0):
    """Palavras de meio segundo; `pausa` separa as frases."""
    palavras, t = [], inicio
    for p in texto.split():
        palavras.append(Palavra(p, round(t, 3), round(t + passo, 3)))
        t += passo + (pausa if p[-1] in ".?!" else 0.0)
    return palavras


def _corte(inicio, fim, abertura="", encerramento="", **extra):
    return {"titulo": "Um título", "inicio": inicio, "fim": fim, "clima": "leve", "instagram": True, "notas": dict(NOTAS),
            "abertura": abertura, "encerramento": encerramento, "gancho": "", **extra}


@pytest.fixture
def ingles(monkeypatch):
    ajustes = dataclasses.replace(config.Config(), transcricao_idioma="en")
    monkeypatch.setattr(config, "atual", lambda: ajustes)


# --- o lugar do corte: pelas frases copiadas, não só pelo segundo -----------------------------------------------


def test_o_corte_comeca_na_abertura_escrita_e_nao_na_sobra_da_frase_de_antes(ingles):
    """Caso real: pediram 1374 s e o corte abria com "I would go to the party and all of that", espremido em 0,6 s."""
    palavras = _palavras("ligacao da NASA")
    pedido = _corte(1374.0, 1455.0, "And I was so nervous that I would get the call during that one time in the day where I really",
                    "I can't imagine anyone saying no at that point.")
    assert julgamento.localizar(palavras, pedido, 60, 120) == ((1374.68, 1455.74), [])
    assert julgamento.encaixar(palavras, 1374.0, 1455.0, 60, 120)[0] == 1373.88  # o que o tempo sozinho escolhe


def test_o_corte_nao_abre_num_right_solto(ingles):
    """Caso real: "Right." colado na frase que era o gancho."""
    palavras = _palavras("bons humanos")
    fim = "So a lot of the intangible skills and competencies are equally important."
    exato = _corte(1248.0, 1323.0, "We're looking for good humans is kind of the phrase I've been using.", fim)
    assert julgamento.localizar(palavras, exato, 60, 120) == ((1248.34, 1322.2), [])
    com_muleta = _corte(1248.0, 1323.0, "Right. We're looking for good humans", fim)
    assert julgamento.localizar(palavras, com_muleta, 60, 120)[0][0] == 1248.34
    assert julgamento.encaixar(palavras, 1248.0, 1323.0, 60, 120)[0] == 1248.34  # sem a frase, a muleta também sai


@pytest.mark.parametrize("abertura", [
    "and i was so nervous — that i would GET the call…", "And I was so nervous, I would get the call during that one time",
    "I was so nervous that I would get the call",
])
def test_a_abertura_vale_mesmo_cortada_ou_um_pouco_diferente(ingles, abertura):
    pedido = _corte(1370.0, 1455.0, abertura, "I can't imagine anyone saying no at that point")
    assert julgamento.localizar(_palavras("ligacao da NASA"), pedido, 60, 120) == ((1374.68, 1455.74), [])


def test_sem_achar_a_frase_vale_o_tempo_com_aviso(ingles):
    pedido = _corte(1374.0, 1455.0, "Let me tell you about the best day of my life", "")
    trecho, avisos = julgamento.localizar(_palavras("ligacao da NASA"), pedido, 60, 120)
    assert trecho == (1373.88, 1455.74)
    assert "não achei na fala a abertura" in avisos[0] and "não achei na fala o encerramento" in avisos[1]


def test_quando_as_duas_frases_nao_cabem_a_abertura_fica_e_o_fim_muda():
    palavras = _fala("Um dois três. Eu votei a favor disso. Foi de madrugada mesmo. E me arrependi muito depois. Fim da história toda.")
    pedido = _corte(1.5, 13.0, "Eu votei a favor disso.", "Fim da história toda.")
    trecho, avisos = julgamento.localizar(palavras, pedido, 3, 6)
    assert trecho[0] == 1.5 and trecho[1] == 6.0
    assert avisos == ["com o encerramento escrito, o corte não cabia em 3 a 6 s: o fim mudou"]


def test_o_corte_nao_termina_numa_muleta():
    palavras = _fala("Começo da ideia inteira. A obra não saiu do papel. É. Outra coisa agora.")
    pedido = _corte(0.0, 5.0, "Começo da ideia inteira.", "A obra não saiu do papel. É.")
    assert julgamento.localizar(palavras, pedido, 3, 10)[0] == (0.0, 5.0)
    assert julgamento.encaixar(palavras, 0.0, 5.5, 3, 10) == (0.0, 5.0)


def test_sim_e_nao_sao_resposta_e_nao_muleta():
    palavras = _fala("Você faria tudo de novo hoje? Não. Outra coisa agora.")
    assert julgamento.encaixar(palavras, 0.0, 3.5, 3, 10) == (0.0, 3.5)


def test_frase_repetida_fica_com_a_mais_perto_e_frase_curta_repetida_nao_decide():
    palavras = _fala("Foi um erro grande demais. Mudou o assunto. Foi um erro grande demais. Por quê? Nada. Por quê?")
    assert achar(palavras, "Foi um erro grande demais.", 4.0, 30) == 8
    assert achar(palavras, "Por quê?", 4.0, 30) is None and achar(palavras, "Nada.", 4.0, 30) == 15
    assert achar(palavras, "Foi um erro grande demais.", 6.0, 30, do_fim=True) == 12


def test_a_regua_da_comparacao():
    assert fichas("Não, 40%! D’água, don't") == ["nao", "40", "%", "dagua", "dont"]
    assert fichas("R$ 1.500") != fichas("US$ 1.500")


def test_o_aviso_chega_a_pessoa(ingles):
    dados = {"cortes": [_corte(1374.0, 1455.0, "Isto ninguém disse aqui", "I can't imagine anyone saying no at that point.")]}
    escolhidos, problemas = julgamento.montar_cortes(dados, _palavras("ligacao da NASA"), 60, 120)
    assert problemas == [] and escolhidos.avisos[0].startswith("corte 1 (Um título): não achei na fala a abertura")
    assert "Conferir: não achei na fala a abertura" in julgamento.texto_dos_candidatos(escolhidos)


def test_a_pergunta_diz_que_as_frases_sao_copiadas(tmp_path):
    (tmp_path / "transcricao").mkdir()
    (tmp_path / "transcricao" / "texto.md").write_text("[00:00:01] fala.", "utf-8")
    (tmp_path / "episodio.json").write_text("{}", "utf-8")
    texto = julgamento.pergunta_cortes(tmp_path, 60, 120, contexto=tmp_path).texto
    assert 'Copie "abertura" e "encerramento" da transcrição palavra por palavra' in texto


# --- a barra do gancho ------------------------------------------------------------------------------------------


FRASES = _fala("Cada frase tem cinco palavras. " * 12)  # uma frase a cada 2,5 s


def _com_gancho(nota, posicao, **extra):
    """Um corte de quatro frases (10 s) com essa nota de gancho, sem encostar nos outros."""
    return _corte(posicao * 10.0, posicao * 10.0 + 10, titulo=f"corte {posicao}", notas={**NOTAS, "gancho": nota}, **extra)


def _montar(cortes, quantos=None):
    escolhidos, problemas = julgamento.montar_cortes({"cortes": cortes}, FRASES, 5, 12, quantos)
    assert problemas == []
    return escolhidos


def test_gancho_fraco_nao_entra_quando_ha_coisa_melhor():
    escolhidos = _montar([_com_gancho(8, 0), _com_gancho(5, 1)])
    assert [c["titulo"] for c in escolhidos.cortes] == ["corte 0"]
    assert escolhidos.descartados[0]["motivo"] == "gancho 5: o começo não segura quem assiste (o mínimo é 6)"


def test_com_numero_pedido_o_fraco_completa_a_conta_depois_dos_bons_e_vai_marcado():
    escolhidos = _montar([_com_gancho(3, 0), _com_gancho(5, 1), _com_gancho(7, 2)], quantos=2)
    assert [c["titulo"] for c in escolhidos.cortes] == ["corte 2", "corte 1"]
    assert [d["titulo"] for d in escolhidos.descartados] == ["corte 0"]
    marcas = [a for a in escolhidos.avisos if "começo fraco" in a]
    assert marcas == ["corte 2 (corte 1): começo fraco (gancho 5, e o mínimo é 6): entrou para chegar aos 2 pedidos"]
    assert "Conferir: começo fraco" in julgamento.texto_dos_candidatos(escolhidos)


def test_episodio_so_com_ganchos_fracos_nao_sai_vazio():
    escolhidos = _montar([_com_gancho(2, 0), _com_gancho(5, 1), _com_gancho(4, 2)])
    assert [c["titulo"] for c in escolhidos.cortes] == ["corte 1"]
    assert any("não teve nenhum melhor" in a for a in escolhidos.avisos)


def test_o_fraco_nao_toma_a_vaga_de_um_bom_que_se_repete():
    """Dois bons no mesmo trecho: um sai, e a vaga não passa para o fraco."""
    escolhidos = _montar([_com_gancho(8, 0), _com_gancho(8, 0), _com_gancho(4, 1)])
    assert len(escolhidos.cortes) == 1 and len(escolhidos.descartados) == 2


# --- o texto de gancho ------------------------------------------------------------------------------------------


def test_o_gancho_vai_para_o_aprovados(ingles):
    pedido = _corte(1374.0, 1455.0, "And I was so nervous that I would get the call", "I can't imagine anyone saying no at that point.",
                    gancho="NASA called. She missed it by 4 minutes.")
    escolhidos, _ = julgamento.montar_cortes({"cortes": [pedido]}, _palavras("ligacao da NASA"), 60, 120)
    assert escolhidos.cortes[0]["gancho"] == "NASA called. She missed it by 4 minutes." and escolhidos.avisos == []


@pytest.mark.parametrize("gancho, motivo", [
    ("“Eu nunca disse isso aqui”", "não está na fala"), ("palavra " * 9, "passou de 60 caracteres"),
    ("Você não vai acreditar", "promete o que o corte não diz"),
])
def test_gancho_que_nao_vale_fica_de_fora_e_o_corte_entra(gancho, motivo):
    escolhidos = _montar([_com_gancho(8, 0, gancho=gancho)])
    assert "gancho" not in escolhidos.cortes[0] and any(motivo in a for a in escolhidos.avisos)


def test_titulo_com_citacao_inventada_perde_as_aspas():
    corte = {**_com_gancho(8, 0), "titulo": "Ela disse “nunca mais”?"}
    escolhidos = _montar([corte])
    assert escolhidos.cortes[0]["titulo"] == "Ela disse nunca mais?" and any("as aspas saíram" in a for a in escolhidos.avisos)
    corte["titulo"] = "O que são “cinco palavras”?"
    assert _montar([corte]).cortes[0]["titulo"] == "O que são “cinco palavras”?"


# --- o pedido ---------------------------------------------------------------------------------------------------


def _episodio(pasta, palavras):
    (pasta / "transcricao").mkdir(parents=True)
    (pasta / "episodio.json").write_text('{"titulo": "Ep", "duracao": 600}', "utf-8")
    dados = [{"texto": p.texto, "inicio": p.inicio, "fim": p.fim} for p in palavras]
    (pasta / "transcricao" / "palavras.json").write_text(json.dumps(dados), "utf-8")
    (pasta / "transcricao" / "texto.md").write_text(" ".join(p.texto for p in palavras), "utf-8")
    return pasta


def test_o_pedido_dos_cortes_nao_se_contradiz(tmp_path):
    contexto = tmp_path / "Contexto"
    contexto.mkdir()
    exemplo = Path(julgamento.caminhos.AUTOMACAO) / "Contexto.exemplo" / "LEIA.md"
    (contexto / "LEIA.md").write_text(exemplo.read_text("utf-8"), "utf-8")
    (contexto / "canal.md").write_text("Regra do canal.", "utf-8")
    texto = julgamento.pergunta_cortes(_episodio(tmp_path / "ep", _fala("Uma frase. " * 60)), 30, 120, 2, contexto).texto
    assert "Escolha 2 cortes" in texto and "de 30 a 120 segundos" in texto and "Regra do canal." in texto
    for de_quem_trabalha_a_mao in ("8 a 10 cortes", "esteira trecho", "esteira validar", "aprovados.json", "Contexto de exemplo"):
        assert de_quem_trabalha_a_mao not in texto
    assert "| Autonomia |" in texto and "# Ganchos" in texto and "Começos aceitos" not in texto


def test_fala_sem_pontuacao_leva_a_lista_do_que_e_aceito(tmp_path):
    palavras = _fala("palavra " * 200) + _fala("palavra " * 200, inicio=110.0) + _fala("palavra " * 200, inicio=220.0)
    texto = julgamento.pergunta_cortes(_episodio(tmp_path / "ep", palavras), 30, 120, 2, tmp_path).texto
    assert "Começos aceitos: 0, 110, 220." in texto and "Finais aceitos: 100, 210, 320." in texto


def test_a_recusa_diz_onde_o_corte_pode_comecar_e_terminar():
    palavras = _fala("palavra " * 200) + _fala("palavra " * 200, inicio=110.0)
    problemas = julgamento.conferir_cortes({"cortes": [_corte(80.0, 170.0)]}, palavras, 30, 120)
    assert "começos aceitos: 110; finais aceitos: 210" in problemas[0]


@pytest.mark.parametrize("busca, ia, tem, nao_tem", [
    ("simples", False, "| Fala | O que fazer |", "Regras da IA"), ("simples", True, "Regras da IA", "Baixar as fotos"),
    ("conferida", False, "Lista vazia é resposta boa", "| Fala | O que fazer |"), ("conferida", True, "Regras da IA", "| Fala |"),
])
def test_o_pedido_do_corte_so_leva_o_que_serve(tmp_path, monkeypatch, busca, ia, tem, nao_tem):
    ajustes = dataclasses.replace(config.Config(), imagens_busca=busca)
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    dados = julgamento.DadosDoCorte(1, "T", "1\n00:00:00,000 --> 00:00:02,000\noi\n", 40.0, None, [], aceita_ia=ia)
    texto = julgamento.pergunta_corte(dados, tmp_path).texto
    assert tem in texto and "# Como escrever os textos das redes" in texto
    assert nao_tem not in texto and "esteira refazer" not in texto and "pedidos.json" not in texto


@pytest.mark.parametrize("busca, campo", [("simples", "escolhas"), ("conferida", "fotos")])
def test_cada_momento_e_um_item_da_pergunta_das_fotos(tmp_path, monkeypatch, busca, campo):
    ajustes = dataclasses.replace(config.Config(), imagens_busca=busca)
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    momentos = [Momento(10.0 * i, 10.0 * i + 3, "f", "foto", nome, busca="b", o_que=nome,
                        candidatas=[{"titulo": nome, "descricao": "um\n\ndois"}]) for i, nome in enumerate(("Praça", "Rio"), 1)]
    folhas = {i: tmp_path / f"01-{i}.jpg" for i in (1, 2)}
    pergunta = julgamento.pergunta_fotos(1, "T", momentos, folhas, tmp_path)
    assert pergunta.campo == campo and list(pergunta.itens) == ["1", "2"]
    assert all(item in pergunta.texto for item in pergunta.itens.values()) and "Rio" in pergunta.itens["2"]
