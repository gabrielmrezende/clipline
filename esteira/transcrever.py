import gc
import json
import os
import re
import subprocess
import sys
import sysconfig
from collections.abc import Callable
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path

from esteira import certeza, fala, ouvir_de_novo, pedacos, pesos, som, tempos_da_voz, voz_no_som
from esteira.modelos import Palavra

MODOS = [
    ("large-v3", "cuda", "float16"),
    ("large-v3", "cuda", "int8_float16"),
    ("medium", "cuda", "int8_float16"),
]
# Sem GPU NVIDIA: int8 na CPU, com o medium (cabe em poucos GB de RAM) e o small se faltar memória.
MODOS_CPU = [
    ("medium", "cpu", "int8"),
    ("small", "cpu", "int8"),
]
# Memória livre na placa que cada modo pede, em MB (medido com 8 pedaços por vez, e uma folga). No Windows, quem passa do que
# há não recebe erro: a placa usa a memória do computador, e a mesma transcrição leva dez vezes mais.
MEMORIA = {MODOS[0]: 6400, MODOS[1]: 4700, MODOS[2]: 2800}
DISPOSITIVOS = ("auto", "cuda", "cpu")
FALTA_DE_MEMORIA = ("out of memory", "alloc_failed", "status_not_initialized", "bad_alloc", "cannot allocate memory")
# A GPU aparece, mas falta a biblioteca do CUDA (cuBLAS/cuDNN) que o CTranslate2 carrega na hora de rodar: quem
# instalou só o pacote base, ou o driver sem o toolkit. No modo auto, isso recua para a CPU em vez de parar.
FALTA_DE_BIBLIOTECA = ("cublas", "cudnn", "cannot be loaded", "is not found", "cuda driver", "no cuda-capable")
# Pedaços transcritos juntos. Menos pedaços gastam menos memória: o segundo valor entra antes de trocar de modelo.
LOTES = {"cuda": (8, 2), "cpu": (4, 1)}
# Um segundo não comporta tantas palavras. Uma fila delas em tempo quase zero é o Whisper repetindo o que já ouviu.
PALAVRAS_POR_SEGUNDO = 25
FILA_SUSPEITA = 3
PALAVRAS_DA_ETIQUETA = 4
SEGUNDOS_POR_LETRA = 0.045  # a sigla dita mais depressa nos onze vídeos de teste levou 0,05
SEMELHANCA_DO_NOME = 0.6
# O glossário de exemplo: enquanto o dono não troca, não são nomes de ninguém.
NOMES_DE_EXEMPLO = frozenset({
    "Nome Sobrenome", "Outro Apresentador", "Convidado do Episódio", "Pessoa Pública Citada", "Outra Pessoa", "Termo Técnico",
    "Nome de Lei", "Marca Citada", "First Last", "Other Host", "Episode Guest", "Public Figure Mentioned", "Another Person",
    "Technical Term", "Name of a Law", "Brand Mentioned",
})


def _chave(texto: str) -> str:
    return re.sub(r"[^\w]", "", texto).casefold()


def sem_inventadas(palavras: list[Palavra]) -> list[Palavra]:
    """Sem as filas de palavras que ninguém conseguiria falar no tempo que elas têm.

    Na emenda entre dois pedaços, o Whisper às vezes repete ou completa uma frase; sem som para apoiar, as palavras saem
    todas no mesmo instante. Na legenda, isso é pôr na boca da pessoa o que ela não disse."""
    saida, i = [], 0
    while i < len(palavras):
        j = i
        while j < len(palavras) and palavras[j].fim - palavras[j].inicio <= 1 / PALAVRAS_POR_SEGUNDO:
            j += 1
        fila = palavras[i:j]
        if len(fila) < FILA_SUSPEITA or fila[-1].fim - fila[0].inicio > len(fila) / PALAVRAS_POR_SEGUNDO:
            saida += palavras[i:max(j, i + 1)]
        i = max(j, i + 1)
    return saida


