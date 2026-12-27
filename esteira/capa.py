"""Os melhores quadros do corte para servir de capa: nítidos, parados, com um rosto grande no meio da tela.

Mede uns 240 momentos do vídeo, dá uma nota a cada um e guarda os três melhores em `trabalho/capas/`, para a pessoa
escolher. Só mede; quem escolhe a capa que vai para as redes é o dono, e sem escolha tudo segue como era.

O que é medido, os pesos e a distância entre as escolhas são adaptados de contentskills (pipeline/thumbnails.py e
pipeline/thumbnails.mjs, MIT; ver THIRD_PARTY_NOTICES.md). O centro da tela, os olhos e as fotos fora são daqui.

Sobre os olhos: o detector dá o ponto de cada olho, não se ele está aberto. O que se mede é a proporção entre bordas em
pé (a íris) e deitadas (a pálpebra) em volta desses pontos, comparada com os outros quadros do mesmo corte, e só com o
rosto de frente. Serve para fugir da piscada, não para garantir: por isso a pessoa vê a imagem antes de escolher.
"""

import hashlib
import json
import math
import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from esteira.caminhos import garantir_escrita, gravar_atomico
from esteira.cortar import CORTE_MP4, TRABALHO, VIDEO_FINAL
from esteira.imagens_no_video import no_corte
from esteira.midia import ErroMidia, binario, executar_ffmpeg, sondar
from esteira.receita import duracao_principal, ler_receita
from esteira.revisao import video_final_desatualizado
from esteira.rostos import MODELO_DETECTOR, MODELOS, SCORE_MINIMO
from esteira.tela import do_tamanho

PASTA = "capas"
ARQUIVO = "capas.json"
QUANTAS = 3
MOMENTOS = 240  # quantos quadros olhar, no máximo
PASSO_MINIMO = 6  # quadros: a 30 fps, até 5 momentos por segundo
VIZINHO = 2  # quadros antes e depois com que o movimento é medido
LADO = 960  # maior lado da cópia medida; os olhos precisam de pixels
LADO_DO_ROSTO = 640  # maior lado da cópia em que o rosto é procurado
AREA_BOA = 0.05  # rosto grande: 5% da tela, ou o tamanho dos maiores deste corte
FAIXA_DA_GRADE = (240 / 1920, 1680 / 1920)  # a grade do perfil corta a capa em 3:4: só esta altura aparece
MARGEM = 0.3  # segundos: longe do começo, do fim e das fotos
OLHOS_LONGE = 40  # pixels entre os olhos na cópia medida; menos do que isto, a íris some
MINIMO_DE_OLHOS = 8  # com menos rostos de frente do que isto, não há com o que comparar
METADE = 0.5  # nos dois vídeos de teste, nenhum dos 103 quadros acima da mediana tinha os olhos fechados
ABERTOS, CONFERIR, SEM_MEDIDA = "parecem abertos", "conferir", "não medidos"


@dataclass
class Quadro:
    tempo: float
    nitidez: float
    movimento: float  # diferença para o vizinho mais parecido: alta em transição e gesto rápido
    contraste: float
    escuro: float  # fração quase preta
    claro: float
    rosto: tuple[float, float, float, float] | None = None  # centro x, centro y, largura e altura, de 0 a 1
    olhos: float | None = None  # None: sem rosto de frente para medir


@dataclass(frozen=True)
class Escolhida:
    numero: int
    tempo_ms: int
    arquivo: Path


# --- medir ------------------------------------------------------------------------------------------------------


