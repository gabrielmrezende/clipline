"""Vídeo de apoio que se pode usar: Wikimedia Commons, sem conta nenhuma, e Pexels, para quem guardou uma chave gratuita dele.

A licença é lida vídeo a vídeo. O texto que vem dos sites é dado de terceiros: serve para dar o crédito, nunca de instrução."""

import json
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from esteira import config, rede, wikimedia
from esteira.midia import ErroMidia

SEGUNDOS = (3.0, 180.0)
MAIOR = 80_000_000  # bytes
ALTURAS = (1080, 720, 1440)  # o menor lado, da melhor escolha para a pior
PEXELS = "https://api.pexels.com/v1/videos/search"
LICENCA_PEXELS = "Pexels License"
PEDIDO = {
    "prop": "videoinfo", "viprop": "url|size|mime|extmetadata|derivatives", "viextmetadatafilter": wikimedia.CAMPOS_META,
    "viurlwidth": wikimedia.LARGURA_MINIATURA,
}
TIPOS_DO_COMMONS = {"video/webm", "video/ogg", "application/ogg", "video/mp4", "video/mpeg"}


@dataclass(frozen=True)
class Video:
    titulo: str
    pagina: str
    url: str
    largura: int
    altura: int
    segundos: float
    autor: str
    licenca: str
    onde: str  # "Wikimedia Commons" ou "Pexels"
    miniatura: str = ""

    @property
    def em_pe(self) -> bool:
        return self.altura > self.largura

    @property
    def credito(self) -> str:
        return f"Vídeo: {self.titulo}, de {self.autor}, {self.licenca}, via {self.onde} ({self.pagina})"


def _melhor_arquivo(opcoes: list[tuple[int, int, str, float]], segundos: float) -> tuple[int, int, str] | None:
    """`opcoes`: (largura, altura, endereço, bits por segundo). O tamanho certo para a tela, sem baixar 4K à toa."""
    servem = [(ALTURAS.index(min(w, h)) if min(w, h) in ALTURAS else 9, -min(w, h), w, h, url) for w, h, url, bits in opcoes
              if min(w, h) >= 700 and bits * segundos / 8 <= MAIOR]
    if not servem:
        return None
    _, _, w, h, url = min(servem)
    return w, h, url


def _do_commons(pagina: dict, aceitas: tuple[str, ...]) -> Video | None:
    info = (pagina.get("videoinfo") or [None])[0]
    if not info or info.get("mime") not in TIPOS_DO_COMMONS:
        return None
    segundos = float(info.get("duration") or 0)
    if not SEGUNDOS[0] <= segundos <= SEGUNDOS[1]:
        return None
    meta = {campo: str((dado or {}).get("value") or "") for campo, dado in (info.get("extmetadata") or {}).items()}
    licenca = meta.get("LicenseShortName", "")
    if not wikimedia.licenca_aceita(licenca, aceitas):
        return None
    autor = wikimedia.texto_limpo(meta.get("Artist") or meta.get("Attribution") or meta.get("Credit", ""), wikimedia.LIMITE_AUTOR)
    if not autor and wikimedia.tipo_de_licenca(licenca) in ("cc-by", "cc-by-sa"):
        return None  # sem ter a quem dar o crédito, a licença não se cumpre
    opcoes = [(int(d.get("width") or 0), int(d.get("height") or 0), str(d.get("src") or ""), float(d.get("bandwidth") or 0))
              for d in info.get("derivatives") or [] if "webm" in str(d.get("type")) and d.get("src")]
    opcoes.append((int(info.get("width") or 0), int(info.get("height") or 0), str(info.get("url") or ""),
                   float(info.get("size") or MAIOR * 2) * 8 / segundos))
    melhor = _melhor_arquivo(opcoes, segundos)
    if melhor is None:
        return None
    w, h, url = melhor
    titulo = str(pagina.get("title") or "")
    return Video(Path(titulo.removeprefix("File:")).stem, "https://commons.wikimedia.org/wiki/" + titulo.replace(" ", "_"), url, w, h, segundos,
                 autor or wikimedia.SEM_AUTOR, wikimedia.texto_limpo(licenca, 60), "Wikimedia Commons", str(info.get("thumburl") or ""))


