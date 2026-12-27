"""Detecção e reconhecimento de rostos: onde cada pessoa está em cada cena e
quem é quem entre cenas diferentes (YuNet detecta, SFace reconhece)."""

import math
import tempfile
from dataclasses import dataclass
from pathlib import Path

from esteira.caminhos import AUTOMACAO
from esteira.enquadrar import Cena, Rosto
from esteira.midia import executar_ffmpeg

PASSO = 0.5
SCORE_MINIMO = 0.8
ALTURA_MINIMA = 0.06  # fração da altura do quadro
LIMIAR_MESMA_PESSOA = 0.363  # cosseno SFace
PRESENCA_MINIMA = 0.5
LARGURA_QUADRO = 640
LARGURA_FINA = 1280  # nos planos abertos, um rosto de 90 pixels dá uma assinatura melhor que um de 45
MODELOS = AUTOMACAO / "modelos"
MODELO_DETECTOR = "face_detection_yunet_2023mar.onnx"
MODELO_RECONHECEDOR = "face_recognition_sface_2021dec.onnx"


@dataclass
class Deteccao:
    tempo: float
    x: float  # centro da caixa, de 0 a 1
    y: float
    largura: float
    altura: float
    assinatura: list[float]


def _detector_opencv(reconhecer: bool = True, de_perto: bool = False):
    """`reconhecer=False`: só acha os rostos, sem dizer de quem são (assinatura vazia). Bem mais rápido.
    `de_perto`: num quadro sem rosto, procura de novo na metade do tamanho. O modelo perde o rosto que enche a tela."""
    import cv2

    import numpy as np

    # Por buffer: o OpenCV no Windows não abre caminho com acento ("Conversa às Terças").
    def carregar(nome):
        return np.fromfile(str(MODELOS / nome), dtype=np.uint8)

    vazio = np.empty(0, dtype=np.uint8)
    yunet = cv2.FaceDetectorYN.create(
        "onnx", carregar(MODELO_DETECTOR), vazio, (320, 320), SCORE_MINIMO)
    sface = cv2.FaceRecognizerSF.create("onnx", carregar(MODELO_RECONHECEDOR), vazio) if reconhecer else None

    def detector(quadro):  # quadro RGB (numpy)
        bgr = cv2.cvtColor(quadro, cv2.COLOR_RGB2BGR)
        altura, largura = bgr.shape[:2]
        yunet.setInputSize((largura, altura))
        _, rostos = yunet.detect(bgr)
        if rostos is None and de_perto:
            yunet.setInputSize((largura // 2, altura // 2))
            _, rostos = yunet.detect(cv2.resize(bgr, (largura // 2, altura // 2), interpolation=cv2.INTER_AREA))
            rostos = None if rostos is None else np.hstack([rostos[:, :14] * 2, rostos[:, 14:]])
        saida = []
        for rosto in [] if rostos is None else rostos:
            assinatura = sface.feature(sface.alignCrop(bgr, rosto)).flatten().tolist() if sface else []
            x, y, w, h = (float(v) for v in rosto[:4])
            saida.append(((x, y, w, h), float(rosto[-1]), assinatura))
        return saida

    return detector


def detectar(
    video: Path, inicio: float, fim: float, detector=None, fina: bool = False, no_instante: bool = False,
) -> list[Deteccao]:
    """Um quadro a cada PASSO entre inicio e fim. `detector(quadro)` recebe o quadro
    RGB (numpy) e devolve [((x, y, w, h) em pixels, score, assinatura)].

    `fina`: olha em LARGURA_FINA e no instante exato. `no_instante`: só o instante exato. Sem elas (o jeito de sempre), o
    `fps` do ffmpeg entrega o quadro de até 0,25 s depois, e a última amostra de uma cena pode já ser da câmera seguinte."""
    import numpy as np
    from PIL import Image

    if detector is None:
        detector = _detector_opencv()
    brutas = []
    largura = altura = 1
    with tempfile.TemporaryDirectory(prefix="rostos-") as pasta:
        pasta = Path(pasta)
        executar_ffmpeg([
            "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video),
            "-vf", f"fps={1 / PASSO}{':round=up' if fina or no_instante else ''},scale={LARGURA_FINA if fina else LARGURA_QUADRO}:-2",
            "-q:v", "3",
            str(pasta / "q%05d.jpg"),
        ])
        for i, arquivo in enumerate(sorted(pasta.glob("q*.jpg"))):
            with Image.open(arquivo) as imagem:
                quadro = np.asarray(imagem.convert("RGB"))
            altura, largura = quadro.shape[:2]
            for caixa, score, assinatura in detector(quadro):
                brutas.append((inicio + i * PASSO, caixa, score, assinatura))
    return filtrar(brutas, largura, altura)


def filtrar(deteccoes_brutas, largura: int, altura: int) -> list[Deteccao]:
    resultado = []
    for tempo, (x, y, w, h), score, assinatura in deteccoes_brutas:
        if score < SCORE_MINIMO or h / altura < ALTURA_MINIMA:
            continue
        resultado.append(Deteccao(
            tempo, (x + w / 2) / largura, (y + h / 2) / altura,
            w / largura, h / altura, list(assinatura),
        ))
    return resultado


def _normalizar(v: list[float]) -> list[float]:
    norma = math.sqrt(sum(a * a for a in v))
    return [a / norma for a in v] if norma else [float(a) for a in v]


def _cosseno(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(_normalizar(a), _normalizar(b)))


def agrupar(
    deteccoes: list[Deteccao], conhecidas: dict[str, list[float]]
) -> tuple[list[str], dict[str, list[float]]]:
    """Devolve (pessoa de cada detecção, assinaturas atualizadas). A assinatura da
    pessoa é a média das assinaturas normalizadas (a conhecida entra com peso 1)."""
    somas = {nome: ([float(a) for a in _normalizar(sig)], 1) for nome, sig in conhecidas.items()}
    atualizadas = {nome: list(sig) for nome, sig in conhecidas.items()}
    pessoas = []
    for det in deteccoes:
        escolhida, melhor = None, LIMIAR_MESMA_PESSOA
        for nome, sig in atualizadas.items():
            c = _cosseno(det.assinatura, sig)
            if c >= melhor:
                escolhida, melhor = nome, c
        if escolhida is None:
            n = 1
            while f"P{n}" in atualizadas:
                n += 1
            escolhida = f"P{n}"
            somas[escolhida] = ([0.0] * len(det.assinatura), 0)
        soma, quantidade = somas[escolhida]
        soma = [s + a for s, a in zip(soma, _normalizar(det.assinatura))]
        quantidade += 1
        somas[escolhida] = (soma, quantidade)
        atualizadas[escolhida] = [s / quantidade for s in soma]
        pessoas.append(escolhida)
    return pessoas, atualizadas


# --- trilhas: o mesmo rosto seguido dentro de uma cena ----------------------------------------------------------------

SALTO_DA_TRILHA = 0.8  # alturas de rosto que alguém anda entre duas amostras
LACUNA_DA_TRILHA = 1.5  # s sem ser visto
MESMO_LUGAR = 0.02
CORTES_COLADOS = 2


def trilhas(deteccoes: list[Deteccao], limites: list[float]) -> list[list[int]]:
    """Os índices de `deteccoes` de cada rosto seguido pela posição, sem passar de uma cena para outra."""
    prontas: list[list[int]] = []
    for inicio, fim in zip(limites, limites[1:]):
        abertas: list[list[int]] = []
        dentro = [i for i, d in enumerate(deteccoes) if inicio <= d.tempo < fim]
        for tempo in sorted({deteccoes[i].tempo for i in dentro}):
            agora = [i for i in dentro if deteccoes[i].tempo == tempo]
            pares = []
            for i in agora:
                for n, trilha in enumerate(abertas):
                    antes, novo = deteccoes[trilha[-1]], deteccoes[i]
                    # x e y são frações de lados diferentes do quadro: 16/9 põe os dois na medida da altura
                    distancia = math.hypot((antes.x - novo.x) * 16 / 9, antes.y - novo.y) / max(antes.altura, novo.altura)
                    tamanhos = max(antes.altura, novo.altura) / min(antes.altura, novo.altura)
                    if tempo - antes.tempo <= LACUNA_DA_TRILHA and distancia <= SALTO_DA_TRILHA and tamanhos <= 1.6:
                        pares.append((distancia, i, n))
            usados: set[int] = set()
            continuadas: set[int] = set()
            for _, i, n in sorted(pares):
                if i not in usados and n not in continuadas:
                    abertas[n].append(i)
                    usados.add(i)
                    continuadas.add(n)
            abertas += [[i] for i in agora if i not in usados]
        prontas += abertas
    return prontas


def agrupar_trilhas(
    deteccoes: list[Deteccao], caminhos: list[list[int]], conhecidas: dict[str, list[float]]
) -> tuple[list[str], dict[str, list[float]]]:
    """Como `agrupar`, mas decide uma vez por trilha, com a média das assinaturas dela, e começa pelos rostos maiores.

    Um quadro ruim não cria mais uma pessoa nova, e duas trilhas que aparecem juntas nunca são a mesma pessoa. Juntas num
    quadro só não conta: na troca de câmera, uma imagem misturada mostra a mesma pessoa nos dois lugares."""
    medias = []
    for caminho in caminhos:
        somas = [sum(v) for v in zip(*(_normalizar(deteccoes[i].assinatura) for i in caminho))]
        medias.append(_normalizar(somas))
    ordem = sorted(range(len(caminhos)), key=lambda n: -len(caminhos[n]) * max(deteccoes[i].altura for i in caminhos[n]))
    grupos: dict[str, list[float]] = {nome: _normalizar(assinatura) for nome, assinatura in conhecidas.items()}
    tempos: dict[str, set[float]] = {}
    pessoas = [""] * len(deteccoes)
    for n in ordem:
        quando = {deteccoes[i].tempo for i in caminhos[n]}
        juntas = min(2, len(quando))
        livres = [
            (_cosseno(medias[n], a), nome) for nome, a in grupos.items() if len(quando & tempos.get(nome, set())) < juntas
        ]
        melhor, nome = max(livres, default=(0.0, ""))
        if melhor < LIMIAR_MESMA_PESSOA:
            numero = 1
            while f"P{numero}" in grupos:
                numero += 1
            nome = f"P{numero}"
            grupos[nome] = [0.0] * len(medias[n])
        grupos[nome] = [a + b * len(caminhos[n]) for a, b in zip(grupos[nome], medias[n])]
        tempos.setdefault(nome, set()).update(quando)
        for i in caminhos[n]:
            pessoas[i] = nome
    return pessoas, {nome: _normalizar(soma) for nome, soma in grupos.items()}


def colados_na_tela(deteccoes: list[Deteccao], caminhos: list[list[int]], limites: list[float]) -> set[int]:
    """As trilhas de quem foi posto por cima do vídeo (o intérprete de Libras, uma câmera no canto): em pelo menos
    dois cortes de câmera, fica no mesmo lugar e do mesmo tamanho enquanto outro rosto muda. Não contam como cena.
    Só se comparam as duas cenas vizinhas do corte: numa chamada em que as janelas encolhem, crescem por um instante e
    encolhem de novo, ninguém está colado."""
    def pontas(corte: float, vizinho: float, depois: bool) -> list[tuple[int, Deteccao]]:
        lista = []
        for n, caminho in enumerate(caminhos):
            d = deteccoes[caminho[0] if depois else caminho[-1]]
            na_cena = corte <= d.tempo < vizinho if depois else vizinho <= d.tempo <= corte
            if na_cena and abs(d.tempo - corte) <= 2 * PASSO:
                lista.append((n, d))
        return lista

    def igual(a: Deteccao, b: Deteccao) -> bool:
        return abs(a.x - b.x) <= MESMO_LUGAR and abs(a.y - b.y) <= MESMO_LUGAR and abs(a.altura - b.altura) <= MESMO_LUGAR

    ligadas: list[set[int]] = []
    vezes: dict[int, int] = {}
    for anterior, corte, seguinte in zip(limites, limites[1:], limites[2:]):
        antes, depois = pontas(corte, anterior, False), pontas(corte, seguinte, True)
        ficaram = [(n, m) for n, a in antes for m, b in depois if igual(a, b)]
        mudou = len(ficaram) < max(len(antes), len(depois))
        for n, m in ficaram if mudou else ():
            grupo = next((g for g in ligadas if n in g), None)
            if grupo is None:
                grupo = {n}
                ligadas.append(grupo)
            grupo.add(m)
            vezes[ligadas.index(grupo)] = vezes.get(ligadas.index(grupo), 0) + 1
    fixas = [deteccoes[caminhos[n][0]] for i, g in enumerate(ligadas) if vezes.get(i, 0) >= CORTES_COLADOS for n in g]
    return {n for n, c in enumerate(caminhos) if any(igual(deteccoes[c[0]], f) for f in fixas)}


def cenas_com_rostos(deteccoes: list[Deteccao], pessoas: list[str], limites: list[float]) -> list[Cena]:
    """Por cena (entre limites consecutivos), um Rosto médio por pessoa que aparece
    em pelo menos metade das amostras (uma a cada PASSO) da cena."""
    cenas = []
    for inicio, fim in zip(limites, limites[1:]):
        dentro = [(d, p) for d, p in zip(deteccoes, pessoas) if inicio <= d.tempo < fim]
        amostras = max(1, round((fim - inicio) / PASSO))
        rostos = []
        for pessoa in dict.fromkeys(p for _, p in dentro):
            dets = [d for d, p in dentro if p == pessoa]
            if len({d.tempo for d in dets}) < PRESENCA_MINIMA * amostras:
                continue
            n = len(dets)
            rostos.append(Rosto(
                pessoa, sum(d.x for d in dets) / n, sum(d.y for d in dets) / n,
                sum(d.largura for d in dets) / n, sum(d.altura for d in dets) / n,
            ))
        cenas.append(Cena(inicio, fim, rostos))
    return cenas
