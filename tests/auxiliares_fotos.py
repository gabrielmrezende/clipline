"""Um serviço de fotos de mentira, em localhost: responde, fica ocupado, demora ou pinga a resposta, como mandarem."""

import io
import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

from PIL import Image

from esteira import servicos

OCUPADA = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}


def foto_jpeg(cor=(200, 50, 50), tamanho=(500, 320)) -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(saida, "JPEG")
    return saida.getvalue()


class ServidorDeFotos:
    """`regra(params, vez)` decide cada pedido: um dict vira JSON; ("espera", s, dict) demora; ("pinga", s) manda um byte
    a cada `s` segundos; ("http", código, cabeçalhos) recusa. `vez` conta os pedidos com os mesmos parâmetros."""

    def __init__(self, regra):
        self.regra, self.pedidos, self.horas = regra, [], []
        self._vezes, self._parar = {}, threading.Event()
        dono = self

        class Atende(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                endereco = urlsplit(self.path)
                params = {k: v[0] for k, v in parse_qs(endereco.query).items()}
                if endereco.path.endswith(".jpg"):
                    return self._corpo(foto_jpeg(), "image/jpeg")
                chave = json.dumps(params, sort_keys=True)
                dono._vezes[chave] = dono._vezes.get(chave, 0) + 1
                dono.pedidos.append(params)
                dono.horas.append(time.monotonic())
                resposta = dono.regra(params, dono._vezes[chave])
                if isinstance(resposta, tuple) and resposta[0] == "http":
                    self.send_response(resposta[1])
                    for nome, valor in resposta[2].items():
                        self.send_header(nome, valor)
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                if isinstance(resposta, tuple) and resposta[0] == "pinga":
                    return self._pingar(resposta[1])
                if isinstance(resposta, tuple):
                    dono._parar.wait(resposta[1])
                    resposta = resposta[2]
                self._corpo(json.dumps(resposta).encode("utf-8"), "application/json")

            def _corpo(self, corpo, tipo):
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", tipo)
                    self.send_header("Content-Length", str(len(corpo)))
                    self.end_headers()
                    self.wfile.write(corpo)
                except OSError:
                    pass  # quem pediu já desistiu

            def _pingar(self, intervalo):
                self.send_response(200)
                self.send_header("Content-Length", "100000")
                self.end_headers()
                try:
                    while not dono._parar.wait(intervalo):
                        self.wfile.write(b" ")
                        self.wfile.flush()
                except OSError:
                    pass

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), Atende)
        self._http.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._http.server_port}"
        threading.Thread(target=self._http.serve_forever, args=(0.02,), daemon=True).start()

    def servicos(self, prazo: float = 60.0, memoria=None, portas=None) -> servicos.Servicos:
        todos = {s.url: self.url for s in (servicos.COMMONS, servicos.WIKIDATA, servicos.NASA, *servicos.WIKIPEDIAS)}
        return servicos.Servicos(servicos.Prazo(prazo), memoria, portas or servicos.Portas(), enderecos=todos)

    def fechar(self):
        self._parar.set()
        self._http.shutdown()
        self._http.server_close()


@contextmanager
def servidor_de_fotos(regra):
    servidor = ServidorDeFotos(regra)
    try:
        yield servidor
    finally:
        servidor.fechar()


def pagina(servidor_url: str, nome: str, ordem: int = 1, **info) -> dict:
    """Um arquivo do Commons como a API devolve, com a miniatura no servidor de mentira."""
    na_url = quote(nome)
    padrao = {"thumburl": f"{servidor_url}/500px-{na_url}.jpg", "url": f"{servidor_url}/{na_url}.jpg", "mime": "image/jpeg",
              "width": 2000, "height": 1300,
              "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"}, "Artist": {"value": "Fulano"}}}
    return {"title": f"File:{nome}.jpg", "index": ordem, "imageinfo": [{**padrao, **info}]}
