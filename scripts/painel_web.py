"""O build do painel (painel-web/ vira esteira/painel/estatico/) e se ele ainda vale para o código que está aqui.

O instalador usa isto para dispensar o Node quando o painel já vem pronto, como no zip de uma versão. A marca é o
resumo dos arquivos de painel-web/: depois de um git pull que muda o painel, ela deixa de bater e o build é refeito.

    python scripts/painel_web.py --conferir    # código 0: pronto e em dia; 1: precisa do build
    python scripts/painel_web.py               # faz o build (npm ci e npm run build) e grava a marca
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FONTE = REPO / "painel-web"
ESTATICO = REPO / "esteira" / "painel" / "estatico"
MARCA = "fonte.txt"
# O que entra no build. Testes e saídas ficam de fora: mudá-los não muda o painel.
ENTRADAS = ("index.html", "package-lock.json", "package.json", "tsconfig.json", "vite.config.ts", "public", "src")


def resumo(fonte: Path = FONTE) -> str:
    """Igual no Windows e no Linux: o fim de linha que o git troca não conta."""
    soma = hashlib.sha256()
    arquivos = [a for nome in ENTRADAS for a in ([fonte / nome] if (fonte / nome).is_file() else (fonte / nome).rglob("*"))]
    for arquivo in sorted((a for a in arquivos if a.is_file() and ".test." not in a.name),
                          key=lambda a: a.relative_to(fonte).as_posix()):
        soma.update(arquivo.relative_to(fonte).as_posix().encode("utf-8"))
        soma.update(arquivo.read_bytes().replace(b"\r\n", b"\n"))
    return soma.hexdigest()


def existe(estatico: Path = ESTATICO) -> bool:
    return (estatico / "index.html").is_file()


def em_dia(fonte: Path = FONTE, estatico: Path = ESTATICO) -> bool:
    try:
        return existe(estatico) and (estatico / MARCA).read_text("utf-8").strip() == resumo(fonte)
    except OSError:
        return False


def construir(rodar=subprocess.run) -> bool:
    npm = shutil.which("npm")
    if npm is None:
        print("Falta o npm, que vem com o Node.js 22.12 ou mais novo (nodejs.org).", file=sys.stderr)
        return False
    print("Montando o painel: leva cerca de um minuto, sem mostrar nada.", flush=True)
    for argumentos in (["ci", "--no-audit", "--no-fund"], ["run", "build"]):
        # O npm enche a tela de avisos em inglês: o que ele disse só interessa se falhar.
        feito = rodar([npm, *argumentos], cwd=FONTE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                      encoding="utf-8", errors="replace")
        if feito.returncode != 0:
            print(f"{feito.stdout}\nFalhou: npm {' '.join(argumentos)}", file=sys.stderr)
            return False
    (ESTATICO / MARCA).write_text(resumo(FONTE) + "\n", "utf-8", newline="\n")
    return True


def principal(argv: list[str] | None = None) -> int:
    opcoes = argparse.ArgumentParser(description="Build do painel.")
    opcoes.add_argument("--conferir", action="store_true", help="só diz se o build existe e está em dia")
    if opcoes.parse_args(argv).conferir:
        return 0 if em_dia() else 1
    return 0 if construir() else 1


if __name__ == "__main__":
    for saida in (sys.stdout, sys.stderr):  # os acentos, também quando a saída vai para um arquivo ou um agente
        saida.reconfigure(encoding="utf-8")
    sys.exit(principal())
