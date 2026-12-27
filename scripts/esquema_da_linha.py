"""Gera docs/esquemas/linha.schema.json a partir de esteira/estudio/linha.py, que é quem confere de verdade.

    python scripts/esquema_da_linha.py             grava
    python scripts/esquema_da_linha.py --conferir  só diz se o arquivo está em dia (código 1 se não)
"""

import json
import sys
from dataclasses import MISSING, fields
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from esteira.estudio import linha as l  # noqa: E402

ARQUIVO = RAIZ / "docs" / "esquemas" / "linha.schema.json"
NOMES = {l.Caixa: "caixa", l.Movimento: "movimento", l.Transicao: "transicao", l.Mascara: "mascara", l.PalavraNaTela: "palavra", l.Prova: "prova"}
QUADRO = {"type": "integer", "minimum": 0}
FOCO = {"type": "array", "minItems": 1, "items": {
    "type": "array", "prefixItems": [{"type": "integer"}, {"type": "number", "minimum": 0, "maximum": 1}, {"type": "number", "minimum": 0, "maximum": 1}],
    "minItems": 3, "maxItems": 3}, "description": "[quadro do item, x, y], em ordem de quadro."}


def _ref(classe) -> dict:
    return {"$ref": f"#/$defs/{NOMES[classe]}"}


def _campo(classe, campo) -> dict:
    nome = campo.name
    if nome in l._COMPOSTOS:
        return _ref(l._COMPOSTOS[nome])
    if nome in ("entrada", "saida"):
        return {"enum": list(l.ANIMACOES_DO_TEXTO)} if classe is l.Texto else _ref(l.Transicao)
    if nome == "tipo":
        return {"enum": list(l.MOVIMENTOS if classe is l.Movimento else l.TRANSICOES)}
    if nome in l._ESCOLHAS:
        return {"enum": list(l._ESCOLHAS[nome])}
    if nome == "foco":
        return FOCO
    if nome == "cresce_na_batida":
        return {"type": "array", "items": QUADRO}
    if nome == "palavras":
        return {"type": "array", "items": _ref(l.PalavraNaTela)}
    if nome in ("trava", "repetir", "destaque", "maiusculas"):
        return {"type": "boolean"}
    if nome == "ate" and classe is l.PalavraNaTela:
        return QUADRO
    if nome == "ate" and classe is l.Mascara:
        return {"type": "number", "minimum": 0, "maximum": 1}
    if nome == "duracao" and issubclass(classe, l.Item):
        return {"type": "integer", "minimum": 1}
    if nome in l._LIMITES:
        inteiro, minimo, maximo = l._LIMITES[nome]
        limites = {chave: valor for chave, valor in (("minimum", minimo), ("maximum", maximo)) if valor is not None}
        return {"type": "integer" if inteiro else "number", **limites}
    return {"type": "string"}


def _objeto(classe) -> dict:
    exigidos = [c.name for c in fields(classe) if c.default is MISSING and c.default_factory is MISSING]
    dados = {"type": "object", "additionalProperties": False, "properties": {c.name: _campo(classe, c) for c in fields(classe)}}
    return {**dados, "required": exigidos} if exigidos else dados


def esquema() -> dict:
    trilhas = [{
        "type": "object", "required": ["tipo", "papel"], "additionalProperties": False, "properties": {
            "id": {"type": "string"}, "nome": {"type": "string"}, "tipo": {"const": tipo}, "papel": {"enum": list(l.PAPEIS[tipo])},
            "itens": {"type": "array", "items": {"$ref": f"#/$defs/{tipo}"}},
            **{nome: {"type": "boolean"} for nome in l.MARCAS_DA_TRILHA}},
    } for tipo in l.TIPOS]
    lado = {"type": "integer", "minimum": 16, "maximum": 3840, "multipleOf": 2}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/gabrielmrezende/clipline/docs/esquemas/linha.schema.json",
        "title": "linha.json e proposta.json (Clipline Estúdio)",
        "description": "A linha do tempo de um vídeo do Estúdio. Tempo em quadros inteiros; ponto do arquivo de origem em microssegundos (`_us`); "
                       "medidas na tela em fração da largura e da altura. O que falta vale o padrão de esteira/estudio/linha.py. "
                       "Gerado por scripts/esquema_da_linha.py: não edite à mão.",
        "type": "object", "required": ["versao"], "additionalProperties": False,
        "properties": {
            "versao": {"const": l.VERSAO}, "largura": lado, "altura": lado, "fps": {"enum": list(l.QUADROS_POR_SEGUNDO)}, "duracao": QUADRO,
            "fundo": {"type": "string"}, "fonte": {"type": "string"}, "skill": {"type": "string"}, "preset": {"type": "string"},
            "lufs": {"type": "number", "minimum": -40, "maximum": -5}, "notas": {"type": "array", "items": {"type": "string"}},
            "trilhas": {"type": "array", "description": "De baixo para cima.", "items": {"oneOf": trilhas}},
        },
        "$defs": {**{nome: _objeto(classe) for classe, nome in NOMES.items()}, **{tipo: _objeto(classe) for tipo, classe in l.CLASSES.items()}},
    }


def texto() -> str:
    return json.dumps(esquema(), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    if "--conferir" in sys.argv[1:]:
        certo = ARQUIVO.is_file() and ARQUIVO.read_text("utf-8") == texto()
        print("Em dia." if certo else "Diferente do código. Rode: python scripts/esquema_da_linha.py")
        sys.exit(0 if certo else 1)
    ARQUIVO.write_text(texto(), "utf-8", newline="\n")
    print(f"Gravado: {ARQUIVO}")
