"""Volume por pessoa: quem fala longe do microfone sobe até o volume de quem fala mais alto (`[voz] por_pessoa`).

O loudnorm acerta o corte inteiro, mas não separa as pessoas: com 15 dB entre duas, sobram de 9 a 13 dB. Aqui cada voz
do vozes.json é medida e ganha um volume fixo, só enquanto fala. Ninguém é abaixado.

No fim, `ganho_que_falta` mede o som pronto, com a música: numa passada só, o loudnorm erra o alvo em 1 a 2 LU quando a
fala tem picos altos ou pausas longas."""

import re
from collections.abc import Callable, Sequence
from itertools import groupby
from pathlib import Path
from statistics import median

from esteira.enquadrar import TrechoVoz
from esteira.midia import saida_ffmpeg

GANHO_MAXIMO = 12.0  # dB; acima disso o chiado da sala sobe junto
DIFERENCA_MINIMA = 2.0  # dB; menos que isso mal se ouve e está dentro do erro da medida
RAMPA = 0.04  # segundos; troca seca de volume estala
FOLGA_DO_TURNO = 0.1  # a separação de vozes erra o começo e o fim do turno em mais ou menos isso
VIZINHANCA = 60.0  # quem fala pouco no corte também é medido nas falas de até tantos segundos antes e depois dele
FALA_PARA_MEDIR = 5.0  # segundos de fala que bastam para medir uma pessoa
JANELA = 0.4  # segundos de cada medida de volume (o "momentâneo" do EBU R128), uma a cada 0,1 s
SILENCIO = -60.0  # LUFS
PAUSA = 10.0  # dB abaixo da mediana da pessoa: é respiração, não fala
GRITO = 7.0  # dB acima do alvo: depois de subir, nada pode chegar aqui
SOBRA = 4.0  # dB acima do alvo em que o que passaria disso é segurado
TETO = -2.0  # dBTP antes do AAC, que devolve picos até uns décimos maiores: o corte sai abaixo de -1
ERRO_DO_ALVO = 0.2  # LU
PASSADAS = 4  # o limitador come parte de cada subida: a conta se acerta medindo de novo
ACERTO_MAXIMO = 12.0  # dB
Faixa = tuple[float, float]
Turno = tuple[float, float, str]


def _somar(termos: Sequence[str]) -> str:
    """A soma em metades entre parênteses: o ffmpeg recusa mais de 100 parcelas em fila."""
    if len(termos) <= 8:
        return "+".join(termos)
    meio = len(termos) // 2
    return f"({_somar(termos[:meio])})+({_somar(termos[meio:])})"


def medir_janelas(video: Path, inicio: float, fim: float, lados: str = "") -> list[tuple[float, float]]:
    """(começo da janela, LUFS) a cada 0,1 s, no tempo do vídeo."""
    filtro = f"aformat=channel_layouts=stereo,{lados},ebur128" if lados else "ebur128"
    log = saida_ffmpeg(["-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video), "-vn", "-af", filtro,
                        "-f", "null", "-"])
    achados = re.findall(r"\bt:\s*([\d.]+)\s+TARGET:.*?\bM:\s*(-?[\d.]+)", log)
    return [(inicio + float(t) - JANELA, float(volume)) for t, volume in achados if float(t) >= JANELA]


def volume_da_voz(janelas: Sequence[tuple[float, float]], voz: str, turnos: Sequence[Turno], corte: Faixa) -> float | None:
    """A mediana do volume dos momentos em que só essa pessoa fala, do corte para fora até ter fala que baste. Mediana
    porque a separação de vozes erra: um segundo da pessoa mais alta no turno errado mudaria uma média."""
    def distancia(t: float) -> float:
        return max(corte[0] - t, t - corte[1], 0.0)

    dela = [(a, b) for a, b, v in turnos if v == voz]
    outras = [(a, b) for a, b, v in turnos if v != voz]
    sozinha = sorted(
        (distancia(t), volume) for t, volume in janelas
        if volume > SILENCIO and any(a <= t and t + JANELA <= b for a, b in dela)
        and not any(a < t + JANELA and t < b for a, b in outras)
    )
    bastam = round(FALA_PARA_MEDIR * 10)
    volumes = [v for d, v in sozinha if d == 0] if sum(d == 0 for d, _ in sozinha) >= bastam else [
        v for _, v in sozinha[:bastam]]
    if len(volumes) < 5:
        return None
    centro = median(volumes)
    return median(v for v in volumes if v > centro - PAUSA)


def ganhos_por_pessoa(volumes: dict[str, float]) -> dict[str, float]:
    """dB que cada pessoa sobe para chegar na mais alta."""
    alvo = max(volumes.values(), default=0.0)
    diferencas = {voz: alvo - volume for voz, volume in volumes.items()}
    return {voz: min(GANHO_MAXIMO, d) if d >= DIFERENCA_MINIMA else 0.0 for voz, d in diferencas.items()}


def ganho_no_tempo(turnos: Sequence[Turno], ganhos: dict[str, float]) -> list[tuple[float, float]]:
    """(instante, dB) de cada mudança de volume. Quando duas pessoas falam juntas, ou na pausa entre as duas, vale o
    ganho menor: quem fala alto nunca pega a subida de quem fala baixo."""
    turnos = [(a - FOLGA_DO_TURNO, b + FOLGA_DO_TURNO, v) for a, b, v in turnos]
    marcas = sorted({m for a, b, _ in turnos for m in (a, b)})
    curva: list[tuple[float, float]] = []
    for marca, proxima in zip(marcas, marcas[1:]):
        falando = {v for a, b, v in turnos if a <= marca and proxima <= b}
        if not falando:
            falando = {max((b, v) for _, b, v in turnos if b <= marca)[1], min((a, v) for a, _, v in turnos if a >= proxima)[1]}
        curva.append((marca, min(ganhos.get(v, 0.0) for v in falando)))
    return curva


