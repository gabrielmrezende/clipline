"""O gancho escrito na tela nos primeiros segundos: onde o cartão fica e como ele entra e sai.

O desenho do cartão é do cartao.py. O lugar preferido é logo abaixo das abas dos aplicativos. Os rostos são procurados
nos quadros já enquadrados (os mesmos filtros do render), e o cartão nunca fica por cima de um deles, nem do logotipo ou
da tarja que já vem na imagem (texto_na_imagem.py): num rosto muito próximo, ele desce para o peito, acima da legenda; se
nem ali couber, o corte sai sem cartão e com um aviso.
"""

import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from esteira import cartao
from esteira.aparencia import Visual
from esteira.midia import ErroMidia, executar_ffmpeg

LARGURA, ALTURA = 1080, 1920
DURACAO = 2.8
ENTRADA, SAIDA = 0.24, 0.14  # entra desacelerando; sai mais depressa
DESCE, SOBE = 46, 34  # pixels que o cartão anda na entrada e na saída
TOPO, BASE = 230, 450  # onde ele cabe sem as abas em cima e sem descer sobre o vídeo
LARGURA_NO_ALTO = 900
LARGURA_EMBAIXO = 696  # ao lado da coluna de botões, como a legenda
FOLGA_DO_ROSTO = 24
FOLGA_DO_TEXTO = 16  # px a mais, até um logotipo ou uma tarja que já vem na imagem
INSTANTES = (0.2, 1.4, 2.6)
SEM_LUGAR = "gancho sem cartão na tela: o rosto ou o texto da imagem ocupa o lugar dele"

Caixa = tuple[float, float, float, float]


@dataclass(frozen=True)
class Cartao:
    arquivo: Path
    x: int
    y: int
    duracao: float


def _livre(caixa: Caixa, rostos: Sequence[Caixa]) -> bool:
    x0, y0, x1, y1 = caixa
    f = FOLGA_DO_ROSTO
    return all(x1 + f <= a or x0 - f >= c or y1 + f <= b or y0 - f >= d for a, b, c, d in rostos)


def lugar(largura: int, altura: int, rostos: Sequence[Caixa], topo_da_legenda: int | None = None) -> int | None:
    """O y do cartão, entre TOPO e BASE ou, com `topo_da_legenda`, mais abaixo, até a legenda. None: não há lugar."""
    x0, x1 = (LARGURA - largura) / 2, (LARGURA + largura) / 2
    if topo_da_legenda is None:
        meio = (TOPO + BASE - altura) // 2
        opcoes = sorted(range(TOPO, max(TOPO, BASE - altura) + 1, 10), key=lambda y: abs(y - meio))
    else:
        opcoes = range(topo_da_legenda - altura - 40, BASE, -20)
    return next((y for y in opcoes if _livre((x0, y, x1, y + altura), rostos)), None)


def preparar(
    texto: str, visual: Visual, idioma: str, rostos: Sequence[Caixa], dividida: bool, duracao: float, destino: Path
) -> Cartao | None:
    """Desenha o cartão em `destino`, no primeiro lugar livre. None: o rosto não deixa espaço."""
    duracao = min(DURACAO, duracao)
    for largura, limite in ((LARGURA_NO_ALTO, None), (LARGURA_EMBAIXO, None if dividida else visual.altura)):
        imagem = cartao.desenhar_gancho(texto, visual.cartao, visual.cor, largura, idioma)
        folga = cartao.FOLGA_DA_SOMBRA
        w, h = imagem.width - 2 * folga, imagem.height - 2 * folga
        y = lugar(w, h, rostos, limite)
        if y is not None:
            imagem.save(destino)
            return Cartao(destino, (LARGURA - imagem.width) // 2, y - folga, duracao)
    return None


def filtros(entrada: int, video: str, saida: str, c: Cartao) -> list[str]:
    """O cartão por cima de `video`: escorrega para o lugar desacelerando, espera e sai mais depressa."""
    sai = c.duracao - SAIDA
    y = (f"{c.y}-{DESCE}*pow(1-min(t/{ENTRADA},1),3)-{SOBE}*pow(max((t-{sai:.3f})/{SAIDA},0),2)")
    return [
        f"[{entrada}:v]format=rgba,fade=t=in:st=0:d={ENTRADA / 2:.3f}:alpha=1,"
        f"fade=t=out:st={sai:.3f}:d={SAIDA}:alpha=1[cartao]",
        f"[{video}][cartao]overlay=x={c.x}:y='{y}':eof_action=pass:enable='lt(t,{c.duracao:.3f})'[{saida}]",
    ]


def rostos_nos_quadros(quadros: Sequence[Path], detector=None) -> list[Caixa] | None:
    """As caixas dos rostos (em 1080x1920) de todos os quadros juntos. None: sem o modelo de rosto não dá para saber."""
    from esteira.rostos import MODELO_DETECTOR, MODELOS, _detector_opencv

    if detector is None:
        if not (MODELOS / MODELO_DETECTOR).is_file():
            return None
        try:
            detector = _detector_opencv(reconhecer=False)
        except Exception:  # noqa: BLE001 - sem o OpenCV ou com o modelo estragado, vale o que se sabe do quadro
            return None
    import numpy as np

    caixas = []
    for quadro in quadros:
        with Image.open(quadro) as aberto:
            imagem = aberto.convert("RGB")
        escala = LARGURA / imagem.width
        for (x, y, w, h), *_ in detector(np.asarray(imagem)):
            caixas.append((x * escala, y * escala, (x + w) * escala, (y + h) * escala))
    return caixas


def rostos_do_comeco(grafo: Sequence[str], entrada: Sequence[str], duracao: float, ler: Callable = rostos_nos_quadros):
    """Os rostos nos primeiros segundos do corte. `grafo`: os filtros que terminam em [vprin]; `entrada`: os
    argumentos do ffmpeg que abrem o episódio."""
    with tempfile.TemporaryDirectory(prefix="gancho-") as pasta:
        quadros = []
        for k, t in enumerate(t for t in INSTANTES if t < duracao):
            quadro = Path(pasta) / f"{k}.png"
            filtro = ";".join([*grafo, f"[vprin]trim=start={t},scale=540:-2[quadro];[aprin]anullsink"])
            try:
                executar_ffmpeg(["-y", *entrada, "-filter_complex", filtro, "-map", "[quadro]", "-frames:v", "1", str(quadro)])
            except ErroMidia:
                continue
            if quadro.is_file():
                quadros.append(quadro)
        return ler(quadros)
