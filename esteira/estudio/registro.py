"""As Skills do Estúdio, declaradas em arquivo: `estudio/skills/<nome>/skill.toml`. Skill nova é uma pasta nova.

O arquivo diz o que a Skill precisa receber, o que dá para ajustar, os presets e as regras para o agente. A montagem
(`montagens/`) transforma isso numa timeline; várias Skills podem usar a mesma.

As Skills e os estilos que a pessoa criou (`meus.py`) entram na mesma lista, depois das que vêm com o programa."""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

from esteira.caminhos import AUTOMACAO
from esteira.estudio import meus

PASTA = AUTOMACAO / "estudio" / "skills"
COMUNS = "comuns.toml"
TIPOS_DE_ENTRADA = ("video", "imagem", "audio", "texto")
PORTAS = ("", "cortes")
MEDIDAS = ("fala", "silencios", "cenas", "rostos", "textos", "ritmo", "volume")
TIPOS_DE_PARAMETRO = ("numero", "escolha", "sim_nao", "texto", "cor", "lista")
IDIOMAS = ("pt", "en")
CATEGORIAS = ("conversa", "venda", "cinema", "narracao", "texto", "comparacao")
_ID = re.compile(r"[a-z][a-z0-9-]{1,40}")
_COR = re.compile(r"#[0-9a-fA-F]{6}")
TEXTO_MAXIMO = 4000


class ErroSkill(ValueError):
    """skill.toml ou ajuste fora do formato."""


@dataclass(frozen=True)
class Entrada:
    papel: str
    tipos: tuple[str, ...]
    minimo: int
    maximo: int
    nome: Mapping[str, str]
    ajuda: Mapping[str, str]
    medir: tuple[str, ...] = ()  # o que se mede de cada arquivo daqui (analise.MEDIDAS)


AUTOMATICA = "auto"  # a voz que o programa escolhe: a natural, onde foi instalada
_VOZ = re.compile(r"[a-z]{2}-[a-z]+\d?")


@dataclass(frozen=True)
class Parametro:
    id: str
    tipo: str
    padrao: object
    nome: Mapping[str, str]
    ajuda: Mapping[str, str]
    minimo: float = 0
    maximo: float = 0
    passo: float = 1
    unidade: str = ""
    opcoes: tuple[tuple[str, Mapping[str, str]], ...] = ()
    grupo: str = "estilo"

    def conferir(self, valor) -> object:
        """O valor aceito, ou ErroSkill dizendo o que serve."""
        if self.tipo == "numero":
            if isinstance(valor, str):
                try:
                    valor = float(valor.replace(",", "."))
                except ValueError:
                    raise ErroSkill(f"{self.id}: precisa ser um número") from None
            if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not self.minimo <= valor <= self.maximo:
                raise ErroSkill(f"{self.id}: use um número de {self.minimo:g} a {self.maximo:g}")
            return int(valor) if float(valor).is_integer() else float(valor)
        if self.tipo == "sim_nao":
            if isinstance(valor, str):
                valor = {"sim": True, "true": True, "yes": True, "não": False, "nao": False, "false": False, "no": False}.get(valor.lower())
            if not isinstance(valor, bool):
                raise ErroSkill(f"{self.id}: use sim ou não")
            return valor
        if self.tipo == "escolha":
            aceitas = [o for o, _ in self.opcoes]
            if AUTOMATICA in aceitas and isinstance(valor, str) and _VOZ.fullmatch(valor):
                return valor if valor in aceitas else AUTOMATICA  # a voz escolhida noutro computador, que aqui não está instalada
            if valor not in aceitas:
                raise ErroSkill(f"{self.id}: use um destes: {', '.join(aceitas)}")
            return valor
        if self.tipo == "cor":
            if valor != "" and not (isinstance(valor, str) and _COR.fullmatch(valor)):
                raise ErroSkill(f"{self.id}: use uma cor como #FFE500")
            return valor.upper() if valor else ""
        if self.tipo == "lista":
            if isinstance(valor, str):
                valor = [v.strip() for v in valor.splitlines() if v.strip()]
            if not isinstance(valor, (list, tuple)) or not all(isinstance(v, str) for v in valor) or len(valor) > 30:
                raise ErroSkill(f"{self.id}: precisa ser uma lista de até 30 textos")
            return [v.strip()[:300] for v in valor if v.strip()]
        if not isinstance(valor, str) or len(valor) > TEXTO_MAXIMO:
            raise ErroSkill(f"{self.id}: precisa ser um texto de até {TEXTO_MAXIMO} letras")
        return valor.strip()


