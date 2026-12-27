from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from esteira import config, fuso
from esteira.aprovacao import imagens_aprovadas
from esteira.capa import Escolhida, extras_com_capa, para_publicar
from esteira.cortar import TRABALHO, ler_aprovados, pasta_do_corte
from esteira.creditos import faltando_credito_das_fotos
from esteira.fluxo_imagens import ler_creditos, ler_ia
from esteira.midia import ErroMidia, Midia, sondar
from esteira.publicar import instagram
from esteira.publicar.envio import assinatura, enviar
from esteira.publicar.fila import INATIVOS, Item, gravar_fila, ler_fila
from esteira.publicar.post import (
    ErroPost,
    ExtrasYouTube,
    Textos,
    conferir_extras_youtube,
    conferir_textos,
    faltando_aviso_ia,
    ler_extras_youtube,
    ler_post,
)
from esteira.receita import ler_receita
from esteira.revisao import video_final_desatualizado
from esteira.tela import VERTICAL, Tela, do_corte
from esteira.wikimedia import aviso_compartilha_igual

REDES = ("youtube", "instagram", "tiktok")
LIMITE_SHORTS = 180
VIDEO_FINAL_DESATUALIZADO = "vídeo final mais antigo que o corte.mp4: aprove de novo no painel ou refaça no CapCut"
DIAS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")
NOMES = {"youtube": "YouTube", "instagram": "Instagram", "tiktok": "TikTok"}
MODOS_TEXTO = {
    ("youtube", "privado"): "privado: você muda para agendado no Studio",
    ("youtube", "agendado"): "agendado: o YouTube publica sozinho",
    ("tiktok", "rascunho"): "rascunho: o texto não vai junto; cole no app",
    ("tiktok", "direto"): "direto: o PC publica no horário",
}


class ErroAgendar(Exception):
    pass


@dataclass
class Pedido:
    pasta: Path
    numero: int
    titulo: str
    video: Path
    duracao: float
    textos: Textos
    data: datetime
    redes: list[str]
    imagens_ia: int = 0
    imagens_no_video: list[dict] | None = None  # do vídeo aprovado pelo painel; None = desconhecidas (CapCut)
    creditos: list[str] = field(default_factory=list)
    extras: ExtrasYouTube = field(default_factory=ExtrasYouTube)  # tags, playlist e miniatura do post.md
    capa: Escolhida | None = None
    aviso_da_capa: str = ""
    tela: Tela = VERTICAL

    @property
    def ia(self) -> bool:
        """Vai com o rótulo de conteúdo sintético: IA confirmada no vídeo aprovado ou, sem saber (vídeo do
        CapCut), quando o corte tem imagem de IA gerada. Na dúvida, rotula."""
        if self.imagens_no_video is not None:
            return any(i.get("tipo") == "ia" for i in self.imagens_no_video)
        return self.imagens_ia > 0


