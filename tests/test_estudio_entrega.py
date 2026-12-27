"""Do projeto ao vídeo pronto, pelo mesmo caminho do terminal: prévia, exportação, conferência, versões e comandos."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from esteira import caminhos, cli, estudio_comandos
from esteira.estudio import analise, entrega, operacoes, preferencias, projeto as projetos, proposta, renderizar
from esteira.estudio.linha import Linha, Trilha, Visual, impressao
from esteira.midia import executar_ffmpeg, sondar


@pytest.fixture(scope="module")
def gravacao(tmp_path_factory) -> Path:
    arquivo = tmp_path_factory.mktemp("g") / "aula.mp4"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=6", "-f", "lavfi", "-i", "sine=200:d=6",
                     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(arquivo)])
    return arquivo


@pytest.fixture
def estudio(tmp_path, monkeypatch):
    """Uma pasta só para o teste, com a análise já feita e sem agente."""
    palavras = [{"texto": t, "inicio": 0.4 + k * 0.4, "fim": 0.7 + k * 0.4} for k, t in enumerate("Uma ideia simples muda o seu dia.".split())]
    medidas = {"fala": {"idioma": "pt", "palavras": palavras}, "silencios": {"silencios": []}, "volume": {"lufs": -20.0}}
    monkeypatch.setattr(proposta, "analisar", lambda *a, **k: analise.como_analise(medidas))
    monkeypatch.setattr(caminhos, "MUSICAS", tmp_path / "musicas")
    monkeypatch.setattr(projetos, "base", lambda: tmp_path / "estudio")
    monkeypatch.setattr(renderizar, "FINAL", replace(renderizar.FINAL, escala=0.25, preparo="ultrafast"))
    monkeypatch.setattr(renderizar, "PREVIA", replace(renderizar.PREVIA, escala=0.25, preparo="ultrafast"))
    monkeypatch.setattr(renderizar, "_operarios", lambda quantos: 1)
    return tmp_path / "estudio"


def _comando(capsys, *argumentos: str) -> tuple[int, dict]:
    codigo = cli.principal(["criar", *argumentos, "--motor", "nenhum", "--json"])
    return codigo, json.loads(capsys.readouterr().out)


def test_do_arquivo_ao_video_num_comando_e_o_ajuste_continua(estudio, gravacao, capsys, monkeypatch):
    # A escala menor é só para o teste andar depressa: a conferência compara com o tamanho que saiu.
    original = entrega.conferir
    monkeypatch.setattr(entrega, "conferir", lambda arquivo, linha: original(arquivo, replace(linha, largura=270, altura=480)))
    codigo, visto = _comando(capsys, "fala-com-legenda", str(gravacao), "--preset", "aula")
    assert (codigo, visto["estado"], visto["projeto"]) == (0, "pronto", "aula")
    assert [a for a in visto["achados"] if a["nivel"] == "erro"] == []
    pasta = Path(visto["pasta"])
    assert sondar(pasta / "video.mp4").largura == 270
    assert (pasta / "capa.jpg").stat().st_size > 1000 and not (pasta / "creditos.txt").exists()
    p = projetos.achar("aula")
    assert entrega.pronto(p)["atual"] is True

    tela = next(i for t, i in proposta.atual(p)[0].itens("texto") if t.papel == "legenda")
    mudanca = json.dumps({"faz": "mudar", "id": tela.id, "campos": {"texto": "outro texto"}})
    codigo, visto = _comando(capsys, "--projeto", "aula", "--mudar", mudanca, "--previa")
    assert (codigo, visto["estado"]) == (0, "previa")
    assert entrega.pronto(p)["atual"] is False  # o vídeo exportado é de antes da mudança
    _comando(capsys, "--projeto", "aula", "--desfazer", "1", "--so-proposta")
    assert entrega.pronto(p)["atual"] is True
    assert [v["projeto"] for v in preferencias.ler()["fala-com-legenda"]] == ["aula"]


def test_mudar_o_pedido_refaz_a_proposta_e_o_mesmo_pedido_nao(estudio, gravacao, capsys):
    _comando(capsys, "fala-com-legenda", str(gravacao), "--so-proposta")
    p = projetos.achar("aula")
    assert proposta.em_dia(p)
    antes = (p.pasta / projetos.PROPOSTA).stat().st_mtime_ns
    _comando(capsys, "--projeto", "aula", "--so-proposta")
    assert (p.pasta / projetos.PROPOSTA).stat().st_mtime_ns == antes
    _, visto = _comando(capsys, "--projeto", "aula", "--ajuste", "legenda=nenhuma", "--so-proposta")
    assert not [d for d in visto["decisoes"] if d["tipo"] == "legenda"]
    assert projetos.achar("aula").ajustes == {"legenda": "nenhuma"}
    _, visto = _comando(capsys, "--projeto", "aula", "--outra", "--so-proposta")
    assert any("sempre a mesma" in a for a in visto["avisos"])


def test_as_versoes_mudam_so_o_preset_e_nao_mexem_na_proposta(estudio, gravacao, capsys):
    _comando(capsys, "fala-com-legenda", str(gravacao), "--so-proposta", "--preset", "energia")
    p = projetos.achar("aula")
    antes = impressao(proposta.atual(p)[0])
    codigo, visto = _comando(capsys, "--projeto", "aula", "--versoes", "2", "--versao", "energia", "--versao", "cinema")
    assert codigo == 0 and [v["preset"] for v in visto["versoes"]] == ["energia", "cinema"]
    assert all(Path(v["arquivo"]).is_file() for v in visto["versoes"])
    assert impressao(proposta.atual(p)[0]) == antes and projetos.achar("aula").preset == "energia"


@pytest.mark.parametrize(("argumentos", "frase"), [
    (("nao-existe", "x.mp4"), "nao-existe"), (("fala-com-legenda", "sumiu.mp4"), "não achei o arquivo"),
    (("--projeto", "nunca-existiu"), "não achei um projeto"), ((), "diga a Skill"),
])
def test_pedido_errado_diz_o_que_fazer(estudio, capsys, argumentos, frase):
    codigo = cli.principal(["criar", *argumentos, "--motor", "nenhum", "--json"])
    lido = capsys.readouterr()
    assert codigo == 1 and frase in lido.err and json.loads(lido.out)["estado"] == "erro"


def test_o_mesmo_papel_pode_vir_varias_vezes():
    assert estudio_comandos._em_pares(["apoio=a.jpg", "apoio=b=c.jpg"], "--papel") == [("apoio", "a.jpg"), ("apoio", "b=c.jpg")]
    assert estudio_comandos._pares(["cor=quente", "cor=frio"], "--ajuste") == {"cor": "frio"}


def test_a_pergunta_da_sessao_sai_com_codigo_3_e_o_mesmo_comando_continua(estudio, gravacao, capsys):
    codigo = cli.principal(["criar", "fala-com-legenda", str(gravacao), "--motor", "sessao", "--json", "--so-proposta"])
    visto = json.loads(capsys.readouterr().out)
    assert (codigo, visto["estado"]) == (3, "esperando")
    resposta = Path(visto["perguntas"][0]["resposta"])
    resposta.write_text(json.dumps({"partes": [[0.3, 3.2]], "gancho": "Mude o seu dia", "fortes": [], "motivo": "a ideia inteira"}), "utf-8")
    codigo = cli.principal(["criar", "--projeto", visto["projeto"], "--motor", "sessao", "--json", "--so-proposta"])
    visto = json.loads(capsys.readouterr().out)
    assert codigo == 0 and visto["origem"] == "agente da sessão"


def test_a_conferencia_do_video_pronto_acha_o_que_esta_errado(tmp_path):
    linha = Linha(largura=320, altura=180, fps=30, duracao=60, trilhas=(
        Trilha("v", "visual", "principal", (Visual("a", 0, 60, cor_lisa="#FF0000", volume_db=0.0),)),))
    preto = tmp_path / "preto.mp4"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(preto)])
    ditos = " | ".join(a.mensagem for a in entrega.conferir(preto, linha))
    assert "3.00 s" in ditos and "sem som" in ditos and "tela fica preta" in ditos
    (tmp_path / "x.mp4").write_bytes(b"nada")
    assert entrega.conferir(tmp_path / "x.mp4", linha)[0].nivel == "erro"


def test_as_skills_saem_em_json_para_o_agente(capsys):
    assert cli.principal(["skills", "fala-com-legenda", "--json"]) == 0
    visto = json.loads(capsys.readouterr().out)
    assert visto["entradas"][0]["papel"] == "principal" and len(visto["presets"]) == 4
    assert estudio_comandos._valor("sim") is True and estudio_comandos._valor("0.2") == 0.2 and estudio_comandos._valor("#FFF") == "#FFF"
    assert operacoes.de_pedido({"faz": "tirar", "id": "x"}).id == "x"
