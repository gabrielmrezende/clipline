import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

USER_AGENT = "clipline/1.0 (https://github.com/gabrielmrezende/clipline)"  # a Wikimedia pede um endereço do projeto
TENTATIVAS = 4
ESPERA_MAXIMA = 30.0

_urlopen = urllib.request.urlopen


def segundos_do_retry_after(cabecalhos) -> float | None:
    """Quanto o servidor pediu para esperar: em segundos ou com a data da volta. None se não disse."""
    texto = str((cabecalhos.get("Retry-After") if cabecalhos else None) or "").strip()
    try:
        return max(0.0, float(texto))
    except ValueError:
        pass
    try:
        return max(0.0, parsedate_to_datetime(texto).timestamp() - time.time())
    except (TypeError, ValueError):
        return None


def _espera(erro: urllib.error.HTTPError) -> float:
    pedida = segundos_do_retry_after(erro.headers)
    return max(5.0 if pedida is None else pedida, 1.0)


def abrir(url: str, metodo: str = "GET"):
    """Abre a URL; com 429 (muitos pedidos), espera o Retry-After e tenta de novo. Se a espera pedida passa de
    ESPERA_MAXIMA, desiste: voltar antes da hora é insistir."""
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method=metodo)
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            return _urlopen(pedido, timeout=60)
        except urllib.error.HTTPError as erro:
            if erro.code != 429 or tentativa == TENTATIVAS or _espera(erro) > ESPERA_MAXIMA:
                raise
            time.sleep(_espera(erro))


def abrir_uma_vez(url: str, limite: float, cabecalhos: dict[str, str] | None = None):
    """Abre a URL sem insistir: quem chama decide se e quando volta (ver `servicos.py`)."""
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(cabecalhos or {})})
    return _urlopen(pedido, timeout=limite)


def baixar_url(url: str, destino: Path) -> None:
    with abrir(url) as resposta:
        destino.write_bytes(resposta.read())
