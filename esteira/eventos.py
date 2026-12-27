"""`clipline sons <arquivo>`: onde há risada, aplauso, grito e música num vídeo. Também `[transcricao] sons`, que conta isso a
quem escolhe os cortes: a plateia que ri marca um trecho melhor do que qualquer palpite.

O modelo é o Zipformer de sons do projeto k2-fsa (Apache-2.0, 27 MB), rodado neste computador pelo sherpa-onnx."""

import json
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from esteira import caminhos, downloads
from esteira.downloads import Arquivo
from esteira.midia import ErroMidia, som_cru
from esteira.vozes import ErroVozes
from esteira.vozes_locais import MODELOS, disponivel

ORIGEM = ("https://huggingface.co/k2-fsa/sherpa-onnx-zipformer-small-audio-tagging-2024-04-15/resolve/"
          "c24f9d0fdf7d0b8c0c4f9733aa0cac51fda10c95")
PASTA = Path(MODELOS) / "sons-zipformer"
MODELO = Arquivo(f"{ORIGEM}/model.int8.onnx", PASTA / "model.int8.onnx",
                 "69304b8a1b96bbe6b7d16c24079f0732c65faf3568a14cb82a8238c709afe76c", 27_038_066)
NOMES = Arquivo(f"{ORIGEM}/class_labels_indices.csv", PASTA / "class_labels_indices.csv",
                "cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429", 14_675)
ARQUIVO = "sons.json"  # em transcricao/, ao lado das palavras
TAXA = 16000
JANELA, PASSO = 4.0, 2.0  # segundos ouvidos por vez, e de quanto em quanto
BLOCO = 600.0  # segundos lidos do arquivo por vez
# O que cada tipo junta, pelos números das classes do AudioSet, e a nota de 0 a 1 que basta para valer.
TIPOS: dict[str, tuple[frozenset[int], float]] = {
    "risada": (frozenset({16, 18, 19, 20, 21}), 0.30),
    "aplauso": (frozenset({63, 66, 67}), 0.30),
    "grito": (frozenset({8, 11, 12, 14}), 0.35),
    "musica": (frozenset({137, 138, 27, 267, 268, 269, 270}), 0.45),
}


@dataclass(frozen=True)
class Evento:
    tipo: str
    de: float
    ate: float
    nota: float  # de 0 a 1: a certeza do modelo no ponto mais forte


def pronto() -> bool:
    return disponivel() and MODELO.pronto and NOMES.pronto


def garantir(avisar: Callable[[str], None] = lambda t: None) -> None:
    if not disponivel():
        raise ErroVozes("falta o pacote que ouve os sons. Rode: clipline preparar, ou pip install \".[vozes-locais]\"")
    for arquivo in (NOMES, MODELO):
        if not arquivo.pronto:
            avisar(f"Baixando {arquivo.destino.name} ({downloads.por_extenso(arquivo.bytes)}, uma vez só)...")
            arquivo.destino.parent.mkdir(parents=True, exist_ok=True)
            downloads.baixar(arquivo, lambda veio, total: None)


def criar_ouvinte() -> Callable[[np.ndarray], dict[int, float]]:
    """Uma função que recebe o som mono a 16 kHz e devolve a nota de cada classe."""
    import sherpa_onnx as s

    modelo = s.AudioTaggingModelConfig(zipformer=s.OfflineZipformerAudioTaggingModelConfig(model=str(MODELO.destino)),
                                       num_threads=2, provider="cpu")
    motor = s.AudioTagging(s.AudioTaggingConfig(model=modelo, labels=str(NOMES.destino), top_k=40))

    def ouvir(som: np.ndarray) -> dict[int, float]:
        fluxo = motor.create_stream()
        fluxo.accept_waveform(TAXA, som)
        return {e.index: float(e.prob) for e in motor.compute(fluxo)}

    return ouvir


def juntar(notas: list[tuple[float, float, dict[int, float]]]) -> list[Evento]:
    """Das janelas aos trechos: as vizinhas em que o mesmo som passa da nota viram um evento só."""
    saida = []
    for tipo, (classes, basta) in TIPOS.items():
        aberto: Evento | None = None
        for de, ate, classe in notas:
            nota = max((classe.get(c, 0.0) for c in classes), default=0.0)
            if nota < basta:
                continue
            if aberto and de <= aberto.ate + PASSO:
                aberto = Evento(tipo, aberto.de, ate, max(aberto.nota, nota))
                continue
            if aberto:
                saida.append(aberto)
            aberto = Evento(tipo, de, ate, nota)
        if aberto:
            saida.append(aberto)
    return sorted((Evento(e.tipo, round(e.de, 1), round(e.ate, 1), round(e.nota, 2)) for e in saida), key=lambda e: (e.de, e.tipo))


