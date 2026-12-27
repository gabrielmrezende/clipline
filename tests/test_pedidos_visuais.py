"""Os pedidos de aparência entendidos sem o agente, em português e inglês, e os que precisam ir para ele."""

import pytest

from esteira import pedidos_visuais
from esteira.aparencia import ESTILOS, Visual

VISUAL = Visual(legenda="caixa", altura=1240, tamanho=100, gancho=True, estilo="podcast")


@pytest.mark.parametrize("pedido, esperado", [
    ("legenda maior", {"tamanho": 115}), ("Deixa a legenda um pouco maior, por favor.", {"tamanho": 108}),
    ("aumenta a legenda", {"tamanho": 115}), ("legenda muito menor", {"tamanho": 73}), ("letra maior", {"tamanho": 115}),
    ("bigger captions", {"tamanho": 115}), ("Make the subtitles a bit smaller", {"tamanho": 92}),
    ("legenda mais para cima", {"altura": 1120}), ("sobe um pouco a legenda", {"altura": 1180}),
    ("põe a legenda mais pra baixo", {"altura": 1360}), ("move the captions up", {"altura": 1120}), ("captions lower", {"altura": 1360}),
    ("sem gancho", {"gancho": False}), ("tira o gancho", {"gancho": False}), ("sem o título na tela", {"gancho": False}),
    ("remove the hook", {"gancho": False}), ("no hook", {"gancho": False}), ("com gancho", {"gancho": True}), ("add the hook", {"gancho": True}),
    ("muda o estilo para impacto", {"estilo": "impacto"}), ("estilo sóbrio", {"estilo": "sobrio"}), ("podcast", {"estilo": "podcast"}),
    ("change the style to impact", {"estilo": "impacto"}), ("use the podcast look", {"estilo": "podcast"}),
    ("volta para o visual clássico", None), ("visual clássico", {"estilo": "classico"}),
    ("legenda karaokê", {"legenda": "karaoke"}), ("muda o estilo para placa", {"estilo": "placa"}), ("uma palavra por vez", {"legenda": "gigante"}),
    ("one word at a time", {"legenda": "gigante"}), ("legenda gigante", {"legenda": "gigante"}),
    ("legenda limpa", {"legenda": "limpa"}), ("boxed captions", {"legenda": "caixa"}),
    ("legenda maior e mais para cima", {"tamanho": 115, "altura": 1120}),
    ("captions bigger and higher, no hook", {"tamanho": 115, "altura": 1120, "gancho": False}),
    ("estilo impacto, sem gancho e legenda menor", {"estilo": "impacto", "gancho": False, "tamanho": 85}),
    ("deixa a legenda original", {"queimada": "original"}), ("só a legenda do vídeo", {"queimada": "original"}),
    ("keep the original captions", {"queimada": "original"}), ("cobre a legenda original", {"queimada": "cobrir"}),
    ("hide the burned captions", {"queimada": "cobrir"}), ("esconde a legenda do vídeo, sem gancho", {"queimada": "cobrir", "gancho": False}),
    ('muda o gancho para "Ela largou tudo"', {"gancho": True, "gancho_texto": "Ela largou tudo"}),
    ('change the hook to “She quit NASA”', {"gancho": True, "gancho_texto": "She quit NASA"}),
])
def test_entende(pedido, esperado):
    assert pedidos_visuais.entender(pedido, VISUAL) == esperado


@pytest.mark.parametrize("pedido", [
    "mais curto", "sem a foto do Senado", "música mais baixa", "legenda maior e sem a foto do Senado", "corrige a legenda: é Reid, não Red",
    "começa uma frase depois", "tira a legenda", "gancho mais forte", "muda o título do YouTube", "lower the music", "legenda azul",
    "o gancho está ruim, começa na parte da entrevista", "a legenda está cobrindo o rosto", "", 'muda o gancho para "' + "x" * 61 + '"',
    "make it bigger", "estilo impacto só no começo",
    "a legenda original está errada", "a legenda cobre a original no começo",
])
def test_o_resto_vai_para_o_agente(pedido):
    assert pedidos_visuais.entender(pedido, VISUAL) is None


def test_limites():
    assert pedidos_visuais.entender("legenda maior", Visual(tamanho=138)) == {"tamanho": 140}
    assert pedidos_visuais.entender("legenda mais para cima", Visual(altura=500)) == {"altura": 460}
    assert pedidos_visuais.entender("legenda mais para baixo", Visual(altura=1530)) == {"altura": 1530}  # já está no fim


def test_cada_botao_muda_alguma_coisa():
    assert set(ESTILOS) == {b.removeprefix("estilo-") for b in pedidos_visuais.BOTOES if b.startswith("estilo-")}
    assert all(pedidos_visuais.do_botao(b, VISUAL) for b in pedidos_visuais.BOTOES)


def test_o_estilo_novo_troca_a_legenda_escolhida_antes_e_guarda_o_resto():
    antes = {"legenda": "limpa", "tamanho": 115, "gancho": False}
    assert pedidos_visuais.juntar(antes, {"estilo": "impacto"}) == {"tamanho": 115, "gancho": False, "estilo": "impacto"}
    assert pedidos_visuais.juntar(antes, {"altura": 900}) == {**antes, "altura": 900}
