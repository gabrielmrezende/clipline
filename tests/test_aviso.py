"""O aviso no celular contra um servidor HTTP desta máquina. Nada vai ao ntfy.sh."""

import json
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from esteira import aviso, cli, config, fazer
from esteira.config import Config
from esteira.fazer import Resultado

TOPICO = "topico-secreto-k3f9a"


class Servidor:
    def __init__(self, codigo=200, desvio=""):
        pedidos = self.pedidos = []

        class Trata(BaseHTTPRequestHandler):
            def do_POST(self):
                corpo = self.rfile.read(int(self.headers["Content-Length"]))
                pedidos.append((self.path, dict(self.headers), json.loads(corpo)))
                self.send_response(codigo)
                if desvio:
                    self.send_header("Location", desvio)
                self.end_headers()
                self.wfile.write(b"{}")

            do_GET = do_POST

            def log_message(self, *_):
                pass

        self.http = HTTPServer(("127.0.0.1", 0), Trata)
        self.endereco = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def fechar(self):
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture
def servidor():
    s = Servidor()
    yield s
    s.fechar()


@pytest.fixture
def ligar(monkeypatch):
    def usar(endereco, **campos):
        monkeypatch.setattr(config, "atual", lambda: Config(**{"aviso_ntfy": TOPICO, "aviso_servidor": endereco, **campos}))
    return usar


def _cortes(*pares):
    return {n: {"estado": e, "conferencia": c} for n, (e, c) in enumerate(pares, 1)}


@pytest.mark.parametrize("prontos, precisam, texto", [
    (3, 0, "3 cortes prontos para ver"), (1, 0, "1 corte pronto para ver"), (0, 1, "Um corte precisa de você"),
    (2, 2, "2 cortes prontos para ver. 2 cortes precisam de você"), (0, 0, "")])
def test_frases(prontos, precisam, texto):
    assert aviso.frase(prontos, precisam) == texto


def test_a_mensagem_nao_leva_nome_e_o_topico_nao_vai_no_endereco(servidor, ligar):
    ligar(servidor.endereco)
    assert aviso.enviar("3 cortes prontos para ver", "Meu Podcast 12 - Fulano") == ""
    [(caminho, cabecalhos, corpo)] = servidor.pedidos
    assert corpo == {"topic": TOPICO, "title": "Clipline", "message": "3 cortes prontos para ver"}
    assert caminho == "/" and TOPICO not in str(cabecalhos) and socket.gethostname() not in str(cabecalhos) + str(corpo)


def test_o_nome_so_vai_se_o_dono_ligar(servidor, ligar):
    ligar(servidor.endereco + "/", aviso_mostrar_nome=True)
    aviso.enviar("3 cortes prontos para ver", "Meu Podcast 12 - Ação")
    assert servidor.pedidos[0][2]["message"] == "3 cortes prontos para ver: Meu Podcast 12 - Ação"


def test_desligado_nao_abre_conexao(servidor, ligar, monkeypatch):
    monkeypatch.setattr(aviso, "_abrir", lambda *a, **k: pytest.fail("abriu conexão"))
    ligar(servidor.endereco, aviso_ntfy="")
    assert aviso.enviar("oi") == ""


def test_sem_rede_segue_calado_e_a_falha_nao_mostra_o_topico(ligar, capsys):
    with socket.socket() as livre:
        livre.bind(("127.0.0.1", 0))
        porta = livre.getsockname()[1]
    ligar(f"http://127.0.0.1:{porta}")
    assert aviso.enviar("oi") == "o servidor não respondeu"
    recusa = Servidor(403)
    ligar(recusa.endereco)
    assert aviso.enviar("oi") == "o servidor respondeu com o código 403"
    recusa.fechar()
    assert capsys.readouterr() == ("", "")


def test_nao_segue_desvio_para_outro_servidor(servidor, ligar):
    for codigo in (301, 302, 307, 308):
        desvia = Servidor(codigo, servidor.endereco)
        ligar(desvia.endereco)
        assert str(codigo) in aviso.enviar("oi")
        desvia.fechar()
    assert servidor.pedidos == []


def test_topico_sugerido_e_forte_e_cabe_no_ntfy():
    nomes = {aviso.topico_novo() for _ in range(200)}
    assert len(nomes) == 200 and len(set(aviso.LETRAS)) == 32
    assert all(re.fullmatch(r"([a-km-np-z2-9]{5}-){3}[a-km-np-z2-9]{5}", n) for n in nomes)


