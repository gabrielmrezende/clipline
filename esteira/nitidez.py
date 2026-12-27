"""Olha os quadros de uma cena para o quadro cheio: a definição do rosto, se é desenho ou tela, e onde há conteúdo.

A definição é a largura das bordas mais fortes do rosto, em pixels: subida total da borda dividida pela maior inclinação.
Uma foto nítida tem bordas de 1 a 2 pixels; um vídeo ampliado ou muito comprimido, de 4 para cima. Multiplicada pela
ampliação do recorte, ela diz quantos pixels da tela cada contorno vai ocupar, que é o borrado que se vê no celular. A
conferência mede a mesma coisa no corte pronto.
"""

import tempfile
from pathlib import Path

from esteira.acompanhar import Amostra
from esteira.enquadrar import Cena, Rosto
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.quadro import Olhar

QUADROS_POR_CENA = 2
VOLTA_DO_ROSTO = 0.2  # quanto do entorno do rosto entra na medida (cabelo e contorno), em larguras de rosto
INCLINACAO_MINIMA = 4.0  # níveis de cinza por pixel; menos que isso é pele lisa ou ruído, não borda
ALCANCE_DA_BORDA = 12  # px de cada lado
CORES_DO_DESENHO = 0.6  # desenho e tela: as 4 cores mais comuns cobrem mais que isso da imagem...
TRACOS_DO_DESENHO = 0.02  # ...e há mais que isso de traços fortes (câmera em fundo escuro tem poucas cores e poucos traços)
TRACO_FORTE = 60  # diferença de cinza entre vizinhos
MARGEM_DA_AREA = 0.03
MOMENTOS_DA_AREA = (0.15, 0.5, 0.75, 0.95)  # fração da cena de desenho ou slide
AREA_MINIMA = 0.55  # o recorte do conteúdo não aproxima mais que isso: cartão pequeno no meio da tela ficaria enorme


def largura_das_bordas(cinza) -> float | None:
    """A mediana da largura das bordas verticais mais fortes de uma imagem em cinza (numpy), em pixels. None: não há
    bordas suficientes para dizer."""
    import numpy as np

    g = cinza.astype(np.float32)
    if min(g.shape) < 12:
        return None
    inclinacao = np.zeros_like(g)
    inclinacao[:, 1:-1] = (g[:, 2:] - g[:, :-2]) / 2
    forca = np.abs(inclinacao)
    linhas, colunas = np.nonzero((forca[:, 1:-1] >= forca[:, :-2]) & (forca[:, 1:-1] > forca[:, 2:]))
    colunas = colunas + 1
    valores = forca[linhas, colunas]
    quantas = int(min(300, max(40, g.size * 0.008)))
    fortes = np.argsort(-valores)[:quantas]
    fortes = fortes[valores[fortes] >= INCLINACAO_MINIMA]
    if len(fortes) < 30:
        return None
    larguras = []
    for y, x in zip(linhas[fortes], colunas[fortes]):
        linha = g[y] if inclinacao[y, x] > 0 else -g[y]
        a = b = x
        while a > 0 and x - a < ALCANCE_DA_BORDA and linha[a - 1] < linha[a]:
            a -= 1
        while b < len(linha) - 1 and b - x < ALCANCE_DA_BORDA and linha[b + 1] > linha[b]:
            b += 1
        larguras.append((linha[b] - linha[a]) / forca[y, x])
    return float(np.median(larguras))


def borda_do_rosto(cinza, rosto: Rosto) -> float | None:
    altura, largura = cinza.shape
    lado_x = rosto.largura * (0.5 + VOLTA_DO_ROSTO) * largura
    lado_y = rosto.altura * (0.5 + VOLTA_DO_ROSTO / 2) * altura
    cx, cy = rosto.x * largura, rosto.y * altura
    recorte = cinza[max(0, int(cy - lado_y)):int(cy + lado_y), max(0, int(cx - lado_x)):int(cx + lado_x)]
    return largura_das_bordas(recorte) if recorte.size else None


def cores_e_tracos(imagem) -> tuple[float, float]:
    """Quanto da imagem (PIL, em RGB) têm as 4 cores mais comuns, e quanto dela são traços fortes."""
    import numpy as np

    pequena = np.asarray(imagem.resize((640, 360)))
    tons = (pequena >> 4).astype(np.int32)
    contagem = np.sort(np.bincount((tons[..., 0] * 256 + tons[..., 1] * 16 + tons[..., 2]).ravel()))[::-1]
    cinza = np.asarray(imagem.resize((640, 360)).convert("L")).astype(np.int32)
    tracos = (np.abs(np.diff(cinza, axis=1)) > TRACO_FORTE).mean()
    return float(contagem[:4].sum() / tons[..., 0].size), float(tracos)