def _detector():
    """O maior rosto do quadro BGR: (x, y, largura, altura, pontos). None sem rosto; sem o modelo, nunca acha."""
    import cv2
    import numpy as np

    modelo = MODELOS / MODELO_DETECTOR
    if not modelo.is_file():
        return lambda quadro: None
    # Por buffer: o OpenCV no Windows não abre caminho com acento.
    yunet = cv2.FaceDetectorYN.create("onnx", np.fromfile(str(modelo), np.uint8), np.empty(0, np.uint8), (320, 320), SCORE_MINIMO)

    def achar(quadro):
        altura, largura = quadro.shape[:2]
        escala = min(1.0, LADO_DO_ROSTO / max(altura, largura))
        menor = cv2.resize(quadro, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA) if escala < 1 else quadro
        yunet.setInputSize((menor.shape[1], menor.shape[0]))
        _, rostos = yunet.detect(menor)
        if rostos is None or not len(rostos):
            return None
        maior = max(rostos, key=lambda r: r[2] * r[3])[:14].astype(float) / escala
        return (*(float(v) for v in maior[:4]), maior[4:14].reshape(5, 2))

    return achar


def _olhos(cinza, pontos) -> float | None:
    """Bordas em pé sobre bordas deitadas no olho mais fechado. None: rosto de lado ou pequeno demais."""
    import cv2
    import numpy as np

    um, outro, nariz = pontos[0], pontos[1], pontos[2]
    entre = outro - um
    distancia = float(np.hypot(*entre))
    if distancia < OLHOS_LONGE or not 0.25 < float(np.dot(nariz - um, entre)) / distancia ** 2 < 0.75:
        return None
    escala, angulo = 96 / distancia, -math.atan2(entre[1], entre[0])
    c, s = math.cos(angulo) * escala, math.sin(angulo) * escala
    giro = np.array([[c, -s, 0], [s, c, 0]], np.float64)
    giro[:, 2] = np.array([48, 44]) - giro[:, :2] @ um  # olhos deitados em (48, 44) e (144, 44)
    faixa = cv2.GaussianBlur(cv2.warpAffine(cinza, giro, (192, 80)), (0, 0), 1.2).astype(np.float32)
    razoes = []
    for x in (48, 144):
        olho = faixa[31:59, x - 24:x + 24]
        em_pe, deitadas = (float(np.abs(cv2.Sobel(olho, cv2.CV_32F, *eixo)).sum()) for eixo in ((1, 0), (0, 1)))
        razoes.append(em_pe / (deitadas + 1))
    return min(razoes)


def _medir_quadro(tempo: float, trio: list, achar_rosto) -> Quadro:
    import cv2
    import numpy as np

    altura, largura = trio[1].shape[:2]
    antes, agora, depois = (cv2.cvtColor(q, cv2.COLOR_BGR2GRAY) for q in trio)
    achado, rosto, olhos, parte = achar_rosto(trio[1]), None, None, agora
    if achado is not None:
        x, y, w, h, pontos = achado
        rosto = ((x + w / 2) / largura, (y + h / 2) / altura, w / largura, h / altura)
        olhos = _olhos(agora, pontos)
        recorte = agora[max(0, int(y)):int(y + h), max(0, int(x)):int(x + w)]
        parte = recorte if min(recorte.shape, default=0) >= 8 else agora  # a legenda é sempre nítida; o rosto, não
    return Quadro(
        tempo, float(cv2.Laplacian(parte, cv2.CV_64F).var()),
        min(float(cv2.absdiff(agora, outro).mean()) / 255 for outro in (antes, depois)),
        float(agora.std()) / 255, float(np.mean(agora < 16)), float(np.mean(agora > 239)), rosto, olhos,
    )


