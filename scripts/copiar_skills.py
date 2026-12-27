"""Copia skills/ (a fonte) para onde cada agente procura: .claude/skills (Claude Code) e .agents/skills (Codex).

    python scripts/copiar_skills.py             copia
    python scripts/copiar_skills.py --conferir  só diz se as cópias estão iguais (código 1 se não)

São cópias, e não links simbólicos, porque o Windows só cria link com permissão especial. Mude sempre em skills/.
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FONTE = RAIZ / "skills"
DESTINOS = (RAIZ / ".claude" / "skills", RAIZ / ".agents" / "skills")


def _arquivos(pasta: Path) -> dict[str, bytes]:
    """Caminho relativo e conteúdo, com o fim de linha igual em qualquer computador."""
    if not pasta.is_dir():
        return {}
    return {a.relative_to(pasta).as_posix(): a.read_bytes().replace(b"\r\n", b"\n") for a in sorted(pasta.rglob("*")) if a.is_file()}


def diferencas(fonte: Path = FONTE, destinos: tuple[Path, ...] = DESTINOS) -> list[str]:
    certos, achadas = _arquivos(fonte), []
    for destino in destinos:
        copia = _arquivos(destino)
        nome = "/".join(destino.parts[-2:])
        achadas += [f"{nome}/{a}: falta" for a in certos if a not in copia]
        achadas += [f"{nome}/{a}: diferente de skills/{a}" for a in certos if a in copia and copia[a] != certos[a]]
        achadas += [f"{nome}/{a}: não existe em skills/" for a in copia if a not in certos]
    return achadas


def copiar(fonte: Path = FONTE, destinos: tuple[Path, ...] = DESTINOS) -> list[str]:
    """Copia o que falta ou mudou. O que só existe na cópia não é apagado: devolve a lista, para alguém decidir."""
    certos = _arquivos(fonte)
    for destino in destinos:
        copia = _arquivos(destino)
        for caminho, dados in certos.items():
            if copia.get(caminho) != dados:
                (destino / caminho).parent.mkdir(parents=True, exist_ok=True)
                (destino / caminho).write_bytes(dados)
    return diferencas(fonte, destinos)


def principal(argumentos: list[str]) -> int:
    sobras = diferencas() if "--conferir" in argumentos else copiar()
    for linha in sobras:
        print(linha)
    if sobras:
        print("Rode: python scripts/copiar_skills.py" if "--conferir" in argumentos else "Apague à mão o que não existe mais em skills/.")
    else:
        print("As cópias das skills estão iguais a skills/.")
    return 1 if sobras else 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
