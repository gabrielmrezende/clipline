"""Programar de uma vez os cortes aprovados de um episódio, pelo painel e pelo terminal.

Lê as pastas, pede as datas ao `lote.py` e confere, resume e confirma cada corte com as mesmas funções do
`publicar agendar`. Um corte com problema não para os outros.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from pathlib import Path

from esteira.aprovacao import esta_aprovado
from esteira.cortar import ler_aprovados, pasta_do_corte
from esteira.publicar import lote
from esteira.publicar.agendar import REDES, ErroAgendar, Pedido, confirmar, preparar_pedido, resumo
from esteira.publicar.fila import ARQUIVO, Item, ler_fila
from esteira.revisao import redes_do_corte

MUDOU = "o corte, o texto ou a data mudaram desde o resumo"
SEM_CONTA = "{rede}: conta não conectada"


@dataclass(frozen=True)
class Escolha:
    """O que o dono decidiu para um corte. `data` no formato do `publicar agendar`, no relógio do canal."""

    numero: int
    data: str
    redes: tuple[str, ...]


@dataclass
class Linha:
    """Um corte da proposta."""

    numero: int
    titulo: str
    data: datetime
    do_calendario: bool
    redes: list[str]  # as marcadas
    livres: list[str]  # as que dá para marcar: com conta e ainda fora da fila
    sem_conta: list[str]  # as que o corte pede e não têm conta neste computador
    problemas: list[str] = field(default_factory=list)  # de todas as livres; os de uma rede começam com o nome dela
    falhas: list[Item] = field(default_factory=list)  # a última tentativa, quando deu erro


@dataclass
class Conferido:
    escolha: Escolha
    titulo: str
    pedido: Pedido | None = None
    texto: str = ""
    marca: str = ""
    problemas: list[str] = field(default_factory=list)


@dataclass
class Feito:
    numero: int
    titulo: str
    itens: list[Item] = field(default_factory=list)
    erro: str = ""


# --- a proposta -------------------------------------------------------------------------------------------------


def por_programar(pasta: Path) -> list[tuple]:
    """(corte, itens dele na fila) de cada corte aprovado que ainda tem rede por agendar."""
    itens = ler_fila(pasta)
    achados = []
    for corte in ler_aprovados(pasta):
        do_corte = [i for i in itens if i.numero == corte.numero]
        if lote.falta_agendar(do_corte) and esta_aprovado(pasta_do_corte(pasta, corte)):
            achados.append((corte, do_corte))
    return sorted(achados, key=lambda par: par[0].numero)


def itens_de_todos(cortes: Path) -> list[Item]:
    """A fila de todos os episódios. A de um episódio ilegível não segura os outros."""
    itens = []
    for arquivo in sorted(Path(cortes).glob(f"*/{ARQUIVO}")):
        try:
            itens += ler_fila(arquivo.parent)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return itens


def propor(pasta: Path, cortes: Path, contas: list[str], ritmo: lote.Ritmo, agora: datetime, zona: tzinfo,
           fora: set[int] = frozenset()) -> list[Linha]:
    """A data, as redes e o que falta em cada corte.

    Os `fora` e os que ainda têm algo para corrigir ficam com o lugar depois dos outros, para não deixar dia vazio."""
    achados = por_programar(pasta)
    ocupados = lote.dias_ocupados(itens_de_todos(cortes), zona)
    candidatos = [lote.Corte(c.numero, c.data or "") for c, _ in achados]
    linhas = []
    for (corte, itens), vaga in zip(achados, lote.propor(candidatos, ritmo, ocupados, agora, zona), strict=True):
        livres = [r for r in REDES if r in contas and r not in lote.redes_ativas(itens)]
        querem = lote.redes_por_agendar(redes_do_corte(corte), itens)
        linha = Linha(corte.numero, corte.titulo, vaga.data, vaga.do_calendario, [r for r in livres if r in querem],
                      livres, [r for r in querem if r not in contas], falhas=[i for i in itens if i.estado == "erro"])
        if livres:
            try:
                preparar_pedido(pasta, corte.numero, para_escrever(vaga.data), livres, agora)
            except ErroAgendar as erro:
                linha.problemas = str(erro).splitlines()
        linhas.append(linha)
    depois = set(fora) | {l.numero for l in linhas if _impedem(l.problemas, l.redes)}
    vagas = lote.propor([c for c in candidatos if c.numero not in depois], ritmo, ocupados, agora, zona)
    ocupados |= {v.data.date() for v in vagas}
    vagas += lote.propor([c for c in candidatos if c.numero in depois], ritmo, ocupados, agora, zona)
    datas = {v.numero: v.data for v in vagas}
    for linha in linhas:
        linha.data = datas[linha.numero]
    return linhas


def _impedem(problemas: list[str], redes: list[str]) -> bool:
    """Algum problema é do corte inteiro ou de uma das redes marcadas?"""
    das_outras = tuple(f"{r}: " for r in REDES if r not in redes)
    return any(not p.startswith(das_outras) for p in problemas)


def para_escrever(data: datetime) -> str:
    return f"{data:%Y-%m-%d %H:%M}"


# --- o resumo e a confirmação -----------------------------------------------------------------------------------


def _marca(pedido: Pedido, texto: str) -> str:
    """Muda se mudar qualquer coisa que o dono viu, ou o próprio arquivo do vídeo."""
    video = pedido.video.stat()
    visto = [texto, pedido.data.isoformat(), pedido.redes, video.st_size, video.st_mtime_ns]
    return hashlib.sha256(json.dumps(visto, ensure_ascii=False).encode("utf-8")).hexdigest()


def conferir(pasta: Path, escolha: Escolha, contas: list[str], modos: dict, agora: datetime) -> Conferido:
    """O pedido pronto e o resumo dele, ou os problemas. Nunca levanta por causa do corte."""
    titulo = next((c.titulo for c in ler_aprovados(pasta) if c.numero == escolha.numero), "")
    conferido = Conferido(escolha, titulo)
    if not escolha.redes:
        conferido.problemas = ["nenhuma rede escolhida"]
        return conferido
    try:
        pedido = preparar_pedido(pasta, escolha.numero, escolha.data, list(escolha.redes), agora)
        conferido.problemas = [SEM_CONTA.format(rede=r) for r in pedido.redes if r not in contas]
        if not conferido.problemas:
            texto = resumo(pedido, modos)
            conferido.pedido, conferido.texto, conferido.marca = pedido, texto, _marca(pedido, texto)
    except ErroAgendar as erro:
        conferido.problemas = str(erro).splitlines()
    except (OSError, ValueError, KeyError, TypeError) as erro:
        conferido.problemas = [f"{type(erro).__name__}: {erro}"]
    return conferido


def marca_do_lote(conferidos: list[Conferido]) -> str:
    juntas = "\n".join(f"{c.escolha.numero} {c.marca}" for c in conferidos)
    return hashlib.sha256(juntas.encode("utf-8")).hexdigest()


def confirmar_lote(pasta: Path, vistos: list[Conferido], contas: list[str], modos: dict, redes_api: dict,
                   agora: Callable[[], datetime], avancar: Callable[[int, int, str], None],
                   base: Path | None = None) -> list[Feito]:
    """Agenda um corte de cada vez, conferindo de novo cada um logo antes: entre o sim do dono e a vez dele, o
    vídeo ou o texto podem ter mudado. Quem chama segura a trava de publicação."""
    feitos = []
    for posicao, visto in enumerate(vistos, 1):
        avancar(posicao, len(vistos), visto.titulo)
        feito = Feito(visto.escolha.numero, visto.titulo)
        try:
            agora_mesmo = conferir(pasta, visto.escolha, contas, modos, agora())
            if agora_mesmo.pedido is None:
                feito.erro = "; ".join(agora_mesmo.problemas)
            elif agora_mesmo.marca != visto.marca:
                feito.erro = MUDOU
            else:
                feito.itens = confirmar(agora_mesmo.pedido, modos, redes_api, base)
                feito.erro = "; ".join(f"{i.rede}: {i.erro}" for i in feito.itens if i.estado in ("erro", "conferir"))
        except Exception as erro:  # um corte com problema não para os outros
            feito.erro = f"{type(erro).__name__}: {erro}"
        feitos.append(feito)
    return feitos
