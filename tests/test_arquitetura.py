"""Todo módulo da esteira aparece na tabela de docs/arquitetura.md."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def test_todo_modulo_esta_na_tabela():
    pagina = (RAIZ / "docs/arquitetura.md").read_text("utf-8")
    modulos = [m.name for m in (RAIZ / "esteira").glob("*.py") if not m.name.startswith("__")]
    assert [m for m in modulos if f"`{m}`" not in pagina] == []
