"""`clipline preparar`: baixa de uma vez tudo o que falta no computador.

Mostra a lista (o quê, de onde, tamanho e licença), pergunta uma vez só e baixa. O que já está no lugar é pulado, e uma
queda no meio continua de onde parou. O `fazer` usa a mesma lista para avisar no começo, e não depois de uma hora.
"""

import importlib
import os
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from esteira import diagnostico, downloads, pesos, vozes_locais
from esteira.caminhos import AUTOMACAO, MUSICAS
from esteira.downloads import Arquivo, por_extenso
from esteira.midia import ErroMidia
from esteira.rostos import MODELO_DETECTOR, MODELO_RECONHECEDOR, MODELOS
from esteira.texto_na_imagem import BYTES as TAMANHO_DO_MODELO_DE_TEXTO
from esteira.texto_na_imagem import MODELO as MODELO_DE_TEXTO
from esteira.vozes import ErroVozes

ZOO = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/"
       "48b10fa505aeb51fbd127fc60a5c660040e823b7/models")  # commit fixo: o endereço não muda de conteúdo
ROSTOS = (
    (Arquivo(f"{ZOO}/face_detection_yunet/{MODELO_DETECTOR}", MODELOS / MODELO_DETECTOR,
             "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4", 232_589), "MIT"),
    (Arquivo(f"{ZOO}/face_recognition_sface/{MODELO_RECONHECEDOR}", MODELOS / MODELO_RECONHECEDOR,
             "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79", 38_696_353), "Apache 2.0"),
)
TEXTO = (Arquivo(f"{ZOO}/text_detection_ppocr/{MODELO_DE_TEXTO}", MODELOS / MODELO_DE_TEXTO,
                 "03f550c6b406fda8bf54bd8327815f6c7e2edd98cea02348c93d879254366587", TAMANHO_DO_MODELO_DE_TEXTO), "Apache 2.0")
# Tamanhos medidos em dezembro de 2026. Servem para a pessoa decidir e para conferir o disco, não para validar.
TAMANHO_FFMPEG_WINDOWS = 264_000_000
TAMANHO_YTDLP = 3_000_000
TAMANHO_VOZES = 20_000_000  # o sherpa-onnx; os modelos somam mais 35 MB
TAMANHO_MODELOS_DE_VOZ = 35_000_000
TAMANHO_RUIDO = 10_600_000
TAMANHO_GPU = 1_280_000_000
TAMANHO_POR_MUSICA = 8_000_000
# O incompetech.com entrega uns 130 KB por segundo em cada conexão: uma música por vez, a biblioteca leva 45 minutos.
MUSICAS_JUNTAS = 4
MINIMO_LIVRE = 2_000_000_000  # os cortes prontos e os arquivos de trabalho
MINIMO_COM_VIDEO = 5_000_000_000  # mais o episódio que vem do link


@dataclass
class Tarefa:
    nome: str
    para_que: str
    origem: str
    licenca: str
    bytes: int  # 0: quem diz o tamanho é o instalador do sistema
    pasta: Path
    fazer: Callable[[], None]
    essencial: bool = True


def comando(*argumentos: str) -> str:
    """A linha que a pessoa copia e cola, com o Python certo. No PowerShell, caminho com espaço pede o &; no Git Bash,
    o & é erro e a barra invertida some sem as aspas."""
    partes = [sys.executable, "-m", "esteira", *argumentos]
    git_bash = os.name == "nt" and "MSYSTEM" in os.environ
    if " " not in sys.executable and not git_bash:
        return " ".join(partes)
    partes[0] = f'"{partes[0]}"'
    return ("& " if os.name == "nt" and not git_bash else "") + " ".join(partes)


def num_terminal() -> bool:
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):  # sem console (pythonw) ou já fechado
        return False


def _rodar(argumentos: list[str]) -> int:
    """Roda um instalador com a saída na tela: a pessoa vê o progresso e, no sudo, digita a senha ela mesma."""
    sys.stdout.flush()
    return subprocess.run(argumentos).returncode


