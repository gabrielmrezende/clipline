"""O aviso no celular pelo ntfy (https://ntfy.sh, Apache-2.0): uma frase curta quando os cortes ficam prontos.

Só o endereço da API é usado, nenhum código do ntfy. O nome do tópico vale como senha: quem souber lê os avisos e pode
mandar outros. Por isso ele vai no corpo do pedido (nunca no endereço) e nunca aparece em mensagem, log ou erro. O nome
do episódio só vai se o dono ligar `mostrar_nome`. Sem rede, nada acontece: o trabalho não para por causa de um aviso.
"""

import json
import secrets
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http.client import HTTPException

from esteira import config, fazer

TITULO = "Clipline"  # sem título, o ntfy mostra o endereço do tópico na tela bloqueada
TEMPO = 10
DEMORADO = 60  # segundos: quem recebeu o erro na hora ainda está olhando para a tela
LETRAS = "abcdefghijkmnpqrstuvwxyz23456789"  # sem l, o, 0 e 1, que se confundem na hora de digitar no celular
UM_EPISODIO, A_VIGIA = "Um episódio precisa de você", "A vigia precisa de você"


class _SemDesvio(urllib.request.HTTPRedirectHandler):
    """O tópico só vai para o servidor que o dono escreveu."""

    def redirect_request(self, *_args, **_kwargs):
        return None


_abrir = urllib.request.build_opener(_SemDesvio).open


def topico_novo() -> str:
    """Um nome que ninguém adivinha: 20 letras de um alfabeto de 32, ou 100 bits."""
    letras = [secrets.choice(LETRAS) for _ in range(20)]
    return "-".join("".join(letras[i:i + 5]) for i in range(0, 20, 5))


def frase(prontos: int, precisam: int) -> str:
    partes = []
    if prontos:
        partes.append("1 corte pronto para ver" if prontos == 1 else f"{prontos} cortes prontos para ver")
    if precisam:
        partes.append("Um corte precisa de você" if precisam == 1 else f"{precisam} cortes precisam de você")
    return ". ".join(partes)


def contar(cortes: dict[int, dict]) -> tuple[int, int]:
    """(prontos para ver, os que precisam da pessoa: com erro, ou reprovados na conferência)."""
    precisam = sum(1 for c in cortes.values() if c.get("estado") == fazer.ERRO or c.get("conferencia") == "não passou")
    prontos = sum(1 for c in cortes.values() if c.get("estado") == fazer.PRONTO and c.get("conferencia") != "não passou")
    return prontos, precisam


def enviar(mensagem: str, nome: str = "") -> str:
    """Manda o aviso, se o dono ligou. Devolve por que não saiu, sem o tópico; "" se saiu ou se está desligado."""
    ajustes = config.atual()
    if not ajustes.aviso_ntfy or not mensagem:
        return ""
    if nome and ajustes.aviso_mostrar_nome:
        mensagem = f"{mensagem}: {nome}"
    corpo = json.dumps({"topic": ajustes.aviso_ntfy, "title": TITULO, "message": mensagem}, ensure_ascii=False)
    pedido = urllib.request.Request(ajustes.aviso_servidor.rstrip("/") + "/", corpo.encode("utf-8"),
                                    {"Content-Type": "application/json", "User-Agent": "clipline"}, method="POST")
    try:
        with _abrir(pedido, timeout=TEMPO):
            return ""
    except urllib.error.HTTPError as erro:
        erro.close()
        return f"o servidor respondeu com o código {erro.code}"
    except (OSError, HTTPException, ValueError):
        return "o servidor não respondeu"


def do_fazer(resultado: fazer.Resultado, comecou: float, relogio: Callable[[], float] = time.monotonic) -> None:
    """O aviso no fim de um `fazer` comum. A pergunta para o agente da conversa não conta: a pessoa está ali."""
    nome = resultado.pasta.name if resultado.pasta else ""
    if resultado.estado == fazer.PRONTO:
        enviar(frase(*contar(resultado.cortes)), nome)
    elif resultado.estado in (fazer.PARADO, fazer.ERRO) and relogio() - comecou > DEMORADO:
        enviar(UM_EPISODIO, nome)