def medir(video: Path) -> list[Quadro]:
    """Uma passada pelo vídeo: de cada passo, três quadros (o momento e os dois vizinhos)."""
    import cv2
    import numpy as np

    midia = sondar(video)
    total = int(midia.duracao * midia.fps)
    if not (midia.largura and midia.altura and total):
        raise ErroMidia(f"não consegui ler as imagens de {Path(video).name}")
    escala = min(1.0, LADO / max(midia.largura, midia.altura))
    largura, altura = (max(2, 2 * round(v * escala / 2)) for v in (midia.largura, midia.altura))
    passo = max(PASSO_MINIMO, math.ceil(total / MOMENTOS))
    quais = "+".join(f"eq(mod(n\\,{passo})\\,{k})" for k in (0, VIZINHO, 2 * VIZINHO))
    leitor = subprocess.Popen(
        [binario("ffmpeg"), "-v", "error", "-i", str(video), "-an", "-vf", f"select={quais},scale={largura}:{altura}",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    achar_rosto, tamanho, quadros = _detector(), largura * altura * 3, []
    try:
        while len(bruto := leitor.stdout.read(3 * tamanho)) == 3 * tamanho:
            trio = list(np.frombuffer(bruto, np.uint8).reshape(3, altura, largura, 3))
            quadros.append(_medir_quadro((len(quadros) * passo + VIZINHO) / midia.fps, trio, achar_rosto))
    except cv2.error as erro:
        raise ErroMidia(f"o OpenCV não conseguiu medir {Path(video).name}: {erro}") from erro
    finally:
        leitor.stdout.close()
        leitor.wait()
    if not quadros:
        raise ErroMidia(f"{Path(video).name} é curto demais ou não abre")
    return quadros


# --- a nota e a escolha -----------------------------------------------------------------------------------------


def _percentil(valores: list[float], p: float) -> float:
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(p * len(ordenados)))] if ordenados else 0.0


def _vazio(q: Quadro) -> bool:
    return q.contraste < 0.05 or q.escuro > 0.97 or q.claro > 0.97


def _nota_do_rosto(q: Quadro, grande: float, em_pe: bool = True) -> float:
    if q.rosto is None:
        return 0.0
    x, y, largura, altura = q.rosto
    centro = 1 - min(1.0, abs(x - 0.5) / 0.35)
    na_grade = not em_pe or FAIXA_DA_GRADE[0] <= y - altura / 2 and y + altura / 2 <= FAIXA_DA_GRADE[1]
    de_frente = 1.0 if q.olhos is not None else 0.7
    return min(1.0, largura * altura / grande) * (0.4 + 0.6 * centro) * (1.0 if na_grade else 0.3) * de_frente


def posicao_dos_olhos(quadros: list[Quadro]) -> list[float | None]:
    """Quanto dos rostos de frente do corte tem os olhos tão abertos quanto este ou menos (0 a 1)."""
    medidos = sorted(q.olhos for q in quadros if q.olhos is not None)
    if len(medidos) < MINIMO_DE_OLHOS:
        return [None] * len(quadros)
    return [None if q.olhos is None else sum(m <= q.olhos for m in medidos) / len(medidos) for q in quadros]


def dar_notas(quadros: list[Quadro], em_pe: bool = True) -> list[float]:
    """De 0 a 1, comparando os quadros entre si: a mesma câmera, a mesma luz. `em_pe`: a grade do perfil corta a capa em
    cima e embaixo; nos outros formatos a altura toda aparece."""
    bons = [q for q in quadros if not _vazio(q)]
    nitidez = {com: math.sqrt(_percentil([q.nitidez for q in bons if (q.rosto is not None) == com], 0.9)) for com in (True, False)}
    grande = max(AREA_BOA, _percentil([q.rosto[2] * q.rosto[3] for q in bons if q.rosto], 0.9))
    calmo = max(0.01, _percentil([q.movimento for q in bons], 0.1))
    notas = []
    for q, olhos in zip(quadros, posicao_dos_olhos(quadros)):
        if _vazio(q):
            notas.append(0.0)
            continue
        nitido = min(1.0, math.sqrt(q.nitidez) / (nitidez[q.rosto is not None] or 1.0))
        parado = 1 - min(1.0, max(0.0, q.movimento - calmo) / (3 * calmo))
        nota = 0.25 * nitido + 0.2 * parado + 0.45 * _nota_do_rosto(q, grande, em_pe) + 0.1 * min(1.0, q.contraste / 0.2)
        notas.append(nota * (0.9 if olhos is None else 1.0 if olhos >= METADE else 0.5))  # há quadros de sobra: na dúvida, outro
    return notas


