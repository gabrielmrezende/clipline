"""Roda um comando do clipline sem abrir janela no Windows: a tarefa agendada chama isto pelo pythonw.

    pythonw scripts/sem_janela.pyw vigiar

O pythonw não tem console, e cada ffmpeg que ele chamasse abriria uma janela. Por isso o trabalho roda num python.exe com
um console invisível, que os programas chamados por ele herdam. O que o comando escreve na tela fica em
logs/<comando>-ultima-rodada.log, trocado a cada rodada: é onde está o motivo quando ele nem chega a abrir o log dele.
"""

import subprocess
import sys
from pathlib import Path


def principal(argumentos: list[str]) -> int:
    raiz = Path(__file__).resolve().parent.parent
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    logs = raiz / "logs"
    logs.mkdir(exist_ok=True)
    with open(logs / f"{argumentos[0]}-ultima-rodada.log", "wb") as saida:
        return subprocess.run(
            [str(python), "-m", "esteira", *argumentos], cwd=raiz, stdin=subprocess.DEVNULL, stdout=saida,
            stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False).returncode


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
