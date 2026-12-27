"""A timeline vira vídeo. Ela é montada em pedaços de dois segundos, cada um guardado pelo conteúdo: depois de um ajuste,
só os pedaços que mudaram são montados de novo. A prévia leve e a versão final saem da mesma timeline.

Nada é dado como pronto antes de o arquivo existir, ter a duração certa e passar na conferência."""

import hashlib
import json
import math
import os
import subprocess
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from esteira.estudio import som as mistura
from esteira.estudio.conferir_linha import conferir, erros
from esteira.estudio.linha import Item, Linha, Texto, Visual, como_dict
from esteira.estudio.meus import arquivo_da_fonte
from esteira.midia import ErroMidia, binario

DESENHAM = ("compor.py", "cor.py", "letreiro.py", "movimento.py", "quadros.py", "renderizar.py", "som.py")
SEGUNDOS_DO_PEDACO = 2
PASTA_DOS_PEDACOS = ".pedacos"
LIMITE_DOS_PEDACOS = 3 * 1024 ** 3  # bytes guardados por projeto; os mais antigos saem
SOBRA_DE_DEFINICAO = 1.02

Avisar = Callable[[str, float], None]  # (etapa, de 0 a 1)
Parar = Callable[[], bool]


class Cancelado(Exception):
    """A pessoa parou a montagem. O que já ficou pronto continua guardado."""


@dataclass(frozen=True)
class Qualidade:
    nome: str
    escala: float
    crf: int
    preparo: str  # preset do x264


FINAL = Qualidade("final", 1.0, 17, "faster")
PREVIA = Qualidade("previa", 0.5, 27, "ultrafast")
# O tamanho da imagem não muda: muda quanto dela se guarda. "leve" cabe no WhatsApp; "maxima" serve para editar de novo.
QUALIDADES = {"leve": Qualidade("leve", 1.0, 24, "faster"), "normal": FINAL, "maxima": Qualidade("maxima", 1.0, 11, "medium")}


@dataclass(frozen=True)
class Resultado:
    arquivo: Path
    segundos: float
    volume: mistura.Volume
    montados: int  # pedaços montados agora
    guardados: int  # pedaços aproveitados
    tempo: float


@lru_cache(maxsize=1)
def _motor() -> str:
    """A impressão digital do código que desenha: numa versão nova, os pedaços guardados deixam de valer sozinhos."""
    soma = hashlib.sha256()
    for nome in DESENHAM:
        soma.update(Path(__file__).with_name(nome).read_bytes().replace(b"\r\n", b"\n"))
    return soma.hexdigest()[:16]


def _marca(pasta: Path, relativo: str) -> list:
    dados = (Path(pasta) / relativo).stat()
    return [relativo, dados.st_size, dados.st_mtime_ns]


def _tamanho(linha: Linha, qualidade: Qualidade) -> tuple[int, int]:
    return round(linha.largura * qualidade.escala / 2) * 2, round(linha.altura * qualidade.escala / 2) * 2


def pedacos(linha: Linha) -> list[tuple[int, int]]:
    passo = SEGUNDOS_DO_PEDACO * linha.fps
    return [(a, min(a + passo, linha.duracao)) for a in range(0, linha.duracao, passo)]


def _no_pedaco(linha: Linha, de: int, ate: int) -> Linha:
    """Só o que aparece entre os quadros `de` e `ate`."""
    trilhas = []
    for trilha in linha.trilhas:
        if trilha.tipo == "som":
            continue
        itens = tuple(i for i in trilha.itens if i.inicio < ate and i.fim > de)
        if itens:
            trilhas.append(replace(trilha, itens=itens))
    return replace(linha, trilhas=tuple(trilhas))


# O que não muda a imagem: mexer no motivo ou no volume não pode custar uma montagem.
_FORA_DA_IMAGEM = ("id", "quem", "trava", "motivo", "prova", "volume_db")


