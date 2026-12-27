"""Põe um atalho do painel na área de trabalho (Windows e macOS).

    python scripts/criar_atalho.py [--pasta <onde pôr>]
"""

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ABRIR = REPO / "scripts" / "abrir_painel.py"
ICONE = REPO / "docs" / "marca" / "clipline" / "png" / "favicon.ico"
# Os caminhos vão por variável de ambiente: assim acento, espaço ou aspa no nome da pasta não quebram o comando.
CRIAR_LNK = """
$ErrorActionPreference = 'Stop'
$pasta = $env:CLIPLINE_ATALHO_PASTA
if (-not $pasta) { $pasta = [Environment]::GetFolderPath('Desktop') }
$atalho = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $pasta 'Clipline.lnk'))
$atalho.TargetPath = $env:CLIPLINE_ATALHO_PYTHON
$atalho.Arguments = '"' + $env:CLIPLINE_ATALHO_SCRIPT + '"'
$atalho.WorkingDirectory = $env:CLIPLINE_ATALHO_REPO
$atalho.IconLocation = $env:CLIPLINE_ATALHO_ICONE
$atalho.Description = 'Abre o painel do Clipline no navegador'
$atalho.WindowStyle = 7
$atalho.Save()
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Write-Output $atalho.FullName
"""


def no_windows(pasta: Path | None, python: str) -> Path:
    ambiente = {**os.environ, "CLIPLINE_ATALHO_PASTA": str(pasta or ""), "CLIPLINE_ATALHO_PYTHON": python,
                "CLIPLINE_ATALHO_SCRIPT": str(ABRIR), "CLIPLINE_ATALHO_REPO": str(REPO), "CLIPLINE_ATALHO_ICONE": str(ICONE)}
    saida = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", CRIAR_LNK], env=ambiente,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if saida.returncode != 0:
        raise OSError(saida.stderr.strip()[-300:] or "o Windows não criou o atalho")
    return Path(saida.stdout.strip())


def no_mac(pasta: Path | None, python: str) -> Path:
    destino = (pasta or Path.home() / "Desktop") / "Clipline.command"
    destino.write_text(f"#!/bin/sh\ncd {shlex.quote(str(REPO))} && exec {shlex.quote(python)} {shlex.quote(str(ABRIR))}\n",
                       "utf-8", newline="\n")
    destino.chmod(0o755)
    return destino


def criar(pasta: Path | None = None, sistema: str = sys.platform, python: str = sys.executable) -> Path | None:
    """O atalho criado; None: neste sistema não há um jeito que valha para todo mundo."""
    if sistema == "win32":
        return no_windows(pasta, python)
    return no_mac(pasta, python) if sistema == "darwin" else None


def principal(argv: list[str] | None = None) -> int:
    opcoes = argparse.ArgumentParser(description="Atalho do painel na área de trabalho.")
    opcoes.add_argument("--pasta", type=Path)
    try:
        feito = criar(opcoes.parse_args(argv).pasta)
    except (OSError, subprocess.TimeoutExpired) as erro:
        print(f"Não deu para criar o atalho: {erro}", file=sys.stderr)
        return 1
    print(f"Atalho criado: {feito}" if feito else "Atalho só no Windows e no macOS.")
    return 0


if __name__ == "__main__":
    for saida in (sys.stdout, sys.stderr):  # os acentos, também quando a saída vai para um arquivo ou um agente
        saida.reconfigure(encoding="utf-8")
    sys.exit(principal())
