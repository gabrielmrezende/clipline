"""`clipline parecidas <imagem ou "palavras"> <pasta>`: as fotos e os vídeos da pasta mais parecidos com uma imagem, ou com o
que as palavras dizem.

O modelo é o SigLIP 2 (Google, Apache-2.0), que entende dezenas de idiomas, rodado neste computador: nada é enviado. O que já
foi visto fica guardado, e a segunda busca na mesma pasta é imediata."""

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from esteira import caminhos, downloads
from esteira.downloads import Arquivo
from esteira.midia import ErroMidia

PASTA = caminhos.AUTOMACAO / "modelos" / "siglip2-base-patch16-224"
MEMORIA = caminhos.AUTOMACAO / ".cache" / "parecidas"
ORIGEM = "https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX/resolve/dedd1e35000301332db9d8d769b3c0f9d5af72ad"
IMAGEM = Arquivo(f"{ORIGEM}/onnx/vision_model_int8.onnx", PASTA / "imagem.onnx",
                 "0dd31785a2713f1113ef2272472165c69d580473dae38d7b47568ac587795e70", 94_553_333)
TEXTO = Arquivo(f"{ORIGEM}/onnx/text_model_int8.onnx", PASTA / "texto.onnx",
                "3a0603d3a00c05a80a6ded4743c16aaac7b1e62cdcc7e362e7ce418659b96400", 283_438_275)
PALAVRAS = Arquivo(f"{ORIGEM}/tokenizer.json", PASTA / "tokenizer.json",
                   "cb9140fae3ac5122c972d37adf83e1248471a38147ad76f8215c8872c6fd8322", 34_363_039)
LADO, TAMANHO_DO_TEXTO = 224, 64
FOTOS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEOS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
QUADROS_DO_VIDEO = (0.15, 0.5, 0.85)
LOTE = 8
MAXIMO = 5000  # arquivos por pasta


@dataclass(frozen=True)
class Parecida:
    arquivo: str
    semelhanca: float  # de -1 a 1; entre palavras e imagem, 0,1 já é bom. Só serve para comparar na mesma busca
    segundo: float | None = None  # em que ponto do vídeo


def pronto(texto: bool = True) -> bool:
    return all(a.pronto for a in ((IMAGEM, TEXTO, PALAVRAS) if texto else (IMAGEM,)))


def garantir(texto: bool, avisar: Callable[[str], None] = lambda t: None) -> None:
    for arquivo in (IMAGEM, TEXTO, PALAVRAS) if texto else (IMAGEM,):
        if not arquivo.pronto:
            avisar(f"Baixando {arquivo.destino.name} ({downloads.por_extenso(arquivo.bytes)}, uma vez só)...")
            arquivo.destino.parent.mkdir(parents=True, exist_ok=True)
            downloads.baixar(arquivo, lambda veio, total: None)


@lru_cache(maxsize=2)
def _sessao(arquivo: Path):
    import onnxruntime

    return onnxruntime.InferenceSession(str(arquivo), providers=["CPUExecutionProvider"])


def _unitarios(saida):
    import numpy as np

    return saida / np.maximum(np.linalg.norm(saida, axis=1, keepdims=True), 1e-9)


def das_imagens(imagens: Sequence):
    """Um vetor por imagem (BGR ou BGRA, uint8)."""
    import cv2
    import numpy as np

    prontas = []
    for imagem in imagens:
        if imagem.ndim == 2:
            imagem = cv2.cvtColor(imagem, cv2.COLOR_GRAY2BGR)
        if imagem.shape[2] == 4:  # o transparente vira branco
            alfa = imagem[..., 3:].astype(np.float32) / 255
            imagem = (imagem[..., :3] * alfa + 255 * (1 - alfa)).astype(np.uint8)
        jeito = cv2.INTER_AREA if min(imagem.shape[:2]) > LADO else cv2.INTER_LINEAR
        menor = cv2.cvtColor(cv2.resize(imagem, (LADO, LADO), interpolation=jeito), cv2.COLOR_BGR2RGB)
        prontas.append((menor.astype(np.float32) / 127.5 - 1).transpose(2, 0, 1))
    sessao = _sessao(IMAGEM.destino)
    partes = [sessao.run(["pooler_output"], {"pixel_values": np.stack(prontas[i:i + LOTE])})[0] for i in range(0, len(prontas), LOTE)]
    return _unitarios(np.concatenate(partes))


def do_texto(texto: str):
    import numpy as np
    from tokenizers import Tokenizer

    palavras = Tokenizer.from_file(str(PALAVRAS.destino))
    palavras.no_padding()
    numeros = palavras.encode(" ".join(texto.lower().split())).ids
    numeros = numeros if len(numeros) <= TAMANHO_DO_TEXTO else [*numeros[:TAMANHO_DO_TEXTO - 1], numeros[-1]]
    entrada = np.array([numeros + [0] * (TAMANHO_DO_TEXTO - len(numeros))], np.int64)
    return _unitarios(_sessao(TEXTO.destino).run(["pooler_output"], {"input_ids": entrada})[0])[0]