def _etiqueta(palavras: list[Palavra], i: int) -> int:
    """Depois de qual palavra acaba a etiqueta que começa em `i`; o próprio `i` quando não há uma."""
    for j in range(i, min(i + PALAVRAS_DA_ETIQUETA, len(palavras))):
        texto = palavras[j].texto
        if len(_chave(texto)) < 2 or not texto.isupper():
            return i
        if texto.endswith(("-", ":", "–", "—")):
            dentro = palavras[i:j + 1]
            rapida = dentro[-1].fim - dentro[0].inicio < sum(len(_chave(p.texto)) for p in dentro) * SEGUNDOS_POR_LETRA
            return j + 1 if rapida or dentro[-1].fim - dentro[-1].inicio < 0.02 else i
    return i


def sem_etiquetas(palavras: list[Palavra]) -> list[Palavra]:
    """Sem o "MARTIN SPLITT-" que o Whisper põe na frente da fala, imitando uma legenda com o nome de quem fala.

    Uma sigla dita de verdade leva tempo e não termina em traço: a etiqueta sai pelas três coisas juntas, maiúsculas, traço
    e um tempo em que ninguém diria o nome. A palavra seguinte fica com esse tempo, que é o do começo dela."""
    saida, i, comeco = [], 0, None
    while i < len(palavras):
        nova_frase = not saida or saida[-1].texto.endswith((".", "?", "!", "…", "-"))
        if nova_frase and (depois := _etiqueta(palavras, i)) > i:
            comeco, i = palavras[i].inicio if comeco is None else comeco, depois
            continue
        saida.append(palavras[i] if comeco is None else replace(palavras[i], inicio=comeco))
        comeco, i = None, i + 1
    return saida


def aplicar_nomes(palavras: list[Palavra], com_nomes: list[Palavra], nomes: list[str]) -> list[Palavra]:
    """A transcrição `palavras`, com a grafia dos nomes do glossário que a escuta `com_nomes` reconheceu.

    A lista de nomes ajuda o Whisper a escrever "Roemer" em vez de "Romer", mas também o faz pular frases inteiras. Por isso
    a escuta com nomes só pode trocar uma palavra por um pedaço de nome parecido: nunca apagar nem acrescentar fala."""
    partes = {_chave(parte) for nome in nomes for parte in nome.split()} - {""}
    a, b = [_chave(p.texto) for p in palavras], [_chave(p.texto) for p in com_nomes]
    saida = list(palavras)
    for operacao, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if operacao != "replace" or i2 - i1 != j2 - j1:
            continue
        for i, j in zip(range(i1, i2), range(j1, j2)):
            parecida = SequenceMatcher(None, a[i], b[j]).ratio() >= SEMELHANCA_DO_NOME
            if b[j] in partes and parecida and abs(palavras[i].inicio - com_nomes[j].inicio) < 1:
                saida[i] = replace(palavras[i], texto=com_nomes[j].texto)
    return saida


def carregar_glossario(caminho: Path) -> list[str]:
    nomes: list[str] = []
    em_secao = False
    for linha in Path(caminho).read_text("utf-8").splitlines():
        linha = linha.strip()
        if linha.startswith("#"):
            em_secao = linha.startswith("## ")
        elif em_secao and linha and not linha.endswith("."):
            nomes += [n.strip() for n in linha.split(",") if n.strip()]
    return [n for n in nomes if n not in NOMES_DE_EXEMPLO]


def _carregar_libs_nvidia_no_linux(raiz: Path) -> None:
    """No Linux, o que o pip instala também fica fora do caminho de busca. Já carregada, a biblioteca é achada pelo nome."""
    import ctypes

    for arquivo in ("cublas/lib/libcublasLt.so.12", "cublas/lib/libcublas.so.12", "cudnn/lib/libcudnn.so.9"):
        try:
            ctypes.CDLL(str(raiz / "nvidia" / arquivo), mode=ctypes.RTLD_GLOBAL)
        except OSError:  # não instalada pelo pip: vale a do sistema, se houver
            continue


def _registrar_dlls_nvidia() -> None:
    """As bibliotecas do CUDA instaladas pelo pip (extra "gpu") não entram sozinhas no caminho de busca."""
    if sys.platform.startswith("linux"):
        _carregar_libs_nvidia_no_linux(Path(sysconfig.get_path("purelib")))
        return
    if not hasattr(os, "add_dll_directory"):
        return
    raiz = Path(sys.prefix) / "Lib" / "site-packages"
    for pasta in ("nvidia/cublas/lib", "nvidia/cudnn/lib", "nvidia/cudnn/bin", "nvidia/cublas/bin"):
        caminho = raiz / pasta
        if caminho.exists():
            os.add_dll_directory(str(caminho))
            os.environ["PATH"] = f"{caminho}{os.pathsep}{os.environ['PATH']}"


