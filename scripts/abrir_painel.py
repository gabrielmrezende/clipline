"""Abre o painel e o navegador nele. É o que o atalho da área de trabalho roda.

Se o painel já está aberto, só abre outra aba. Fechar esta janela desliga o painel.
"""

import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PORTA = 8765
ESPERA = 60.0  # segundos; a primeira abertura depois de instalar demora mais


def no_ar(porta: int = PORTA) -> bool:
    """É o painel do clipline que responde nessa porta? Outro programa na mesma porta não conta."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/", timeout=3) as resposta:
            return b"<title>clipline" in resposta.read(4000).lower()
    except OSError:
        return False


def abrir_quando_responder(porta: int, espera: float = ESPERA, abrir=webbrowser.open) -> bool:
    limite = time.monotonic() + espera
    while time.monotonic() < limite:
        if no_ar(porta):
            abrir(f"http://127.0.0.1:{porta}/")
            return True
        time.sleep(0.5)
    return False


def principal(rodar=subprocess.run, porta: int = PORTA) -> int:
    if no_ar(porta):
        webbrowser.open(f"http://127.0.0.1:{porta}/")
        return 0
    print("Abrindo o painel do Clipline. Deixe esta janela aberta: fechar desliga o painel.", flush=True)
    threading.Thread(target=abrir_quando_responder, args=(porta,), daemon=True).start()
    codigo = rodar([sys.executable, "-m", "esteira", "painel", "--porta", str(porta)], cwd=REPO).returncode
    if codigo != 0 and os.name == "nt" and sys.stdin.isatty():
        input("O painel não abriu. Copie a mensagem acima e aperte Enter para fechar.")
    return codigo


if __name__ == "__main__":
    for saida in (sys.stdout, sys.stderr):  # os acentos, também quando a saída vai para um arquivo ou um agente
        saida.reconfigure(encoding="utf-8")
    try:
        sys.exit(principal())
    except KeyboardInterrupt:
        sys.exit(0)
