"""O fuso horário do canal ([canal] fuso no clipline.toml) e as contas com hora de relógio.

Só usa a biblioteca padrão, porque o `clipline init` roda antes do venv. No Windows a base de fusos vem do pacote
tzdata. Sem ele, Brasília continua valendo como sempre (-03:00, sem horário de verão desde 2019): quem já usava a
esteira não precisa instalar nada depois do `git pull`.
"""

import os
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

PADRAO = "America/Sao_Paulo"
BRASILIA = timezone(timedelta(hours=-3))
FORMATO = r"[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+)*"
SEM_BASE = ("falta a lista de fusos do mundo para usar {nome}: instale com "
            "python -m pip install tzdata, no Python do .venv")
# As cidades que mudam de nome em português. As outras saem do próprio nome do fuso ("America/Chicago").
CIDADES = {
    "America/Sao_Paulo": "Brasília", "America/Araguaina": "Araguaína", "America/Asuncion": "Assunção",
    "America/Belem": "Belém", "America/Bogota": "Bogotá", "America/Cuiaba": "Cuiabá", "America/Havana": "Havana",
    "America/Maceio": "Maceió", "America/Mexico_City": "Cidade do México", "America/Montevideo": "Montevidéu",
    "America/New_York": "Nova York", "America/Noronha": "Fernando de Noronha", "America/Panama": "Panamá",
    "Africa/Johannesburg": "Joanesburgo", "Asia/Dubai": "Dubai", "Asia/Hong_Kong": "Hong Kong",
    "Asia/Jerusalem": "Jerusalém", "Asia/Seoul": "Seul", "Asia/Shanghai": "Xangai", "Asia/Singapore": "Singapura",
    "Asia/Tokyo": "Tóquio", "Atlantic/Azores": "Açores", "Atlantic/Cape_Verde": "Cabo Verde",
    "Europe/Amsterdam": "Amsterdã", "Europe/Athens": "Atenas", "Europe/Berlin": "Berlim",
    "Europe/Brussels": "Bruxelas", "Europe/Copenhagen": "Copenhague", "Europe/Lisbon": "Lisboa",
    "Europe/London": "Londres", "Europe/Luxembourg": "Luxemburgo", "Europe/Madrid": "Madri",
    "Europe/Moscow": "Moscou", "Europe/Prague": "Praga", "Europe/Rome": "Roma", "Europe/Stockholm": "Estocolmo",
    "Europe/Vienna": "Viena", "Europe/Warsaw": "Varsóvia", "Europe/Zurich": "Zurique",
}


class ErroFuso(ValueError):
    pass


class HoraInexistente(ErroFuso):
    """O relógio adianta e pula esta hora; `seguinte` é a hora que o relógio mostra no lugar dela."""

    def __init__(self, pedida: datetime, seguinte: datetime) -> None:
        super().__init__(f"{pedida:%H:%M} não existe em {pedida:%d/%m/%Y}: o relógio adianta nesse dia. "
                         f"Use {seguinte:%H:%M}")
        self.seguinte = seguinte


# --- nomes ----------------------------------------------------------------------------------------------------------


def _abrir(nome: str) -> ZoneInfo | None:
    try:
        return ZoneInfo(nome)
    except (KeyError, ValueError, OSError):  # não existe; nome proibido ("../x"); uma pasta da base ("America")
        return None


def tem_base() -> bool:
    return _abrir("Europe/London") is not None


def conferir(nome: str) -> str | None:
    """O problema do nome, ou None. Sem a base de fusos só dá para olhar o formato; `zona` diz o que instalar."""
    if nome == PADRAO or _abrir(nome) is not None:
        return None
    if not tem_base() and re.fullmatch(FORMATO, nome):
        return None
    return f'não conheço o fuso {nome!r}; use um nome como "America/Sao_Paulo", "Europe/Lisbon" ou "America/New_York"'


def zona(nome: str) -> tzinfo:
    achada = _abrir(nome)
    if achada is not None:
        return achada
    if nome == PADRAO:
        return BRASILIA
    raise ErroFuso(conferir(nome) or SEM_BASE.format(nome=nome))


def cidade(nome: str) -> str:
    """Como as pessoas chamam o fuso: "Brasília", "Nova York", "Chicago"."""
    return CIDADES.get(nome) or nome.rsplit("/", 1)[-1].replace("_", " ")


# --- hora de relógio ------------------------------------------------------------------------------------------------


def no_fuso(data: datetime, fuso: tzinfo) -> datetime:
    """A hora de relógio `data` (sem fuso) neste fuso. A que acontece duas vezes vale pela primeira."""
    marcada = data.replace(tzinfo=fuso, fold=0)
    volta = marcada.astimezone(timezone.utc).astimezone(fuso)
    if volta.replace(tzinfo=None, fold=0) != data.replace(fold=0):
        raise HoraInexistente(data, volta)
    return marcada


def hora_mais_proxima(data: datetime, fuso: tzinfo) -> datetime:
    """Como `no_fuso`, mas a hora que o relógio pula vira a que ele mostra no lugar dela."""
    try:
        return no_fuso(data, fuso)
    except HoraInexistente as erro:
        return erro.seguinte


def acontece_duas_vezes(data: datetime) -> bool:
    """O relógio atrasa e passa duas vezes por esta hora."""
    return data.replace(fold=0).utcoffset() != data.replace(fold=1).utcoffset()


# --- o fuso deste computador ----------------------------------------------------------------------------------------


def _de_uma_cidade(nome: str | None) -> str | None:
    """Só nomes de lugar. "Etc/UTC" num servidor ou contêiner quer dizer que ninguém escolheu um fuso."""
    if not nome or "/" not in nome or nome.startswith("Etc/") or conferir(nome):
        return None
    return nome


def do_caminho(caminho: str) -> str | None:
    """De "/usr/share/zoneinfo/Europe/Lisbon" (o destino do /etc/localtime no Linux e no macOS), "Europe/Lisbon"."""
    achado = re.search(r"/zoneinfo[^/]*/(?:posix/|right/)?(.+)$", caminho)
    return achado.group(1) if achado else None


def _do_windows() -> str | None:
    """O ICU que vem com o Windows 10 e 11 já responde com o nome da base IANA."""
    import ctypes

    for biblioteca in ("icu", "icuin"):
        try:
            perguntar = ctypes.WinDLL(biblioteca).ucal_getDefaultTimeZone
        except (OSError, AttributeError):
            continue
        perguntar.argtypes = [ctypes.c_wchar_p, ctypes.c_int32, ctypes.POINTER(ctypes.c_int)]
        perguntar.restype = ctypes.c_int32
        nome, erro = ctypes.create_unicode_buffer(128), ctypes.c_int(0)
        if perguntar(nome, len(nome), ctypes.byref(erro)) > 0 and erro.value <= 0:
            return nome.value
    return None


def _do_posix() -> str | None:
    try:
        escrito = Path("/etc/timezone").read_text("utf-8").strip()
    except (OSError, UnicodeDecodeError):
        escrito = ""
    return _de_uma_cidade(do_caminho(os.path.realpath("/etc/localtime"))) or escrito


def do_computador(ambiente: Mapping[str, str] = os.environ, ler=None) -> str | None:
    """O fuso deste computador pelo nome da base IANA; None quando não dá para saber."""
    ler = ler or (_do_windows if os.name == "nt" else _do_posix)
    return _de_uma_cidade(ambiente.get("TZ", "").lstrip(":")) or _de_uma_cidade(ler())
