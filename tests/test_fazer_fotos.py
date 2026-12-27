"""As fotos no `fazer` com a busca conferida: prova, segunda procura, último olhar e o que o dono fica sabendo."""

import json

import pytest

from esteira import fazer, fluxo_imagens
from esteira.fluxo_imagens import buscar_episodio
from esteira.identidade import Identidade
from esteira.motor import Motor
from esteira.procura import Achado
from esteira.servicos import Ocupado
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


def test_a_segunda_procura_ocupada_nao_fica_para_depois(conferida):
    """O agente já recusou o que havia: "rode de novo" faria a pessoa esperar por uma foto que não vem."""
    certa = conferida.procura.__call__

    def ocupada_na_segunda(self, m, prefixo, pasta):
        achado = certa(self, m, prefixo, pasta)
        return achado if len(conferida.procura.pedidos) == 1 else Achado(ocupados=[Ocupado("o Wikimedia")])

    conferida.procura.__call__ = ocupada_na_segunda
    r = conferida.rodar(agente=AgenteQueOlha(fotos=[NADA]))
    m = _momento(r)
    assert m["descartar"] and m["pendente"] == "" and m["motivo"] == "sem imagem: só há fotos do logotipo"
    avisos = r.cortes[1]["avisos"]
    assert any("só há fotos do logotipo" in a for a in avisos) and not any("para depois" in a for a in avisos)
    assert "rode de novo" not in r.mensagem and r.cortes[1]["fotos_para_depois"] == 0


def test_a_segunda_procura_recebe_as_recusadas(conferida):
    vistas = []
    certa = conferida.procura.__call__
    conferida.procura.__call__ = lambda self, m, prefixo, pasta: vistas.append(list(m.recusadas)) or certa(self, m, prefixo, pasta)
    conferida.rodar(agente=AgenteQueOlha(fotos=[NADA, BOA]))
    assert vistas == [[], ["https://c/A1", "https://c/A2"]]


# --- sem a permissão do dono: uma rodada só, e a proposta com um toque ---


def test_sem_permissao_a_proposta_sai_numa_rodada_so(conferida):
    conferida.ajustar(auto_fotos_livres=False)
    agente = AgenteQueOlha(fotos=[BOA])
    r = conferida.rodar(agente=agente)
    assert agente.perguntas == ["cortes", "corte", "fotos"] and "fotos 1" not in conferida.chamadas  # nada de último olhar
    assert any("1 foto escolhida espera o seu ok" in a for a in r.cortes[1]["avisos"])
    assert fazer.fotos_esperando(r.pasta) == 1 and "1 foto espera o seu ok" in r.mensagem
    # o ok da pessoa: só agora vale a pena o último olhar, e a foto entra
    r = conferida.rodar(r.pasta, agente=agente, fotos_livres=True)
    assert agente.perguntas[3:] == ["quadros"] and "fotos 1" in conferida.chamadas and _momento(r)["olhada"]


def test_sem_permissao_a_recusa_nao_gasta_uma_segunda_procura(conferida):
    conferida.ajustar(auto_fotos_livres=False)
    agente = AgenteQueOlha(fotos=[NADA])
    r = conferida.rodar(agente=agente)
    assert agente.perguntas == ["cortes", "corte", "fotos"] and len(conferida.procura.pedidos) == 1
    assert _momento(r)["descartar"] and fazer.fotos_esperando(r.pasta) == 0


@pytest.mark.parametrize("liberadas, trechos", [
    (True, ("Fotos: ", "entram no vídeo", "crédito")),
    (False, ("Fotos: ", "esperam o seu ok", "painel", "fotos_livres = true")),
])
def test_o_comeco_ja_diz_o_que_vai_acontecer_com_as_fotos(conferida, liberadas, trechos):
    conferida.ajustar(auto_fotos_livres=liberadas)
    conferida.rodar(agente=AgenteQueOlha())
    ditos = conferida.falas
    linhas = [i for i, d in enumerate(ditos) if d.startswith("Fotos: ")]
    assert len(linhas) == 1 and all(t in ditos[linhas[0]] for t in trechos) and "\n" not in ditos[linhas[0]]
    assert linhas[0] < next(i for i, d in enumerate(ditos) if "Transcrever" in d)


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