def escolher_quadros(
    quadros: list[Quadro], fora: list[tuple[float, float]], quantas: int = QUANTAS, em_pe: bool = True,
) -> list[tuple[Quadro, float]]:
    """Os melhores, com distância entre eles para serem opções de verdade. `fora`: trechos que não servem de capa."""
    if not quadros:
        return []
    candidatos = sorted(((q, nota) for q, nota in zip(quadros, dar_notas(quadros, em_pe))
                         if nota > 0 and not any(de <= q.tempo <= ate for de, ate in fora)), key=lambda par: -par[1])
    escolhidos: list[tuple[Quadro, float]] = []
    for distancia in (max(1.0, (quadros[-1].tempo - quadros[0].tempo) / (2 * quantas)), 1.0):
        for q, nota in candidatos:
            if len(escolhidos) < quantas and all(abs(q.tempo - outro.tempo) >= distancia for outro, _ in escolhidos):
                escolhidos.append((q, nota))
    return escolhidos


# --- os arquivos do corte ---------------------------------------------------------------------------------------


def _marca(video: Path) -> str:
    with open(video, "rb") as arquivo:
        return hashlib.file_digest(arquivo, "sha256").hexdigest()


def video_do_corte(pasta_corte: Path) -> Path | None:
    """O vídeo que vai para as redes: o de video-final/ (um só) ou, antes da aprovação, o corte.mp4. O final mais antigo
    que o corte.mp4 não conta: ele não pode ser agendado, e o próximo a ser aprovado é o corte.mp4."""
    finais = sorted(p for p in (Path(pasta_corte) / VIDEO_FINAL).glob("*") if p.suffix.lower() == ".mp4")
    corte = Path(pasta_corte) / CORTE_MP4
    if len(finais) == 1 and not video_final_desatualizado(Path(pasta_corte), finais[0]):
        return finais[0]
    return corte if corte.is_file() else None


def _fora(pasta_corte: Path, duracao: float) -> list[tuple[float, float]]:
    """As pontas, as fotos sobre a fala e o encerramento: nada disso é o rosto de quem fala."""
    try:
        fim = min(duracao, duracao_principal(ler_receita(pasta_corte / TRABALHO)) or duracao)
    except (OSError, ValueError, KeyError, TypeError):
        fim = duracao
    fotos = [(float(i["inicio"]) - MARGEM, float(i["fim"]) + MARGEM) for i in no_corte(pasta_corte) if "inicio" in i and "fim" in i]
    return [(-1.0, MARGEM), (fim - MARGEM, math.inf), *fotos]


def _gravar(pasta_corte: Path, dados: dict, base: Path | None) -> None:
    destino = garantir_escrita(Path(pasta_corte) / TRABALHO / PASTA / ARQUIVO, base_extra=base)
    gravar_atomico(destino, json.dumps(dados, ensure_ascii=False, indent=2) + "\n")


def gerar(pasta_corte: Path, base: Path | None = None, medir=medir) -> dict:
    """Mede o vídeo de agora e grava as três capas. A escolha de antes sai: era de outro vídeo."""
    pasta_corte = Path(pasta_corte)
    video = video_do_corte(pasta_corte)
    if video is None:
        raise ErroMidia("o corte ainda não tem vídeo")
    marca, quadros = _marca(video), medir(video)
    midia = sondar(video)
    em_pe = do_tamanho(midia.largura, midia.altura).em_pe
    escolhidos = escolher_quadros(quadros, _fora(pasta_corte, midia.duracao), em_pe=em_pe)
    if not escolhidos:
        raise ErroMidia("nenhum quadro deste vídeo serve de capa")
    olhos = dict(zip((q.tempo for q in quadros), posicao_dos_olhos(quadros)))
    pasta = garantir_escrita(pasta_corte / TRABALHO / PASTA, base_extra=base)
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    capas = []
    for numero, (q, nota) in enumerate(escolhidos, 1):
        arquivo, tempo_ms = f"capa-{numero}.jpg", int(q.tempo * 1000)  # para baixo: o -ss pega o primeiro quadro a partir dali
        executar_ffmpeg(["-y", "-ss", f"{tempo_ms / 1000:.3f}", "-i", str(video), "-frames:v", "1", "-q:v", "2",
                         str(pasta / arquivo)], timeout=60)
        aberto = olhos[q.tempo]
        capas.append({"numero": numero, "tempo_ms": tempo_ms, "arquivo": arquivo, "nota": round(nota, 2), "rosto": q.rosto is not None,
                      "olhos": SEM_MEDIDA if aberto is None else ABERTOS if aberto >= METADE else CONFERIR})
    dados = {"versao": 1, "video": marca, "escolhida": None, "capas": capas}
    _gravar(pasta_corte, dados, base)
    return dados


