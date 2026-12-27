"""Os ajudantes do instalador: build do painel em dia, atalho, abrir o painel e o zip de uma versão."""

import importlib
import re
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from esteira import canal

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


@pytest.fixture
def script(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return importlib.import_module


@pytest.fixture
def painel(tmp_path):
    fonte, estatico = tmp_path / "painel-web", tmp_path / "estatico"
    (fonte / "src").mkdir(parents=True)
    estatico.mkdir()
    (fonte / "index.html").write_bytes(b"<html>\n</html>\n")
    (fonte / "src" / "App.tsx").write_bytes(b"const a = 1;\n")
    return fonte, estatico


def test_painel_em_dia_so_com_o_build_deste_codigo(script, painel):
    web, (fonte, estatico) = script("painel_web"), painel
    assert not web.em_dia(fonte, estatico)
    (estatico / "index.html").write_text("pronto", "utf-8")
    assert not web.em_dia(fonte, estatico)  # build feito à mão, sem marca: na dúvida, refaz
    (estatico / web.MARCA).write_text(web.resumo(fonte) + "\n", "utf-8")
    assert web.em_dia(fonte, estatico)
    (fonte / "src" / "App.tsx").write_bytes(b"const a = 1;\r\n")  # o git do Windows troca o fim de linha
    (fonte / "src" / "App.test.tsx").write_bytes(b"teste\n")
    assert web.em_dia(fonte, estatico)
    (fonte / "src" / "App.tsx").write_bytes(b"const a = 2;\n")  # git pull com painel novo
    assert not web.em_dia(fonte, estatico)


def test_build_sem_npm_ou_com_falha_nao_grava_a_marca(script, monkeypatch, painel, capsys):
    web, (fonte, estatico) = script("painel_web"), painel
    monkeypatch.setattr(web, "FONTE", fonte)
    monkeypatch.setattr(web, "ESTATICO", estatico)
    monkeypatch.setattr(web.shutil, "which", lambda nome: None)
    assert not web.construir() and "Node.js" in capsys.readouterr().err
    monkeypatch.setattr(web.shutil, "which", lambda nome: "npm")
    rodados = []

    def rodar(argumentos, **opcoes):
        rodados.append(argumentos[1])
        return subprocess.CompletedProcess(argumentos, 1 if argumentos[1] == "run" else 0, f"saída do {argumentos[1]}")

    assert not web.construir(rodar) and rodados == ["ci", "run"] and not (estatico / web.MARCA).exists()
    erro = capsys.readouterr().err
    assert "saída do run" in erro and "saída do ci" not in erro  # só mostra o npm quando ele falha
    assert web.construir(lambda argumentos, **opcoes: subprocess.CompletedProcess(argumentos, 0, ""))
    assert (estatico / web.MARCA).read_text("utf-8").strip() == web.resumo(fonte)


def test_zip_leva_o_painel_na_pasta_certa(script, tmp_path, painel):
    zipador, (_, estatico) = script("gerar_zip"), painel
    (estatico / "assets").mkdir()
    (estatico / "assets" / "app.js").write_text("1", "utf-8")
    pacote = tmp_path / "a.zip"
    with zipfile.ZipFile(pacote, "w") as z:
        z.writestr("clipline-1/README.md", "oi")
    assert zipador.acrescentar_painel(pacote, "clipline-1/", estatico) == 1
    with zipfile.ZipFile(pacote) as z:
        assert z.namelist() == ["clipline-1/README.md", "clipline-1/esteira/painel/estatico/assets/app.js"]


def test_atalho_do_mac_abre_o_painel(script, tmp_path):
    atalho = script("criar_atalho").criar(tmp_path, "darwin", "/opt/meu canal/.venv/bin/python")
    texto = atalho.read_text("utf-8")
    assert atalho.name == "Clipline.command" and texto.startswith("#!/bin/sh\ncd ")
    assert "'/opt/meu canal/.venv/bin/python'" in texto and "abrir_painel.py" in texto
    assert script("criar_atalho").criar(tmp_path, "linux", "python") is None


@pytest.mark.skipif(sys.platform != "win32", reason="atalho do Windows")
def test_atalho_do_windows_com_acento_e_espaco(script, tmp_path):
    pasta = tmp_path / "Área de trabalho"
    pasta.mkdir()
    atalho = script("criar_atalho").criar(pasta)
    assert atalho == pasta / "Clipline.lnk" and atalho.is_file()
    ler = f"(New-Object -ComObject WScript.Shell).CreateShortcut('{atalho}') | ForEach-Object {{ $_.TargetPath; $_.Arguments }}"
    alvo, argumentos = subprocess.run(["powershell", "-NoProfile", "-Command", ler], capture_output=True, text=True).stdout.split("\n")[:2]
    assert Path(alvo.strip()).name == Path(sys.executable).name and "abrir_painel.py" in argumentos


@pytest.fixture
def servidor():
    class Responde(BaseHTTPRequestHandler):
        pagina = b"<html><title>clipline - Painel</title></html>"

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.pagina)

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Responde)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http, Responde
    http.shutdown()
    http.server_close()


