"""Quem fala quando, na CPU e sem conta nem token: o caminho padrão do comando `vozes` sem o pyannote.

Adaptado do rea-video (rea_video/speakers.py, commit ca688a7, Apache-2.0, Copyright 2026 JuneYaooo): ver
THIRD_PARTY_NOTICES.md. Três passos, com o sherpa-onnx (extra `vozes-locais`):

1. turnos: um modelo de segmentação acha a fala, as pausas e as trocas de pessoa. O agrupamento que ele propõe não é
   usado: com turnos rápidos, mistura as pessoas.
2. vozes: cada turno vira pedaços de 1,5 s; cada pedaço ganha uma assinatura de voz, e os parecidos se juntam.
3. conferência: o áudio de cada grupo é medido de novo, inteiro. Grupos da mesma voz se juntam, e as sobras (riso, fala
   por cima) vão, pedaço por pedaço, para a pessoa mais parecida ou saem.

Quando duas pessoas falam ao mesmo tempo, os dois trechos ficam sobrepostos: nada separa o áudio delas.
"""

import hashlib
import importlib.util
import os
import tarfile
import wave
from collections.abc import Callable
from pathlib import Path

from esteira.caminhos import AUTOMACAO
from esteira.rede import baixar_url
from esteira.vozes import ErroVozes

TAXA = 16000
MODELOS = AUTOMACAO / "modelos"
VERSOES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
PASTA_SEGMENTACAO = "sherpa-onnx-pyannote-segmentation-3-0"
MODELO_SEGMENTACAO = "pyannote_segmentation_3_0.onnx"  # MIT, Copyright 2022 CNRS
URL_SEGMENTACAO = f"{VERSOES}/speaker-segmentation-models/{PASTA_SEGMENTACAO}.tar.bz2"
SHA_PACOTE = "24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488"
SHA_SEGMENTACAO = "220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079"
MODELO_ASSINATURA = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"  # Apache-2.0, 3D-Speaker
URL_ASSINATURA = f"{VERSOES}/speaker-recongition-models/{MODELO_ASSINATURA}"  # "recongition" é o nome da versão deles
SHA_ASSINATURA = "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"

PASSO_DA_JANELA = 0.5  # as janelas de 10 s andam 5 s; o padrão do sherpa (1 s) custa 4 vezes mais e muda pouco
PEDACO = 1.5
MAXIMO_DE_PEDACOS = 5000  # cabem 2 h de fala em pedaços de 1,5 s; acima disso, o pedaço cresce
SEMELHANCA_PEDACO = 0.5  # primeira junção: cosseno médio entre os pedaços de dois grupos; na dúvida, separa
# Medido num programa com três mulheres e um homem no mesmo estúdio: com 8 s ou mais, a mesma voz deu de 0,82 a 0,99, e
# vozes diferentes, no máximo 0,76. Com 1 s, a mesma voz chega a 0,24: pouco áudio só serve para escolher a mais parecida.
VOZ_FIRME = 8.0  # segundos de áudio para uma voz se sustentar sozinha
SEMELHANCA_VOZ = 0.79  # duas vozes firmes a partir daqui são a mesma pessoa
SEMELHANCA_MEDIA = 0.6  # quem falou menos que VOZ_FIRME só é outra pessoa abaixo disso
SEMELHANCA_CURTA = 0.25  # um pedaço de 1,5 s abaixo disso é riso ou barulho, de ninguém
FALA_SEGUIDA = 4.5  # segundos sem parar que uma pessoa fala pelo menos uma vez; as sobras medidas foram até 4,0
TURNO_MINIMO = 0.25
EMENDA = 0.35  # a mesma pessoa depois de uma pausa até aqui: o mesmo turno
AMOSTRA_MAXIMA = 30  # segundos de uma voz bastam para medi-la

Turno = tuple[float, float, int]
MENSAGEM_SEM_PACOTE = 'instale o extra vozes-locais: python -m pip install -e ".[vozes-locais]"'


def disponivel() -> bool:
    return importlib.util.find_spec("sherpa_onnx") is not None