def _cublas_carrega() -> bool:
    """O CTranslate2 só usa a GPU com o cuBLAS do CUDA 12. Ver a placa não basta: sem a biblioteca, ele quebra depois
    de baixar o modelo grande."""
    import ctypes

    nomes = ("cublas64_12.dll",) if os.name == "nt" else ("libcublas.so.12", "libcublas.so")
    for nome in nomes:
        try:
            ctypes.CDLL(nome)
            return True
        except OSError:
            continue
    return False


def cuda_disponivel() -> bool:
    """Há GPU NVIDIA que o faster-whisper (CTranslate2) consegue usar? Pergunta ao driver e confere o cuBLAS, sem
    carregar modelo."""
    _registrar_dlls_nvidia()
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0 and _cublas_carrega()
    except Exception:  # sem o pacote, sem driver ou com DLL quebrada: trata como sem GPU
        return False


def memoria_livre(campo: str = "free") -> int | None:
    """MB livres (ou, com "total", os que a placa tem) na primeira placa NVIDIA; None quando não dá para saber."""
    try:
        saida = subprocess.run(
            ["nvidia-smi", f"--query-gpu=memory.{campo}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return int(saida.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def _que_cabem(livre: int | None) -> list[tuple[str, str, str]]:
    cabem = [m for m in MODOS if livre is None or MEMORIA[m] <= livre]
    return cabem or MODOS[-1:]


def escolher_modos(
    dispositivo: str, tem_cuda: Callable[[], bool] = cuda_disponivel, livre: Callable[[], int | None] = memoria_livre,
) -> list[tuple[str, str, str]]:
    """Os modos a tentar, do mais pesado ao mais leve. `cuda` é o de sempre; `auto` pula o que não cabe na memória livre da
    placa e recua para a CPU sem GPU."""
    if dispositivo not in DISPOSITIVOS:
        raise ValueError(f"dispositivo deve ser um destes: {', '.join(DISPOSITIVOS)}")
    if dispositivo == "cuda":
        return list(MODOS)
    if dispositivo == "auto" and tem_cuda():
        return _que_cabem(livre()) + list(MODOS_CPU)  # a CPU fica de reserva se a biblioteca do CUDA falhar na hora
    return list(MODOS_CPU)


def aviso_de_dispositivo(modos: list[tuple[str, str, str]]) -> str | None:
    nome, dispositivo, calculo = modos[0]
    if dispositivo != "cpu":
        return None
    return (f"Transcrição na CPU (modelo {nome}, {calculo}). É bem mais lenta que numa GPU NVIDIA: um episódio longo "
            "pode levar horas. A GPU precisa do driver e do cuBLAS do CUDA 12; o esteira doctor confere.")


class Ouvinte:
    """O Whisper em lotes, ouvindo o som que a esteira prepara. A segunda escuta (a dos nomes) aproveita o da primeira."""

    def __init__(self, lotes) -> None:
        self._lotes, self._som, self._de = lotes, None, ("", 0)
        self.model = lotes.model  # quem descobre o idioma fala direto com ele

    def amostras(self, video: str):
        arquivo = Path(video)
        de = (video, arquivo.stat().st_mtime_ns if arquivo.exists() else 0)  # o mesmo nome pode ser outra gravação
        if self._som is None or self._de != de:
            self._som, self._de = som.ler(arquivo), de
        return self._som

    def transcribe(self, video: str, **opcoes):
        return self._lotes.transcribe(self.amostras(video), **opcoes)


def criar_whisper(modo: tuple[str, str, str]):
    """O Whisper em lotes: cada pedaço é ouvido sozinho, sem o texto do anterior. No modo em sequência, esse texto fazia o
    modelo inventar frases na emenda (24 vezes em 58 minutos de um episódio real) e levava o triplo do tempo."""
    _registrar_dlls_nvidia()
    from faster_whisper import BatchedInferencePipeline, WhisperModel

    nome, dispositivo, calculo = modo
    return Ouvinte(BatchedInferencePipeline(WhisperModel(
        pesos.garantir(nome, pesos.progresso_na_transcricao(nome)), device=dispositivo, compute_type=calculo)))


def _tempo(segundos: float) -> str:
    s = int(segundos)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _gravar(caminho: Path, conteudo: str) -> None:
    temporario = caminho.with_suffix(caminho.suffix + ".tmp")
    temporario.write_text(conteudo, "utf-8")
    temporario.replace(caminho)


def _falta_memoria(erro: Exception) -> bool:
    return isinstance(erro, MemoryError) or any(m in str(erro).lower() for m in FALTA_DE_MEMORIA)


def _escutar(
    modelo, video: Path, idioma: str, lotes: tuple[int, ...], progresso: Callable[[float], None] | None = None,
    nomes: list[str] | None = None,
) -> list[list[Palavra]]:
    """As palavras de cada bloco de fala. Sem memória, tenta de novo com menos pedaços por vez."""
    opcoes = {"hotwords": ", ".join(nomes)} if nomes else {}
    for lote in lotes:
        try:
            segmentos, info = modelo.transcribe(
                str(video), language=idioma, word_timestamps=True, vad_filter=True, batch_size=lote, **opcoes)
            blocos, total = [], getattr(info, "duration", 0) or 0
            for s in segmentos:
                blocos.append(pedacos.juntar(
                    [Palavra(p.word, p.start, p.end, certeza=getattr(p, "probability", 1.0)) for p in s.words], idioma))
                if progresso and total and s.words:
                    progresso(min(1.0, s.words[-1].end / total))
            return blocos
        except (RuntimeError, MemoryError) as erro:
            if lote == lotes[-1] or not _falta_memoria(erro):
                raise
    raise AssertionError("sem lotes")


def _conferir(
    modelo, video: Path, idioma: str, lotes: tuple[int, ...], na_placa: bool, blocos: list[list[Palavra]],
) -> tuple[list[list[Palavra]], voz_no_som.Escuta | None]:
    """Os blocos com a fala que faltava e com pontos, e a voz do episódio. Só se ouve de novo o que saiu suspeito, e se isso
    falhar vale o que já havia."""
    amostras = getattr(modelo, "amostras", None)  # sem elas, não há como medir a voz
    escuta = None
    ouvir = ouvir_de_novo.ouvinte(modelo, str(video), idioma, lotes)
    try:
        escuta = voz_no_som.medir(amostras(str(video))) if amostras else None
        if escuta is not None:
            minimo = ouvir_de_novo.VOZ_MINIMA if na_placa else ouvir_de_novo.VOZ_MINIMA_SEM_PLACA
            blocos, vazias = ouvir_de_novo.completar(blocos, escuta, ouvir, minimo)
            escuta = replace(escuta, vazias=vazias)
        blocos = ouvir_de_novo.pontuar(blocos, idioma, ouvir)
    except (RuntimeError, MemoryError, TypeError, AttributeError) as erro:
        print(f"Aviso: não consegui ouvir de novo os trechos suspeitos ({str(erro).strip()[:120]}).", file=sys.stderr)
    return blocos, escuta


def _com_nomes(modelo, video: Path, idioma: str, lotes: tuple[int, ...], nomes: list[str], blocos: list[list[Palavra]]) -> list[list[Palavra]]:
    """Escuta de novo, agora com o glossário, só para acertar a grafia dos nomes. Se falhar, vale a primeira escuta."""
    try:
        ouvidas = [p for bloco in _escutar(modelo, video, idioma, lotes, nomes=nomes) for p in bloco]
    except (RuntimeError, MemoryError, TypeError):
        return blocos
    certas = iter(aplicar_nomes([p for bloco in blocos for p in bloco], ouvidas, nomes))
    return [[next(certas) for _ in bloco] for bloco in blocos]


def transcrever(
    video: Path, pasta: Path, nomes: list[str], criar_modelo=criar_whisper, forcar: bool = False,
    modos: list[tuple[str, str, str]] | None = None, idioma: str = fala.AUTO, progresso: Callable[[float], None] | None = None,
) -> list[Palavra]:
    """`modos`: o que `escolher_modos` devolve (sem ele, os de CUDA, como sempre); `idioma`: o código do Whisper ou "auto";
    `progresso`: recebe de 0 a 1 conforme o áudio é ouvido."""
    modos = modos or MODOS
    saida = Path(pasta) / "transcricao"
    arquivo = saida / "palavras.json"
    if arquivo.exists() and not forcar:
        raise FileExistsError(f"Transcrição já existe: {arquivo}")

    modelo = None
    indice = 0
    while indice < len(modos):
        modo = modos[indice]
        modelo = None
        gc.collect()
        try:
            modelo = criar_modelo(modo)
            if idioma == fala.AUTO:
                idioma, seguranca = fala.descobrir(modelo, video)
                fala.guardar(pasta, idioma, seguranca)
            blocos = _escutar(modelo, video, idioma, LOTES[modo[1]], progresso)
            break
        except (RuntimeError, MemoryError) as erro:
            mensagem = str(erro).lower()
            cpu = next((i for i in range(indice + 1, len(modos)) if modos[i][1] == "cpu"), None)
            if modo[1] == "cuda" and cpu is not None and any(m in mensagem for m in FALTA_DE_BIBLIOTECA):
                print(f"Aviso: a GPU não pôde ser usada ({str(erro).strip()[:120]}). Seguindo na CPU, bem mais "
                      "lenta; para usar a GPU, instale as bibliotecas do CUDA 12 com clipline preparar (ou "
                      "pip install -e \".[gpu]\").", file=sys.stderr)
                indice = cpu
                continue
            if not _falta_memoria(erro) or indice == len(modos) - 1:
                raise
            indice += 1

    blocos = [sem_inventadas(sem_etiquetas(bloco)) for bloco in blocos]
    blocos, escuta = _conferir(modelo, video, idioma, LOTES[modo[1]], modo[1] == "cuda", blocos)
    if nomes and modo[1] == "cuda":  # na CPU, ouvir duas vezes dobraria uma espera que já é longa
        blocos = _com_nomes(modelo, video, idioma, LOTES[modo[1]], nomes, blocos)
    saida.mkdir(parents=True, exist_ok=True)
    palavras = [p for bloco in blocos for p in bloco]
    if escuta is not None:
        palavras = tempos_da_voz.acertar(palavras, escuta)
        voz_no_som.guardar(pasta, video, escuta)
    linhas = [
        f"[{_tempo(b[0].inicio)}] " + " ".join(p.texto for p in b) for b in blocos if b
    ]
    _gravar(saida / "texto.md", "\n".join(linhas) + "\n")
    _gravar(arquivo, json.dumps([_como_dict(p) for p in palavras], ensure_ascii=False, indent=0))
    return palavras


def _como_dict(p: Palavra) -> dict:
    duvida = {"certeza": round(p.certeza, 2)} if p.certeza < certeza.DUVIDA else {}
    return {"texto": p.texto, "inicio": p.inicio, "fim": p.fim, **duvida}


def de_dez_em_dez(mostrar: Callable[[int], None]) -> Callable[[float], None]:
    """Transforma o progresso contínuo (0 a 1) em avisos a cada 10%."""
    ultimo = 0

    def progresso(fracao: float) -> None:
        nonlocal ultimo
        if (dezena := int(fracao * 10) * 10) > ultimo:
            ultimo = dezena
            mostrar(dezena)

    return progresso


def ler_palavras(pasta: Path) -> list[Palavra]:
    """As palavras do episódio, com o que a segunda escuta corrigiu e, se a diarização rodou, com quem disse cada uma.
    """
    from esteira import correcoes

    return _com_vozes(correcoes.aplicar(como_ouvidas(pasta), correcoes.ler(pasta)), pasta)


def como_ouvidas(pasta: Path) -> list[Palavra]:
    """As palavras como a transcrição escreveu, sem nenhuma correção."""
    dados = json.loads((Path(pasta) / "transcricao" / "palavras.json").read_text("utf-8"))
    return pedacos.consertar([Palavra(**p) for p in dados], fala.do_episodio(pasta))


def _com_vozes(palavras: list[Palavra], pasta: Path) -> list[Palavra]:
    from esteira.falantes import rotular
    from esteira.vozes import ErroVozes, ler_vozes

    try:
        rotulos = rotular(palavras, ler_vozes(pasta))
    except (ErroVozes, OSError, ValueError, KeyError, TypeError):
        return palavras
    return [replace(p, voz=voz or "") for p, voz in zip(palavras, rotulos)]
