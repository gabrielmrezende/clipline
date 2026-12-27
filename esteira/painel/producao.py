"""O `clipline fazer` pedido no painel: um vídeo de cada vez, num processo à parte.

Um processo próprio porque transcrever leva horas e ocupa a placa de vídeo: assim o painel continua leve, uma falha do
Whisper não o derruba e "Parar" encerra tudo de uma vez. O `fazer` guarda cada passo no disco, então parar não perde o
que já ficou pronto e "Continuar" segue dali.

A lista fica em `<pasta de cortes>/painel-fazer.json`: quem reabre o painel vê o que ficou pela metade.
"""

import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from esteira.caminhos import AUTOMACAO, garantir_escrita, gravar_atomico
from esteira.fazer import ERRO, ESPERANDO, FAZENDO, PARADO, PASSOS, PEDIDO_DO_PAINEL, PRONTO, e_link
from esteira.motor import MARCAS_DE_SESSAO

ARQUIVO = "painel-fazer.json"
NA_FILA, PARANDO, INTERROMPIDO = "na fila", "parando", "interrompido"
ATIVOS = (NA_FILA, FAZENDO, PARANDO)
LIMITE = 20
LINHAS_GUARDADAS = 200
FECHOU = "O painel fechou antes de terminar. O que já ficou pronto está guardado."
PAROU = "Você parou aqui. O que já ficou pronto está guardado."
BAIXANDO = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")

Dizer = Callable[[str], None]
# Recebe os argumentos do clipline e quem ouve cada linha; devolve o código de saída.
Executar = Callable[[list[str], Dizer, threading.Event, dict[str, str]], int]


class JaPedido(Exception):
    pass


@dataclass
class Item:
    id: str
    alvo: str  # link, caminho do vídeo ou pasta do episódio
    titulo: str
    estado: str
    criado: float
    quantos: int | None = None
    baixar: bool = False  # o dono disse, com um clique, que tem direito a este vídeo
    fotos: bool = False  # o dono autorizou, com um clique, baixar as fotos livres escolhidas neste episódio
    sobre: str | None = None  # o assunto pedido; "" é um pedido novo sem assunto, None é continuar um que parou
    mais: int | None = None  # quantos cortes a mais, num episódio que já tem os dele
    estilo: str = ""  # a aparência escolhida na página Criar; vazio é a do canal
    formato: str = ""  # o tamanho do vídeo escolhido na página Criar; vazio é o do canal
    mensagem: str = ""
    episodio: str = ""
    terminado: float | None = None


