"""Entrada por link: baixa um vídeo com o yt-dlp para a pasta de entrada do canal e grava de onde ele veio.

A pasta fica ao lado das outras do canal (`0 - Entrada/`), nunca dentro de `1 - Programas/`, que é só leitura.
Ao lado de cada vídeo vai um `<nome>.origem.json` com o link, o título, o canal, a data e a licença que o site
informa. O yt-dlp é opcional (extra `[entrada]`) e só é importado na hora de baixar.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from esteira import caminhos
from esteira.midia import binario
from esteira.publicar.fila import Ocupado, trava

PASTA = caminhos.ENTRADA  # [pastas] entrada no clipline.toml; padrão: "0 - Entrada" na raiz
SUFIXO_ORIGEM = ".origem.json"
# Até 1080p (o episódio vira 1080x1920; mais que isso só pesa), de preferência H.264 + AAC, que o ffmpeg lê rápido.
FORMATO = "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b"
EXTENSOES = (".mp4", ".mkv", ".webm", ".mov", ".mp3", ".m4a", ".ogg", ".opus", ".wav")
LIMITE_TEXTO = 200
LIMITE_DESCRICAO = 5000
LIMITE_NOME = 60
IDADE_DO_DOWNLOAD = 24 * 3600
AVISO_DIREITOS = (
    "Atenção: só baixe e corte vídeos sobre os quais você tem direitos (o seu próprio canal, uma autorização por "
    "escrito ou uma licença que permita reutilizar e adaptar). A licença que o site informa fica no .origem.json, "
    "mas não substitui a sua conferência."
)

CriarBaixador = Callable[[dict], object]


class ErroEntrada(Exception):
    pass


@dataclass
class Origem:
    url: str
    titulo: str
    canal: str
    data: str  # AAAA-MM-DD da publicação, ou "" se o site não informa
    licenca: str  # como o site informa; "" se não informa
    site: str
    id: str
    duracao: float | None = None
    baixado_em: str = ""
    canal_id: str = ""  # o ID do canal no site; "" num .origem.json antigo ou se o site não informa
    visualizacoes: int | None = None  # no dia em que baixou
    descricao: str = ""  # serve para conferir a grafia dos nomes; "" num .origem.json antigo


def _texto(valor: object, limite: int = LIMITE_TEXTO) -> str:
    """Texto de terceiros (título, canal): numa linha, sem caracteres de controle e com tamanho limitado."""
    sem_cor = re.sub(r"\x1b\[[0-9;]*m", "", str(valor or ""))  # as mensagens de erro do yt-dlp vêm coloridas
    limpo = "".join(c for c in " ".join(sem_cor.split()) if c.isprintable())
    return limpo if len(limpo) <= limite else limpo[: limite - 1] + "…"


def _nome_seguro(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", sem_acento).strip("-")


def origem_de(info: dict, url: str) -> Origem:
    data = str(info.get("upload_date") or "")
    duracao = info.get("duration")
    return Origem(
        url=_texto(info.get("webpage_url") or url, 500),
        titulo=_texto(info.get("title")),
        canal=_texto(info.get("channel") or info.get("uploader")),
        data=f"{data[:4]}-{data[4:6]}-{data[6:]}" if re.fullmatch(r"\d{8}", data) else "",
        licenca=_texto(info.get("license")),
        site=_texto(info.get("extractor_key") or info.get("extractor"), 60),
        id=_texto(info.get("id"), 60),
        duracao=float(duracao) if isinstance(duracao, (int, float)) and not isinstance(duracao, bool) else None,
        canal_id=_texto(info.get("channel_id"), 60),
        descricao=_texto(info.get("description"), LIMITE_DESCRICAO),
        visualizacoes=vistos if isinstance(vistos := info.get("view_count"), int) and not isinstance(vistos, bool) else None,
    )


def canal_autorizado(origem: Origem, canais: tuple[str, ...]) -> bool:
    """O vídeo é de um canal que o dono autorizou em `[automatico] canais`? Vale o ID, nunca o nome.

    Só YouTube: os IDs da lista são de lá, e outro site poderia informar um ID igual."""
    return origem.site.casefold() == "youtube" and bool(origem.canal_id) and origem.canal_id in canais


def _id_no_link(url: str) -> str:
    """O ID do vídeo num link do YouTube (watch, youtu.be, shorts, live); "" se não der para saber."""
    achado = re.search(r"(?:youtu\.be/|/shorts/|/live/|/embed/|[?&]v=)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])", url)
    return achado.group(1) if achado else ""


def ja_baixado(url: str, pasta: Path | None = None) -> Path | None:
    """O vídeo deste link que já está na pasta de entrada (pelo .origem.json), sem consultar a rede."""
    pasta = Path(pasta or PASTA)
    if not pasta.is_dir():
        return None
    ident = _id_no_link(url)
    for registro in sorted(pasta.glob(f"*{SUFIXO_ORIGEM}")):
        try:
            dados = json.loads(registro.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(dados, dict):
            continue
        mesmo = dados.get("url") == url or (ident and dados.get("id") == ident and dados.get("site") == "Youtube")
        if not mesmo:
            continue
        base = registro.name.removesuffix(SUFIXO_ORIGEM)
        video = next((v for v in sorted(pasta.glob("*")) if v.stem == base and v.suffix.lower() in EXTENSOES), None)
        if video is not None:
            return video
    return None


def nome_do_video(origem: Origem) -> str:
    """`Titulo-do-video-<id>.mp4`, só com letras, números e hífens: seguro em qualquer sistema de arquivos."""
    base = _nome_seguro(origem.titulo)[:LIMITE_NOME].strip("-") or "video"
    ident = _nome_seguro(origem.id)[:30]
    return f"{base}-{ident}.mp4" if ident else f"{base}.mp4"


def arquivo_de_origem(video: Path) -> Path:
    return Path(video).with_name(Path(video).stem + SUFIXO_ORIGEM)


def ler_origem(video: Path) -> dict | None:
    """O .origem.json ao lado do vídeo, ou None se não houver ou estiver ilegível."""
    try:
        dados = json.loads(arquivo_de_origem(video).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


def resumo(origem: Origem, destino: Path) -> list[str]:
    if origem.duracao is None:
        duracao = "?"
    else:
        horas, resto = divmod(int(origem.duracao), 3600)
        duracao = f"{horas}:{resto // 60:02d}:{resto % 60:02d}" if horas else f"{resto // 60}:{resto % 60:02d}"
    return [
        f"Título: {origem.titulo or '(sem título)'}",
        f"Canal: {origem.canal or '(não informado)'}",
        f"Publicado em: {origem.data or '(não informado)'}",
        f"Duração: {duracao}",
        f"Licença: {origem.licenca or 'não informada pelo site'}",
        f"Link: {origem.url}",
        f"Destino: {destino}",
    ]


def _criar_ydl(opcoes: dict):
    try:
        from yt_dlp import YoutubeDL
    except ImportError:
        from esteira.preparar import comando

        raise ErroEntrada(f"falta o yt-dlp, que pega o vídeo pelo link. Para baixar, rode: {comando('preparar')}") from None
    return YoutubeDL(opcoes)


def _extrair(criar: CriarBaixador, opcoes: dict, url: str, baixar: bool) -> tuple[dict, str | None]:
    """Roda o yt-dlp e devolve as informações e, se baixou, o arquivo gravado."""
    try:
        with criar(opcoes) as ydl:
            info = ydl.extract_info(url, download=baixar)
            if not isinstance(info, dict):
                raise ErroEntrada(f"o yt-dlp não reconheceu o link: {_texto(url)}")
            gravados = info.get("requested_downloads") or []
            arquivo = gravados[0].get("filepath") if gravados and isinstance(gravados[0], dict) else None
            if baixar and not arquivo:
                arquivo = ydl.prepare_filename(info)
    except ErroEntrada:
        raise
    except Exception as erro:  # DownloadError e afins: rede, link privado, site sem suporte
        raise ErroEntrada(f"o yt-dlp falhou: {_texto(erro, 300)}") from None
    if info.get("_type") in ("playlist", "multi_video") or "entries" in info:
        raise ErroEntrada("o link é de uma lista de vídeos: passe o link de um vídeo só")
    if info.get("is_live"):
        raise ErroEntrada("o link é de uma transmissão ao vivo: espere ela terminar")
    return info, arquivo


def ler_lista(endereco: str, criar: CriarBaixador | None = None, quantos: int = 0, mudo: bool = False) -> dict:
    """O que o yt-dlp diz de uma lista ou aba de canal, sem abrir vídeo por vídeo. `mudo`: o erro só volta como exceção."""
    opcoes: dict = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": "in_playlist"}
    if quantos:
        opcoes["playlistend"] = quantos
    if mudo:
        opcoes["logger"] = Mudo()
    try:
        with (criar or _criar_ydl)(opcoes) as ydl:
            info = ydl.extract_info(endereco, download=False)
    except ErroEntrada:
        raise
    except Exception as erro:  # DownloadError e afins
        raise ErroEntrada(f"o yt-dlp falhou: {_texto(erro, 300)}") from None
    return info if isinstance(info, dict) else {}


class Mudo:
    """Para o yt-dlp não escrever na tela um erro que quem chamou já trata."""

    def debug(self, _texto_: str) -> None: ...

    info = warning = error = debug


def consultar(url: str, pasta: Path | None = None, criar: CriarBaixador | None = None) -> tuple[Origem, Path]:
    """Lê título, canal, data e licença sem baixar nada, e diz onde o vídeo ficaria."""
    # extract_flat: um link de lista volta como lista, sem abrir vídeo por vídeo, e é recusado.
    opcoes = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True,
              "extract_flat": "in_playlist"}
    info, _ = _extrair(criar or _criar_ydl, opcoes, url, baixar=False)
    origem = origem_de(info, url)
    return origem, Path(pasta or PASTA) / nome_do_video(origem)


def baixar(
    url: str,
    pasta: Path | None = None,
    criar: CriarBaixador | None = None,
    forcar: bool = False,
    agora: Callable[[], datetime] = datetime.now,
    conferir: Callable[[Origem], None] | None = None,
) -> tuple[Path, Origem]:
    """Baixa o vídeo para a pasta de entrada e grava o .origem.json ao lado. Nada é sobrescrito sem `forcar`.

    `conferir` recebe a origem lida do site antes do download e levanta ErroEntrada para impedir (o `fazer` confere
    ali o ID do canal)."""
    pasta = Path(pasta or PASTA)
    criar = criar or _criar_ydl
    origem, destino = consultar(url, pasta, criar)
    if conferir is not None:
        conferir(origem)
    destino = caminhos.garantir_escrita(destino, base_extra=pasta)
    if not forcar and (destino.exists() or arquivo_de_origem(destino).exists()):
        raise FileExistsError(f"Vídeo já baixado: {destino} (use --forcar para baixar de novo)")
    destino.parent.mkdir(parents=True, exist_ok=True)
    opcoes = {
        "outtmpl": str(destino.with_suffix("")).replace("%", "%%") + ".%(ext)s",  # % na pasta não vira campo
        "format": FORMATO,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "overwrites": forcar,
        "no_warnings": True,
    }
    ffmpeg = Path(binario("ffmpeg"))
    if ffmpeg.is_file():
        opcoes["ffmpeg_location"] = str(ffmpeg)
    with _so_um_baixa(destino):
        _, arquivo = _extrair(criar, opcoes, origem.url or url, baixar=True)
        video = caminhos.garantir_escrita(Path(arquivo or destino), base_extra=pasta)
        if not video.is_file():
            raise ErroEntrada(f"o yt-dlp terminou sem gravar o vídeo em {pasta}")
        origem.baixado_em = agora().isoformat(timespec="seconds")
        registro = caminhos.garantir_escrita(arquivo_de_origem(video), base_extra=pasta)
        caminhos.gravar_atomico(registro, json.dumps(asdict(origem), ensure_ascii=False, indent=2) + "\n")
    return video, origem


@contextmanager
def _so_um_baixa(destino: Path) -> Iterator[None]:
    """O painel, o terminal e a vigia podem pedir o mesmo link ao mesmo tempo: dois yt-dlp no mesmo arquivo o estragam."""
    try:
        with trava(destino.with_suffix(".baixando"), IDADE_DO_DOWNLOAD):
            yield
    except Ocupado:
        raise Ocupado("este vídeo já está sendo baixado em outra janela. Espere terminar") from None