# --- modelos -----------------------------------------------------------------------------------------------------


def _sha256(arquivo: Path) -> str:
    with open(arquivo, "rb") as aberto:
        return hashlib.file_digest(aberto, "sha256").hexdigest()


def baixar_conferido(url: str, destino: Path, sha: str, baixar: Callable[[str, Path], None] = baixar_url) -> None:
    baixar(url, destino)
    if _sha256(destino) != sha:
        raise ErroVozes(f"o arquivo baixado de {url} não é o esperado (SHA-256 diferente): nada foi usado")


def faltando(pasta: Path | None = None) -> list[str]:
    """Os modelos que ainda não estão em modelos/."""
    pasta = Path(pasta or MODELOS)
    return [nome for nome in (MODELO_SEGMENTACAO, MODELO_ASSINATURA) if not (pasta / nome).is_file()]


def garantir_modelos(
    pasta: Path | None = None, baixar: Callable[[str, Path], None] = baixar_url, avisar: Callable[[str], None] = print
) -> tuple[Path, Path]:
    """(segmentação, assinatura de voz) em modelos/. O que falta vem do GitHub do sherpa-onnx, conferido por SHA-256."""
    pasta = Path(pasta or MODELOS)
    segmentacao, assinatura = pasta / MODELO_SEGMENTACAO, pasta / MODELO_ASSINATURA
    ausentes = faltando(pasta)
    if not ausentes:
        return segmentacao, assinatura
    avisar("Baixando os modelos de separação de vozes (35 MB, uma vez só)...")
    pasta.mkdir(parents=True, exist_ok=True)
    pacote, solto = (pasta / f"vozes-{os.getpid()}-{parte}.tmp" for parte in ("pacote", "modelo"))
    try:
        if MODELO_SEGMENTACAO in ausentes:
            baixar_conferido(URL_SEGMENTACAO, pacote, SHA_PACOTE, baixar)
            with tarfile.open(pacote, "r:bz2") as aberto:  # só o arquivo que interessa, com nome nosso
                solto.write_bytes(aberto.extractfile(f"{PASTA_SEGMENTACAO}/model.onnx").read())
            if _sha256(solto) != SHA_SEGMENTACAO:
                raise ErroVozes(f"{MODELO_SEGMENTACAO}: SHA-256 diferente do esperado")
            solto.replace(segmentacao)
        if MODELO_ASSINATURA in ausentes:
            baixar_conferido(URL_ASSINATURA, solto, SHA_ASSINATURA, baixar)
            solto.replace(assinatura)
    except OSError as erro:
        raise ErroVozes(f"não consegui baixar os modelos de separação de vozes: {erro}") from None
    finally:
        pacote.unlink(missing_ok=True)
        solto.unlink(missing_ok=True)
    return segmentacao, assinatura


# --- agrupar -----------------------------------------------------------------------------------------------------


def em_pedacos(turnos: list[tuple[float, float]], tamanho: float) -> list[Turno]:
    """Cada turno em pedaços iguais de mais ou menos `tamanho`: (início, fim, índice do turno)."""
    pedacos = []
    for i, (inicio, fim) in enumerate(turnos):
        quantos = max(1, round((fim - inicio) / tamanho))
        passo = (fim - inicio) / quantos
        pedacos += [(inicio + k * passo, inicio + (k + 1) * passo, i) for k in range(quantos)]
    return pedacos