@dataclass
class Computador:
    """O que o `preparar` olha e muda na máquina. Os testes trocam por falsos."""

    sistema: str = field(default_factory=platform.system)  # Windows, Darwin ou Linux
    rodar: Callable[[list[str]], int] = _rodar
    achar: Callable[[str], str | None] = shutil.which
    ffmpeg_serve: Callable[[], bool] = diagnostico.ffmpeg_serve
    tem_modulo: Callable[[str], bool] = diagnostico._tem_modulo
    tem_placa: Callable[[], bool] = diagnostico.tem_placa_nvidia
    tem_cuda: Callable[[], bool] = lambda: _cuda()
    baixar: Callable[..., bool] = downloads.baixar
    livre: Callable[[Path], int] = downloads.livre
    musicas: Path = MUSICAS
    rostos: tuple = ROSTOS
    texto: tuple = TEXTO
    vozes_faltando: Callable[[], list[str]] = vozes_locais.faltando
    baixar_vozes: Callable[..., object] = vozes_locais.garantir_modelos
    ruido_falta: Callable[[], bool] = lambda: _ruido_falta()
    baixar_ruido: Callable[[], object] = lambda: _baixar_ruido()
    raiz: bool = field(default_factory=lambda: hasattr(os, "geteuid") and os.geteuid() == 0)
    terminal: bool = field(default_factory=num_terminal)
    dizer: Callable[[str], None] = lambda texto: print(texto, flush=True)


def _ruido_falta() -> bool:
    from esteira import ruido

    return not (ruido.MODELOS / ruido.MODELO).is_file()


def _baixar_ruido() -> object:
    from esteira import ruido

    return ruido.garantir_modelo()


def _cuda() -> bool:
    from esteira.transcrever import cuda_disponivel

    return cuda_disponivel()


# --- cada coisa que pode faltar ---------------------------------------------------------------------------------


def _exigir(c: Computador, argumentos: list[str], falha: str) -> None:
    if c.rodar(argumentos) != 0:
        raise ErroMidia(falha)


def comando_do_ffmpeg(c: Computador) -> list[str] | None:
    """O que instala o ffmpeg com legenda neste sistema; None: a pessoa precisa fazer algo antes."""
    if c.sistema == "Windows":
        return ["winget", "install", "--id", "Gyan.FFmpeg", "--exact", "--source", "winget",
                "--accept-source-agreements", "--accept-package-agreements"] if c.achar("winget") else None
    if c.sistema == "Darwin":  # a fórmula "ffmpeg" vem sem libass desde a versão 8, e a legenda não sai
        return ["brew", "install", "ffmpeg-full"] if c.achar("brew") else None
    instalar = (["apt-get", "install", "-y", "ffmpeg"] if c.achar("apt-get")
                else ["pacman", "-S", "--needed", "ffmpeg"] if c.achar("pacman") else None)
    if instalar is None or c.raiz:
        return instalar
    return ["sudo", *instalar] if c.achar("sudo") and c.terminal else None


def _ajuda_do_ffmpeg(c: Computador) -> str:
    if c.sistema == "Windows":
        return "baixe em https://www.gyan.dev/ffmpeg/builds/ (full) e ponha ffmpeg.exe e ffprobe.exe na pasta bin do clipline"
    if c.sistema == "Darwin":
        return "instale o Homebrew (https://brew.sh) e rode: brew install ffmpeg-full"
    return ("instale o ffmpeg completo da sua distribuição, com libass e libx264. No Ubuntu e no Debian: "
            "sudo apt-get install -y ffmpeg")


def _ffmpeg(c: Computador) -> list[Tarefa]:
    if c.ffmpeg_serve():
        return []
    instalar = comando_do_ffmpeg(c)

    def fazer() -> None:
        if instalar is None:
            raise ErroMidia(f"não consigo instalar o ffmpeg sozinho aqui: {_ajuda_do_ffmpeg(c)}")
        _exigir(c, instalar, f"a instalação do ffmpeg falhou. Se repetir, {_ajuda_do_ffmpeg(c)}")
        if not c.ffmpeg_serve():
            raise ErroMidia("o ffmpeg foi instalado, mas não apareceu ou veio sem legenda (libass). Feche e abra o "
                            f"terminal e rode de novo. Se repetir, {_ajuda_do_ffmpeg(c)}")

    origem = " ".join(instalar[:5]) if instalar else "instalação manual"
    return [Tarefa("ffmpeg", "corta, monta e legenda os vídeos", origem, "GPL",
                   TAMANHO_FFMPEG_WINDOWS if c.sistema == "Windows" else 0, Path.home(), fazer)]