# --- o fim de um fazer comum ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("resultado, segundos, esperado", [
    (Resultado(fazer.PRONTO, "ok", Path("Ep"), _cortes(("pronto", "passou"), ("pronto", "passou"), ("erro", ""))), 5,
     ["2 cortes prontos para ver. Um corte precisa de você"]),
    (Resultado(fazer.PRONTO, "ok", Path("Ep"), _cortes(("pronto", "não passou"))), 5, ["Um corte precisa de você"]),
    (Resultado(fazer.PRONTO, "ok", Path("Ep"), {}), 900, []),
    (Resultado(fazer.ERRO, "caiu", Path("Ep")), 900, ["Um episódio precisa de você"]),
    (Resultado(fazer.PARADO, "link errado", None), 2, []),  # a pessoa ainda está olhando para a tela
    (Resultado(fazer.ESPERANDO, "1 pergunta", Path("Ep")), 900, [])])
def test_fim_do_fazer(servidor, ligar, resultado, segundos, esperado):
    ligar(servidor.endereco)
    aviso.do_fazer(resultado, 100.0, lambda: 100.0 + segundos)
    assert [corpo["message"] for _, _, corpo in servidor.pedidos] == esperado


def test_fazer_pelo_terminal_e_pelo_painel_avisa_sem_sujar_o_json(servidor, ligar, monkeypatch, capsys):
    ligar(servidor.endereco, auto_motor="sessao")
    monkeypatch.setattr(fazer, "fazer", lambda *a, **k: Resultado(fazer.PRONTO, "ok", Path("Ep"), _cortes(("pronto", "passou"))))
    assert cli.principal(["fazer", "x", "--json"]) == 0
    saida = capsys.readouterr()
    assert json.loads(saida.out)["estado"] == "pronto" and TOPICO not in saida.out + saida.err
    assert servidor.pedidos[0][2]["message"] == "1 corte pronto para ver"


# --- o comando ------------------------------------------------------------------------------------------------------


def test_comando_explica_e_sugere(ligar, capsys):
    ligar("https://ntfy.sh", aviso_ntfy="")
    assert cli.principal(["aviso"]) == 0
    saida = capsys.readouterr().out
    assert re.search(r'ntfy = "[a-z2-9]{5}(-[a-z2-9]{5}){3}"', saida) and "vale como senha" in saida
    assert cli.principal(["aviso", "--testar"]) == 1


def test_comando_ligado_nao_mostra_o_topico_e_testa(servidor, ligar, capsys):
    ligar(servidor.endereco)
    assert cli.principal(["aviso"]) == 0 and cli.principal(["aviso", "--testar"]) == 0
    assert TOPICO not in capsys.readouterr().out and len(servidor.pedidos) == 1
    recusa = Servidor(500)
    ligar(recusa.endereco)
    assert cli.principal(["aviso", "--testar"]) == 1
    recusa.fechar()
    saida = capsys.readouterr()
    assert saida.err == "O aviso não saiu: o servidor respondeu com o código 500.\n"


# --- a configuração -------------------------------------------------------------------------------------------------


def _ler(tmp_path, texto):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text(f"[aviso]\n{texto}\n", "utf-8")
    return config.ler(arquivo)


@pytest.mark.parametrize("servidor", ["https://ntfy.sh", "https://ntfy.exemplo.com:8443/", "http://192.168.0.10:8080",
                                      "http://localhost", "http://nas.local", "http://raspberry"])
def test_config_aceita(tmp_path, servidor):
    ajustes = _ler(tmp_path, f'ntfy = "{TOPICO}"\nservidor = "{servidor}"\nmostrar_nome = true')
    assert (ajustes.aviso_ntfy, ajustes.aviso_servidor, ajustes.aviso_mostrar_nome) == (TOPICO, servidor, True)
    assert TOPICO not in repr(ajustes)


@pytest.mark.parametrize("texto", [
    f'ntfy = "https://ntfy.sh/{TOPICO}"', f'ntfy = "{TOPICO} "', f'ntfy = "{TOPICO}ç"', f'ntfy = "{TOPICO * 9}"', f'ntfy = ["{TOPICO}"]',
    f'servidor = "http://ntfy.sh"\nntfy = "{TOPICO}"', f'servidor = "https://ana:{TOPICO}@ntfy.sh"',
    f'servidor = "https://ntfy.sh/{TOPICO}"', f'servidor = "ftp://x/{TOPICO}"', 'servidor = "https://ntfy.sh:99999"',
    'servidor = "http://8.8.8.8"', "topico = 1"])
def test_config_recusa_sem_repetir_o_topico(tmp_path, texto):
    with pytest.raises(config.ErroConfig, match="aviso") as erro:
        _ler(tmp_path, texto)
    assert TOPICO not in str(erro.value)