def agrupar(assinaturas, semelhanca: float = SEMELHANCA_PEDACO):
    """Junta os vetores mais parecidos (cosseno médio) até nenhum par de grupos chegar a `semelhanca`.

    Guarda o melhor par de cada linha em vez de varrer a matriz inteira a cada junção: 5.000 pedaços (2 h de fala) em
    segundos, não em minutos."""
    import numpy as np

    n = len(assinaturas)
    rotulos = np.arange(n)
    if n < 2:
        return rotulos
    s = np.asarray(assinaturas @ assinaturas.T, np.float32)
    np.fill_diagonal(s, -np.inf)
    tamanho = np.ones(n, np.float32)
    par = s.argmax(axis=1)
    valor = s[np.arange(n), par]
    for _ in range(n - 1):
        i = int(valor.argmax())
        if valor[i] < semelhanca:
            break
        j = int(par[i])
        linha = (s[i] * tamanho[i] + s[j] * tamanho[j]) / (tamanho[i] + tamanho[j])
        linha[i] = linha[j] = -np.inf
        s[i], s[:, i] = linha, linha
        s[j], s[:, j] = -np.inf, -np.inf
        tamanho[i] += tamanho[j]
        rotulos[rotulos == j] = i
        orfas = np.flatnonzero((par == i) | (par == j))
        melhorou = linha > valor
        par[melhorou], valor[melhorou] = i, linha[melhorou]
        for k in {i, *orfas.tolist()} - {j}:
            par[k] = s[k].argmax()
            valor[k] = s[k, par[k]]
        valor[j] = -np.inf
    return rotulos


def _assentar(assinaturas, rotulos, rodadas: int = 3):
    """Cada pedaço vai para o grupo de voz média mais próxima."""
    import numpy as np

    for _ in range(rodadas):
        grupos = np.unique(rotulos)
        centros = np.stack([assinaturas[rotulos == g].mean(axis=0) for g in grupos])
        centros /= np.linalg.norm(centros, axis=1, keepdims=True) + 1e-9
        novos = grupos[np.argmax(assinaturas @ centros.T, axis=1)]
        if (novos == rotulos).all():
            break
        rotulos = novos
    return rotulos


def _alisar(pedacos: list[Turno], rotulos):
    """Um pedaço que discorda dos dois vizinhos do mesmo turno foi mal medido: interrupção chega como turno próprio."""
    saida = rotulos.copy()
    for i in range(1, len(pedacos) - 1):
        if pedacos[i - 1][2] == pedacos[i][2] == pedacos[i + 1][2] and rotulos[i - 1] == rotulos[i + 1]:
            saida[i] = rotulos[i - 1]
    return saida


def sozinhos(turnos: list[Turno]) -> dict[int, list[tuple[float, float]]]:
    """Por voz, as partes dos turnos em que mais ninguém fala: as amostras limpas dela."""
    saida: dict[int, list[tuple[float, float]]] = {v: [] for *_, v in turnos}
    ordenados = sorted(turnos)
    for n, (inicio, fim, voz) in enumerate(ordenados):
        por_cima = []
        for a, b, outra in ordenados[max(0, n - 50):]:  # os turnos são curtos: 50 atrás bastam para achar quem cobre
            if a >= fim:
                break
            if outra != voz and b > inicio:
                por_cima.append((max(a, inicio), min(b, fim)))
        cursor = inicio
        for a, b in sorted(por_cima):
            if a - cursor >= 0.2:
                saida[voz].append((cursor, a))
            cursor = max(cursor, b)
        if fim - cursor >= 0.2:
            saida[voz].append((cursor, fim))
    return saida


def _juntar_iguais(turnos: list[Turno], medir: Callable) -> tuple[list[Turno], dict[int, object], dict[int, float]]:
    """Junta as vozes que, medidas com todo o áudio, são a mesma pessoa: a dupla mais parecida primeiro, medida de novo.

    Devolve os turnos com a voz final, a assinatura e o tempo de fala de cada voz."""
    limpos = sozinhos(turnos)
    tempo = {v: sum(b - a for a, b, w in turnos if w == v) for v in limpos}
    medida = {v: medir(trechos) for v, trechos in limpos.items()}
    destino = {v: v for v in limpos}
    while True:
        firmes = [v for v in limpos if tempo[v] >= VOZ_FIRME and medida[v] is not None]
        pares = [(float(medida[a] @ medida[b]), a, b) for i, a in enumerate(firmes) for b in firmes[i + 1:]]
        semelhanca, a, b = max(pares, default=(-1.0, 0, 0))
        if semelhanca < SEMELHANCA_VOZ:
            break
        fica, sai = (a, b) if tempo[a] >= tempo[b] else (b, a)
        limpos[fica] = sorted(limpos[fica] + limpos.pop(sai))
        tempo[fica] += tempo.pop(sai)
        medida.pop(sai)
        medida[fica] = medir(limpos[fica])
        destino = {v: fica if d == sai else d for v, d in destino.items()}
    return [(a, b, destino[v]) for a, b, v in turnos], medida, tempo


