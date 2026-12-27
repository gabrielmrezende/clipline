"""O baixador com um servidor HTTP de verdade nesta máquina: retomada, queda, arquivo trocado e disco cheio."""

import errno
import hashlib
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from esteira import downloads
from esteira.downloads import Arquivo, ErroDownload, baixar, por_extenso

CONTEUDO = bytes(range(256)) * 12_000  # 3 MB: três pedaços


class Servidor:
    """Serve CONTEUDO. `cortar`: quantos bytes manda antes de fechar cada conexão (None: tudo)."""

    def __init__(self):
        self.pedidos: list[str | None] = []
        self.conteudo, self.cortar, self.aceita_faixa, self.codigos = CONTEUDO, [], True, []
        dono = self

        class Responde(BaseHTTPRequestHandler):
            def do_GET(self):
                faixa = self.headers.get("Range")
                dono.pedidos.append(faixa)
                if dono.codigos:
                    self.send_error(dono.codigos.pop(0))
                    return
                desde = int(faixa.removeprefix("bytes=").rstrip("-")) if faixa and dono.aceita_faixa else 0
                corpo = dono.conteudo[desde:]
                self.send_response(206 if desde else 200)
                if desde:
                    self.send_header("Content-Range", f"bytes {desde}-{len(dono.conteudo) - 1}/{len(dono.conteudo)}")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                limite = dono.cortar.pop(0) if dono.cortar else None
                self.wfile.write(corpo if limite is None else corpo[:limite])

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Responde)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_port}/modelo.onnx"


@pytest.fixture
def servidor():
    s = Servidor()
    yield s
    s.http.shutdown()
    s.http.server_close()


@pytest.fixture
def arquivo(servidor, tmp_path):
    return Arquivo(servidor.url, tmp_path / "modelos" / "modelo.onnx", hashlib.sha256(CONTEUDO).hexdigest(), len(CONTEUDO))


def _sobras(arquivo):
    return sorted(a.name for a in arquivo.destino.parent.iterdir())


def test_baixa_confere_e_a_segunda_vez_nao_faz_nada(servidor, arquivo):
    vistos = []
    assert baixar(arquivo, lambda veio, total: vistos.append((veio, total))) is True
    assert arquivo.destino.read_bytes() == CONTEUDO and _sobras(arquivo) == ["modelo.onnx"]
    assert vistos[-1] == (len(CONTEUDO), len(CONTEUDO)) and vistos == sorted(vistos)
    assert baixar(arquivo) is False and len(servidor.pedidos) == 1


def test_queda_no_meio_continua_de_onde_parou(servidor, arquivo):
    servidor.cortar = [1_200_000, 500_000]
    esperas = []
    assert baixar(arquivo, dormir=esperas.append) is True
    assert arquivo.destino.read_bytes() == CONTEUDO
    assert servidor.pedidos == [None, "bytes=1200000-", "bytes=1700000-"] and len(esperas) == 2


def test_programa_fechado_no_meio_continua_na_proxima_vez(servidor, arquivo):
    arquivo.destino.parent.mkdir(parents=True)
    arquivo.parcial.write_bytes(CONTEUDO[:2_000_000])
    assert baixar(arquivo) is True
    assert servidor.pedidos == ["bytes=2000000-"] and arquivo.destino.read_bytes() == CONTEUDO


def test_servidor_que_ignora_a_retomada_manda_tudo_de_novo(servidor, arquivo):
    servidor.aceita_faixa = False
    arquivo.destino.parent.mkdir(parents=True)
    arquivo.parcial.write_bytes(b"x" * 1000)
    assert baixar(arquivo) is True and arquivo.destino.read_bytes() == CONTEUDO


def test_arquivo_trocado_e_apagado_e_nunca_chega_ao_lugar(servidor, arquivo):
    servidor.conteudo = b"y" * len(CONTEUDO)
    with pytest.raises(ErroDownload, match="SHA-256 não bate"):
        baixar(arquivo)
    assert _sobras(arquivo) == []


def test_pagina_de_erro_no_lugar_do_modelo(servidor, arquivo):
    servidor.conteudo = b"<!doctype html><title>oi</title>"
    with pytest.raises(ErroDownload, match="a internet caiu"):  # menor que o esperado: insiste e desiste
        baixar(arquivo, dormir=lambda s: None)
    assert not arquivo.destino.exists()


def test_pedaco_velho_estragado_ganha_uma_segunda_chance(servidor, arquivo):
    arquivo.destino.parent.mkdir(parents=True)
    arquivo.parcial.write_bytes(b"z" * 1_000_000)
    assert baixar(arquivo) is True
    assert servidor.pedidos == ["bytes=1000000-", None] and arquivo.destino.read_bytes() == CONTEUDO


def test_disco_cheio_diz_isso_e_guarda_o_que_veio(servidor, arquivo):
    def cheio(url, desde):
        resposta = downloads._abrir(url, desde)
        ler, vezes = resposta.read, []

        def read(quanto):
            vezes.append(quanto)
            if len(vezes) == 2:
                raise OSError(errno.ENOSPC, "No space left on device")
            return ler(quanto)

        resposta.read = read
        return resposta

    with pytest.raises(ErroDownload, match="o disco encheu.*continua|o disco encheu.*guardado"):
        baixar(arquivo, abrir=cheio)
    assert arquivo.parcial.stat().st_size == downloads.PEDACO
    assert baixar(arquivo) is True and servidor.pedidos[-1] == f"bytes={downloads.PEDACO}-"


def test_sem_espaco_nem_comeca(servidor, arquivo, monkeypatch):
    monkeypatch.setattr(downloads, "livre", lambda pasta: 1_000_000)
    with pytest.raises(ErroDownload, match="libere mais 202,1 MB"):
        baixar(arquivo)
    assert servidor.pedidos == []


def test_endereco_que_sumiu_nao_insiste(servidor, arquivo):
    servidor.codigos = [404]
    with pytest.raises(ErroDownload, match="resposta 404"):
        baixar(arquivo, dormir=lambda s: pytest.fail("não devia esperar"))
    assert len(servidor.pedidos) == 1


def test_servidor_sobrecarregado_tenta_de_novo(servidor, arquivo):
    servidor.codigos = [503, 429]
    assert baixar(arquivo, dormir=lambda s: None) is True


def test_sem_internet_desiste_com_uma_frase(arquivo, servidor):
    servidor.http.shutdown()
    servidor.http.server_close()
    esperas = []
    with pytest.raises(ErroDownload, match="Rode de novo: continua de onde parou"):
        baixar(arquivo, dormir=esperas.append)
    assert len(esperas) == downloads.TENTATIVAS - 1


def test_duas_janelas_a_segunda_espera_a_primeira(servidor, arquivo):
    arquivo.destino.parent.mkdir(parents=True)
    trava = arquivo.destino.with_name("modelo.onnx.trava")
    trava.write_text(json.dumps({"pid": os.getpid()}), "utf-8")
    esperas = []

    def dormir(segundos):
        esperas.append(segundos)
        arquivo.destino.write_bytes(CONTEUDO)  # a outra janela terminou

    assert baixar(arquivo, dormir=dormir) is False
    assert esperas == [2.0] and servidor.pedidos == []


@pytest.mark.parametrize("numero, texto", [(3_087_284_237, "3,1 GB"), (38_696_353, "38,7 MB"), (2_000_000_000, "2 GB"), (340, "1 KB")])
def test_tamanho_por_extenso(numero, texto):
    assert por_extenso(numero) == texto