def _rostos(c: Computador) -> list[Tarefa]:
    faltam = [(a, licenca) for a, licenca in c.rostos if not diagnostico.modelo_inteiro(a.destino, a.bytes)]
    if not faltam:
        return []

    def fazer() -> None:
        for arquivo, _ in faltam:
            c.baixar(arquivo, _progresso(c, arquivo.destino.name))

    return [Tarefa("modelos de rosto", "acham o rosto de quem fala, para o zoom", "github.com/opencv/opencv_zoo",
                   " e ".join(licenca for _, licenca in faltam), sum(a.bytes for a, _ in faltam),
                   faltam[0][0].destino.parent, fazer)]


def _texto(c: Computador) -> list[Tarefa]:
    """Opcional: sem ele os cortes saem, mas a legenda não sabe do texto que já vem na imagem."""
    arquivo, licenca = c.texto
    if diagnostico.modelo_inteiro(arquivo.destino, arquivo.bytes):
        return []
    return [Tarefa("modelo de texto na imagem", "acha a legenda, a tarja e o logotipo que já vêm no vídeo, para a legenda nova não cobrir",
                   "github.com/opencv/opencv_zoo", licenca, arquivo.bytes, arquivo.destino.parent,
                   lambda: c.baixar(arquivo, _progresso(c, arquivo.destino.name)), essencial=False)]


def requisitos(extra: str) -> list[str]:
    projeto = tomllib.loads((AUTOMACAO / "pyproject.toml").read_text("utf-8"))["project"]
    return projeto["optional-dependencies"][extra]


def _pip(c: Computador, extra: str) -> None:
    """Só os pacotes do extra, sem reinstalar o clipline: no Windows, o clipline.exe em uso não pode ser trocado."""
    _exigir(c, [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *requisitos(extra)],
            f"o pip não conseguiu instalar o extra {extra}. Confira a internet e rode de novo")
    importlib.invalidate_caches()


def _ytdlp(c: Computador) -> list[Tarefa]:
    if c.tem_modulo("yt_dlp"):
        return []
    return [Tarefa("yt-dlp", "pega o vídeo pelo link", "pypi.org", "Unlicense", TAMANHO_YTDLP, Path(sys.prefix),
                   lambda: _pip(c, "entrada"))]


def _vozes(c: Computador) -> list[Tarefa]:
    """Quem fala quando: é o que põe na tela a pessoa certa. Quem já usa o pyannote não precisa deste."""
    sem_pacote, faltam = not c.tem_modulo("sherpa_onnx"), bool(c.vozes_faltando())
    if not (sem_pacote or faltam) or (c.tem_modulo("pyannote.audio") and os.environ.get("HF_TOKEN")):
        return []

    def fazer() -> None:
        if sem_pacote:
            _pip(c, "vozes-locais")
        try:
            c.baixar_vozes(avisar=lambda texto: None)
        except ErroVozes as erro:
            raise ErroMidia(str(erro)) from None

    return [Tarefa("separação de vozes", "sabe quem está falando, para mostrar a pessoa certa", "pypi.org e github.com/k2-fsa/sherpa-onnx",
                   "Apache 2.0 e MIT", TAMANHO_VOZES * sem_pacote + TAMANHO_MODELOS_DE_VOZ * faltam, Path(sys.prefix), fazer)]


def _barulho(c: Computador) -> list[Tarefa]:
    if not c.ruido_falta():
        return []

    def fazer() -> None:
        if not c.tem_modulo("sherpa_onnx"):  # a separação de vozes, que vem antes, costuma já ter instalado
            _pip(c, "vozes-locais")
        try:
            c.baixar_ruido()
        except ErroVozes as erro:
            raise ErroMidia(str(erro)) from None

    return [Tarefa("limpeza de barulho", "baixa a rua e o ar-condicionado quando atrapalham a fala", "github.com/k2-fsa/sherpa-onnx",
                   "Apache 2.0", TAMANHO_RUIDO, vozes_locais.MODELOS, fazer, essencial=False)]


