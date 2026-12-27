"""O leitor de opções de todos os comandos: só a palavra inteira vale."""

import argparse


class SemAbreviar(argparse.ArgumentParser):
    """O argparse aceita "--conf" no lugar de "--confirmar", e a trava do agente só conhece a palavra inteira.

    Os subcomandos herdam a classe do comando de cima, então basta usá-la na raiz."""

    def __init__(self, *args, **opcoes) -> None:
        super().__init__(*args, **{**opcoes, "allow_abbrev": False})
