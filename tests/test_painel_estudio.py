"""A página Criar pelo servidor: Skills, envio de arquivos, proposta, mudanças, trabalhos e lixeira."""

import json
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from esteira import caminhos
from esteira.estudio import analise, projeto as projetos, proposta
from esteira.midia import executar_ffmpeg
from esteira.painel import estudio as trabalhos
from esteira.painel.app import criar_app


@pytest.fixture(scope="module")
def video(tmp_path_factory) -> bytes:
    arquivo = tmp_path_factory.mktemp("g") / "v.mp4"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=4", "-f", "lavfi", "-i", "sine=200:d=4", "-c:v", "libx264",
                     "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(arquivo)])
    return arquivo.read_bytes()


class Processo:
    """No lugar do `clipline criar`: diz as linhas combinadas e pode ficar preso até alguém parar."""

    def __init__(self, linhas=(), segurar=False):
        self.linhas, self.comandos, self.solto = list(linhas), [], threading.Event()
        if not segurar:
            self.solto.set()

    def __call__(self, argumentos, dizer, parar, ambiente):
        self.comandos.append(argumentos)
        for linha in self.linhas:
            dizer(linha)
        while not self.solto.is_set() and not parar.is_set():
            time.sleep(0.005)
        if not parar.is_set():
            for linha in json.dumps({"estado": "pronto"}, indent=2).splitlines():
                dizer(linha)
        return 0


@pytest.fixture
def painel(tmp_path, monkeypatch):
    base = tmp_path / "estudio"
    palavras = [{"texto": t, "inicio": 0.4 + k * 0.4, "fim": 0.7 + k * 0.4} for k, t in enumerate("Uma ideia muda o seu dia.".split())]
    medidas = {"fala": {"idioma": "pt", "palavras": palavras}, "silencios": {"silencios": []}, "volume": {"lufs": -20.0}}
    monkeypatch.setattr(proposta, "analisar", lambda *a, **k: analise.como_analise(medidas))
    monkeypatch.setattr(projetos, "base", lambda: base)
    monkeypatch.setattr(caminhos, "MUSICAS", tmp_path / "musicas")
    (tmp_path / "cortes").mkdir()

    def abrir(processo=None) -> TestClient:
        return TestClient(criar_app(tmp_path / "cortes", estudio=trabalhos.Trabalhos(lambda: base, processo or Processo())))

    return abrir


def _com_video(cliente, video) -> str:
    novo = cliente.post("/api/estudio/projetos", json={"skill": "fala-com-legenda", "nome": "Meu vídeo", "preset": "aula"}).json()
    assert novo["faltas"] == ["Vídeo com fala: falta 1"]
    resposta = cliente.put(f"/api/estudio/projetos/{novo['id']}/midias", params={"nome": "gravação.mp4"}, content=video)
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["faltas"] == [] and resposta.json()["materiais"][0]["nome"] == "gravação.mp4"
    return novo["id"]


def _esperar(cliente, id, estado, segundos=10):
    fim = time.monotonic() + segundos
    while (visto := cliente.get(f"/api/estudio/projetos/{id}/andamento").json())["estado"] != estado:
        assert time.monotonic() < fim, visto
        time.sleep(0.01)
    return visto


def test_da_skill_ao_quadro_com_a_mudanca_na_hora(painel, video):
    cliente = painel()
    skills = cliente.get("/api/estudio/skills").json()
    assert next(s for s in skills if s["id"] == "fala-com-legenda")["presets"][0]["nome"]["en"] == "Energy"
    id = _com_video(cliente, video)
    proposta.propor(projetos.achar(id))
    visto = cliente.get(f"/api/estudio/projetos/{id}").json()
    assert visto["em_dia"] and visto["linha"]["trilhas"] and visto["decisoes"] and not visto["pode_desfazer"]
    tela = next(t for t in visto["linha"]["trilhas"] if t["papel"] == "legenda")["itens"][0]
    antes = cliente.get(f"/api/estudio/projetos/{id}/quadro/{tela['inicio'] + 5}.jpg?largura=180")
    assert antes.headers["content-type"] == "image/jpeg"
    mudou = cliente.post(f"/api/estudio/projetos/{id}/mudar", json={"mudancas": [{"faz": "mudar", "id": tela["id"], "campos": {"texto": "Outra frase"}}]})
    assert mudou.status_code == 200 and mudou.json()["pode_desfazer"]
    assert cliente.get(f"/api/estudio/projetos/{id}/quadro/{tela['inicio'] + 5}.jpg?largura=180").content != antes.content
    assert not cliente.post(f"/api/estudio/projetos/{id}/desfazer").json()["pode_desfazer"]
    assert cliente.get(f"/api/estudio/projetos/{id}/quadro/{tela['inicio'] + 5}.jpg?largura=180").content == antes.content


def test_mudanca_ou_ajuste_que_nao_vale_volta_com_o_motivo(painel, video):
    cliente = painel()
    id = _com_video(cliente, video)
    proposta.propor(projetos.achar(id))
    assert "nao-ha" in cliente.post(f"/api/estudio/projetos/{id}/mudar", json={"mudancas": [{"faz": "tirar", "id": "nao-ha"}]}).json()["detail"]
    ruim = cliente.patch(f"/api/estudio/projetos/{id}", json={"ajustes": {"zoom": 9}})
    assert ruim.status_code == 422 and projetos.achar(id).ajustes == {}
    assert cliente.patch(f"/api/estudio/projetos/{id}", json={"formato": "1:1"}).json()["em_dia"] is False


