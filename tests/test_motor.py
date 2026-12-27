"""O motor do julgamento: escolha, comandos sem ferramentas, conferência, resposta guardada e modo sessão."""

import json
import os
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
    for _ in range(2):  # rodar de novo sem responder não apaga o motivo
        with pytest.raises(Pendente) as recusa:
            m.perguntar(episodio, pergunta, conferir)
        assert recusa.value.motivo == "a resposta não passou na conferência: faltam os cortes"
        comeco = espera.value.pedido.read_text("utf-8").split("Escolha.")[0]
        assert "- faltam os cortes" in comeco and "cortes.recusada.json" in comeco
    assert not espera.value.resposta.exists() and (episodio / "agente" / "cortes.recusada.json").exists()
    espera.value.resposta.write_text('\ufeff{"cortes": [1]}', "utf-8")  # o PowerShell 5 grava com BOM
    assert m.perguntar(episodio, pergunta, conferir) == {"cortes": [1]}


def test_executar_usa_o_caminho_completo_e_explica_o_erro(tmp_path, monkeypatch):
    monkeypatch.setattr(motor.shutil, "which", lambda nome: sys.executable)
    assert motor.executar(["x", "-c", "import sys; print(sys.stdin.read().upper())"], "olá", tmp_path).strip() == "OLÁ" \
        or sys.platform == "win32"  # sem PYTHONUTF8 o Python filho do Windows lê o stdin em cp1252
    with pytest.raises(ErroAgente, match="Not logged in"):
        motor.executar(["x", "-c", "print('Not logged in'); raise SystemExit(1)"], "", tmp_path)
    with pytest.raises(ErroAgente, match="Entre na sua conta.*rode python"):
        motor.executar(["x", "-c", "print('Not logged in'); raise SystemExit(1)"], "", tmp_path)
    monkeypatch.setattr(motor.shutil, "which", lambda nome: None)
    monkeypatch.setattr(motor, "_fora_do_path", lambda nome: None)
    with pytest.raises(ErroAgente, match="não está instalado"):
        motor.executar(["claude"], "", tmp_path)


def test_o_agente_chamado_nao_herda_a_conversa_aberta(tmp_path, monkeypatch):
    monkeypatch.setattr(motor, "achar_programa", lambda nome: sys.executable)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_CHILD_SESSION", "1")
    saida = motor.executar(["claude", "-c", "import os; print([k for k in os.environ if k in ('CLAUDECODE', 'CLAUDE_CODE_CHILD_SESSION')])"], "", tmp_path)
    assert saida.strip() == "[]"


# --- achar o programa fora do PATH -------------------------------------------------------------------------------


def _instalar(casa, *partes):
    arquivo = casa.joinpath(*partes)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(b"")
    return arquivo


