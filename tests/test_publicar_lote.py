"""As datas de um lote: só a conta, sem arquivo nem rede."""

from datetime import date, datetime, time, timedelta, timezone

import pytest

from esteira import fuso
from esteira.publicar.fila import Item
from esteira.publicar.lote import (
    Corte,
    Ritmo,
    conferir_ritmo,
    dias_ocupados,
    falta_agendar,
    propor,
    redes_por_agendar,
)

ZONA = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 11, 1, 10, 0, tzinfo=ZONA)
AMANHA = date(2026, 11, 2)
PADRAO = Ritmo(AMANHA)


def _datas(cortes, ritmo=PADRAO, ocupados=frozenset(), agora=AGORA, zona=ZONA):
    return [f"{v.numero} {v.data:%m-%d %H:%M}" for v in propor(cortes, ritmo, set(ocupados), agora, zona)]


def _item(estado="agendado", rede="youtube", data="2026-11-02T18:00:00-03:00"):
    return Item(1, rede, data, estado)


def test_um_por_dia_as_18_na_ordem_dos_numeros():
    assert _datas([Corte(3), Corte(1), Corte(2)]) == ["1 11-02 18:00", "2 11-03 18:00", "3 11-04 18:00"]


def test_pula_os_dias_ocupados():
    ocupados = {date(2026, 11, 2), date(2026, 11, 4)}
    assert _datas([Corte(1), Corte(2)], ocupados=ocupados) == ["1 11-03 18:00", "2 11-05 18:00"]


def test_intervalo_conta_do_dia_que_o_corte_pegou():
    ritmo = Ritmo(AMANHA, time(9, 30), 3)
    assert _datas([Corte(1), Corte(2), Corte(3)], ritmo, {date(2026, 11, 5)}) == [
        "1 11-02 09:30", "2 11-06 09:30", "3 11-09 09:30"]


def test_data_propria_no_futuro_vale_e_ocupa_o_dia():
    cortes = [Corte(1), Corte(2, "2026-11-02 12:00"), Corte(3)]
    assert _datas(cortes) == ["1 11-03 18:00", "2 11-02 12:00", "3 11-04 18:00"]
    assert [v.do_calendario for v in propor(cortes, Ritmo(AMANHA), set(), AGORA, ZONA)] == [False, True, False]


@pytest.mark.parametrize("data", ["2026-10-20 18:00", "2026-11-01 10:00", "", "terça às 18h"])
def test_data_propria_que_passou_ou_nao_se_le_ganha_um_dia_livre(data):
    assert _datas([Corte(1, data)]) == ["1 11-02 18:00"]


def test_sem_calendario_todos_seguem_o_ritmo():
    ritmo = Ritmo(AMANHA, calendario=False)
    assert _datas([Corte(1, "2026-11-20 12:00"), Corte(2)], ritmo) == ["1 11-02 18:00", "2 11-03 18:00"]


def test_comecar_hoje_so_se_a_hora_ainda_nao_passou():
    hoje = AGORA.date()
    assert _datas([Corte(1)], Ritmo(hoje, time(18, 0))) == ["1 11-01 18:00"]
    assert _datas([Corte(1)], Ritmo(hoje, time(9, 0))) == ["1 11-02 09:00"]
    assert _datas([Corte(1)], Ritmo(date(2020, 1, 1))) == ["1 11-01 18:00"]  # começo no passado vale hoje


@pytest.mark.skipif(not fuso.tem_base(), reason="sem a lista de fusos do mundo (pacote tzdata)")
def test_horario_de_verao():
    nova_york = fuso.zona("America/New_York")
    agora = datetime(2026, 3, 6, 12, 0, tzinfo=nova_york)
    vagas = propor([Corte(1), Corte(2), Corte(3)], Ritmo(date(2026, 3, 7), time(2, 30)), set(), agora, nova_york)
    assert [v.data.isoformat() for v in vagas] == [
        "2026-03-07T02:30:00-05:00", "2026-03-08T03:30:00-04:00", "2026-03-09T02:30:00-04:00"]


def test_dias_ocupados_no_relogio_do_canal():
    itens = [_item(), _item("privado", data="2026-11-04T01:00:00+00:00"), _item("cancelado", data="2026-11-09T18:00:00-03:00"),
             _item("erro", data="2026-11-10T18:00:00-03:00")]
    assert dias_ocupados(itens, ZONA) == {date(2026, 11, 2), date(2026, 11, 3)}


@pytest.mark.parametrize("itens, redes, falta", [
    ([], ["youtube", "tiktok"], True),
    ([_item("cancelado")], ["youtube", "tiktok"], True),
    ([_item("privado")], [], False),
    ([_item("privado"), _item("erro", "tiktok")], ["tiktok"], True),
    ([_item("erro", "tiktok"), _item("agendado", "tiktok")], [], False),
])
def test_o_que_falta_agendar(itens, redes, falta):
    assert redes_por_agendar(["youtube", "tiktok"], itens) == redes
    assert falta_agendar(itens) is falta


def test_ritmo_fora_do_limite():
    assert conferir_ritmo(Ritmo(AMANHA), AGORA, ZONA) is None
    assert "1 a 30 dias" in conferir_ritmo(Ritmo(AMANHA, intervalo=0), AGORA, ZONA)
    assert "dois anos" in conferir_ritmo(Ritmo(date(9999, 12, 31)), AGORA, ZONA)
