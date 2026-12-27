"""`clipline separar <arquivo>`: a voz de um lado e a música do outro, de um som já misturado. Também `[voz] tirar_musica`.

O modelo é o Spleeter de duas faixas (Deezer, MIT), rodado aqui mesmo pelo sherpa-onnx, o pacote que já separa quem fala.
O arquivo original nunca muda. Separar não dá direito de uso: a música tirada continua sendo de quem a fez."""

import hashlib
import json
import os
import sys
import tarfile
import wave
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np

from esteira import caminhos
from esteira.estudio.quadros import medir
from esteira.midia import ErroMidia, som_cru
from esteira.vozes import ErroVozes
from esteira.vozes_locais import MODELOS, VERSOES, _sha256, baixar_conferido, disponivel

TAXA = 44100  # a do modelo
PACOTE = "sherpa-onnx-spleeter-2stems-fp16"
URL = f"{VERSOES}/source-separation-models/{PACOTE}.tar.bz2"
SHA_PACOTE = "d54561979bd2e08a51e7dbd99ac36bb47564e089eefd403636dbca93e811bba2"
ARQUIVOS = {
    "vocals.fp16.onnx": "24cef84aedcd1fe87c0b743ef3370ad34dc1fabf6c9014d6128a75a538c7b668",
    "accompaniment.fp16.onnx": "d14cea55793cc531a5875f5f4da08207d1c5ab9292e8e0099a104eecb014fcc0",
}
BLOCO = 40.0  # segundos por vez: um episódio inteiro de uma vez não cabe na memória
BORDA = 1.0  # segundos de silêncio em volta de cada bloco: o modelo estoura no primeiro e no último instante
EMENDA = 1.0  # segundos em comum entre dois blocos, para a troca não estalar
HA_MUSICA = -32.0  # dB do fundo em relação à voz; abaixo disso não há o que tirar, e a voz original soa melhor

Separador = Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]]


def garantir_modelos(pasta: Path | None = None, avisar: Callable[[str], None] = lambda texto: None) -> list[Path]:
    destino = Path(pasta or MODELOS) / PACOTE
    prontos = [destino / nome for nome in ARQUIVOS]
    if all(p.is_file() for p in prontos):
        return prontos
    avisar("Baixando o modelo que separa a voz da música (35 MB, uma vez só)...")
    destino.mkdir(parents=True, exist_ok=True)
    pacote = destino / f"pacote-{os.getpid()}.tmp"
    try:
        baixar_conferido(URL, pacote, SHA_PACOTE)
        with tarfile.open(pacote, "r:bz2") as aberto:
            for nome, sha in ARQUIVOS.items():
                solto = destino / f"{nome}.{os.getpid()}.tmp"
                solto.write_bytes(aberto.extractfile(f"{PACOTE}/{nome}").read())
                if _sha256(solto) != sha:
                    solto.unlink(missing_ok=True)
                    raise ErroVozes(f"{nome}: SHA-256 diferente do esperado, nada foi usado")
                solto.replace(destino / nome)
    except OSError as erro:
        raise ErroVozes(f"não consegui baixar o modelo que separa a voz da música: {erro}") from None
    finally:
        pacote.unlink(missing_ok=True)
    return prontos


