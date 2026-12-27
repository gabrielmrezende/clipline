"""Pedidos aos serviços de fotos (Wikimedia, Wikidata, NASA...), que ora respondem, ora estão ocupados.

Três regras, para um serviço ocupado nunca custar as fotos do corte inteiro nem minutos de espera:

- um pedido tenta uma vez só. Ocupado, lento ou sem rede vira `Ocupado`, e quem chamou segue com o próximo momento;
- cada porta (a busca em texto do Commons é uma, as páginas dele são outra) guarda a hora em que vale voltar: a do
  `Retry-After` ou uma espera que dobra. A marca vale para o processo inteiro, então o corte seguinte não insiste;
- tudo cabe no `Prazo` do corte, inclusive a resposta que chega aos pingos.

Resposta boa fica em disco (`Memoria`): rodar de novo não pergunta outra vez.
"""

import hashlib
import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from esteira import caminhos, rede

PRAZO_POR_CORTE = 60.0  # segundos, com as esperas e os pedidos
PRAZO_CONFERIDA = 120.0  # a busca conferida pergunta mais: identidade, várias fontes e mais miniaturas
PRAZO_DOS_DOWNLOADS = 180.0  # as fotos escolhidas de um corte, em tamanho grande
LIMITE_DO_PEDIDO = 15.0
LIMITE_DA_FOTO = 60.0
ESPERA_MINIMA = 1.0  # um Retry-After de 0 não vira insistência
ESPERA_INICIAL = 5.0  # dobra a cada recusa seguida da mesma porta
ESPERA_MAXIMA = 300.0
VALIDADE = 7 * 24 * 3600  # segundos: licença e categoria podem mudar, então a memória vence
PASTA_DA_MEMORIA = caminhos.AUTOMACAO / ".cache" / "fotos"
CODIGOS_OCUPADOS = {429, 500, 502, 503, 504}
ERROS_TEMPORARIOS = {"cirrussearch-too-busy-error", "ratelimited", "maxlag", "readonly"}
PEDACO = 64 * 1024


class Ocupado(OSError):
    """O serviço não respondeu agora. Perguntar mais tarde pode dar certo: não quer dizer que a foto não existe."""

    def __init__(self, servico: str, motivo: str = "estava ocupado", porta: str = "") -> None:
        super().__init__(f"{servico} {motivo}")
        self.servico, self.motivo, self.porta = servico, motivo, porta


