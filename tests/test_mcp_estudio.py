"""O Estúdio pela conversa: escolher a Skill, mandar os arquivos, responder, olhar, mudar e exportar."""

import inspect
import json

import pytest

pytest.importorskip("pydantic")

from esteira import caminhos, cli  # noqa: E402
from esteira.estudio import analise, projeto as projetos, proposta  # noqa: E402
from esteira.mcp_estudio import FERRAMENTAS_DO_ESTUDIO  # noqa: E402
from esteira.mcp_producao import Trabalhos  # noqa: E402
from esteira.mcp_servidor import ErroFerramenta, Ferramentas  # noqa: E402
from esteira.midia import executar_ffmpeg  # noqa: E402
from tests.test_mcp_producao import Computador  # noqa: E402


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    arquivo = tmp_path_factory.mktemp("g") / "fala.mp4"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=4", "-f", "lavfi", "-i", "sine=200:d=4", "-c:v", "libx264",
                     "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(arquivo)])
    return arquivo


@pytest.fixture
def servidor(tmp_path, monkeypatch):
    base = tmp_path / "estudio"
    monkeypatch.setattr(projetos, "base", lambda: base)
    monkeypatch.setattr(caminhos, "MUSICAS", tmp_path / "musicas")
    palavras = [{"texto": t, "inicio": 0.4 + k * 0.4, "fim": 0.7 + k * 0.4} for k, t in enumerate("Uma ideia muda o seu dia.".split())]
    medidas = {"fala": {"idioma": "pt", "palavras": palavras}, "silencios": {"silencios": []}, "volume": {"lufs": -20.0}}
    monkeypatch.setattr(proposta, "analisar", lambda *a, **k: analise.como_analise(medidas))
    (tmp_path / "2 - Cortes").mkdir()

    def criar(*saidas):
        computador = Computador(*saidas)
        f = Ferramentas(tmp_path / "2 - Cortes", tmp_path, trabalhos=Trabalhos(computador))
        f.computador = computador
        return f

    return criar


def _lidas(f):
    return [cli.criar_parser().parse_args(linha) for linha in f.computador.linhas]


def test_escolhe_a_skill_e_comeca_com_os_arquivos(servidor, video):
    f = servidor({"estado": "previa", "projeto": "meu-video", "pasta": "C:/x/meu-video", "arquivo": "C:/x/previa.mp4", "segundos": 9.5})
    assert any(s["id"] == "fala-com-legenda" for s in f.tipos_de_video())
    assert f.tipos_de_video("fala-com-legenda")["presets"]
    r = f.criar_video("fala-com-legenda", [str(video)], nome="Meu vídeo", ajustes={"barra": True}, pedido="--confirmar")
    assert r["estado"] == "previa" and r["projeto"] == "meu-video" and "ver_video" in r["proximo"]
    [lida] = _lidas(f)
    assert (lida.skill, lida.arquivos, lida.previa, lida.motor) == ("fala-com-legenda", [str(video)], True, "sessao")
    assert lida.ajuste == ["barra=true"] and lida.pedido == "--confirmar"


def test_arquivo_que_nao_e_midia_e_skill_que_nao_existe_nao_comecam(servidor, tmp_path):
    f = servidor()
    segredo = tmp_path / "senhas.txt"
    segredo.write_text("x", "utf-8")
    for caminho in (str(segredo), "fala.mp4", str(tmp_path / "nao-ha.mp4")):
        with pytest.raises(ErroFerramenta, match="caminho completo"):
            f.criar_video("fala-com-legenda", [caminho])
    with pytest.raises(ErroFerramenta, match="tipos_de_video"):
        f.criar_video("--projeto")
    assert f.computador.linhas == []


def test_um_video_novo_a_partir_de_outro(servidor, video):
    p = projetos.criar("fala-com-legenda", "Meu vídeo", [video])
    f = servidor()
    f.criar_video("fala-com-legenda", a_partir_de=p.id, usar="video", preset="aula")
    [lida] = _lidas(f)
    assert (lida.projeto, lida.em, lida.usar, lida.preset, lida.skill) == (p.id, "fala-com-legenda", "video", "aula", None)
    with pytest.raises(ErroFerramenta, match="material"):
        f.criar_video("fala-com-legenda", a_partir_de=p.id, usar="tudo")


def test_a_resposta_continua_o_mesmo_video_sem_criar_outro(servidor, video):
    p = projetos.criar("fala-com-legenda", "Meu vídeo", [video])
    (p.pasta / "agente").mkdir()
    pedido = p.pasta / "agente" / "proposta.pedido.md"
    pedido.write_text("Escolha as partes.", "utf-8")
    espera = {"estado": "esperando", "projeto": p.id, "pasta": str(p.pasta), "perguntas": [{"pedido": str(pedido), "resposta": "x"}]}
    f = servidor(espera, {"estado": "previa", "projeto": p.id, "pasta": str(p.pasta)})
    r = f.criar_video("fala-com-legenda", [str(video)])
    assert r["perguntas"] == ["proposta"] and r["episodio"] == p.id
    assert f.responder(p.id, "proposta", {"partes": [[0, 3]]})["estado"] == "previa"
    assert json.loads((p.pasta / "agente" / "proposta.resposta.json").read_text("utf-8")) == {"partes": [[0, 3]]}
    segunda = _lidas(f)[1]
    assert segunda.projeto == p.id and segunda.skill is None and segunda.previa


def test_ver_e_mudar_o_que_esta_na_linha_do_tempo(servidor, video):
    p = projetos.criar("fala-com-legenda", "Meu vídeo", [video])
    f = servidor()
    with pytest.raises(ErroFerramenta):
        f.ver_video(p.id)
    proposta.propor(p)
    ficha, folha = f.ver_video(p.id)
    itens = json.loads(ficha)["itens"] if isinstance(ficha, str) else ficha.get("conteudo", ficha)["itens"]
    tela = next(i for i in itens if i["tipo"] == "legenda")
    assert folha[:2] == b"\xff\xd8"
    f.mudar_video(p.id, [{"faz": "mudar", "id": tela["id"], "campos": {"texto": "Outra"}}], desfazer=1)
    f.andamento(esperar=5)
    f.exportar_video(p.id)
    mudar, exportar = _lidas(f)
    assert json.loads(mudar.mudar[0])[0]["id"] == tela["id"] and mudar.desfazer == 1 and mudar.previa
    assert exportar.projeto == p.id and not exportar.previa
    with pytest.raises(ErroFerramenta, match="o que mudar"):
        f.mudar_video(p.id)
    with pytest.raises(ErroFerramenta, match="Estúdio"):
        f.exportar_video("../fora")


def test_nenhuma_ferramenta_do_estudio_publica_apaga_ou_forca():
    proibidos = {"confirmar", "forcar", "apagar", "publicar", "dono"}
    for nome, _, _ in FERRAMENTAS_DO_ESTUDIO:
        assert not set(inspect.signature(getattr(Ferramentas, nome)).parameters) & proibidos, nome