def do_commons(busca: str, consultar=wikimedia.consultar) -> list[Video]:
    aceitas, achados = config.atual().imagens_licencas, {}
    for palavras in wikimedia.formas_no_titulo(busca):
        resposta = consultar({"action": "query", "generator": "search", "gsrsearch": f"{wikimedia.no_titulo(palavras)} filetype:video",
                              "gsrnamespace": 6, "gsrlimit": 15, **PEDIDO})
        paginas = sorted((resposta.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 0))
        for video in filter(None, (_do_commons(p, aceitas) for p in paginas)):
            achados.setdefault(video.pagina, video)
        if len(achados) >= 3:
            break
    return list(achados.values())


def tem_pexels() -> bool:
    from esteira.imagens_ia import chaves

    try:
        return chaves.tem_chave("pexels")
    except Exception:  # sem cofre neste sistema: segue sem o Pexels
        return False


def do_pexels(busca: str, em_pe: bool, abrir=rede.abrir_uma_vez) -> list[Video]:
    """Só com a chave que o dono guardou com `clipline imagens conectar pexels`. Ela nunca aparece em mensagem nem em arquivo."""
    from esteira.imagens_ia import chaves

    endereco = PEXELS + "?" + urllib.parse.urlencode(
        {"query": busca, "per_page": 12, "orientation": "portrait" if em_pe else "landscape"})
    with abrir(endereco, 20.0, {"Authorization": chaves.ler_chave("pexels") or ""}) as resposta:
        dados = json.loads(resposta.read())
    saida = []
    for v in dados.get("videos") or []:
        segundos = float(v.get("duration") or 0)
        if not SEGUNDOS[0] <= segundos <= SEGUNDOS[1]:
            continue
        opcoes = [(int(f.get("width") or 0), int(f.get("height") or 0), str(f.get("link") or ""), 5_000_000.0)
                  for f in v.get("video_files") or [] if f.get("file_type") == "video/mp4" and f.get("link")]
        if melhor := _melhor_arquivo(opcoes, segundos):
            w, h, url = melhor
            autor = wikimedia.texto_limpo(str((v.get("user") or {}).get("name") or ""), wikimedia.LIMITE_AUTOR) or wikimedia.SEM_AUTOR
            saida.append(Video(f"{busca} ({v.get('id')})", str(v.get("url") or "https://www.pexels.com"), url, w, h, segundos, autor,
                               LICENCA_PEXELS, "Pexels", str(v.get("image") or "")))
    return saida


def buscar(busca: str, em_pe: bool) -> list[Video]:
    """Os que servem, o melhor antes: na posição da tela e com o tamanho certo. Um site fora do ar não impede o outro."""
    achados: list[Video] = []
    falhas: list[Exception] = []
    fontes = [lambda: do_pexels(busca, em_pe)] if tem_pexels() else []
    for fonte in (*fontes, lambda: do_commons(busca)):
        try:
            achados += fonte()
        except (OSError, ValueError) as erro:
            falhas.append(erro)
    if not achados and falhas:
        raise ErroMidia(f"a busca de vídeos livres não respondeu: {str(falhas[0])[:120]}")
    return sorted(achados, key=lambda v: v.em_pe != em_pe)


def baixar(video: Video, destino: Path) -> None:
    partes = urllib.parse.urlsplit(video.url)
    if partes.scheme != "https":
        raise ErroMidia("o endereço do vídeo não é seguro")
    solto = destino.with_name(destino.name + ".tmp")
    try:
        with rede.abrir(video.url) as resposta, solto.open("wb") as saida:
            veio = 0
            while pedaco := resposta.read(1 << 20):
                veio += len(pedaco)
                if veio > MAIOR * 1.5:
                    raise ErroMidia("o vídeo livre é grande demais")
                saida.write(pedaco)
        solto.replace(destino)
    finally:
        solto.unlink(missing_ok=True)
