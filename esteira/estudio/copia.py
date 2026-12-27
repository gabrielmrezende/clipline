"""A cópia do vídeo final que cabe num limite de tamanho (WhatsApp, Discord, e-mail). O vídeo inteiro continua como está."""

import os
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from esteira.midia import ErroMidia, binario

SOM = 96  # kbps
MENOR_IMAGEM = 120  # kbps: abaixo disso não dá para ver nada
FOLGA = 0.96  # do limite: o arquivo tem mais do que imagem e som
LADOS = ((2200, 0), (900, 720), (0, 540))  # (a partir de quantos kbps, menor lado da imagem); 0 é o tamanho original


def menor_lado(kbps: float) -> int:
    return next(lado for minimo, lado in LADOS if kbps >= minimo)


def fazer(video: Path, destino: Path, mb: float, segundos: float, menor: int, parar: Callable[[], bool] = lambda: False) -> Path:
    """`video` em até `mb` megabytes, gravado em `destino`. `menor`: o menor lado do vídeo, em pontos."""
    if video.stat().st_size <= mb * 1_000_000:
        raise ErroMidia(f"o vídeo já tem {video.stat().st_size / 1e6:.1f} MB: a cópia não é necessária")
    kbps = mb * 8000 * FOLGA / segundos - SOM
    if kbps < MENOR_IMAGEM:
        cabem = mb * 8000 * FOLGA / (MENOR_IMAGEM + SOM)
        raise ErroMidia(f"em {mb:g} MB cabem uns {cabem:.0f} s com imagem que dá para ver, e este vídeo tem {segundos:.0f} s")
    lado = menor_lado(kbps)
    escala = ["-vf", f"scale='if(gt(iw,ih),-2,{lado})':'if(gt(iw,ih),{lado},-2)':flags=lanczos"] if lado and lado < menor else []
    solto = destino.with_name(f"{destino.stem}-{os.getpid()}.tmp.mp4")
    with tempfile.TemporaryDirectory(prefix="clipline-copia-", ignore_cleanup_errors=True) as pasta:
        comum = [binario("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(video.resolve()), *escala, "-c:v", "libx264", "-preset", "medium",
                 "-b:v", f"{kbps:.0f}k", "-maxrate", f"{kbps * 1.5:.0f}k", "-bufsize", f"{kbps * 2:.0f}k", "-pix_fmt", "yuv420p",
                 "-passlogfile", "passada"]
        try:
            for resto in (["-pass", "1", "-an", "-f", "null", os.devnull],
                          ["-pass", "2", "-c:a", "aac", "-b:a", f"{SOM}k", "-movflags", "+faststart", str(solto.resolve())]):
                if parar():
                    raise ErroMidia("a cópia parou antes de terminar")
                feito = subprocess.run([*comum, *resto], cwd=pasta, capture_output=True, check=False)
                if feito.returncode:
                    raise ErroMidia(f"não consegui fazer a cópia menor: {feito.stderr.decode('utf-8', 'replace')[-300:]}")
            if solto.stat().st_size > mb * 1_000_000:
                raise ErroMidia(f"a cópia ficou com {solto.stat().st_size / 1e6:.1f} MB, acima do limite de {mb:g} MB")
            solto.replace(destino)
        finally:
            solto.unlink(missing_ok=True)
    return destino
