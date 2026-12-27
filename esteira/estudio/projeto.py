"""Um vídeo do Estúdio: a pasta com o pedido, os arquivos da pessoa, a proposta, o que ela mudou e o resultado.

Os arquivos dela entram por ligação ou cópia e nunca são alterados. Tudo o que foi decidido fica em arquivos de texto:
fechar o programa no meio não perde nada."""

import json
import os
import re
import shutil
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path

from esteira import caminhos
from esteira.estudio import registro
from esteira.estudio.quadros import Medidas, medir
from esteira.midia import ErroMidia

ARQUIVO = "projeto.json"
PROPOSTA = "proposta.json"
MIDIAS = "midias"
FINAL, PREVIA = "video.mp4", "previa.mp4"
VERSAO = 1
TEXTOS = {".txt", ".md"}
MAIOR_TEXTO = 200_000  # bytes


class ErroProjeto(ValueError):
    """Pedido que não dá para atender. A mensagem diz o que fazer."""


@dataclass(frozen=True)
class Material:
    papel: str
    arquivo: str  # dentro da pasta do projeto
    nome: str  # como a pessoa o conhece
    tipo: str  # registro.TIPOS_DE_ENTRADA


@dataclass(frozen=True)
class Projeto:
    pasta: Path
    nome: str
    skill: str
    preset: str = ""
    formato: str = "9:16"
    idioma: str = ""  # vazio: o da fala, ou o do canal
    pedido: str = ""  # nas palavras da pessoa
    ajustes: Mapping[str, object] = field(default_factory=dict)  # só o que ela mudou do preset
    materiais: tuple[Material, ...] = ()
    criado: str = ""
    tentativa: int = 0  # sobe quando a pessoa pede outra proposta com o mesmo pedido

    @property
    def id(self) -> str:
        return self.pasta.name

    def do_papel(self, papel: str) -> list[Material]:
        return [m for m in self.materiais if m.papel == papel]


def base() -> Path:
    """Onde ficam os vídeos do Estúdio: ao lado das pastas do canal."""
    return caminhos.PASTAS.estudio