def test_abrir_painel_reaproveita_o_que_ja_esta_no_ar(script, servidor, monkeypatch):
    abrir, (http, responde) = script("abrir_painel"), servidor
    porta, abertos = http.server_port, []
    monkeypatch.setattr(abrir.webbrowser, "open", abertos.append)
    assert abrir.principal(lambda *a, **k: pytest.fail("abriu um segundo painel"), porta) == 0
    assert abertos == [f"http://127.0.0.1:{porta}/"]
    responde.pagina = b"<html><title>Outro programa</title></html>"
    assert not abrir.no_ar(porta)


def test_abrir_painel_espera_ele_responder(script, servidor):
    abertos = []
    assert script("abrir_painel").abrir_quando_responder(servidor[0].server_port, 5, abertos.append)
    assert len(abertos) == 1
    assert not script("abrir_painel").abrir_quando_responder(1, 0.1, abertos.append)


def test_os_dois_instaladores_dizem_a_mesma_coisa():
    ps1, sh = (SCRIPTS / "instalar.ps1").read_text("utf-8-sig"), (SCRIPTS / "instalar.sh").read_text("utf-8")
    versao = re.search(r"UvVersao = '([\d.]+)'", ps1).group(1)
    assert f"UV_VERSAO={versao}\n" in sh
    somas = re.findall(r"\b[0-9a-f]{64}\b", ps1 + sh)
    assert len(somas) == len(set(somas)) == 5
    for texto in ("painel,entrada", "--so-faltas", "criar_atalho.py", "painel_web.py", "python-build-standalone",
                  "clique em Fazer os cortes", "PYTHON_MANAGER_AUTOMATIC_INSTALL", canal.SOBRE_AS_FOTOS.strip().split("\n")[0],
                  "Posso pôr essas fotos nos seus cortes sem perguntar a cada vez?", "--fotos-livres"):
        assert texto in ps1 and texto in sh, texto
    assert (SCRIPTS / "instalar.ps1").read_bytes().startswith(b"\xef\xbb\xbf")  # sem o BOM, o PowerShell 5.1 erra os acentos


@pytest.mark.parametrize("argumentos, trecho", [
    (["--idioma", "português"], "código como pt"), (["--canal"], "precisa de um valor"), (["--nada"], "opção desconhecida"),
])
def test_instalar_sh_recusa_opcao_errada_sem_mexer_em_nada(argumentos, trecho):
    import shutil

    bash = shutil.which("bash")
    if bash is None or Path(bash).parent.name.lower() == "system32":  # o bash.exe do System32 é o do WSL
        pytest.skip("sem bash")
    saida = subprocess.run([bash, str(SCRIPTS / "instalar.sh"), *argumentos], capture_output=True, text=True, encoding="utf-8")
    assert saida.returncode == 1 and trecho in saida.stderr and saida.stdout == ""
