"""Gera o zip de uma versão, com o painel já pronto: quem instala por ele não precisa do git nem do Node.

    python scripts/gerar_zip.py [--saida dist]

Leva o que está no último commit (mudança sem commit fica de fora, com aviso) e o build do painel, feito aqui se
faltar. Nada é publicado.
"""

import argparse
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import painel_web

REPO = painel_web.REPO


def _git(*argumentos: str) -> str:
    return subprocess.run(["git", *argumentos], cwd=REPO, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def versao() -> str:
    return tomllib.loads((REPO / "pyproject.toml").read_text("utf-8"))["project"]["version"]


def acrescentar_painel(arquivo: Path, prefixo: str, estatico: Path = painel_web.ESTATICO) -> int:
    """Põe o build no zip. Devolve quantos arquivos entraram."""
    arquivos = sorted(a for a in estatico.rglob("*") if a.is_file())
    with zipfile.ZipFile(arquivo, "a", zipfile.ZIP_DEFLATED) as pacote:
        for a in arquivos:
            pacote.write(a, f"{prefixo}esteira/painel/estatico/{a.relative_to(estatico).as_posix()}")
    return len(arquivos)


def gerar(saida: Path) -> Path:
    if not painel_web.em_dia() and not painel_web.construir():
        raise SystemExit("O zip não foi gerado: falta o build do painel.")
    if _git("status", "--porcelain", "--untracked-files=no").strip():
        print("Aviso: há mudanças sem commit, e elas não entram no zip.", file=sys.stderr)
    saida.mkdir(parents=True, exist_ok=True)
    nome = f"clipline-{versao()}"
    destino, temporario = saida / f"{nome}.zip", saida / f"{nome}.zip.tmp"
    _git("-c", "core.autocrlf=false", "archive", "--format=zip", f"--prefix={nome}/", "-o", str(temporario.resolve()), "HEAD")
    acrescentar_painel(temporario, f"{nome}/")
    temporario.replace(destino)
    return destino


def principal(argv: list[str] | None = None) -> int:
    opcoes = argparse.ArgumentParser(description="Zip de uma versão, com o painel pronto.")
    opcoes.add_argument("--saida", type=Path, default=REPO / "dist")
    destino = gerar(opcoes.parse_args(argv).saida)
    print(f"{destino} ({destino.stat().st_size / 1_000_000:.1f} MB)")
    return 0


if __name__ == "__main__":
    for saida in (sys.stdout, sys.stderr):  # os acentos, também quando a saída vai para um arquivo ou um agente
        saida.reconfigure(encoding="utf-8")
    sys.exit(principal())
