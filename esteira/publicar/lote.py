"""Uma data para cada corte aprovado: só a conta, sem ler nem gravar nada.

Quem lê as pastas, confere cada corte e agenda é `programar.py`.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo

from esteira import fuso
from esteira.publicar.fila import INATIVOS, Item

HORA_PADRAO = time(18, 0)
INTERVALO_MAXIMO = 30  # dias
LONGE_DEMAIS = timedelta(days=730)


@dataclass(frozen=True)
class Corte:
    numero: int
    data: str = ""  # a do aprovados.json: "AAAA-MM-DD HH:MM" ou vazia


@dataclass(frozen=True)
class Ritmo:
    """O que o dono escolhe no alto da tela."""

    inicio: date
    hora: time = HORA_PADRAO
    intervalo: int = 1  # dias entre um corte e o seguinte
    calendario: bool = True  # respeitar a data que o corte já tem, se ela ainda não passou


@dataclass(frozen=True)
class Vaga:
    numero: int
    data: datetime
    do_calendario: bool = False


def _passou(data: datetime, agora: datetime) -> bool:
    return data.astimezone(timezone.utc) <= agora.astimezone(timezone.utc)


def data_propria(corte: Corte, agora: datetime, zona: tzinfo) -> datetime | None:
    """A data que o corte já tem no calendário, se for válida e ainda não tiver passado."""
    try:
        escrita = datetime.strptime(corte.data.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    data = fuso.hora_mais_proxima(escrita, zona)
    return None if _passou(data, agora) else data


def dias_ocupados(itens: Iterable[Item], zona: tzinfo) -> set[date]:
    """Os dias, no relógio do canal, que já têm alguma publicação valendo."""
    return {datetime.fromisoformat(i.data).astimezone(zona).date() for i in itens if i.estado not in INATIVOS}


def redes_ativas(itens: Iterable[Item]) -> set[str]:
    return {i.rede for i in itens if i.estado not in INATIVOS}


def redes_por_agendar(redes: list[str], itens: list[Item]) -> list[str]:
    """As redes que faltam a um corte: todas, se ele nunca entrou na fila; só as que deram erro, se já entrou.

    Vazia: o corte já está na fila e nada falhou."""
    falharam = {i.rede for i in itens if i.estado == "erro"}
    if not falharam and not redes_ativas(itens):
        return list(redes)
    return [r for r in redes if r in falharam - redes_ativas(itens)]


def falta_agendar(itens: list[Item]) -> bool:
    """O corte ainda não está na fila, ou uma rede falhou e pode ser tentada de novo."""
    ativas = redes_ativas(itens)
    return not ativas or any(i.estado == "erro" and i.rede not in ativas for i in itens)


def conferir_ritmo(ritmo: Ritmo, agora: datetime, zona: tzinfo) -> str | None:
    if not 1 <= ritmo.intervalo <= INTERVALO_MAXIMO:
        return f"o espaço entre os cortes vai de 1 a {INTERVALO_MAXIMO} dias"
    if ritmo.inicio > agora.astimezone(zona).date() + LONGE_DEMAIS:
        return "escolha um começo nos próximos dois anos"
    return None


def propor(cortes: list[Corte], ritmo: Ritmo, ocupados: set[date], agora: datetime, zona: tzinfo) -> list[Vaga]:
    """Um corte por dia livre, na ordem dos números. O corte com data própria no futuro fica com ela.

    O dia ocupado pela fila de qualquer episódio é pulado; o intervalo conta a partir do dia que o corte pegou."""
    proprias = {c.numero: data for c in cortes if ritmo.calendario and (data := data_propria(c, agora, zona))}
    cheios = set(ocupados) | {data.date() for data in proprias.values()}
    dia = max(ritmo.inicio, agora.astimezone(zona).date())
    vagas = []
    for corte in sorted(cortes, key=lambda c: c.numero):
        if corte.numero in proprias:
            vagas.append(Vaga(corte.numero, proprias[corte.numero], do_calendario=True))
            continue
        while dia in cheios or _passou(_marcar(dia, ritmo.hora, zona), agora):
            dia += timedelta(days=1)
        vagas.append(Vaga(corte.numero, _marcar(dia, ritmo.hora, zona)))
        dia += timedelta(days=ritmo.intervalo)
    return vagas


def _marcar(dia: date, hora: time, zona: tzinfo) -> datetime:
    return fuso.hora_mais_proxima(datetime.combine(dia, hora), zona)
