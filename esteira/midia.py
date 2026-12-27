import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from esteira.caminhos import BIN


def _fora_do_path(nome: str) -> str | None:
    """Onde o winget e o Homebrew deixam o ffmpeg. A janela aberta antes da instalação ainda não tem essa pasta no
    PATH, e a fórmula ffmpeg-full (a que tem legenda) nunca entra nele."""
    if os.name == "nt":
        pacotes = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        achados = sorted(pacotes.glob(f"Gyan.FFmpeg*/*/bin/{nome}.exe"), key=lambda a: a.stat().st_mtime)
        return str(achados[-1]) if achados else None
    pastas = (Path(raiz) / "opt" / "ffmpeg-full" / "bin" for raiz in ("/opt/homebrew", "/usr/local"))
    return next((str(p / nome) for p in pastas if (p / nome).is_file()), None)


def binario(nome: str) -> str:
    """O ffmpeg/ffprobe de bin/ ou, sem ele, o do PATH. No macOS, o ffmpeg-full vem antes: o do PATH não tem legenda."""
    for candidato in (BIN / f"{nome}.exe", BIN / nome):
        if candidato.is_file():
            return str(candidato)
    if sys.platform == "darwin" and (completo := _fora_do_path(nome)):
        return completo
    return shutil.which(nome) or _fora_do_path(nome) or str(BIN / f"{nome}.exe")


class ErroMidia(Exception):
    pass


@dataclass
class Midia:
    duracao: float
    largura: int
    altura: int
    tem_audio: bool
    fps: float = 0.0


PONTOS_DA_IMAGEM = 6  # quadros comparados para dizer que a imagem não muda
MESMA_IMAGEM = 12  # de 255, no ponto que mais mudou; medido: 0 na imagem parada, mais de 100 com alguém na tela
SEM_QUADRO = 0.4  # segundos sem quadro novo: um vídeo de câmera nunca fica tanto


def _rodar(
    comando: list[str], cwd: Path | None, timeout: float | None = None
) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            comando, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ErroMidia(f"ffmpeg demorou mais de {timeout:g} s") from None


def executar_ffmpeg(args: list[str], cwd: Path | None = None, timeout: float | None = None) -> None:
    resultado = _rodar(
        [binario("ffmpeg"), "-hide_banner", "-loglevel", "error", *args], cwd, timeout
    )
    if resultado.returncode != 0:
        raise ErroMidia(f"ffmpeg falhou: {resultado.stderr[-800:]}")


def saida_ffmpeg(args: list[str]) -> str:
    resultado = _rodar([binario("ffmpeg"), "-hide_banner", *args], None)
    if resultado.returncode != 0:
        raise ErroMidia(f"ffmpeg falhou: {resultado.stderr[-800:]}")
    return resultado.stderr


def som_cru(args: list[str]) -> bytes:
    """O que o ffmpeg escreve na saída padrão, para quem lê o som direto na memória."""
    feito = subprocess.run([binario("ffmpeg"), "-v", "error", "-nostdin", *args], capture_output=True, check=False)
    if feito.returncode != 0:
        raise ErroMidia(f"não consegui ler o som: {feito.stderr.decode('utf-8', 'replace')[-300:]}")
    return feito.stdout


def pico_de_audio(video: Path, duracao: float | None = None) -> float:
    limite = ["-t", f"{duracao:.3f}"] if duracao is not None else []
    log = saida_ffmpeg(["-i", str(video), *limite, "-vn", "-af", "volumedetect", "-f", "null", "-"])
    achado = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", log)
    if not achado:
        raise ErroMidia(f"Não consegui medir o áudio de {video}")
    return float(achado.group(1))


LIMIAR_SILENCIO_DB = -35.0
SILENCIO_MINIMO = 0.25


