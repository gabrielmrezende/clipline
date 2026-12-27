"""O fuso do canal: nomes, horário de verão, configuração e o que aparece nos resumos."""

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from esteira import canal, config, diagnostico, fuso
from esteira.config import Config
from esteira.publicar import comandos
from esteira.publicar.agendar import ErroAgendar, data_por_extenso, ler_data, no_horario_do_canal
from esteira.publicar.fila import Item, gravar_fila
from tests.auxiliares_publicar import DATA, FUSO

NOVA_YORK = "America/New_York"
AGORA = datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)
com_base = pytest.mark.skipif(not fuso.tem_base(), reason="sem a lista de fusos do mundo (pacote tzdata)")


def _sem_base(monkeypatch):
    monkeypatch.setattr(fuso, "_abrir", lambda nome: None)


@pytest.fixture
def em_nova_york(monkeypatch):
    monkeypatch.setattr(config, "atual", lambda: Config(fuso=NOVA_YORK))


# --- nomes -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("nome, esperado", [
    ("America/Sao_Paulo", "Brasília"), (NOVA_YORK, "Nova York"), ("Europe/Lisbon", "Lisboa"),
    ("America/Chicago", "Chicago"), ("America/Argentina/Buenos_Aires", "Buenos Aires"), ("UTC", "UTC"),
])
def test_cidade_e_nome_de_gente(nome, esperado):
    assert fuso.cidade(nome) == esperado


@com_base
def test_todas_as_cidades_da_lista_existem():
    assert [nome for nome in fuso.CIDADES if fuso.conferir(nome)] == []


@com_base
@pytest.mark.parametrize("nome", ["America/Nova_York", "Brasília", "", "../segredo", "America", "-03:00"])
def test_nome_errado_diz_como_escrever(nome):
    assert "America/New_York" in fuso.conferir(nome)
    with pytest.raises(fuso.ErroFuso, match="não conheço o fuso"):
        fuso.zona(nome)


def test_sem_a_base_brasilia_continua_e_os_outros_dizem_o_que_instalar(monkeypatch):
    _sem_base(monkeypatch)
    assert fuso.zona(fuso.PADRAO).utcoffset(None) == timedelta(hours=-3)
    assert fuso.conferir(NOVA_YORK) is None  # o clipline.toml não quebra por falta de um pacote
    with pytest.raises(fuso.ErroFuso, match="pip install tzdata"):
        fuso.zona(NOVA_YORK)
    assert fuso.conferir("Nova York") is not None


# --- horário de verão --------------------------------------------------------------------------------------------


@com_base
def test_hora_que_nao_existe_e_recusada_com_a_que_vale(em_nova_york):
    with pytest.raises(ErroAgendar, match="02:30 não existe em 08/03/2026: o relógio adianta nesse dia. Use 03:30"):
        ler_data("2026-03-08 02:30", AGORA)
    proxima = fuso.hora_mais_proxima(datetime(2026, 3, 8, 2, 30), fuso.zona(NOVA_YORK))
    assert proxima.isoformat() == "2026-03-08T03:30:00-04:00"


@com_base
def test_hora_que_acontece_duas_vezes_vale_a_primeira_e_o_resumo_diz(em_nova_york):
    data = ler_data("2026-11-01 01:30", AGORA)
    assert data.isoformat() == "2026-11-01T01:30:00-04:00"
    assert data_por_extenso(data) == "domingo, 01/11/2026 às 01:30 (Nova York, antes de o relógio atrasar)"


@com_base
def test_a_mesma_hora_do_relogio_ja_passou_na_segunda_volta(em_nova_york):
    segunda_volta = datetime(2026, 11, 1, 6, 10, tzinfo=timezone.utc)  # 01:10 pela segunda vez
    with pytest.raises(ErroAgendar, match="data no passado"):
        ler_data("2026-11-01 01:30", segunda_volta.astimezone(fuso.zona(NOVA_YORK)))


@com_base
@pytest.mark.parametrize("escrita, gravada", [
    ("2026-03-07 18:00", "2026-03-07T18:00:00-05:00"), ("2026-03-08 18:00", "2026-03-08T18:00:00-04:00"),
])
def test_o_deslocamento_muda_com_o_verao(em_nova_york, escrita, gravada):
    data = ler_data(escrita, AGORA)
    assert data.isoformat() == gravada and data_por_extenso(data).endswith("às 18:00 (Nova York)")


def test_sem_a_chave_nada_muda(monkeypatch):
    monkeypatch.setattr(config, "atual", Config)
    data = ler_data("2026-11-08 18:00", AGORA)
    assert data == DATA and data.isoformat() == "2026-11-08T18:00:00-03:00"
    assert data_por_extenso(data) == "domingo, 08/11/2026 às 18:00 (Brasília)"


# --- o que já estava na fila -------------------------------------------------------------------------------------


