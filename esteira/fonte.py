"""Qualquer arquivo de fala vira uma fonte que a esteira sabe cortar.

A maioria dos vídeos entra como está. Os que enganariam as etapas seguintes ganham uma cópia de trabalho dentro do
episódio (`trabalho/fonte.mp4`), e o original nunca é tocado:

- só áudio: vira um vídeo em pé com a capa do programa e uma onda que acompanha a voz. Sem capa, o meio fica livre para
  o título de cada corte, que entra na montagem (`audiograma.py`);
- HDR do celular: as cores passam para o padrão das redes (sem isso, saem lavadas);
- pixel que não é quadrado (filmadora, TV antiga): o rosto deixa de sair achatado;
- som que começa depois da imagem: sem alinhar, a legenda anda na frente da boca;
- mais de uma faixa de som: fica a que tem fala;
- gravação do navegador sem índice: sem ele não dá para pular até o corte.
"""

import json
import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from esteira import caminhos, config
from esteira.audiograma import quebrar
from esteira.midia import ErroMidia, executar_ffmpeg, faixa_de_video, ler_faixas, saida_ffmpeg, sondar

TRABALHO, COPIA, FICHA = "trabalho", "fonte.mp4", "fonte.json"
EXTENSOES_DE_AUDIO = (".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac", ".wma")
HDR = ("arib-std-b67", "smpte2084")
DESCOMPASSO = 0.05  # segundos entre o começo do som e o da imagem
PIXEL_QUADRADO = 0.01
AMOSTRA = 60  # segundos ouvidos em cada ponto para saber qual faixa tem fala
PONTOS_DA_AMOSTRA = (0.1, 0.5, 0.8)
MUDO = -60.0  # dB
VIDEO = (
    ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "21", "-b:v", "0"],
    ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"],
)
SOM = ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
ALINHAR = "aresample=48000:async=1:first_pts=0"
SO_AUDIO = "é só áudio: o vídeo leva a capa do programa e uma onda da voz"
TELA = (1080, 1920)
FUNDO = (22, 23, 27)
CAPA = 760  # lado da capa quadrada, em pixels
TOPO_DA_CAPA = 250
ONDA = (760, 130)
TOPO_DA_ONDA = 1060
ONDA_SEM_CAPA, TOPO_SEM_CAPA = (912, 230), 920
NOME_DO_PROGRAMA, TOPO_DO_NOME = 44, 270  # px: pequeno, em cima do lugar do título do corte
BARRAS = 48
# Onde está cada coisa na cópia de trabalho, em frações dela: a capa, para os cortes que não são 9:16.
LUGAR_DA_CAPA = ((TELA[0] - CAPA) / 2 / TELA[0], TOPO_DA_CAPA / TELA[1], (TELA[0] + CAPA) / 2 / TELA[0], (TOPO_DA_CAPA + CAPA) / TELA[1])
SEM_CAPA = ("é só áudio, e não achei a capa do programa: o corte leva o título grande e a onda da voz. Para sair com a capa, "
            "ponha capa.jpg ao lado do arquivo ou na pasta da identidade e comece de novo")


@dataclass
class Fonte:
    """O que muda na cópia de trabalho. Sem motivo, o arquivo original serve."""

    so_audio: bool = False
    filtros: list[str] = field(default_factory=list)
    alinhar: bool = False
    faixa: int = 0  # a faixa de som com fala
    refazer_indice: bool = False
    motivos: list[str] = field(default_factory=list)


def e_audio(arquivo: Path) -> bool:
    return Path(arquivo).suffix.lower() in EXTENSOES_DE_AUDIO


def so_audio(pasta: Path) -> bool:
    """O episódio desta pasta veio de um arquivo só de som? O vídeo dele é a capa com a onda: não há rosto a procurar."""
    try:
        return SO_AUDIO in json.loads((Path(pasta) / "episodio.json").read_text("utf-8"))["ajustes_da_fonte"]
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _inicio(faixa: dict) -> float:
    try:
        return float(faixa.get("start_time") or 0)
    except ValueError:
        return 0.0


def _pixel(faixa: dict) -> float:
    a, _, b = str(faixa.get("sample_aspect_ratio") or "1:1").partition(":")
    try:
        return float(a) / float(b) or 1.0
    except (ValueError, ZeroDivisionError):
        return 1.0


