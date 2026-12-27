"""O que a esteira fez sozinha num corte, para saber se pode refazer.

O `fazer` grava em `trabalho/automatico.json` a marca (SHA-256) de cada arquivo que gerou. Refazer sem perguntar só é
permitido enquanto essas marcas valem: se a pessoa mudou a legenda, a música, uma foto ou os textos, aprovou o corte,
agendou ou pôs um vídeo em `video-final/`, o trabalho é dela e o automático não toca mais.
"""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from esteira import caminhos
from esteira.aprovacao import EXTENSOES_VIDEO, REGISTRO_APROVADO
from esteira.cortar import CORTE_MP4, TRABALHO, VIDEO_FINAL

ARQUIVO = "automatico.json"
# O que a pessoa pode mudar pelo painel, pelo Claude ou à mão. O corte.mp4 entra pela data e pelo tamanho.
VIGIADOS = (
    f"{TRABALHO}/montagem.json", f"{TRABALHO}/enquadramento.json", f"{TRABALHO}/pedidos.json", "post.md",
)
POSTAGENS = "postagens.json"


def _marca(arquivo: Path) -> str | None:
    try:
        return hashlib.sha256(arquivo.read_bytes()).hexdigest()
    except OSError:
        return None


def _marca_do_video(arquivo: Path) -> str | None:
    try:
        dados = arquivo.stat()
    except OSError:
        return None
    return f"{dados.st_size}:{dados.st_mtime_ns}"


def marcas(destino: Path) -> dict[str, str]:
    destino = Path(destino)
    todas = {nome: _marca(destino / nome) for nome in VIGIADOS}
    todas[CORTE_MP4] = _marca_do_video(destino / CORTE_MP4)
    return {nome: marca for nome, marca in todas.items() if marca is not None}


def ler(destino: Path) -> dict[str, str] | None:
    """As marcas gravadas; None: o corte não foi feito pelo automático."""
    try:
        dados = json.loads((Path(destino) / TRABALHO / ARQUIVO).read_text("utf-8"))
        gravadas = dados["marcas"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return gravadas if isinstance(gravadas, dict) else None


def registrar(destino: Path, *nomes: str, base: Path | None = None) -> None:
    """Grava as marcas dos arquivos que o automático acabou de escrever. Só deles: marcar os outros faria uma mudança
    da pessoa passar por trabalho da esteira."""
    arquivo = caminhos.garantir_escrita(Path(destino) / TRABALHO / ARQUIVO, base_extra=base)
    atuais = marcas(destino)
    gravadas = {**(ler(destino) or {}), **{nome: atuais[nome] for nome in nomes if nome in atuais}}
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    caminhos.gravar_atomico(arquivo, json.dumps({"marcas": gravadas}, indent=2) + "\n", newline="\n")


def e_nosso(destino: Path, nome: str) -> bool:
    """O arquivo é exatamente o que o automático gravou por último?"""
    gravada = (ler(destino) or {}).get(nome)
    return gravada is not None and marcas(destino).get(nome) == gravada


@contextmanager
def mantendo(destino: Path, nome: str, base: Path | None = None) -> Iterator[None]:
    """A esteira vai mudar o arquivo: se ele era o que ela tinha gravado, continua sendo. Se a pessoa mexeu, segue dela."""
    nosso = e_nosso(destino, nome)
    yield
    if nosso:
        registrar(destino, nome, base=base)


def agendado(destino: Path, numero: int) -> bool:
    arquivo = Path(destino).parent / POSTAGENS
    if not arquivo.is_file():
        return False
    try:
        itens = json.loads(arquivo.read_text("utf-8"))["itens"]
        return any(i.get("numero") == numero and i.get("estado") != "cancelado" for i in itens)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True  # fila ilegível: na dúvida, está agendado


def por_que_nao_refazer(destino: Path, numero: int) -> str | None:
    """O motivo, em uma frase, para o automático não tocar neste corte; None: pode refazer."""
    destino = Path(destino)
    final = destino / VIDEO_FINAL
    if final.is_dir() and any(a.suffix.lower() in EXTENSOES_VIDEO for a in final.iterdir() if a.is_file()):
        return "já tem vídeo em video-final/ (aprovado ou editado por você)"
    if (destino / TRABALHO / REGISTRO_APROVADO).exists():
        return "já foi aprovado"
    if agendado(destino, numero):
        return "já está agendado ou publicado"
    gravadas = ler(destino)
    if gravadas is None:
        return "não foi feito pelo automático"
    atuais = marcas(destino)
    mudados = sorted(nome for nome in gravadas if atuais.get(nome) != gravadas[nome])
    novos = sorted(nome for nome in atuais if nome not in gravadas)
    if mudados or novos:
        return f"foi mudado depois de pronto ({', '.join(mudados + novos)})"
    return None
