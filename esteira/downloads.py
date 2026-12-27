"""Baixa um arquivo com endereço, tamanho e SHA-256 fixados no código.

O arquivo só aparece no lugar depois de conferido. O que já veio fica em `<nome>.parcial`: queda de internet, janela
fechada ou disco cheio não perdem nada, e rodar de novo continua dali.
"""

import errno
import hashlib
import http.client
import os
import re
import shutil
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from esteira.caminhos import _trocar
from esteira.midia import ErroMidia
from esteira.publicar.fila import Ocupado, trava
from esteira.rede import USER_AGENT

PEDACO = 1 << 20
TENTATIVAS = 5
IDADE_DA_TRAVA = 24 * 3600  # 3 GB numa internet lenta passam das 2 horas do padrão
FOLGA = 200_000_000  # nunca encher o disco até o último byte
DISCO_CHEIO = (errno.ENOSPC, errno.EDQUOT)
QUEDAS = (urllib.error.URLError, http.client.HTTPException, ssl.SSLError, ConnectionError, TimeoutError)

Avisar = Callable[[int, int], None]  # (bytes que já vieram, total)


class ErroDownload(ErroMidia):
    """A mensagem é para a pessoa: diz o que houve e o que fazer."""


@dataclass(frozen=True)
class Arquivo:
    url: str
    destino: Path
    sha256: str
    bytes: int

    @property
    def parcial(self) -> Path:
        return self.destino.with_name(self.destino.name + ".parcial")

    @property
    def pronto(self) -> bool:
        """Está no lugar, inteiro. O SHA-256 já foi conferido antes de ele ir para lá."""
        return tamanho(self.destino) == self.bytes


def tamanho(caminho: Path) -> int:
    try:
        return Path(caminho).stat().st_size
    except OSError:
        return -1


def por_extenso(numero: int) -> str:
    """Tamanho como a pessoa vê no navegador: 3,1 GB, 38,7 MB, 340 KB."""
    for limite, unidade in ((1_000_000_000, "GB"), (1_000_000, "MB")):
        if numero >= limite:
            return f"{numero / limite:.1f}".replace(".", ",").removesuffix(",0") + f" {unidade}"
    return f"{max(1, round(numero / 1000))} KB"


def livre(pasta: Path) -> int:
    """Bytes livres no disco de `pasta`, que ainda pode não existir."""
    pasta = Path(pasta).absolute()
    while not pasta.exists() and pasta != pasta.parent:
        pasta = pasta.parent
    return shutil.disk_usage(pasta).free


def _abrir(url: str, desde: int):
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if desde:
        pedido.add_header("Range", f"bytes={desde}-")
    return urllib.request.urlopen(pedido, timeout=60)


def _continua(resposta, desde: int) -> bool:
    """O servidor aceitou continuar daquele ponto? Quem ignora o pedido manda tudo de novo, com 200."""
    faixa = re.match(r"bytes (\d+)-", resposta.headers.get("Content-Range") or "")
    return resposta.status == 206 and faixa is not None and int(faixa.group(1)) == desde


def _trazer(arquivo: Arquivo, avisar: Avisar, abrir) -> None:
    """Uma conexão: acrescenta ao .parcial o que chegar. Levanta em queda; o que veio fica gravado."""
    veio = max(0, tamanho(arquivo.parcial))
    if veio >= arquivo.bytes:
        return
    with abrir(arquivo.url, veio) as resposta:
        continua = veio > 0 and _continua(resposta, veio)
        veio = veio if continua else 0
        with arquivo.parcial.open("ab" if continua else "wb") as saida:
            while veio < arquivo.bytes and (pedaco := resposta.read(min(PEDACO, arquivo.bytes - veio))):
                saida.write(pedaco)
                veio += len(pedaco)
                avisar(veio, arquivo.bytes)
    if veio < arquivo.bytes:
        raise ConnectionError("a conexão fechou antes do fim")


def _confere(arquivo: Arquivo) -> bool:
    with arquivo.parcial.open("rb") as conteudo:
        return hashlib.file_digest(conteudo, "sha256").hexdigest() == arquivo.sha256


def _exigir_espaco(arquivo: Arquivo) -> None:
    falta = arquivo.bytes - max(0, tamanho(arquivo.parcial)) + FOLGA - livre(arquivo.destino.parent)
    if falta > 0:
        raise ErroDownload(f"falta espaço no disco para {arquivo.destino.name}: libere mais {por_extenso(falta)} em "
                           f"{arquivo.destino.absolute().anchor} e rode de novo")


def _insistir(arquivo: Arquivo, avisar: Avisar, abrir, dormir: Callable[[float], None]) -> None:
    """Quedas seguidas, sem chegar nada novo, contam até o limite. Internet que anda aos trancos continua."""
    seguidas = 0
    while True:
        antes = tamanho(arquivo.parcial)
        try:
            _trazer(arquivo, avisar, abrir)
            return
        except urllib.error.HTTPError as erro:
            if erro.code not in (408, 429) and erro.code < 500:
                raise ErroDownload(f"{arquivo.destino.name} não está mais em {arquivo.url} (resposta {erro.code}). "
                                   "Atualize o clipline (git pull) e rode de novo") from None
            motivo = f"o servidor respondeu {erro.code}"
        except QUEDAS as erro:
            motivo = str(getattr(erro, "reason", erro) or type(erro).__name__)
        except OSError as erro:
            if erro.errno not in DISCO_CHEIO:
                raise
            raise ErroDownload(f"o disco encheu ao baixar {arquivo.destino.name}. Libere espaço e rode de novo: o que "
                               "já veio fica guardado") from None
        seguidas = 1 if tamanho(arquivo.parcial) > max(antes, 0) else seguidas + 1
        if seguidas >= TENTATIVAS:
            raise ErroDownload(f"a internet caiu ao baixar {arquivo.destino.name} ({motivo}). Rode de novo: continua de "
                               "onde parou")
        dormir(min(2.0 ** seguidas, 30.0))


def _baixar_sozinho(arquivo: Arquivo, avisar: Avisar, abrir, dormir: Callable[[float], None]) -> None:
    while True:
        retomado = tamanho(arquivo.parcial) > 0
        _exigir_espaco(arquivo)
        _insistir(arquivo, avisar, abrir, dormir)
        if tamanho(arquivo.parcial) == arquivo.bytes and _confere(arquivo):
            _trocar(arquivo.parcial, arquivo.destino)
            return
        arquivo.parcial.unlink()
        if not retomado:  # um pedaço velho estragado merece uma segunda chance, do zero
            raise ErroDownload(f"{arquivo.destino.name} chegou diferente do esperado (SHA-256 não bate) e foi apagado. Rode "
                               f"de novo. Se repetir, avise o projeto. Endereço: {arquivo.url}")


def baixar(arquivo: Arquivo, avisar: Avisar = lambda veio, total: None, abrir=_abrir,
           dormir: Callable[[float], None] = time.sleep) -> bool:
    """Deixa o arquivo no lugar, conferido. False: já estava lá, e nada foi baixado."""
    arquivo.destino.parent.mkdir(parents=True, exist_ok=True)
    while not arquivo.pronto:
        try:
            with trava(arquivo.destino.with_name(arquivo.destino.name + ".trava"), IDADE_DA_TRAVA):
                if not arquivo.pronto:
                    _baixar_sozinho(arquivo, avisar, abrir, dormir)
                    return True
        except Ocupado:  # outra janela já está baixando: espera ela, em vez de gravar por cima
            dormir(2.0)
    return False
