from dataclasses import dataclass, field


@dataclass
class Palavra:
    texto: str
    inicio: float
    fim: float
    voz: str = field(default="", compare=False)  # da diarização, quando o episódio tem vozes.json
    certeza: float = field(default=1.0, compare=False)  # quanto o Whisper confiou nela; só as duvidosas são gravadas


@dataclass
class Corte:
    numero: int
    titulo: str
    inicio: float
    fim: float
    clima: str
    instagram: bool = False
    data: str = ""
    gancho: str = ""  # o texto dos primeiros segundos; vazio: o corte não tem


@dataclass
class Edicao:
    inicio: float
    fim: float
    motivo: str
    texto: str


@dataclass
class Cue:
    inicio: float
    fim: float
    linhas: list[str]
    destaque: str | None = None
    # [início, fim] de cada palavra das linhas, na ordem; usado pela legenda "palavra". Fora da comparação:
    # duas telas com o mesmo texto e tempo continuam iguais.
    palavras: list[list[float]] | None = field(default=None, compare=False)
    # Cada palavra como saiu da transcrição (caixa e pontuação) e quem a disse, para outro estilo quebrar de novo.
    originais: list[str] | None = field(default=None, compare=False)
    vozes: list[str] | None = field(default=None, compare=False)
