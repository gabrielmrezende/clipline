"""O que um canal do YouTube publicou, lido da lista pública pelo yt-dlp: sem conta, sem chave e sem baixar vídeo.

A lista do canal vem em duas abas (vídeos e transmissões; os Shorts ficam numa terceira, que não é lida) e diz a duração
e se está no ar, mas não a data. A data exata só vem abrindo o vídeo, então quem chama abre só os que não conhece.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from esteira import entrada
from esteira.entrada import ErroEntrada

ABAS = ("videos", "streams")
RECENTES = 30  # por aba: um canal que publica todo dia pode ficar um mês sem ser olhado
NO_AR = ("is_live", "is_upcoming", "post_live")  # ao vivo, estreia ou transmissão marcada, gravação ainda sendo processada
SO_PARA_ALGUNS = ("subscriber_only", "premium_only", "needs_auth", "private")
DIAS_DO_YTDLP = 45  # versão mais velha que isto é a primeira suspeita quando algo falha
ATUALIZAR = {"nt": r".venv\Scripts\python.exe -m pip install -U yt-dlp", "posix": ".venv/bin/python -m pip install -U yt-dlp"}

# Os avisos do YouTube, do jeito que o yt-dlp repassa. "Try again later" vem depois de "Video unavailable" quando o site
# limitou os pedidos deste computador: o vídeo existe.
_TEMPORARIO = re.compile(r"try again later|rate.?limited", re.I)
_SUMIU = re.compile(r"video unavailable|has been removed|private video|video is private|no longer available|"
                    r"is not available|account .{0,60}terminated|not made this video available", re.I)
_AINDA_NAO = re.compile(r"premieres? in|premiere will begin|live event will begin|begin in a few|members.?only|join this channel", re.I)
_SEM_ABA = re.compile(r"does not have a (videos|streams) tab", re.I)
_REDE = re.compile(r"getaddrinfo|name resolution|resolve host|failed to resolve|network is unreachable|timed? ?out|"
                   r"connection (reset|refused|aborted)|unable to connect|no route to host|remote end closed", re.I)


@dataclass(frozen=True)
class NaLista:
    id: str
    titulo: str
    duracao: float | None
    esperar: bool  # no ar, marcado ou só para membros: ainda não é um vídeo que dê para baixar


@dataclass(frozen=True)
class Ficha:
    canal_id: str
    duracao: float | None
    publicado: datetime | None  # com fuso; None se o site não disse
    em_pe: bool
    esperar: bool


def link(id: str) -> str:
    return f"https://www.youtube.com/watch?v={id}"


def _numero(valor: object) -> float | None:
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


def _espera(dados: dict) -> bool:
    return dados.get("live_status") in NO_AR or dados.get("availability") in SO_PARA_ALGUNS


def listar(canal: str, criar: entrada.CriarBaixador | None = None) -> list[list[NaLista]]:
    """Os vídeos recentes do canal, uma lista por aba, do mais novo para o mais antigo."""
    abas = []
    for aba in ABAS:
        try:
            info = entrada.ler_lista(f"https://www.youtube.com/channel/{canal}/{aba}", criar, RECENTES, mudo=True)
        except ErroEntrada as erro:
            if not _SEM_ABA.search(str(erro)):
                raise
            info = {}
        abas.append([NaLista(str(e["id"]), entrada._texto(e.get("title")), _numero(e.get("duration")), _espera(e))
                     for e in info.get("entries") or [] if isinstance(e, dict) and re.fullmatch(r"[\w-]{11}", str(e.get("id")))])
    return abas


def publicado_em(info: dict) -> datetime | None:
    """Quando foi ao ar, com fuso. A estreia e a transmissão têm as duas datas, a do envio e a de ir ao ar: vale a última."""
    marcas = [m for chave in ("timestamp", "release_timestamp") if (m := _numero(info.get(chave))) is not None]
    if marcas:
        return datetime.fromtimestamp(max(marcas), timezone.utc)
    dia = str(info.get("release_date") or info.get("upload_date") or "")  # yt-dlp antigo: só o dia
    try:
        return datetime.strptime(dia, "%Y%m%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def consultar(id: str, criar: entrada.CriarBaixador | None = None) -> Ficha:
    """A ficha de um vídeo. Levanta ErroEntrada; `sumiu`, `ainda_nao` e `sem_rede` dizem o que a frase quer dizer."""
    info = entrada.ler_lista(link(id), criar, mudo=True)
    largura, altura = _numero(info.get("width")), _numero(info.get("height"))
    return Ficha(entrada._texto(info.get("channel_id"), 60), _numero(info.get("duration")), publicado_em(info),
                 bool(largura and altura and altura > largura), _espera(info))


# --- o que a mensagem do yt-dlp quer dizer ------------------------------------------------------------------------


def sumiu(erro: object) -> bool:
    return bool(_SUMIU.search(str(erro))) and not _TEMPORARIO.search(str(erro)) and not ainda_nao(erro)


def ainda_nao(erro: object) -> bool:
    return bool(_AINDA_NAO.search(str(erro)))


def sem_rede(erro: object) -> bool:
    return bool(_REDE.search(str(erro)))


def versao_do_ytdlp() -> str:
    try:
        from yt_dlp.version import __version__
    except ImportError:
        return ""
    return str(__version__)


def dica(erro: object, agora: datetime, sistema: str, versao: Callable[[], str] | None = None) -> str:
    """O YouTube muda e o yt-dlp velho para de funcionar: é a causa mais comum de uma falha que não é da rede nem do vídeo."""
    if "yt-dlp" not in str(erro) or sem_rede(erro) or sumiu(erro):
        return ""
    numeros = re.match(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", (versao or versao_do_ytdlp)())
    if numeros is None:
        return ""
    lancado = datetime(*map(int, numeros.groups()), tzinfo=timezone.utc)
    if (agora - lancado).days < DIAS_DO_YTDLP:
        return ""
    return f"O yt-dlp daqui é de {lancado:%d/%m/%Y}. Atualize: {ATUALIZAR.get(sistema, ATUALIZAR['posix'])}"
