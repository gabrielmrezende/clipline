"""O que se mede de cada arquivo, uma vez só: fala, silêncio, trocas de cena, rostos, batida e a qualidade de cada trecho.

Cada medida fica guardada ao lado do projeto e vale enquanto o arquivo for o mesmo. Só se mede o que a Skill pede."""

import hashlib
import json
import re
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from esteira.caminhos import gravar_atomico
from esteira.estudio.quadros import medir
from esteira.midia import ErroMidia, binario, silencios
from esteira.modelos import Palavra

PASTA = "analise"
VERSAO = 1

SEM_MODELO = {"rostos": "O modelo que acha rostos não está neste computador: a câmera fica no centro. Rode `clipline preparar`.",
              "textos": "O modelo que acha textos na imagem não está neste computador: a legenda pode cair em cima deles. Rode `clipline preparar`."}

# O que uma medida ganhou depois: a que foi guardada sem isto é refeita, e só ela.
MEDE_TAMBEM = {"silencios": "vazios", "volume": "niveis"}

PASSO_DO_NIVEL = 0.1  # segundos entre duas medidas do volume percebido

POR_SEGUNDO = 15  # quadros olhados por segundo na busca de trocas de cena
LADO = 96  # pontos: bastam para comparar um quadro com o seguinte
MUDA_MINIMO = 0.085  # diferença média (0 a 1) para uma troca de cena
MUDA_VEZES = 3.5  # e quantas vezes mais que o movimento em volta


@dataclass(frozen=True)
class RostoVisto:
    tempo: float
    x: float  # centro, de 0 a 1
    y: float
    largura: float
    altura: float


@dataclass(frozen=True)
class Trecho:
    """Um segundo de gravação visto de perto: o que ajuda a escolher o melhor pedaço."""

    tempo: float
    nitidez: float  # 0 a 1, comparada com o resto do arquivo
    movimento: float  # diferença média entre quadros, 0 a 1
    luz: float  # 0 preto, 1 branco


@dataclass(frozen=True)
class Analise:
    idioma: str = ""
    palavras: tuple[Palavra, ...] = ()
    silencios: tuple[tuple[float, float], ...] = ()
    vazios: tuple[tuple[float, float], ...] | None = None  # onde ninguém fala, com ou sem barulho; None: não foi medido
    cenas: tuple[float, ...] = ()  # segundos em que a cena troca
    trechos: tuple[Trecho, ...] = ()
    rostos: tuple[RostoVisto, ...] = ()
    textos: tuple[tuple[float, float, float, float, float, float], ...] = ()  # letras na imagem: de, até (s), x0, y0, x1, y1
    andamento: float = 0.0
    batidas: tuple[float, ...] = ()
    fortes: tuple[float, ...] = ()
    lufs: float | None = None  # volume percebido
    niveis: tuple[float, ...] = ()  # o mesmo, a cada `PASSO_DO_NIVEL`: diz quem fala mais baixo
    feitas: tuple[str, ...] = field(default=(), compare=False)
    avisos: tuple[str, ...] = field(default=(), compare=False)


# --- as trocas de cena e a qualidade ----------------------------------------------------------------------------------