def _apelido(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")[:48].strip("-") or "video"


def tipo_do_arquivo(arquivo: Path) -> tuple[str, Medidas | None]:
    """O que o arquivo é de verdade, e não o que a extensão diz. Ilegível: ErroProjeto com o que fazer."""
    arquivo = Path(arquivo)
    if not arquivo.is_file():
        raise ErroProjeto(f"não achei o arquivo {arquivo}")
    if arquivo.stat().st_size == 0:
        raise ErroProjeto(f"{arquivo.name} está vazio. Copie o arquivo de novo.")
    if arquivo.suffix.lower() in TEXTOS:
        if arquivo.stat().st_size > MAIOR_TEXTO:
            raise ErroProjeto(f"{arquivo.name} é grande demais para um roteiro")
        return "texto", None
    try:
        medidas = medir(arquivo)
    except ErroMidia as erro:
        raise ErroProjeto(f"{arquivo.name} não abre: está incompleto ou não é vídeo, foto nem som.") from erro
    if medidas.parada:
        return "imagem", medidas
    if medidas.largura and medidas.altura:
        return "video", medidas
    if medidas.tem_som:
        return "audio", medidas
    raise ErroProjeto(f"{arquivo.name} não tem imagem nem som")


def _papel_para(skill: registro.Skill, tipo: str, ja: Sequence[Material]) -> registro.Entrada:
    """Onde entra um arquivo sem papel dito: na primeira entrada desse tipo que ainda precisa de arquivo, ou que aceita."""
    servem = [e for e in skill.entradas if tipo in e.tipos]
    if not servem:
        aceitos = sorted({t for e in skill.entradas for t in e.tipos})
        raise ErroProjeto(f"a Skill {skill.nome['pt']} não usa {tipo}; ela aceita: {', '.join(aceitos)}")
    quantos = {e.papel: sum(m.papel == e.papel for m in ja) for e in servem}
    for entrada in servem:
        if quantos[entrada.papel] < entrada.minimo:
            return entrada
    for entrada in servem:
        if quantos[entrada.papel] < entrada.maximo:
            return entrada
    raise ErroProjeto(f"já há arquivos demais para {servem[0].nome['pt']} (até {servem[0].maximo})")


def _trazer(origem: Path, destino: Path) -> None:
    """Liga o arquivo à pasta do projeto, sem ocupar espaço de novo. Em outro disco, copia."""
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def adicionar(projeto: Projeto, arquivo: Path, papel: str = "", nome: str = "", no_lugar_de: str = "") -> Projeto:
    """`no_lugar_de`: o arquivo que sai, no mesmo papel e na mesma posição. Se o novo for recusado, o antigo continua."""
    if no_lugar_de:
        onde = next((i for i, m in enumerate(projeto.materiais) if m.arquivo == no_lugar_de), None)
        if onde is None:
            raise ErroProjeto(f"{no_lugar_de} não está neste projeto")
        ficam = (*projeto.materiais[:onde], *projeto.materiais[onde + 1:])
        novo = adicionar(replace(projeto, materiais=ficam), arquivo, papel or projeto.materiais[onde].papel, nome)
        (projeto.pasta / no_lugar_de).unlink(missing_ok=True)
        return gravar(replace(novo, materiais=(*ficam[:onde], novo.materiais[-1], *ficam[onde:])))
    arquivo = Path(arquivo)
    skill = registro.achar(projeto.skill)
    tipo, _ = tipo_do_arquivo(arquivo)
    if papel:
        entrada = next((e for e in skill.entradas if e.papel == papel), None)
        if entrada is None:
            raise ErroProjeto(f"{papel} não é uma entrada desta Skill; há: {', '.join(e.papel for e in skill.entradas)}")
        if tipo not in entrada.tipos:
            raise ErroProjeto(f"{arquivo.name} é {tipo}, e {entrada.nome['pt']} precisa de {' ou '.join(entrada.tipos)}")
        if len(projeto.do_papel(papel)) >= entrada.maximo:
            raise ErroProjeto(f"{entrada.nome['pt']}: já há {entrada.maximo}, o máximo")
    else:
        entrada = _papel_para(skill, tipo, projeto.materiais)
    pasta = caminhos.garantir_escrita(projeto.pasta / MIDIAS, base_extra=projeto.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    raiz, extensao, n = _apelido(Path(nome or arquivo.name).stem), arquivo.suffix.lower(), 1
    destino = pasta / f"{raiz}{extensao}"
    while destino.exists():
        n += 1
        destino = pasta / f"{raiz}-{n}{extensao}"
    _trazer(arquivo, destino)
    material = Material(entrada.papel, f"{MIDIAS}/{destino.name}", nome or arquivo.name, tipo)
    return gravar(replace(projeto, materiais=(*projeto.materiais, material)))


def escrever_texto(projeto: Projeto, papel: str, texto: str) -> Projeto:
    """O roteiro (ou outro texto) digitado, no lugar do que havia."""
    pasta = caminhos.garantir_escrita(projeto.pasta / MIDIAS, base_extra=projeto.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"{papel}.txt"
    caminhos.gravar_atomico(arquivo, texto.strip() + "\n", newline="\n")
    ficam = tuple(m for m in projeto.materiais if not (m.papel == papel and m.tipo == "texto"))
    return gravar(replace(projeto, materiais=(*ficam, Material(papel, f"{MIDIAS}/{arquivo.name}", arquivo.name, "texto"))))


def arrumar(projeto: Projeto, arquivo: str, papel: str = "", posicao: int | None = None) -> Projeto:
    """Muda para que serve um arquivo já enviado, ou a vez dele entre os do mesmo papel (0 é o primeiro)."""
    material = next((m for m in projeto.materiais if m.arquivo == arquivo), None)
    if material is None:
        raise ErroProjeto(f"{arquivo} não está neste projeto")
    ficam = [m for m in projeto.materiais if m is not material]
    if papel and papel != material.papel:
        entrada = next((e for e in registro.achar(projeto.skill).entradas if e.papel == papel), None)
        if entrada is None or material.tipo not in entrada.tipos:
            raise ErroProjeto(f"{material.nome} não serve para isso nesta Skill")
        if len(projeto.do_papel(papel)) >= entrada.maximo:
            raise ErroProjeto(f"{entrada.nome['pt']}: já há {entrada.maximo}, o máximo")
        material = replace(material, papel=papel)
    iguais = [m for m in ficam if m.papel == material.papel]
    vez = len(iguais) if posicao is None else max(0, min(posicao, len(iguais)))
    onde = ficam.index(iguais[vez]) if vez < len(iguais) else ficam.index(iguais[-1]) + 1 if iguais else len(ficam)
    return gravar(replace(projeto, materiais=(*ficam[:onde], material, *ficam[onde:])))


def tirar(projeto: Projeto, arquivo: str) -> Projeto:
    """Tira o arquivo do projeto. O original da pessoa continua onde estava."""
    ficam = tuple(m for m in projeto.materiais if m.arquivo != arquivo)
    if len(ficam) == len(projeto.materiais):
        raise ErroProjeto(f"{arquivo} não está neste projeto")
    (projeto.pasta / arquivo).unlink(missing_ok=True)
    return gravar(replace(projeto, materiais=ficam))


def faltas(projeto: Projeto) -> list[str]:
    """O que ainda precisa ser enviado, em frases."""
    skill = registro.achar(projeto.skill)
    saida = []
    for e in skill.entradas:
        ha = len(projeto.do_papel(e.papel))
        if ha < e.minimo:
            saida.append(f"{e.nome['pt']}: falta{'m' if e.minimo - ha > 1 else ''} {e.minimo - ha}")
    return saida


def criar(
    skill: str, nome: str = "", arquivos: Sequence[Path] = (), preset: str = "", formato: str = "", idioma: str = "",
    pedido: str = "", ajustes: Mapping[str, object] | None = None, onde: Path | None = None,
) -> Projeto:
    escolhida = registro.achar(skill)
    if escolhida.porta:
        raise ErroProjeto(f"{escolhida.nome['pt']} é feito pelo `clipline fazer`, que transforma um vídeo longo em vários cortes")
    escolhida.ajustes(preset, ajustes)  # recusa antes de criar a pasta
    if formato and formato not in escolhida.formatos:
        raise ErroProjeto(f"formato {formato} não serve nesta Skill; use {', '.join(escolhida.formatos)}")
    tipos = [tipo_do_arquivo(Path(a))[0] for a in arquivos]  # um arquivo ruim não deixa projeto pela metade
    nome = nome.strip() or (Path(arquivos[0]).stem if arquivos else escolhida.nome["pt"])
    raiz = Path(onde or base())
    pasta, n = raiz / _apelido(nome), 1
    while pasta.exists():
        n += 1
        pasta = raiz / f"{_apelido(nome)}-{n}"
    caminhos.garantir_escrita(pasta, base_extra=raiz)
    pasta.mkdir(parents=True)
    projeto = gravar(Projeto(
        pasta, nome[:120], skill, preset or escolhida.preset().id, formato or escolhida.formatos[0], idioma, pedido.strip(),
        dict(ajustes or {}), (), datetime.now().astimezone().isoformat(timespec="seconds")))
    # O que só tem um lugar para ir vai primeiro; o que serve em dois lugares ocupa o que sobrar.
    ordem = sorted(range(len(tipos)), key=lambda i: sum(tipos[i] in e.tipos for e in escolhida.entradas))
    try:
        for i in ordem:
            projeto = adicionar(projeto, Path(arquivos[i]))
    except ErroProjeto:
        shutil.rmtree(pasta, ignore_errors=True)
        raise
    return projeto


def aproveitar(de: Projeto, skill: str, usar: str = "material", nome: str = "", **campos) -> tuple[Projeto, list[str]]:
    """Outro vídeo a partir deste, noutra Skill: com os mesmos arquivos ("material") ou com o vídeo pronto como arquivo
    ("video"). O de antes não muda. Devolve também os nomes do que não tem lugar na Skill nova."""
    if usar not in ("material", "video"):
        raise ErroProjeto('use "material" (os mesmos arquivos) ou "video" (o vídeo pronto)')
    escolhida = registro.achar(skill)
    onde, nome = campos.pop("onde", None) or de.pasta.parent, nome.strip() or f"{de.nome} ({escolhida.nome['pt']})"
    campos.setdefault("idioma", de.idioma)
    if de.formato in escolhida.formatos:
        campos.setdefault("formato", de.formato)
    if usar == "video":
        pronto = de.pasta / FINAL
        if not pronto.is_file():
            raise ErroProjeto(f"o vídeo {de.nome} ainda não foi exportado")
        ajustes = dict(campos.pop("ajustes", None) or {})
        # O vídeo pronto já tem a fala escrita na tela: outra legenda ficaria por cima.
        escrita = next((p for p in escolhida.parametros if p.id == "legenda" and "nenhuma" in {i for i, _ in p.opcoes}), None)
        if escrita and _tem_legenda(de):
            ajustes.setdefault("legenda", "nenhuma")
        novo = criar(skill, nome, onde=onde, ajustes=ajustes, **campos)
        try:
            return adicionar(novo, pronto, nome=f"{de.nome}.mp4"), []
        except ErroProjeto:
            shutil.rmtree(novo.pasta, ignore_errors=True)
            raise
    if not de.materiais:
        raise ErroProjeto(f"o vídeo {de.nome} não tem arquivos para aproveitar")
    novo, sobraram = criar(skill, nome, onde=onde, **campos), []
    for m in de.materiais:
        igual = next((e for e in escolhida.entradas if e.papel == m.papel and m.tipo in e.tipos), None)
        livre = igual is not None and len(novo.do_papel(m.papel)) < igual.maximo
        try:
            novo = adicionar(novo, de.pasta / m.arquivo, m.papel if livre else "", m.nome)
        except ErroProjeto:
            sobraram.append(m.nome)
    if not novo.materiais:
        shutil.rmtree(novo.pasta, ignore_errors=True)
        raise ErroProjeto(f"nenhum arquivo de {de.nome} serve em {escolhida.nome['pt']}")
    return novo, sobraram


def _tem_legenda(projeto: Projeto) -> bool:
    try:
        trilhas = json.loads((projeto.pasta / PROPOSTA).read_text("utf-8")).get("trilhas", [])
    except (OSError, ValueError, AttributeError):
        return False
    return any(t.get("papel") == "legenda" and t.get("itens") for t in trilhas)


def com(projeto: Projeto, **campos) -> Projeto:
    """Este projeto com outro preset, formato, pedido ou ajuste, sem gravar. O que não vale é recusado."""
    aceitos = {"nome", "preset", "formato", "idioma", "pedido", "ajustes", "tentativa"}
    if estranhos := sorted(set(campos) - aceitos):
        raise ErroProjeto(f"{estranhos[0]} não pode ser mudado; dá para mudar: {', '.join(sorted(aceitos))}")
    novo = replace(projeto, **campos)
    skill = registro.achar(novo.skill)
    skill.ajustes(novo.preset, novo.ajustes)
    if novo.formato not in skill.formatos:
        raise ErroProjeto(f"formato {novo.formato} não serve nesta Skill; use {', '.join(skill.formatos)}")
    return novo


def mudar(projeto: Projeto, **campos) -> Projeto:
    return gravar(com(projeto, **campos))


def gravar(projeto: Projeto) -> Projeto:
    dados = asdict(projeto) | {"versao": VERSAO, "ajustes": dict(projeto.ajustes)}
    del dados["pasta"]
    arquivo = caminhos.garantir_escrita(projeto.pasta / ARQUIVO, base_extra=projeto.pasta)
    caminhos.gravar_atomico(arquivo, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    return projeto


def ler(pasta: Path) -> Projeto:
    pasta = Path(pasta).resolve()
    try:
        dados = json.loads((pasta / ARQUIVO).read_text("utf-8"))
        if dados.pop("versao") > VERSAO:
            raise ErroProjeto("este projeto foi feito num Clipline mais novo. Atualize o programa.")
        materiais = tuple(Material(**m) for m in dados.pop("materiais", []))
        return Projeto(pasta, materiais=materiais, **dados)
    except FileNotFoundError:
        raise ErroProjeto(f"não achei um projeto do Estúdio em {pasta}") from None
    except (OSError, ValueError, TypeError, KeyError) as erro:
        if isinstance(erro, ErroProjeto):
            raise
        raise ErroProjeto(f"{pasta.name}/{ARQUIVO} está ilegível: {erro}") from None


def achar(identificador: str, onde: Path | None = None) -> Projeto:
    """Pelo nome da pasta. O nome vem do painel: nada de caminho."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", identificador or ""):
        raise ErroProjeto("projeto desconhecido")
    return ler(Path(onde or base()) / identificador)


def guardar_estilo(projeto: Projeto, nome: str) -> str:
    """O preset e os ajustes deste projeto viram um estilo da pessoa. O que é só daquele vídeo (título, preço) não vai."""
    from esteira.estudio import meus
    from esteira.estudio.preferencias import DE_CADA_VIDEO

    valores = registro.achar(projeto.skill).ajustes(projeto.preset, projeto.ajustes)
    return meus.guardar_preset(projeto.skill, nome, {k: v for k, v in valores.items() if k not in DE_CADA_VIDEO})


def todos(onde: Path | None = None) -> list[Projeto]:
    """Do mais novo para o mais antigo. Uma pasta estragada não esconde as outras."""
    raiz = Path(onde or base())
    achados = []
    for arquivo in raiz.glob(f"*/{ARQUIVO}") if raiz.is_dir() else ():
        try:
            achados.append(ler(arquivo.parent))
        except ErroProjeto:
            continue
    return sorted(achados, key=lambda p: p.criado, reverse=True)