def ler_data(texto: str, agora: datetime) -> datetime:
    """A data escrita, no fuso do canal."""
    try:
        escrita = datetime.strptime(texto.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        raise ErroAgendar("data inválida: use AAAA-MM-DD HH:MM") from None
    try:
        data = fuso.no_fuso(escrita, config.zona_do_canal())
    except fuso.ErroFuso as erro:
        raise ErroAgendar(f"data: {erro}") from None
    # Em UTC: no mesmo fuso o Python compara só o relógio, que passa duas vezes pela mesma hora quando atrasa.
    if data.astimezone(timezone.utc) <= agora.astimezone(timezone.utc):
        raise ErroAgendar("data no passado")
    return data


def _minutos(segundos: float) -> str:
    total = round(segundos)
    return f"{total // 60}:{total % 60:02d}"


def _credito(pasta_corte: Path) -> str | None:
    try:
        receita = ler_receita(pasta_corte / TRABALHO)
    except FileNotFoundError:
        return None
    return receita.musica.credito if receita.musica and receita.musica.credito else None


def _creditos_das_fotos(pasta_corte: Path, imagens: list[dict]) -> list[str]:
    creditos = ler_creditos(pasta_corte / TRABALHO)
    linhas = []
    usados = []
    for imagem in imagens:
        if imagem.get("tipo") != "foto":
            continue
        nome = Path(str(imagem.get("arquivo", ""))).name
        # O crédito gravado na montagem é o da foto que está no vídeo; o creditos.json pode já ser de outra.
        c = imagem.get("credito") if isinstance(imagem.get("credito"), dict) else creditos.get(nome)
        if c:
            linhas.append(f"- {c.get('autor', '')}, {c.get('licenca', '')}, {c.get('pagina', '')}")
            usados.append(c)
        else:
            linhas.append(f"- {nome}: crédito não encontrado (confira o guia.md)")
    if aviso := aviso_compartilha_igual(usados):
        linhas.append(aviso)
    return linhas


@lru_cache(maxsize=256)
def _medidas(video: Path, modificado: int, tamanho: int) -> Midia:
    """O ffprobe de cada vídeo, uma vez por versão do arquivo: a proposta do lote é refeita a cada mudança de data."""
    return sondar(video)


def preparar_pedido(pasta_episodio: Path, numero: int, data: str, redes: list[str], agora: datetime) -> Pedido:
    pasta_episodio = Path(pasta_episodio)
    for rede in redes:
        if rede not in REDES:
            raise ErroAgendar(f"rede desconhecida: {rede}; use {', '.join(REDES)}")
    redes = [r for r in REDES if r in redes]
    corte = next((c for c in ler_aprovados(pasta_episodio) if c.numero == numero), None)
    if corte is None:
        raise ErroAgendar(f"corte {numero} não está no aprovados.json")
    pasta_corte = pasta_do_corte(pasta_episodio, corte)
    tela = do_corte(pasta_corte)
    problemas: list[str] = []

    pasta_final = pasta_corte / "video-final"
    videos = sorted(p for p in pasta_final.glob("*") if p.suffix.lower() == ".mp4") if pasta_final.exists() else []
    video, duracao = None, 0.0
    no_video: list[dict] | None = None
    escolhida, aviso_da_capa = None, ""
    if not videos:
        problemas.append("video-final/ sem vídeo")
    elif len(videos) > 1:
        problemas.append(f"video-final/ com {len(videos)} vídeos: deixe só um")
    else:
        video = videos[0]
        try:
            versao = video.stat()
            midia = _medidas(video, versao.st_mtime_ns, versao.st_size)
        except ErroMidia as erro:
            problemas.append(f"vídeo ilegível: {erro}")
        else:
            duracao = midia.duracao
            if (midia.largura, midia.altura) != tela.tamanho:
                problemas.append(f"vídeo {midia.largura}x{midia.altura}, esperado {tela.largura}x{tela.altura}")
            limite = config.atual().limite_shorts
            if "youtube" in redes and not tela.deitada and midia.duracao > limite:  # deitado, entra como vídeo comum
                problemas.append(f"youtube: vídeo com {_minutos(midia.duracao)}; o Shorts aceita até {_minutos(limite)}")
            if "instagram" in redes:
                problemas += instagram.problemas_do_video(midia.duracao, versao.st_size)
        if video_final_desatualizado(pasta_corte, video):
            problemas.append(VIDEO_FINAL_DESATUALIZADO)
        no_video = imagens_aprovadas(pasta_corte, video)
        escolhida, aviso_da_capa = para_publicar(pasta_corte, video)

    textos = None
    extras = ExtrasYouTube()
    try:
        textos = ler_post(pasta_corte / "post.md")
    except ErroPost as erro:
        problemas.append(str(erro))
    else:
        problemas += conferir_textos(textos, _credito(pasta_corte), set(redes))
        if "youtube" in redes:
            extras = extras_com_capa(ler_extras_youtube(pasta_corte / "post.md"), escolhida)
            problemas += conferir_extras_youtube(extras, pasta_corte)
        if no_video and any(i.get("tipo") == "ia" for i in no_video):
            problemas += faltando_aviso_ia(textos, set(redes))
        if no_video:
            problemas += faltando_credito_das_fotos(pasta_corte, no_video, textos, redes)

    quando = None
    try:
        quando = ler_data(data, agora)
    except ErroAgendar as erro:
        problemas.append(str(erro))

    for item in ler_fila(pasta_episodio):
        if item.numero == numero and item.rede in redes and item.estado not in INATIVOS:
            problemas.append(f"{item.rede}: corte {numero} já agendado ({item.estado})")

    if problemas:
        raise ErroAgendar("\n".join(problemas))
    return Pedido(
        pasta_episodio, numero, corte.titulo, video, duracao, textos, quando, redes, len(ler_ia(pasta_corte / TRABALHO)),
        no_video, _creditos_das_fotos(pasta_corte, no_video or []), extras, escolhida, aviso_da_capa, tela,
    )


def no_horario_do_canal(data: str) -> datetime:
    """A data gravada na fila (com o deslocamento de quando foi agendada), no relógio do canal. O momento é o mesmo."""
    return datetime.fromisoformat(data).astimezone(config.zona_do_canal())


def data_por_extenso(data: datetime) -> str:
    """Com o nome da cidade do fuso do canal: "domingo, 08/11/2026 às 18:00 (Brasília)"."""
    onde = config.cidade_do_canal()
    if fuso.acontece_duas_vezes(data):
        onde += ", antes de o relógio atrasar"
    return f"{DIAS[data.weekday()]}, {data:%d/%m/%Y} às {data:%H:%M} ({onde})"


def _leva_o_quadro(rede: str, modos: dict) -> bool:
    """A API aceita o tempo do quadro da capa? O YouTube recebe a imagem, e o rascunho do TikTok não recebe nada."""
    return rede == "instagram" or (rede == "tiktok" and modos.get("tiktok") == "direto")


def _linha_da_capa(pedido: Pedido, modos: dict) -> str:
    def nomes(redes: list[str]) -> str:
        return " e ".join(NOMES[r] for r in redes)

    quadro = [r for r in pedido.redes if _leva_o_quadro(r, modos)]
    no_app = [r for r in pedido.redes if r == "tiktok" and r not in quadro]
    partes = []
    if pedido.capa is None:
        partes.append(pedido.aviso_da_capa or "nenhuma escolhida")
        if quadro:
            partes.append(f"{nomes(quadro)}: o primeiro quadro do vídeo")
        if "youtube" in pedido.redes and pedido.extras.miniatura is None:
            partes.append("YouTube: a que ele escolher")
    else:
        segundos = f"{pedido.capa.tempo_ms / 1000:.1f}".replace(".", ",")
        partes.append(f"a {pedido.capa.numero}, quadro em {segundos} s ({pedido.capa.arquivo.name})")
        if quadro:
            partes.append(f"vai para {nomes(quadro)}")
        if "youtube" in pedido.redes:
            nossa = pedido.extras.miniatura == pedido.capa.arquivo.resolve()
            partes.append("vai como miniatura para o YouTube" if nossa else "no YouTube vale a Miniatura do post.md")
    if no_app:
        partes.append("TikTok: escolha no app, o rascunho não leva capa")
    return "Capa: " + "; ".join(partes) + "."


def resumo(pedido: Pedido, modos: dict) -> str:
    linhas = [
        f"Corte {pedido.numero}: {pedido.titulo}",
        f"Vídeo: {pedido.video.name} ({_minutos(pedido.duracao)}, {pedido.tela.largura}x{pedido.tela.altura})",
        f"Data: {data_por_extenso(pedido.data)}",
    ]
    if pedido.tela.deitada:
        linhas += _avisos_do_deitado(pedido.redes)
    if pedido.imagens_no_video is not None:
        ia = sum(1 for i in pedido.imagens_no_video if i.get("tipo") == "ia")
        if ia:
            linhas.append(f"Imagens de IA no vídeo: {ia} (o aviso está nos textos).")
        if pedido.creditos:
            linhas += ["Créditos das fotos no vídeo:", *pedido.creditos]
    elif pedido.imagens_ia:
        n = pedido.imagens_ia
        gerada = "imagem de IA gerada" if n == 1 else "imagens de IA geradas"
        linhas.append(f"Este corte tem {n} {gerada}: confira se o vídeo final usa alguma e inclua o aviso.")
    if pedido.ia:
        rotulo = [NOMES[r] for r in pedido.redes if r != "tiktok" or modos.get("tiktok") == "direto"]
        sem = [NOMES[r] for r in pedido.redes if NOMES[r] not in rotulo]
        texto = f"Rótulo de conteúdo de IA: enviado ao {' e ao '.join(rotulo)}" if rotulo else "Rótulo de conteúdo de IA:"
        if sem:
            texto += f"{'; ' if rotulo else ' '}ligue no app: {', '.join(sem)}"
        linhas.append(texto + ".")
    linhas.append(_linha_da_capa(pedido, modos))
    t = pedido.textos
    corpos = {
        "youtube": f"Título: {t.youtube_titulo}\n{_linhas_extras(pedido.extras)}\n{t.youtube_descricao}",
        "instagram": t.instagram,
        "tiktok": t.tiktok,
    }
    for rede in pedido.redes:
        modo = MODOS_TEXTO.get((rede, modos.get(rede)))
        cabecalho = f"{NOMES[rede]} ({modo})" if modo else NOMES[rede]
        linhas += ["", f"== {cabecalho}", corpos[rede]]
    return "\n".join(linhas)


def _avisos_do_deitado(redes: list[str]) -> list[str]:
    """O que acontece com um vídeo 16:9 em cada rede: as três aceitam, mas só o YouTube foi feito para ele."""
    linhas = ["YouTube: vídeo deitado entra como vídeo comum, e não como Short."] if "youtube" in redes else []
    if outras := [NOMES[r] for r in redes if r != "youtube"]:
        linhas.append(f"{' e '.join(outras)}: aceita vídeo deitado, mas ele aparece pequeno, com faixas em cima e embaixo.")
    return linhas


def _linhas_extras(extras: ExtrasYouTube) -> str:
    """Tags, playlist e miniatura no resumo; sem eles, nada (o resumo fica como sempre foi)."""
    linhas = []
    if extras.tags:
        linhas.append(f"Tags: {', '.join(extras.tags)}")
    if extras.playlist:
        linhas.append(f"Playlist: {extras.playlist} (o vídeo entra nela depois do envio)")
    if extras.miniatura is not None:
        linhas.append(f"Miniatura: {extras.miniatura.name} (aplicada depois que o YouTube processa o vídeo)")
    return "".join(linha + "\n" for linha in linhas)


def confirmar(pedido: Pedido, modos: dict, redes_api: dict[str, object], base: Path | None = None) -> list[Item]:
    itens = [
        i for i in ler_fila(pedido.pasta)
        if not (i.numero == pedido.numero and i.rede in pedido.redes and i.estado in INATIVOS)
    ]
    novos = [
        Item(pedido.numero, rede, pedido.data.isoformat(), ia=pedido.ia,
             assinatura=assinatura(pedido.video, pedido.textos, rede, pedido.extras),
             capa_ms=pedido.capa.tempo_ms if pedido.capa and _leva_o_quadro(rede, modos) else None)
        for rede in pedido.redes
    ]
    itens += novos
    gravar_fila(pedido.pasta, itens, base)
    for item in novos:
        if item.rede == "youtube":
            enviar(pedido.pasta, itens, item, pedido.video, pedido.textos, modos["youtube"], redes_api["youtube"], base,
                   extras_youtube=pedido.extras)
    return novos