def _pessoas_de_verdade(turnos: list[Turno], medida: dict, tempo: dict[int, float], maximo: int | None) -> list[int]:
    """As vozes que são gente: falaram FALA_SEGUIDA sem parar pelo menos uma vez e não se parecem com outra maior.

    O resto é sobra de riso, de fala por cima e de imitação: soma segundos, mas só em pedaços soltos."""
    seguida = {v: 0.0 for v in tempo}
    for a, b, v in arrumar(turnos):
        seguida[v] = max(seguida[v], b - a)
    por_tempo = sorted((v for v in tempo if medida[v] is not None), key=tempo.get, reverse=True)
    pessoas: list[int] = []
    for voz in por_tempo:
        parecida = max((float(medida[voz] @ medida[p]) for p in pessoas), default=-1.0)
        if seguida[voz] >= FALA_SEGUIDA and (tempo[voz] >= VOZ_FIRME or parecida < SEMELHANCA_MEDIA):
            pessoas.append(voz)
    return (pessoas or por_tempo[:1])[:maximo]


def resolver_vozes(turnos: list[Turno], medidas: list, medir: Callable, pessoas: int | None = None) -> list[Turno]:
    """Do agrupamento bruto às pessoas. `medidas[i]` é a assinatura de `turnos[i]` (None: curto demais para medir);
    `medir(trechos)`, a de vários trechos juntos; `pessoas`, o máximo de vozes.

    Cada pedaço que não é de ninguém vai, sozinho, para a pessoa mais parecida; o que não parece com ninguém sai."""
    import numpy as np

    turnos, medida, tempo = _juntar_iguais(turnos, medir)
    ficam = _pessoas_de_verdade(turnos, medida, tempo, pessoas)
    if not ficam:
        return []
    centros = np.stack([medida[v] for v in ficam])
    saida = []
    for (inicio, fim, voz), assinatura in zip(turnos, medidas):
        if voz not in ficam:
            semelhancas = centros @ assinatura if assinatura is not None else np.zeros(1)
            if semelhancas.max() < SEMELHANCA_CURTA:
                continue
            voz = ficam[int(semelhancas.argmax())]
        saida.append((inicio, fim, voz))
    return saida


def arrumar(turnos: list[Turno]) -> list[Turno]:
    """Emenda os turnos da mesma voz separados por uma pausa curta e tira os que só piscam."""
    saida: list[list] = []
    ultimo: dict[int, list] = {}
    for inicio, fim, voz in sorted(turnos):
        anterior = ultimo.get(voz)
        if anterior and inicio - anterior[1] <= EMENDA:
            anterior[1] = max(anterior[1], fim)
            continue
        ultimo[voz] = [inicio, fim, voz]
        saida.append(ultimo[voz])
    return [(round(a, 2), round(b, 2), v) for a, b, v in saida if b - a >= TURNO_MINIMO]


# --- áudio -------------------------------------------------------------------------------------------------------


def _ler_wav(wav: Path):
    import numpy as np

    with wave.open(str(wav), "rb") as aberto:
        if (aberto.getframerate(), aberto.getnchannels(), aberto.getsampwidth()) != (TAXA, 1, 2):
            raise ErroVozes("o áudio precisa ser WAV mono de 16 bits a 16 kHz")
        return np.frombuffer(aberto.readframes(aberto.getnframes()), np.int16).astype(np.float32) / 32768


