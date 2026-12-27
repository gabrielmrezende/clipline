"""As telas principais: colar o link, acompanhar, parar, continuar, capa e refazer."""

import io
import json
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from esteira import ajustes, caminhos, capa, conferencia, entrada
from esteira.agente import ErroAgente
from esteira.cortar import pasta_do_corte
from esteira.fazer import PEDIDO_DO_PAINEL
from esteira.modelos import Corte
from esteira.painel import producao, rotas_fazer
from esteira.painel.app import criar_app
from esteira.painel.producao import FECHOU, PAROU, Producao
from esteira.receita import Musica, ler_receita
from tests.auxiliares_painel import criar_episodio

NOME = "Conversa 01 - Convidada"
LINK = "https://www.youtube.com/watch?v=abcdefghijk"


def _esperar(condicao, segundos=10):
    fim = time.monotonic() + segundos
    while not condicao():
        assert time.monotonic() < fim, "demorou demais"
        time.sleep(0.01)


def _saida(estado="pronto", mensagem="3 cortes prontos para você ver no painel", pasta="C:/x/Conversa 01 - Convidada"):
    return json.dumps({"estado": estado, "mensagem": mensagem, "pasta": pasta, "cortes": {}}, indent=2).splitlines()


class Falso:
    """No lugar do processo: guarda os comandos e diz as linhas combinadas."""

    def __init__(self, *respostas, segurar=False):
        self.respostas, self.comandos, self.ambientes = list(respostas), [], []
        self.solto = threading.Event()
        if not segurar:
            self.solto.set()

    def __call__(self, argumentos, dizer, parar, ambiente):
        self.comandos.append(argumentos)
        self.ambientes.append(ambiente)
        codigo, linhas = self.respostas.pop(0) if self.respostas else (0, None)
        for linha in linhas or []:
            dizer(linha)
        while not self.solto.is_set() and not parar.is_set():
            time.sleep(0.005)
        if parar.is_set():
            return 1
        for linha in [] if linhas is not None else _saida():
            dizer(linha)
        return codigo


# --- a fila -----------------------------------------------------------------------------------------------------


def test_o_assunto_vai_colado_na_opcao(tmp_path):
    falso = Falso()
    p = Producao(tmp_path, falso)
    p.pedir(LINK, "Um", sobre="--forcar pão"), p.pedir("https://x.com/2", "Dois", sobre="")
    _esperar(lambda: all(i.estado == "pronto" for i in p.itens()))
    # "" também vai: um pedido novo sem assunto não herda o de uma tentativa que parou
    assert falso.comandos == [["fazer", LINK, "--json", "--sobre=--forcar pão"], ["fazer", "https://x.com/2", "--json", "--sobre="]]


def test_faz_um_de_cada_vez_e_guarda_o_resultado(tmp_path):
    falso = Falso()
    p = Producao(tmp_path, falso)
    primeiro, segundo = p.pedir(LINK, "Um", quantos=4), p.pedir("https://x.com/2", "Dois")
    _esperar(lambda: all(i.estado == "pronto" for i in p.itens()))
    assert falso.comandos == [["fazer", LINK, "--json", "--quantos", "4"], ["fazer", "https://x.com/2", "--json"]]
    assert [i.id for i in p.itens()] == [segundo.id, primeiro.id]  # o mais novo primeiro
    assert p.itens()[0].episodio == NOME and "3 cortes prontos" in p.itens()[0].mensagem
    assert falso.ambientes[0][PEDIDO_DO_PAINEL] == primeiro.id
    assert [i.estado for i in Producao(tmp_path, falso).itens()] == ["pronto", "pronto"]
    p.fechar()


