"""As frases que o painel traduz são as que a esteira escreve.

A tela em inglês reconhece cada frase pelo texto em português (`painel-web/src/servidor.ts`). Se uma mudar aqui, ela volta
a aparecer em português lá: mude o `servidor.ts` e o exemplo em `dados_servidor.json` junto."""

import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
EXEMPLOS = json.loads((Path(__file__).parent / "dados_servidor.json").read_text("utf-8"))
CODIGO = "\n".join(p.read_text("utf-8") for p in (RAIZ / "esteira").rglob("*.py"))


@pytest.mark.parametrize("frase, trecho", EXEMPLOS)
def test_o_servidor_ainda_escreve_assim(frase: str, trecho: str):
    assert trecho in CODIGO, f"{frase!r} mudou no servidor: acerte o painel-web/src/servidor.ts e o dados_servidor.json"