class Prazo:
    def __init__(self, segundos: float = float("inf"), relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio, self._fim = relogio, relogio() + segundos

    def resta(self) -> float:
        return max(0.0, self._fim - self._relogio())


@dataclass(frozen=True)
class Servico:
    nome: str  # como a pessoa lê: "o Wikimedia"
    url: str
    intervalo: float = 0.5  # segundos entre dois pedidos; todos pedem um pedido de cada vez


COMMONS = Servico("o Wikimedia", "https://commons.wikimedia.org/w/api.php")
WIKIDATA = Servico("o Wikidata", "https://www.wikidata.org/w/api.php")
WIKIPEDIAS = (
    Servico("a Wikipédia", "https://pt.wikipedia.org/w/api.php"),
    Servico("a Wikipédia", "https://en.wikipedia.org/w/api.php"),
)
ESPACO_DAS_CATEGORIAS = 14
BUSCA_POR_DADOS = ("haswbstatement:", "incategory:", "deepcat:")
NASA = Servico("o acervo da NASA", "https://images-api.nasa.gov/search")


@dataclass
class Portas:
    """Quando cada porta volta a valer a pena, e quando foi o último pedido a cada serviço."""

    livre_em: dict[str, float] = field(default_factory=dict)
    recusas: dict[str, int] = field(default_factory=dict)
    ultimo: dict[str, float] = field(default_factory=dict)
    trava: threading.Lock = field(default_factory=threading.Lock)


DO_PROCESSO = Portas()


class Memoria:
    """As respostas dos serviços em disco. Só entra resposta boa; erro se pergunta de novo."""

    def __init__(self, pasta: Path = PASTA_DA_MEMORIA, validade: float = VALIDADE, agora: Callable[[], float] = time.time) -> None:
        self.pasta, self.validade, self._agora = Path(pasta), validade, agora

    def _arquivo(self, chave: str) -> Path:
        return self.pasta / f"{hashlib.sha256(chave.encode('utf-8')).hexdigest()[:32]}.json"

    def ler(self, chave: str) -> dict | None:
        try:
            dados = json.loads(self._arquivo(chave).read_text("utf-8"))
            vale = dados["chave"] == chave and self._agora() - dados["quando"] < self.validade
            return dados["resposta"] if vale else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def guardar(self, chave: str, resposta: dict) -> None:
        arquivo = self._arquivo(chave)
        try:
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            caminhos.gravar_atomico(arquivo, json.dumps(
                {"chave": chave, "quando": self._agora(), "resposta": resposta}, ensure_ascii=False), newline="\n")
        except OSError:
            pass  # sem a memória a busca só fica mais lenta

    def limpar(self) -> None:
        """Apaga o que venceu, para a pasta não crescer para sempre."""
        for arquivo in self.pasta.glob("*.json"):
            try:
                if self._agora() - arquivo.stat().st_mtime > self.validade:
                    arquivo.unlink()
            except OSError:
                continue


def _segundos_do_retry_after(cabecalhos) -> float | None:
    try:
        return max(0.0, float(cabecalhos.get("Retry-After")))
    except (AttributeError, TypeError, ValueError):
        return None


class Servicos:
    """Os pedidos de um corte: dividem o prazo e a memória."""

    def __init__(
        self, prazo: Prazo | None = None, memoria: Memoria | None = None, portas: Portas | None = None,
        enderecos: dict[str, str] | None = None, relogio: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self.prazo, self.memoria = prazo or Prazo(relogio=relogio), memoria
        self.portas = DO_PROCESSO if portas is None else portas
        self._enderecos, self._relogio, self._dormir = enderecos or {}, relogio, dormir

    # --- a hora de voltar ---

    def espera(self, porta: str) -> float:
        """Segundos até valer a pena voltar a esta porta; 0 se ela está livre."""
        return max(0.0, self.portas.livre_em.get(porta, 0.0) - self._relogio())

    def esperar(self, portas: set[str]) -> bool:
        """Dorme até a primeira destas portas abrir. False: nenhuma abre dentro do prazo do corte."""
        espera = min((self.espera(p) for p in portas), default=float("inf"))
        if espera >= self.prazo.resta():
            return False
        self._dormir(espera)
        return True

    def _recusou(self, porta: str, nome: str, retry_after: float | None, motivo: str) -> Ocupado:
        with self.portas.trava:
            seguidas = self.portas.recusas.get(porta, 0)
            self.portas.recusas[porta] = seguidas + 1
            dobrada = min(ESPERA_MAXIMA, ESPERA_INICIAL * 2 ** min(seguidas, 10))
            espera = dobrada if retry_after is None else max(ESPERA_MINIMA, retry_after)
            self.portas.livre_em[porta] = self._relogio() + espera
        return Ocupado(nome, motivo, porta)

    def _atendeu(self, porta: str) -> None:
        with self.portas.trava:
            self.portas.recusas.pop(porta, None)
            self.portas.livre_em.pop(porta, None)

    def _respeitar_intervalo(self, servico: Servico) -> None:
        with self.portas.trava:
            espera = self.portas.ultimo.get(servico.url, float("-inf")) + servico.intervalo - self._relogio()
            self.portas.ultimo[servico.url] = self._relogio() + max(0.0, espera)
        if espera > 0:
            self._dormir(min(espera, servico.intervalo))

    # --- os pedidos ---

    def _abrir(self, url: str, porta: str, nome: str, cabecalhos: dict[str, str], maximo: float | None = None) -> bytes:
        if self.prazo.resta() <= 0:
            recusou = self.portas.recusas.get(porta, 0) > 0
            raise Ocupado(nome, "estava ocupado" if recusou else "não respondeu a tempo", porta)
        if self.espera(porta) > 0:
            raise Ocupado(nome, porta=porta)
        limite = min(LIMITE_DO_PEDIDO if maximo is None else maximo, self.prazo.resta())
        acaba = self._relogio() + limite
        try:
            with rede.abrir_uma_vez(url, limite, cabecalhos) as resposta:
                partes = []
                while parte := resposta.read1(PEDACO):
                    partes.append(parte)
                    if self._relogio() > acaba:
                        raise TimeoutError
                return b"".join(partes)
        except urllib.error.HTTPError as erro:
            if erro.code in CODIGOS_OCUPADOS:
                raise self._recusou(porta, nome, _segundos_do_retry_after(erro.headers), "estava ocupado") from erro
            raise ValueError(f"{nome} recusou o pedido (HTTP {erro.code})") from erro
        except TimeoutError as erro:
            raise self._recusou(porta, nome, None, "demorou demais para responder") from erro
        except (OSError, http.client.HTTPException) as erro:  # sem rede, conexão cortada no meio
            demorou = isinstance(getattr(erro, "reason", None), TimeoutError)
            motivo = "demorou demais para responder" if demorou else "não respondeu"
            raise self._recusou(porta, nome, None, motivo) from erro

    def perguntar(self, servico: Servico, params: dict, porta: str = "", cabecalhos: dict[str, str] | None = None) -> dict:
        """A resposta em JSON. Levanta `Ocupado` (vale tentar mais tarde) ou ValueError (o pedido não serve)."""
        consulta = urllib.parse.urlencode(sorted(params.items()))
        chave, porta = f"{servico.url}?{consulta}", f"{servico.url} {porta}".strip()
        guardada = self.memoria.ler(chave) if self.memoria else None
        if guardada is not None:
            return guardada
        if self.espera(porta) <= 0 < self.prazo.resta():
            self._respeitar_intervalo(servico)
        corpo = self._abrir(f"{self._enderecos.get(servico.url, servico.url)}?{consulta}", porta, servico.nome, cabecalhos or {})
        try:
            dados = json.loads(corpo.decode("utf-8"))
        except ValueError as erro:  # página de erro no lugar do JSON
            raise self._recusou(porta, servico.nome, None, "respondeu com uma página de erro") from erro
        if not isinstance(dados, dict):
            raise ValueError(f"{servico.nome} respondeu fora do formato")
        if "error" in dados:
            erro = dados["error"] if isinstance(dados["error"], dict) else {}
            codigo = str(erro.get("code", "desconhecido"))
            if codigo in ERROS_TEMPORARIOS or codigo.startswith("internal_api_error"):
                raise self._recusou(porta, servico.nome, None, "estava ocupado")
            raise ValueError(f"{servico.nome}: {codigo}: {erro.get('info', dados['error'])}")
        self._atendeu(porta)
        if self.memoria:
            self.memoria.guardar(chave, dados)
        return dados

    def commons(self, params: dict) -> dict:
        """A busca de fotos pelo texto fica ocupada sozinha: a busca por dados (P180), a de categorias, que é pequena,
        e as páginas têm outras portas."""
        busca = str(params.get("gsrsearch") or params.get("srsearch") or "")
        porta = "" if not busca else "dados" if busca.startswith(BUSCA_POR_DADOS) else "busca"
        if porta == "busca" and params.get("srnamespace") == ESPACO_DAS_CATEGORIAS:
            porta = "categorias"
        return self.perguntar(COMMONS, {**params, "format": "json", "formatversion": 2}, porta)

    def baixar(self, url: str, destino: Path) -> None:
        """Um arquivo do servidor de fotos, dentro do prazo; ocupado, insiste uma vez."""
        servidor = urllib.parse.urlsplit(url).netloc
        porta, limite = f"arquivos {servidor}", 2
        for tentativa in range(1, limite + 1):
            try:
                Path(destino).write_bytes(self._abrir(url, porta, "o servidor de fotos", {}, LIMITE_DA_FOTO))
                self._atendeu(porta)
                return
            except Ocupado:
                if tentativa == limite or not self.esperar({porta}):
                    raise


def do_corte(prazo: float = PRAZO_POR_CORTE) -> Servicos:
    """Os serviços de verdade para procurar as fotos de um corte."""
    memoria = Memoria()
    memoria.limpar()
    return Servicos(Prazo(prazo), memoria)