@dataclass(frozen=True)
class Preset:
    id: str
    nome: Mapping[str, str]
    descricao: Mapping[str, str]
    valores: Mapping[str, object]


@dataclass(frozen=True)
class Skill:
    id: str
    versao: int
    nome: Mapping[str, str]
    descricao: Mapping[str, str]
    resultado: Mapping[str, str]
    categoria: str
    montagem: str
    entradas: tuple[Entrada, ...]
    parametros: tuple[Parametro, ...]
    presets: tuple[Preset, ...]
    formatos: tuple[str, ...]
    regras: str = ""
    combina_com: tuple[str, ...] = ()
    precisa: tuple[str, ...] = ()  # "transcricao", "voz", "agente": o que falta aparece antes de começar
    porta: str = ""  # "cortes": quem faz é o `fazer`, do vídeo longo aos cortes; aqui ficam só a escolha e os ajustes
    pasta: Path = field(default=PASTA, compare=False)

    def parametro(self, identificador: str) -> Parametro:
        for parametro in self.parametros:
            if parametro.id == identificador:
                return parametro
        raise ErroSkill(f"{identificador}: a Skill {self.id} não tem esse ajuste")

    def preset(self, identificador: str = "") -> Preset:
        if not identificador:
            return self.presets[0]
        for preset in self.presets:
            if preset.id == identificador:
                return preset
        raise ErroSkill(f"preset {identificador} não existe em {self.id}; há: {', '.join(p.id for p in self.presets)}")

    def ajustes(self, preset: str = "", pedidos: Mapping[str, object] | None = None) -> dict[str, object]:
        """O valor de cada parâmetro: o padrão, o do preset por cima e o da pessoa por último."""
        valores = {p.id: p.padrao for p in self.parametros} | dict(self.preset(preset).valores)
        for nome, valor in (pedidos or {}).items():
            valores[nome] = self.parametro(nome).conferir(valor)
        return valores


def _dois_idiomas(dados: Mapping, campo: str, onde: str, obrigatorio: bool = True) -> dict[str, str]:
    valor = dados.get(campo)
    if isinstance(valor, str) and valor.strip():  # numa Skill da pessoa, um texto só serve aos dois
        return dict.fromkeys(IDIOMAS, valor.strip())
    if valor is None and not obrigatorio:
        return dict.fromkeys(IDIOMAS, "")
    if not isinstance(valor, Mapping) or not all(isinstance(valor.get(i), str) and valor[i].strip() for i in IDIOMAS):
        raise ErroSkill(f"{onde}.{campo}: precisa ter o texto em {' e '.join(IDIOMAS)}")
    return {i: valor[i].strip() for i in IDIOMAS}


def _vozes() -> list[tuple[str, Mapping[str, str]]]:
    from esteira.estudio import voz

    return [(AUTOMATICA, {"pt": "A melhor deste computador", "en": "The best one on this computer"}),
            *((v.id, {i: f"{v.nome[i]} ({v.tom[i]})" for i in IDIOMAS}) for v in voz.vozes("pt"))]


def _parametro(identificador: str, dados: Mapping, onde: str) -> Parametro:
    onde = f"{onde}.{identificador}"
    tipo = dados.get("tipo")
    if tipo not in TIPOS_DE_PARAMETRO:
        raise ErroSkill(f"{onde}.tipo: use um destes: {', '.join(TIPOS_DE_PARAMETRO)}")
    aceitos = {"tipo", "padrao", "nome", "ajuda", "minimo", "maximo", "passo", "unidade", "opcoes", "opcoes_de", "grupo"}
    if estranhos := sorted(set(dados) - aceitos):
        raise ErroSkill(f"{onde}.{estranhos[0]}: campo desconhecido")
    if "padrao" not in dados:
        raise ErroSkill(f"{onde}.padrao: falta o valor padrão")
    opcoes = tuple((o["id"], _dois_idiomas(o, "nome", f"{onde}.opcoes")) for o in dados.get("opcoes", []))
    if dados.get("opcoes_de") == "vozes":  # as da narração, que mudam com o motor instalado
        opcoes += tuple(_vozes())
    if dados.get("opcoes_de") == "fontes":  # as do programa e as da pasta da pessoa
        opcoes += tuple(meus.fontes())
    if tipo == "escolha" and len(opcoes) < 2:
        raise ErroSkill(f"{onde}.opcoes: uma escolha precisa de pelo menos duas opções")
    parametro = Parametro(
        identificador, tipo, dados["padrao"], _dois_idiomas(dados, "nome", onde), _dois_idiomas(dados, "ajuda", onde, False),
        dados.get("minimo", 0), dados.get("maximo", 0), dados.get("passo", 1), dados.get("unidade", ""), opcoes,
        dados.get("grupo", "estilo"))
    parametro.conferir(parametro.padrao)
    return parametro


