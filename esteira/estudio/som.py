"""A mistura de som da timeline: cada item no seu instante exato, a música baixando sob a fala e o volume final no alvo.

Tudo é somado em 48 kHz, e cada quadro tem um número inteiro de amostras: som e imagem não se afastam, nem em dez
minutos. O volume percebido é medido e corrigido, e um limitador segura os picos."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from esteira.estudio.linha import Item, Linha, Som, Trilha, Visual
from esteira.estudio.quadros import medir
from esteira.midia import ErroMidia, binario

TAXA = 48000
PICO_DB = -1.5  # dBTP
JANELA = 480  # 10 ms: o passo em que a fala é medida para baixar a música
FALA_DB = -42.0  # acima disto, há alguém falando
ANTES_S, DEPOIS_S = 0.18, 0.45  # a música desce um pouco antes da fala e volta devagar
FALA_JUNTA_S = 0.7  # pausa menor que esta não traz a música de volta
SEM_ESTALO = 240  # amostras (5 ms) de entrada e saída em todo som
TOLERANCIA_LU = 0.4


@dataclass(frozen=True)
class Volume:
    lufs: float
    pico: float  # dBTP


def _velocidade(vezes: float) -> str:
    """atempo só aceita de 0,5 a 100 por vez."""
    partes = []
    while vezes < 0.5:
        partes.append("atempo=0.5")
        vezes /= 0.5
    return ",".join([*partes, f"atempo={vezes:g}"])


def ler(arquivo: Path, entrada_us: int, amostras: int, velocidade: float = 1.0, repetir: bool = False) -> np.ndarray:
    """(amostras, 2) em float32. O que faltar no fim do arquivo é silêncio."""
    dura = amostras / TAXA * velocidade
    filtros = f"aresample={TAXA}:async=1:first_pts=0,aformat=sample_fmts=flt:channel_layouts=stereo"
    if abs(velocidade - 1) > 1e-6:
        filtros = f"{_velocidade(velocidade)},{filtros}"
    feito = subprocess.run(
        [binario("ffmpeg"), "-v", "error", "-nostdin", *(["-stream_loop", "-1"] if repetir else []),
         "-ss", f"{entrada_us / 1_000_000:.6f}", "-t", f"{dura + 0.2:.6f}", "-i", str(arquivo),
         "-map", "0:a:0", "-af", filtros, "-f", "f32le", "-"],
        capture_output=True, check=False)
    if feito.returncode:
        raise ErroMidia(f"não consegui ler o som de {Path(arquivo).name}: {feito.stderr.decode('utf-8', 'replace')[-300:]}")
    lido = np.frombuffer(feito.stdout, np.float32)
    lido = lido[:len(lido) // 2 * 2].reshape(-1, 2)[:amostras]
    saida = np.zeros((amostras, 2), np.float32)
    saida[:len(lido)] = lido
    return saida


def _rampa(som: np.ndarray, sobe: int, desce: int) -> None:
    """Entrada e saída suaves, no lugar. A curva de quarto de seno mantém o volume percebido numa troca de som."""
    for tamanho, fim in ((sobe, False), (desce, True)):
        tamanho = min(max(SEM_ESTALO, tamanho), len(som))
        curva = np.sin(np.linspace(0, np.pi / 2, tamanho, dtype=np.float32))[:, None]
        if fim:
            som[-tamanho:] *= curva[::-1]
        else:
            som[:tamanho] *= curva


def onde_ha_fala(voz: np.ndarray) -> np.ndarray:
    """De 0 a 1 em passos de 10 ms: 1 enquanto alguém fala, descendo e subindo devagar nas pontas."""
    passos = len(voz) // JANELA + 1
    cheio = np.zeros(passos * JANELA, np.float32)
    mono = voz.mean(axis=1)
    cheio[:len(mono)] = mono
    volume = 20 * np.log10(np.sqrt((cheio.reshape(passos, JANELA) ** 2).mean(axis=1)) + 1e-9)
    fala = volume > FALA_DB
    # Junta as pausas curtas: a música não sobe e desce entre duas palavras.
    junto, desde = fala.copy(), None
    for i, ha in enumerate(fala):
        if ha:
            if desde is not None and 0 < i - desde <= FALA_JUNTA_S * 100:
                junto[desde:i] = True
            desde = i + 1
    antes, depois = round(ANTES_S * 100), round(DEPOIS_S * 100)
    saida = np.zeros(passos, np.float32)
    # Atrás de cada ponto de fala, uma rampa para antes e outra para depois.
    distancia = np.full(passos, np.inf, np.float32)
    corrente = np.inf
    for i in range(passos):
        corrente = 0 if junto[i] else corrente + 1
        distancia[i] = corrente
    saida = np.maximum(saida, np.clip(1 - distancia / depois, 0, 1))
    corrente = np.inf
    for i in range(passos - 1, -1, -1):
        corrente = 0 if junto[i] else corrente + 1
        saida[i] = max(saida[i], min(1.0, max(0.0, 1 - corrente / antes)))
    return saida * saida * (3 - 2 * saida)


def _som_do_item(item: Item, pasta: Path, fps: int) -> np.ndarray | None:
    por_quadro = TAXA // fps
    if isinstance(item, Visual):
        if item.volume_db is None or not item.arquivo or not medir(pasta / item.arquivo).tem_som:
            return None
        som = ler(pasta / item.arquivo, item.entrada_us, item.duracao * por_quadro, item.velocidade, item.repetir)
        _rampa(som, item.entrada.duracao * por_quadro, item.saida.duracao * por_quadro)
    elif isinstance(item, Som):
        som = ler(pasta / item.arquivo, item.entrada_us, item.duracao * por_quadro, item.velocidade, item.repetir)
        _rampa(som, item.sobe * por_quadro, item.desce * por_quadro)
    else:
        return None
    return som * np.float32(10 ** (item.volume_db / 20))


def _e_fala(trilha: Trilha) -> bool:
    return trilha.papel in ("voz", "principal", "fundo", "apoio")


def misturar(linha: Linha, pasta: Path) -> np.ndarray:
    """(amostras, 2) em float32, ainda sem o volume final."""
    por_quadro = TAXA // linha.fps
    total = linha.duracao * por_quadro
    fala = np.zeros((total, 2), np.float32)
    resto = np.zeros((total, 2), np.float32)
    baixam: list[tuple[int, np.ndarray, float]] = []
    for trilha, item in linha.itens():
        som = _som_do_item(item, Path(pasta), linha.fps)
        if som is None:
            continue
        inicio = item.inicio * por_quadro
        som = som[:max(0, total - inicio)]
        if isinstance(item, Som) and item.abaixa_na_fala:
            baixam.append((inicio, som, item.abaixa_na_fala))
        else:
            (fala if _e_fala(trilha) else resto)[inicio:inicio + len(som)] += som
    if baixam:
        curva = onde_ha_fala(fala)
        tempos = np.arange(total, dtype=np.float32) / JANELA
        ha_fala = np.interp(tempos, np.arange(len(curva), dtype=np.float32), curva).astype(np.float32)
        for inicio, som, quanto in baixam:
            ganho = 10 ** (-quanto / 20 * ha_fala[inicio:inicio + len(som)])
            resto[inicio:inicio + len(som)] += som * ganho[:, None].astype(np.float32)
    return fala + resto


def _pelo_ffmpeg(som: np.ndarray, filtros: str, saida: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [binario("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-f", "f32le", "-ar", str(TAXA), "-ac", "2", "-i", "-",
         *(["-af", filtros] if filtros else []), *saida],
        input=som.astype(np.float32).tobytes(), capture_output=True, check=False)


def volume_de(som: np.ndarray) -> Volume:
    """O volume percebido (EBU R128) e o pico verdadeiro."""
    return _ler_volume(_pelo_ffmpeg(som, "ebur128=peak=true", ["-f", "null", "-"]).stderr)


def medir_arquivo(arquivo: Path) -> Volume:
    """O mesmo, sem trazer o som para a memória."""
    return _ler_volume(subprocess.run(
        [binario("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(arquivo), "-af", "ebur128=peak=true", "-f", "null",
         "-"], capture_output=True, check=False).stderr)


def _ler_volume(saida: bytes) -> Volume:
    texto = saida.decode("utf-8", "replace")
    resumo = texto[texto.rfind("Summary:"):]
    integrado = re.search(r"I:\s+(-?[\d.]+|-inf|nan) LUFS", resumo)
    pico = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", resumo)
    if not integrado or not pico:
        raise ErroMidia("não consegui medir o volume do som")
    return Volume(*(float(m.group(1)) if m.group(1) != "nan" else -np.inf for m in (integrado, pico)))


def _limitar(som: np.ndarray) -> np.ndarray:
    """Segura os picos verdadeiros: o limitador roda a 192 kHz, onde o pico entre duas amostras aparece."""
    feito = _pelo_ffmpeg(
        som, f"aresample=192000,alimiter=limit={10 ** (PICO_DB / 20):.4f}:attack=3:release=60:level=disabled:latency=1,"
        f"aresample={TAXA}", ["-f", "f32le", "-"])
    if feito.returncode:
        raise ErroMidia(f"não consegui limitar o som: {feito.stderr.decode('utf-8', 'replace')[-300:]}")
    saida = np.zeros_like(som)
    lido = np.frombuffer(feito.stdout, np.float32)
    lido = lido[:len(lido) // 2 * 2].reshape(-1, 2)[:len(som)]
    saida[:len(lido)] = lido
    return saida


def acertar_volume(som: np.ndarray, lufs: float) -> tuple[np.ndarray, Volume]:
    """O som no volume pedido, sem passar do pico. Uma segunda volta corrige o que o limitador tirou."""
    medido = volume_de(som)
    if not np.isfinite(medido.lufs) or medido.lufs <= -69:  # silêncio
        return som, medido
    ganho = lufs - medido.lufs
    pronto = som
    for _ in range(3):
        pronto = som * np.float32(10 ** (ganho / 20))
        if medido.pico + ganho > PICO_DB:
            pronto = _limitar(pronto)
        depois = volume_de(pronto)
        if abs(depois.lufs - lufs) <= TOLERANCIA_LU:
            return pronto, depois
        ganho += lufs - depois.lufs
    return pronto, depois


def gravar(linha: Linha, pasta: Path, arquivo: Path) -> Volume:
    """O som da linha em AAC, dentro de `arquivo` (.m4a)."""
    som, volume = acertar_volume(misturar(linha, pasta), linha.lufs)
    feito = _pelo_ffmpeg(som, "", ["-c:a", "aac", "-b:a", "256k", str(arquivo)])
    if feito.returncode:
        raise ErroMidia(f"não consegui gravar o som: {feito.stderr.decode('utf-8', 'replace')[-300:]}")
    return volume
