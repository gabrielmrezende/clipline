"""A tarefa que procura episódio novo, em cada sistema: os textos, os comandos e o script sem janela. Nada vai ao sistema."""

import dataclasses
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

from esteira.publicar import tarefa
from esteira.publicar.agendador import Execucao, aplicar, onde_esta, plano_desinstalar, plano_instalar
from esteira.publicar.tarefa import VIGIAR
from tests.test_publicar_tarefa import AUTOMACAO, PYTHON, SEM_SYSTEMD, Sistema

COM_PATH = dataclasses.replace(VIGIAR, ambiente=(("PATH", "/home/ana/.local/bin:/usr/bin"),))
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sem_janela.pyw"


def test_windows_uma_tarefa_de_hora_em_hora_sem_janela_e_sem_pedir_administrador():
    plano = plano_instalar("windows", Path("C:/A b/py.exe"), Path("C:/A b"), "Meu Canal", Path("C:/casa"), Sistema(),
                           trabalho=VIGIAR)
    [passo] = plano.passos  # criar a "ao entrar" (ONLOGON) pede administrador
    assert passo.comando[:9] == ["schtasks", "/Create", "/F", "/TN", "Meu Canal - vigiar", "/SC", "MINUTE", "/MO", "60"]
    linha = passo.comando[-1].replace("\\", "/")
    assert linha == '"C:/A b/pythonw.exe" "C:/A b/scripts/sem_janela.pyw" vigiar'
    [tirar] = plano_desinstalar("windows", "Meu Canal", Path("C:/casa"), Sistema(), trabalho=VIGIAR).passos
    assert tirar.comando == ["schtasks", "/Delete", "/F", "/TN", "Meu Canal - vigiar"]


def test_systemd_leva_o_path_do_terminal_e_nao_mexe_na_de_publicar(tmp_path):
    sistema = Sistema()
    aplicar(plano_instalar("linux", PYTHON, AUTOMACAO, "Meu Canal", tmp_path, sistema), sistema)
    aplicar(plano_instalar("linux", PYTHON, AUTOMACAO, "Meu Canal", tmp_path, sistema, trabalho=COM_PATH), sistema)
    pasta = tmp_path / ".config" / "systemd" / "user"
    servico, timer = ((pasta / f"meu-canal-vigiar.{x}").read_text("utf-8") for x in ("service", "timer"))
    assert 'Environment="PATH=/home/ana/.local/bin:/usr/bin"\nExecStart="' in servico and "-m esteira vigiar\n" in servico
    assert "OnUnitActiveSec=60min\n" in timer and "Unit=meu-canal-vigiar.service\n" in timer
    assert onde_esta("linux", "Meu Canal", tmp_path, sistema, VIGIAR) == "systemd"
    aplicar(plano_desinstalar("linux", "Meu Canal", tmp_path, sistema, trabalho=VIGIAR), sistema)
    assert sorted(p.name for p in pasta.iterdir()) == ["meu-canal-publicar.service", "meu-canal-publicar.timer"]


def test_cron_de_hora_em_hora_e_as_duas_tarefas_convivem():
    atual = tarefa.crontab_com("", PYTHON, AUTOMACAO, "Meu Canal")
    sistema = Sistema({**SEM_SYSTEMD, "crontab -l": Execucao(0, atual)})
    [passo] = plano_instalar("linux", PYTHON, AUTOMACAO, "Meu Canal", Path("/casa"), sistema, trabalho=COM_PATH).passos
    assert passo.entrada.startswith(atual)
    linhas = passo.entrada.removeprefix(atual).splitlines()
    comando = f"cd {AUTOMACAO} && PATH=/home/ana/.local/bin:/usr/bin {PYTHON} -m esteira vigiar >/dev/null"
    assert linhas == [f"17 * * * * {comando} # clipline: meu-canal-vigiar", f"@reboot {comando} # clipline: meu-canal-vigiar"]
    assert tarefa.crontab_sem(passo.entrada, "Meu Canal", VIGIAR) == atual


def test_launchd_com_o_path_e_de_hora_em_hora(tmp_path):
    plano = plano_instalar("launchd", PYTHON, AUTOMACAO, "Meu Canal", tmp_path, Sistema(), uid=501, trabalho=COM_PATH)
    dados = plistlib.loads(plano.passos[0].conteudo.encode("utf-8"))
    assert plano.passos[0].gravar.name == "clipline.meu-canal.vigiar.plist"
    assert dados["ProgramArguments"] == [str(PYTHON), "-m", "esteira", "vigiar"] and dados["StartInterval"] == 3600
    assert dados["EnvironmentVariables"] == {"PATH": "/home/ana/.local/bin:/usr/bin"}


@pytest.mark.parametrize("sistema, resposta, esperado", [
    ("windows", {"schtasks /Query": Execucao(0)}, "windows"), ("windows", {"schtasks /Query": Execucao(1)}, None),
    ("launchd", {}, None), ("linux", {"crontab -l": Execucao(0, "# clipline: meu-canal-vigiar\n")}, "cron"),
    ("linux", {"crontab -l": Execucao(0, "# clipline: meu-canal-publicar\n")}, None)])
def test_onde_esta(tmp_path, sistema, resposta, esperado):
    assert onde_esta(sistema, "Meu Canal", tmp_path, Sistema(resposta), VIGIAR) == esperado


def test_o_script_roda_na_pasta_certa_guarda_a_saida_e_devolve_o_codigo(tmp_path):
    """De outra pasta, como o Agendador do Windows faz."""
    raiz, longe = tmp_path / "Automação b", tmp_path / "longe"
    for pasta in (raiz / "scripts", raiz / "esteira", longe):
        pasta.mkdir(parents=True)
    shutil.copy(SCRIPT, raiz / "scripts")
    (raiz / "esteira" / "__init__.py").write_text("", "utf-8")
    (raiz / "esteira" / "__main__.py").write_text(
        "import os, sys\nopen('onde.txt', 'w').write(' '.join(sys.argv[1:]))\nprint('motivo')\nsys.exit(7)\n", "utf-8")
    feito = subprocess.run([sys.executable, str(raiz / "scripts" / SCRIPT.name), "vigiar"], cwd=longe, check=False)
    assert feito.returncode == 7
    assert (raiz / "onde.txt").read_text() == "vigiar"
    assert (raiz / "logs" / "vigiar-ultima-rodada.log").read_text().strip() == "motivo"
