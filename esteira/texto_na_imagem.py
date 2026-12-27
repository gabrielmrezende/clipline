"""O texto que já vem escrito na imagem do episódio: legenda queimada, tarja de nome, logotipo, slide.

Um modelo pequeno (DB do PP-OCRv3, pelo OpenCV) diz onde há letras em um quadro por segundo; ele não lê o que está
escrito. `areas` junta os quadros e diz o que é cada coisa, e `areas_em` responde o que há num instante: são funções
puras, em frações do quadro do episódio, para qualquer parte da esteira usar. `na_tela_do_corte` leva as áreas para a
tela do corte, com o enquadramento de cada plano.

As medidas ficam em `trabalho/texto-na-imagem.json`. Sem o modelo, nada muda: `ler` devolve None.
"""

import json
import tempfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

from esteira.caminhos import gravar_atomico
from esteira.midia import ErroMidia, executar_ffmpeg

MODELO, BYTES = "text_detection_en_ppocrv3_2023may.onnx", 2_423_490  # vem com o `preparar`
ARQUIVO = "texto-na-imagem.json"
DO_ENQUADRAMENTO = "texto-no-enquadramento.json"  # o mesmo, no trecho aprovado: o da montagem já perdeu as pausas das pontas
VERSAO = 1  # do arquivo guardado
LADO = 960  # pixels do maior lado: com 640 ele perde as letras miúdas de uma tarja
CERTEZA = 0.7  # da região inteira; com 0,5 acha a mesma coisa e um terço a mais de falsos
MEDIA_DO_MODELO = (122.67891434, 116.66876762, 104.00698793)
PASSO = 1.0  # s entre os quadros olhados
QUADRO_IGUAL = 1.2  # tons de cinza de diferença média: o mesmo quadro parado não é olhado de novo

LEGENDA, TARJA, MARCA = "legenda", "tarja", "marca"
MESMA = 0.6  # sobreposição de duas caixas que são a mesma coisa em quadros vizinhos
SUMICO = 3  # passos que uma caixa pode falhar e continuar sendo a mesma
PARADA = 0.01  # quanto a borda de um texto colado na imagem balança; um chapéu estampado balança mais
VEZES = 3  # quadros em que a coisa aparece; menos que isso é engano ou passagem
PRESENCA = 0.6  # dos quadros entre a primeira vez e a última
SEMPRE = 0.8  # do trecho: logotipo, e não tarja
MESMA_LINHA = 0.02  # da altura do quadro: linhas de legenda na mesma altura
ALINHADA = 0.015  # da largura: o centro (ou a margem) de uma legenda não anda
LARGURAS = 0.05  # da largura: quanto o comprimento das frases varia, no mínimo
VIZINHA = 2.0  # alturas de letra entre as linhas de uma frase
FRASES = 4  # frases diferentes no mesmo lugar para ser legenda
TARJA_FICA = 4.0  # s; menos que isso não é o nome de quem fala
PASSAGEM = 3.0  # s sem legenda queimada que ainda contam como a mesma sequência

Caixa = tuple[float, float, float, float]  # x0, y0, x1, y1
Quadro = tuple[float, list[Caixa]]  # tempo do episódio e o que há nele


@dataclass(frozen=True)
class Area:
    """Um texto na imagem, dos segundos `inicio` a `fim` do episódio, em frações do quadro."""

    inicio: float
    fim: float
    x0: float
    y0: float
    x1: float
    y1: float
    tipo: str  # LEGENDA (muda com a fala), TARJA (fica alguns segundos) ou MARCA (fica o tempo todo)

    @property
    def caixa(self) -> Caixa:
        return self.x0, self.y0, self.x1, self.y1


def areas_em(lista: Iterable[Area], tempo: float) -> list[Area]:
    """O que está escrito na imagem em `tempo` (segundos do episódio)."""
    return [a for a in lista if a.inicio <= tempo < a.fim]


