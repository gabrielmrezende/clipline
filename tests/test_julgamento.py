"""O que o julgamento aceita do agente: o lugar exato do corte, a barra do gancho e os textos das redes."""

import dataclasses
import json
from pathlib import Path

import pytest

from esteira import config, julgamento
from esteira.citacoes import achar, fichas
from esteira.modelos import Palavra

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
