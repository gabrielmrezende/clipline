"""Os trabalhos do Clipline Estúdio pedidos no painel: um de cada vez, num processo à parte (`clipline criar`).

O andamento vem das linhas que o comando escreve. Parar encerra o processo e os filhos dele; o que já foi medido e
desenhado está guardado no projeto, então pedir de novo continua dali."""

import json
import re
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from esteira.caminhos import garantir_escrita, gravar_atomico
from esteira.painel.producao import Executar, ambiente_do_processo, executar_no_computador, frase_do_erro, ler_saida

ARQUIVO = "trabalho.json"  # dentro do projeto, só enquanto há um: se o painel fechar no meio, ele diz o que faltou
NA_FILA, FAZENDO, PARANDO, PRONTO, ERRO, PARADO = "na fila", "fazendo", "parando", "pronto", "erro", "parado"
ATIVOS = (NA_FILA, FAZENDO, PARANDO)
COMANDOS = {
    "proposta": ["--so-proposta"], "outra": ["--outra", "--so-proposta"], "previa": ["--previa"], "video": [], "versoes": ["--versoes", "3"],
    "escolher": ["--mesmo-plano", "--previa"],
}
# Que parte do caminho inteiro é cada etapa: a barra anda sem voltar.
PESOS = {
    "proposta": (("medir", 80), ("montando a proposta", 20)),
    "video": (("medir", 8), ("montando a proposta", 4), ("misturando o som", 8), ("desenhando", 70), ("juntando", 4), ("conferindo o vídeo pronto", 6)),
}
PASSO = re.compile(r"^  (.+?)(?: \((.+)\))?(?:: (\d+)%|\.\.\.)$")
LINHAS_GUARDADAS = 400


class Ocupado(Exception):
    """Este projeto já tem um trabalho."""


@dataclass(frozen=True)
class Trabalho:
    projeto: str
    faz: str
    estado: str = NA_FILA
    etapa: str = ""
    quanto: float = 0.0  # de 0 a 1, do trabalho inteiro
    mensagem: str = ""
    opcoes: tuple[str, ...] = ()