def _gpu(c: Computador) -> list[Tarefa]:
    if c.sistema == "Darwin" or c.tem_cuda() or not c.tem_placa():
        return []
    return [Tarefa("bibliotecas da placa NVIDIA", "transcrevem na placa de vídeo, bem mais rápido", "pypi.org",
                   "da NVIDIA, proprietária", TAMANHO_GPU, Path(sys.prefix), lambda: _pip(c, "gpu"), essencial=False)]


def _modelo_de_transcricao(com_placa: bool) -> str:
    from esteira.transcrever import escolher_modos, memoria_livre

    return escolher_modos("auto", lambda: com_placa, lambda: memoria_livre("total"))[0][0]


def _pesos(c: Computador, com_placa: bool) -> list[Tarefa]:
    nome = _modelo_de_transcricao(com_placa)
    if not pesos.faltam(nome):
        return []

    def fazer() -> None:
        real = _modelo_de_transcricao(c.tem_cuda())  # a biblioteca da placa pode não ter funcionado
        if real != nome:
            c.dizer(f"A placa de vídeo não pôde ser usada. Baixo o modelo {real}, que roda no processador.")
        pesos.garantir(real, _progresso(c, f"modelo {real}"), c.baixar)

    return [Tarefa(f"modelo de transcrição {nome}", "transforma a fala em texto", f"huggingface.co/{pesos.MODELOS[nome][0]}",
                   pesos.LICENCA, pesos.faltam(nome), pesos.pasta_base(), fazer)]


def musicas_que_faltam(pasta: Path) -> tuple[int, int]:
    """(faixas do catálogo sem o .mp3, que não vem no git; faixas do catálogo). Catálogo ausente ou ilegível: (0, 0)."""
    from esteira.musica import ler_catalogo

    try:
        faixas = ler_catalogo(pasta)
    except (OSError, ValueError, TypeError):
        return 0, 0
    return sum(not (pasta / f.arquivo).is_file() for f in faixas), len(faixas)


def _adiantar(urls: list[str], baixar: Callable[[str, Path], None], pasta: Path) -> Callable[[str, Path], None]:
    """Começa a baixar todas, algumas por vez, e devolve quem entrega cada uma a quem pede, na ordem que for."""
    a_fazer: queue.SimpleQueue = queue.SimpleQueue()
    prontos: dict[str, queue.SimpleQueue] = {url: queue.SimpleQueue() for url in urls}
    for posicao, url in enumerate(prontos):
        a_fazer.put((url, pasta / str(posicao)))

    def trabalhar() -> None:
        while True:
            try:
                url, arquivo = a_fazer.get_nowait()
            except queue.Empty:
                return
            try:
                baixar(url, arquivo)
                prontos[url].put(arquivo)
            except Exception as erro:  # vai para quem pediu esta música; as outras continuam
                prontos[url].put(erro)

    for _ in range(MUSICAS_JUNTAS):
        threading.Thread(target=trabalhar, daemon=True).start()
    entregues: set[str] = set()

    def entregar(url: str, destino: Path) -> None:
        if url not in prontos or url in entregues:
            return baixar(url, destino)
        entregues.add(url)
        while True:
            try:
                veio = prontos[url].get(timeout=0.5)  # espera curta: no Windows, a longa não ouve o Ctrl+C
                break
            except queue.Empty:
                continue
        if isinstance(veio, Exception):
            raise veio
        shutil.move(veio, destino)

    return entregar


def baixar_biblioteca(pasta: Path, avisar: Callable[[int, int], None], buscar=None, baixar=None) -> list[str]:
    """Traz os .mp3 que faltam. O catalogo.json, que é do git, volta como estava: senão o próximo git pull reclama."""
    from esteira.musica import ARQUIVOS_URL, baixar_catalogo, baixar_musicas, baixar_url, ler_catalogo

    catalogo = pasta / "catalogo.json"
    antes = catalogo.read_bytes()
    faltam = [f.arquivo for f in ler_catalogo(pasta) if not (pasta / f.arquivo).is_file()]
    pecas = (buscar or baixar_catalogo)()
    feitas = 0
    with tempfile.TemporaryDirectory(prefix="clipline-musicas-", ignore_cleanup_errors=True) as temporaria:
        entregar = _adiantar([ARQUIVOS_URL + urllib.parse.quote(Path(arquivo).name) for arquivo in faltam],
                             baixar or baixar_url, Path(temporaria))

        def uma(url: str, destino: Path) -> None:
            nonlocal feitas
            entregar(url, destino)
            feitas += 1
            avisar(min(feitas, len(faltam)), len(faltam))

        erros = baixar_musicas(pasta, pecas, uma)
    catalogo.write_bytes(antes)
    return erros