def criar_separador(pasta: Path | None = None, avisar: Callable[[str], None] = lambda texto: None) -> Separador:
    """Uma função que recebe o som (2, amostras) e devolve (voz, fundo), do mesmo tamanho."""
    if not disponivel():
        raise ErroVozes("falta o pacote que separa os sons: rode clipline preparar")
    voz, fundo = garantir_modelos(pasta, avisar)
    import sherpa_onnx as s

    if not hasattr(s, "OfflineSourceSeparation"):
        raise ErroVozes('o sherpa-onnx deste computador é antigo: rode python -m pip install -U "sherpa-onnx>=2.0.4,<3"')
    motor = s.OfflineSourceSeparation(s.OfflineSourceSeparationConfig(model=s.OfflineSourceSeparationModelConfig(
        spleeter=s.OfflineSourceSeparationSpleeterModelConfig(vocals=str(voz), accompaniment=str(fundo)),
        num_threads=min(4, os.cpu_count() or 1), provider="cpu")))

    borda = round(BORDA * TAXA)

    def do_tamanho(som: np.ndarray, amostras: int) -> np.ndarray:
        som = np.asarray(som, np.float32)[:, borda:borda + amostras]
        return np.pad(som, ((0, 0), (0, amostras - som.shape[1])))

    def separador(som: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        com_borda = np.ascontiguousarray(np.pad(som, ((0, 0), (borda, borda))), np.float32)
        partes = motor.process(sample_rate=TAXA, samples=com_borda).stems
        return do_tamanho(partes[0].data, som.shape[1]), do_tamanho(partes[1].data, som.shape[1])

    return separador


def _ler(arquivo: Path, de: float, segundos: float, filtro: str = "") -> np.ndarray:
    cru = som_cru(["-ss", f"{de:.3f}", "-t", f"{segundos:.3f}", "-i", str(arquivo), "-vn", "-af",
                   f"aresample={TAXA},aformat=channel_layouts=stereo{',' + filtro if filtro else ''}", "-ac", "2", "-f", "f32le", "-"])
    return np.frombuffer(cru, np.float32).reshape(-1, 2).T


def _blocos(arquivo: Path, inicio: float, fim: float, separador: Separador, filtro: str) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """(voz, fundo) em pedaços que se seguem, com a emenda entre dois blocos já misturada."""
    emenda = round(EMENDA * TAXA)
    subida = np.linspace(0, 1, emenda, dtype=np.float32)
    guardado: tuple[np.ndarray, np.ndarray] | None = None
    de = inicio
    while de < fim - 0.02:
        ultimo = de + BLOCO + EMENDA >= fim
        som = _ler(arquivo, de, min(BLOCO + EMENDA, fim - de), filtro)
        if not som.shape[1]:
            break
        partes = separador(som)
        if guardado is not None:
            n = min(emenda, som.shape[1])
            for parte, antes in zip(partes, guardado):
                parte[:, :n] = parte[:, :n] * subida[:n] + antes[:, :n] * (1 - subida[:n])
        if ultimo or som.shape[1] <= emenda:
            yield partes
            return
        guardado = tuple(p[:, -emenda:].copy() for p in partes)
        yield tuple(p[:, :-emenda] for p in partes)
        de += (som.shape[1] - emenda) / TAXA
    if guardado is not None:
        yield guardado


def _abrir_wav(destino: Path) -> wave.Wave_write:
    arquivo = wave.open(str(destino), "wb")
    arquivo.setnchannels(2)
    arquivo.setsampwidth(2)
    arquivo.setframerate(TAXA)
    return arquivo


def _inteiros(som: np.ndarray) -> bytes:
    return (np.clip(som.T, -1, 1) * 32767).astype("<i2").tobytes()


def separar(
    arquivo: Path, voz: Path, fundo: Path | None = None, inicio: float = 0.0, fim: float | None = None, filtro: str = "",
    criar: Callable[[], Separador] = criar_separador, progresso: Callable[[float], None] = lambda parte: None,
) -> float:
    """Grava a voz (e o fundo, se pedido) e devolve quantos dB o fundo está em relação à voz."""
    dados = medir(Path(arquivo))
    if not dados.tem_som:
        raise ErroMidia(f"{Path(arquivo).name} não tem som")
    fim = dados.duracao if fim is None else min(fim, dados.duracao)
    separador = criar()
    destinos = [voz] if fundo is None else [voz, fundo]
    soltos = [d.with_name(f"{d.stem}.{os.getpid()}.tmp") for d in destinos]
    energia, feito = [1e-9, 1e-9], 0
    try:
        abertos = [_abrir_wav(s) for s in soltos]
        try:
            for partes in _blocos(Path(arquivo), inicio, fim, separador, filtro):
                for n, parte in enumerate(partes):
                    energia[n] += float((parte.astype(np.float64) ** 2).sum())
                for aberto, parte in zip(abertos, partes):
                    aberto.writeframes(_inteiros(parte))
                feito += partes[0].shape[1]
                progresso(min(1.0, feito / TAXA / max(0.01, fim - inicio)))
        finally:
            for aberto in abertos:
                aberto.close()
        for solto, destino in zip(soltos, destinos):
            solto.replace(destino)
    except OSError as erro:
        raise ErroMidia(f"não consegui gravar o som separado: {erro}") from None
    finally:
        for solto in soltos:
            solto.unlink(missing_ok=True)
    return 10 * float(np.log10(energia[1] / energia[0]))


def so_a_voz(arquivo: Path, pasta: Path, inicio: float = 0.0, fim: float | None = None, filtro: str = "",
             criar: Callable[[], Separador] = criar_separador) -> Path | None:
    """O arquivo só com a voz, guardado em `pasta`; None quando não há música que valha tirar. A segunda vez não separa de novo."""
    arquivo = Path(arquivo)
    dados = arquivo.stat()
    chave = f"{arquivo.name}|{dados.st_size}|{dados.st_mtime_ns}|{inicio:.3f}|{fim or 0:.3f}|{filtro}|{SHA_PACOTE}|{HA_MUSICA}"
    base = Path(pasta) / f"so-a-voz-{hashlib.sha256(chave.encode()).hexdigest()[:12]}"
    destino, decisao = base.with_suffix(".wav"), base.with_suffix(".json")
    if decisao.is_file():
        if not json.loads(decisao.read_text("utf-8"))["musica"]:
            return None
        if destino.is_file():
            return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    fundo = separar(arquivo, destino, None, inicio, fim, filtro, criar)
    tem = fundo > HA_MUSICA
    if not tem:
        destino.unlink(missing_ok=True)
    decisao.write_text(json.dumps({"musica": tem, "fundo_db": round(fundo, 1)}) + "\n", "utf-8")
    return destino if tem else None


def do_terminal(args) -> int:
    arquivo = Path(args.arquivo)
    if not arquivo.is_file():
        raise ErroMidia(f"não achei o arquivo {arquivo}")
    pasta = caminhos.garantir_escrita(Path(args.para)) if args.para else caminhos.PASTAS.estudio / "sons-separados"
    pasta.mkdir(parents=True, exist_ok=True)
    voz, fundo = (pasta / f"{arquivo.stem}-{nome}.wav" for nome in ("voz", "fundo"))
    for destino in (voz, fundo):
        if destino.exists():
            raise ErroMidia(f"{destino} já existe. Apague ou mude de lugar, ou use --para com outra pasta.")

    def dizer(texto: str) -> None:
        print(texto, file=sys.stderr, flush=True)

    passado = 0

    def progresso(parte: float) -> None:
        nonlocal passado
        if (agora := int(parte * 10)) > passado:
            passado = agora
            dizer(f"  {agora * 10}%")

    try:
        db = separar(arquivo, voz, fundo, criar=lambda: criar_separador(avisar=dizer), progresso=progresso)
    except ErroVozes as erro:
        raise ErroMidia(str(erro)) from None
    if args.json:
        print(json.dumps({"voz": str(voz), "fundo": str(fundo), "fundo_db": round(db, 1)}, ensure_ascii=False, indent=2))
        return 0
    print(f"Voz: {voz}\nFundo: {fundo}")
    if db < HA_MUSICA:
        print("Quase não há fundo neste som: o arquivo original deve soar melhor que a voz separada.")
    return 0
