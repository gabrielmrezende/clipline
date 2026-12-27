"""O motor do julgamento: escolha, comandos sem ferramentas, conferência, resposta guardada e modo sessão."""

import json
import sys

import pytest

from esteira import motor
from esteira.agente import ErroAgente
from esteira.motor import Motor, Pendente, Pergunta


@pytest.fixture
def episodio(tmp_path):
    pasta = tmp_path / "ep"
    pasta.mkdir()
    return pasta


def _tem(*nomes):
    return lambda nome: f"C:/{nome}.cmd" if nome in nomes else None


def test_escolha_do_motor():
    assert motor.escolher("codex", "claude", {}, _tem("codex")) == "codex"
    assert motor.escolher("", "claude", {"CLAUDECODE": "1"}, _tem("claude")) == "claude"
    assert motor.escolher("", "", {"CLAUDECODE": "1"}, _tem("claude")) == "sessao"
    assert motor.escolher("", "", {"CODEX_THREAD_ID": "x"}, _tem()) == "sessao"
    assert motor.escolher("", "", {}, _tem("codex")) == "codex"
    assert motor.escolher("", "", {}, _tem("codex", "claude")) == "claude"
    with pytest.raises(ErroAgente, match="Claude Code nem o Codex"):
        motor.escolher("", "", {}, _tem())
    with pytest.raises(ErroAgente, match="não está instalado"):
        motor.escolher("claude", "", {}, _tem())
    with pytest.raises(ErroAgente, match="desconhecido"):
        motor.escolher("gpt", "", {}, _tem())


def test_nenhum_motor_recebe_ferramenta_que_grava(tmp_path):
    claude = motor.comando_claude("", False)
    assert claude[claude.index("--tools") + 1] == "" and "--strict-mcp-config" in claude
    codex = motor.comando_codex("gpt-x", [tmp_path / "a.jpg"], tmp_path / "s.txt")
    assert codex[codex.index("--sandbox") + 1] == "read-only" and "--ignore-user-config" in codex
    assert codex[-1] == "-" and codex[codex.index("-i") + 1].endswith("a.jpg") and "gpt-x" in codex
    assert not any("bypass" in parte or "danger" in parte for parte in claude + codex)


def test_imagem_vai_na_mensagem_do_claude(tmp_path, episodio):
    foto = tmp_path / "folha.jpg"
    foto.write_bytes(b"\xff\xd8jpg")
    recebido = []

    def executar(comando, entrada, pasta):
        recebido.append((comando, entrada))
        assert list(pasta.iterdir()) == []
        return '{"type":"system"}\n' + json.dumps({"type": "result", "is_error": False, "result": '{"foto": 1}'}) + "\n"

    dados = Motor("claude", executar=executar).perguntar(episodio, Pergunta("fotos", "Qual?", (foto,)), lambda d: [])
    assert dados == {"foto": 1}
    comando, entrada = recebido[0]
    conteudo = json.loads(entrada)["message"]["content"]
    assert [c["type"] for c in conteudo] == ["text", "image"] and "stream-json" in comando


def test_codex_responde_pelo_arquivo(episodio):
    def executar(comando, entrada, pasta):
        with open(comando[comando.index("-o") + 1], "w", encoding="utf-8") as f:
            f.write('```json\n{"ok": "sim, é"}\n```')
        return "conversa no stdout"

    assert Motor("codex", executar=executar).perguntar(episodio, Pergunta("x", "?"), lambda d: []) == {"ok": "sim, é"}


def test_resposta_guardada_nao_pergunta_de_novo_e_pergunta_nova_pergunta(episodio):
    chamadas = []

    def executar(comando, entrada, pasta):
        chamadas.append(entrada)
        return json.dumps({"type": "result", "result": json.dumps({"n": len(chamadas)})})

    m = Motor("claude", executar=executar)
    assert m.perguntar(episodio, Pergunta("x", "A?"), lambda d: []) == {"n": 1}
    assert m.perguntar(episodio, Pergunta("x", "A?"), lambda d: []) == {"n": 1}
    assert m.perguntar(episodio, Pergunta("x", "B?"), lambda d: []) == {"n": 2}
    assert len(chamadas) == 2


def test_recusa_volta_com_o_motivo_e_desiste_na_segunda(episodio):
    entradas = []

    def executar(comando, entrada, pasta):
        entradas.append(entrada)
        return json.dumps({"type": "result", "result": json.dumps({"n": len(entradas)})})

    m = Motor("claude", executar=executar)
    assert m.perguntar(episodio, Pergunta("x", "A?"), lambda d: [] if d["n"] == 2 else ["n errado"]) == {"n": 2}
    assert "n errado" not in entradas[0] and "- n errado" in entradas[1]
    with pytest.raises(ErroAgente, match="nunca serve"):
        m.perguntar(episodio, Pergunta("y", "A?"), lambda d: ["nunca serve"])
    assert not (episodio / "agente" / "y.resposta.json").exists()


def test_modo_sessao_pede_por_arquivo_confere_e_recusa(episodio):
    m, pergunta = Motor("sessao"), Pergunta("cortes", "Escolha.")

    def conferir(dados):
        return [] if dados.get("cortes") else ["faltam os cortes"]

    with pytest.raises(Pendente) as espera:
        m.perguntar(episodio, pergunta, conferir)
    assert espera.value.pedido.read_text("utf-8") == "Escolha.\n"
    espera.value.resposta.write_text("{}", "utf-8")
    with pytest.raises(Pendente):
        m.perguntar(episodio, pergunta, conferir)
    assert "- faltam os cortes" in espera.value.pedido.read_text("utf-8")
    assert not espera.value.resposta.exists() and (episodio / "agente" / "cortes.recusada.json").exists()
    espera.value.resposta.write_text('\ufeff{"cortes": [1]}', "utf-8")  # o PowerShell 5 grava com BOM
    assert m.perguntar(episodio, pergunta, conferir) == {"cortes": [1]}


def test_executar_usa_o_caminho_completo_e_explica_o_erro(tmp_path, monkeypatch):
    monkeypatch.setattr(motor.shutil, "which", lambda nome: sys.executable)
    assert motor.executar(["x", "-c", "import sys; print(sys.stdin.read().upper())"], "olá", tmp_path).strip() == "OLÁ" \
        or sys.platform == "win32"  # sem PYTHONUTF8 o Python filho do Windows lê o stdin em cp1252
    with pytest.raises(ErroAgente, match="Not logged in"):
        motor.executar(["x", "-c", "print('Not logged in'); raise SystemExit(1)"], "", tmp_path)
    monkeypatch.setattr(motor.shutil, "which", lambda nome: None)
    with pytest.raises(ErroAgente, match="não está instalado"):
        motor.executar(["claude"], "", tmp_path)


def test_erro_do_claude_no_envelope():
    with pytest.raises(ErroAgente, match="limite"):
        motor.resposta_do_claude(json.dumps({"type": "result", "is_error": True, "result": "limite de uso"}))
