import io
import time
import urllib.error
from email.utils import formatdate

import pytest

from esteira import rede


def _erro_429(espera="2"):
    return urllib.error.HTTPError("u", 429, "Too Many Requests", {"Retry-After": espera}, io.BytesIO(b""))


def test_abrir_espera_e_repete_quando_recebe_429(monkeypatch):
    respostas = [_erro_429("2"), _erro_429("3"), "ok"]
    esperas = []
    monkeypatch.setattr(rede, "_urlopen", lambda pedido, timeout: _proxima(respostas))
    monkeypatch.setattr(rede.time, "sleep", esperas.append)
    assert rede.abrir("https://x") == "ok"
    assert esperas == [2.0, 3.0]


def test_abrir_desiste_depois_de_varias_recusas(monkeypatch):
    monkeypatch.setattr(rede, "_urlopen", lambda pedido, timeout: _proxima([_erro_429()]))
    monkeypatch.setattr(rede.time, "sleep", lambda s: None)
    try:
        rede.abrir("https://x")
    except urllib.error.HTTPError as erro:
        assert erro.code == 429
    else:
        raise AssertionError("deveria desistir")


def test_abrir_nao_volta_antes_da_hora_quando_a_espera_e_longa(monkeypatch):
    chamadas, esperas = [], []
    monkeypatch.setattr(rede, "_urlopen", lambda pedido, timeout: chamadas.append(1) or _proxima([_erro_429("600")]))
    monkeypatch.setattr(rede.time, "sleep", esperas.append)
    with pytest.raises(urllib.error.HTTPError):
        rede.abrir("https://x")
    assert len(chamadas) == 1 and esperas == []


def test_retry_after_em_segundos_em_data_ou_ausente():
    daqui_a_40 = formatdate(time.time() + 40, usegmt=True)
    assert rede.segundos_do_retry_after({"Retry-After": "7"}) == 7.0
    assert 35 < rede.segundos_do_retry_after({"Retry-After": daqui_a_40}) <= 41
    assert rede.segundos_do_retry_after({"Retry-After": "logo"}) is None and rede.segundos_do_retry_after(None) is None


def test_abrir_nao_repete_outros_erros(monkeypatch):
    chamadas = []
    def falha(pedido, timeout):
        chamadas.append(1)
        raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b""))
    monkeypatch.setattr(rede, "_urlopen", falha)
    try:
        rede.abrir("https://x")
    except urllib.error.HTTPError:
        pass
    assert len(chamadas) == 1


def _proxima(respostas):
    r = respostas.pop(0) if len(respostas) > 1 else respostas[0]
    if isinstance(r, Exception):
        raise r
    return r