def test_arquivo_que_nao_e_video_e_recusado_pelo_nome_dele_e_nao_deixa_resto(painel):
    cliente = painel()
    novo = cliente.post("/api/estudio/projetos", json={"skill": "fala-com-legenda", "nome": "x"}).json()
    resposta = cliente.put(f"/api/estudio/projetos/{novo['id']}/midias", params={"nome": "férias.mp4"}, content=b"nada disso")
    assert resposta.status_code == 422 and "férias.mp4" in resposta.json()["detail"]
    assert not (projetos.achar(novo["id"]).pasta / ".recebendo").exists()


@pytest.mark.parametrize("nome", ["projeto.json", "../segredo.txt", "midias/../projeto.json", "midias/outro.mp4", ".pedacos/a.h264"])
def test_so_os_arquivos_do_video_sao_servidos(painel, video, nome):
    cliente = painel()
    id = _com_video(cliente, video)
    assert cliente.get(f"/api/estudio/projetos/{id}/arquivo/midias/gravacao.mp4").content == video
    assert cliente.get(f"/api/estudio/projetos/{id}/arquivo/{nome.replace('..', '%2e%2e')}").status_code == 404


def test_o_trabalho_mostra_o_andamento_termina_e_trava_as_mudancas(painel, video):
    processo = Processo(["  procurando rostos (x.mp4)...", "  desenhando: 48%"], segurar=True)
    cliente = painel(processo)
    id = _com_video(cliente, video)
    assert cliente.post(f"/api/estudio/projetos/{id}/fazer/agora", json={"faz": "video"}).status_code == 202
    fim = time.monotonic() + 5
    while (visto := cliente.get(f"/api/estudio/projetos/{id}/andamento").json())["etapa"] != "desenhando":
        assert time.monotonic() < fim
        time.sleep(0.01)
    assert 0.4 < visto["quanto"] < 0.7
    assert cliente.post(f"/api/estudio/projetos/{id}/fazer/agora", json={"faz": "previa"}).status_code == 409
    assert cliente.patch(f"/api/estudio/projetos/{id}", json={"nome": "outro"}).status_code == 409
    processo.solto.set()
    assert _esperar(cliente, id, "pronto")["quanto"] == 1.0
    assert processo.comandos == [["criar", "--projeto", id, "--json"]]


def test_parar_guarda_o_que_ha_e_o_painel_que_fechou_diz_que_parou(painel, video):
    processo = Processo(segurar=True)
    cliente = painel(processo)
    id = _com_video(cliente, video)
    cliente.post(f"/api/estudio/projetos/{id}/fazer/agora", json={"faz": "versoes", "presets": ["aula", "cinema"]})
    fim = time.monotonic() + 5
    while not processo.comandos:
        assert time.monotonic() < fim
        time.sleep(0.01)
    assert (projetos.achar(id).pasta / trabalhos.ARQUIVO).is_file()
    # Outro painel, aberto depois de o primeiro cair no meio: só o arquivo conta a história.
    assert "fechou antes" in painel().get(f"/api/estudio/projetos/{id}/andamento").json()["mensagem"]
    cliente.post(f"/api/estudio/projetos/{id}/fazer/parar")
    assert "guardado" in _esperar(cliente, id, "parado")["mensagem"]
    assert processo.comandos[0][-6:] == ["--versao", "aula", "--versao", "cinema", "--versoes", "2"]


def test_sem_o_material_o_trabalho_nem_comeca(painel):
    cliente = painel()
    novo = cliente.post("/api/estudio/projetos", json={"skill": "fala-com-legenda", "nome": "x"}).json()
    resposta = cliente.post(f"/api/estudio/projetos/{novo['id']}/fazer/agora", json={"faz": "proposta"})
    assert resposta.status_code == 422 and "Vídeo com fala" in resposta.json()["detail"]


def test_outro_video_com_os_mesmos_arquivos(painel, video):
    cliente = painel()
    id = _com_video(cliente, video)
    novo = cliente.post(f"/api/estudio/projetos/{id}/aproveitar", json={"skill": "fala-com-legenda", "nome": "Outro", "preset": "cinema"})
    assert novo.status_code == 201 and novo.json()["preset"] == "cinema" and novo.json()["materiais"][0]["nome"] == "gravação.mp4"
    assert cliente.post(f"/api/estudio/projetos/{id}/aproveitar", json={"skill": "fala-com-legenda", "usar": "video"}).status_code == 422
    assert len(cliente.get("/api/estudio/projetos").json()) == 2


def test_apagar_leva_para_a_lixeira_e_da_para_voltar(painel, video):
    cliente = painel()
    id = _com_video(cliente, video)
    apagado = cliente.delete(f"/api/estudio/projetos/{id}").json()
    assert cliente.get("/api/estudio/projetos").json() == [] and Path(apagado["lixeira"]).is_dir()
    assert cliente.post(f"/api/estudio/lixeira/{apagado['voltar']}/voltar").json()["id"] == id
    assert len(cliente.get("/api/estudio/projetos").json()) == 1
