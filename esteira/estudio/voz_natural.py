"""O motor "natural" da narração: vozes que soam como gente, para quem tem placa NVIDIA. É opcional.

O modelo é o Qwen3-TTS, da Alibaba (código e pesos em Apache 2.0, uso comercial liberado). Ele precisa de torch, que não
se mistura com o ambiente do canal: mora num ambiente próprio, em `.voz-natural/`, fora do git, e é chamado como um
programa à parte (voz_natural_motor.py).

As vozes não são de ninguém. Cada uma nasce de uma descrição escrita (idade, tom, jeito), uma vez, na instalação. O som
que sai dali fica guardado e guia todas as frases: é por isso que a Ana de hoje é a mesma Ana do vídeo que vem.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from esteira.caminhos import VOZ_NATURAL, _trocar
from esteira.downloads import FOLGA, Arquivo, baixar, livre, por_extenso
from esteira.midia import ErroMidia, binario

LICENCA = "Apache 2.0"
PAGINA = "https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base"
PAGINA_QUE_INVENTA = "https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
REGRAS_DE_USO = {
    "pt": "A voz pode ser usada em vídeo comercial. Não a use para enganar nem para se passar por outra pessoa, e "
          "diga no vídeo que a narração foi feita por computador.",
    "en": "You can use the voice in commercial videos. Do not use it to deceive or to impersonate someone, and say "
          "in the video that the narration was made by a computer.",
}
MEMORIA_DA_PLACA = 8_000  # MB

_ORIGEM = f"{PAGINA}/resolve/fd4b254389122332181a7c3db7f27e918eec64e3"
_ARQUIVOS = {  # nome: (tamanho, SHA-256), conferidos com a página do modelo em 27/12/2026
    "config.json": (4_494, "b4f01752d15a488abde3e1ab44723ae4f4b9e68a4037257b098b3737893cc1f9"),
    "generation_config.json": (245, "f1b90b4513f3b34c62851049e2492d7b4c5940daf1276f89c82b8ef04127f3aa"),
    "merges.txt": (1_671_839, "599bab54075088774b1733fde865d5bd747cbcc7a547c5bc12610e874e26f5e3"),
    "preprocessor_config.json": (127, "efdde1022ea9d76928bf7a9cd53139138f5ba2e466e837f08f6105ab1af1c119"),
    "tokenizer_config.json": (7_344, "dc3c31c3bdaedd5016382bb3cbe07323026775ad51f5a4fb564505992ae4a670"),
    "vocab.json": (2_776_833, "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"),
    "speech_tokenizer/config.json": (2_336, "ee65bb901c876664ab8707c487157aa1a6ee57c65969b28fb5ec9dc211e68167"),
    "speech_tokenizer/configuration.json": (76, "6bc26d64eb5024b4d1dab5a52371958b429256d6c9d59787f1f5294a54e0cebd"),
    "speech_tokenizer/preprocessor_config.json": (
        234, "fcb3805e597e786d4067706e602f6688524640f8d3396790e2e09b5942fcbdfb"),
    "speech_tokenizer/model.safetensors": (
        682_293_092, "836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258"),
    "model.safetensors": (3_857_413_744, "38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c"),
}
# O modelo que inventa as vozes só trabalha na instalação e é apagado no fim. O resto dos arquivos dele é igual ao de cima.
_ORIGEM_QUE_INVENTA = f"{PAGINA_QUE_INVENTA}/resolve/5ecdb67327fd37bb2e042aab12ff7391903235d3"
_ARQUIVOS_QUE_INVENTAM = {
    "config.json": (4_421, "aecd2cc4c1fe9edef1cb7ca7c401685a43879ad43f3f9e883f1c6760b61731e0"),
    "model.safetensors": (3_833_402_552, "391e8db219f292c515297cdceeb43e4eae67cdde35fa57e79a6a8a532fca0522"),
}
_TORCH = ("--index-url", "https://download.pytorch.org/whl/cu128", "torch==2.9.1", "torchaudio==2.9.1")
_PACOTES = ("transformers==4.57.3", "accelerate==1.12.0", "librosa==0.11.0", "einops==0.8.2", "safetensors==0.8.0",
            "soundfile==0.14.0", "numpy==2.5.5", "sox==1.5.0", "onnxruntime==1.32.0")
_QWEN = ("--no-deps", "qwen-tts==0.1.1")  # a dependência que falta é a da página de demonstração
TAMANHO_DOS_PACOTES = 3_100_000_000  # o que se baixa; instalados, ocupam 5,3 GB
_NO_DISCO = 5_400_000_000

MOTOR = Path(__file__).with_name("voz_natural_motor.py")
IDIOMAS = {"pt": "Portuguese", "en": "English", "es": "Spanish", "fr": "French"}
REFERENCIA = ("Oi, gente! Hoje eu quero te contar uma coisa que mudou o meu dia a dia. Sabe quando você tenta de tudo, e "
              "nada dá certo? Pois é, foi exatamente assim comigo, até a noite em que eu resolvi fazer diferente.")
# Sem pedir o "tchi" e o "dji", boa parte das vozes sai com sotaque de Portugal.
_SOTAQUE = " Speaks Brazilian Portuguese with a clear Rio de Janeiro accent, saying 'tchi' and 'dji' for ti and di."
SEMENTE = 11
CANDIDATAS = 8  # vozes inventadas de uma vez para cada descrição; fica a de número `qual`
DE_UMA_VEZ = 8  # frases por pedido: é o que faz a voz andar mais depressa do que o vídeo
LETRAS_POR_SEGUNDO = (7, 24)  # fora disso ele se perdeu: repetiu, calou ou engoliu um pedaço
TENTATIVAS = 4


class ErroVozNatural(ErroMidia):
    """A mensagem é para a pessoa: diz o que houve e o que fazer."""


@dataclass(frozen=True)
class Timbre:
    nome: tuple[str, str]  # português, inglês
    tom: tuple[str, str]
    descricao: str
    qual: int


# O número de cada uma foi escolhido entre as oito, em 27/12/2026: a que leu o texto inteiro, com sotaque do Brasil e o tom
# mais perto da descrição.
TIMBRES = {
    "helena": Timbre(
        ("Feminina madura (Helena)", "Mature female (Helena)"), ("segura e elegante, de narração", "confident narrator"),
        "Female, 55 years old, Brazilian. Low contralto female voice, rich and confident, elegant documentary narrator.",
        4),
    "otavio": Timbre(
        ("Masculina grave (Otávio)", "Deep male (Otávio)"), ("grave e firme, de documentário", "deep documentary narrator"),
        "Male, 45 years old, Brazilian. Very deep, resonant bass voice, serious and steady, documentary narrator.", 5),
    "bia": Timbre(
        ("Feminina de conversa (Bia)", "Conversational female (Bia)"), ("clara e próxima, de quem explica",
                                                                        "clear and friendly"),
        "Female, 32 years old, Brazilian. Natural medium-pitched female voice, clear and friendly, conversational, like "
        "explaining something to a friend.", 3),
    "rafael": Timbre(
        ("Masculina de conversa (Rafael)", "Conversational male (Rafael)"), ("natural e tranquila, de quem conversa",
                                                                            "relaxed and friendly"),
        "Male, 35 years old, Brazilian. Natural baritone voice, relaxed and friendly, conversational, like explaining "
        "something to a friend.", 2),
    "ana": Timbre(
        ("Feminina jovem (Ana)", "Young female (Ana)"), ("animada e espontânea", "cheerful and spontaneous"),
        "Female, 25 years old, Brazilian. Bright mezzo female voice, cheerful, energetic and spontaneous, talking to "
        "friends in a video.", 5),
    "caio": Timbre(
        ("Masculina jovem (Caio)", "Young male (Caio)"), ("animada e confiante", "upbeat and confident"),
        "Male, 28 years old, Brazilian. Medium-pitched young adult male voice, clearly masculine, upbeat and confident, "
        "presenting a video.", 0),
    "clara": Timbre(
        ("Feminina calma (Clara)", "Calm female (Clara)"), ("macia e sem pressa", "soft and unhurried"),
        "Female, 35 years old, Brazilian. Soft, warm and low female voice, calm and reassuring, slow relaxed pace.", 5),
    "miguel": Timbre(
        ("Masculina madura (Miguel)", "Mature male (Miguel)"), ("rouca e calma, de quem conta uma história",
                                                                "warm, unhurried storyteller"),
        "Male, 65 years old, Brazilian. Low, slightly husky, warm grandfatherly voice, calm unhurried storyteller.", 1),
}


def _arquivos(origem: str, pasta: str, lista: dict[str, tuple[int, str]]) -> list[Arquivo]:
    return [Arquivo(f"{origem}/{nome}", VOZ_NATURAL / pasta / nome, sha256, tamanho)
            for nome, (tamanho, sha256) in lista.items()]


def _modelo() -> list[Arquivo]:
    return _arquivos(_ORIGEM, "modelo", _ARQUIVOS)


def _que_inventa() -> list[Arquivo]:
    """O modelo que só é preciso enquanto falta criar alguma voz."""
    if all(_referencia(t).is_file() for t in TIMBRES):
        return []
    return _arquivos(_ORIGEM_QUE_INVENTA, "modelo-que-inventa", _ARQUIVOS_QUE_INVENTAM)


def _python() -> Path:
    return VOZ_NATURAL / "ambiente" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _receita() -> str:
    return " ".join((*_TORCH, *_PACOTES, *_QWEN))


def _com_pacotes() -> bool:
    """O ambiente está inteiro e nas versões deste código: a receita só é gravada no fim da instalação."""
    try:
        return _python().is_file() and (VOZ_NATURAL / "ambiente" / "receita.txt").read_text("utf-8") == _receita()
    except OSError:
        return False


def _referencia(timbre: str) -> Path:
    return VOZ_NATURAL / "vozes" / f"{timbre}-{SEMENTE}-{TIMBRES[timbre].qual}.wav"


def faltam() -> int:
    """Quantos bytes ainda é preciso baixar (0: nada)."""
    return (0 if _com_pacotes() else TAMANHO_DOS_PACOTES) + sum(
        a.bytes for a in [*_modelo(), *_que_inventa()] if not a.pronto)


def disponivel() -> bool:
    return not faltam() and not _que_inventa()


def sem_placa() -> str:
    """Por que este computador não roda a voz natural. Vazio: roda."""
    programa = shutil.which("nvidia-smi")
    try:
        feito = programa and subprocess.run(
            [programa, "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True,
            timeout=30, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        memoria = max(int(n) for n in feito.stdout.split()) if feito else 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        memoria = 0
    if memoria >= MEMORIA_DA_PLACA:
        return ""
    return ("a voz natural precisa de uma placa de vídeo NVIDIA com 8 GB de memória ou mais, e não achei uma aqui. A voz "
            "comum continua funcionando")


# --- a instalação --------------------------------------------------------------------------------------------------


def _pip(*pacotes: str) -> None:
    feito = subprocess.run([str(_python()), "-I", "-m", "pip", "install", "--quiet", "--no-cache-dir",
                            "--disable-pip-version-check", *pacotes], check=False)
    if feito.returncode:
        raise ErroVozNatural("a instalação dos programas da voz natural parou no meio. Confira a internet e o espaço no "
                             "disco e rode de novo")


def _instalar_pacotes() -> None:
    ambiente = VOZ_NATURAL / "ambiente"
    if not _python().is_file() and subprocess.run(
            [sys.executable, "-m", "venv", str(ambiente)], check=False).returncode:
        raise ErroVozNatural(f"não consegui criar a pasta {ambiente}")
    for pedido in (_TORCH, _PACOTES, _QWEN):
        _pip(*pedido)
    (ambiente / "receita.txt").write_text(_receita(), "utf-8")


def instalar(avisar: Callable[[int, int], None] = lambda veio, total: None, parar: Callable[[], bool] = lambda: False,
             baixar=baixar) -> Path:
    """Deixa o ambiente, o modelo e as vozes prontos, e devolve a pasta. Rodar de novo continua de onde parou."""
    from esteira.estudio.renderizar import Cancelado

    if motivo := sem_placa():
        raise ErroVozNatural(motivo)
    lista = [*_modelo(), *_que_inventa()]
    pacotes = not _com_pacotes()
    precisa = _NO_DISCO * pacotes + sum(a.bytes for a in lista if not a.pronto) + FOLGA
    if (sobra := livre(VOZ_NATURAL)) < precisa:
        raise ErroVozNatural(f"falta espaço no disco: a voz natural precisa de {por_extenso(precisa)} livres em "
                             f"{VOZ_NATURAL.absolute().anchor}, e há {por_extenso(sobra)}")
    VOZ_NATURAL.mkdir(parents=True, exist_ok=True)
    total, antes = TAMANHO_DOS_PACOTES + sum(a.bytes for a in lista), TAMANHO_DOS_PACOTES
    if pacotes:
        _instalar_pacotes()

    def andar(veio: int) -> None:
        if parar():
            raise Cancelado
        avisar(veio, total)

    andar(antes)
    for arquivo in lista:
        if not arquivo.pronto:
            arquivo.destino.parent.mkdir(parents=True, exist_ok=True)
            baixar(arquivo, lambda veio, _, antes=antes: andar(antes + veio))
        antes += arquivo.bytes
    andar(total)
    _criar_vozes(parar)
    return VOZ_NATURAL


def _criar_vozes(parar: Callable[[], bool]) -> None:
    from esteira.estudio.renderizar import Cancelado

    if not (novas := [t for t in TIMBRES if not _referencia(t).is_file()]):
        return
    pasta = VOZ_NATURAL / "modelo-que-inventa"
    for arquivo in _modelo():
        nome = arquivo.destino.relative_to(VOZ_NATURAL / "modelo")
        if nome.as_posix() not in _ARQUIVOS_QUE_INVENTAM and not (pasta / nome).is_file():
            (pasta / nome).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(arquivo.destino, pasta / nome)
    with Motor(pasta) as motor:
        for nome in novas:
            if parar():
                raise Cancelado
            sons, taxa = motor.pedir([REFERENCIA] * CANDIDATAS, idioma=IDIOMAS["pt"], semente=SEMENTE,
                                     descricao=TIMBRES[nome].descricao + _SOTAQUE)
            _gravar_wav(_referencia(nome), sons[TIMBRES[nome].qual], taxa)
    shutil.rmtree(pasta, ignore_errors=True)


def _gravar_wav(destino: Path, som: np.ndarray, taxa: int) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".parcial")
    with wave.open(str(parcial), "wb") as saida:
        saida.setnchannels(1)
        saida.setsampwidth(2)
        saida.setframerate(taxa)
        saida.writeframes((np.clip(som, -1, 1) * 32767).round().astype("<i2").tobytes())
    _trocar(parcial, destino)


# --- a fala --------------------------------------------------------------------------------------------------------


class Motor:
    """O programa da voz aberto, com o modelo na placa. Fecha no fim do `with` ou quando é largado."""

    def __init__(self, modelo: Path):
        VOZ_NATURAL.mkdir(parents=True, exist_ok=True)
        self._pasta = tempfile.TemporaryDirectory(prefix="fala-", dir=VOZ_NATURAL, ignore_cleanup_errors=True)
        with (VOZ_NATURAL / "motor.log").open("w", encoding="utf-8") as registro:
            self._processo = subprocess.Popen(
                [str(_python()), "-I", str(MOTOR), str(modelo)], stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=registro, encoding="utf-8",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            self._resposta()
        except BaseException:
            self.fechar()
            raise

    def _resposta(self) -> dict:
        linha = self._processo.stdout.readline()
        resposta = json.loads(linha) if linha else {"erro": "o programa fechou sozinho"}
        if erro := resposta.get("erro"):
            if "out of memory" in erro.lower():
                raise ErroVozNatural("a memória da placa de vídeo não deu para a voz natural. Feche jogos e outros "
                                     "programas que usam a placa e tente de novo")
            raise ErroVozNatural(f"a voz natural parou ({erro[:200]}). Os detalhes estão em {VOZ_NATURAL / 'motor.log'}")
        return resposta

    def pedir(self, textos: list[str], **pedido) -> tuple[list[np.ndarray], int]:
        saidas = [str(Path(self._pasta.name) / f"{n}.f32") for n in range(len(textos))]
        try:
            self._processo.stdin.write(json.dumps({"textos": textos, "saidas": saidas, **pedido}) + "\n")
            self._processo.stdin.flush()
        except OSError:
            pass  # ele fechou: a resposta diz
        taxa = self._resposta()["taxa"]
        return [np.fromfile(s, np.float32) for s in saidas], taxa

    def fechar(self) -> None:
        if self._processo.poll() is None:
            self._processo.kill()  # nada fica por gravar
            self._processo.wait()
        for ponta in (self._processo.stdin, self._processo.stdout):
            try:
                ponta.close()
            except OSError:
                pass
        self._pasta.cleanup()

    def __enter__(self) -> "Motor":
        return self

    def __exit__(self, *_) -> None:
        self.fechar()


def _segundos_de_fala(som: np.ndarray, taxa: int) -> float:
    passo = taxa // 100
    volume = np.abs(som[:len(som) // passo * passo]).reshape(-1, passo).max(axis=1)
    return float((volume > max(volume.max(initial=0) * 0.02, 1e-3)).sum()) / 100


def _no_ritmo(som: np.ndarray, taxa: int, velocidade: float) -> np.ndarray:
    """Mais depressa ou mais devagar sem mudar o tom."""
    if velocidade == 1:
        return som
    feito = subprocess.run(
        [binario("ffmpeg"), "-hide_banner", "-nostdin", "-f", "f32le", "-ar", str(taxa), "-ac", "1", "-i", "-", "-af",
         f"atempo={velocidade:.4f}", "-f", "f32le", "-"], input=som.astype(np.float32).tobytes(), capture_output=True,
        check=False)
    if feito.returncode:
        raise ErroVozNatural(f"não consegui mudar a velocidade da voz: {feito.stderr.decode('utf-8', 'replace')[-300:]}")
    return np.frombuffer(feito.stdout, np.float32)


def _longe_do_ritmo(dito: str, som: np.ndarray, taxa: int) -> float:
    """Quanto a leitura fugiu do ritmo de gente. 0: está boa."""
    if not (segundos := _segundos_de_fala(som, taxa)):
        return float("inf")
    if (letras := sum(c.isalnum() for c in dito)) < 8:  # numa palavra só, o ritmo não diz nada
        return 0
    minimo, maximo = LETRAS_POR_SEGUNDO
    return max(minimo - letras / segundos, letras / segundos - maximo, 0)


class Falante:
    """Uma voz pronta para ler, uma frase por chamada: devolve (som, taxa). Quem avisa antes, em `preparar`, tudo o que vai
    pedir recebe mais depressa: as frases são feitas de oito em oito."""

    def __init__(self, timbre: str, idioma: str, velocidade: float = 1.0):
        self.velocidade, self.fila, self.feitas = velocidade, [], {}
        # Em português, a voz continua a fala da referência: é o mais parecido e o mais solto. Noutra língua, só o timbre
        # vem dela, senão o sotaque vem junto.
        self.voz = {"referencia": str(_referencia(timbre)), "dito": REFERENCIA if idioma == "pt" else "",
                    "idioma": IDIOMAS[idioma]}
        self.motor = Motor(VOZ_NATURAL / "modelo")

    def preparar(self, ditos: list[str]) -> None:
        self.fila = list(dict.fromkeys(ditos))

    def __call__(self, dito: str) -> tuple[np.ndarray, int]:
        if dito not in self.feitas:
            onde = self.fila.index(dito) if dito in self.fila else 0
            self._fazer(self.fila[onde:onde + DE_UMA_VEZ] if dito in self.fila else [dito])
        som, taxa = self.feitas[dito]
        return _no_ritmo(som, taxa, self.velocidade), taxa

    def _fazer(self, ditos: list[str]) -> None:
        distancias = dict.fromkeys(ditos, float("inf"))
        self.feitas = {}  # as de antes já foram gravadas
        for tentativa in range(TENTATIVAS):
            refazer = [d for d in ditos if distancias[d]]
            if not refazer:
                return
            sons, taxa = self.motor.pedir(refazer, semente=SEMENTE + tentativa, **self.voz)
            for dito, som in zip(refazer, sons, strict=True):
                longe = _longe_do_ritmo(dito, som, taxa)
                if dito not in self.feitas or longe < distancias[dito]:
                    self.feitas[dito], distancias[dito] = (som, taxa), longe

    def fechar(self) -> None:
        self.motor.fechar()
