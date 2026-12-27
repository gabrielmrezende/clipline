"""A fala corrigida depois da segunda escuta: onde fica guardada e como chega à legenda, aos tempos e aos textos.

O `palavras.json` nunca muda: ele é o que a transcrição ouviu. As correções ficam ao lado, no tempo do episódio, e
entram quando alguém lê as palavras (`transcrever.ler_palavras`). Assim valem para o corte preparado de novo, com
outro começo ou outro estilo. O que a pessoa muda na legenda, no painel, fica no corte e continua por cima.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from esteira import caminhos
from esteira.frases import chaves, ocorrencias
from esteira.modelos import Cue, Palavra

ARQUIVO = "correcoes.json"
EDICOES = "edicoes.md"
TITULO_NAS_EDICOES = "## Fala corrigida depois de ouvir de novo"
FOLGA = 0.02  # s: os tempos são gravados arredondados
PALAVRA_MINIMA = 0.06  # s de tela para cada palavra; abaixo disto, os tempos da escuta não servem
FIM_DE_FRASE = ".?!…"
CITADA = 2  # palavras: menos do que isto não é citação


@dataclass(frozen=True)
class Correcao:
    inicio: float  # do episódio: o pedaço da transcrição que sai
    fim: float
    era: str  # como estava na transcrição; vazio: faltava fala ali
    ficou: str
    palavras: tuple[Palavra, ...]
    como: str = ""  # o que sustenta a troca: "ouvido em 4 de 6 escutas"
    muda_sentido: bool = False
    corte: int = 0
    # Com `era` igual a `ficou`, ninguém trocou nada: alguém ouviu de novo e confirmou, e a palavra deixa de ser dúvida.

    @property
    def texto(self) -> str:
        if not self.era:
            return f"faltava “{self.ficou}” na legenda"
        if not self.ficou:
            return f"ouvi “{self.era}”, mas ninguém disse isso: tirei"
        return f"ouvi “{self.era}”, corrigi para “{self.ficou}”"


# --- os tempos --------------------------------------------------------------------------------------------------


def _repartir(textos: Sequence[str], de: float, ate: float) -> list[Palavra]:
    """As palavras no espaço que há, cada uma com o tempo proporcional ao tamanho."""
    pesos = [len(re.sub(r"\W", "", t)) + 1 for t in textos]
    palavras, cursor = [], de
    for texto, peso in zip(textos, pesos):
        fim = cursor + (ate - de) * peso / sum(pesos)
        palavras.append(Palavra(texto, round(cursor, 2), round(fim, 2)))
        cursor = fim
    return palavras


def com_tempos(
    base: Sequence[Palavra], de: int, ate: int, textos: Sequence[str], ouvidas: Sequence[Palavra] = (),
) -> list[Palavra]:
    """As palavras certas no lugar de `base[de:ate]`. `ouvidas`: as da escuta, quando o texto é o dela.

    Nenhuma passa por cima das vizinhas, que continuam com os tempos que tinham."""
    antes = base[de - 1].fim if de else float("-inf")
    depois = base[ate].inicio if ate < len(base) else float("inf")
    pontas = [(p.inicio, p.fim) for p in base[de:ate]] or [(p.inicio, p.fim) for p in ouvidas]
    if not pontas:  # texto novo onde não havia nada, e ninguém mediu o tempo: usa a pausa
        pontas = [(antes if de else depois - 1.0, depois if ate < len(base) else antes + 1.0)]
    if ouvidas:
        pontas += [(p.inicio, p.fim) for p in ouvidas]
    inicio, fim = max(antes, min(a for a, _ in pontas)), min(depois, max(b for _, b in pontas))
    fim = max(fim, inicio)
    if len(ouvidas) == len(textos):
        com_som = [Palavra(t, round(max(inicio, p.inicio), 2), round(min(fim, p.fim), 2))
                   for t, p in zip(textos, ouvidas)]
        em_ordem = all(a.fim <= b.inicio + FOLGA for a, b in zip(com_som, com_som[1:]))
        if em_ordem and all(p.fim - p.inicio >= PALAVRA_MINIMA for p in com_som):
            return com_som
    return _repartir(textos, inicio, fim)


# --- aplicar ----------------------------------------------------------------------------------------------------


def _lugar(palavras: Sequence[Palavra], c: Correcao) -> tuple[int, int] | None:
    """Onde a correção entra. None: a transcrição mudou desde então, e ela não vale mais."""
    de = next((i for i, p in enumerate(palavras) if p.inicio >= c.inicio - FOLGA), len(palavras))
    if not c.era:
        return de, de
    ate = de + len(c.era.split())
    igual = [p.texto for p in palavras[de:ate]] == c.era.split() and abs(palavras[ate - 1].fim - c.fim) <= FOLGA
    return (de, ate) if igual else None


def aplicar(palavras: list[Palavra], correcoes: Sequence[Correcao]) -> list[Palavra]:
    novas = list(palavras)
    for c in correcoes:
        if (lugar := _lugar(novas, c)) is not None:
            novas[lugar[0]:lugar[1]] = list(c.palavras)
    return novas


# --- guardar ----------------------------------------------------------------------------------------------------


def _de_dados(d: dict) -> Correcao:
    palavras = tuple(Palavra(str(t), float(a), float(b)) for t, a, b in d["palavras"])
    return Correcao(float(d["inicio"]), float(d["fim"]), str(d["era"]), str(d["ficou"]), palavras,
                    str(d.get("como") or ""), bool(d.get("muda_sentido")), int(d.get("corte") or 0))


def _como_dict(c: Correcao) -> dict:
    return {"inicio": c.inicio, "fim": c.fim, "era": c.era, "ficou": c.ficou, "como": c.como,
            "muda_sentido": c.muda_sentido, "corte": c.corte,
            "palavras": [[p.texto, p.inicio, p.fim] for p in c.palavras]}


def ler(pasta: Path) -> list[Correcao]:
    """As correções do episódio, na ordem da fala. Arquivo ausente ou estragado: nenhuma."""
    try:
        dados = json.loads((Path(pasta) / "transcricao" / ARQUIVO).read_text("utf-8"))
        return sorted((_de_dados(d) for d in dados["correcoes"]), key=lambda c: c.inicio)
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _mesmo_ponto(a: Correcao, b: Correcao) -> bool:
    return a.inicio < b.fim and b.inicio < a.fim or a.inicio == b.inicio


def guardar(pasta: Path, novas: Sequence[Correcao]) -> None:
    """Junta às que já existem. No mesmo ponto da fala, vale a mais nova, mas um "está certo" não desfaz uma correção:
    dois cortes podem dividir a mesma fala, e cada um pergunta por si."""
    guardadas = ler(pasta)
    mudaram = [c for c in guardadas if c.era != c.ficou]
    novas = [n for n in novas if n.era != n.ficou or not any(_mesmo_ponto(n, c) for c in mudaram)]
    if not novas:
        return
    ficam = [c for c in guardadas if not any(_mesmo_ponto(n, c) for n in novas)]
    todas = sorted([*ficam, *novas], key=lambda c: c.inicio)
    arquivo = caminhos.garantir_escrita(Path(pasta) / "transcricao" / ARQUIVO, base_extra=pasta)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps({"versao": 1, "correcoes": [_como_dict(c) for c in todas]}, ensure_ascii=False, indent=1) + "\n"
    caminhos.gravar_atomico(arquivo, texto, newline="\n")


# --- nos textos já escritos -------------------------------------------------------------------------------------


def no_texto(texto: str, correcoes: Sequence[Correcao]) -> tuple[str, list[Correcao]]:
    """O título e o gancho são escritos antes da segunda escuta. (o texto com a fala certa, as correções a conferir).

    Só troca sozinho o que foi citado inteiro. Palavra solta que aparece no texto pode estar ali por outro motivo."""
    a_conferir = []
    for c in correcoes:
        if c.era == c.ficou or not c.era:
            continue
        partes, achadas = texto.split(), ocorrencias(c.era, texto.split())
        if len(c.era.split()) >= CITADA and len(achadas) == 1 and c.ficou:
            de, ate = achadas[0]
            certas = c.ficou.rstrip(FIM_DE_FRASE + ",;:").split()
            if partes[de][:1].isupper():
                certas[0] = certas[0][:1].upper() + certas[0][1:]
            elif c.era[:1].isupper():  # a maiúscula era do começo da frase
                certas[0] = certas[0][:1].lower() + certas[0][1:]
            certas[-1] += re.search(r"\W*$", partes[ate]).group()
            texto = " ".join([*partes[:de], *certas, *partes[ate + 1:]])
        elif set(chaves(texto.split())) & (_de_peso(c.era) - _de_peso(c.ficou)):
            a_conferir.append(c)
    return texto, a_conferir


def _de_peso(fala: str) -> set[str]:
    """As palavras que dizem alguma coisa sozinhas: as compridas e os números."""
    return {k for k in chaves(fala.split()) if len(k) >= 5 or k.isdigit()}


# --- contar à pessoa --------------------------------------------------------------------------------------------


def no_corte(pasta: Path, faixas: Sequence[tuple[float, float]], todas: bool = False) -> list[dict]:
    """As correções que estão neste corte, no tempo dele: o relatório, o terminal e o painel mostram esta lista.

    `todas`: também os pontos em que alguém ouviu de novo e deixou como estava."""
    achadas, antes = [], 0.0
    correcoes = ler(pasta)
    for de, ate in faixas:
        for c in correcoes:
            quando, fim = (c.palavras[0].inicio, c.palavras[-1].fim) if c.palavras else (c.inicio, c.fim)
            if de <= quando < ate and (todas or c.era != c.ficou):
                em = antes + quando - de
                achadas.append({"em": round(em, 2), "ate": round(em + fim - quando, 2), "ouvido": c.era,
                                "ficou": c.ficou, "como": c.como, "muda_sentido": c.muda_sentido, "texto": c.texto})
        antes += ate - de
    return achadas


def na_legenda(mudancas: Sequence[dict], cues: Sequence[Cue]) -> list[dict]:
    """Só o que a legenda mostra mesmo: o corte pode ser de antes da correção, ou a pessoa escreveu outra coisa."""
    ficam = []
    for m in mudancas:
        perto = [p for c in cues if c.fim > m["em"] - 1 and c.inicio < m["ate"] + 1
                 for linha in c.linhas for p in linha.split()]
        if bool(ocorrencias(m["ficou"] or m["ouvido"], perto)) == bool(m["ficou"]):
            ficam.append(m)
    return ficam


def _relogio(segundos: float) -> str:
    return f"{int(segundos) // 60}:{int(segundos) % 60:02d}"


def linhas(mudancas: Sequence[dict]) -> list[str]:
    return [f"{_relogio(m['em'])} {m['texto']}" + (f" ({m['como']})" if m.get("como") else "")
            + (" [muda o sentido]" if m.get("muda_sentido") else "") for m in mudancas]


def anotar(pasta: Path, trabalho: Path, faixas: Sequence[tuple[float, float]]) -> None:
    """Deixa a lista no fim do edicoes.md, que é onde a pessoa confere o que a esteira mudou."""
    mudancas, arquivo = no_corte(pasta, faixas), Path(trabalho) / EDICOES
    if not mudancas or not arquivo.is_file():
        return
    antes = arquivo.read_text("utf-8").split(TITULO_NAS_EDICOES)[0].rstrip()
    lista = "\n".join(f"- {linha}" for linha in linhas(mudancas))
    arquivo.write_text(f"{antes}\n\n{TITULO_NAS_EDICOES}\n\n{lista}\n", "utf-8")


def acertar_pontas(
    textos: list[str], era: Sequence[Palavra], antes: Palavra | None, depois: Palavra | None,
) -> list[str]:
    """A maiúscula e o ponto que a frase pede no lugar em que o texto entra. Com as mesmas palavras, a troca era
    justamente a da pontuação ("eu fico. Bastante feliz"), e fica como veio."""
    if not textos or chaves(textos) == chaves(p.texto for p in era):
        return textos
    novos = list(textos)
    abre = antes is None or antes.texto[-1:] in FIM_DE_FRASE
    if abre and era and era[0].texto[:1].isupper():
        novos[0] = novos[0][:1].upper() + novos[0][1:]
    final = era[-1].texto[-1:] if era else ""
    fechava, fecha = final in tuple(FIM_DE_FRASE), novos[-1][-1:] in tuple(FIM_DE_FRASE)
    if fechava and not fecha:
        novos[-1] = novos[-1].rstrip(",;:") + final
    elif fecha and not fechava and depois is not None and depois.texto[:1].islower():
        novos[-1] = novos[-1].rstrip(FIM_DE_FRASE)
    return novos


def nova(
    base: Sequence[Palavra], de: int, ate: int, textos: list[str], ouvidas: Sequence[Palavra] = (), **campos,
) -> Correcao:
    """A correção que troca `base[de:ate]` por `textos`."""
    era = base[de:ate]
    textos = acertar_pontas(textos, era, base[de - 1] if de else None, base[ate] if ate < len(base) else None)
    palavras = com_tempos(base, de, ate, textos, ouvidas) if textos else []
    inicio = era[0].inicio if era else palavras[0].inicio if palavras else 0.0
    return Correcao(inicio, era[-1].fim if era else inicio, " ".join(p.texto for p in era), " ".join(textos),
                    tuple(palavras), **campos)
