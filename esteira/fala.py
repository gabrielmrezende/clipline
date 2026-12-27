"""O idioma que se fala em cada episódio.

Com `[transcricao] idioma = "auto"` (o padrão), quem descobre é o Whisper, em cinco pontos do episódio, e a resposta fica
em `transcricao/idioma.json`. Um código no `clipline.toml` ("pt", "en", "es"...) vale para tudo e dispensa a descoberta.

As etapas perguntam `idioma()`. As que recebem a pasta de um episódio são marcadas com `no_idioma_do_episodio`, e o
painel, que cuida de vários ao mesmo tempo, não mistura um com o outro.
"""

import functools
import inspect
import json
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from esteira import caminhos, config, som
from esteira.idiomas import PADRAO
from esteira.midia import ErroMidia, duracao_audio

ARQUIVO = "idioma.json"
AUTO = "auto"
PONTOS = (0.08, 0.28, 0.5, 0.72, 0.9)  # do episódio: a abertura pode ser uma vinheta ou uma citação em outra língua
TRECHO = 30  # segundos: a janela do Whisper
_DO_EPISODIO: ContextVar[str | None] = ContextVar("idioma_do_episodio", default=None)


def do_episodio(pasta: Path) -> str:
    """O idioma do episódio desta pasta (ou da pasta de um corte dele). Sem descoberta ainda, o padrão."""
    escrito = config.atual().transcricao_idioma
    if escrito != AUTO:
        return escrito
    for raiz in (Path(pasta), Path(pasta).parent):
        try:
            codigo = json.loads((raiz / "transcricao" / ARQUIVO).read_text("utf-8"))["idioma"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(codigo, str) and codigo.isalpha():
            return codigo
    return PADRAO


def idioma() -> str:
    """O do episódio em que esta etapa está; fora de um episódio, o do canal."""
    escrito = config.atual().transcricao_idioma
    return _DO_EPISODIO.get() or (PADRAO if escrito == AUTO else escrito)


@contextmanager
def em(idioma: str) -> Iterator[None]:
    """O que roda aqui dentro escreve neste idioma (a legenda traduzida)."""
    marca = _DO_EPISODIO.set(idioma)
    try:
        yield
    finally:
        _DO_EPISODIO.reset(marca)


def no_episodio(pasta: Path):
    return em(do_episodio(pasta))


def no_idioma_do_episodio(funcao: Callable) -> Callable:
    """Para funções cujo primeiro argumento é a pasta do episódio ou do corte."""

    primeiro = next(iter(inspect.signature(funcao).parameters))

    @functools.wraps(funcao)
    def com_idioma(*args, **kwargs):
        with no_episodio(args[0] if args else kwargs[primeiro]):
            return funcao(*args, **kwargs)

    return com_idioma


def guardar(pasta: Path, codigo: str, certeza: float) -> None:
    arquivo = Path(pasta) / "transcricao" / ARQUIVO
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    caminhos.gravar_atomico(arquivo, json.dumps({"idioma": codigo, "certeza": round(certeza, 3)}) + "\n", newline="\n")


def _amostra(video: Path, inicio: float):
    return som.ler(video, inicio, TRECHO)


def descobrir(modelo, video: Path) -> tuple[str, float]:
    """(código, certeza). Soma o que o modelo achou em cada ponto, e trecho mudo pesa pouco. `modelo` é o do faster-whisper."""
    detectar = getattr(getattr(modelo, "model", modelo), "detect_language", None)
    if detectar is None:
        return PADRAO, 0.0
    pontos: Counter[str] = Counter()
    ouvidos = 0
    try:
        duracao = duracao_audio(video)
        for ponto in PONTOS:
            audio = _amostra(video, max(0.0, duracao * ponto - TRECHO / 2))
            if len(audio) < som.TAXA or abs(audio).max() < 0.01:
                continue
            for codigo, chance in detectar(audio=audio)[2]:
                pontos[codigo] += chance
            ouvidos += 1
    except ErroMidia:
        return PADRAO, 0.0
    if not ouvidos:
        return PADRAO, 0.0
    codigo, soma = pontos.most_common(1)[0]
    return codigo, soma / ouvidos