def ambiente_do_processo(id: str) -> dict[str, str]:
    """Sem as marcas de sessão de agente: o `fazer` do painel chama o agente instalado, não espera uma conversa."""
    limpo = {k: v for k, v in os.environ.items() if k not in MARCAS_DE_SESSAO}
    return {**limpo, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", PEDIDO_DO_PAINEL: id}


def executar_no_computador(argumentos: list[str], dizer: Dizer, parar: threading.Event, ambiente: dict[str, str]) -> int:
    windows = os.name == "nt"
    grupo = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if windows else {"start_new_session": True}
    processo = subprocess.Popen(
        [sys.executable, "-m", "esteira", *argumentos], cwd=AUTOMACAO, env=ambiente, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **grupo)
    acabou = threading.Event()

    def vigiar() -> None:
        while not acabou.wait(0.2):
            if parar.is_set():
                _encerrar(processo)
                return

    vigia = threading.Thread(target=vigiar, name="parar-o-fazer", daemon=True)
    vigia.start()
    try:
        for linha in processo.stdout:
            dizer(linha.rstrip("\n"))
        return processo.wait()
    finally:
        acabou.set()
        processo.stdout.close()


def _encerrar(processo: subprocess.Popen) -> None:
    """O processo e os filhos dele (ffmpeg, o agente)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(processo.pid), "/T", "/F"], capture_output=True, timeout=15, check=False)
        else:
            os.killpg(processo.pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        processo.kill()


def ler_saida(linhas: list[str]) -> dict | None:
    """O JSON do `fazer --json`: o último bloco, depois das mensagens dos outros programas."""
    inicio = next((i for i in range(len(linhas) - 1, -1, -1) if linhas[i] == "{"), None)
    if inicio is None:
        return None
    try:
        dados = json.loads("\n".join(linhas[inicio:]))
    except ValueError:
        return None
    return dados if isinstance(dados, dict) and "estado" in dados else None


def frase_do_erro(linhas: list[str]) -> str:
    achada = next((linha for linha in reversed(linhas) if linha.startswith("Erro: ")), None)
    if achada:
        return achada.removeprefix("Erro: ")
    ultima = next((linha.strip() for linha in reversed(linhas) if linha.strip()), "")
    return f"O trabalho parou sem explicar o motivo. Última mensagem: {ultima[:300]}" if ultima else "O trabalho parou sem resposta."


class Producao:
    def __init__(
        self, base: Path, executar: Executar = executar_no_computador, relogio: Callable[[], float] = time.time,
    ) -> None:
        self._base = Path(base)
        self._executar = executar
        self._relogio = relogio
        self._trava = threading.Lock()
        self._itens: list[Item] = self._ler()
        self._tem_trabalho = threading.Condition(self._trava)
        self._parar_item = threading.Event()
        self._fechando = False
        self._trabalhador: threading.Thread | None = None

    # --- o que o painel chama ------------------------------------------------------------------------------------

    def itens(self) -> list[Item]:
        with self._trava:
            return [replace(i) for i in reversed(self._itens)]

    def pedir(self, alvo: str, titulo: str, quantos: int | None = None, baixar: bool = False, episodio: str = "",
              fotos: bool = False, sobre: str | None = None, mais: int | None = None, estilo: str = "",
              formato: str = "") -> Item:
        with self._trava:
            if any(i.alvo == alvo and i.estado in ATIVOS for i in self._itens):
                raise JaPedido("Este vídeo já está na fila.")
            self._itens = [i for i in self._itens if i.alvo != alvo]  # o pedido novo toma o lugar do que parou
            item = Item(secrets.token_hex(4), alvo, titulo, NA_FILA, self._relogio(), quantos, baixar, fotos, sobre, mais,
                        estilo, formato, episodio=episodio)
            self._itens = [*self._itens, item][-LIMITE:]
            self._gravar()
            if self._trabalhador is None:
                self._trabalhador = threading.Thread(target=self._trabalhar, name="fazer-do-painel", daemon=True)
                self._trabalhador.start()
            self._tem_trabalho.notify()
            return replace(item)

    def parar_item(self, id: str) -> Item:
        """Na fila: sai. Fazendo: encerra o processo. Terminado: some da lista. KeyError se não existe."""
        with self._trava:
            item = next((i for i in self._itens if i.id == id), None)
            if item is None:
                raise KeyError(id)
            if item.estado == FAZENDO:
                item.estado = PARANDO
                self._parar_item.set()
            elif item.estado != PARANDO:
                self._itens.remove(item)
            self._gravar()
            return replace(item)

    def ativo(self) -> bool:
        with self._trava:
            return any(i.estado in (FAZENDO, PARANDO) for i in self._itens)

    def fechar(self, espera: float = 20) -> None:
        with self._trava:
            self._fechando = True
            self._parar_item.set()
            self._tem_trabalho.notify()
            trabalhador = self._trabalhador
        if trabalhador is not None:
            trabalhador.join(espera)

    # --- o trabalho ----------------------------------------------------------------------------------------------

    def _proximo(self) -> Item | None:
        with self._trava:
            while not self._fechando:
                item = next((i for i in self._itens if i.estado == NA_FILA), None)
                if item is not None:
                    item.estado = FAZENDO
                    self._parar_item.clear()
                    self._gravar()
                    return item
                self._tem_trabalho.wait()
            return None

    def _trabalhar(self) -> None:
        while (item := self._proximo()) is not None:
            try:
                estado, mensagem, episodio = self._fazer(item)
            except Exception as erro:  # fronteira da thread: o pedido termina com a frase e a fila segue
                estado, mensagem, episodio = ERRO, f"{type(erro).__name__}: {erro}", ""
            with self._trava:
                if estado != PRONTO and (self._fechando or item.estado == PARANDO):
                    estado, mensagem = INTERROMPIDO, FECHOU if self._fechando else PAROU
                item.estado, item.mensagem, item.terminado = estado, mensagem, self._relogio()
                item.episodio = episodio or item.episodio
                self._gravar()

    def _fazer(self, item: Item) -> tuple[str, str, str]:
        if item.baixar and e_link(item.alvo):
            self._dizer(item, PASSOS["video"])
            codigo, linhas = self._rodar(item, ["baixar", item.alvo, "--confirmar"])
            ja_estava = any("já baixado" in linha for linha in linhas)
            if codigo != 0 and not ja_estava:
                return ERRO, frase_do_erro(linhas), ""
            if self._parar_item.is_set():
                return INTERROMPIDO, PAROU, ""
        argumentos = ["fazer", item.alvo, "--json"]
        if item.quantos:
            argumentos += ["--quantos", str(item.quantos)]
        if item.mais:
            argumentos += ["--mais", str(item.mais)]
        if item.estilo:
            argumentos += ["--estilo", item.estilo]
        if item.formato:
            argumentos += ["--formato", item.formato]
        if item.sobre is not None:
            argumentos.append(f"--sobre={item.sobre}")  # junto, para um assunto que começa com "-" não virar opção
        if item.fotos:
            argumentos += ["--fotos-livres", "--confirmar"]  # quem confirma é o clique do dono, guardado no pedido
        _, linhas = self._rodar(item, argumentos)
        dados = ler_saida(linhas)
        if dados is None:
            return ERRO, frase_do_erro(linhas), ""
        estado = dados["estado"] if dados["estado"] in (PRONTO, ESPERANDO, PARADO, ERRO) else ERRO
        return estado, str(dados.get("mensagem") or ""), Path(dados["pasta"]).name if dados.get("pasta") else ""

    def _rodar(self, item: Item, argumentos: list[str]) -> tuple[int, list[str]]:
        linhas: list[str] = []
        passos = tuple(PASSOS.values())

        def ouvir(linha: str) -> None:
            linhas.append(linha)
            if len(linhas) > LINHAS_GUARDADAS and linhas[0] != "{":
                del linhas[0]
            baixado = BAIXANDO.search(linha)
            if baixado:
                self._dizer(item, f"{PASSOS['video']}: {float(baixado.group(1)):.0f}%")
            elif linha.startswith(passos):
                self._dizer(item, linha)

        return self._executar(argumentos, ouvir, self._parar_item, ambiente_do_processo(item.id)), linhas

    def _dizer(self, item: Item, texto: str) -> None:
        with self._trava:
            item.mensagem = texto

    # --- o arquivo -----------------------------------------------------------------------------------------------

    def _ler(self) -> list[Item]:
        try:
            dados = json.loads((self._base / ARQUIVO).read_text("utf-8"))
            nomes = {f.name for f in fields(Item)}
            itens = [Item(**{k: v for k, v in i.items() if k in nomes}) for i in dados["itens"]]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return []
        return [replace(i, estado=INTERROMPIDO, mensagem=FECHOU) if i.estado in ATIVOS else i for i in itens][-LIMITE:]

    def _gravar(self) -> None:
        texto = json.dumps({"versao": 1, "itens": [asdict(i) for i in self._itens]}, ensure_ascii=False, indent=2) + "\n"
        try:
            gravar_atomico(garantir_escrita(self._base / ARQUIVO, base_extra=self._base), texto, newline="\n")
        except OSError:
            pass  # só a memória entre reinícios: um arquivo aberto noutro programa não para o trabalho
