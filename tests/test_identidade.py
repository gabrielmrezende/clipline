"""Quem é a pessoa da fala: com as respostas de verdade do Wikidata, guardadas em dados_imagens/wikidata.json."""

import pytest

from esteira.identidade import Identidade, Identificador, citada, outras_pessoas
from tests.auxiliares_identidade import ServicosGravados, pessoa

RECIFE = "prefeito do Recife, político de Pernambuco, PSB"


def _quem(nome: str, *apelidos: str) -> Identidade:
    return Identidade("Q1", nome, pessoa=True, nomes=(nome, *apelidos))


def test_entre_os_xaras_fica_o_do_contexto():
    r = pessoa("João Campos", RECIFE)
    assert r.identidade.id == "Q59284454" and "Recife" in r.identidade.descricao and r.identidade.categoria
    assert not r.identidade.aviso


def test_o_mesmo_nome_com_contexto_que_nao_separa_ninguem_nao_vira_foto():
    r = pessoa("João Campos", "político brasileiro")
    assert r.identidade is None and "mais de uma pessoa chamada João Campos" in r.motivo


def test_vereador_sem_verbete_nao_vira_o_deputado_famoso():
    r = pessoa("Marcos Pereira", "vereador de Campinas")
    assert r.identidade is None and "Marcos Pereira" in r.motivo


def test_diretor_da_nasa_nao_vira_o_tecnico_de_futebol():
    r = pessoa("Brian Kelly", "NASA director of Flight Operations at Johnson Space Center")
    assert r.identidade is None and "nenhum Brian Kelly" in r.motivo


def test_sem_contexto_ninguem_e_confirmado():
    servicos = ServicosGravados()
    r = Identificador(servicos).pessoa("João Campos", "")
    assert r.identidade is None and "falta dizer quem é" in r.motivo and servicos.pedidos == []


@pytest.mark.parametrize("escrito, contexto, certo", [
    ("Chell Lindgren", "NASA astronaut", "Kjell Lindgren"),
    ("Johnny Kim", "NASA astronaut, physician and former Navy SEAL", "Jonny Kim"),
])
def test_nome_que_a_transcricao_errou_e_corrigido_e_avisado(escrito, contexto, certo):
    r = pessoa(escrito, contexto)
    assert r.identidade.nome == certo
    assert escrito in r.identidade.aviso and certo in r.identidade.aviso


def test_nome_de_uma_palavra_so_vale_com_o_contexto():
    assert pessoa("Marta", "futebolista brasileira, atacante da seleção, Orlando Pride").identidade.id == "Q228616"


def test_termo_solto_so_vira_pessoa_quando_existe_uma_so():
    quem = Identificador(ServicosGravados())
    assert quem.unica_pessoa("Reid Wiseman").id == "Q3116390"
    assert quem.unica_pessoa("João Campos") is None and quem.unica_pessoa("Marta") is None


def test_a_coisa_e_o_verbete_com_este_nome():
    stf = Identificador(ServicosGravados()).coisa("Supremo Tribunal Federal", "tribunal mais alto do Brasil").identidade
    assert stf.id == "Q519138" and stf.foto and not stf.pessoa


def test_os_nomes_do_corte_vao_num_pedido_so():
    servicos = ServicosGravados()
    quem = Identificador(servicos)
    quem.preparar(["Porto de Santos", "Supremo Tribunal Federal", "Reid Wiseman"])
    assert len(servicos.pedidos) == 2  # um por Wikipédia
    quem.preparar(["Porto de Santos"])
    assert len(servicos.pedidos) == 2


def test_citada_pede_nome_e_sobrenome_juntos():
    ronaldo = _quem("Ronaldo Nazário", "Ronaldo")
    assert citada(ronaldo, "Ronaldo Nazário em 2018") and not citada(ronaldo, "Museu do Ronaldo, Funchal")
    assert not citada(ronaldo, "Ronaldo Silva e Pedro Nazário")


@pytest.mark.parametrize("quem, texto, outro", [
    ("Chris Cassidy", "Flight Engineers Chris Williams and Chris Cassidy", "williams"),
    ("Oswaldo Cruz", "Roosevelt conversando com Oswaldo Cruz", ""),
    ("Ayrton Senna", "Bruno Senna no autódromo", "bruno senna"),
    ("Davi Alcolumbre", "Senador Eduardo Braga e Davi Alcolumbre", "braga"),
    ("Marina Silva", "Ministra da Cultura Margareth Menezes na COP30", "margareth"),
])
def test_foto_que_cita_outra_pessoa(quem, texto, outro):
    achadas = outras_pessoas(_quem(quem), texto)
    assert achadas and any(outro in a.lower() for a in achadas)


@pytest.mark.parametrize("quem, texto", [
    ("Davi Alcolumbre", "Davi Alcolumbre, presidente do Senado Federal, em Brasília"),
    ("Marina Silva", "Ministra do Meio Ambiente Marina Silva (Foto: Lula Marques)"),
    ("Kjell Lindgren", "NASA Astronaut Kjell Lindgren at Johnson Space Center"),
    ("Luiza Trajano", "Luiza Helena Trajano no Web Summit"),
])
def test_foto_que_so_fala_da_pessoa(quem, texto):
    assert outras_pessoas(_quem(quem, "Luiza Helena Trajano") if "Luiza" in quem else _quem(quem), texto) == []