def assinatura(linha: Linha, de: int, ate: int, pasta: Path, qualidade: Qualidade, idioma: str) -> str:
    """O nome do pedaço: muda só quando muda alguma coisa que se vê nele. Os tempos são contados do começo dele, então
    o mesmo trecho em outro lugar da timeline é reaproveitado."""
    itens = []
    for trilha in _no_pedaco(linha, de, ate).trilhas:
        for item in trilha.itens:
            dados = {k: v for k, v in como_dict(item).items() if k not in _FORA_DA_IMAGEM}
            dados["inicio"] = item.inicio - de
            if isinstance(item, Visual) and item.arquivo:
                dados["arquivo"] = _marca(pasta, item.arquivo)
            itens.append(dados)
    letra = arquivo_da_fonte(linha.fonte)
    if letra and linha.fonte in letra:  # a da pessoa: outro arquivo com o mesmo nome é outra letra
        itens.append(["letra", linha.fonte, Path(letra).stat().st_mtime_ns])
    elif letra:
        itens.append(["letra", letra])
    tudo = [_motor(), linha.fundo, *_tamanho(linha, qualidade), linha.fps, ate - de, qualidade.nome, qualidade.crf, idioma, itens]
    return hashlib.sha256(json.dumps(tudo, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]


# --- um pedaço, num processo à parte ------------------------------------------------------------------------------


def _maior_caixa(item: Visual, largura: int, altura: int) -> tuple[int, int]:
    """O maior tamanho que a imagem tem na tela, contando o caminho de um arranjo para o outro."""
    caixas = [c.pixels(largura, altura) for c in (item.caixa, item.vem_de) if c is not None]
    return max(c[2] for c in caixas), max(c[3] for c in caixas)


def _tamanho_de_leitura(item: Visual, medidas, largura: int, altura: int) -> tuple[int, int]:
    """O tamanho em que o vídeo é lido: o que a tela pede com a aproximação, nunca mais que o original."""
    w, h = _maior_caixa(item, largura, altura)
    escala = (min if item.encaixe != "cobrir" else max)(w / medidas.largura, h / medidas.altura)
    escala *= item.zoom * (1 + item.movimento.forca * (item.movimento.tipo != "parado")) * SOBRA_DE_DEFINICAO
    escala = min(1.0, escala)
    return max(2, round(medidas.largura * escala / 2) * 2), max(2, round(medidas.altura * escala / 2) * 2)


class _Imagens:
    """A imagem de cada item no quadro pedido. Os vídeos são lidos em ordem, uma vez só. `solto`: é um quadro só, e a
    leitura fica guardada para o próximo ajuste no mesmo ponto."""

    def __init__(self, linha: Linha, pasta: Path, de: int, ate: int, largura: int, altura: int, cores: Path, solto: bool = False):
        self.linha, self.pasta, self.de, self.ate, self.solto = linha, pasta, de, ate, solto
        self.largura, self.altura, self.cores = largura, altura, cores
        self.abertos: dict[str, list] = {}
        self.paradas: dict[str, np.ndarray] = {}

    def __call__(self, item: Visual, k: int) -> np.ndarray:
        from esteira.estudio import quadros

        arquivo = self.pasta / item.arquivo
        medidas = quadros.medir(arquivo)
        if medidas.parada:
            if item.id not in self.paradas:
                w, h = _maior_caixa(item, self.largura, self.altura)
                lado = max(w, h) * item.zoom * 1.35 * max(1.0, max(medidas.largura, medidas.altura) / min(medidas.largura, medidas.altura))
                self.paradas[item.id] = quadros.ler_imagem(arquivo, round(lado), item.cor, item.forca_da_cor)
            return self.paradas[item.id]
        if self.solto:
            # Lido em degraus de meia aproximação: mudar um pouco o zoom não abre o vídeo de novo.
            folgado = replace(item, zoom=math.ceil(item.zoom * 2) / 2)
            return quadros.um_quadro(
                arquivo, item.entrada_us + round(k / self.linha.fps * item.velocidade * 1_000_000), self.linha.fps,
                _tamanho_de_leitura(folgado, medidas, self.largura, self.altura), item.cor, item.forca_da_cor, item.repetir)
        leitor = self.abertos.get(item.id)
        if leitor is None:
            comeca = max(0, self.de - item.inicio)
            quantos = min(item.fim, self.ate) - item.inicio - comeca
            entrada = item.entrada_us + round(comeca / self.linha.fps * item.velocidade * 1_000_000)
            fluxo = quadros.ler_video(
                arquivo, entrada, quantos, self.linha.fps, _tamanho_de_leitura(item, medidas, self.largura, self.altura),
                item.velocidade, item.cor, item.forca_da_cor, self.cores, item.repetir)
            leitor = self.abertos[item.id] = [fluxo, comeca - 1, None]
        while leitor[1] < k:
            leitor[2] = next(leitor[0])
            leitor[1] += 1
        return leitor[2]

    def fechar(self) -> None:
        for fluxo, _, _ in self.abertos.values():
            fluxo.close()


def _letreiros(linha: Linha, largura: int, altura: int, idioma: str) -> dict:
    from esteira.estudio.letreiro import Letreiro, com_letra

    with com_letra(arquivo_da_fonte(linha.fonte)):
        return {item.id: Letreiro(item, largura, altura, linha.fps, idioma) for _, item in linha.itens("texto") if isinstance(item, Texto)}


def desenhar(linha: Linha, pasta: Path, numero: int, largura: int = 0, altura: int = 0, idioma: str = "pt") -> np.ndarray:
    """Um quadro só, em BGR: serve à miniatura, à capa e à conferência."""
    from esteira.estudio import compor

    linha = linha.como_aparece()
    largura, altura = largura or linha.largura, altura or linha.altura
    parte = _no_pedaco(linha, numero, numero + 1)
    imagens = _Imagens(parte, Path(pasta), numero, numero + 1, largura, altura, Path(pasta) / PASTA_DOS_PEDACOS / "cores", solto=True)
    try:
        return compor.quadro(parte, numero, largura, altura, imagens, _letreiros(parte, largura, altura, idioma))
    finally:
        imagens.fechar()


def _codificador(largura: int, altura: int, fps: int, qualidade: Qualidade, saida: Path) -> list[str]:
    return [
        binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{largura}x{altura}", "-r", str(fps), "-i", "-",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd,format=yuv420p",
        "-c:v", "libx264", "-preset", qualidade.preparo, "-crf", str(qualidade.crf), "-bf", "0", "-g", str(fps * 2),
        "-x264-params", "scenecut=0:open-gop=0:colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-threads", "2", "-f", "h264", str(saida),
    ]


def montar_pedaco(linha: Linha, pasta: str, de: int, ate: int, saida: str, qualidade: Qualidade, idioma: str) -> str:
    """Desenha os quadros de `de` a `ate` e grava em `saida`. Roda num processo à parte."""
    import cv2

    from esteira.estudio import compor

    cv2.setNumThreads(2)
    largura, altura = _tamanho(linha, qualidade)
    parte = _no_pedaco(linha, de, ate)
    destino = Path(saida)
    provisorio = destino.with_name(f"{destino.stem}.{os.getpid()}.tmp")
    imagens = _Imagens(parte, Path(pasta), de, ate, largura, altura, destino.parent / "cores")
    letreiros = _letreiros(parte, largura, altura, idioma)
    processo = subprocess.Popen(
        _codificador(largura, altura, linha.fps, qualidade, provisorio), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for numero in range(de, ate):
            tela = compor.quadro(parte, numero, largura, altura, imagens, letreiros)
            try:
                processo.stdin.write(tela.tobytes())
            except (BrokenPipeError, OSError):
                break
        processo.stdin.close()
        erro = processo.stderr.read().decode("utf-8", "replace")
        if processo.wait() != 0:
            raise ErroMidia(f"não consegui gravar o pedaço {de}-{ate}: {erro[-400:]}")
        provisorio.replace(destino)
    finally:
        imagens.fechar()
        if processo.poll() is None:
            processo.kill()
            processo.wait()
        processo.stderr.close()
        provisorio.unlink(missing_ok=True)
    return saida


# --- a montagem inteira ---------------------------------------------------------------------------------------------


def _operarios(quantos: int) -> int:
    return max(1, min(quantos, (os.cpu_count() or 4) // 2, 8))


def _limpar(guarda: Path, em_uso: set[str]) -> None:
    arquivos = sorted(guarda.glob("*.h264"), key=lambda a: a.stat().st_mtime, reverse=True)
    total = 0
    for arquivo in arquivos:
        total += arquivo.stat().st_size
        if total > LIMITE_DOS_PEDACOS and arquivo.stem not in em_uso:
            arquivo.unlink(missing_ok=True)


def montar_imagem(
    linha: Linha, pasta: Path, qualidade: Qualidade, avisar: Avisar, parar: Parar, idioma: str, operarios: int = 0,
) -> tuple[list[Path], int]:
    """Os pedaços da linha, na ordem, e quantos precisaram ser montados."""
    guarda = Path(pasta) / PASTA_DOS_PEDACOS
    guarda.mkdir(parents=True, exist_ok=True)
    partes = [(de, ate, guarda / f"{assinatura(linha, de, ate, pasta, qualidade, idioma)}.h264") for de, ate in pedacos(linha)]
    faltam = {arquivo: (de, ate) for de, ate, arquivo in partes if not arquivo.is_file()}
    feitos = 0
    if faltam:
        for _, item in linha.itens("visual"):  # as tabelas de cor são gravadas antes, uma vez só
            if isinstance(item, Visual) and item.cor:
                from esteira.estudio.cor import arquivo_da_tabela

                arquivo_da_tabela(item.cor, item.forca_da_cor, guarda / "cores")
        tarefas = [(linha_do_pedaco(linha, de, ate), str(pasta), de, ate, str(a), qualidade, idioma) for a, (de, ate) in faltam.items()]
        numero = operarios or _operarios(len(tarefas))
        if numero == 1:
            for tarefa in tarefas:
                if parar():
                    raise Cancelado
                montar_pedaco(*tarefa)
                feitos += 1
                avisar("imagem", feitos / len(tarefas))
        else:
            with ProcessPoolExecutor(max_workers=numero) as grupo:
                abertas = {grupo.submit(montar_pedaco, *t) for t in tarefas}
                try:
                    while abertas:
                        prontas, abertas = wait(abertas, timeout=0.25, return_when=FIRST_COMPLETED)
                        for pronta in prontas:
                            pronta.result()
                            feitos += 1
                            avisar("imagem", feitos / len(tarefas))
                        if parar():
                            raise Cancelado
                except BaseException:
                    grupo.shutdown(wait=True, cancel_futures=True)
                    raise
    for _, _, arquivo in partes:
        os.utime(arquivo)
    _limpar(guarda, {a.stem for _, _, a in partes})
    return [a for _, _, a in partes], feitos


def linha_do_pedaco(linha: Linha, de: int, ate: int) -> Linha:
    return _no_pedaco(linha, de, ate)


def _juntar(partes: list[Path], som: Path, fps: int, saida: Path) -> None:
    """Emenda os pedaços sem comprimir de novo. Cada um começa num quadro inteiro, então basta pôr um atrás do outro."""
    processo = subprocess.Popen(
        [binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "h264", "-framerate", str(fps),
         "-i", "-", "-i", str(som), "-map", "0:v", "-map", "1:a", "-c", "copy", "-movflags", "+faststart",
         "-f", "mp4", str(saida)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    erro: list[bytes] = []
    leitor = threading.Thread(target=lambda: erro.append(processo.stderr.read()), daemon=True)
    leitor.start()
    try:
        for parte in partes:
            with parte.open("rb") as arquivo:
                while bloco := arquivo.read(1 << 20):
                    processo.stdin.write(bloco)
        processo.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    codigo = processo.wait()
    leitor.join(5)
    processo.stderr.close()
    if codigo:
        raise ErroMidia(f"não consegui juntar os pedaços: {b''.join(erro).decode('utf-8', 'replace')[-400:]}")


def _assinatura_do_som(linha: Linha, pasta: Path) -> str:
    itens = []
    for trilha, item in linha.itens():
        if trilha.tipo == "texto" or isinstance(item, Visual) and (item.volume_db is None or not item.arquivo):
            continue
        dados = {k: v for k, v in como_dict(item).items() if k not in ("id", "quem", "trava", "motivo", "prova")}
        itens.append([trilha.papel, dados, _marca(pasta, item.arquivo)])
    return hashlib.sha256(json.dumps([_motor(), linha.fps, linha.duracao, linha.lufs, itens], sort_keys=True).encode()).hexdigest()[:32]


def montar(
    linha: Linha, pasta: Path, saida: Path, qualidade: Qualidade = FINAL, avisar: Avisar = lambda etapa, quanto: None,
    parar: Parar = lambda: False, idioma: str = "pt", operarios: int = 0,
) -> Resultado:
    """Monta a timeline em `saida`. O arquivo só aparece quando está inteiro e com a duração certa."""
    from esteira.estudio.quadros import medir

    comeco, linha = time.monotonic(), linha.como_aparece()
    pasta, saida = Path(pasta).resolve(), Path(saida).resolve()
    duracoes = {}
    for _, item in linha.itens():
        relativo = getattr(item, "arquivo", "")
        if relativo and relativo not in duracoes and (pasta / relativo).is_file():
            medidas = medir(pasta / relativo)
            if not medidas.parada:
                duracoes[relativo] = medidas.duracao
    if ruins := erros(conferir(linha, pasta, duracoes)):
        raise ErroMidia("a timeline tem problemas: " + "; ".join(str(p) for p in ruins[:4]))
    avisar("som", 0.0)
    guarda = pasta / PASTA_DOS_PEDACOS
    guarda.mkdir(parents=True, exist_ok=True)
    arquivo_do_som = guarda / f"{_assinatura_do_som(linha, pasta)}.m4a"
    medida = arquivo_do_som.with_suffix(".json")
    if arquivo_do_som.is_file() and medida.is_file():
        volume = mistura.Volume(*json.loads(medida.read_text("utf-8")))
    else:
        for velho in [*guarda.glob("*.m4a"), *guarda.glob("*.json")]:
            velho.unlink(missing_ok=True)
        volume = mistura.gravar(linha, pasta, arquivo_do_som)
        medida.write_text(json.dumps([volume.lufs, volume.pico]), "utf-8")
    avisar("som", 1.0)
    if parar():
        raise Cancelado
    partes, montados = montar_imagem(linha, pasta, qualidade, avisar, parar, idioma, operarios)
    avisar("juntar", 0.0)
    saida.parent.mkdir(parents=True, exist_ok=True)
    provisorio = saida.with_name(f"{saida.stem}.tmp.mp4")
    try:
        _juntar(partes, arquivo_do_som, linha.fps, provisorio)
        feito = medir(provisorio)
        if abs(feito.duracao - linha.segundos) > 2 / linha.fps + 0.03:
            raise ErroMidia(f"o vídeo saiu com {feito.duracao:.2f} s, e a timeline tem {linha.segundos:.2f} s")
        provisorio.replace(saida)
    finally:
        provisorio.unlink(missing_ok=True)
    avisar("juntar", 1.0)
    return Resultado(saida, linha.segundos, volume, montados, len(partes) - montados, time.monotonic() - comeco)


__all__ = ["FINAL", "PREVIA", "QUALIDADES", "Cancelado", "Item", "Qualidade", "Resultado", "assinatura", "desenhar", "montar", "pedacos"]
