"""docs/comandos.md traz todo comando e toda opção da CLI."""
import argparse
import re
from pathlib import Path

import pytest

from esteira.cli import criar_parser

PAGINA = Path(__file__).resolve().parents[1] / "docs/comandos.md"
TEXTO = re.sub(r"<!--.*?-->", "", PAGINA.read_text("utf-8"), flags=re.S)


def comandos(parser: argparse.ArgumentParser, antes: str = "") -> dict[str, argparse.ArgumentParser]:
    """{"publicar agendar": o parser dele}. Um apelido (`iniciar`) fica de fora: é o mesmo parser do nome principal."""
    saida = {}
    for acao in parser._actions:
        if isinstance(acao, argparse._SubParsersAction):
            for nome, filho in acao.choices.items():
                if filho not in saida.values():
                    saida |= {f"{antes}{nome}": filho, **comandos(filho, f"{antes}{nome} ")}
    return saida


def onde_fala_dele(nome: str) -> str:
    """As linhas que começam pelo comando e a seção dele, para uma opção não valer por estar no texto de outro."""
    ultimo = re.escape(nome.split()[-1])
    linhas = re.findall(rf"^(?:\||\*\*).*`(?:{re.escape(nome)}|{ultimo})(?![\w-]).*(?:\n(?![\n|*#]).*)*", TEXTO, re.M)
    secao = re.search(rf"^\*\*`{re.escape(nome)}`\*\*.*?(?=^\*\*`|^## )", TEXTO, re.S | re.M)
    return "\n".join([*linhas, secao[0] if secao else ""])


@pytest.mark.parametrize("nome", COMANDOS := comandos(criar_parser()))
def test_comando_e_opcoes_estao_na_documentacao(nome):
    assert re.search(rf"`{re.escape(nome)}(?![\w-])", TEXTO), f"falta o comando {nome}"
    trecho = onde_fala_dele(nome)
    opcoes = [o for acao in COMANDOS[nome]._actions for o in acao.option_strings if o.startswith("--") and o != "--help"]
    assert not [o for o in opcoes if not re.search(rf"{o}(?![\w-])", trecho)]
