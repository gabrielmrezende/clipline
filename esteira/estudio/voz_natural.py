"""O motor "natural" da narração: vozes que soam como gente, para quem tem placa NVIDIA. É opcional.

O modelo é o VoxCPM2, da OpenBMB (código e pesos em Apache 2.0, uso comercial liberado). Ele precisa de torch, que não se
mistura com o ambiente do canal: mora num ambiente próprio, em `.voz-natural/`, fora do git, e é chamado como um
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
PAGINA = "https://huggingface.co/openbmb/VoxCPM2"
REGRAS_DE_USO = {
    "pt": "A voz pode ser usada em vídeo comercial. Os autores do modelo proíbem se passar por outra pessoa, fraude e "
          "desinformação, e pedem que o vídeo diga que a narração foi feita por computador.",
    "en": "You can use the voice in commercial videos. The model authors forbid impersonation, fraud and disinformation, "
          "and ask that the video says the narration was made by a computer.",
}
MEMORIA_DA_PLACA = 8_000  # MB; falando, ele ocupa uns 6 GB

_ORIGEM = f"{PAGINA}/resolve/7936080b41163874f38610f46f438e2c0757f9fd"
_ARQUIVOS = {  # nome: (tamanho, SHA-256), conferidos com a página do modelo em 27/12/2026
    "config.json": (4_336, "405f0dcd92f7feba6011ed4eac5c8d4f74cba9712f07fd5cfa3063bbdd95402c"),
    "special_tokens_map.json": (1_632, "068594063e37662c02b21acf42ebb334ef6a74fb810e68a2368f88f08351de76"),
    "tokenizer.json": (3_676_772, "f8984687e4a92a3503d521396d454b7d68e9fdaab2a0288eb3536c7c1aa4bc20"),
    "tokenizer_config.json": (5_059, "e78a3ebb48a0b9437efd1823b6b726c823da89e49dd8bcc90c02419d9baa772b"),
    "audiovae.pth": (376_951_122, "94b5d51e107e0507d4acc976cfdadb64edd6fd06d1f751dadbf2fd1594274bf1"),
    "model.safetensors": (4_580_080_592, "f7f964cfa9da23653baec6e6f7750719977ad944ed9f95fe52fe3a620506891d"),
}
_TORCH = ("--index-url", "https://download.pytorch.org/whl/cu128", "torch==2.9.1", "torchaudio==2.9.1")
_PACOTES = ("transformers==4.57.3", "librosa==0.11.0", "einops==0.8.2", "pydantic==2.14.4", "safetensors==0.8.0",
            "soundfile==0.14.0", "tqdm==4.70.2", "numpy==2.5.5")
_VOXCPM = ("--no-deps", "voxcpm==2.0.3")  # as outras dependências dele são para treinar e para a página de demonstração
TAMANHO_DOS_PACOTES = 3_100_000_000  # o que se baixa; instalados, ocupam 5,3 GB
_NO_DISCO = 5_400_000_000

MOTOR = Path(__file__).with_name("voz_natural_motor.py")
REFERENCIA = ("Oi, gente! Hoje eu quero te contar uma coisa que mudou o meu dia a dia. Sabe quando você tenta de tudo, e "
              "nada dá certo? Pois é, foi exatamente assim comigo, até a noite em que eu resolvi fazer diferente.")
_NATIVO = "native Brazilian Portuguese speaker from São Paulo"
SEMENTE = 7
LETRAS_POR_SEGUNDO = (7, 24)  # fora disso ele se perdeu: repetiu, calou ou engoliu um pedaço
TENTATIVAS = 4


class ErroVozNatural(ErroMidia):
    """A mensagem é para a pessoa: diz o que houve e o que fazer."""


@dataclass(frozen=True)
class Timbre:
    nome: tuple[str, str]  # português, inglês
    tom: tuple[str, str]
    descricao: str
    semente: int


# A semente de cada uma foi escolhida entre cinco, em 27/12/2026: a que leu o texto inteiro, com sotaque do Brasil e o tom
# mais perto da descrição.
TIMBRES = {
    "ana": Timbre(("Feminina jovem (Ana)", "Young female (Ana)"), ("animada e espontânea", "cheerful and spontaneous"),
                  f"A young Brazilian woman in her twenties, {_NATIVO}, bright and cheerful voice, energetic and "
                  "spontaneous, talking to friends in a video", 2),
    "clara": Timbre(("Feminina calma (Clara)", "Calm female (Clara)"), ("macia e tranquila", "soft and calm"),
                    f"A Brazilian woman in her thirties, {_NATIVO}, soft, warm and calm voice, slow relaxed pace, "
                    "reassuring", 5),
    "helena": Timbre(("Feminina madura (Helena)", "Mature female (Helena)"), ("segura, de documentário",
                                                                              "confident, documentary style"),
                     f"A mature Brazilian woman in her fifties, {_NATIVO}, low-pitched, rich and confident voice, "
                     "elegant documentary narrator", 4),
}


def _modelo() -> list[Arquivo]:
    return [Arquivo(f"{_ORIGEM}/{nome}", VOZ_NATURAL / "modelo" / nome, sha256, tamanho)
            for nome, (tamanho, sha256) in _ARQUIVOS.items()]


def _python() -> Path:
    return VOZ_NATURAL / "ambiente" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _receita() -> str:
    return " ".join((*_TORCH, *_PACOTES, *_VOXCPM))


def _com_pacotes() -> bool:
    """O ambiente está inteiro e nas versões deste código: a receita só é gravada no fim da instalação."""
    try:
        return _python().is_file() and (VOZ_NATURAL / "ambiente" / "receita.txt").read_text("utf-8") == _receita()
    except OSError:
        return False


def _referencia(timbre: str) -> Path:
    return VOZ_NATURAL / "vozes" / f"{timbre}-{TIMBRES[timbre].semente}.wav"


def faltam() -> int:
    """Quantos bytes ainda é preciso baixar (0: nada)."""
    return (0 if _com_pacotes() else TAMANHO_DOS_PACOTES) + sum(a.bytes for a in _modelo() if not a.pronto)


def disponivel() -> bool:
    return not faltam() and all(_referencia(t).is_file() for t in TIMBRES)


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
    feito = subprocess.run([str(_python()), "-I", "-m", "pip", "install", "--no-cache-dir",
                            "--disable-pip-version-check", *pacotes], check=False)
    if feito.returncode:
        raise ErroVozNatural("a instalação dos programas da voz natural parou no meio. Confira a internet e o espaço no "
                             "disco e rode de novo")


def _instalar_pacotes() -> None:
    ambiente = VOZ_NATURAL / "ambiente"
    if not _python().is_file() and subprocess.run(
            [sys.executable, "-m", "venv", str(ambiente)], check=False).returncode:
        raise ErroVozNatural(f"não consegui criar a pasta {ambiente}")
    for pedido in (_TORCH, _PACOTES, _VOXCPM):
        _pip(*pedido)
    (ambiente / "receita.txt").write_text(_receita(), "utf-8")


def instalar(avisar: Callable[[int, int], None] = lambda veio, total: None, parar: Callable[[], bool] = lambda: False,
             baixar=baixar) -> Path:
    """Deixa o ambiente, o modelo e as vozes prontos, e devolve a pasta. Rodar de novo continua de onde parou."""
    from esteira.estudio.renderizar import Cancelado

    if motivo := sem_placa():
        raise ErroVozNatural(motivo)
    lista = _modelo()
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
    _criar_vozes(parar)
    return VOZ_NATURAL


def _criar_vozes(parar: Callable[[], bool]) -> None:
    from esteira.estudio.renderizar import Cancelado

    if not (novas := [t for t in TIMBRES if not _referencia(t).is_file()]):
        return
    with Motor() as motor:
        for nome in novas:
            if parar():
                raise Cancelado
            som = motor.pedir(texto=REFERENCIA, descricao=TIMBRES[nome].descricao, semente=TIMBRES[nome].semente)
            _gravar_wav(_referencia(nome), som, motor.taxa)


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

    def __init__(self):
        VOZ_NATURAL.mkdir(parents=True, exist_ok=True)
        self._pasta = tempfile.TemporaryDirectory(prefix="fala-", dir=VOZ_NATURAL, ignore_cleanup_errors=True)
        self._som = Path(self._pasta.name) / "fala.f32"
        with (VOZ_NATURAL / "motor.log").open("w", encoding="utf-8") as registro:
            self._processo = subprocess.Popen(
                [str(_python()), "-I", str(MOTOR), str(VOZ_NATURAL / "modelo")], stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=registro, encoding="utf-8",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            self.taxa = self._resposta()["taxa"]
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

    def pedir(self, **pedido) -> np.ndarray:
        try:
            self._processo.stdin.write(json.dumps({**pedido, "saida": str(self._som)}) + "\n")
            self._processo.stdin.flush()
        except OSError:
            pass  # ele fechou: a resposta diz
        self._resposta()
        return np.fromfile(self._som, np.float32)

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


class Falante:
    """Uma voz pronta para ler, uma frase por chamada: devolve (som, taxa)."""

    def __init__(self, timbre: str, idioma: str, velocidade: float = 1.0):
        self.velocidade = velocidade
        # Em português, a voz continua a fala da referência: é o mais parecido e o mais solto. Noutra língua, só o timbre
        # vem dela, senão o sotaque vem junto.
        self.voz = {"referencia": str(_referencia(timbre)), "dito": REFERENCIA if idioma == "pt" else ""}
        self.motor = Motor()

    def __call__(self, dito: str) -> tuple[np.ndarray, int]:
        melhor, distancia = np.zeros(0, np.float32), float("inf")
        letras, (minimo, maximo) = sum(c.isalnum() for c in dito), LETRAS_POR_SEGUNDO
        for tentativa in range(TENTATIVAS):
            som = self.motor.pedir(texto=dito, semente=SEMENTE + tentativa, **self.voz)
            if not (segundos := _segundos_de_fala(som, self.motor.taxa)):
                continue
            ritmo = letras / segundos
            longe = max(minimo - ritmo, ritmo - maximo, 0)
            if longe < distancia:
                melhor, distancia = som, longe
            if not longe or letras < 8:  # numa palavra só, o ritmo não diz nada
                break
        return _no_ritmo(melhor, self.motor.taxa, self.velocidade), self.motor.taxa

    def fechar(self) -> None:
        self.motor.fechar()