def _ler(pasta_corte: Path) -> dict | None:
    pasta = Path(pasta_corte) / TRABALHO / PASTA
    try:
        dados = json.loads((pasta / ARQUIVO).read_text("utf-8"))
        inteiras = all((pasta / Path(str(c["arquivo"])).name).is_file() and int(c["tempo_ms"]) >= 0 and c["numero"] for c in dados["capas"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return dados if dados["capas"] and inteiras else None


def ler(pasta_corte: Path) -> dict | None:
    """As capas guardadas, se são do vídeo de agora."""
    dados, video = _ler(pasta_corte), video_do_corte(pasta_corte)
    return dados if dados and video and dados.get("video") == _marca(video) else None


def de_outra_versao(pasta_corte: Path) -> bool:
    """Há capas guardadas, mas o vídeo mudou depois delas."""
    return ler(pasta_corte) is None and _ler(pasta_corte) is not None


def garantir(pasta_corte: Path, base: Path | None = None) -> dict:
    return ler(pasta_corte) or gerar(pasta_corte, base)


def escolher(pasta_corte: Path, numero: int | None, base: Path | None = None) -> dict:
    """Guarda a capa que o dono quer. None desfaz: cada rede volta a usar a dela."""
    dados = ler(pasta_corte)
    if dados is None:
        raise ValueError("as capas são de outra versão do vídeo; gere de novo")
    if numero is not None and numero not in {c["numero"] for c in dados["capas"]}:
        raise ValueError(f"a capa {numero} não existe")
    dados["escolhida"] = numero
    _gravar(pasta_corte, dados, base)
    return dados


def _a_escolhida(pasta_corte: Path, dados: dict) -> Escolhida | None:
    capa = next((c for c in dados["capas"] if c["numero"] == dados.get("escolhida")), None)
    if capa is None:
        return None
    return Escolhida(capa["numero"], int(capa["tempo_ms"]), Path(pasta_corte) / TRABALHO / PASTA / Path(capa["arquivo"]).name)


def para_publicar(pasta_corte: Path, video: Path) -> tuple[Escolhida | None, str]:
    """(a capa que o dono escolheu, o que avisar). O instante só vai se foi medido neste mesmo arquivo, byte a byte: o
    vídeo aprovado pode ser outro que não o corte.mp4 (feito no CapCut, ou de antes de montar de novo)."""
    dados = _ler(pasta_corte)
    escolhida = _a_escolhida(pasta_corte, dados) if dados else None
    if escolhida and dados.get("video") != _marca(video):
        return None, "a capa escolhida era de outra versão do vídeo; escolha de novo"
    return escolhida, ""


def extras_com_capa(extras, capa: Escolhida | None):
    """No YouTube a capa é a imagem. Uma `Miniatura:` escrita no post.md vale mais."""
    return replace(extras, miniatura=capa.arquivo.resolve()) if capa and extras.miniatura is None else extras


def melhor_imagem(pasta_corte: Path) -> Path | None:
    """O quadro para mostrar na lista do painel: a escolhida ou a de maior nota. Compara só as datas, para ser rápido."""
    dados, video = _ler(pasta_corte), Path(pasta_corte) / CORTE_MP4
    if not dados or not video.is_file():
        return None
    pasta = Path(pasta_corte) / TRABALHO / PASTA
    if (pasta / ARQUIVO).stat().st_mtime < video.stat().st_mtime:
        return None
    escolhida = _a_escolhida(pasta_corte, dados)
    return escolhida.arquivo if escolhida else pasta / Path(dados["capas"][0]["arquivo"]).name

