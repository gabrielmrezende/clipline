"""O que é da pessoa e fica fora do repositório, na pasta do Estúdio: letras (`fontes/`), estilos guardados (`presets.json`) e
Skills próprias (`skills/<nome>/skill.toml`). O `git pull` não mexe em nada disso."""

import json
import re
import unicodedata
from collections.abc import Mapping
from pathlib import Path

from esteira import caminhos

FONTES = "fontes"
PRESETS = "presets.json"
SKILLS = "skills"
EXTENSOES = (".ttf", ".otf", ".ttc")
MAXIMO_DE_PRESETS = 30  # por Skill
DO_PROGRAMA = {  # as que já vêm, pelo nome curto
    "anton": ("Anton-Regular.ttf", {"pt": "Anton: alta e pesada", "en": "Anton: tall and heavy"}),
    "montserrat": ("Montserrat-ExtraBold.ttf", {"pt": "Montserrat: larga", "en": "Montserrat: wide"}),
    "inter": ("Inter-SemiBold.ttf", {"pt": "Inter: discreta", "en": "Inter: plain"}),
    "serifa": ("InstrumentSerif-Regular.ttf", {"pt": "Instrument Serif: de revista", "en": "Instrument Serif: magazine"}),
}


class ErroMeu(ValueError):
    """O que a pessoa pediu para guardar não dá. A mensagem diz por quê."""


def base() -> Path:
    return Path(caminhos.PASTAS.estudio)