def test_acha_o_agente_onde_o_instalador_poe(tmp_path, monkeypatch):
    exe = ".exe" if sys.platform == "win32" else ""
    monkeypatch.setattr(motor.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(motor.shutil, "which", lambda nome: None)
    for nome in ("APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(nome, str(tmp_path / nome))
    existem = lambda nome: [p for p in motor.lugares_conhecidos(nome) if p.is_relative_to(tmp_path) and p.is_file()]  # noqa: E731
    assert existem("claude") == existem("codex") == []

    antiga = _instalar(tmp_path, ".vscode", "extensions", "anthropic.claude-code-1", "resources", "native-binary", f"claude{exe}")
    nova = _instalar(tmp_path, ".vscode", "extensions", "anthropic.claude-code-2", "resources", "native-binary", f"claude{exe}")
    os.utime(antiga, (1, 1))
    assert existem("claude") == [nova, antiga]
    do_terminal = _instalar(tmp_path, ".local", "bin", f"claude{exe}")
    assert motor.achar_programa("claude") == str(do_terminal)


def test_o_que_esta_no_path_vem_antes(monkeypatch):
    """Quem usa o Codex e tem o Claude só dentro do VS Code continua com o Codex."""
    monkeypatch.setattr(motor.shutil, "which", _tem("codex"))
    monkeypatch.setattr(motor, "_fora_do_path", _tem("claude"))
    assert motor.escolher("", "", {}) == "codex"
    monkeypatch.setattr(motor.shutil, "which", _tem())
    assert motor.escolher("", "", {}) == "claude"


def test_erro_do_claude_no_envelope():
    with pytest.raises(ErroAgente, match="limite"):
        motor.resposta_do_claude(json.dumps({"type": "result", "is_error": True, "result": "limite de uso"}))


# --- o pedido mudou: o que não mudou continua respondido ---------------------------------------------------------


def _fotos(regra="Escolha as fotos.", **itens):
    return Pergunta("01-fotos", "\n\n".join([regra, *itens.values()]), (), "fotos", itens)


def _confere(pergunta):
    return lambda dados: [f"item {i}: sem resposta" for i in pergunta.itens if i not in (dados.get("fotos") or {})]


def _perguntar(episodio, pergunta, m=None):
    return (m or Motor("sessao")).perguntar(episodio, pergunta, _confere(pergunta))


def _espera(episodio, pergunta):
    with pytest.raises(Pendente) as espera:
        _perguntar(episodio, pergunta)
    return espera.value


def test_a_foto_que_chega_atrasada_nao_joga_fora_o_que_ja_foi_respondido(episodio):
    p = _espera(episodio, _fotos(a="praça", b="rio"))
    p.resposta.write_text('{"fotos": {"a": 1, "b": 2}}', "utf-8")
    com_a_nova = _fotos(a="praça", b="rio", c="ponte")
    p = _espera(episodio, com_a_nova)
    assert p.motivo == "o pedido mudou; o que já foi respondido vale, falta só c"
    assert "Responda só estes: c." in p.pedido.read_text("utf-8").split("Escolha as fotos.")[0]
    assert _espera(episodio, com_a_nova).motivo == p.motivo  # de novo, sem responder: nada se perde
    p.resposta.write_text('{"fotos": {"c": 3}}', "utf-8")
    assert _perguntar(episodio, com_a_nova) == {"fotos": {"a": 1, "b": 2, "c": 3}}
    assert json.loads(p.resposta.read_text("utf-8")) == {"fotos": {"a": 1, "b": 2, "c": 3}}
    assert _perguntar(episodio, com_a_nova) == {"fotos": {"a": 1, "b": 2, "c": 3}}


def test_o_item_que_saiu_do_pedido_nao_faz_perguntar_de_novo(episodio):
    p = _espera(episodio, _fotos(a="praça", b="rio"))
    p.resposta.write_text('{"fotos": {"a": 1, "b": 2}}', "utf-8")
    assert _perguntar(episodio, _fotos(b="rio")) == {"fotos": {"b": 2}}


def test_resposta_ruim_que_nunca_foi_conferida_nao_passa_porque_o_pedido_mudou(episodio):
    p = _espera(episodio, _fotos(a="praça", b="rio"))
    p.resposta.write_text('{"fotos": {"a": 1, "b": "sim"}}', "utf-8")
    so_b = _fotos(b="rio")
    with pytest.raises(Pendente) as espera:
        Motor("sessao").perguntar(episodio, so_b, lambda d: [] if isinstance(d["fotos"].get("b"), int) else ["b precisa ser um número"])
    assert espera.value.motivo == "a resposta não passou na conferência: b precisa ser um número"
    assert "continua valendo" not in p.pedido.read_text("utf-8")


def test_item_que_mudou_e_regra_que_mudou_pedem_outra_resposta(episodio):
    p = _espera(episodio, _fotos(a="praça", b="rio"))
    p.resposta.write_text('{"fotos": {"a": 1, "b": 2}}', "utf-8")
    p = _espera(episodio, _fotos(a="praça", b="rio, com outra candidata"))
    assert p.motivo.endswith("falta só b")
    p.resposta.write_text('{"fotos": {"b": 9}}', "utf-8")
    assert _espera(episodio, _fotos("Agora com outra regra.", a="praça", b="rio")).motivo == motor.O_PEDIDO_MUDOU


def test_resposta_recusada_nao_conta_como_item_respondido(episodio):
    pergunta = _fotos(a="praça", b="rio")
    _espera(episodio, pergunta).resposta.write_text('{"fotos": {"a": 1}}', "utf-8")
    assert "item b: sem resposta" in _espera(episodio, pergunta).motivo
    com_a_nova = _fotos(a="praça", b="rio", c="ponte")
    assert _espera(episodio, com_a_nova).motivo == "" and "a, b, c" not in (episodio / "agente" / "01-fotos.pedido.md").read_text("utf-8")


def test_o_motor_automatico_tambem_so_responde_o_que_falta(episodio):
    respostas, entradas = [{"fotos": {"a": 1}}, {"fotos": {"b": 2}}], []

    def executar(comando, entrada, pasta):
        entradas.append(entrada)
        return json.dumps({"type": "result", "result": json.dumps(respostas[len(entradas) - 1])})

    m = Motor("claude", executar=executar)
    assert _perguntar(episodio, _fotos(a="praça"), m) == {"fotos": {"a": 1}}
    assert _perguntar(episodio, _fotos(a="praça", b="rio"), m) == {"fotos": {"a": 1, "b": 2}}
    assert "Responda só estes: b." in entradas[1] and len(entradas) == 2


def test_quem_espera_le_o_motivo_da_recusa(episodio):
    com, sem = (Pendente(c, episodio, episodio, m) for c, m in (("cortes", "falta x"), ("01-corte", "")))
    assert motor.quantas_esperam([sem]) == "1 pergunta espera a resposta do agente"
    assert motor.quantas_esperam([com, sem]) == "2 perguntas esperam a resposta do agente (cortes: falta x)"
