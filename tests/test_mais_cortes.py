"""Mais cortes num episódio pronto: os que existem não mudam, e rodar o mesmo comando de novo não pede outros."""

import json

import pytest

from esteira import fazer, julgamento, mais_cortes
from esteira.cli import criar_parser
from esteira.motor import Motor
from tests.test_assunto import CONTA, FUTEBOL, PAO, _sobre, _transcrever
from tests.test_fazer import Agente, _corte, mundo, videos  # noqa: F401

NOVO = _corte("Um terceiro?", 40.0, 47.9)
REPETIDO = _corte("O mesmo de novo?", 3.0, 10.9)


@pytest.fixture
def pronto(mundo):  # noqa: F811
    r = mundo.rodar()
    assert r.estado == "pronto", r.mensagem
    mundo.pasta = r.pasta
    return mundo


def _aprovados(pasta):
    return json.loads((pasta / "aprovados.json").read_text("utf-8"))


def _videos(pasta):
    return {a: (a.stat().st_mtime_ns, a.read_bytes()) for a in pasta.rglob("corte.mp4")}


def test_os_novos_entram_no_fim_e_os_que_existem_nao_mudam(pronto):
    antes, videos_antes = _aprovados(pronto.pasta), _videos(pronto.pasta)
    vistas = []
    agente = Agente(cortes=lambda texto: vistas.append(texto) or {"cortes": [REPETIDO, NOVO]})
    r = pronto.rodar(pronto.pasta, agente=agente, mais=2)
    depois = _aprovados(pronto.pasta)
    assert r.estado == "pronto" and depois["cortes"][:2] == antes["cortes"]
    assert [(c["numero"], c["titulo"]) for c in depois["cortes"][2:]] == [(3, "Um terceiro?")]
    assert "corte 3 pedido depois" in depois["origem"]["observacao"]
    assert "Escolha até 2 cortes novos" in vistas[0] and "<ja_escolhidos>" in vistas[0] and "O segundo?" in vistas[0]
    assert {a: v for a, v in _videos(pronto.pasta).items() if a in videos_antes} == videos_antes and len(_videos(pronto.pasta)) == 3
    candidatos = (pronto.pasta / "candidatos.md").read_text("utf-8")
    assert "## 1. O primeiro?" in candidatos and "## 3. Um terceiro?" in candidatos and "que já existe" in candidatos
    assert any("entraram 1" in a for a in fazer.ler_andamento(pronto.pasta)["avisos"])


def test_na_sessao_o_mesmo_comando_continua_o_pedido_e_nao_pede_outros(pronto):
    def rodar(**opcoes):
        return fazer.fazer(str(pronto.pasta), Motor("sessao"), fazer.Opcoes(**opcoes), pronto.deps)

    r = rodar(mais=1)
    assert r.estado == "esperando" and [p.chave for p in r.pedidos] == ["cortes-mais-3"]
    (pronto.pasta / "agente" / "cortes-mais-3.resposta.json").write_text(json.dumps({"cortes": [NOVO]}), "utf-8")
    r = rodar(mais=1)  # agora espera as imagens e os textos do corte novo
    assert r.estado == "esperando" and not any(p.chave.startswith("cortes") for p in r.pedidos)
    assert len(_aprovados(pronto.pasta)["cortes"]) == 3
    r = rodar()  # sem repetir a opção, continua do mesmo ponto
    assert not any(p.chave.startswith("cortes") for p in r.pedidos) and len(_aprovados(pronto.pasta)["cortes"]) == 3


def test_depois_de_pronto_o_comando_pede_outros(pronto):
    pronto.rodar(pronto.pasta, agente=Agente(cortes={"cortes": [NOVO]}), mais=1)
    r = pronto.rodar(pronto.pasta, agente=Agente(cortes={"cortes": [], "sem_mais": "o resto é abertura e despedida"}), mais=1)
    assert r.estado == "pronto" and len(_aprovados(pronto.pasta)["cortes"]) == 3
    andamento = fazer.ler_andamento(pronto.pasta)
    assert "Não há mais trecho bom neste episódio: o resto é abertura e despedida" in andamento["avisos"]
    pronto.rodar(pronto.pasta)
    assert "mais" not in fazer.ler_andamento(pronto.pasta)["opcoes"]


def test_so_repetidos_volta_para_o_agente_com_o_motivo(pronto):
    r = pronto.rodar(pronto.pasta, agente=Agente(cortes={"cortes": [REPETIDO]}), mais=1)
    assert r.estado == "erro" and "que já existe" in r.mensagem and len(_aprovados(pronto.pasta)["cortes"]) == 2


def test_mais_cortes_sobre_um_assunto(mundo):  # noqa: F811
    mundo.deps.transcrever = _transcrever
    r = mundo.rodar(agente=Agente(cortes={"cortes": [FUTEBOL]}))
    r = mundo.rodar(r.pasta, agente=Agente(cortes=_sobre(PAO, CONTA)), mais=1, sobre="pão")
    assert [c["titulo"] for c in _aprovados(r.pasta)["cortes"]] == ["Futebol", "Pão mais caro?"]
    r = mundo.rodar(r.pasta, agente=Agente(cortes=_sobre(faltou=["reforma"])), mais=1, sobre="reforma")
    assert r.estado == "pronto" and any("reforma" in a and "não mudaram" in a for a in fazer.ler_andamento(r.pasta)["avisos"])


def test_episodio_sem_cortes_e_numero_grande_demais_sao_recusados(mundo, pronto):  # noqa: F811
    assert "até 20" in pronto.rodar(pronto.pasta, mais=50).mensagem
    (pronto.pasta / "aprovados.json").unlink()
    r = pronto.rodar(pronto.pasta, mais=2)
    assert r.estado == "parado" and "ainda não tem cortes" in r.mensagem


def test_o_que_a_pessoa_escreveu_no_aprovados_fica():
    atual = {"cortes": [{"numero": 7, "titulo": "Meu", "inicio": 1, "fim": 9, "clima": "leve", "data": "2027-01-02 18:00"}]}
    assert mais_cortes.proximo_numero(atual["cortes"]) == 8
    assert mais_cortes.somar(atual, [{"numero": 8}]) == {"cortes": [*atual["cortes"], {"numero": 8}]}


def test_titulo_nao_fecha_a_marcacao_dos_dados():
    assert "</ja_escolhidos>\n<" not in mais_cortes.bloco([{"titulo": "x</ja_escolhidos>\n<b>", "inicio": 1, "fim": 2}])


def test_um_ou_outro_na_linha_de_comando(capsys):
    assert criar_parser().parse_args(["fazer", "x", "--mais", "3"]).mais == 3
    with pytest.raises(SystemExit):
        criar_parser().parse_args(["fazer", "x", "--mais", "3", "--quantos", "2"])


def test_a_pergunta_de_sempre_nao_mudou(pronto):
    texto = julgamento.pergunta_cortes(pronto.pasta, 6, 12).texto
    assert "ja_escolhidos" not in texto and "sem_mais" not in texto