def _volume(arquivo: Path, faixa: int, duracao: float) -> float:
    """O volume médio de uma faixa, em três amostras: um programa pode começar mudo."""
    volumes = []
    for ponto in PONTOS_DA_AMOSTRA:
        log = saida_ffmpeg(["-ss", f"{duracao * ponto:.1f}", "-t", str(AMOSTRA), "-i", str(arquivo), "-map", f"0:a:{faixa}",
                            "-af", "volumedetect", "-f", "null", "-"])
        achado = re.search(r"mean_volume:\s*(-?[\d.]+) dB", log)
        volumes.append(float(achado.group(1)) if achado else -91.0)
    return max(volumes)


def faixa_com_fala(volumes: list[float]) -> int:
    """A primeira que não é muda. Várias com som: a primeira, que nos gravadores é a mistura."""
    return next((i for i, v in enumerate(volumes) if v > MUDO), 0)


def examinar(arquivo: Path, medir: Callable[[Path, int, float], float] = _volume) -> Fonte:
    dados = ler_faixas(arquivo)
    sons = [s for s in dados["streams"] if s.get("codec_type") == "audio"]
    if not sons:
        raise ErroMidia(f"Este arquivo não tem som, e sem fala não há o que cortar: {arquivo}")
    video, fonte = faixa_de_video(dados), Fonte()
    if len(sons) > 1:
        duracao = float((dados.get("format") or {}).get("duration") or 0)
        fonte.faixa = faixa_com_fala([medir(arquivo, i, duracao) for i in range(len(sons))])
        if fonte.faixa:
            fonte.motivos.append(f"a fala está na faixa de som {fonte.faixa + 1}")
    if video is None:
        fonte.so_audio, fonte.alinhar = True, True
        fonte.motivos.append(SO_AUDIO)
        return fonte
    pixel = _pixel(video)
    if abs(pixel - 1) > PIXEL_QUADRADO:
        fonte.filtros.append("scale=trunc(iw*sar/2)*2:ih,setsar=1")
        fonte.motivos.append("a imagem estava achatada (o pixel deste formato não é quadrado)")
    if video.get("color_transfer") in HDR:
        fonte.filtros.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                             "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
        fonte.motivos.append("as cores são HDR, e as redes mostram melhor as comuns")
    if abs(_inicio(sons[fonte.faixa]) - _inicio(video)) > DESCOMPASSO:
        fonte.alinhar = True
        fonte.motivos.append("o som e a imagem começavam em tempos diferentes")
        if _inicio(video) > _inicio(sons[fonte.faixa]):
            fonte.filtros.append("fps=30:start_time=0")
    if not (dados.get("format") or {}).get("duration"):
        fonte.refazer_indice = True
        fonte.motivos.append("a gravação não tinha índice, e sem ele não dá para pular até o corte")
    return fonte


# --- só áudio -------------------------------------------------------------------------------------------------------


def tem_capa(arquivo: Path) -> bool:
    return any(s.get("codec_type") == "video" for s in ler_faixas(arquivo)["streams"]) or _capa_ao_lado(arquivo) is not None


def _capa_ao_lado(arquivo: Path) -> Path | None:
    lugares = [Path(arquivo).parent, caminhos.IDENTIDADE]
    return next((p for lugar in lugares for nome in ("capa.jpg", "capa.png", "capa.jpeg") if (p := lugar / nome).is_file()), None)