def _ganho_em(curva: Sequence[tuple[float, float]], instante: float) -> float:
    return next((ganho for marca, ganho in reversed(curva) if marca <= instante), curva[0][1])


def segurar_o_que_ja_e_alto(
    curva: Sequence[tuple[float, float]], janelas: Sequence[tuple[float, float]], alvo: float
) -> list[tuple[float, float]]:
    """Onde a janela já é alta, o ganho desce até ela caber no alvo mais a sobra. É a interjeição da outra pessoa que a
    separação de vozes deixou no turno de quem fala baixo: subir 12 dB daria um grito."""
    def passa(janela: tuple[float, float]) -> bool:
        inicio, volume = janela
        return volume + _ganho_em(curva, inicio + JANELA / 2) > alvo + GRITO

    for alto, grupo in groupby(janelas, passa):
        if not alto:
            continue
        trecho = list(grupo)
        teto = max(0.0, alvo + SOBRA - max(v for _, v in trecho))
        de, ate = trecho[0][0] + JANELA / 4, trecho[-1][0] + 3 * JANELA / 4
        depois = _ganho_em(curva, ate)
        dentro = [(max(de, m), min(g, teto)) for m, g in [(de, _ganho_em(curva, de)), *curva] if de <= m < ate]
        curva = sorted({**dict(m for m in curva if not de <= m[0] < ate), **dict(dentro), ate: depois}.items())
    return list(curva)


def no_tempo_do_corte(curva: Sequence[tuple[float, float]], faixas: Sequence[Faixa]) -> list[tuple[float, float]]:
    """A curva do episódio na linha do tempo do corte, sem mudanças que não mudam nada."""
    saida: list[tuple[float, float]] = []
    passado = 0.0
    for de, ate in faixas:
        for marca, ganho in [(de, _ganho_em(curva, de)), *(m for m in curva if de < m[0] < ate)]:
            if not saida or saida[-1][1] != ganho:
                saida.append((passado + marca - de, ganho))
        passado += ate - de
    return saida


def filtro_por_pessoa(entrada: str, saida: str, curva: Sequence[tuple[float, float]]) -> str:
    """Desce antes de a pessoa mais alta começar; sobe depois de ela terminar."""
    fatores = [10 ** (ganho / 20) for _, ganho in curva]
    termos = [f"{fatores[0]:.4f}"]
    for (instante, _), antes, depois in zip(curva[1:], fatores, fatores[1:]):
        inicio = instante - RAMPA if depois < antes else instante
        termos.append(f"({depois - antes:.4f})*clip((t-{inicio:.3f})/{RAMPA},0,1)")
    return f"[{entrada}]asetnsamples=n=64:p=0,volume='{_somar(termos)}':eval=frame,asetnsamples=n=1024:p=0[{saida}]"


def filtro_do_acerto(entrada: str, saida: str, ganho: float) -> str:
    """Soma `ganho` e segura os picos. A 192 kHz, o limitador vê o pico de verdade, entre uma amostra e outra."""
    return (f"[{entrada}]volume={ganho:.2f}dB,aresample=192000,alimiter=limit={10 ** (TETO / 20):.4f}:level=disabled,"
            f"aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[{saida}]")


def ganho_que_falta(medir: Callable[[float], float], alvo: float) -> float:
    """dB que levam o som pronto ao alvo. `medir(ganho)`: os LUFS do corte com esse ganho e o limitador."""
    ganho, melhor = 0.0, (float("inf"), 0.0)
    for _ in range(PASSADAS):
        volume = medir(ganho)
        if volume < SILENCIO:
            return 0.0
        falta = alvo - volume
        melhor = min(melhor, (abs(falta), ganho))
        if abs(falta) <= ERRO_DO_ALVO:
            break
        ganho = max(-ACERTO_MAXIMO, min(ACERTO_MAXIMO, ganho + falta))
    return melhor[1]


def nivelar(
    video: Path, faixas: Sequence[Faixa], vozes: Sequence[TrechoVoz], lados: str = ""
) -> list[tuple[float, float]]:
    """A curva de volume do corte; vazia quando não há o que acertar (uma pessoa só, ou todas no mesmo volume)."""
    corte = (faixas[0][0], faixas[-1][1])
    perto = (max(0.0, corte[0] - VIZINHANCA), corte[1] + VIZINHANCA)
    turnos = [(v.inicio, v.fim, v.voz) for v in vozes if v.fim > perto[0] and v.inicio < perto[1]]
    no_corte = {v for a, b, v in turnos if any(a < ate and b > de for de, ate in faixas)}
    if len(no_corte) < 2:
        return []
    janelas = medir_janelas(video, *perto, lados)
    medidas = {voz: volume_da_voz(janelas, voz, turnos, corte) for voz in no_corte}
    volumes = {voz: volume for voz, volume in medidas.items() if volume is not None}
    ganhos = ganhos_por_pessoa(volumes)
    if not any(ganhos.values()):
        return []
    curva = segurar_o_que_ja_e_alto(ganho_no_tempo(turnos, ganhos), janelas, max(volumes.values()))
    return no_tempo_do_corte(curva, faixas)
