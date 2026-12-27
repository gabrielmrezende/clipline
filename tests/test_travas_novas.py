"""travas/travas.py, a fonte nova das travas: tudo o que a antiga nega, mais a escrita pelo terminal e o Codex."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests import test_travas_canal, test_travas_do_agente as antigas

FONTE = Path(__file__).resolve().parent.parent / "travas" / "travas.py"


def _carregar():
    spec = importlib.util.spec_from_file_location("travas_novas", FONTE)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


travas = _carregar()


def _shell(comando, ferramenta="Bash"):
    return travas.decidir({"tool_name": ferramenta, "tool_input": {"command": comando}})


def _casos(teste):
    return next(m.args[1] for m in teste.pytestmark if m.name == "parametrize")


@pytest.mark.parametrize("comando", _casos(antigas.test_nega_o_que_e_do_dono))
def test_continua_negando_o_que_a_antiga_nega(comando):
    assert _shell(comando) and _shell(comando, "PowerShell")


@pytest.mark.parametrize("comando", _casos(antigas.test_deixa_o_trabalho_normal))
def test_continua_deixando_o_trabalho_normal(comando):
    assert _shell(comando) is None


@pytest.mark.parametrize("caminho", _casos(antigas.test_nega_escrita_em_arquivo_protegido) + [
    "clipline.toml", "C:/Canal/Automacao/.codex/hooks.json", ".codex/config.toml", ".env.local",
    "C:/Canal/2 - Cortes/vigia.json"])
def test_edicao_direta(caminho):
    assert travas.decidir({"tool_name": "Edit", "tool_input": {"file_path": caminho}})
    patch = f"*** Begin Patch\n*** Update File: {caminho}\n@@\n-a\n+b\n*** End Patch"
    assert travas.decidir({"tool_name": "apply_patch", "tool_input": {"command": patch}})


@pytest.mark.parametrize("comando", [
    "echo 'canais = []' >> clipline.toml",
    'echo x > "C:/Canal/Automacao/clipline.toml"',
    "sed -i 's/false/true/' clipline.toml",
    "sed -i.bak 's/a/b/' .claude/hooks/travas.py",
    "perl -pi -e 's/a/b/' clipline.toml",
    "echo x | tee -a ./clipline.toml",
    "cp /tmp/novo.toml clipline.toml",
    "cat clipline.toml && rm -f clipline.toml",
    "mv clipline.toml velho.toml",
    "rm .claude/hooks/travas.py",
    "rm -rf .claude/hooks",
    "git checkout HEAD~3 -- .claude/hooks/travas.py",
    "cat > clipline.toml <<'EOF'\n[automatico]\nEOF",
    "python -c \"open('clipline.toml','a').write('x')\"",
    "python - <<'EOF'\nfrom pathlib import Path\nPath('clipline.toml').write_text('x')\nEOF",
    "node -e \"require('fs').writeFileSync('.claude/settings.json','{}')\"",
    'echo {} > "2 - Cortes/Ep/postagens.json"',
    "echo '{}' > '2 - Cortes/Ep/01-x/trabalho/aprovado.json'",
    "echo auto > publicacao.json",
    "echo CHAVE=1 >> .env",
    "truncate -s 0 .codex/hooks.json",
    "tee 'x/video-final/a.mp4' < corte.mp4",
    "echo {} > '2 - Cortes/vigia.json'",
    "python -c \"open('../2 - Cortes/vigia.json','w').write('{}')\"",
])
def test_nega_escrever_pelo_bash(comando):
    assert _shell(comando), comando


@pytest.mark.parametrize("comando", [
    "Set-Content clipline.toml 'x'",
    "Add-Content -Path .\\clipline.toml -Value 'canais = []'",
    "'x' | Out-File -Append clipline.toml",
    "'x' >> .\\clipline.toml",
    "Copy-Item novo.toml clipline.toml",
    "Copy-Item travas\\travas.py .claude\\hooks\\travas.py",
    "Clear-Content .claude\\settings.json",
    "(Get-Content clipline.toml) -replace 'false','true' | Set-Content clipline.toml",
    "[IO.File]::WriteAllText('clipline.toml', 'x')",
    "New-Item -Force publicacao.json",
    "Remove-Item .claude\\settings.local.json",
])
def test_nega_escrever_pelo_powershell(comando):
    assert _shell(comando, "PowerShell"), comando


@pytest.mark.parametrize("comando", [
    "cat clipline.toml",
    "cat clipline.toml 2>/dev/null",
    "Get-Content clipline.toml 2>$null",
    "grep -n canais clipline.toml > /tmp/saida.txt",
    "cat clipline.toml && rm temporario.txt",
    "diff clipline.exemplo.toml clipline.toml",
    "sed -i 's/a/b/' clipline.exemplo.toml",
    "cp clipline.exemplo.toml docs/exemplo.toml",
    "cat .claude/hooks/travas.py | head -20",
    "python -c \"print(open('clipline.toml').read())\"",
    "git diff .claude/settings.json",
    "python -m esteira fazer https://youtu.be/abcdefghijk",
    'python -m esteira refazer "x" --numero 1 "mais curto"',
    "python -m pytest tests/test_x.py > saida.txt",
    "git commit -m 'explica o clipline.toml'",
])
def test_ler_e_trabalhar_continua_livre(comando):
    assert _shell(comando) is None and _shell(comando, "PowerShell") is None


@pytest.mark.parametrize("comando", [
    "python -m esteira vigiar --ligar",
    "python -m esteira vigiar --ligar --confirmar",
    ".venv\\Scripts\\clipline.exe vigiar --confirmar --desligar",
    "clipline vigiar --desl",
])
def test_so_o_dono_liga_a_vigia(comando):
    assert _shell(comando) and _shell(comando, "PowerShell")


@pytest.mark.parametrize("comando", ["python -m esteira vigiar", "cat '2 - Cortes/vigia.json'", "python -m esteira vigiar --help"])
def test_a_rodada_da_vigia_e_ler_o_que_ela_sabe_continuam_livres(comando):
    assert _shell(comando) is None and _shell(comando, "PowerShell") is None


def test_patch_do_codex_no_trabalho_normal():
    patch = "*** Begin Patch\n*** Update File: esteira/fazer.py\n@@\n-clipline.toml\n+b\n*** Add File: docs/novo.md\n+x\n*** End Patch"
    assert travas.decidir({"tool_name": "apply_patch", "tool_input": {"command": patch}}) is None
    assert travas.decidir({"tool_name": "apply_patch", "tool_input": {
        "command": "*** Update File: a.py\n*** Move to: x/video-final/a.mp4"}})


def test_pasta_de_programas_do_canal(monkeypatch):
    novo = _carregar()
    novo.proteger_pasta_de_programas("Gravações")
    assert novo.decidir({"tool_name": "Bash", "tool_input": {"command": "rm 'Gravações/ep.mp4'"}})
    assert novo.decidir({"tool_name": "Write", "tool_input": {"file_path": "C:/c/Gravações/ep.mp4"}})
    assert test_travas_canal  # a versão instalada tem os testes dela


def test_acha_o_projeto_nas_duas_pastas():
    raiz = FONTE.parent.parent
    assert travas.raiz_do_projeto(FONTE) == raiz
    assert travas.raiz_do_projeto(raiz / ".claude" / "hooks" / "travas.py") == raiz


@pytest.mark.parametrize("entrada", [b"{", b"[]", b"\xff"])
def test_falha_fechada(entrada):
    saida = subprocess.run([sys.executable, str(FONTE)], input=entrada, capture_output=True, check=True).stdout
    assert json.loads(saida.decode("utf-8"))["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_doctor_avisa_quando_a_copia_do_claude_e_antiga(tmp_path):
    from esteira.diagnostico import _travas

    assert _travas(tmp_path) == []
    (tmp_path / "travas").mkdir()
    (tmp_path / ".claude" / "hooks").mkdir(parents=True)
    (tmp_path / "travas" / "travas.py").write_bytes(b"a\nb\n")
    assert _travas(tmp_path)[0].estado == "aviso"
    (tmp_path / ".claude" / "hooks" / "travas.py").write_bytes(b"velho\n")
    assert "Copy-Item" in _travas(tmp_path)[0].detalhe
    (tmp_path / ".claude" / "hooks" / "travas.py").write_bytes(b"a\r\nb\r\n")
    assert _travas(tmp_path)[0].estado == "ok"
