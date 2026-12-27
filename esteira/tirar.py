"""Tirar uma frase do meio de um corte pronto e trazer de volta.

A pessoa diz a frase como foi dita (`refazer --tirar "..."`) ou toca nela no painel. Só sai frase inteira, recomeço ou
palavra que não muda a fala (`soltas.py`), e a trava de `sentido.py` segura negação, ressalva, pergunta e resposta. A
troca em si é a do `troca_trecho.py`: a mesma receita de pausas, a música, a legenda corrigida e as imagens continuam, e
se a montagem falha o corte volta ao que era.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from esteira import config, emenda, fala, frases, recomecos, sentido, soltas, tiradas
from esteira.cortar import TRABALHO, pasta_do_corte
from esteira.falantes import rotular
from esteira.fluxo_imagens import chave_momento
from esteira.legenda import corrigir_palavras
from esteira.limpeza import remapear
from esteira.modelos import Corte, Palavra
from esteira.painel.troca_trecho import no_episodio, tempo_texto, trocar_trecho
from esteira.pedidos import ARQUIVO as PEDIDOS, ler_pedidos
from esteira.publicar.post import versao_dos_bytes
from esteira.receita import Receita, duracao_principal, ler_receita
from esteira.tiradas import Tirada
from esteira.transcrever import ler_palavras
from esteira.vozes import ErroVozes, ler_vozes

TUDO = "tudo"
MOSTRAR = 60  # letras de cada lado da emenda, para a pessoa ver como a fala ficou
Trecho = tuple[float, float]  # a frase tocada no painel: começo e fim em segundos do episódio
Alvo = str | Trecho


class ErroFrase(ValueError):
    pass


def _meio(p: Palavra) -> float:
    return (p.inicio + p.fim) / 2


def _aspas(texto: str) -> str:
    return f"“{texto}”"


@dataclass
class Falas:
    """As palavras que se ouvem no corte agora: sem as pausas, as hesitações e as frases já tiradas."""

    palavras: list[Palavra]
    receita: Receita
    vozes: list[str | None]
    idioma: str

    def texto(self, a: int, b: int) -> str:
        return frases.texto(self.palavras[a:b + 1])

    def no_video(self, i: int) -> str:
        return tempo_texto(remapear(_meio(self.palavras[i]), self.receita.faixas) or 0.0)

    def frases(self) -> list[tuple[int, int]]:
        return frases.dividir(self.palavras)

    def soltas(self, a: int, b: int) -> list[tuple[int, int]]:
        return soltas.achar(self.palavras, a, b, self.idioma, self.vozes)

    def por_que_nao(self, a: int, b: int) -> str:
        """Por que o trecho de `a` a `b` precisa ficar; vazio se pode sair."""
        motivo = recomecos.por_que_nao(self.palavras, a, b, self.idioma, self.vozes)
        if not motivo or any((a, b) in self.soltas(i, j) for i, j in self.frases() if i <= a and b <= j):
            return ""
        inteiras = [(i, j) for i, j in self.frases() if i <= b and j >= a]
        if inteiras[0][0] != a or inteiras[-1][1] != b:
            inteira = _aspas(self.texto(inteiras[0][0], inteiras[-1][1]))
            return f"é só um pedaço de {inteira}, e não um recomeço ({motivo}). Dá para tirar a frase inteira"
        if len(inteiras) == len(self.frases()):
            return "é tudo o que se ouve no corte"
        antes = next((self.texto(i, j) for i, j in self.frases() if j == a - 1), "")
        depois = next((self.texto(i, j) for i, j in self.frases() if i == b + 1), "")
        return sentido.por_que_nao_tirar(self.texto(a, b), antes, depois, self.idioma)


def ler_falas(pasta: Path, corte: Corte, nomes: list[str]) -> Falas:
    receita = ler_receita(pasta_do_corte(pasta, corte) / TRABALHO)
    todas = [p for p in ler_palavras(pasta) if p.fim > corte.inicio and p.inicio < corte.fim]
    palavras = [p for p in corrigir_palavras(todas, nomes) if remapear(_meio(p), receita.faixas) is not None]
    try:
        vozes = rotular(palavras, ler_vozes(pasta))
    except (ErroVozes, OSError, ValueError, KeyError, TypeError):
        vozes = [None] * len(palavras)
    return Falas(palavras, receita, vozes, fala.idioma())


# --- achar o que a pessoa pediu ---------------------------------------------------------------------------------


def _pelo_tempo(falas: Falas, trecho: Trecho) -> tuple[int, int]:
    dentro = [i for i, p in enumerate(falas.palavras) if trecho[0] - 0.01 <= _meio(p) <= trecho[1] + 0.01]
    if not dentro:
        raise ErroFrase("Esta frase não está mais no corte. Abra a página de novo.")
    return dentro[0], dentro[-1]


def _ao_redor(falas: Falas, a: int, b: int) -> str:
    return falas.texto(max(0, a - 3), min(len(falas.palavras) - 1, b + 4))


def achar(falas: Falas, alvo: Alvo) -> tuple[int, int]:
    """(primeira, última) palavra do que a pessoa pediu."""
    if not isinstance(alvo, str):
        return _pelo_tempo(falas, alvo)
    pedida, qual = re.fullmatch(r"(.*?)(?:\s*#(\d+))?\s*", alvo, re.S).groups()
    vezes = frases.ocorrencias(pedida, [p.texto for p in falas.palavras])
    if not vezes:
        perto = [_aspas(falas.texto(a, b)) for a, b in frases.parecidas(pedida, falas.palavras)]
        dica = f" As mais parecidas: {'; '.join(perto)}." if perto else ""
        raise ErroFrase(f"Não achei {_aspas(pedida.strip())} neste corte.{dica}")
    if qual is not None and not 1 <= int(qual) <= len(vezes):
        raise ErroFrase(f"{_aspas(pedida)} aparece {len(vezes)} {'vez' if len(vezes) == 1 else 'vezes'} neste corte: não há a #{qual}.")
    if len(vezes) > 1 and qual is None:
        lista = "; ".join(f"#{k} em {falas.no_video(a)}, “{_ao_redor(falas, a, b)}”" for k, (a, b) in enumerate(vezes, 1))
        raise ErroFrase(f"{_aspas(pedida)} aparece {len(vezes)} vezes neste corte. Diga qual, com o número no fim "
                        f"({_aspas(f'{pedida} #1')}): {lista}.")
    return vezes[int(qual or 1) - 1]


def para_a_tela(pasta: Path, corte: Corte, nomes: list[str]) -> list[dict]:
    """Cada frase do corte, na ordem: as que se ouvem, com o que dá para fazer, e as tiradas, que podem voltar."""
    falas = ler_falas(pasta, corte, nomes)
    itens = [{"inicio": t.inicio, "fim": t.fim, "texto": t.texto, "fora": True, "em": None, "porque_fica": "", "recomeco": None,
              "palavras": [], "soltas": []}
             for t in tiradas.valendo(pasta_do_corte(pasta, corte) / TRABALHO) if t.fim > corte.inicio and t.inicio < corte.fim]
    for a, b in falas.frases():
        repetido = recomecos.achar(falas.palavras, a, b, falas.idioma, falas.vozes)
        comeco = repetido and {"inicio": falas.palavras[repetido[0]].inicio, "fim": falas.palavras[repetido[1]].fim,
                               "texto": falas.texto(*repetido)}
        itens.append({"inicio": falas.palavras[a].inicio, "fim": falas.palavras[b].fim, "texto": falas.texto(a, b), "fora": False,
                      "em": round(remapear(_meio(falas.palavras[a]), falas.receita.faixas) or 0.0, 2),
                      "porque_fica": falas.por_que_nao(a, b), "recomeco": comeco if repetido != (a, b) else None,
                      "palavras": [{"texto": p.texto, "inicio": p.inicio, "fim": p.fim} for p in falas.palavras[a:b + 1]],
                      "soltas": [[i - a, j - a] for i, j in falas.soltas(a, b)]})
    return sorted(itens, key=lambda i: i["inicio"])


# --- mudar a lista ----------------------------------------------------------------------------------------------


def _imagens_da_frase(trabalho: Path, faixas: Sequence[Trecho], inicio: float, fim: float) -> list[dict]:
    """As imagens que ficam mais da metade do tempo em cima da frase, com o tempo delas no episódio."""
    if not (trabalho / PEDIDOS).is_file():
        return []
    saida = []
    for m in ler_pedidos(trabalho):
        de, ate = no_episodio(m.inicio, faixas), no_episodio(m.fim, faixas)
        if m.descartar or de is None or ate is None:
            continue
        if min(ate, fim) - max(de, inicio) > (ate - de) / 2:
            saida.append({"chave": chave_momento(m), "inicio": de, "fim": ate})
    return saida


def _como_ficou(falas: Falas, a: int, b: int, fora: set[int]) -> str:
    antes = frases.texto([p for i, p in enumerate(falas.palavras[:a]) if i not in fora])
    depois = frases.texto([p for i, p in enumerate(falas.palavras[b + 1:], b + 1) if i not in fora])
    antes = antes if len(antes) <= MOSTRAR else f"… {antes[-MOSTRAR:].partition(' ')[2]}"
    depois = depois if len(depois) <= MOSTRAR else f"{depois[:MOSTRAR].rpartition(' ')[0]} …"
    return " / ".join(parte for parte in (antes, depois) if parte)


def escolher(falas: Falas, alvos: Sequence[Alvo]) -> list[tuple[int, int]]:
    """O que sai, já conferido. Pedidos vizinhos são julgados juntos: a pergunta e a resposta dela podem sair as duas."""
    pedidos = sorted(achar(falas, alvo) for alvo in alvos)
    grupos: list[list[tuple[int, int]]] = []
    for a, b in pedidos:
        if grupos and a <= grupos[-1][-1][1]:
            raise ErroFrase(f"{_aspas(falas.texto(a, b))} foi pedida duas vezes.")
        if grupos and a == grupos[-1][-1][1] + 1:
            grupos[-1].append((a, b))
        else:
            grupos.append([(a, b)])
    for grupo in grupos:
        a, b = grupo[0][0], grupo[-1][1]
        porque = falas.por_que_nao(a, b)
        if porque and (len(grupo) == 1 or any(falas.por_que_nao(*um) for um in grupo)):
            raise ErroFrase(f"Não tirei {_aspas(falas.texto(a, b))}: {porque}.")
    return [(g[0][0], g[-1][1]) for g in grupos]


PERTO_DO_APONTADO = 3.0  # segundos entre onde o agente disse que o recomeço está e onde ele está


def recomecos_conferidos(falas: Falas, apontados: Sequence[tuple[str, float]]) -> list[Trecho]:
    """Dos recomeços que o agente apontou, os que são mesmo. Os outros ficam no corte, sem aviso: errar aqui não custa."""
    conferidos: list[tuple[int, int]] = []
    for dita, em in apontados:
        def distancia(vez: tuple[int, int], em: float = em) -> float:
            return abs((remapear(_meio(falas.palavras[vez[0]]), falas.receita.faixas) or 0.0) - em)

        vezes = [v for v in frases.ocorrencias(dita, [p.texto for p in falas.palavras]) if distancia(v) <= PERTO_DO_APONTADO
                 and not recomecos.por_que_nao(falas.palavras, *v, falas.idioma, falas.vozes)]
        vez = min(vezes, key=distancia, default=None)
        if vez and not any(vez[0] <= b + 1 and a <= vez[1] + 1 for a, b in conferidos):
            conferidos.append(vez)
    return [(falas.palavras[a].inicio, falas.palavras[b].fim) for a, b in conferidos]


def tirar_recomecos(r, corte: Corte, nomes: list[str], pasta_musicas: Path) -> list[str]:
    """No automático: tira os recomeços apontados na pergunta do corte, antes de ele ser montado."""
    trabalho = r.destino(corte) / TRABALHO
    try:
        trechos = recomecos_conferidos(ler_falas(r.pasta, corte, nomes), recomecos.guardados(trabalho))
        return mudar(r, corte, trechos, (), nomes, pasta_musicas, tiradas.RECOMECO) if trechos else []
    finally:
        recomecos.esquecer(trabalho)


def _tirada(falas: Falas, a: int, b: int, video: Path, trabalho: Path, motivo: str, medir: emenda.Medir) -> Tirada:
    palavras = falas.palavras
    antes, depois = palavras[a - 1] if a else None, palavras[b + 1] if b + 1 < len(palavras) else None
    corte = emenda.achar(video, antes, palavras[a], palavras[b], depois, medir)
    imagens = _imagens_da_frase(trabalho, falas.receita.faixas, corte.de, corte.ate)
    return Tirada(palavras[a].inicio, palavras[b].fim, corte.de, corte.ate, falas.texto(a, b), motivo, imagens=imagens)


def _mesma(t: Tirada, alvo: Alvo) -> bool:
    if isinstance(alvo, str):
        return "".join(frases.chaves(t.texto.split())) == "".join(frases.chaves(alvo.split()))
    return abs(t.inicio - alvo[0]) < 0.02 and abs(t.fim - alvo[1]) < 0.02


def devolver(lista: list[Tirada], alvo: Alvo) -> list[str]:
    """Marca como devolvidas as frases do pedido ("tudo": todas). Devolve o texto delas."""
    fora = [t for t in lista if not t.voltou]
    voltam = fora if isinstance(alvo, str) and alvo.strip().casefold() == TUDO else [t for t in fora if _mesma(t, alvo)]
    if not voltam:
        dica = f" As tiradas: {'; '.join(_aspas(t.texto) for t in fora)}." if fora else " Nenhuma frase foi tirada dele."
        pedida = _aspas(alvo) if isinstance(alvo, str) else "Esta frase"
        raise ErroFrase(f"{pedida} não está entre as frases tiradas deste corte.{dica}")
    for t in voltam:
        t.voltou = True
    return [t.texto for t in voltam]


def _juntar(lista: list[Tirada], novas: list[Tirada]) -> list[Tirada]:
    """As devolvidas que saem de novo dão lugar à nova; as outras ficam."""
    return sorted([t for t in lista if not (t.voltou and any(n.inicio <= t.inicio and t.fim <= n.fim for n in novas))] + novas,
                  key=lambda t: t.inicio)


# --- aplicar ----------------------------------------------------------------------------------------------------


def mudar(
    r, corte: Corte, tirar: Sequence[Alvo], trazer: Sequence[Alvo], nomes: list[str], pasta_musicas: Path,
    motivo: str = tiradas.A_PEDIDO, medir: emenda.Medir = emenda.medir_volume,
) -> list[str]:
    """Tira e devolve frases de um corte já preparado e monta de novo. `r`: a Rodada. Devolve o que contar à pessoa."""
    trabalho = r.destino(corte) / TRABALHO
    lista = tiradas.ler(trabalho)
    falas = ler_falas(r.pasta, corte, nomes)
    contar = [f"Voltou ao corte: {_aspas(texto)}" for alvo in trazer for texto in devolver(lista, alvo)]
    trechos = escolher(falas, tirar)
    fora = {i for a, b in trechos for i in range(a, b + 1)}
    novas = [_tirada(falas, a, b, r.video, trabalho, motivo, medir) for a, b in trechos]
    contar += [f"Tirei {_aspas(falas.texto(a, b))}. A fala ficou assim: {_aspas(_como_ficou(falas, a, b, fora))}"
               for a, b in trechos]
    avisos = _trocar(r, corte, _juntar(lista, novas), nomes, pasta_musicas)
    return contar + _duracao_curta(trabalho) + avisos


def _trocar(r, corte: Corte, lista: list[Tirada], nomes: list[str], pasta_musicas: Path) -> list[str]:
    trabalho = r.destino(corte) / TRABALHO

    def preparar(pasta: Path, numero: int, nomes: list[str]) -> str:
        tiradas.gravar(trabalho, lista, r.pasta)  # aqui dentro: se algo falhar, a troca devolve o arquivo de antes
        return r.deps.repreparar(pasta, numero, nomes)

    versao = versao_dos_bytes((r.pasta / "aprovados.json").read_bytes())
    resultado = trocar_trecho(r.pasta, corte.numero, corte.inicio, corte.fim, versao, preparar, r.deps.refazer_video,
                              lambda: nomes, base=r.pasta.parent, pasta_musicas=pasta_musicas)
    if resultado.estado != "pronto":
        raise ErroFrase(resultado.mensagem)
    return list(resultado.avisos)


def _duracao_curta(trabalho: Path) -> list[str]:
    duracao, minimo = duracao_principal(ler_receita(trabalho)), config.atual().duracao_minima
    if duracao >= minimo:
        return []
    return [f"O corte ficou com {duracao:.0f} s, abaixo dos {minimo:g} s que o canal pede no clipline.toml"]
