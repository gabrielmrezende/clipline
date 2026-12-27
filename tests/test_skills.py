"""As skills valem para os dois agentes: uma fonte, cópias iguais, cabeçalho que os dois leem e comandos que existem."""

import importlib.util
import json
import re
import tomllib
from pathlib import Path

import pytest

from esteira import cli, escolha, julgamento

RAIZ = Path(__file__).resolve().parents[1]
SKILLS = sorted(p.parent for p in (RAIZ / "skills").glob("*/SKILL.md"))
NOMES = {
    "editar-video", "preparar-ambiente", "aprender-estilo", "escolher-cortes", "gancho-e-ritmo", "momentos-de-imagem",
    "legenda-e-som", "conferir-corte", "textos-e-calendario", "criar-video",
}


def _copiador():
    spec = importlib.util.spec_from_file_location("copiar_skills", RAIZ / "scripts" / "copiar_skills.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_as_copias_estao_iguais_a_fonte():
    assert _copiador().diferencas() == [], "rode: python scripts/copiar_skills.py"


def test_o_copiador_acusa_falta_mudanca_e_sobra(tmp_path):
    m, fonte, destino = _copiador(), tmp_path / "skills", tmp_path / ".agents" / "skills"
    (fonte / "a").mkdir(parents=True)
    (fonte / "a" / "SKILL.md").write_bytes(b"um\n")
    (destino / "velha").mkdir(parents=True)
    (destino / "velha" / "SKILL.md").write_bytes(b"x")
    assert m.diferencas(fonte, (destino,)) == [".agents/skills/a/SKILL.md: falta", ".agents/skills/velha/SKILL.md: não existe em skills/"]
    assert m.copiar(fonte, (destino,)) == [".agents/skills/velha/SKILL.md: não existe em skills/"]
    (destino / "a" / "SKILL.md").write_bytes(b"um\r\n")
    assert len(m.diferencas(fonte, (destino,))) == 1  # fim de linha do Windows não conta como diferença
    (destino / "a" / "SKILL.md").write_bytes(b"dois\n")
    assert ".agents/skills/a/SKILL.md: diferente de skills/a/SKILL.md" in m.diferencas(fonte, (destino,))


def test_as_skills_e_a_operacao_dizem_o_mesmo_que_o_automatico():
    imagens = (RAIZ / "skills" / "momentos-de-imagem" / "SKILL.md").read_text("utf-8")
    operacao = (RAIZ / "docs" / "operacao.md").read_text("utf-8")
    for texto in (imagens, operacao):
        assert f"no máximo {julgamento.MAXIMO_DE_MOMENTOS} momentos" in texto.lower() and "nenhum" in texto
    assert f"de nenhum a {julgamento.MAXIMO_DE_MOMENTOS}" in escolha.texto_dos_momentos(60, "", "", julgamento.MAXIMO_DE_MOMENTOS)
    corte = {"numero": 1, "titulo": "t", "inicio": 0, "fim": 60, "clima": "leve"}
    escolhidos = julgamento.Escolhidos([corte], [{"notas": dict.fromkeys(julgamento.CRITERIOS, 8)}], [])
    campos = [linha.split(":")[0] for linha in julgamento.texto_dos_candidatos(escolhidos).splitlines() if ": " in linha]
    for onde in (operacao, (RAIZ / "skills" / "escolher-cortes" / "SKILL.md").read_text("utf-8")):
        assert [c for c in campos if f"\n{c}: " not in onde] == []
    assert "código 3" in (RAIZ / "skills" / "editar-video" / "SKILL.md").read_text("utf-8").split("## Mudar um corte pronto")[1]


@pytest.mark.parametrize("pasta", SKILLS, ids=lambda p: p.name)
def test_cabecalho_e_links(pasta):
    texto = (pasta / "SKILL.md").read_text("utf-8")
    cabecalho = dict(linha.split(": ", 1) for linha in texto.split("---")[1].strip().splitlines())
    assert set(cabecalho) == {"name", "description"} and cabecalho["name"] == pasta.name
    # ": " e " #" quebrariam o YAML sem aspas; 1024 é o limite dos dois agentes.
    assert 80 < len(cabecalho["description"]) <= 1024 and ": " not in cabecalho["description"] and " #" not in cabecalho["description"]
    assert "Use when the user says" in cabecalho["description"]
    assert len(texto.splitlines()) <= 120
    for link in re.findall(r"\]\((?!https?:)([^)]+)\)", texto):
        assert (pasta / link).is_file(), link
    for doc in re.findall(r"`((?:docs|modelos|travas|scripts)/[\w./-]+\.\w+)`", texto):
        assert (RAIZ / doc).is_file(), doc


def test_o_agents_cita_todas():
    regras = (RAIZ / "AGENTS.md").read_text("utf-8")
    assert {p.name for p in SKILLS} == NOMES and all(f"`{n}`" in regras for n in NOMES)
    assert "@AGENTS.md" in (RAIZ / "CLAUDE.md").read_text("utf-8")


def test_os_comandos_citados_existem():
    existentes = set(cli.criar_parser()._subparsers._group_actions[0].choices)
    for arquivo in [*(RAIZ / "skills").rglob("*.md"), RAIZ / "AGENTS.md"]:
        for comando in re.findall(r"(?:`|^)esteira ([a-z][a-z-]+)\b", arquivo.read_text("utf-8")):
            assert comando in existentes, f"{arquivo.name}: esteira {comando}"


def test_os_pedidos_ao_modelo_levam_as_skills():
    assert "Escolher os cortes" in julgamento.ler_skill("escolher-cortes")
    assert julgamento.ler_skill("gancho-e-ritmo/references/ganchos.md").startswith("# Ganchos")
    assert julgamento.ler_skill("nao-existe") == ""


def test_plugins_dos_dois_agentes():
    versao = tomllib.loads((RAIZ / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    for arquivo in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        dados = json.loads((RAIZ / arquivo).read_text("utf-8"))
        assert (dados["name"], dados["version"], dados["license"]) == ("clipline", versao, "MIT")
    claude = json.loads((RAIZ / ".claude-plugin/marketplace.json").read_text("utf-8"))
    codex = json.loads((RAIZ / ".agents/plugins/marketplace.json").read_text("utf-8"))
    assert claude["plugins"][0]["source"] == "./" and codex["plugins"][0]["source"] == {"source": "local", "path": "./"}


def test_travas_no_codex():
    gancho = json.loads((RAIZ / ".codex/hooks.json").read_text("utf-8"))["hooks"]["PreToolUse"][0]
    comando = gancho["hooks"][0]
    assert re.fullmatch(gancho["matcher"], "Bash") and re.fullmatch(gancho["matcher"], "apply_patch")
    for linha in (comando["command"], comando["commandWindows"].replace("\\", "/")):
        assert (RAIZ / linha.split()[1]).is_file()
