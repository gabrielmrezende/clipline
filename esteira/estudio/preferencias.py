"""O que a pessoa costuma escolher em cada Skill. Só aprende com o vídeo que ela exportou, e tudo pode ser visto e apagado."""

import json
from collections import Counter
from datetime import date
from pathlib import Path

from esteira import caminhos
from esteira.estudio import projeto as projetos
from esteira.estudio.registro import ErroSkill, achar

ARQUIVO = "preferencias.json"
LEMBRA = 12  # vídeos por Skill
FIRME = 2  # um ajuste só vira costume quando se repete
DESLIGADO = "desligado"  # a chave que diz que a pessoa não quer que aprenda
DE_CADA_VIDEO = {"gancho", "chamada", "titulo", "beneficios", "preco", "nome_do_produto", "tema",
                  "rotulo_antes", "rotulo_depois", "resultado", "episodio", "continua", "sobre", "convidado"}  # não são gosto: são daquele vídeo


def _arquivo(onde: Path | None) -> Path:
    return Path(onde or projetos.base()) / ARQUIVO


def ler(onde: Path | None = None) -> dict[str, list[dict]]:
    try:
        dados = json.loads(_arquivo(onde).read_text("utf-8"))
        return {str(k): [v for v in lista if isinstance(v, dict)] for k, lista in dados.items() if isinstance(lista, list)}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def ligado(onde: Path | None = None) -> bool:
    """Aprende com o que a pessoa exporta, até ela dizer que não quer."""
    try:
        return json.loads(_arquivo(onde).read_text("utf-8")).get(DESLIGADO) is not True
    except (OSError, ValueError, AttributeError):
        return True


def ligar(sim: bool, onde: Path | None = None) -> None:
    """Desligar não apaga: o que já foi aprendido volta a valer se ela ligar de novo. Para apagar, `esquecer`."""
    _gravar(ler(onde), onde, sim)


def _gravar(dados: dict, onde: Path | None, sim: bool | None = None) -> None:
    arquivo = _arquivo(onde)
    if not (ligado(onde) if sim is None else sim):
        dados = {DESLIGADO: True, **dados}
    caminhos.garantir_escrita(arquivo, base_extra=arquivo.parent)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    caminhos.gravar_atomico(arquivo, json.dumps(dados, ensure_ascii=False, indent=1) + "\n", newline="\n")


def lembrar(projeto: projetos.Projeto, onde: Path | None = None) -> None:
    """Chamado quando a versão final fica pronta. O mesmo projeto exportado de novo substitui o que havia dele."""
    if not ligado(onde):
        return
    dados = ler(onde)
    gosto = {k: v for k, v in projeto.ajustes.items() if k not in DE_CADA_VIDEO}
    lista = [v for v in dados.get(projeto.skill, []) if v.get("projeto") != projeto.id]
    lista.append({"projeto": projeto.id, "preset": projeto.preset, "formato": projeto.formato, "ajustes": gosto, "dia": date.today().isoformat()})
    dados[projeto.skill] = lista[-LEMBRA:]
    _gravar(dados, onde)


def costume(skill: str, onde: Path | None = None) -> dict:
    """{"preset", "formato", "ajustes", "videos"}: o que se repetiu nos últimos vídeos desta Skill. Vazio: nada ainda."""
    lista = ler(onde).get(skill, [])
    if len(lista) < FIRME or not ligado(onde):
        return {}
    declarada = achar(skill)
    saida: dict = {"videos": len(lista), "ajustes": {}}
    for campo, aceitos in (("preset", {p.id for p in declarada.presets}), ("formato", set(declarada.formatos))):
        valor, vezes = Counter(str(v.get(campo)) for v in lista).most_common(1)[0]
        if vezes >= FIRME and vezes * 2 > len(lista) and valor in aceitos:
            saida[campo] = valor
    contas: Counter[str] = Counter(json.dumps([k, v], sort_keys=True) for item in lista for k, v in (item.get("ajustes") or {}).items())
    for texto, vezes in contas.items():
        nome, valor = json.loads(texto)
        if vezes >= FIRME and vezes * 2 > len(lista):
            try:
                saida["ajustes"][nome] = declarada.parametro(nome).conferir(valor)
            except ErroSkill:  # o ajuste mudou de nome ou de limite numa versão nova
                continue
    return saida if len(saida) > 2 or saida["ajustes"] else {}


def esquecer(skill: str = "", onde: Path | None = None) -> None:
    """Apaga o que foi aprendido, de uma Skill ou de todas."""
    dados = ler(onde)
    if skill:
        dados.pop(skill, None)
    else:
        dados = {}
    _gravar(dados, onde)