def _ler_toml(arquivo: Path) -> dict:
    try:
        return tomllib.loads(arquivo.read_text("utf-8"))
    except FileNotFoundError:
        raise ErroSkill(f"não achei {arquivo}") from None
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as erro:
        raise ErroSkill(f"{arquivo.parent.name}/{arquivo.name} ilegível: {erro}") from None


def _em_cima_de(base: str, dados: dict) -> dict:
    """A Skill `base`, do programa, com o que `dados` muda. Dos ajustes, só os campos escritos."""
    if not _ID.fullmatch(base) or not (PASTA / base / "skill.toml").is_file():
        raise ErroSkill(f"{dados.get('id', '')}.base: não existe a Skill {base!r}")
    de_baixo = _ler_toml(PASTA / base / "skill.toml")
    parametros = {nome: dict(valor) for nome, valor in de_baixo.get("parametros", {}).items()}
    for nome, valor in dados.get("parametros", {}).items():
        parametros[nome] = {**parametros.get(nome, {}), **valor}
    presets = dados.get("presets") or de_baixo.get("presets", {})
    if not dados.get("presets"):
        # O padrão que a pessoa escreveu vale também no primeiro estilo, que é o de quem não escolhe nenhum.
        primeiro = next(iter(presets), "")
        escritos = {n for n, v in dados.get("parametros", {}).items() if "padrao" in v}
        presets = {n: ({**p, "valores": {k: v for k, v in p.get("valores", {}).items() if k not in escritos}} if n == primeiro else p)
                   for n, p in presets.items()}
    return {**de_baixo, **dados, "parametros": parametros, "presets": presets}


def ler_skill(pasta: Path) -> Skill:
    """Lê e confere tudo: um erro no arquivo aparece aqui, com o campo, e não no meio de uma montagem."""
    pasta = Path(pasta)
    dados = _ler_toml(pasta / "skill.toml")
    if base := dados.pop("base", ""):
        dados = _em_cima_de(str(base), dados)
    onde = pasta.name
    identificador = str(dados.get("id", ""))
    if not _ID.fullmatch(identificador) or identificador != pasta.name:
        raise ErroSkill(f"{onde}.id: precisa ser o nome da pasta, em minúsculas e com hífen")
    from esteira.estudio.linha import FORMATOS

    aceitos = {"id", "versao", "nome", "descricao", "resultado", "categoria", "montagem", "entradas", "parametros", "presets",
               "formatos", "regras", "combina_com", "precisa", "comuns", "porta"}
    if estranhos := sorted(set(dados) - aceitos):
        raise ErroSkill(f"{onde}.{estranhos[0]}: campo desconhecido")
    if dados.get("categoria") not in CATEGORIAS:
        raise ErroSkill(f"{onde}.categoria: use um destes: {', '.join(CATEGORIAS)}")
    if dados.get("porta", "") not in PORTAS:
        raise ErroSkill(f"{onde}.porta: use {' ou '.join(p for p in PORTAS if p)}, ou não ponha")
    formatos = tuple(dados.get("formatos", ["9:16"]))
    if not formatos or not set(formatos) <= set(FORMATOS):
        raise ErroSkill(f"{onde}.formatos: use alguns destes: {', '.join(FORMATOS)}")
    entradas = []
    for i, e in enumerate(dados.get("entradas", [])):
        lugar = f"{onde}.entradas[{i}]"
        tipos = tuple(e.get("tipos", ()))
        if not tipos or not set(tipos) <= set(TIPOS_DE_ENTRADA):
            raise ErroSkill(f"{lugar}.tipos: use alguns destes: {', '.join(TIPOS_DE_ENTRADA)}")
        minimo, maximo = int(e.get("minimo", 1)), int(e.get("maximo", 1))
        if not 0 <= minimo <= maximo or maximo < 1:
            raise ErroSkill(f"{lugar}: minimo e maximo não combinam")
        medir = tuple(e.get("medir", ()))
        if not set(medir) <= set(MEDIDAS):
            raise ErroSkill(f"{lugar}.medir: use alguns destes: {', '.join(MEDIDAS)}")
        entradas.append(Entrada(str(e.get("papel", "")), tipos, minimo, maximo, _dois_idiomas(e, "nome", lugar),
                                _dois_idiomas(e, "ajuda", lugar, False), medir))
    if not entradas or len({e.papel for e in entradas}) != len(entradas) or not all(e.papel for e in entradas):
        raise ErroSkill(f"{onde}.entradas: cada entrada precisa de um papel diferente")
    comuns = {}
    if dados.get("comuns"):
        do_lado = pasta.parent / COMUNS
        comuns = _ler_toml(do_lado if do_lado.is_file() else PASTA / COMUNS).get("parametros", {})
    brutos = {}
    for nome in dados.get("comuns", []):
        if nome not in comuns:
            raise ErroSkill(f"{onde}.comuns: {nome} não está em {COMUNS}")
        brutos[nome] = comuns[nome]
    for nome, valor in dados.get("parametros", {}).items():
        brutos[nome] = {**brutos.get(nome, {}), **valor}
    parametros = tuple(_parametro(nome, valor, f"{onde}.parametros") for nome, valor in brutos.items())
    por_id = {p.id: p for p in parametros}
    presets = []
    for nome, valor in dados.get("presets", {}).items():
        lugar = f"{onde}.presets.{nome}"
        valores = {}
        for chave, v in valor.get("valores", {}).items():
            if chave not in por_id:
                raise ErroSkill(f"{lugar}.valores.{chave}: a Skill não tem esse parâmetro")
            valores[chave] = por_id[chave].conferir(v)
        presets.append(Preset(nome, _dois_idiomas(valor, "nome", lugar), _dois_idiomas(valor, "descricao", lugar), valores))
    if not presets:
        raise ErroSkill(f"{onde}.presets: falta pelo menos um")
    return Skill(
        identificador, int(dados.get("versao", 1)), _dois_idiomas(dados, "nome", onde), _dois_idiomas(dados, "descricao", onde),
        _dois_idiomas(dados, "resultado", onde), dados["categoria"], str(dados.get("montagem", "")), tuple(entradas), parametros,
        tuple(presets), formatos, str(dados.get("regras", "")).strip(), tuple(dados.get("combina_com", ())),
        tuple(dados.get("precisa", ())), str(dados.get("porta", "")), pasta)