def _fios() -> int:
    return max(1, min(4, (os.cpu_count() or 2) // 2))  # acima de 4, quase não acelera


def _turnos_de_fala(audio, segmentacao: Path, assinatura: Path) -> list[tuple[float, float]]:
    """Trechos de fala de uma pessoa só, em ordem. Dois podem se sobrepor, quando duas falam juntas."""
    import sherpa_onnx as s

    pyannote = s.OfflineSpeakerSegmentationPyannoteModelConfig(
        model=str(segmentacao), window_shift_ratio=PASSO_DA_JANELA)
    ajustes = s.OfflineSpeakerDiarizationConfig(
        segmentation=s.OfflineSpeakerSegmentationModelConfig(pyannote=pyannote, num_threads=_fios()),
        embedding=s.SpeakerEmbeddingExtractorConfig(model=str(assinatura), num_threads=_fios()),
        clustering=s.FastClusteringConfig(num_clusters=-1, threshold=0.3),  # divide à vontade: só as bordas ficam
        min_duration_on=TURNO_MINIMO, min_duration_off=0.3)
    if not ajustes.validate():
        raise ErroVozes("os modelos de separação de vozes não abriram: apague-os de modelos/ e rode de novo")
    achados = s.OfflineSpeakerDiarization(ajustes).process(audio).sort_by_start_time()
    return sorted((float(t.start), min(float(t.end), len(audio) / TAXA)) for t in achados)


def _medidor(assinatura: Path):
    import numpy as np
    import sherpa_onnx as s

    extrator = s.SpeakerEmbeddingExtractor(
        s.SpeakerEmbeddingExtractorConfig(model=str(assinatura), num_threads=_fios()))

    def medir(amostras):
        if len(amostras) < TAXA * 0.4:
            return None
        fluxo = extrator.create_stream()
        fluxo.accept_waveform(TAXA, amostras[:TAXA * AMOSTRA_MAXIMA])
        fluxo.input_finished()
        vetor = np.array(extrator.compute(fluxo), np.float32)
        norma = float(np.linalg.norm(vetor))
        return vetor / norma if norma > 0 else None

    return medir


def diarizar(
    audio, turnos: list[tuple[float, float]], medir: Callable, pessoas: int | None = None
) -> list[Turno]:
    """De quem é cada turno. `medir(amostras)` devolve a assinatura da voz daquele áudio, ou None."""
    import numpy as np

    fala = sum(b - a for a, b in turnos)
    pedacos = em_pedacos(turnos, max(PEDACO, fala / MAXIMO_DE_PEDACOS))
    medidas = [medir(audio[int(a * TAXA):int(b * TAXA)]) for a, b, _ in pedacos]
    conhecidos = [i for i, m in enumerate(medidas) if m is not None]
    if not conhecidos:
        return []
    assinaturas = np.stack([medidas[i] for i in conhecidos])
    achados = _assentar(assinaturas, agrupar(assinaturas))
    posicoes = np.abs(np.arange(len(pedacos))[:, None] - np.array(conhecidos)[None, :]).argmin(axis=1)
    rotulos = _alisar(pedacos, achados[posicoes])  # curto demais para medir: a voz do pedaço medido mais perto

    def medir_trechos(trechos: list[tuple[float, float]]):
        partes = [audio[int(a * TAXA):int(b * TAXA)] for a, b in trechos]
        return medir(np.concatenate(partes)) if partes else None

    brutos = [(a, b, int(r)) for (a, b, _), r in zip(pedacos, rotulos)]
    return arrumar(resolver_vozes(brutos, medidas, medir_trechos, pessoas))


def criar_diarizador(
    avisar: Callable[[str], None] = print,
) -> Callable[[Path, int | None], list[tuple[float, float, str]]]:
    if not disponivel():
        raise ErroVozes(MENSAGEM_SEM_PACOTE)
    segmentacao, assinatura = garantir_modelos(avisar=avisar)

    def separar(wav: Path, pessoas: int | None = None) -> list[tuple[float, float, str]]:
        audio = _ler_wav(wav)
        turnos = _turnos_de_fala(audio, segmentacao, assinatura)
        return [(a, b, f"voz {v}") for a, b, v in diarizar(audio, turnos, _medidor(assinatura), pessoas)]

    return separar