def _miniaturas(arquivo: Path, duracao: float, progresso: Callable[[float], None]) -> np.ndarray:
    """(quadros, altura, largura, 3), muito pequenos."""
    medidas = medir(arquivo)
    largura = LADO if medidas.largura >= medidas.altura else max(8, round(LADO * medidas.largura / medidas.altura / 2) * 2)
    altura = max(8, round(largura * medidas.altura / medidas.largura / 2) * 2)
    processo = subprocess.Popen(
        [binario("ffmpeg"), "-v", "error", "-nostdin", "-i", str(arquivo), "-an", "-sn",
         "-vf", f"fps={POR_SEGUNDO},scale={largura}:{altura}:flags=area,format=bgr24", "-f", "rawvideo", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    tamanho, partes, total = largura * altura * 3, [], max(1, round(duracao * POR_SEGUNDO))
    try:
        while bloco := processo.stdout.read(tamanho * POR_SEGUNDO * 10):
            partes.append(np.frombuffer(bloco[:len(bloco) // tamanho * tamanho], np.uint8).reshape(-1, altura, largura, 3))
            progresso(min(1.0, sum(map(len, partes)) / total))
    finally:
        processo.stdout.close()
        processo.wait()
    if not partes:
        raise ErroMidia(f"não consegui ler as imagens de {Path(arquivo).name}")
    return np.concatenate(partes)


def achar_cenas(quadros: np.ndarray) -> tuple[list[int], np.ndarray]:
    """Em que quadros a cena troca, e a diferença de cada um para o anterior."""
    claros = quadros.astype(np.float32).mean(axis=3) / 255
    diferenca = np.zeros(len(claros), np.float32)
    if len(claros) < 2:
        return [], diferenca
    diferenca[1:] = np.abs(claros[1:] - claros[:-1]).mean(axis=(1, 2))
    # O histograma das cores não liga para quem anda na mesma cena, e muda inteiro quando a câmera é outra.
    grossos = (quadros[..., 0] // 64).astype(np.int32) * 16 + (quadros[..., 1] // 64) * 4 + quadros[..., 2] // 64
    contas = np.stack([np.bincount(q.ravel(), minlength=64) for q in grossos]).astype(np.float32) / grossos[0].size
    outra = np.zeros(len(claros), np.float32)
    outra[1:] = np.abs(contas[1:] - contas[:-1]).sum(axis=1) / 2
    trocas = []
    for i in range(1, len(diferenca)):
        volta = np.r_[diferenca[max(1, i - 6):i], diferenca[i + 1:i + 7]]
        comum = float(np.median(volta)) if len(volta) else 0.0
        forte = diferenca[i] > max(MUDA_MINIMO, MUDA_VEZES * comum) and outra[i] > 0.12
        clara = outra[i] > 0.45 and diferenca[i] > max(0.03, 2.5 * comum)
        if (forte or clara) and (not trocas or i - trocas[-1] >= POR_SEGUNDO // 3):
            trocas.append(i)
    return trocas, diferenca


def _trechos(quadros: np.ndarray, diferenca: np.ndarray) -> list[Trecho]:
    import cv2

    nitidez, saida = [], []
    for quadro in quadros[::POR_SEGUNDO // 3]:
        nitidez.append(float(cv2.Laplacian(cv2.cvtColor(quadro, cv2.COLOR_BGR2GRAY), cv2.CV_32F).std()))
    teto = max(1e-3, float(np.percentile(nitidez, 95)))
    for s in range(0, len(quadros), POR_SEGUNDO):
        olhadas = nitidez[s // (POR_SEGUNDO // 3):(s + POR_SEGUNDO) // (POR_SEGUNDO // 3)] or [0.0]
        saida.append(Trecho(
            s / POR_SEGUNDO, round(min(1.0, float(np.mean(olhadas)) / teto), 3),
            round(float(np.median(diferenca[s:s + POR_SEGUNDO])), 4), round(float(quadros[s:s + POR_SEGUNDO].mean()) / 255, 3)))
    return saida


def _instante_exato(arquivo: Path, perto: float) -> float:
    """O quadro em que a cena nova começa, na gravação inteira: um quadro da cena antiga piscaria no corte."""
    medidas = medir(arquivo)
    fps = min(60.0, max(10.0, medidas.fps or 30.0))
    de = max(0.0, perto - 2.5 / POR_SEGUNDO)
    feito = subprocess.run(
        [binario("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{de:.4f}", "-t", f"{4 / POR_SEGUNDO:.4f}", "-i", str(arquivo),
         "-an", "-vf", f"fps={fps:g},scale=64:64:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=False)
    pontos = np.frombuffer(feito.stdout, np.uint8)
    pontos = pontos[:len(pontos) // 4096 * 4096].reshape(-1, 4096).astype(np.int16)
    if len(pontos) < 2:
        return perto
    return de + (int(np.abs(np.diff(pontos, axis=0)).mean(axis=1).argmax()) + 1) / fps


def _cenas(arquivo: Path, progresso: Callable[[float], None]) -> dict:
    quadros = _miniaturas(arquivo, medir(arquivo).duracao, progresso)
    trocas, diferenca = achar_cenas(quadros)
    return {
        "cenas": [round(_instante_exato(arquivo, t / POR_SEGUNDO), 3) for t in trocas],
        "trechos": [asdict(t) for t in _trechos(quadros, diferenca)],
    }


# --- as outras medidas ------------------------------------------------------------------------------------------------


def _fala(arquivo: Path, progresso: Callable[[float], None], idioma: str, nomes: list[str]) -> dict:
    from esteira import fala
    from esteira.transcrever import escolher_modos, transcrever

    with tempfile.TemporaryDirectory(prefix="clipline-fala-", ignore_cleanup_errors=True) as temporaria:
        pasta = Path(temporaria)
        modos = escolher_modos("auto")
        palavras = transcrever(arquivo, pasta, nomes, modos=modos, idioma=idioma or fala.AUTO, progresso=progresso)
        achado = idioma or fala.do_episodio(pasta)
    return {"idioma": achado, "palavras": [
        {"texto": p.texto, "inicio": round(p.inicio, 3), "fim": round(p.fim, 3), "certeza": round(p.certeza, 2)} for p in palavras]}


def _rostos(arquivo: Path, progresso: Callable[[float], None]) -> dict:
    from esteira.rostos import detectar

    medidas = medir(arquivo)
    if medidas.parada:
        with tempfile.TemporaryDirectory(prefix="clipline-rosto-") as pasta:
            video = Path(pasta) / "foto.mkv"
            _foto_como_video(arquivo, video)
            achados = [d for d in detectar(video, 0, 0.5) if d.tempo == 0]
        return {"rostos": [_rosto(d) for d in achados]}
    achados, passo = [], 60.0
    inicio = 0.0
    while inicio < medidas.duracao:
        achados += detectar(arquivo, inicio, min(medidas.duracao, inicio + passo))
        inicio += passo
        progresso(min(1.0, inicio / medidas.duracao))
    return {"rostos": [_rosto(d) for d in achados]}


def _textos(arquivo: Path) -> dict:
    """Legenda queimada, tarja e logotipo. Num vídeo longo, olha mais espaçado."""
    from esteira import texto_na_imagem as letras
    from esteira.rostos import MODELOS

    if not letras.ha_modelo():
        raise FileNotFoundError(2, "falta o modelo", str(MODELOS / letras.MODELO))
    duracao = medir(arquivo).duracao
    passo = max(letras.PASSO, duracao / 300)
    achadas = letras.areas(letras.olhar(arquivo, 0.0, duracao, passo=passo), passo)
    return {"textos": [[round(v, 4) for v in (a.inicio, a.fim, a.x0, a.y0, a.x1, a.y1)] for a in achadas]}


def _rosto(d) -> dict:
    return {"tempo": round(d.tempo, 3), "x": round(d.x, 4), "y": round(d.y, 4),
            "largura": round(d.largura, 4), "altura": round(d.altura, 4)}


def _foto_como_video(foto: Path, video: Path) -> None:
    import cv2

    from esteira.estudio.quadros import ler_imagem
    from esteira.midia import executar_ffmpeg

    imagem = ler_imagem(foto, 1280)[..., :3]
    h, w = (lado // 2 * 2 for lado in imagem.shape[:2])
    png = video.with_suffix(".png")
    ok, dados = cv2.imencode(".png", imagem[:h, :w])
    if not ok:
        raise ErroMidia(f"não consegui ler {foto.name}")
    png.write_bytes(dados.tobytes())
    executar_ffmpeg(["-y", "-loop", "1", "-framerate", "4", "-t", "0.5", "-i", str(png), "-c:v", "ffv1", str(video)])


def _ritmo(arquivo: Path) -> dict:
    from esteira.estudio.ritmo import da_musica

    medido = da_musica(arquivo)
    return {"andamento": medido.andamento, "batidas": list(medido.batidas), "fortes": list(medido.fortes)}


def _pausas(arquivo: Path, duracao: float) -> dict:
    """Os silêncios pelo volume e, com o detector de voz, onde ninguém fala. Na rua não há silêncio nenhum, e sem a voz
    nenhuma pausa sairia."""
    from esteira.voz_no_som import medir_trecho

    quietos = silencios(arquivo, 0, duracao)
    medido: dict = {"silencios": [list(s) for s in quietos], "vazios": None}
    if (escuta := medir_trecho(arquivo, 0.0, duracao)) is not None:
        juntos: list[list[float]] = []
        for a, b in sorted([*quietos, *escuta.vazios(0.0, duracao)]):
            if juntos and a <= juntos[-1][1]:
                juntos[-1][1] = max(juntos[-1][1], b)
            else:
                juntos.append([a, b])
        medido["vazios"] = [[round(a, 3), round(b, 3)] for a, b in juntos]
    return medido


def medir_volume(arquivo: Path) -> dict:
    from esteira.midia import saida_ffmpeg

    texto = saida_ffmpeg(["-i", str(arquivo), "-map", "0:a:0", "-af", "ebur128", "-f", "null", "-"])
    achado = re.search(r"I:\s+(-?[\d.]+) LUFS", texto[texto.rfind("Summary:"):])
    if not achado:
        return {}
    # Cada medida olha os 0,4 s de antes dela: o número n é o do instante n * 0,1.
    niveis = {round((float(t) - 0.2) / PASSO_DO_NIVEL): float(v) for t, v in re.findall(r"\bt:\s*([\d.]+)\s+TARGET:.*?\bM:\s*(-?[\d.]+)", texto)}
    return {"lufs": float(achado.group(1)), "niveis": [round(max(-99.0, niveis.get(n, -99.0)), 1) for n in range(max(niveis, default=-1) + 1)]}


# --- juntar e guardar -------------------------------------------------------------------------------------------------


def _marca(arquivo: Path) -> str:
    dados = Path(arquivo).stat()
    return f"{VERSAO}-{dados.st_size}-{dados.st_mtime_ns}"


def _arquivo_da_analise(projeto: Path, relativo: str) -> Path:
    return Path(projeto) / PASTA / f"{hashlib.sha256(relativo.encode()).hexdigest()[:16]}.json"


def ler(projeto: Path, relativo: str) -> dict:
    """O que já foi medido deste arquivo; {} se ele mudou ou nunca foi medido."""
    guardado = _arquivo_da_analise(projeto, relativo)
    try:
        dados = json.loads(guardado.read_text("utf-8"))
        return dados["medidas"] if dados["marca"] == _marca(Path(projeto) / relativo) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def como_analise(medidas: dict) -> Analise:
    juntas: dict = {}
    for valor in medidas.values():
        juntas |= valor
    return Analise(
        idioma=juntas.get("idioma", ""), palavras=tuple(Palavra(**p) for p in juntas.get("palavras", [])),
        silencios=tuple((a, b) for a, b in juntas.get("silencios", [])), cenas=tuple(juntas.get("cenas", [])),
        trechos=tuple(Trecho(**t) for t in juntas.get("trechos", [])), rostos=tuple(RostoVisto(**r) for r in juntas.get("rostos", [])),
        textos=tuple(tuple(t) for t in juntas.get("textos", [])), andamento=juntas.get("andamento", 0.0), batidas=tuple(juntas.get("batidas", [])), fortes=tuple(juntas.get("fortes", [])),
        vazios=tuple((a, b) for a, b in juntas["vazios"]) if juntas.get("vazios") is not None else None,
        lufs=juntas.get("lufs"), niveis=tuple(juntas.get("niveis", ())),
        feitas=tuple(medidas), avisos=tuple(v["aviso"] for v in medidas.values() if v.get("aviso")))


def analisar(
    projeto: Path, relativo: str, pedidas: tuple[str, ...], avisar: Callable[[str, float], None] = lambda etapa, quanto: None,
    idioma: str = "", nomes: list[str] | None = None,
) -> Analise:
    """Mede o que falta em `pedidas` e devolve tudo o que se sabe do arquivo. Uma medida que não se aplica (rosto num
    som, fala num vídeo mudo) fica vazia; uma que falhou deixa um aviso e não derruba as outras."""
    arquivo = Path(projeto) / relativo
    medidas, dele = ler(projeto, relativo), medir(arquivo)
    faltou: dict[str, dict] = {}
    fazer: dict[str, Callable[[Callable[[float], None]], dict]] = {
        "fala": lambda p: _fala(arquivo, p, idioma, nomes or []) if dele.tem_som else {},
        "silencios": lambda p: _pausas(arquivo, dele.duracao) if dele.tem_som else {},
        "cenas": lambda p: _cenas(arquivo, p) if dele.largura and not dele.parada else {},
        "rostos": lambda p: _rostos(arquivo, p) if dele.largura else {},
        "textos": lambda p: _textos(arquivo) if dele.largura and not dele.parada else {},
        "ritmo": lambda p: _ritmo(arquivo) if dele.tem_som else {},
        "volume": lambda p: medir_volume(arquivo) if dele.tem_som else {},
    }
    for nome in pedidas:
        antiga = medidas.get(nome) and MEDE_TAMBEM.get(nome, "") not in ("", *medidas[nome])
        if nome in medidas and not antiga and not (nome == "fala" and idioma and medidas[nome].get("idioma") not in ("", None, idioma)):
            continue
        avisar(nome, 0.0)
        try:
            medidas[nome] = fazer[nome](lambda quanto, nome=nome: avisar(nome, quanto))
        except FileNotFoundError as erro:  # modelo que ainda não foi baixado: o vídeo sai sem isto, e a pessoa fica sabendo
            if not str(erro.filename or "").endswith(".onnx"):
                raise
            faltou[nome] = {"aviso": SEM_MODELO[nome]}
            continue
        guardado = _arquivo_da_analise(projeto, relativo)
        guardado.parent.mkdir(parents=True, exist_ok=True)
        texto = json.dumps({"arquivo": relativo, "marca": _marca(arquivo), "medidas": medidas}, ensure_ascii=False)
        gravar_atomico(guardado, texto + "\n", newline="\n")
        avisar(nome, 1.0)
    return como_analise(medidas | faltou)