def e_grafica(medidas: list[tuple[float, float]]) -> bool:
    """Desenho, slide ou tela de computador: poucas cores e muitos traços fortes, na média dos quadros da cena (um
    desenho que está sendo feito começa quase sem traços)."""
    if not medidas:
        return False
    cores, tracos = (sum(v) / len(medidas) for v in zip(*medidas))
    return cores >= CORES_DO_DESENHO and tracos >= TRACOS_DO_DESENHO


def _limites_do_conteudo(cinza) -> tuple[float, float, float, float] | None:
    """x0, y0, x1, y1 (frações) de onde há traços; None: imagem lisa."""
    import numpy as np

    g = cinza.astype(np.int32)
    altura, largura = g.shape
    borda_x, borda_y = max(2, largura // 100), max(2, altura // 100)
    miolo = g[borda_y:altura - borda_y, borda_x:largura - borda_x]
    tracos = np.zeros(miolo.shape, dtype=bool)
    tracos[:, 1:] |= np.abs(np.diff(miolo, axis=1)) > TRACO_FORTE // 2
    tracos[1:, :] |= np.abs(np.diff(miolo, axis=0)) > TRACO_FORTE // 2
    colunas, linhas = np.nonzero(tracos.sum(axis=0) >= 2)[0], np.nonzero(tracos.sum(axis=1) >= 2)[0]
    if not len(colunas) or not len(linhas):
        return None
    return (float(colunas[0] + borda_x) / largura, float(linhas[0] + borda_y) / altura,
            float(colunas[-1] + borda_x) / largura, float(linhas[-1] + borda_y) / altura)


def _com_folga(menor: float, maior: float) -> tuple[float, float]:
    menor, maior = menor - MARGEM_DA_AREA, maior + MARGEM_DA_AREA
    falta = max(0.0, AREA_MINIMA - (maior - menor)) / 2
    menor, maior = menor - falta, maior + falta
    menor, maior = menor - max(0.0, maior - 1), maior - min(0.0, menor)
    return max(menor, 0.01), min(maior, 0.99)


def area_com_conteudo(cinzas: list) -> tuple[float, float, float, float] | None:
    """A parte do quadro com texto e figuras em qualquer uma das imagens (numpy, em cinza), sem as margens lisas."""
    limites = [achado for achado in map(_limites_do_conteudo, cinzas) if achado is not None]
    if not limites:
        return None
    x0, x1 = _com_folga(min(v[0] for v in limites), max(v[2] for v in limites))
    y0, y1 = _com_folga(min(v[1] for v in limites), max(v[3] for v in limites))
    return x0, y0, x1, y1


def _tempos(cena: Cena, rostos: list[Rosto], amostras: dict[str, list[Amostra]]) -> list[float]:
    """Onde olhar: instantes em que os rostos foram achados, espalhados pela cena; sem rosto, o miolo dela."""
    achados = sorted({a.tempo for r in rostos for a in amostras.get(r.pessoa, []) if cena.inicio <= a.tempo < cena.fim})
    if len(achados) <= QUADROS_POR_CENA:
        duracao = cena.fim - cena.inicio
        return achados or [cena.inicio + duracao * (k + 1) / (QUADROS_POR_CENA + 1) for k in range(QUADROS_POR_CENA)]
    return [achados[len(achados) * (2 * k + 1) // (2 * QUADROS_POR_CENA)] for k in range(QUADROS_POR_CENA)]


def _rosto_em(rosto: Rosto, tempo: float, amostras: dict[str, list[Amostra]]) -> Rosto:
    perto = min(amostras.get(rosto.pessoa, []), key=lambda a: abs(a.tempo - tempo), default=None)
    return rosto if perto is None else Rosto(rosto.pessoa, perto.x, perto.y, rosto.largura, rosto.altura)


def _abrir_quadros(video: Path, tempos: list[float]) -> list:
    """[(tempo, imagem em RGB)] no tamanho original, sem os que não abriram."""
    from PIL import Image

    abertas = []
    with tempfile.TemporaryDirectory(prefix="quadro-") as pasta:
        for i, tempo in enumerate(tempos):
            arquivo = Path(pasta) / f"{i}.png"
            try:
                executar_ffmpeg(["-ss", f"{tempo:.3f}", "-i", str(video), "-frames:v", "1", str(arquivo)])
                with Image.open(arquivo) as imagem:
                    abertas.append((tempo, imagem.convert("RGB")))
            except (ErroMidia, OSError):
                continue
    return abertas


def olhar_cena(video: Path, amostras: dict[str, list[Amostra]], cena: Cena, rostos: list[Rosto]) -> Olhar:
    """Abre QUADROS_POR_CENA quadros da cena no tamanho original. Sem conseguir abrir, devolve o que não atrapalha."""
    import numpy as np

    quadros = _abrir_quadros(video, _tempos(cena, rostos, amostras))
    grafica = e_grafica([cores_e_tracos(imagem) for _, imagem in quadros])
    if grafica or not rostos:
        # o desenho cresce e o slide ganha itens: a área é a de tudo o que aparece até o fim da cena
        duracao = cena.fim - cena.inicio
        quadros += _abrir_quadros(video, [cena.inicio + duracao * f for f in MOMENTOS_DA_AREA]) if grafica else []
        return Olhar(grafica, area_com_conteudo([np.asarray(imagem.convert("L")) for _, imagem in quadros]))
    bordas: dict[str, float] = {}
    for tempo, imagem in quadros:
        cinza = np.asarray(imagem.convert("L"))
        for rosto in rostos:
            medida = borda_do_rosto(cinza, _rosto_em(rosto, tempo, amostras))
            if medida is not None:  # o quadro mais nítido: o outro pode ter pego a pessoa em movimento
                bordas[rosto.pessoa] = min(medida, bordas.get(rosto.pessoa, medida))
    return Olhar(False, None, bordas)


QUADROS_POR_SEGUNDO = 5
MINIATURA = (64, 36)
TROCA_DE_CAMERA = 45.0  # diferença média (de 255) entre a imagem e a de 1 s depois; câmera parada dá 2 a 15
DISTANCIA_DOS_LIMITES = 0.6  # s


def achar_transicoes(diferencas: list[float], inicio: float) -> list[float]:
    """Os tempos em que a imagem vira outra em menos de 1 s. `diferencas[i]`: entre a miniatura i e a de 1 s depois.

    Uma fusão é um pico estreito: antes e depois dele a imagem fica parecida com ela mesma. Uma câmera andando também
    muda tudo, mas por muitos segundos, e não conta."""
    n, tempos, i = QUADROS_POR_SEGUNDO, [], 0
    while i < len(diferencas):
        if diferencas[i] < TROCA_DE_CAMERA:
            i += 1
            continue
        fim = i
        while fim < len(diferencas) and diferencas[fim] >= TROCA_DE_CAMERA:
            fim += 1
        pico = max(diferencas[i:fim])
        vizinhos = [diferencas[k] for k in (i - n // 2 - 1, fim + n // 2) if 0 <= k < len(diferencas)]
        if fim - i <= 2 * n and all(v < 0.6 * pico for v in vizinhos):
            altos = [k for k in range(i, fim) if diferencas[k] >= 0.9 * pico]
            tempos.append(inicio + (altos[0] + altos[-1]) / 2 / n + 0.5)
        i = fim
    return tempos


def transicoes(video: Path, inicio: float, fim: float) -> list[float]:
    """As trocas de câmera por fusão ou desfoque entre `inicio` e `fim`, que o detector de cortes secos não vê."""
    import numpy as np
    from PIL import Image

    with tempfile.TemporaryDirectory(prefix="trocas-") as pasta:
        folha = Path(pasta) / "%05d.png"
        executar_ffmpeg([
            "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video),
            "-vf", f"fps={QUADROS_POR_SEGUNDO},scale={MINIATURA[0]}:{MINIATURA[1]}", str(folha),
        ])
        quadros = []
        for arquivo in sorted(Path(pasta).glob("*.png")):
            with Image.open(arquivo) as imagem:
                quadros.append(np.asarray(imagem.convert("RGB")).astype(np.float32))
    n = QUADROS_POR_SEGUNDO
    return achar_transicoes([float(np.abs(b - a).mean()) for a, b in zip(quadros, quadros[n:])], inicio)


def com_transicoes(limites: list[float], trocas: list[float]) -> list[float]:
    """Os limites de cena mais as trocas que não estão coladas em nenhum deles."""
    novas = [t for t in trocas if all(abs(t - limite) >= DISTANCIA_DOS_LIMITES for limite in limites)]
    return sorted([*limites, *novas])