def tarjas_em(lista: Iterable[Area], inicio: float, fim: float) -> list[Caixa]:
    """O que fica escrito, parado, em boa parte de `inicio` a `fim`: o nome de quem fala, o logotipo. A legenda não entra."""
    minimo = min(1.0, (fim - inicio) / 2)
    return [a.caixa for a in lista if a.tipo != LEGENDA and a.fim - a.inicio >= TARJA_FICA
            and min(fim, a.fim) - max(inicio, a.inicio) >= minimo]


# --- o que é cada coisa ---------------------------------------------------------------------------------------------


def _sobreposicao(a: Caixa, b: Caixa) -> float:
    largura, altura = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if largura <= 0 or altura <= 0:
        return 0.0
    comum = largura * altura
    return comum / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - comum)


def _trilhas(quadros: Sequence[Quadro], passo: float) -> list[list[tuple[float, Caixa]]]:
    """Cada texto seguido de quadro em quadro."""
    trilhas: list[list[tuple[float, Caixa]]] = []
    for tempo, caixas in quadros:
        abertas = [t for t in trilhas if tempo - t[-1][0] <= SUMICO * passo + 1e-6 and t[-1][0] < tempo]
        for caixa in caixas:
            melhor = max(abertas, key=lambda t: _sobreposicao(t[-1][1], caixa), default=None)
            if melhor is not None and _sobreposicao(melhor[-1][1], caixa) >= MESMA:
                melhor.append((tempo, caixa))
                abertas.remove(melhor)
            else:
                trilhas.append([(tempo, caixa)])
    return trilhas


def _balanco(valores: Sequence[float]) -> float:
    meio = median(valores)
    return median(abs(v - meio) for v in valores)


def _linhas_da_legenda(quadros: Sequence[Quadro]) -> list[tuple[float, float]]:
    """(altura do centro, altura da letra) das linhas em que as frases mudam e o alinhamento não: é a legenda."""
    todas = sorted((c for _, caixas in quadros for c in caixas), key=lambda c: c[1] + c[3])
    linhas: list[list[Caixa]] = []
    for caixa in todas:
        centro = (caixa[1] + caixa[3]) / 2
        if linhas and centro - median((c[1] + c[3]) / 2 for c in linhas[-1]) <= MESMA_LINHA:
            linhas[-1].append(caixa)
        else:
            linhas.append([caixa])
    achadas, outras = [], []
    for linha in linhas:
        letra = median(c[3] - c[1] for c in linha)
        linha = [c for c in linha if 0.6 * letra <= c[3] - c[1] <= 1.6 * letra]
        for borda in (lambda c: (c[0] + c[2]) / 2, lambda c: c[0]):  # centralizada ou presa na margem
            meio = median(borda(c) for c in linha)
            certas = [c for c in linha if abs(borda(c) - meio) <= ALINHADA]
            frases = {round((c[2] - c[0]) / ALINHADA) for c in certas}
            larguras = [c[2] - c[0] for c in certas]
            if len(frases) >= FRASES and len(certas) >= 0.6 * len(linha) and _balanco(larguras) >= LARGURAS / 2:
                achadas.append((median((c[1] + c[3]) / 2 for c in certas), median(c[3] - c[1] for c in certas), meio, borda))
                break
        else:
            outras.append((median((c[1] + c[3]) / 2 for c in linha), letra, linha))
    # A frase de duas linhas fica um pouco acima e um pouco abaixo da de uma, com a mesma letra e o mesmo alinhamento.
    for centro, letra, linha in outras:
        for y, altura, meio, borda in list(achadas):
            vizinha = abs(centro - y) <= VIZINHA * altura and 0.6 * altura <= letra <= 1.6 * altura
            if vizinha and sum(abs(borda(c) - meio) <= ALINHADA for c in linha) >= 0.6 * len(linha):
                achadas.append((centro, letra, meio, borda))
                break
    return achadas


def _e_da_legenda(caixa: Caixa, linhas: list) -> bool:
    altura, centro = caixa[3] - caixa[1], (caixa[1] + caixa[3]) / 2
    return any(
        abs(centro - y) <= MESMA_LINHA and 0.6 * letra <= altura <= 1.6 * letra and abs(borda(caixa) - meio) <= 2 * ALINHADA
        for y, letra, meio, borda in linhas)