def quadro_parado(video: Path, inicio: float, fim: float) -> float | None:
    """O tempo do quadro que está na tela em `inicio`, se entre `inicio` e `fim` o vídeo passa um tempo sem quadro novo.

    Gravação de tela e de chamada só grava quadro quando algo muda: um slide parado pode ficar 30 s sem nenhum. Quem corta
    ali precisa começar a ler no quadro anterior e segurar cada um até o próximo. None: os quadros são regulares."""
    resultado = _rodar([
        binario("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
        "-read_intervals", f"{max(0.0, inicio):.3f}%{fim:.3f}", "-of", "csv=p=0", str(video)], None)
    tempos = sorted(float(t) for t in re.findall(r"^-?\d+(?:\.\d+)?", resultado.stdout, re.MULTILINE))
    if resultado.returncode != 0 or not tempos:
        return None
    na_tela = max((t for t in tempos if t <= inicio), default=tempos[0])
    dentro = [t for t in tempos if na_tela <= t <= fim]
    if all(b - a <= SEM_QUADRO for a, b in zip(dentro, [*dentro[1:], fim])):
        return None
    return na_tela


def imagem_parada(video: Path, inicio: float, fim: float) -> bool:
    """A mesma imagem entre `inicio` e `fim`: a capa do programa, uma foto, um slide. Para no primeiro quadro diferente:
    num vídeo comum, abre só dois."""
    primeiro = b""
    with tempfile.TemporaryDirectory(prefix="parada-") as pasta:
        for k in range(PONTOS_DA_IMAGEM):
            arquivo = Path(pasta) / f"{k}.gray"
            try:
                executar_ffmpeg(["-ss", f"{inicio + (fim - inicio) * (k + 0.5) / PONTOS_DA_IMAGEM:.3f}", "-i", str(video), "-frames:v", "1",
                                 "-vf", "scale=160:90", "-pix_fmt", "gray", "-f", "rawvideo", str(arquivo)])
                quadro = arquivo.read_bytes()
            except (ErroMidia, OSError):
                return False
            primeiro = primeiro or quadro
            if not quadro or max(abs(a - b) for a, b in zip(primeiro, quadro)) > MESMA_IMAGEM:
                return False
    return True


def silencios(video: Path, inicio: float, fim: float) -> list[tuple[float, float]]:
    """Intervalos de silêncio (em segundos do episódio) entre `inicio` e `fim`, medidos no áudio (silencedetect)."""
    log = saida_ffmpeg([
        "-ss", f"{inicio:.3f}", "-t", f"{max(0.0, fim - inicio):.3f}", "-i", str(video), "-vn",
        "-af", f"silencedetect=noise={LIMIAR_SILENCIO_DB:g}dB:d={SILENCIO_MINIMO:g}", "-f", "null", "-",
    ])
    intervalos: list[tuple[float, float]] = []
    aberto: float | None = None
    for linha in log.splitlines():
        achado = re.search(r"silence_start:\s*(-?[\d.]+)", linha)
        if achado:
            aberto = inicio + max(0.0, float(achado.group(1)))
            continue
        achado = re.search(r"silence_end:\s*(-?[\d.]+)", linha)
        if achado and aberto is not None:
            intervalos.append((aberto, inicio + float(achado.group(1))))
            aberto = None
    if aberto is not None:
        intervalos.append((aberto, fim))
    return intervalos


def versao_ffmpeg() -> str:
    return _rodar([binario("ffmpeg"), "-version"], None).stdout.split("\n")[0]


def duracao_audio(arquivo: Path) -> float:
    resultado = _rodar(
        [
            binario("ffprobe"), "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(arquivo),
        ],
        None,
    )
    if resultado.returncode != 0 or not resultado.stdout.strip():
        raise ErroMidia(f"Não consegui medir a duração de {arquivo}: {resultado.stderr[-400:]}")
    return float(resultado.stdout.strip())


def ler_faixas(video: Path) -> dict:
    """O que o ffprobe diz do arquivo: `streams` e `format`."""
    resultado = _rodar(
        [
            binario("ffprobe"), "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", str(video),
        ],
        None,
    )
    if resultado.returncode != 0:
        raise ErroMidia(f"Não consegui ler o vídeo {video}: {resultado.stderr[-400:]}")
    return json.loads(resultado.stdout)


def faixa_de_video(dados: dict) -> dict | None:
    """A faixa de vídeo de verdade. A capa de um mp3 também se apresenta como vídeo, de um quadro só."""
    videos = [s for s in dados["streams"] if s.get("codec_type") == "video"]
    return next((s for s in videos if not (s.get("disposition") or {}).get("attached_pic")), None)


def girado(faixa: dict) -> bool:
    """O celular grava deitado e anota "gire 90 graus". O ffmpeg gira sozinho; as medidas do arquivo, não."""
    giros = [d["rotation"] for d in faixa.get("side_data_list") or [] if "rotation" in d]
    return bool(giros) and round(float(giros[0])) % 180 != 0


def _duracao(video: Path, dados: dict) -> float:
    """Gravação feita no navegador sai sem a duração escrita: aí só lendo o arquivo até o fim."""
    for campo in (dados.get("format") or {}, *dados["streams"]):
        if campo.get("duration"):
            return float(campo["duration"])
    tempos = re.findall(r"time=(\d+):(\d+):([\d.]+)", saida_ffmpeg(["-i", str(video), "-c", "copy", "-f", "null", "-"]))
    if not tempos:
        raise ErroMidia(f"Não consegui medir a duração de {video}")
    horas, minutos, segundos = tempos[-1]
    return int(horas) * 3600 + int(minutos) * 60 + float(segundos)


def sondar(video: Path) -> Midia:
    dados = ler_faixas(video)
    faixa = faixa_de_video(dados)
    if faixa is None:
        raise ErroMidia(f"Arquivo sem faixa de vídeo: {video}")
    quadros, _, por = str(faixa.get("r_frame_rate") or "0/1").partition("/")
    largura, altura = int(faixa["width"]), int(faixa["height"])
    if girado(faixa):
        largura, altura = altura, largura
    return Midia(
        duracao=_duracao(video, dados),
        largura=largura,
        altura=altura,
        tem_audio=any(s["codec_type"] == "audio" for s in dados["streams"]),
        fps=round(float(quadros) / (float(por or 1) or 1.0), 3),
    )
