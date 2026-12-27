"""As frases tiradas do meio de um corte: `trabalho/tiradas.json`.

Os tempos são do episódio, então a lista vale mesmo se o começo ou o fim do corte mudar. A limpeza (`limpeza.py`) corta
cada uma junto com as pausas, e a legenda sai com ela. Uma frase devolvida fica na lista com `voltou`, para a imagem que
aparecia nela também poder voltar.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from esteira import caminhos
from esteira.modelos import Palavra

ARQUIVO = "tiradas.json"
A_PEDIDO = "tirada a pedido"
RECOMECO = "recomeço"
MOTIVOS = (A_PEDIDO, RECOMECO)
IMAGEM_NA_FRASE = "a frase desta imagem foi tirada do corte"


@dataclass
class Tirada:
    inicio: float  # da primeira palavra ao fim da última, em segundos do episódio
    fim: float
    de: float  # onde o áudio é emendado: o silêncio mais próximo de cada ponta
    ate: float
    texto: str
    motivo: str = A_PEDIDO
    voltou: bool = False
    imagens: list[dict] = field(default_factory=list)  # {"chave", "inicio", "fim"} das que apareciam na frase

    def tem(self, palavra: Palavra) -> bool:
        return self.inicio <= (palavra.inicio + palavra.fim) / 2 <= self.fim


def ler(trabalho: Path) -> list[Tirada]:
    """Todas, também as devolvidas. Arquivo estragado levanta ValueError: calar traria de volta uma frase tirada."""
    arquivo = Path(trabalho) / ARQUIVO
    if not arquivo.is_file():
        return []
    try:
        return [Tirada(**t) for t in json.loads(arquivo.read_text("utf-8"))["tiradas"]]
    except (ValueError, KeyError, TypeError) as erro:
        raise ValueError(f"{ARQUIVO} ilegível: {erro}") from None


def valendo(trabalho: Path) -> list[Tirada]:
    return [t for t in ler(trabalho) if not t.voltou]


def gravar(trabalho: Path, tiradas: Sequence[Tirada], base: Path | None = None) -> None:
    arquivo = caminhos.garantir_escrita(Path(trabalho) / ARQUIVO, base_extra=base)
    texto = json.dumps({"tiradas": [asdict(t) for t in tiradas]}, ensure_ascii=False, indent=2) + "\n"
    caminhos.gravar_atomico(arquivo, texto, newline="\n")


def acertar_momentos(
    antigos: list, novos: list, tiradas: Sequence[Tirada], chave_de: Callable[[object], str], no_corte: Callable[[float], float],
) -> tuple[list, list[str]]:
    """A imagem de uma frase tirada sai com ela e volta com ela. `novos`: os momentos já nos tempos do corte novo;
    `no_corte` leva um tempo do episódio para ele. Devolve (momentos, nomes dos que saíram agora)."""
    na_frase = {i["chave"]: (t, i) for t in tiradas for i in t.imagens}
    saidos = []
    for posicao, antigo in enumerate(antigos):
        tirada, imagem = na_frase.get(chave_de(antigo), (None, None))
        if tirada is None or (antigo.descartar and antigo.motivo != IMAGEM_NA_FRASE):
            continue  # sem relação com frase nenhuma, ou a pessoa descartou por outro motivo
        if not tirada.voltou:
            if not antigo.descartar:
                saidos.append(antigo.nome)
            novos[posicao] = replace(antigo, descartar=True, motivo=IMAGEM_NA_FRASE)  # guarda o tempo e a chave de antes
        elif antigo.descartar:
            novos[posicao] = replace(antigo, inicio=round(no_corte(imagem["inicio"]), 3), fim=round(no_corte(imagem["fim"]), 3),
                                     descartar=False, motivo="")
    return novos, saidos