def _areas_da_legenda(quadros: Sequence[Quadro], linhas: list, passo: float) -> list[Area]:
    """Uma área por frase e por linha, com o meio passo de incerteza de cada lado. Só vale a legenda que vai junto com a
    fala: quatro frases espalhadas em dez minutos são letreiros, e cada um conta sozinho."""
    com = [(t, [c for c in caixas if _e_da_legenda(c, linhas)]) for t, caixas in quadros]
    com = [(t, caixas) for t, caixas in com if caixas]
    grupos: list[list[Quadro]] = []
    for t, caixas in com:
        if grupos and t - grupos[-1][-1][0] <= PASSAGEM + 1e-6:
            grupos[-1].append((t, caixas))
        else:
            grupos.append([(t, caixas)])
    saida = []
    for grupo in grupos:
        frases = {round((c[2] - c[0]) / ALINHADA) for _, caixas in grupo for c in caixas}
        if len(frases) < 3:
            continue
        for trilha in _trilhas(grupo, passo):
            partes: list[list[tuple[float, Caixa]]] = []
            for t, c in trilha:  # frases de comprimento parecido se sobrepõem, mas são outras
                igual = partes and max(abs(a - b) for a, b in zip(partes[-1][-1][1], c)) <= ALINHADA
                partes[-1].append((t, c)) if igual else partes.append([(t, c)])
            saida += [_area(parte, LEGENDA, passo) for parte in partes]
    return saida


def _area(trilha: Sequence[tuple[float, Caixa]], tipo: str, passo: float) -> Area:
    x0, y0 = (min(c[k] for _, c in trilha) for k in (0, 1))
    x1, y1 = (max(c[k] for _, c in trilha) for k in (2, 3))
    return Area(round(trilha[0][0] - passo / 2, 3), round(trilha[-1][0] + passo / 2, 3), x0, y0, x1, y1, tipo)


def areas(quadros: Sequence[Quadro], passo: float = PASSO) -> list[Area]:
    """O que é texto colado na imagem, entre as caixas que o modelo achou em cada quadro (`quadros`, em ordem).

    Legenda: frases que mudam, na mesma altura e com o mesmo alinhamento. Tarja e marca: uma caixa que não se mexe.
    O que se mexe com a câmera ou com a pessoa (roupa estampada, placa ao fundo) e o que passou num quadro só fica fora."""
    if not quadros:
        return []
    linhas = _linhas_da_legenda(quadros)
    legendas = _areas_da_legenda(quadros, linhas, passo) if linhas else []

    def nova(t: float, c: Caixa) -> bool:
        return not any(a.inicio <= t <= a.fim and _sobreposicao(a.caixa, c) > 0.3 for a in legendas)

    resto = [(t, [c for c in caixas if nova(t, c)]) for t, caixas in quadros]
    tempo = quadros[-1][0] - quadros[0][0] + passo
    fixas = []
    for trilha in _trilhas(resto, passo):
        durou = trilha[-1][0] - trilha[0][0] + passo
        if len(trilha) < VEZES or len(trilha) * passo < PRESENCA * durou:
            continue
        if max(_balanco([c[k] for _, c in trilha]) for k in range(4)) > PARADA:
            continue
        fixas.append(_area(trilha, MARCA if durou >= SEMPRE * tempo else TARJA, passo))
    return sorted(legendas + fixas, key=lambda a: (a.inicio, a.y0, a.x0))


# --- achar nos quadros ----------------------------------------------------------------------------------------------


def ha_modelo() -> bool:
    """O arquivo inteiro. Sem ele, ou pela metade, a montagem segue como se a imagem não tivesse texto."""
    from esteira.rostos import MODELOS

    try:
        return (MODELOS / MODELO).stat().st_size == BYTES
    except OSError:
        return False