def test_ambiente_sem_marca_de_conversa(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    assert "CLAUDECODE" not in producao.ambiente_do_processo("a")


def test_baixar_so_com_o_clique_do_dono_e_mostra_a_porcentagem(tmp_path):
    falso = Falso((0, ["[download]  41.7% of 1GiB"]), segurar=True)
    p = Producao(tmp_path, falso)
    p.pedir(LINK, "Um", baixar=True)
    _esperar(lambda: p.itens()[0].mensagem == "Pegar o vídeo: 42%")
    falso.solto.set()
    _esperar(lambda: p.itens()[0].estado == "pronto")
    assert falso.comandos[0] == ["baixar", LINK, "--confirmar"] and falso.comandos[1][0] == "fazer"
    p.fechar()


def test_download_que_falha_para_ali(tmp_path):
    falso = Falso((1, ["Erro: o vídeo é privado"]))
    p = Producao(tmp_path, falso)
    p.pedir(LINK, "Um", baixar=True)
    _esperar(lambda: p.itens()[0].estado == "erro")
    assert p.itens()[0].mensagem == "o vídeo é privado" and len(falso.comandos) == 1
    p.fechar()


def test_video_ja_baixado_segue(tmp_path):
    falso = Falso((1, ["Erro: Vídeo já baixado: a.mp4"]))
    p = Producao(tmp_path, falso)
    p.pedir(LINK, "Um", baixar=True)
    _esperar(lambda: p.itens()[0].estado == "pronto")
    p.fechar()


def test_nao_repete_o_mesmo_video_e_tira_da_fila(tmp_path):
    falso = Falso(segurar=True)
    p = Producao(tmp_path, falso)
    p.pedir(LINK, "Um")
    with pytest.raises(producao.JaPedido):
        p.pedir(LINK, "Um")
    espera = p.pedir("https://x.com/2", "Dois")
    p.parar_item(espera.id)
    assert [i.titulo for i in p.itens()] == ["Um"]
    with pytest.raises(KeyError):
        p.parar_item("nada")
    p.fechar()


def test_parar_e_pedir_de_novo_no_lugar(tmp_path):
    p = Producao(tmp_path, Falso(segurar=True))
    item = p.pedir(LINK, "Um")
    _esperar(lambda: p.itens()[0].estado == "fazendo")
    p.parar_item(item.id)
    _esperar(lambda: p.itens()[0].estado == "interrompido")
    assert p.itens()[0].mensagem == PAROU
    p.pedir(LINK, "Um")
    assert len(p.itens()) == 1
    p.fechar()


def test_fechar_o_painel_guarda_onde_parou(tmp_path):
    p = Producao(tmp_path, Falso(segurar=True))
    p.pedir(LINK, "Um")
    _esperar(lambda: p.ativo())
    p.fechar()
    assert [(i.estado, i.mensagem) for i in Producao(tmp_path).itens()] == [("interrompido", FECHOU)]


def test_queda_do_painel_no_meio_vira_interrompido(tmp_path):
    (tmp_path / producao.ARQUIVO).write_text(json.dumps({"itens": [
        {"id": "a", "alvo": LINK, "titulo": "Um", "estado": "fazendo", "criado": 1.0, "campo_novo": 1}]}), "utf-8")
    assert Producao(tmp_path).itens()[0].estado == "interrompido"
    (tmp_path / producao.ARQUIVO).write_text("{quebrado", "utf-8")
    assert Producao(tmp_path).itens() == []


def test_le_o_json_depois_das_mensagens_e_explica_a_falha():
    assert producao.ler_saida(["aviso do whisper", "{", "ruído", *_saida("parado", "Falta X")])["mensagem"] == "Falta X"
    assert producao.ler_saida(["{", "quebrado"]) is None and producao.ler_saida([]) is None
    assert producao.frase_do_erro(["Erro: sem agente", "outra"]) == "sem agente"
    assert "Última mensagem: fim" in producao.frase_do_erro(["fim", ""])
    assert producao.frase_do_erro([]) == "O trabalho parou sem resposta."


def test_json_comprido_nao_perde_o_comeco(tmp_path):
    longo = json.dumps({"estado": "pronto", "mensagem": "ok", "pasta": None, "cortes": {str(n): {"avisos": ["a"]} for n in range(200)}},
                       indent=2).splitlines()
    p = Producao(tmp_path, Falso((0, ["ruído"] * 150 + longo)))
    p.pedir(LINK, "Um")
    _esperar(lambda: p.itens()[0].estado == "pronto")
    p.fechar()


def test_processo_de_verdade_fala_e_para_com_os_filhos(tmp_path, monkeypatch):
    """O processo e o filho dele morrem juntos: um ffmpeg solto continuaria gravando."""
    marca = tmp_path / "filho.txt"
    filho = f"import time, pathlib\nwhile True:\n    pathlib.Path({str(marca)!r}).write_text(str(time.time())); time.sleep(0.05)"
    (tmp_path / "esteira.py").write_text(
        f"import subprocess, sys, time\nprint('Transcrever a fala', flush=True)\n"
        f"subprocess.Popen([sys.executable, '-c', {filho!r}])\ntime.sleep(60)\n", "utf-8")
    monkeypatch.setattr(producao, "AUTOMACAO", tmp_path)
    ouvidas, parar = [], threading.Event()
    fio = threading.Thread(target=lambda: producao.executar_no_computador(["fazer"], ouvidas.append, parar, dict(os.environ)))
    fio.start()
    _esperar(lambda: "Transcrever a fala" in ouvidas and marca.is_file(), 20)
    parar.set()
    fio.join(20)
    assert not fio.is_alive()
    time.sleep(0.3)
    antes = marca.read_text()
    time.sleep(0.3)
    assert marca.read_text() == antes, sys.platform


# --- as rotas ---------------------------------------------------------------------------------------------------


def _origem(canal_id="UC123"):
    return entrada.Origem(LINK, "Entrevista", "Canal da Ana", "2026-01-01", "", "Youtube", "abcdefghijk", 3600.0, canal_id=canal_id)


@pytest.fixture
def tela(tmp_path, monkeypatch):
    monkeypatch.setattr(caminhos, "PROGRAMAS", tmp_path / "programas")
    monkeypatch.setattr(caminhos, "ENTRADA", tmp_path / "entrada")
    monkeypatch.setattr(entrada, "ja_baixado", lambda link: None)
    cortes = tmp_path / "cortes"
    cortes.mkdir()
    falso = Falso(segurar=True)
    p = Producao(cortes, falso)
    app = criar_app(cortes, fazer={"producao": p, "pode_fazer": True, "consultar_video": lambda link: (_origem(), Path("x"))})
    app.state.falso = falso
    yield TestClient(app), cortes, app
    p.fechar()
    app.state.fila.parar(5)


def _corte(cortes, montados=(1,), **extra):
    return criar_episodio(cortes, NOME, [Corte(1, "Um", 10, 20, "tenso"), Corte(2, "Dois", 20, 28, "leve")], set(montados), **extra)


def _url(sufixo=""):
    return f"/api/episodios/{quote(NOME)}{sufixo}"


def test_link_de_canal_nao_liberado_pede_a_confirmacao(tela):
    cliente, _, app = tela
    lido = cliente.post("/api/fazer/consultar", json={"alvo": f"  {LINK} "}).json()
    assert (lido["titulo"], lido["canal"], lido["canal_id"], lido["autorizado"]) == ("Entrevista", "Canal da Ana", "UC123", False)
    assert cliente.post("/api/fazer", json={"alvo": LINK}).status_code == 403
    assert app.state.falso.comandos == []
    feito = cliente.post("/api/fazer", json={"alvo": LINK, "direito": True, "quantos": 5})
    assert feito.status_code == 202 and feito.json()["titulo"] == "Entrevista"
    assert cliente.post("/api/fazer", json={"alvo": LINK, "direito": True}).status_code == 409
    _esperar(lambda: app.state.falso.comandos)
    assert app.state.falso.comandos[0] == ["baixar", LINK, "--confirmar"]


def test_as_fotos_so_baixam_com_o_clique_do_dono(tela):
    cliente, cortes, app = tela
    pasta = _corte(cortes)
    falso = app.state.falso
    falso.solto.set()
    cliente.post(_url("/continuar"), json={"confirmado": True})
    _esperar(lambda: app.state.producao.itens()[0].estado == "pronto")
    assert falso.comandos[-1] == ["fazer", str(pasta), "--json"]
    cliente.post(_url("/continuar"), json={"confirmado": True, "fotos": True})
    _esperar(lambda: len(falso.comandos) == 2)
    assert falso.comandos[-1] == ["fazer", str(pasta), "--json", "--fotos-livres", "--confirmar"]
    _esperar(lambda: app.state.producao.itens()[0].estado == "pronto")
    # continuar um pedido que já tinha o ok não pergunta outra vez
    cliente.post(_url("/continuar"), json={"confirmado": True})
    _esperar(lambda: len(falso.comandos) == 3)
    assert falso.comandos[-1][-1] == "--confirmar"
    assert cliente.post(_url("/continuar"), json={"fotos": True}).status_code == 422


@pytest.mark.parametrize("alvo", ["--help", "C:/Windows/win.ini", "ftp://a.b/c", "https://a.b/c https://d.e/f"])
def test_so_aceita_link_ou_video_da_lista(tela, alvo):
    assert tela[0].post("/api/fazer", json={"alvo": alvo, "direito": True}).status_code == 422


def test_video_da_pasta_de_programas(tela, tmp_path):
    cliente, _, app = tela
    video = tmp_path / "programas" / "Conversa.mp4"
    video.parent.mkdir()
    video.write_bytes(b"")
    (video.parent / "notas.txt").write_text("x")
    assert cliente.get("/api/inicio").json()["videos"] == [str(video)]
    assert cliente.post("/api/fazer", json={"alvo": str(video)}).json()["titulo"] == "Conversa"
    _esperar(lambda: app.state.falso.comandos)
    assert app.state.falso.comandos[0] == ["fazer", str(video), "--json"]


def test_assunto_do_pedido_chega_ao_comando_e_o_que_faltou_volta_para_a_tela(tela, tmp_path):
    cliente, cortes, app = tela
    video = tmp_path / "programas" / "Conversa.mp4"
    video.parent.mkdir()
    video.write_bytes(b"")
    feito = cliente.post("/api/fazer", json={"alvo": str(video), "sobre": " impostos\n<b>e pão "})
    assert feito.json()["sobre"] == "impostos b e pão"
    _esperar(lambda: app.state.falso.comandos)
    assert app.state.falso.comandos[0][-1] == "--sobre=impostos b e pão"
    assert cliente.post("/api/fazer", json={"alvo": str(video), "sobre": "x" * 201}).status_code == 422
    pasta = _corte(cortes)
    assert cliente.get("/api/inicio").json()["episodios"][0]["sem_assunto"] == []
    andamento = {"estado": "pronto", "opcoes": {"sobre": "pão e reforma", "sem_assunto": ["reforma"]}}
    (pasta / "fazer.json").write_text(json.dumps(andamento), "utf-8")
    episodio = cliente.get("/api/inicio").json()["episodios"][0]
    assert (episodio["sobre"], episodio["sem_assunto"]) == ("pão e reforma", ["reforma"])


def test_erro_do_site_vira_frase(tela):
    cliente, _, app = tela

    def falhar(link):
        raise entrada.ErroEntrada("este link é de uma lista")

    app.state.consultar_video = falhar
    resposta = cliente.post("/api/fazer/consultar", json={"alvo": LINK})
    assert resposta.status_code == 422 and resposta.json()["detail"] == "este link é de uma lista"


def test_painel_de_outra_pasta_nao_faz(tela):
    cliente, _, app = tela
    app.state.pode_fazer = False
    assert cliente.post("/api/fazer", json={"alvo": LINK, "direito": True}).status_code == 409


def test_inicio_mostra_cada_corte_com_uma_palavra(tela):
    cliente, cortes, _ = tela
    pasta = _corte(cortes)
    (pasta / "episodio.json").write_text(json.dumps({"duracao": 3600}), "utf-8")
    episodio = cliente.get("/api/inicio").json()["episodios"][0]
    assert episodio["nome"] == NOME and episodio["duracao"] == 3600 and episodio["andamento"] is None
    assert [c["estado"] for c in episodio["cortes"]] == ["para ver", "erro"]
    assert episodio["cortes"][0]["video"] and episodio["cortes"][1]["video"] is None
    cliente.post(_url("/cortes/1/aprovar"), json={"confirmado": True})
    assert cliente.get("/api/inicio").json()["episodios"][0]["cortes"][0]["estado"] == "aprovado"


def test_nota_e_motivo_vem_do_candidatos_md(tela):
    cliente, cortes, _ = tela
    pasta = _corte(cortes)
    corte = lambda n: cliente.get("/api/inicio").json()["episodios"][0]["cortes"][n - 1]  # noqa: E731
    assert corte(1)["nota"] is None and corte(1)["porque"] == ""  # escolhido à mão: nada inventado
    (pasta / "candidatos.md").write_text(
        "## 1. Um\nTempo: 00:00:10 a 00:00:20 (0min10)\nNota: gancho 8 · autonomia 9 · clareza 7 · risco de contexto 9 · interesse 8.5\n"
        "Por que funciona: ela conta o que perdeu: a loja\n\n## 2. Dois\nPor que funciona: não informado\n\n## Sem número\nDescartado: x\n", "utf-8")
    assert (corte(1)["nota"], corte(1)["porque"]) == (8.3, "ela conta o que perdeu: a loja")
    assert (corte(2)["nota"], corte(2)["porque"]) == (None, "")


def test_video_do_dono_conta_como_aprovado(tela):
    cliente, cortes, _ = tela
    destino = pasta_do_corte(_corte(cortes), Corte(1, "Um", 10, 20, "tenso"))
    (destino / "video-final").mkdir()
    (destino / "video-final" / "meu.mp4").write_bytes(b"")
    assert cliente.get("/api/inicio").json()["episodios"][0]["cortes"][0]["estado"] == "aprovado"


def test_andamento_vivo_interrompido_e_continuar(tela):
    cliente, cortes, app = tela
    pasta = _corte(cortes, set())
    (pasta / "fazer.json").write_text(json.dumps({"estado": "fazendo", "passo": "montar", "mensagem": "Montar os vídeos"}), "utf-8")
    parado = cliente.get("/api/inicio").json()["episodios"][0]
    assert parado["andamento"]["estado"] == "interrompido" and parado["cortes"][0]["estado"] == "erro"
    (pasta / ".fazer.trava").write_text(json.dumps({"pid": os.getpid()}), "utf-8")
    vivo = cliente.get("/api/inicio").json()["episodios"][0]
    assert vivo["andamento"]["estado"] == "fazendo" and vivo["cortes"][0]["estado"] == "fazendo"
    assert cliente.post(_url("/continuar"), json={"confirmado": True}).status_code == 409
    (pasta / ".fazer.trava").unlink()
    item = cliente.post(_url("/continuar"), json={"confirmado": True}).json()
    assert item["episodio"] == NOME
    _esperar(lambda: app.state.falso.comandos)
    assert app.state.falso.comandos[0] == ["fazer", str(pasta), "--json"]
    assert cliente.post(f"/api/fazer/{item['id']}/parar", json={"confirmado": True}).status_code == 200
    assert cliente.post("/api/fazer/nada/parar", json={"confirmado": True}).status_code == 404


def test_episodio_quebrado_nao_derruba_a_tela(tela):
    cliente, cortes, _ = tela
    (_corte(cortes) / "aprovados.json").write_text("{", "utf-8")
    assert "ilegível" in cliente.get("/api/inicio").json()["episodios"][0]["aviso"]


def test_capa_refeita_so_quando_o_corte_muda(tela):
    cliente, cortes, app = tela
    destino = pasta_do_corte(_corte(cortes), Corte(1, "Um", 10, 20, "tenso"))
    feitas = []
    app.state.gerar_capa = lambda video, capa: (feitas.append(video), capa.write_bytes(b"jpg"))
    assert cliente.get(_url("/cortes/1/capa")).content == b"jpg"
    cliente.get(_url("/cortes/1/capa"))
    assert len(feitas) == 1
    os.utime(destino / "corte.mp4", (time.time() + 60,) * 2)
    cliente.get(_url("/cortes/1/capa"))
    assert len(feitas) == 2
    assert cliente.get(_url("/cortes/2/capa")).status_code == 404


def test_o_erro_da_capa_cabe_numa_frase_e_nao_mostra_o_caminho_do_computador(tela):
    cliente, cortes, _ = tela
    destino = pasta_do_corte(_corte(cortes), Corte(1, "Um", 10, 20, "tenso"))
    (destino / "corte.mp4").write_bytes(b"")
    id = cliente.post(_url("/cortes/1/capas"), json={"confirmado": True}).json()["id"]
    _esperar(lambda: cliente.get(f"/api/tarefas/{id}").json()["estado"] == "erro")
    assert cliente.get(f"/api/tarefas/{id}").json()["mensagem"] == (
        "não separei quadros para a capa: não consegui ler o vídeo do corte")


def test_escolher_a_capa_pelo_painel(tela, monkeypatch):
    cliente, cortes, app = tela
    destino = pasta_do_corte(_corte(cortes), Corte(1, "Um", 10, 20, "tenso"))
    (destino / "corte.mp4").write_bytes(b"video de agora")
    cores = {1: (200, 30, 30), 2: (30, 30, 200)}

    def gerar(pasta, base=None):
        capas = pasta / "trabalho" / "capas"
        capas.mkdir(parents=True, exist_ok=True)
        for k, cor in cores.items():
            Image.new("RGB", (1080, 1920), cor).save(capas / f"capa-{k}.jpg")
        dados = {"versao": 1, "video": capa._marca(pasta / "corte.mp4"), "escolhida": None, "capas": [
            {"numero": k, "tempo_ms": k * 1500, "arquivo": f"capa-{k}.jpg", "nota": 0.9, "rosto": True, "olhos": "conferir"} for k in cores]}
        (capas / "capas.json").write_text(json.dumps(dados), "utf-8")
        return dados

    def cor_da_capa():
        with Image.open(io.BytesIO(cliente.get(_url("/cortes/1/capa")).content)) as imagem:
            assert imagem.width == 360
            return imagem.convert("RGB").getpixel((100, 100))

    monkeypatch.setattr(capa, "gerar", gerar)
    assert cliente.get(_url("/cortes/1/capas")).json() == {"prontas": False, "mudou": False, "escolhida": None, "capas": []}
    assert cliente.put(_url("/cortes/1/capas"), json={"numero": 1}).status_code == 409  # nada separado ainda
    assert cliente.post(_url("/cortes/1/capas")).status_code == 422  # sem o corpo do clique, nada começa
    assert cliente.post(_url("/cortes/1/capas"), json={"confirmado": True}).status_code == 202
    _esperar(lambda: cliente.get(_url("/cortes/1/capas")).json()["prontas"])
    primeira = cliente.get(_url("/cortes/1/capas")).json()["capas"][0]
    assert set(primeira) == {"numero", "tempo", "nota", "rosto", "olhos", "imagem"} and primeira["tempo"] == 1.5
    assert cliente.get(primeira["imagem"]).headers["content-type"] == "image/jpeg"
    assert cor_da_capa()[0] > 150  # sem escolha, a de maior nota
    escolhida = cliente.put(_url("/cortes/1/capas"), json={"numero": 2})
    assert escolhida.json()["escolhida"] == 2 and cor_da_capa()[2] > 150
    assert cliente.put(_url("/cortes/1/capas"), json={"numero": 7}).status_code == 409
    assert cliente.put(_url("/cortes/1/capas"), json={"numero": None}).json()["escolhida"] is None
    assert cliente.get(_url("/cortes/1/capas/9.jpg")).status_code == 404
    (destino / "corte.mp4").write_bytes(b"outra montagem")
    depois = cliente.get(_url("/cortes/1/capas")).json()
    assert depois["prontas"] is False and depois["mudou"] is True


def test_capa_de_video_ilegivel_e_404(tela):
    cliente, cortes, _ = tela
    _corte(cortes)
    assert cliente.get(_url("/cortes/1/capa")).status_code == 404  # corte.mp4 vazio: o ffmpeg recusa


def test_conferencia_em_frases(tela, monkeypatch):
    cliente, cortes, _ = tela
    _corte(cortes)
    assert cliente.get(_url("/cortes/1/conferencia")).json() == {"feita": False, "itens": []}
    item = conferencia.Item
    monkeypatch.setattr(conferencia, "ler_relatorio", lambda destino: conferencia.Relatorio(1, [
        item("ritmo", conferencia.AVISO, "30 s sem mudar", "ponha uma imagem", 12.0), item("som", conferencia.FALHA, "mudo"),
        item("legenda", conferencia.OK, "ok")]))
    assert cliente.get(_url("/cortes/1/conferencia")).json() == {"feita": True, "itens": [
        {"grave": True, "mensagem": "mudo", "conserto": "", "em": None},
        {"grave": False, "mensagem": "30 s sem mudar", "conserto": "ponha uma imagem", "em": 12.0}]}
    na_fita, *_ = cliente.get("/api/inicio").json()["episodios"][0]["cortes"]
    assert (na_fita["estado"], na_fita["motivo"]) == ("revisar", "mudo")


@pytest.fixture
def pedidos(monkeypatch):
    recebidos = []

    def aplicar(pasta, numero, ajuste, motor, deps, dono, pasta_musicas, avisar):
        avisar("Entendendo o pedido")
        recebidos.append((numero, ajuste, motor.nome, dono))
        return ajustes.Resultado("pronto", "Corte 1 refeito", ["um aviso"])

    monkeypatch.setattr(ajustes, "aplicar", aplicar)
    return recebidos


def test_refazer_com_as_palavras_da_pessoa(tela, pedidos):
    cliente, cortes, app = tela
    _corte(cortes)
    app.state.escolher_motor = lambda: rotas_fazer.motor.Motor("claude")
    pedido = cliente.post(_url("/cortes/1/refazer"), json={"texto": " mais\ncurto "}).json()
    _esperar(lambda: app.state.fila.pedido(pedido["id"]).estado == "pronto")
    assert pedidos == [(1, "mais curto", "claude", True)]
    assert app.state.fila.pedido(pedido["id"]).avisos == ["um aviso"]


def test_refazer_pelos_botoes_nao_precisa_de_agente(tela, pedidos):
    cliente, cortes, app = tela
    pasta = _corte(cortes, musica=Musica("m.mp3", -26.0, "M", "c"))
    app.state.escolher_motor = lambda: pytest.fail("não devia procurar o agente")
    for botao in ("outra-musica", "sem-imagens", "musica-mais-baixa"):
        pedido = cliente.post(_url("/cortes/1/refazer"), json={"botao": botao})
        assert pedido.status_code == 202, pedido.text
        _esperar(lambda: app.state.fila.pedido(pedido.json()["id"]).estado == "pronto")
    volume = ler_receita(pasta_do_corte(pasta, Corte(1, "Um", 10, 20, "tenso")) / "trabalho").musica.volume_db - 4
    assert [a for _, a, _, _ in pedidos] == [ajustes.Ajuste(clima="tenso"), ajustes.Ajuste(sem_imagens=True), ajustes.Ajuste(volume_db=volume)]


def test_refazer_recusas(tela, pedidos):
    cliente, cortes, app = tela
    _corte(cortes)

    def sem_agente():
        raise ErroAgente("nada")

    app.state.escolher_motor = sem_agente
    assert cliente.post(_url("/cortes/1/refazer"), json={}).status_code == 422
    assert cliente.post(_url("/cortes/1/refazer"), json={"texto": "a", "botao": "sem-imagens"}).status_code == 422
    assert cliente.post(_url("/cortes/1/refazer"), json={"botao": "musica-mais-baixa"}).json()["detail"] == "Este corte está sem música."
    assert "Claude Code ou o Codex" in cliente.post(_url("/cortes/1/refazer"), json={"texto": "a"}).json()["detail"]
    assert pedidos == []


def test_tirar_frase_pelo_toque_nao_precisa_de_agente(tela, pedidos):
    cliente, cortes, app = tela
    _corte(cortes)
    app.state.escolher_motor = lambda: pytest.fail("não devia procurar o agente")
    pedido = cliente.post(_url("/cortes/1/frases"), json={"confirmado": True, "tirar": [[12, 14.5]]})
    assert pedido.status_code == 202, pedido.text
    _esperar(lambda: app.state.fila.pedido(pedido.json()["id"]).estado == "pronto")
    cliente.post(_url("/cortes/1/frases"), json={"confirmado": True, "devolver": [[12, 14.5]]})
    _esperar(lambda: len(pedidos) == 2)
    assert [a for _, a, _, _ in pedidos] == [ajustes.Ajuste(tirar_frases=((12, 14.5),)), ajustes.Ajuste(devolver_frases=((12, 14.5),))]
    assert all(dono for *_, dono in pedidos)
    assert cliente.post(_url("/cortes/1/frases"), json={"confirmado": True}).status_code == 422
    assert cliente.get(_url("/cortes/9/frases")).status_code == 404


def test_motor_do_painel_nunca_e_a_conversa(monkeypatch):
    from esteira import config

    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(config, "atual", lambda: config.Config(auto_motor="sessao"))
    monkeypatch.setattr(rotas_fazer.motor, "escolher", lambda pedido, configurado, ambiente: f"{configurado}|{ambiente}")
    assert rotas_fazer.escolher_motor().nome == "|{}"
