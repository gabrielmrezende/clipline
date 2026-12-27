"""`clipline limpar`: quanto espaço os arquivos que o Clipline refaz sozinho estão ocupando, e como liberar.

Só entra aqui o que nasce de novo quando for preciso: memórias de busca, pedaços de vídeo já montados e versões de comparação.
Nada da pessoa, nenhum vídeo pronto e nenhum modelo baixado está na lista."""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from esteira import caminhos


@dataclass(frozen=True)
class Sobra:
    nome: str  # para a pessoa
    pasta: Path
    volta: str  # o que acontece depois de apagar
    bytes: int


def _tamanho(pasta: Path) -> int:
    total = 0
    for arquivo in pasta.rglob("*"):
        try:
            total += arquivo.stat().st_size if arquivo.is_file() else 0
        except OSError:
            continue
    return total


def achar() -> list[Sobra]:
    """Da maior para a menor."""
    from esteira.estudio import entrega, projeto as projetos, renderizar

    lugares = [(f"memória de {p.name}", p, "a próxima busca demora um pouco mais")
               for p in sorted((caminhos.AUTOMACAO / ".cache").glob("*")) if p.is_dir()]
    for p in projetos.todos():
        nome = p.nome or p.id
        lugares += [(f"pedaços montados de {nome}", p.pasta / renderizar.PASTA_DOS_PEDACOS, "a próxima montagem deste vídeo recomeça do zero"),
                    (f"versões para comparar de {nome}", p.pasta / entrega.VERSOES, "é preciso pedir as versões de novo")]
    achadas = [Sobra(nome, pasta, volta, _tamanho(pasta)) for nome, pasta, volta in lugares if pasta.is_dir() and not pasta.is_symlink()]
    return sorted((s for s in achadas if s.bytes), key=lambda s: -s.bytes)


def apagar(sobras: list[Sobra]) -> list[str]:
    """Os nomes do que não deu para apagar (aberto em outro programa)."""
    ficaram = []
    for sobra in sobras:
        try:
            shutil.rmtree(sobra.pasta)
        except OSError:
            ficaram.append(sobra.nome)
    return ficaram


def _mb(quanto: int) -> str:
    return f"{quanto / 1e9:.1f} GB" if quanto >= 1e9 else f"{quanto / 1e6:.0f} MB" if quanto >= 1e6 else "menos de 1 MB"


def do_terminal(args) -> int:
    sobras = achar()
    total = sum(s.bytes for s in sobras)
    if args.json:
        print(json.dumps({"bytes": total, "sobras": [{"nome": s.nome, "pasta": str(s.pasta), "bytes": s.bytes, "volta": s.volta} for s in sobras]},
                         ensure_ascii=False, indent=2))
        return 0
    if not sobras:
        print("Nada para limpar.")
        return 0
    for s in sobras:
        print(f"{_mb(s.bytes):>15}  {s.nome}: {s.volta}")
    if not args.confirmar:
        print(f"\nDá para liberar {_mb(total)}. Nada foi apagado. Para apagar: clipline limpar --confirmar")
        return 0
    ficaram = apagar(sobras)
    print(f"\nLiberei {_mb(total - sum(s.bytes for s in sobras if s.nome in ficaram))}.")
    for nome in ficaram:
        print(f"  não deu para apagar {nome}: está aberto em outro programa")
    return 0