def _detector():
    """`detector(quadro BGR) -> [caixa]`, em frações do quadro. Por buffer: o OpenCV no Windows não abre caminho com acento."""
    import cv2
    import numpy as np

    from esteira.rostos import MODELOS

    modelo = cv2.dnn_TextDetectionModel_DB(cv2.dnn.readNetFromONNX(np.fromfile(str(MODELOS / MODELO), np.uint8)))
    modelo.setBinaryThreshold(0.3)
    modelo.setPolygonThreshold(CERTEZA)
    modelo.setUnclipRatio(2.0)
    modelo.setMaxCandidates(200)

    def detector(quadro) -> list[Caixa]:
        altura, largura = quadro.shape[:2]
        escala = LADO / max(altura, largura)
        w, h = (max(32, round(v * escala / 32) * 32) for v in (largura, altura))
        modelo.setInputParams(1 / 255, (w, h), MEDIA_DO_MODELO)
        regioes, _ = modelo.detect(cv2.resize(quadro, (w, h)))
        caixas = []
        for r in regioes:
            r = np.asarray(r)
            caixas.append((max(0.0, float(r[:, 0].min()) / w), max(0.0, float(r[:, 1].min()) / h),
                           min(1.0, float(r[:, 0].max()) / w), min(1.0, float(r[:, 1].max()) / h)))
        return caixas

    return detector


def olhar(video: Path, inicio: float, fim: float, detector: Callable | None = None, passo: float = PASSO) -> list[Quadro]:
    """As caixas de texto em um quadro a cada `passo`. Uma imagem parada só é olhada uma vez."""
    import cv2
    import numpy as np

    detector = detector or _detector()
    quadros: list[Quadro] = []
    miniatura = None
    with tempfile.TemporaryDirectory(prefix="texto-", ignore_cleanup_errors=True) as pasta:
        executar_ffmpeg([
            "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video), "-vf",
            f"fps={1 / passo:g}:round=up,scale={LADO}:{LADO}:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-q:v", "3", str(Path(pasta) / "q%05d.jpg"),
        ])
        for k, arquivo in enumerate(sorted(Path(pasta).glob("q*.jpg"))):
            quadro = cv2.imdecode(np.fromfile(str(arquivo), np.uint8), cv2.IMREAD_COLOR)
            pequena = cv2.resize(cv2.cvtColor(quadro, cv2.COLOR_BGR2GRAY), (160, 90), interpolation=cv2.INTER_AREA).astype(np.int16)
            igual = miniatura is not None and np.abs(pequena - miniatura).mean() < QUADRO_IGUAL \
                and np.abs(pequena - miniatura).max() < 24
            if not igual:
                caixas, miniatura = detector(quadro), pequena
            quadros.append((round(inicio + k * passo, 3), caixas))
    return quadros


def _chave(inicio: float, fim: float) -> dict:
    return {"versao": VERSAO, "inicio": round(inicio, 3), "fim": round(fim, 3)}


def guardadas(pasta: Path, inicio: float, fim: float, arquivo: str = ARQUIVO) -> list[Area] | None:
    """O que já foi achado neste trecho; None se ninguém olhou ainda ou se o corte mudou."""
    try:
        dados = json.loads((Path(pasta) / arquivo).read_text("utf-8"))
        if any(dados.get(k) != v for k, v in _chave(inicio, fim).items()):
            return None
        return [Area(**a) for a in dados["areas"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def ler(
    video: Path, inicio: float, fim: float, guardar_em: Path | None = None, detector: Callable | None = None, arquivo: str = ARQUIVO,
) -> list[Area] | None:
    """As áreas de texto do trecho, guardadas em `guardar_em` (a pasta `trabalho` do corte). None: sem o modelo, ou o
    quadro não abriu."""
    prontas = guardadas(guardar_em, inicio, fim, arquivo) if guardar_em else None
    if prontas is not None:
        return prontas
    if detector is None and not ha_modelo():
        return None
    try:
        achadas = areas(olhar(video, inicio, fim, detector))
    except Exception as erro:  # noqa: BLE001 - sem o OpenCV, com o modelo estragado ou o vídeo ilegível, a legenda sai como sempre
        if not isinstance(erro, (ErroMidia, OSError, ImportError)) and "cv2" not in type(erro).__module__:
            raise
        return None
    if guardar_em and Path(guardar_em).is_dir():
        gravar_atomico(Path(guardar_em) / arquivo, json.dumps({**_chave(inicio, fim), "areas": [asdict(a) for a in achadas]}))
    return achadas