class Trabalhos:
    def __init__(self, base: Callable[[], Path], executar: Executar = executar_no_computador) -> None:
        self._base = base
        self._executar = executar
        self._trava = threading.Condition()
        self._fila: list[str] = []
        self._ultimos: dict[str, Trabalho] = {}
        self._parar = threading.Event()
        self._fechando = False
        self._trabalhador: threading.Thread | None = None

    def pedir(self, projeto: str, faz: str, opcoes: tuple[str, ...] = ()) -> Trabalho:
        with self._trava:
            atual = self._ultimos.get(projeto)
            if atual and atual.estado in ATIVOS:
                raise Ocupado("Este vídeo já está sendo feito. Espere terminar ou pare.")
            self._ultimos[projeto] = trabalho = Trabalho(projeto, faz, opcoes=opcoes)
            self._fila.append(projeto)
            self._anotar(trabalho)
            if self._trabalhador is None:
                self._trabalhador = threading.Thread(target=self._trabalhar, name="estudio", daemon=True)
                self._trabalhador.start()
            self._trava.notify_all()
            return trabalho

    def ver(self, projeto: str) -> Trabalho | None:
        """O trabalho de agora, ou o último. Um que ficou no arquivo é de um painel que fechou no meio."""
        with self._trava:
            if projeto in self._ultimos:
                return self._ultimos[projeto]
        try:
            dados = json.loads((self._base() / projeto / ARQUIVO).read_text("utf-8"))
            return Trabalho(projeto, str(dados["faz"]), PARADO, mensagem="O painel fechou antes de terminar. O que já ficou pronto está guardado.",
                            opcoes=tuple(map(str, dados.get("opcoes", []))))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def parar(self, projeto: str) -> bool:
        with self._trava:
            atual = self._ultimos.get(projeto)
            if not atual or atual.estado not in ATIVOS:
                return False
            if atual.estado == NA_FILA:
                self._fila.remove(projeto)
                self._terminar(replace(atual, estado=PARADO, mensagem="Você parou antes de começar."))
            else:
                self._ultimos[projeto] = replace(atual, estado=PARANDO)
                self._parar.set()
            return True

    def ativo(self) -> bool:
        with self._trava:
            return any(t.estado in ATIVOS for t in self._ultimos.values())

    def fechar(self, espera: float = 20) -> None:
        with self._trava:
            self._fechando = True
            self._parar.set()
            self._trava.notify_all()
            trabalhador = self._trabalhador
        if trabalhador is not None:
            trabalhador.join(espera)

    # --- o trabalho ----------------------------------------------------------------------------------------------

    def _anotar(self, trabalho: Trabalho | None, projeto: str = "") -> None:
        arquivo = self._base() / (trabalho.projeto if trabalho else projeto) / ARQUIVO
        try:
            if trabalho is None:
                arquivo.unlink(missing_ok=True)
            else:
                texto = json.dumps({k: v for k, v in asdict(trabalho).items() if k in ("faz", "opcoes")}, ensure_ascii=False)
                gravar_atomico(garantir_escrita(arquivo, base_extra=arquivo.parent), texto + "\n", newline="\n")
        except OSError:
            pass  # é só um lembrete: sem ele, o trabalho segue

    def _terminar(self, trabalho: Trabalho) -> None:
        self._ultimos[trabalho.projeto] = trabalho
        self._anotar(None, trabalho.projeto)

    def _trabalhar(self) -> None:
        while True:
            with self._trava:
                while not self._fila and not self._fechando:
                    self._trava.wait()
                if self._fechando:
                    return
                projeto = self._fila.pop(0)
                self._parar.clear()
                self._ultimos[projeto] = atual = replace(self._ultimos[projeto], estado=FAZENDO)
            try:
                estado, mensagem = self._fazer(atual)
            except Exception as erro:  # fronteira da thread: o pedido termina com a frase e a fila segue
                estado, mensagem = ERRO, f"{type(erro).__name__}: {erro}"
            with self._trava:
                agora = self._ultimos[projeto]
                if self._fechando:
                    return  # o arquivo fica: ao abrir de novo, o painel diz que parou no meio
                if estado != PRONTO and agora.estado == PARANDO:
                    estado, mensagem = PARADO, "Você parou aqui. O que já ficou pronto está guardado."
                self._terminar(replace(agora, estado=estado, mensagem=mensagem, quanto=1.0 if estado == PRONTO else agora.quanto))

    def _fazer(self, trabalho: Trabalho) -> tuple[str, str]:
        linhas: list[str] = []
        conta = _Conta(trabalho.faz)

        def ouvir(linha: str) -> None:
            linhas.append(linha)
            if len(linhas) > LINHAS_GUARDADAS and "{" not in linhas:
                del linhas[0]
            if passo := PASSO.match(linha):
                with self._trava:
                    self._ultimos[trabalho.projeto] = replace(
                        self._ultimos[trabalho.projeto], etapa=passo[1], quanto=conta.somar(passo[1], int(passo[3] or 0) / 100))

        argumentos = ["criar", "--projeto", trabalho.projeto, "--json", *COMANDOS[trabalho.faz], *trabalho.opcoes]
        self._executar(argumentos, ouvir, self._parar, ambiente_do_processo(trabalho.projeto))
        dados = ler_saida(linhas)
        if dados is None:
            return ERRO, frase_do_erro(linhas)
        if dados["estado"] == "erro":
            ruins = [a["mensagem"] for a in dados.get("achados", []) if a.get("nivel") == "erro"]
            return ERRO, str(dados.get("mensagem") or "; ".join(ruins) or frase_do_erro(linhas))
        return PRONTO, ""


class _Conta:
    """Soma as etapas numa barra só. Uma etapa pulada (já guardada) não faz a barra voltar."""

    def __init__(self, faz: str) -> None:
        self._pesos = PESOS["proposta" if faz in ("proposta", "outra") else "video"]
        self._maior = 0.0

    def somar(self, etapa: str, quanto: float) -> float:
        antes = 0.0
        total = sum(p for _, p in self._pesos)
        nomes = [n for n, _ in self._pesos]
        nome = etapa if etapa in nomes else "desenhando" if etapa.startswith("versão") else "medir"
        for n, peso in self._pesos:
            if n == nome:
                self._maior = max(self._maior, (antes + peso * quanto) / total)
                break
            antes += peso
        return round(self._maior, 3)
