"""`clipline procurar "a frase"`: em que episódio e em que segundo alguém disse isso, e se já virou corte.

Lê as transcrições que já existem, sem internet e sem agente. A busca é pelas palavras, na ordem, sem ligar para acento nem
maiúscula. Um asterisco no fim (`impost*`) vale para as variações da palavra."""

import json
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from esteira import caminhos
from esteira.quebra import chave

EM_VOLTA = 9  # palavras de cada lado, para reconhecer o trecho
MAXIMO = 50


@dataclass(frozen=True)
class Achado:
    onde: str  # o episódio ou o projeto do Estúdio
    tipo: str  # "episodio" ou "estudio"
    arquivo: str
    inicio: float
    fim: float
    trecho: str
    voz: str = ""
    corte: int | None = None  # o número do corte que já tem esse trecho


def _casam(dita: str, pedida: str) -> bool:
    return dita.startswith(pedida[:-1]) if pedida.endswith("*") else dita == pedida


def ocorrencias(palavras: Sequence, pedidas: Sequence[str]) -> Iterator[tuple[int, int]]:
    """(primeira, última) palavra de cada vez que a sequência é dita. Pontuação solta não atrapalha."""
    ditas = [(n, k) for n, p in enumerate(palavras) if (k := chave(p.texto))]
    for i in range(len(ditas) - len(pedidas) + 1):
        if all(_casam(ditas[i + j][1], pedida) for j, pedida in enumerate(pedidas)):
            yield ditas[i][0], ditas[i + len(pedidas) - 1][0]


def _pedidas(texto: str) -> list[str]:
    saida = []
    for palavra in texto.split():
        if limpa := chave(palavra.rstrip("*")):
            saida.append(limpa + ("*" if palavra.endswith("*") else ""))
    return saida


def _cortes(pasta: Path) -> list[tuple[int, float, float]]:
    from esteira.cortar import ler_aprovados

    try:
        return [(c.numero, c.inicio, c.fim) for c in ler_aprovados(pasta)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _na(palavras: Sequence, pedidas: Sequence[str], onde: str, tipo: str, arquivo: str, cortes=()) -> Iterator[Achado]:
    for de, ate in ocorrencias(palavras, pedidas):
        inicio, fim = palavras[de].inicio, palavras[ate].fim
        yield Achado(
            onde, tipo, arquivo, round(inicio, 2), round(fim, 2), " ".join(p.texto for p in palavras[max(0, de - EM_VOLTA):ate + EM_VOLTA + 1]),
            getattr(palavras[de], "voz", "") or "", next((n for n, a, b in cortes if a <= inicio and fim <= b), None))


def procurar(texto: str, episodio: str = "", base: Path | None = None, estudio: Path | None = None) -> list[Achado]:
    from esteira.estudio import analise, projeto
    from esteira.transcrever import ler_palavras

    pedidas = _pedidas(texto)
    if not pedidas:
        return []
    achados: list[Achado] = []
    base = Path(base or caminhos.CORTES)
    for pasta in sorted(p for p in base.iterdir() if (p / "episodio.json").is_file()) if base.is_dir() else ():
        if episodio and episodio.casefold() not in pasta.name.casefold():
            continue
        try:
            palavras = ler_palavras(pasta)
            video = str(json.loads((pasta / "episodio.json").read_text("utf-8")).get("video", ""))
        except (OSError, ValueError, KeyError, TypeError):  # ainda não transcrito
            continue
        achados += _na(palavras, pedidas, pasta.name, "episodio", video, _cortes(pasta))
    for p in projeto.todos(estudio):
        if episodio and episodio.casefold() not in p.id.casefold():
            continue
        for material in p.materiais:
            medidas = analise.ler(p.pasta, material.arquivo)
            if medidas.get("palavras"):
                achados += _na(analise.como_analise(medidas).palavras, pedidas, p.id, "estudio", material.nome)
    return achados


def do_terminal(args) -> int:
    from esteira.kit import tempo

    achados = procurar(" ".join(args.texto), args.episodio or "")
    if args.json:
        print(json.dumps({"total": len(achados), "achados": [asdict(a) for a in achados[:MAXIMO]]}, ensure_ascii=False, indent=2))
        return 0
    if not achados:
        print('Ninguém disse isso nas transcrições daqui. Tente menos palavras, ou um asterisco: "impost*".')
        return 0
    for a in achados[:MAXIMO]:
        print(f"{a.onde}, {tempo(a.inicio)}" + (f", {a.voz}" if a.voz else "") + (f", já está no corte {a.corte}" if a.corte else ""))
        print(f"  ...{a.trecho}...")
    if len(achados) > MAXIMO:
        print(f"E mais {len(achados) - MAXIMO}. Diga mais palavras, ou --episodio.")
    return 0
