"""Os quadros de cada arquivo, prontos para compor: no tempo da timeline, girados, em cor comum (BT.709, SDR) e já
no tamanho que a tela pede. O ffmpeg lê; aqui só chegam os pontos da imagem."""

import subprocess
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from esteira.estudio import cor
from esteira.midia import ErroMidia, binario, faixa_de_video, girado, ler_faixas, quadro_parado, saida_ffmpeg

IMAGENS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
_HDR = {"smpte2084", "arib-std-b67"}
LADO_MAXIMO_DA_FOTO = 6000


@dataclass(frozen=True)
class Medidas:
    largura: int
    altura: int
    duracao: float = 0.0  # 0: imagem parada
    fps: float = 0.0
    tem_som: bool = False
    hdr: bool = False
    matriz: str = "bt709"

    @property
    def parada(self) -> bool:
        return self.duracao == 0


def e_imagem(arquivo: Path) -> bool:
    return Path(arquivo).suffix.lower() in IMAGENS


@lru_cache(maxsize=256)
def _medir(arquivo: str, _marca: tuple[int, int]) -> Medidas:
    if e_imagem(Path(arquivo)):
        from PIL import Image, ImageOps

        try:
            with Image.open(arquivo) as imagem:
                largura, altura = ImageOps.exif_transpose(imagem).size
        except (OSError, ValueError, Image.DecompressionBombError) as erro:
            raise ErroMidia(f"Não consegui abrir a imagem {Path(arquivo).name}: {erro}") from None
        return Medidas(largura, altura)
    dados = ler_faixas(Path(arquivo))
    faixa = faixa_de_video(dados)
    tem_som = any(s.get("codec_type") == "audio" for s in dados["streams"])
    from esteira.midia import _duracao

    duracao = _duracao(Path(arquivo), dados)
    if faixa is None:
        return Medidas(0, 0, duracao, 0.0, tem_som)
    largura, altura = int(faixa["width"]), int(faixa["height"])
    proporcao = str(faixa.get("sample_aspect_ratio") or "1:1").split(":")
    if len(proporcao) == 2 and all(p.isdigit() and int(p) for p in proporcao):  # ponto que não é quadrado (vídeo antigo)
        largura = round(largura * int(proporcao[0]) / int(proporcao[1]))
    if girado(faixa):
        largura, altura = altura, largura
    numerador, _, denominador = str(faixa.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(numerador) / (float(denominador or 1) or 1.0)
    matriz = str(faixa.get("color_space") or "")
    if matriz not in ("bt709", "smpte170m", "bt470bg", "bt2020nc"):
        matriz = "bt709" if min(largura, altura) >= 720 else "smpte170m"
    return Medidas(largura, altura, duracao, fps, tem_som, str(faixa.get("color_transfer")) in _HDR, matriz)


def medir(arquivo: Path) -> Medidas:
    dados = Path(arquivo).stat()
    return _medir(str(arquivo), (dados.st_mtime_ns, dados.st_size))


@lru_cache(maxsize=1)
def _tem_zscale() -> bool:
    try:
        return " zscale " in subprocess.run(
            [binario("ffmpeg"), "-hide_banner", "-filters"], capture_output=True, text=True, errors="replace").stdout
    except OSError:
        return False


def _filtro_de_cor(medidas: Medidas) -> str:
    """HDR vira a cor comum de tela; sem isso, o vídeo do celular novo sai lavado."""
    if medidas.hdr and _tem_zscale():
        return ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
    return ""


_NOME_DA_MATRIZ = {"smpte170m": "bt601", "bt470bg": "bt601", "bt2020nc": "bt2020", "bt709": "bt709"}


def ler_video(
    arquivo: Path, entrada_us: int, quadros: int, fps: int, tamanho: tuple[int, int], velocidade: float = 1.0,
    tratamento: str = "", forca: float = 1.0, pasta_de_cor: Path | None = None, repetir: bool = False,
) -> Iterator[np.ndarray]:
    """`quadros` imagens (altura, largura, 3) em BGR, a partir de `entrada_us`. Depois do fim, o último quadro fica."""
    medidas = medir(arquivo)
    if not medidas.largura:
        raise ErroMidia(f"{Path(arquivo).name} não tem imagem")
    largura, altura = tamanho
    inicio = entrada_us / 1_000_000
    if repetir and medidas.duracao:
        inicio %= medidas.duracao
    fim = min(medidas.duracao, inicio + quadros / fps * velocidade)
    parado = None if repetir else quadro_parado(arquivo, inicio, max(fim, inicio + 0.1))
    busca = inicio if parado is None else max(0.0, parado - 0.05)
    filtros = (
        f"setpts=(PTS-{inicio - busca:.6f}/TB)/{velocidade:g},fps={fps}:start_time=0,tpad=stop_mode=clone:stop=-1,"
        f"{_filtro_de_cor(medidas)}"
        f"scale={largura}:{altura}:flags=bicubic+accurate_rnd:"
        f"in_color_matrix={'bt709' if medidas.hdr else _NOME_DA_MATRIZ[medidas.matriz]}:out_range=pc,setsar=1,format=gbrp"
    )
    if tratamento and forca > 0 and pasta_de_cor is not None:
        filtros += f",lut3d=file={cor.arquivo_da_tabela(tratamento, forca, pasta_de_cor)}"
    comando = [
        binario("ffmpeg"), "-hide_banner", "-loglevel", "error", *(["-stream_loop", "-1"] if repetir else []),
        "-ss", f"{busca:.6f}", "-i", str(Path(arquivo).resolve()), "-map", "0:V:0", "-vf", filtros + ",format=bgr24",
        "-frames:v", str(quadros), "-f", "rawvideo", "-",
    ]
    processo = subprocess.Popen(
        comando, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=pasta_de_cor if tratamento else None,
        bufsize=largura * altura * 3)
    total = largura * altura * 3
    lidos = 0
    try:
        while lidos < quadros:
            dados = processo.stdout.read(total)
            if len(dados) < total:
                break
            lidos += 1
            yield np.frombuffer(dados, np.uint8).reshape(altura, largura, 3)
        if lidos < quadros:
            erro = processo.stderr.read().decode("utf-8", "replace")[-400:]
            raise ErroMidia(f"{Path(arquivo).name} acabou antes da hora (quadro {lidos} de {quadros}): {erro}")
    finally:
        processo.stdout.close()
        processo.stderr.close()
        if processo.poll() is None:
            processo.kill()
        processo.wait()


@lru_cache(maxsize=8)
def _lido(arquivo: str, _marca: tuple[int, int], entrada_us: int, fps: int, tamanho: tuple[int, int], repetir: bool) -> np.ndarray:
    with closing(ler_video(Path(arquivo), entrada_us, 1, fps, tamanho, repetir=repetir)) as fluxo:
        return next(fluxo)


@lru_cache(maxsize=8)
def _com_cor(tratamento: str, forca: float, *onde) -> np.ndarray:
    rgb = _lido(*onde)[..., ::-1].astype(np.float32) / 255
    return np.ascontiguousarray((cor.tratar(rgb, tratamento, forca)[..., ::-1] * 255 + 0.5).astype(np.uint8))


def um_quadro(
    arquivo: Path, entrada_us: int, fps: int, tamanho: tuple[int, int], tratamento: str = "", forca: float = 1.0, repetir: bool = False,
) -> np.ndarray:
    """Um quadro solto, em BGR. A leitura e a cor ficam guardadas, cada uma por si: mudar um texto ou o lugar não abre o
    vídeo de novo, e trocar a cor só refaz a cor."""
    dados = Path(arquivo).stat()
    onde = (str(arquivo), (dados.st_mtime_ns, dados.st_size), entrada_us, fps, tamanho, repetir)
    return _com_cor(tratamento, forca, *onde) if tratamento and forca > 0 else _lido(*onde)


def ler_imagem(arquivo: Path, maior_lado: int, tratamento: str = "", forca: float = 1.0) -> np.ndarray:
    """A foto na posição certa, em BGR ou, quando tem transparência, BGRA. Menor que a original só se sobrar definição."""
    from PIL import Image, ImageOps

    try:
        with Image.open(arquivo) as bruta:
            imagem = ImageOps.exif_transpose(bruta)
            transparente = imagem.mode in ("RGBA", "LA", "PA") or "transparency" in imagem.info
            imagem = imagem.convert("RGBA" if transparente else "RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as erro:
        raise ErroMidia(f"Não consegui abrir a imagem {Path(arquivo).name}: {erro}") from None
    limite = min(maior_lado, LADO_MAXIMO_DA_FOTO)
    if max(imagem.size) > limite:
        razao = limite / max(imagem.size)
        imagem = imagem.resize((max(1, round(imagem.width * razao)), max(1, round(imagem.height * razao))), Image.LANCZOS)
    pontos = np.asarray(imagem)
    cores = pontos[..., :3]
    if tratamento and forca > 0:
        cores = np.round(cor.tratar(cores.astype(np.float32) / 255, tratamento, forca) * 255).astype(np.uint8)
    if pontos.shape[2] == 4:
        return np.dstack([cores[..., ::-1], pontos[..., 3]])
    return np.ascontiguousarray(cores[..., ::-1])


def duracao_do_som(arquivo: Path) -> float:
    return medir(arquivo).duracao


__all__ = ["Medidas", "duracao_do_som", "e_imagem", "ler_imagem", "ler_video", "medir", "saida_ffmpeg", "um_quadro"]