@com_base
def test_item_da_fila_guarda_o_momento_e_aparece_no_relogio_do_canal(em_nova_york, tmp_path, capsys):
    gravar_fila(tmp_path, [Item(1, "tiktok", DATA.isoformat())], base=tmp_path)
    no_canal = no_horario_do_canal(DATA.isoformat())
    assert no_canal == DATA and no_canal.isoformat() == "2026-11-08T16:00:00-05:00"
    args = type("Args", (), {"pasta": str(tmp_path)})
    assert comandos.mostrar_fila(args) == 0
    assert "08/11 16:00" in capsys.readouterr().out
    assert DATA.isoformat() in (tmp_path / "postagens.json").read_text("utf-8")


# --- configuração ------------------------------------------------------------------------------------------------


def _ler(tmp_path, texto):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text(texto, "utf-8")
    return config.ler(arquivo)


def test_chave_no_toml(tmp_path):
    assert _ler(tmp_path, '[canal]\nnome = "X"\n').fuso == "America/Sao_Paulo"
    lida = _ler(tmp_path, '[canal]\nfuso = "Europe/Lisbon"\n')
    assert lida.fuso == "Europe/Lisbon" and lida.extras == {}


@pytest.mark.parametrize("valor", ['"Nova York"', "3", '""'])
def test_fuso_errado_no_toml(tmp_path, valor):
    with pytest.raises(config.ErroConfig, match="clipline.toml: .*fuso"):
        _ler(tmp_path, f"[canal]\nfuso = {valor}\n")


def test_doctor_mostra_o_fuso_ou_o_que_instalar(monkeypatch):
    assert [(i.estado, i.detalhe) for i in diagnostico._fuso(Config())] == [("ok", "Brasília (America/Sao_Paulo)")]
    assert diagnostico._fuso(None) == []
    _sem_base(monkeypatch)
    item, = diagnostico._fuso(Config(fuso=NOVA_YORK))
    assert item.estado == "falta" and "tzdata" in item.detalhe


# --- clipline init -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("ambiente, sistema, esperado", [
    ({"TZ": "Europe/Lisbon"}, "America/Recife", "Europe/Lisbon"),
    ({"TZ": ":Europe/Lisbon"}, None, "Europe/Lisbon"),
    ({}, "America/Recife", "America/Recife"),
    ({"TZ": "EST5EDT"}, "America/Recife", "America/Recife"),
    ({}, "Etc/UTC", None), ({}, "UTC", None), ({}, "", None), ({}, None, None),
])
def test_fuso_deste_computador(ambiente, sistema, esperado):
    assert fuso.do_computador(ambiente, lambda: sistema) == esperado


@pytest.mark.parametrize("caminho, esperado", [
    ("/usr/share/zoneinfo/Europe/Lisbon", "Europe/Lisbon"),
    ("/var/db/timezone/zoneinfo/America/New_York", "America/New_York"),
    ("/usr/share/zoneinfo.default/America/Argentina/Buenos_Aires", "America/Argentina/Buenos_Aires"),
    ("/etc/localtime", None),
])
def test_fuso_pelo_destino_do_localtime(caminho, esperado):
    assert fuso.do_caminho(caminho) == esperado


@pytest.mark.skipif(os.name != "nt", reason="o ICU do Windows")
def test_windows_responde_um_nome_da_base():
    assert fuso.conferir(fuso._do_windows()) is None


def _toml(**mudancas):
    novo = canal.Canal("Meu Canal", "@meucanal", "", **mudancas)
    return canal.texto_do_toml(novo, None, [], "Logos/logo.png")


def test_init_escreve_o_fuso_quando_encontra(tmp_path):
    assert _ler(tmp_path, _toml(fuso="Europe/Lisbon")).fuso == "Europe/Lisbon"
    sem = _toml()
    assert '# fuso = "America/Sao_Paulo"' in sem and _ler(tmp_path, sem).fuso == "America/Sao_Paulo"


def test_init_usa_o_do_computador_ou_a_flag(tmp_path, monkeypatch):
    import argparse

    monkeypatch.setattr(fuso, "do_computador", lambda: "America/Recife")
    parser = argparse.ArgumentParser()
    canal.registrar(parser.add_subparsers())
    assert canal.montar_canal(parser.parse_args(["init"]), tmp_path, None).fuso == "America/Recife"
    com_flag = canal.montar_canal(parser.parse_args(["init", "--fuso", "Europe/Lisbon"]), tmp_path, None)
    assert com_flag.fuso == "Europe/Lisbon"
    assert canal.conferir(canal.Canal("X", "@x", "", fuso="Marte Norte")) != []


def test_o_modulo_so_usa_a_biblioteca_padrao():
    """O init importa este módulo antes de o venv existir."""
    codigo = ("import sys, esteira.fuso; "
              "sys.exit(any(m.split('.')[0] in ('keyring', 'cv2', 'PIL', 'fastapi') for m in sys.modules))")
    assert subprocess.run([sys.executable, "-c", codigo]).returncode == 0