def sem_capa(pasta: Path) -> bool:
    """O episódio é só áudio e a cópia de trabalho deixou o meio livre para o título do corte."""
    try:
        ficha = json.loads((Path(pasta) / TRABALHO / FICHA).read_text("utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(ficha, dict) and bool(ficha.get("sem_capa"))


def fundo_liso(proporcao: float) -> tuple[float, float, float, float]:
    """O pedaço da cópia sem capa que não tem nada escrito, entre o nome do programa e a onda, na proporção pedida."""
    topo, base = TOPO_DO_NOME + 130, TOPO_SEM_CAPA - 20
    metade = min(1.0, (base - topo) * proporcao / TELA[0]) / 2
    return 0.5 - metade, topo / TELA[1], 0.5 + metade, base / TELA[1]


def _imagem_da_capa(arquivo: Path, pasta: Path) -> Path | None:
    """A capa que veio dentro do arquivo; sem ela, `capa.jpg` ou `capa.png` ao lado do áudio ou na pasta da identidade."""
    if any(s.get("codec_type") == "video" for s in ler_faixas(arquivo)["streams"]):
        saida = pasta / "capa.png"
        try:
            executar_ffmpeg(["-y", "-i", str(arquivo), "-an", "-frames:v", "1", str(saida)])
            return saida
        except ErroMidia:
            pass
    return _capa_ao_lado(arquivo)


def _cor(ass: str) -> tuple[int, int, int]:
    """&H00BBGGRR, a cor de destaque da legenda, em RGB."""
    valor = ass.removeprefix("&H")[-6:]
    return int(valor[4:6], 16), int(valor[2:4], 16), int(valor[0:2], 16)


def desenhar_fundo(capa: Path | None, titulo: str, saida: Path) -> None:
    """O quadro parado: a capa inteira sobre ela mesma, grande e escura. Sem capa, um fundo com o nome do programa pequeno
    em cima e o meio livre."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

    largura, altura = TELA
    if capa is not None:
        with Image.open(capa) as original:
            arte = ImageOps.exif_transpose(original).convert("RGB")
        fundo = ImageOps.fit(arte, (largura // 8, altura // 8)).filter(ImageFilter.GaussianBlur(9)).resize(TELA, Image.Resampling.BICUBIC)
        fundo = ImageEnhance.Brightness(fundo).enhance(0.38)
        quadro = ImageOps.contain(arte, (CAPA, CAPA), Image.Resampling.LANCZOS)
        mascara = Image.new("L", quadro.size, 0)
        ImageDraw.Draw(mascara).rounded_rectangle((0, 0, quadro.width - 1, quadro.height - 1), 28, fill=255)
        fundo.paste(quadro, ((largura - quadro.width) // 2, TOPO_DA_CAPA + (CAPA - quadro.height) // 2), mascara)
    else:
        fundo = _luz(_cor(config.atual().legenda_cor_destaque))
        desenho = ImageDraw.Draw(fundo)
        letra = ImageFont.truetype(str(caminhos.FONTES / "Montserrat-Bold.ttf"), NOME_DO_PROGRAMA)
        for i, linha in enumerate(quebrar(titulo, lambda t: desenho.textlength(t, font=letra), CAPA)[:2]):
            desenho.text((largura / 2, TOPO_DO_NOME + i * round(NOME_DO_PROGRAMA * 1.2)), linha, font=letra, fill=(176, 178, 186), anchor="ma")
    fundo.save(saida)


def _luz(cor: tuple[int, int, int]):
    """Um fundo escuro com uma luz fraca, da cor de destaque do canal, atrás da onda. Feito pequeno e ampliado, com um grão
    fino: num degradê escuro liso, a compressão das redes desenha faixas."""
    from PIL import Image, ImageChops

    largura, altura = TELA
    pequeno = largura // 8, altura // 8
    luz = ImageChops.invert(Image.radial_gradient("L")).resize((pequeno[0] * 2, pequeno[1]), Image.Resampling.BICUBIC)
    centro = (TOPO_SEM_CAPA + ONDA_SEM_CAPA[1] // 2) // 8
    mascara = Image.new("L", pequeno, 0)
    mascara.paste(luz.point(lambda v: round(v * 0.16)), (-pequeno[0] // 2, centro - pequeno[1] // 2))
    fundo = Image.composite(Image.new("RGB", pequeno, cor), Image.new("RGB", pequeno, FUNDO), mascara)
    fundo = fundo.resize(TELA, Image.Resampling.BICUBIC)
    grao = Image.effect_noise(TELA, 5).convert("RGB")
    return ImageChops.add(fundo, grao, 1, -128)


def _mascara_das_barras(saida: Path, onda: tuple[int, int] = ONDA) -> None:
    """Corta a onda em barras, com o intervalo entre elas transparente."""
    from PIL import Image, ImageDraw

    imagem = Image.new("L", onda, 0)
    desenho, passo = ImageDraw.Draw(imagem), onda[0] / BARRAS
    for i in range(BARRAS):
        desenho.rectangle((round(i * passo), 0, round(i * passo + passo * 0.55), onda[1]), fill=255)
    imagem.save(saida)


def _video_do_audio(arquivo: Path, fonte: Fonte, titulo: str, saida: Path) -> None:
    ajustes = config.atual()
    with tempfile.TemporaryDirectory(prefix="fonte-") as temporaria:
        pasta = Path(temporaria)
        capa = _imagem_da_capa(arquivo, pasta)
        onda, topo = (ONDA, TOPO_DA_ONDA) if capa is not None else (ONDA_SEM_CAPA, TOPO_SEM_CAPA)
        desenhar_fundo(capa, titulo, pasta / "fundo.png")
        _mascara_das_barras(pasta / "barras.png", onda)
        tom = "0x{:02X}{:02X}{:02X}".format(*_cor(ajustes.legenda_cor_destaque))
        filtro = (
            f"[0:a:{fonte.faixa}]{ALINHAR},asplit=2[som][onda];"
            f"[onda]aformat=channel_layouts=mono,dynaudnorm=f=250:g=11,showwaves=s={BARRAS}x{onda[1] // 2}:mode=cline:rate=30:colors={tom}:"
            f"scale=sqrt:draw=full,format=rgba,scale={onda[0]}:{onda[1]}:flags=neighbor,split[cor][forma];"
            f"[forma]alphaextract[alfa];[2:v]format=gray[barras];[alfa][barras]blend=all_mode=multiply[corte];"
            f"[cor][corte]alphamerge[barra];"
            f"[1:v]format=yuv420p[fundo];[fundo][barra]overlay={(TELA[0] - onda[0]) // 2}:{topo}:shortest=1,format=yuv420p[v]"
        )
        _codificar(["-i", str(arquivo), "-loop", "1", "-framerate", "30", "-i", str(pasta / "fundo.png"), "-loop", "1", "-framerate",
                    "30", "-i", str(pasta / "barras.png"), "-filter_complex", filtro, "-map", "[v]", "-map", "[som]"], SOM, saida)


# --- a cópia de trabalho ----------------------------------------------------------------------------------------------


def _codificar(entrada: list[str], som: list[str], saida: Path) -> None:
    for i, encoder in enumerate(VIDEO):
        try:
            return executar_ffmpeg(["-y", *entrada, *encoder, "-pix_fmt", "yuv420p", *som, "-shortest", "-movflags", "+faststart", str(saida)])
        except ErroMidia:
            if i == len(VIDEO) - 1:
                raise


def _copiar(arquivo: Path, fonte: Fonte, saida: Path) -> None:
    mapa = ["-i", str(arquivo), "-map", "0:v:0", "-map", f"0:a:{fonte.faixa}"]
    som = ["-af", ALINHAR, *SOM]
    if fonte.filtros:
        _codificar([*mapa, "-vf", ",".join(fonte.filtros)], som, saida)
        return
    try:  # a imagem serve como está: copiar leva segundos
        executar_ffmpeg(["-y", *mapa, "-c:v", "copy", *som, "-movflags", "+faststart", str(saida)])
    except ErroMidia:  # o formato da imagem não cabe num mp4
        _codificar(mapa, som, saida)


def preparar(arquivo: Path, pasta: Path, titulo: str = "") -> tuple[Path, list[str]]:
    """O vídeo que as etapas seguintes leem, e por que não é o original. Rodar de novo aproveita a cópia que já existe."""
    arquivo, pasta = Path(arquivo).resolve(), Path(pasta)
    fonte = examinar(arquivo)
    if not fonte.motivos:
        return arquivo, []
    falta_a_capa = fonte.so_audio and not tem_capa(arquivo)
    if falta_a_capa:
        fonte.motivos[-1] = SEM_CAPA
    destino = pasta / TRABALHO / COPIA
    if not destino.is_file():
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_name("fonte.tmp.mp4")
        try:
            if fonte.so_audio:
                _video_do_audio(arquivo, fonte, titulo or arquivo.stem, temporario)
            else:
                _copiar(arquivo, fonte, temporario)
            sondar(temporario)
            shutil.move(temporario, destino)
            if falta_a_capa:
                caminhos.gravar_atomico(destino.with_name(FICHA), json.dumps({"sem_capa": True}))
        finally:
            temporario.unlink(missing_ok=True)
    return destino, fonte.motivos