def _abrir(arquivo: Path) -> list[tuple[float | None, object]]:
    """[(segundo, imagem)]. Pelos bytes: o OpenCV do Windows não abre caminho com acento."""
    import cv2
    import numpy as np

    if arquivo.suffix.lower() in FOTOS:
        imagem = cv2.imdecode(np.frombuffer(arquivo.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
        return [(None, imagem if imagem.dtype == np.uint8 else cv2.convertScaleAbs(imagem, alpha=1 / 257))] if imagem is not None else []
    from esteira.midia import sondar, som_cru

    saida = []
    duracao = sondar(arquivo).duracao
    for parte in QUADROS_DO_VIDEO:
        t = round(duracao * parte, 2)
        cru = som_cru(["-ss", f"{t:.2f}", "-i", str(arquivo), "-frames:v", "1", "-vf", f"scale={LADO}:{LADO}", "-pix_fmt", "bgr24",
                       "-f", "rawvideo", "-"])
        if len(cru) >= LADO * LADO * 3:
            saida.append((t, np.frombuffer(cru[:LADO * LADO * 3], np.uint8).reshape(LADO, LADO, 3)))
    return saida


def _marca(arquivo: Path) -> str:
    dados = arquivo.stat()
    return f"{dados.st_size}-{dados.st_mtime_ns}"


def _vetores_da_pasta(pasta: Path, avisar: Callable[[str], None]) -> tuple[list[tuple[str, float | None]], object]:
    """(o que cada linha é, os vetores). Só abre o que mudou desde a última vez."""
    import numpy as np

    pasta = pasta.resolve()
    arquivos = sorted(p for p in pasta.rglob("*") if p.is_file() and p.suffix.lower() in FOTOS | VIDEOS)[:MAXIMO]
    if not arquivos:
        raise ErroMidia(f"não há fotos nem vídeos em {pasta}")
    base = MEMORIA / f"{hashlib.sha256(str(pasta).casefold().encode('utf-8')).hexdigest()[:16]}"
    guardado: dict[str, dict] = {}
    if base.with_suffix(".json").is_file() and base.with_suffix(".npy").is_file():
        try:
            fichas, vetores = json.loads(base.with_suffix(".json").read_text("utf-8")), np.load(base.with_suffix(".npy"))
            guardado = {nome: {"marca": f["marca"], "tempos": f["tempos"], "vetores": vetores[f["de"]:f["de"] + len(f["tempos"])]}
                        for nome, f in fichas.items()}
        except (OSError, ValueError, KeyError, TypeError):
            guardado = {}  # memória estragada: mede de novo
    novos, tudo = 0, {}
    for arquivo in arquivos:
        nome, marca = arquivo.relative_to(pasta).as_posix(), _marca(arquivo)
        if (ficha := guardado.get(nome)) and ficha["marca"] == marca:
            tudo[nome] = ficha
            continue
        try:
            vistas = _abrir(arquivo)
        except (OSError, ErroMidia):
            vistas = []
        novos += 1
        if novos % 50 == 0:
            avisar(f"  {novos} arquivos vistos")
        tudo[nome] = {"marca": marca, "tempos": [t for t, _ in vistas],
                      "vetores": das_imagens([i for _, i in vistas]) if vistas else np.zeros((0, 768), np.float32)}
    linhas, fichas, partes, de = [], {}, [], 0
    for nome, ficha in tudo.items():
        fichas[nome] = {"marca": ficha["marca"], "tempos": ficha["tempos"], "de": de}
        linhas += [(nome, t) for t in ficha["tempos"]]
        partes.append(ficha["vetores"])
        de += len(ficha["tempos"])
    vetores = np.concatenate(partes).astype(np.float32)
    if novos or len(tudo) != len(guardado):
        MEMORIA.mkdir(parents=True, exist_ok=True)
        np.save(base.with_suffix(".npy"), vetores)
        caminhos.gravar_atomico(base.with_suffix(".json"), json.dumps(fichas, ensure_ascii=False) + "\n", newline="\n")
    return linhas, vetores


def procurar(alvo: str, pasta: Path, quantas: int = 10, avisar: Callable[[str], None] = lambda t: None) -> list[Parecida]:
    """`alvo`: o caminho de uma imagem ou palavras. Cada arquivo aparece uma vez, no ponto em que mais se parece."""
    pasta, imagem = Path(pasta), Path(alvo)
    if not pasta.is_dir():
        raise ErroMidia(f"não achei a pasta {pasta}")
    try:
        e_imagem = imagem.is_file() and imagem.suffix.lower() in FOTOS | VIDEOS
    except OSError:  # texto que não serve de caminho
        e_imagem = False
    garantir(not e_imagem, avisar)
    if e_imagem:
        vistas = _abrir(imagem)
        if not vistas:
            raise ErroMidia(f"não consegui abrir {imagem.name}")
        referencia = _unitarios(das_imagens([i for _, i in vistas]).mean(axis=0, keepdims=True))[0]
    else:
        referencia = do_texto(alvo)
    linhas, vetores = _vetores_da_pasta(pasta, avisar)
    notas = vetores @ referencia
    proprio = imagem.resolve() if e_imagem else None
    melhores: dict[str, Parecida] = {}
    for i in notas.argsort()[::-1]:
        nome, tempo = linhas[i]
        if nome not in melhores and (pasta / nome).resolve() != proprio:
            melhores[nome] = Parecida(nome, round(float(notas[i]), 3), tempo)
            if len(melhores) >= quantas:
                break
    return list(melhores.values())


def em_ordem(texto: str, imagens: Sequence) -> list[int]:
    """Os índices das imagens, da que mais combina com o texto para a que menos combina. Só com o modelo já baixado."""
    return [int(i) for i in (das_imagens(imagens) @ do_texto(texto)).argsort()[::-1]]


def do_terminal(args) -> int:
    import sys

    achadas = procurar(args.alvo, Path(args.pasta), args.quantas, lambda t: print(t, file=sys.stderr, flush=True))
    if args.json:
        print(json.dumps([asdict(a) for a in achadas], ensure_ascii=False, indent=2))
        return 0
    for n, a in enumerate(achadas, 1):
        print(f"{n:2}. {a.arquivo}" + (f" (aos {a.segundo:.0f} s)" if a.segundo is not None else "") + f"  {a.semelhanca:.2f}")
    return 0