def _musicas(c: Computador) -> list[Tarefa]:
    faltam, _ = musicas_que_faltam(c.musicas)
    if not faltam:
        return []

    def fazer() -> None:
        erros = baixar_biblioteca(c.musicas, _progresso(c, "músicas"))
        if erros:
            raise ErroMidia(f"{len(erros)} de {faltam} músicas não vieram ({erros[0]})")

    return [Tarefa("música de fundo" if faltam == 1 else f"{faltam} músicas de fundo", "sem elas, os cortes saem sem música. O site é lento: conte uns 15 minutos", "incompetech.com (Kevin MacLeod)",
                   "CC BY 4.0, com crédito no texto do post", TAMANHO_POR_MUSICA * faltam, c.musicas, fazer,
                   essencial=False)]


def planejar(c: Computador, so_essencial: bool = False) -> list[Tarefa]:
    """Só o que falta, na ordem em que precisa ser feito (a música usa o ffmpeg; o modelo depende da placa)."""
    placa = _gpu(c) if not so_essencial else []
    tarefas = [*_ffmpeg(c), *_rostos(c), *_texto(c), *_ytdlp(c), *_vozes(c), *_barulho(c), *placa,
               *_pesos(c, bool(placa) or c.tem_cuda()), *_musicas(c)]
    return [t for t in tarefas if t.essencial or not so_essencial]


# --- mostrar, perguntar e fazer ---------------------------------------------------------------------------------


def _progresso(c: Computador, nome: str) -> Callable[[int, int], None]:
    ultimo = 0

    def avisar(veio: int, total: int) -> None:
        nonlocal ultimo
        porcento = veio * 100 // total
        if porcento >= ultimo + 10:
            ultimo = porcento
            c.dizer(f"  {nome}: {porcento}%")

    return avisar


def _lista(tarefas: list[Tarefa]) -> list[str]:
    linhas = ["Falta baixar:"]
    for t in tarefas:
        tamanho = por_extenso(t.bytes) if t.bytes else "o instalador mostra o tamanho"
        opcional = "" if t.essencial else " (opcional)"
        linhas += [f"  - {t.nome}{opcional}: {t.para_que}", f"    de {t.origem}, {tamanho}, licença {t.licenca}"]
    return [*linhas, f"Total: cerca de {por_extenso(sum(t.bytes for t in tarefas))}."]


def _falta_espaco(c: Computador, tarefas: list[Tarefa]) -> str | None:
    por_disco: dict[str, int] = {}
    for t in tarefas:
        disco = t.pasta.absolute().anchor
        por_disco[disco] = por_disco.get(disco, 0) + t.bytes
    for t in tarefas:
        disco = t.pasta.absolute().anchor
        falta = por_disco[disco] + downloads.FOLGA - c.livre(t.pasta)
        if falta > 0:
            return f"Falta espaço em {disco}: libere mais {por_extenso(falta)} e rode de novo."
    return None


def _autorizado(c: Computador, sim: bool, perguntar: Callable[[str], str]) -> bool:
    if sim:
        return True
    if not c.terminal:
        c.dizer("Nada foi baixado, porque aqui não dá para perguntar. Com o sim de quem usa o computador, rode:\n  "
                f"{comando('preparar', '--sim')}")
        return False
    try:
        resposta = perguntar("Posso baixar agora? [S/n] ").strip().casefold()
    except EOFError:
        resposta = "n"
    if resposta in ("", "s", "sim", "y", "yes"):
        return True
    c.dizer(f"Nada foi baixado. Quando quiser, rode: {comando('preparar')}\n"
            f"Só o indispensável, sem música nem placa de vídeo: {comando('preparar', '--essencial')}")
    return False