def ouvir(arquivo: Path, avisar: Callable[[str], None] = lambda t: None, criar=criar_ouvinte) -> list[Evento]:
    """Os sons do arquivo inteiro. O silêncio nem chega ao modelo."""
    from esteira.estudio.quadros import medir

    medidas = medir(Path(arquivo))
    if not medidas.tem_som:
        raise ErroMidia(f"{Path(arquivo).name} não tem som")
    ouvinte, notas, inicio = criar(), [], 0.0
    while inicio < medidas.duracao:
        cru = som_cru(["-ss", f"{inicio:.3f}", "-t", f"{BLOCO + JANELA - PASSO:.3f}", "-i", str(arquivo), "-vn", "-ac", "1",
                       "-ar", str(TAXA), "-f", "f32le", "-"])
        som = np.frombuffer(cru, np.float32)
        for k in range(int(BLOCO / PASSO)):
            pedaco = som[int(k * PASSO * TAXA):int((k * PASSO + JANELA) * TAXA)]
            if len(pedaco) < TAXA:
                break
            if float(np.sqrt(np.mean(pedaco ** 2))) > 0.002:
                de = inicio + k * PASSO
                notas.append((de, de + len(pedaco) / TAXA, ouvinte(pedaco)))
        inicio += BLOCO
        avisar(f"  ouvido até {min(inicio, medidas.duracao) / 60:.0f} de {medidas.duracao / 60:.0f} min")
    return juntar(notas)


# --- no episódio -------------------------------------------------------------------------------------------------


def do_episodio(video: Path, pasta: Path, avisar: Callable[[str], None] = lambda t: None) -> list[Evento]:
    """Ouve uma vez e guarda em transcricao/sons.json; da segunda em diante, só lê."""
    destino = caminhos.garantir_escrita(Path(pasta) / "transcricao" / ARQUIVO, base_extra=Path(pasta))
    if destino.is_file():
        return ler(pasta)
    garantir(avisar)
    achados = ouvir(video, avisar)
    texto = json.dumps({"versao": 1, "sons": [asdict(e) for e in achados]}, ensure_ascii=False, indent=1) + "\n"
    caminhos.gravar_atomico(destino, texto, newline="\n")
    return achados


def ler(pasta: Path) -> list[Evento]:
    """Vazio se ninguém ouviu ainda, ou se o arquivo estragou: é só uma ajuda."""
    try:
        dados = json.loads((Path(pasta) / "transcricao" / ARQUIVO).read_text("utf-8"))
        return [Evento(str(e["tipo"]), float(e["de"]), float(e["ate"]), float(e["nota"])) for e in dados["sons"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def para_o_agente(pasta: Path, maximo: int = 60) -> str:
    """As reações da plateia, uma por linha, das mais fortes; na ordem do episódio. A música fica de fora: não é reação."""
    reacoes = sorted((e for e in ler(pasta) if e.tipo != "musica"), key=lambda e: -e.nota)[:maximo]
    return "\n".join(f"{e.de:.0f} a {e.ate:.0f} s: {e.tipo}" for e in sorted(reacoes, key=lambda e: e.de))


def do_terminal(args) -> int:
    arquivo = Path(args.arquivo)
    if not arquivo.is_file():
        print(f"Erro: não achei {arquivo}", file=sys.stderr)
        return 1
    try:
        def avisar(texto: str) -> None:
            print(texto, file=sys.stderr, flush=True)

        garantir(avisar)
        achados = ouvir(arquivo, avisar)
    except (ErroMidia, ErroVozes) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    if args.tipo:
        achados = [e for e in achados if e.tipo == args.tipo]
    if args.json:
        print(json.dumps([asdict(e) for e in achados], ensure_ascii=False, indent=2))
        return 0
    for e in achados:
        print(f"{int(e.de // 60):3}:{e.de % 60:04.1f} a {int(e.ate // 60)}:{e.ate % 60:04.1f}  {e.tipo:8} {e.nota:.2f}")
    if not achados:
        print("Nenhum desses sons apareceu com certeza suficiente.")
    return 0


__all__ = ["Evento", "TIPOS", "do_episodio", "garantir", "ler", "ouvir", "para_o_agente", "pronto"]
