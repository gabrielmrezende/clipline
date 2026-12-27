"""Serviço ocupado, lento ou fora do ar: um momento espera, os outros seguem, e nada passa do prazo."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from esteira import servicos
from esteira.fluxo_imagens import buscar_episodio
from esteira.pedidos import Momento, ler_pedidos
from esteira.servicos import Memoria, Ocupado, Portas, Prazo, Servicos
from tests.auxiliares_fotos import OCUPADA, pagina, servidor_de_fotos
from tests.test_fluxo_imagens import _episodio


@pytest.fixture(autouse=True)
def rapido(monkeypatch):
    """As mesmas regras, em décimos de segundo."""
    monkeypatch.setattr(servicos, "ESPERA_INICIAL", 0.1)
    monkeypatch.setattr(servicos, "ESPERA_MINIMA", 0.05)
    monkeypatch.setattr(servicos, "LIMITE_DO_PEDIDO", 0.6)
    for nome in ("COMMONS", "WIKIDATA", "NASA"):
        antigo = getattr(servicos, nome)
        monkeypatch.setattr(servicos, nome, servicos.Servico(antigo.nome, antigo.url, 0.0))


def _foto(inicio, busca, **extra):
    return Momento(inicio, inicio + 3, "fala", "foto", busca.title(), busca=busca, **extra)


def _achou(servidor, nome):
    return {"query": {"pages": [pagina(servidor.url, nome)]}}


def test_ocupada_para_sempre_nao_passa_do_prazo_nem_insiste(tmp_path):
    ep, corte = _episodio(tmp_path, [_foto(5.0 * i, f"termo {i}") for i in range(4)])
    with servidor_de_fotos(lambda p, vez: OCUPADA) as s:
        inicio = time.monotonic()
        resultado = buscar_episodio(ep, None, [], servicos=s.servicos(prazo=1.0))[1]
        assert time.monotonic() - inicio < 2.0
    assert resultado.startswith("ok com alertas") and "momento 4 ficou para depois (o Wikimedia estava ocupado)" in resultado
    momentos = ler_pedidos(corte / "trabalho")
    assert all(m.pendente and not m.descartar and not m.motivo for m in momentos)  # não parece "não existe foto"
    assert len(s.pedidos) <= 5  # espera que dobra: 0,1 + 0,2 + 0,4 s; e a porta fechada vale para os quatro momentos


def test_o_corte_seguinte_nao_espera_de_novo_por_quem_segue_ocupado(tmp_path):
    ep, _ = _episodio(tmp_path, [_foto(5.0, "um")])
    portas = Portas()
    with servidor_de_fotos(lambda p, vez: OCUPADA) as s:
        buscar_episodio(ep, None, [], servicos=s.servicos(1.0, portas=portas))
        feitos, inicio = len(s.pedidos), time.monotonic()
        portas.livre_em = {porta: time.monotonic() + 30 for porta in portas.livre_em}
        buscar_episodio(ep, None, [], servicos=s.servicos(1.0, portas=portas))
        assert time.monotonic() - inicio < 0.5 and len(s.pedidos) == feitos


def test_ocupada_duas_vezes_e_depois_responde(tmp_path):
    ep, corte = _episodio(tmp_path, [_foto(5.0, "gripen")])
    with servidor_de_fotos(lambda p, vez: OCUPADA if vez <= 2 else _achou(s, "Gripen")) as s:
        assert buscar_episodio(ep, None, [], servicos=s.servicos(5.0)) == {1: "ok"}
        assert len(s.pedidos) == 3
    m = ler_pedidos(corte / "trabalho")[0]
    assert [c["titulo"] for c in m.candidatas] == ["File:Gripen.jpg"] and m.pendente == ""


def test_lenta_vira_pendente_e_os_outros_momentos_seguem(tmp_path):
    def regra(params, vez):
        return ("espera", 5.0, {}) if params["gsrsearch"].startswith("lenta") else _achou(s, "Rapida")

    ep, corte = _episodio(tmp_path, [_foto(5.0, "rápida"), _foto(12.0, "lenta")])
    with servidor_de_fotos(regra) as s:
        inicio = time.monotonic()
        buscar_episodio(ep, None, [], servicos=s.servicos(1.5))
        assert time.monotonic() - inicio < 2.5
    rapida, lenta = ler_pedidos(corte / "trabalho")
    assert len(rapida.candidatas) == 1 and not rapida.pendente
    assert "demorou demais" in lenta.pendente and lenta.candidatas == []


def test_resposta_aos_pingos_tambem_tem_limite():
    with servidor_de_fotos(lambda p, vez: ("pinga", 0.05)) as s:
        inicio = time.monotonic()
        with pytest.raises(Ocupado, match="demorou demais"):
            s.servicos().commons({"action": "query"})
        assert time.monotonic() - inicio < 2.0


def test_um_momento_ocupado_nao_tira_as_fotos_do_corte(tmp_path):
    def regra(params, vez):
        return OCUPADA if params["gsrsearch"].startswith("azarada") else _achou(s, "Boa")

    ep, corte = _episodio(tmp_path, [_foto(5.0, "boa"), _foto(12.0, "azarada")])
    with servidor_de_fotos(regra) as s:
        resultado = buscar_episodio(ep, None, [], servicos=s.servicos(0.8))[1]
    boa, azarada = ler_pedidos(corte / "trabalho")
    assert len(boa.candidatas) == 1 and azarada.pendente and "momento 2 ficou para depois" in resultado
    assert (corte / "trabalho" / "candidatas" / "01-1.jpg").is_file()


def test_retry_after_e_respeitado():
    with servidor_de_fotos(lambda p, vez: ("http", 429, {"Retry-After": "1"}) if vez == 1 else {"ok": 1}) as s:
        meus = s.servicos(5.0)
        with pytest.raises(Ocupado) as erro:
            meus.commons({"action": "query"})
        assert meus.esperar({erro.value.porta}) and meus.commons({"action": "query"}) == {"ok": 1}
        assert s.horas[1] - s.horas[0] >= 1.0


def test_retry_after_maior_que_o_prazo_nao_espera():
    with servidor_de_fotos(lambda p, vez: ("http", 503, {"Retry-After": "600"})) as s:
        meus, inicio = s.servicos(5.0), time.monotonic()
        with pytest.raises(Ocupado) as erro:
            meus.commons({"action": "query"})
        assert not meus.esperar({erro.value.porta})
        assert time.monotonic() - inicio < 1.0


def test_429_fecha_todas_as_portas_do_servidor_e_so_dele():
    def regra(params, vez):
        return ("http", 429, {"Retry-After": "600"}) if "gsrsearch" in params else {"collection": {"items": []}}

    with servidor_de_fotos(regra) as s:
        meus = s.servicos(5.0)
        with pytest.raises(Ocupado, match="diminuir o ritmo"):
            meus.commons({"action": "query", "generator": "search", "gsrsearch": "x"})
        with pytest.raises(Ocupado):
            meus.commons({"action": "query", "titles": "File:A.jpg"})
        assert len(s.pedidos) == 1  # nem perguntou: o Wikimedia pediu calma para tudo
        assert meus.perguntar(servicos.NASA, {"q": "lua"}) and len(s.pedidos) == 2


def test_429_sem_prazo_para_esperar_termina_o_corte_sem_foto(tmp_path):
    ep, corte = _episodio(tmp_path, [_foto(5.0 * i, f"termo {i}") for i in range(4)])
    with servidor_de_fotos(lambda p, vez: ("http", 429, {"Retry-After": "600"})) as s:
        inicio = time.monotonic()
        resultado = buscar_episodio(ep, None, [], servicos=s.servicos(30.0))[1]
        assert time.monotonic() - inicio < 3.0 and len(s.pedidos) == 1
    assert "ficou para depois" in resultado and all(m.pendente for m in ler_pedidos(corte / "trabalho"))


def test_uma_busca_por_vez_mesmo_com_varios_cortes():
    dentro, juntas = [], []

    def regra(params, vez):
        dentro.append(1)
        juntas.append(len(dentro))
        time.sleep(0.05)
        dentro.pop()
        return {"ok": 1}

    portas = Portas()
    with servidor_de_fotos(regra) as s, ThreadPoolExecutor(4) as grupo:
        cortes = [s.servicos(10.0, portas=portas) for _ in range(4)]
        list(grupo.map(lambda k: cortes[k].commons({"action": "query", "titles": f"File:{k}.jpg"}), range(4)))
    assert juntas == [1, 1, 1, 1]


def test_busca_ocupada_nao_fecha_as_paginas_do_commons():
    with servidor_de_fotos(lambda p, vez: OCUPADA if "gsrsearch" in p else {"query": {}}) as s:
        meus = s.servicos()
        with pytest.raises(Ocupado):
            meus.commons({"action": "query", "generator": "search", "gsrsearch": "x"})
        assert meus.commons({"action": "query", "titles": "File:A.jpg"}) == {"query": {}}


def test_a_segunda_vez_sai_da_memoria_e_erro_nao_fica_guardado(tmp_path):
    hora = [1000.0]
    memoria = Memoria(tmp_path / "memoria", validade=100, agora=lambda: hora[0])
    with servidor_de_fotos(lambda p, vez: OCUPADA if vez == 1 else {"vez": vez}) as s:
        with pytest.raises(Ocupado):
            s.servicos(memoria=memoria).commons({"action": "query"})
        assert s.servicos(memoria=memoria).commons({"action": "query"}) == {"vez": 2}
        assert s.servicos(memoria=memoria).commons({"action": "query"}) == {"vez": 2} and len(s.pedidos) == 2
        hora[0] += 101  # venceu: licença e categoria mudam
        assert s.servicos(memoria=memoria).commons({"action": "query"}) == {"vez": 3}


def test_pedido_que_o_servico_recusa_nao_e_ocupado():
    with servidor_de_fotos(lambda p, vez: {"error": {"code": "badvalue", "info": "termo ruim"}}) as s:
        with pytest.raises(ValueError, match="badvalue: termo ruim"):
            s.servicos().commons({"action": "query"})
    with servidor_de_fotos(lambda p, vez: ("http", 404, {})) as s, pytest.raises(ValueError, match="404"):
        s.servicos().commons({"action": "query"})


def test_sem_rede_e_temporario():
    meus = Servicos(Prazo(5), portas=Portas(), enderecos={servicos.COMMONS.url: "http://127.0.0.1:9"})
    with pytest.raises(Ocupado, match="não respondeu|demorou"):
        meus.commons({"action": "query"})


def test_so_o_que_falta_e_procurado_e_as_escolhas_ficam(tmp_path):
    pronta = _foto(5.0, "pronta", candidatas=[{"titulo": "File:Pronta.jpg"}], escolhas=[1], url=["u"], bytes=[1], resumidas=[1])
    ep, corte = _episodio(tmp_path, [pronta, _foto(12.0, "nova", pendente="o Wikimedia estava ocupado")])
    with servidor_de_fotos(lambda p, vez: _achou(s, "Nova")) as s:
        assert buscar_episodio(ep, None, [], so_faltam=True, servicos=s.servicos()) == {1: "ok"}
        assert [p["gsrsearch"] for p in s.pedidos] == ["nova filetype:bitmap"]
    antiga, nova = ler_pedidos(corte / "trabalho")
    assert antiga.escolhas == [1] and antiga.url == ["u"]
    assert nova.candidatas and nova.pendente == ""
