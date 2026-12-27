"""As fotos no `fazer` com a busca conferida: prova, segunda procura, último olhar e o que o dono fica sabendo."""

import json

import pytest

from esteira import fazer, fluxo_imagens
from esteira.fluxo_imagens import buscar_episodio
from esteira.identidade import Identidade
from esteira.motor import Motor
from esteira.procura import Achado
from esteira.wikimedia import Candidata
from tests.test_fazer import CORTE, CORTES, Agente, mundo, videos  # noqa: F401 (fixtures)
from tests.test_fluxo_imagens import baixar

MOMENTO = {"inicio": 3.0, "fim": 4.9, "fala": "fala", "tipo": "foto", "nome": "Congresso", "o_que": "Congresso Nacional",
           "contexto": "prédio em Brasília", "buscas": ["Congresso Nacional"]}
UM_CORTE = {"cortes": CORTES["cortes"][:1]}
BOA = {"escolhas": [2], "vejo": "prédio branco com duas torres", "combina": "é o prédio de que ele fala"}
NADA = {"escolhas": [], "motivo": "só há fotos do logotipo", "buscas": ["Palácio do Congresso"]}


class AgenteQueOlha(Agente):
    """Responde às três perguntas da busca conferida: os momentos, qual foto e o último olhar."""

    def __init__(self, momento=MOMENTO, fotos=(BOA,), quadro=1):
        super().__init__(cortes=UM_CORTE, corte={**CORTE, "momentos": [momento] if momento else []})
        self.fotos, self.quadro, self.textos = list(fotos), quadro, []

    def __call__(self, comando, entrada_, pasta):
        texto = json.loads(entrada_)["message"]["content"][0]["text"] if "stream-json" in comando else entrada_
        self.textos.append(texto)
        if "Último olhar" in texto:
            self.perguntas.append("quadros")
            resposta = {"quadros": {"1": {"fica": self.quadro, "porque": "o prédio sumiu no corte"}}}
        elif '"fotos"' in texto:
            self.perguntas.append("fotos")
            resposta = {"fotos": {"1": self.fotos.pop(0)}}
        else:
            return super().__call__(comando, entrada_, pasta)
        return json.dumps({"type": "result", "result": json.dumps(resposta)})


class ProcuraFalsa:
    """No lugar da rede: devolve sempre as mesmas duas fotos, e guarda o que pediram."""

    pedidos: list = []
    identidade = None
    prova = ""

    def __init__(self, *_):
        pass

    def preparar(self, momentos):
        pass

    def __call__(self, m, prefixo, pasta):
        type(self).pedidos.append(list(m.buscas))
        if self.identidade is None and m.quem:
            return Achado(motivo=f"nenhum {m.quem} do Wikidata combina")
        minis = [pasta / f"{prefixo}-{k}.jpg" for k in (1, 2)]
        for mini in minis:
            baixar("", mini)
        fotos = [Candidata(f"File:A{k}.jpg", f"https://c/A{k}", "https://u/m.jpg", 2000, 1300, "Fulano", "CC BY 4.0",
                           prova=self.prova) for k in (1, 2)]
        return Achado(fotos, minis, identidade=self.identidade)


@pytest.fixture
def conferida(mundo, monkeypatch):  # noqa: F811
    class Procura(ProcuraFalsa):
        pedidos = []

    monkeypatch.setattr(fluxo_imagens, "ProcuraConferida", Procura)
    monkeypatch.setattr(fluxo_imagens, "detector_de_rostos", lambda: None)
    mundo.ajustar(auto_fotos_livres=True, imagens_busca="conferida", imagens_recorte="assunto")
    mundo.deps.buscar = lambda p, n, pessoas: buscar_episodio(p, {n}, pessoas, so_faltam=True)[n]
    mundo.procura = Procura
    return mundo


def _momento(r):
    return json.loads((r.pasta / "01-o-primeiro" / "trabalho" / "pedidos.json").read_text("utf-8"))["momentos"][0]


def test_a_foto_so_e_baixada_depois_do_ultimo_olhar(conferida):
    agente = AgenteQueOlha()
    r = conferida.rodar(agente=agente)
    assert r.estado == "pronto", r.mensagem
    assert agente.perguntas == ["cortes", "corte", "fotos", "quadros"] and "fotos 1" in conferida.chamadas
    m = _momento(r)
    assert m["escolhas"] == [2] and m["olhada"] and m["vejo"] == BOA["vejo"]
    assert (r.pasta / "01-o-primeiro" / "trabalho" / "candidatas" / "01-1-quadros.jpg").is_file()
    assert len(list((r.pasta / "01-o-primeiro" / "imagens-sugeridas").glob("*.jpg"))) == 1


