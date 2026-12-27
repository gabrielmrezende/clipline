"""O que a transcrição ouviu na dúvida: o Whisper diz quanto confia em cada palavra, e palavra errada vira legenda errada.

As notas foram conferidas em nove vídeos de quatro línguas. Com o som bom, de 0 a 6% das palavras ficam abaixo de `DUVIDA`;
numa entrevista gravada com o som estourado, 12%, e ali quase toda palavra duvidosa estava mesmo errada.
"""

from collections.abc import Sequence

from esteira.modelos import Palavra

DUVIDA = 0.5  # abaixo disto, o palavras.json guarda a certeza da palavra
MUITA_DUVIDA = 0.35  # abaixo disto, vale a pena a pessoa olhar a legenda
SOM_RUIM = 0.08  # parte das palavras do episódio
JANELA = 20.0  # segundos
JANELA_RUIM = 0.25  # parte das palavras da janela
MINIMO_NA_JANELA = 8
LETRAS = 4  # "de" ou "que" trocados quase nunca mudam a leitura
MOSTRAR = 5


def fracao(palavras: Sequence[Palavra]) -> float:
    return sum(p.certeza < DUVIDA for p in palavras) / len(palavras) if palavras else 0.0


def aviso(palavras: Sequence[Palavra]) -> str:
    """Para quem vai publicar; vazio quando o som está bom."""
    parte = fracao(palavras)
    if parte < SOM_RUIM:
        return ""
    return (f"o som deste vídeo está difícil de entender: a transcrição ficou na dúvida em {parte:.0%} das palavras. "
            "Confira as legendas antes de publicar")


def _tempo(segundos: float) -> str:
    s = int(segundos)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def trechos_ruins(palavras: Sequence[Palavra]) -> list[tuple[float, float]]:
    """Onde a transcrição é pouco confiável, em janelas de `JANELA` segundos; as vizinhas saem juntas."""
    janelas: dict[int, list[Palavra]] = {}
    for p in palavras:
        janelas.setdefault(int(p.inicio // JANELA), []).append(p)
    ruins: list[tuple[float, float]] = []
    for i, dentro in sorted(janelas.items()):
        if len(dentro) < MINIMO_NA_JANELA or fracao(dentro) < JANELA_RUIM:
            continue
        inicio, fim = i * JANELA, (i + 1) * JANELA
        if ruins and ruins[-1][1] == inicio:
            ruins[-1] = (ruins[-1][0], fim)
        else:
            ruins.append((inicio, fim))
    return ruins


def para_o_agente(palavras: Sequence[Palavra]) -> str:
    """Um pedaço da tarefa de escolher cortes; vazio quando não há o que evitar."""
    ruins = trechos_ruins(palavras)
    if not ruins:
        return ""
    lista = ", ".join(f"{_tempo(a)} a {_tempo(b)}" for a, b in ruins[:40])
    return f"""

Nestes trechos o som é ruim e a transcrição tem muita palavra errada: {lista}. A legenda sairia errada também. Prefira
cortes fora deles; se um deles for bom demais para deixar de fora, diga em "riscos" que a legenda precisa ser conferida."""


def na_legenda(palavras: Sequence[Palavra], faixas: Sequence[tuple[float, float]]) -> list[tuple[str, float]]:
    """(palavra, segundo do corte) das palavras em que a transcrição quase não confiou, das piores para as melhores."""
    achadas, antes = [], 0.0
    for de, ate in faixas:
        achadas += [(p.certeza, p.texto.strip(" .,;:!?…\"“”"), antes + p.inicio - de) for p in palavras
                    if de <= p.inicio < ate and p.certeza < MUITA_DUVIDA]
        antes += ate - de
    return [(texto, t) for _, texto, t in sorted(achadas) if len(texto) >= LETRAS]


def aviso_da_legenda(palavras: Sequence[Palavra], faixas: Sequence[tuple[float, float]], escrito: str) -> str:
    """As palavras duvidosas que estão mesmo na legenda (`escrito`); as que a pessoa já corrigiu não aparecem."""
    na_tela = {t.strip(" .,;:!?…\"“”").casefold() for t in escrito.split()}
    duvidas = [(texto, t) for texto, t in na_legenda(palavras, faixas) if texto.casefold() in na_tela]
    if not duvidas:
        return ""
    lista = ", ".join(f"“{texto}” ({int(t) // 60}:{int(t) % 60:02d})" for texto, t in duvidas[:MOSTRAR])
    resto = f" e mais {len(duvidas) - MOSTRAR}" if len(duvidas) > MOSTRAR else ""
    return f"a transcrição ficou na dúvida em: {lista}{resto}. Ouça e confira a legenda"