GUARDADO = {"pt": "Guardado por você.", "en": "Saved by you."}


def _com_os_guardados(skill: Skill) -> Skill:
    """Os estilos que a pessoa guardou, depois dos que vêm prontos. O valor que não serve mais volta para o padrão."""
    novos = []
    for guardado in meus.presets(skill.id):
        valores = {}
        for nome, valor in guardado["valores"].items():
            try:
                valores[nome] = skill.parametro(nome).conferir(valor)
            except ErroSkill:
                continue
        if guardado["id"] not in {p.id for p in skill.presets}:
            novos.append(Preset(guardado["id"], dict.fromkeys(IDIOMAS, str(guardado.get("nome") or guardado["id"])), GUARDADO, valores))
    return replace(skill, presets=(*skill.presets, *novos)) if novos else skill


ERROS: dict[str, str] = {}  # Skill da pessoa que não abriu: o motivo. As outras continuam na lista


@lru_cache(maxsize=4)
def _todas(pasta: Path, marca: tuple = ()) -> tuple[Skill, ...]:
    prontas = [ler_skill(p) for p in sorted(pasta.iterdir()) if (p / "skill.toml").is_file()] if pasta.is_dir() else []
    if pasta != PASTA:
        return tuple(prontas)
    ERROS.clear()
    dela, nomes = meus.base() / meus.SKILLS, {s.id for s in prontas}
    for p in sorted(dela.iterdir()) if dela.is_dir() else ():
        if not (p / "skill.toml").is_file():
            continue
        try:
            if p.name in nomes:
                raise ErroSkill(f"{p.name}: já existe uma Skill do programa com este nome; mude o da sua")
            prontas.append(ler_skill(p))
        except (ErroSkill, TypeError, ValueError, KeyError, AttributeError) as erro:
            ERROS[p.name] = str(erro)
    return tuple(_com_os_guardados(s) for s in prontas)


def todas(pasta: Path = PASTA) -> tuple[Skill, ...]:
    pasta = Path(pasta)
    return _todas(pasta, meus.marca() if pasta == PASTA else ())


def achar(identificador: str, pasta: Path = PASTA) -> Skill:
    for skill in todas(pasta):
        if skill.id == identificador:
            return skill
    if pasta == PASTA and identificador in ERROS:
        raise ErroSkill(f"a sua Skill não abriu: {ERROS[identificador]}")
    raise ErroSkill(f"não existe a Skill {identificador!r}; há: {', '.join(s.id for s in todas(pasta)) or 'nenhuma'}")