def test_nada_serviu_procura_de_novo_uma_vez(conferida):
    agente = AgenteQueOlha(fotos=[NADA, BOA])
    r = conferida.rodar(agente=agente)
    assert conferida.procura.pedidos == [["Congresso Nacional"], ["Palácio do Congresso"]]
    assert agente.perguntas[2:] == ["fotos", "fotos", "quadros"] and _momento(r)["escolhas"] == [2]


def test_nada_serviu_duas_vezes_sai_sem_imagem_e_o_dono_sabe_por_que(conferida):
    r = conferida.rodar(agente=AgenteQueOlha(fotos=[NADA, NADA]))
    assert r.estado == "pronto" and "fotos 1" not in conferida.chamadas and len(conferida.procura.pedidos) == 2
    assert _momento(r)["motivo"] == "sem imagem: só há fotos do logotipo"
    assert any("Congresso: sem imagem: só há fotos do logotipo" in a for a in r.cortes[1]["avisos"])


def test_o_ultimo_olhar_tira_a_imagem_ruim(conferida):
    r = conferida.rodar(agente=AgenteQueOlha(quadro=None))
    assert _momento(r)["descartar"] and "fotos 1" not in conferida.chamadas
    assert any("o prédio sumiu no corte" in a for a in r.cortes[1]["avisos"])


PESSOA = {**MOMENTO, "nome": "Astronauta", "o_que": "", "quem": "Chell Lindgren", "contexto": "NASA astronaut"}


def test_pessoa_que_ninguem_confirma_fica_sem_foto_e_nem_vira_pergunta(conferida):
    agente = AgenteQueOlha(PESSOA)
    r = conferida.rodar(agente=agente)
    assert agente.perguntas == ["cortes", "corte"] and _momento(r)["descartar"]
    assert any("nenhum Chell Lindgren do Wikidata combina" in a for a in r.cortes[1]["avisos"])


def test_foto_de_pessoa_sem_prova_nao_entra_mesmo_que_o_motor_escolha(conferida):
    conferida.procura.identidade = Identidade("Q1", "Kjell Lindgren", pessoa=True)
    r = conferida.rodar(agente=AgenteQueOlha(PESSOA))
    assert _momento(r)["descartar"] and "nenhuma fonte confirma" in _momento(r)["motivo"]
    assert "fotos 1" not in conferida.chamadas


def test_o_nome_corrigido_vira_aviso_para_o_dono(conferida):
    aviso = 'a transcrição diz "Chell Lindgren"; pelo contexto é Kjell Lindgren'
    conferida.procura.identidade = Identidade("Q1", "Kjell Lindgren", pessoa=True, aviso=aviso)
    conferida.procura.prova = "é a imagem principal de Kjell Lindgren no Wikidata"
    r = conferida.rodar(agente=AgenteQueOlha(PESSOA))
    assert _momento(r)["escolhas"] == [2] and aviso in r.cortes[1]["avisos"]


def test_nenhum_momento_e_o_corte_sai_do_mesmo_jeito(conferida):
    r = conferida.rodar(agente=AgenteQueOlha(momento=None))
    assert r.estado == "pronto" and conferida.procura.pedidos == []


def test_modo_sessao_pergunta_o_ultimo_olhar_antes_de_baixar(conferida):
    agente, vistas, r = AgenteQueOlha(), [], None
    while r is None or r.estado == "esperando":
        for p in r.pedidos if r else []:
            vistas.append(p.chave)
            resposta = json.loads(agente(["claude"], p.pedido.read_text("utf-8"), None))["result"]
            p.resposta.write_text(resposta, "utf-8")
        assert "fotos 1" not in conferida.chamadas and len(vistas) <= 4
        r = fazer.fazer(str(conferida.video), Motor("sessao"), fazer.Opcoes(), conferida.deps)
    assert vistas == ["cortes", "01-corte", "01-fotos", "01-quadros"]
    assert r.estado == "pronto" and _momento(r)["olhada"] and "fotos 1" in conferida.chamadas
