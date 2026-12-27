"""Os pesos do Whisper (o modelo que transcreve): de onde vêm, onde ficam e como chegam.

O faster-whisper baixa sozinho, mas calado e sem retomar: 3 GB sem sinal de vida, e uma queda começa do zero. Aqui a
versão é fixa (commit, tamanho e SHA-256 de cada arquivo), o progresso aparece e o que já veio fica guardado. Quem já
tem o modelo no cache do Hugging Face usa o de lá, sem baixar de novo.
"""

import os
import sys
from collections.abc import Callable
from pathlib import Path

from esteira.downloads import Arquivo, baixar, por_extenso

LICENCA = "MIT"
_TOKENIZADOR = ("tokenizer.json", 2_203_239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab")
_VOCABULARIO = ("vocabulary.txt", 459_861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913")
# nome no faster-whisper: (repositório, commit, arquivos). Conferidos em 26/12/2026 na API do Hugging Face.
MODELOS = {
    "large-v3": ("Systran/faster-whisper-large-v3", "edaa852ec7e145841d8ffdb056a99866b5f0a478", (
        ("config.json", 2_394, "a9306624f5ec14270a014b647e5c316b6e03a662c369758d1b90697a7b0655b9"),
        ("preprocessor_config.json", 340, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
        ("tokenizer.json", 2_480_617, "6d8cbd7cd0d8d5815e478dac67b85a26bbe77c1f5e0c6d76d1ce2abc0e5f21ca"),
        ("vocabulary.json", 1_068_114, "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1"),
        ("model.bin", 3_087_284_237, "69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1"),
    )),
    "medium": ("Systran/faster-whisper-medium", "08e178d48790749d25932bbc082711ddcfdfbc4f", (
        ("config.json", 2_257, "3622a2ddc41ec0e0fd4e68c13c6830f03b90c38d89aaad184de02c8c642cf807"),
        _TOKENIZADOR, _VOCABULARIO,
        ("model.bin", 1_527_906_378, "9b45e1009dcc4ab601eff815b61d80e60ce3fd8c74c1a14f4a282258286b51ae"),
    )),
    "small": ("Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120", (
        ("config.json", 2_370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
        _TOKENIZADOR, _VOCABULARIO,
        ("model.bin", 483_546_902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    )),
}


def pasta_base() -> Path:
    """Fora do repositório: vale para todos os canais do computador. Segue quem já mudou o cache de disco."""
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]) / "clipline"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "clipline"


def arquivos(nome: str) -> list[Arquivo]:
    repositorio, commit, lista = MODELOS[nome]
    pasta = pasta_base() / f"whisper-{nome}"
    return [Arquivo(f"https://huggingface.co/{repositorio}/resolve/{commit}/{arquivo}", pasta / arquivo, sha256, tamanho)
            for arquivo, tamanho, sha256 in lista]


def _no_cache_do_hugging_face(nome: str) -> Path | None:
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:
        return None
    repositorio, _, lista = MODELOS[nome]
    achados = [try_to_load_from_cache(repositorio, arquivo) for arquivo, _, _ in lista]
    if not all(isinstance(a, str) and Path(a).is_file() for a in achados):
        return None
    return Path(achados[0]).parent


def prontos(nome: str) -> Path | None:
    """A pasta com o modelo inteiro; None: ainda é preciso baixar."""
    if nome not in MODELOS:
        return None
    lista = arquivos(nome)
    if all(a.pronto for a in lista):
        return lista[0].destino.parent
    return _no_cache_do_hugging_face(nome)


def faltam(nome: str) -> int:
    """Quantos bytes ainda é preciso baixar (0: nada)."""
    if nome not in MODELOS or prontos(nome):
        return 0
    return sum(a.bytes for a in arquivos(nome) if not a.pronto)


def garantir(nome: str, avisar: Callable[[int, int], None] = lambda veio, total: None, baixar=baixar) -> str:
    """O que passar ao WhisperModel: a pasta do modelo, baixado se faltava. Nome fora da lista volta como veio."""
    if nome not in MODELOS:
        return nome
    if pasta := prontos(nome):
        return str(pasta)
    lista = arquivos(nome)
    total = sum(a.bytes for a in lista)
    antes = 0
    for arquivo in lista:
        baixar(arquivo, lambda veio, _, antes=antes: avisar(antes + veio, total))
        antes += arquivo.bytes
    return str(lista[0].destino.parent)


def progresso_na_transcricao(nome: str) -> Callable[[int, int], None]:
    """Uma linha a cada 5%, começando pelo nome do passo: é assim que o painel sabe que a linha é para a pessoa."""
    tamanho = por_extenso(sum(a.bytes for a in arquivos(nome))) if nome in MODELOS else ""
    ultimo = -5

    def avisar(veio: int, total: int) -> None:
        nonlocal ultimo
        porcento = veio * 100 // total
        if porcento >= ultimo + 5 or (porcento == 100 and ultimo != 100):
            ultimo = porcento
            print(f"Transcrever a fala: baixando o modelo ({tamanho}, só na primeira vez): {porcento}%",
                  file=sys.stderr, flush=True)

    return avisar
