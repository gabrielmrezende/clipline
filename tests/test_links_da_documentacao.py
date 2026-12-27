"""Todo link relativo e toda âncora dos READMEs e de docs/ levam a algum lugar, e os dois READMEs andam juntos."""
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

import pytest

RAIZ = Path(__file__).resolve().parents[1]
PAGINAS = sorted([
    *RAIZ.glob("*.md"),
    *(p for p in (RAIZ / "docs").rglob("*.md") if not {"especificacoes", "planos"} & set(p.parts)),
])
COMENTARIO = re.compile(r"<!--.*?-->", re.S)
CERCA = re.compile(r"^( *)(```|~~~).*?^\1\2[ \t]*$", re.S | re.M)
CODIGO = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)", re.S)
LINK = re.compile(r"\]\(\s*<?([^()\s<>]+(?:\([^()\s]*\)[^()\s<>]*)*)>?(?:\s+\"[^\"]*\")?\s*\)")
ATRIBUTO = re.compile(r"(?:href|src|srcset)=\"([^\"]+)\"")
TITULO = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.M)
MODELO_DE_ISSUE = re.compile(r"/clipline/issues/new\?template=([\w.-]+)")
PENDENTE = re.compile(r"<!-- pendente: (\S+) -->")


def _texto(pagina: Path) -> str:
    return pagina.read_text("utf-8")


def _visivel(texto: str) -> str:
    """O que a página mostra: sem comentário e sem código, que têm exemplos de link que não são links."""
    return COMENTARIO.sub("", CODIGO.sub("", CERCA.sub("", texto)))


def links(texto: str) -> list[str]:
    visivel = _visivel(texto)
    return LINK.findall(visivel) + ATRIBUTO.findall(visivel)


def ancoras(texto: str) -> set[str]:
    """As âncoras que o GitHub cria: minúsculas, sem pontuação, espaço vira hífen, repetida ganha número."""
    vistas: dict[str, int] = {}
    saida = set(re.findall(r"(?:id|name)=\"([^\"]+)\"", texto))
    for titulo in TITULO.findall(COMENTARIO.sub("", CERCA.sub("", texto))):
        limpo = re.sub(r"<[^>]+>", "", re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", titulo)).lower()
        base = "".join(c for c in limpo if c in " -_" or unicodedata.category(c)[0] in "LNM").strip().replace(" ", "-")
        repetida = vistas.get(base, 0)
        vistas[base] = repetida + 1
        saida.add(f"{base}-{repetida}" if repetida else base)
    return saida


def _existe(caminho: Path) -> bool:
    """Confere também maiúsculas e minúsculas: o Windows perdoa, o GitHub não."""
    if not caminho.is_relative_to(RAIZ):
        return False
    atual = RAIZ
    for parte in caminho.relative_to(RAIZ).parts:
        if not atual.is_dir() or parte not in os.listdir(atual):
            return False
        atual /= parte
    return True


def problema(pagina: Path, link: str) -> str | None:
    if re.match(r"[a-z][a-z0-9+.-]*:", link, re.I):
        modelo = MODELO_DE_ISSUE.search(link)
        falta = modelo and not _existe(RAIZ / ".github/ISSUE_TEMPLATE" / modelo[1])
        return f"o modelo de issue {modelo[1]} não existe" if falta else None
    caminho, _, ancora = unquote(link).partition("#")
    alvo = Path(os.path.normpath(pagina.parent / caminho)) if caminho else pagina
    if not _existe(alvo):
        return f"{link}: o arquivo não existe"
    if ancora and alvo.suffix == ".md" and ancora not in ancoras(_texto(alvo)):
        return f"{link}: a âncora não existe"
    return None


@pytest.mark.parametrize("pagina", PAGINAS, ids=lambda p: p.relative_to(RAIZ).as_posix())
def test_links_da_pagina(pagina):
    erros = [e for e in (problema(pagina, link) for link in links(_texto(pagina))) if e]
    assert not erros, "\n".join(erros)


def test_o_teste_ve_os_links_e_as_ancoras_quebradas(tmp_path):
    exemplo = "[a](nao-existe.md) [b](README.md#nada) `[c](exemplo.md)` <!-- [d](some.md) -->\n<img src=\"foto.webp\">"
    assert links(exemplo) == ["nao-existe.md", "README.md#nada", "foto.webp"]
    assert [bool(problema(RAIZ / "README.md", link)) for link in links(exemplo)] == [True, True, True]
    assert problema(RAIZ / "README.md", "readme.md")  # no GitHub, maiúscula conta
    assert ancoras("# O que o `git` não traz: já!\n## Fim\n## Fim\n") == {"o-que-o-git-não-traz-já", "fim", "fim-1"}


def test_os_dois_readmes_tem_as_mesmas_partes():
    ingles, portugues = (_texto(RAIZ / nome) for nome in ("README.md", "README.pt-BR.md"))
    assert set(PENDENTE.findall(ingles)) == set(PENDENTE.findall(portugues))
    for contar in (TITULO.findall, lambda t: [x for x in links(t) if x.startswith("docs/") and "#" not in x]):
        assert len(contar(ingles)) == len(contar(portugues))


@pytest.mark.parametrize("nome", ["README.md", "README.pt-BR.md"])
def test_readme_nao_mostra_o_que_ainda_nao_foi_medido(nome):
    assert "TODO-MEDIR" not in COMENTARIO.sub("", _texto(RAIZ / nome))