def o_que_falta(c: Computador | None = None) -> str | None:
    """Uma frase com tudo o que ainda não está no computador e o comando que resolve. None: nada falta."""
    tarefas = planejar(c or Computador())
    if not tarefas:
        return None
    nomes = [t.nome if t.essencial else f"{t.nome} (opcional)" for t in tarefas]
    lista = nomes[0] if len(nomes) == 1 else f"{', '.join(nomes[:-1])} e {nomes[-1]}"
    return f"Ainda falta baixar: {lista}. Para baixar, rode: {comando('preparar')}"


def executar(sim: bool = False, so_essencial: bool = False, c: Computador | None = None,
             perguntar: Callable[[str], str] = input) -> int:
    """0: o indispensável está no lugar. 1: ainda falta algo sem o qual o `fazer` não anda."""
    c = c or Computador()
    tarefas = planejar(c, so_essencial)
    if not tarefas:
        c.dizer("Nada para baixar: o que o clipline precisa já está neste computador.")
        return 0
    for linha in _lista(tarefas):
        c.dizer(linha)
    if aperto := _falta_espaco(c, tarefas):
        c.dizer(aperto)
        return 1
    if not _autorizado(c, sim, perguntar):
        return 1 if any(t.essencial for t in tarefas) else 0
    falhas: list[tuple[Tarefa, str]] = []
    for posicao, tarefa in enumerate(tarefas, 1):
        c.dizer(f"[{posicao} de {len(tarefas)}] {tarefa.nome}")
        try:
            tarefa.fazer()
        except KeyboardInterrupt:
            c.dizer(f"\nParado. O que já veio fica guardado. Para continuar, rode: {comando('preparar')}")
            return 130
        except (ErroMidia, OSError, ValueError, KeyError) as erro:
            falhas.append((tarefa, str(erro)))
            c.dizer(f"  não deu: {erro}")
    if not falhas:
        c.dizer("Pronto: tudo baixado e conferido.")
        return 0
    c.dizer("Ficou faltando: " + ", ".join(t.nome for t, _ in falhas) + ". O que veio fica guardado.\n"
            f"Para tentar de novo, rode: {comando('preparar')}")
    return 1 if any(t.essencial for t, _ in falhas) else 0


# --- antes do `fazer` -------------------------------------------------------------------------------------------


def oferecer() -> bool:
    """Num terminal, mostra o que falta do indispensável e baixa com o sim da pessoa. Sem terminal, não faz nada."""
    if not num_terminal():
        return False
    executar(so_essencial=True)
    return True


def falta_espaco_para(pasta: Path, com_download: bool, com_transcricao: bool,
                      livre: Callable[[Path], int] | None = None) -> str | None:
    """A frase para parar já, se o disco não aguenta o episódio (e o modelo que transcreve, se ainda não veio)."""
    livre = livre or downloads.livre
    minimo = MINIMO_COM_VIDEO if com_download else MINIMO_LIVRE
    modelo = pesos.faltam(_modelo_de_transcricao(_cuda())) if com_transcricao else 0
    if modelo and livre(pesos.pasta_base()) < modelo + downloads.FOLGA:
        return (f"Falta espaço para o modelo de transcrição ({por_extenso(modelo)}) em {pesos.pasta_base().absolute().anchor}. "
                "Libere espaço e rode de novo.")
    if Path(pasta).absolute().anchor == pesos.pasta_base().absolute().anchor:
        minimo += modelo
    sobra = livre(pasta)
    if sobra >= minimo:
        return None
    return (f"Falta espaço no disco: há {por_extenso(sobra)} livres em {Path(pasta).absolute().anchor} e este vídeo pede "
            f"cerca de {por_extenso(minimo)}. Libere espaço e rode de novo.")


def aviso_de_musicas(pasta: Path) -> str | None:
    """Só quando não há nenhuma: com parte da biblioteca, cada corte usa o que existe."""
    faltam, todas = musicas_que_faltam(pasta)
    if not todas or faltam < todas:
        return None
    return ("As músicas de fundo não estão neste computador: os cortes vão sair sem música. Para ter música nos próximos, "
            f"rode: {comando('preparar')}")