def apelido(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")[:36].strip("-")


def marca(onde: Path | None = None) -> tuple:
    """Muda quando a pessoa põe uma letra, guarda um estilo ou edita uma Skill: quem guarda a lista sabe que envelheceu."""
    raiz = Path(onde or base())
    arquivos = [raiz / PRESETS, *sorted((raiz / FONTES).glob("*")), *sorted((raiz / SKILLS).glob("*/skill.toml"))]
    saida = []
    for arquivo in arquivos:
        try:
            saida.append((arquivo.as_posix(), arquivo.stat().st_mtime_ns))
        except OSError:
            continue
    return tuple(saida)


# --- letras -----------------------------------------------------------------------------------------------------------


def fontes(onde: Path | None = None) -> list[tuple[str, dict[str, str]]]:
    """[(id, nome nos dois idiomas)]: as do programa e as que a pessoa pôs na pasta."""
    pasta = Path(onde or base()) / FONTES
    dela = sorted(p.name for p in pasta.iterdir() if p.suffix.lower() in EXTENSOES) if pasta.is_dir() else []
    return [(nome, dict(n)) for nome, (_, n) in DO_PROGRAMA.items()] + [
        (nome, dict.fromkeys(("pt", "en"), Path(nome).stem.replace("-", " ").replace("_", " "))) for nome in dela]


def arquivo_da_fonte(identificador: str, onde: Path | None = None) -> str:
    """O arquivo da letra escolhida; "" para a de cada estilo, ou quando a letra saiu da pasta."""
    if identificador in DO_PROGRAMA:
        return DO_PROGRAMA[identificador][0]
    if not identificador or Path(identificador).name != identificador or not identificador.lower().endswith(EXTENSOES):
        return ""
    achado = Path(onde or base()) / FONTES / identificador
    return str(achado) if achado.is_file() else ""


# --- estilos guardados ---------------------------------------------------------------------------------------------------


def presets(skill: str, onde: Path | None = None) -> list[dict]:
    """[{"id", "nome", "valores"}] que a pessoa guardou para esta Skill."""
    return [p for p in _ler(onde).get(skill, []) if isinstance(p.get("id"), str) and isinstance(p.get("valores"), dict)]


def _ler(onde: Path | None) -> dict[str, list[dict]]:
    try:
        dados = json.loads((Path(onde or base()) / PRESETS).read_text("utf-8"))
        return {str(k): [p for p in v if isinstance(p, dict)] for k, v in dados.items() if isinstance(v, list)}
    except (OSError, ValueError, AttributeError):
        return {}


def _gravar(dados: dict, onde: Path | None) -> None:
    arquivo = Path(onde or base()) / PRESETS
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    caminhos.garantir_escrita(arquivo, base_extra=arquivo.parent)
    caminhos.gravar_atomico(arquivo, json.dumps(dados, ensure_ascii=False, indent=1) + "\n", newline="\n")


def guardar_preset(skill: str, nome: str, valores: Mapping[str, object], onde: Path | None = None) -> str:
    """O id do estilo guardado. O mesmo nome de novo troca o que havia."""
    nome = " ".join(nome.split())[:60]
    if not apelido(nome):
        raise ErroMeu("dê um nome com letras ou números ao estilo")
    dados, identificador = _ler(onde), f"meu-{apelido(nome).removeprefix('meu-')}"
    lista = [p for p in dados.get(skill, []) if p.get("id") != identificador]
    if len(lista) >= MAXIMO_DE_PRESETS:
        raise ErroMeu(f"já há {MAXIMO_DE_PRESETS} estilos guardados nesta Skill: tire um antes")
    dados[skill] = [*lista, {"id": identificador, "nome": nome, "valores": dict(valores)}]
    _gravar(dados, onde)
    return identificador


def tirar_preset(skill: str, identificador: str, onde: Path | None = None) -> bool:
    dados = _ler(onde)
    ficam = [p for p in dados.get(skill, []) if p.get("id") != identificador]
    if len(ficam) == len(dados.get(skill, [])):
        return False
    dados[skill] = ficam
    _gravar(dados, onde)
    return True


def tirar_estilo(skill: str, identificador: str, onde: Path | None = None) -> None:
    """Tira um estilo guardado, se nenhum vídeo depende dele."""
    from esteira.estudio.projeto import todos

    if usam := [p.nome or p.id for p in todos(onde) if p.skill == skill and p.preset == identificador]:
        raise ErroMeu(f"este estilo ainda é usado em: {', '.join(usam[:5])}. Mude o estilo desses vídeos antes")
    if not tirar_preset(skill, identificador, onde):
        raise ErroMeu(f"não há um estilo guardado com o nome {identificador}")


# --- Skills próprias -------------------------------------------------------------------------------------------------------

MODELO = '''# Skill sua. Fica na pasta do Estúdio, fora do repositório: o `git pull` não mexe nela.
# O que não estiver aqui vem de "{de}". Rode `clipline skills {id}` para conferir.
id = "{id}"
base = "{de}"
nome = {nome}
descricao = {descricao}

# O que o agente precisa respeitar quando decide por você. Escreva como falaria com um editor.
regras = """
{regras}
"""

# O valor de fábrica de cada ajuste. `clipline skills {de}` mostra todos os nomes.
{ajustes}
'''


def nova_skill(nome: str, de, onde: Path | None = None) -> Path:
    """Cria a pasta de uma Skill nova a partir de `de` (registro.Skill). Nunca escreve por cima de uma que existe."""
    identificador = apelido(nome)
    if len(identificador) < 2 or not identificador[0].isalpha():
        raise ErroMeu("o nome da Skill precisa começar com uma letra e ter duas ou mais")
    arquivo = Path(onde or base()) / SKILLS / identificador / "skill.toml"
    if arquivo.exists():
        raise ErroMeu(f"já existe a sua Skill {identificador}: {arquivo}")
    ajustes = "\n".join(
        f"# [parametros.{p.id}]\n# padrao = {json.dumps(p.padrao, ensure_ascii=False)}" for p in de.parametros if p.tipo != "lista")
    texto = MODELO.format(id=identificador, de=de.id, nome=json.dumps(nome, ensure_ascii=False), ajustes=ajustes,
                          descricao=json.dumps(de.descricao["pt"], ensure_ascii=False), regras=de.regras.replace('"""', "'''"))
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    caminhos.garantir_escrita(arquivo, base_extra=arquivo.parent)
    caminhos.gravar_atomico(arquivo, texto, newline="\n")
    return arquivo
