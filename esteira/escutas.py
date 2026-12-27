"""O que a segunda escuta de cada corte achou, guardado na pasta dele.

Ouvir custa tempo de placa, e a pergunta ao agente precisa sair igual quando o `fazer` roda de novo com a resposta.
Por isso os pontos ficam em `trabalho/escuta.json`, junto com o trecho a que pertencem: se o corte muda de começo ou
de fim antes de ser preparado, ele é ouvido outra vez.
"""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from esteira import caminhos
from esteira.julgar_escuta import CONTEXTO, Trecho
from esteira.modelos import Corte, Palavra
from esteira.segunda_escuta import Lugar, Versao, comparar, duvidosas

ARQUIVO = "escuta.json"
FOLGA = 2.0  # s de fala antes e depois do corte que entram na comparação


def palavras_perto(palavras: Sequence[Palavra], corte: Corte) -> list[Palavra]:
    """As do corte e as que a pergunta mostra antes e depois."""
    dentro = [i for i, p in enumerate(palavras) if p.fim > corte.inicio and p.inicio < corte.fim]
    return list(palavras[max(0, dentro[0] - CONTEXTO):dentro[-1] + 1 + CONTEXTO]) if dentro else []


def juntar(corte: Corte, palavras: list[Palavra], escutas: list[list[Palavra]], idioma: str) -> Trecho:
    """Compara as escutas com a transcrição. Só os pontos de dentro do corte viram pergunta."""
    perto = [i for i, p in enumerate(palavras) if p.fim > corte.inicio - FOLGA and p.inicio < corte.fim + FOLGA]
    if not perto:
        return Trecho(corte, palavras, [], len(escutas), idioma)
    a, b = perto[0], perto[-1] + 1
    base = palavras[a:b]
    ouvidas = [[p for p in e if p.fim > base[0].inicio - 0.3 and p.inicio < base[-1].fim + 0.3] for e in escutas]
    lugares = duvidosas(base, ouvidas, comparar(base, ouvidas, idioma), idioma)
    trecho = Trecho(corte, palavras, [], len(escutas), idioma)
    de, ate = trecho.do_corte()
    dentro = [replace(x, de=x.de + a, ate=x.ate + a) for x in lugares]
    return replace(trecho, lugares=[x for x in dentro if de <= x.de < ate and x.ate <= ate and _toca(x, corte)])


def _toca(lugar: Lugar, corte: Corte) -> bool:
    """A fala que faltava antes da primeira palavra pode ser da frase anterior, que nem está no corte."""
    return bool(lugar.escrito) or any(v.palavras and v.palavras[-1].fim > corte.inicio for v in lugar.versoes)


def _marca(corte: Corte, palavras: Sequence[Palavra]) -> list:
    """Diz se o arquivo ainda é deste trecho e desta transcrição."""
    return [corte.inicio, corte.fim, " ".join(p.texto for p in palavras)]


def _gravar(trabalho: Path, dados: dict, base: Path) -> None:
    Path(trabalho).mkdir(parents=True, exist_ok=True)
    arquivo = caminhos.garantir_escrita(Path(trabalho) / ARQUIVO, base_extra=base)
    caminhos.gravar_atomico(arquivo, json.dumps(dados, ensure_ascii=False, indent=1) + "\n", newline="\n")


def _dados(trabalho: Path) -> dict:
    try:
        dados = json.loads((Path(trabalho) / ARQUIVO).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def guardar(trabalho: Path, trecho: Trecho, base: Path) -> None:
    lugares = [{"de": x.de, "ate": x.ate, "escrito": x.escrito, "iguais": x.iguais, "muda_sentido": x.muda_sentido,
                "negacao_incerta": x.negacao_incerta,
                "versoes": [{"texto": v.texto, "votos": v.votos,
                             "palavras": [[p.texto, p.inicio, p.fim] for p in v.palavras]} for v in x.versoes]}
               for x in trecho.lugares]
    _gravar(trabalho, {"versao": 1, "marca": _marca(trecho.corte, trecho.palavras), "escutas": trecho.escutas,
                       "idioma": trecho.idioma, "concluida": False, "lugares": lugares}, base)


def _versao(d: dict) -> Versao:
    return Versao(d["texto"], d["votos"], tuple(Palavra(*p) for p in d["palavras"]))


def ler(trabalho: Path, corte: Corte, palavras: Sequence[Palavra], idioma: str) -> Trecho | None:
    """O que já foi ouvido deste mesmo trecho; None quando falta ouvir."""
    dados, perto = _dados(trabalho), palavras_perto(palavras, corte)
    if dados.get("marca") != _marca(corte, perto) or dados.get("idioma") != idioma:
        return None
    try:
        lugares = [Lugar(x["de"], x["ate"], x["escrito"], tuple(map(_versao, x["versoes"])),
                         x["iguais"], x["muda_sentido"], x["negacao_incerta"]) for x in dados["lugares"]]
        return Trecho(corte, perto, lugares, int(dados["escutas"]), idioma)
    except (KeyError, TypeError, ValueError):
        return None


def concluir(trabalho: Path, base: Path) -> None:
    _gravar(trabalho, {**_dados(trabalho), "concluida": True}, base)


def concluida(trabalho: Path, corte: Corte) -> bool:
    dados = _dados(trabalho)
    return bool(dados.get("concluida")) and (dados.get("marca") or [None])[:2] == [corte.inicio, corte.fim]
