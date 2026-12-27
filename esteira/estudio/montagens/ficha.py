"""O que a pessoa informou sobre o produto (nome, preço, destaques, chamada) e a conferência de que nenhum texto da tela
diz mais do que ela disse. Sem informação, o texto não existe: a peça sai sem ele."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace

from esteira import idiomas

DESTAQUE_MAXIMO = 44  # letras: uma ideia, lida de uma vez
NOME_MAXIMO = 36
PRECO_MAXIMO = 48
CHAMADA_MAXIMA = 40
FRASE_MAXIMA = 70

# Os nomes que a pessoa pode dar a cada campo, sem acento.
CAMPOS = {
    "nome": ("nome", "produto", "nome do produto", "marca", "name", "product", "product name", "brand", "nombre"),
    "preco": ("preco", "valor", "por", "oferta", "price", "cost", "precio"),
    "frase": ("frase", "slogan", "descricao", "tagline", "description", "descripcion", "resumo", "o que e", "what it is"),
    "destaques": ("destaque", "destaques", "beneficio", "beneficios", "vantagens", "diferenciais", "highlights", "highlight", "benefits",
                  "features", "ventajas", "destacados"),
    "chamada": ("chamada", "cta", "acao", "chamada final", "call to action", "call", "llamada", "link", "site", "onde comprar", "where to buy"),
}
# Começo de uma linha solta que é um convite, e não um destaque.
CONVITES = {
    "pt": ("compre", "peca", "garanta", "acesse", "chame", "clique", "conheca", "visite", "encomende", "saiba", "baixe", "assine", "experimente",
           "agende", "participe", "inscreva", "fale", "venha", "leve", "edite", "comece", "link na"),
    "en": ("buy", "order", "get", "shop", "visit", "click", "try", "book", "call", "learn", "download", "sign up", "join", "start", "link in"),
    "es": ("compra", "pide", "visita", "haz clic", "conoce", "descarga", "prueba", "reserva", "llama", "unete", "empieza", "enlace en"),
}
# Palavras que prometem. Na tela, só se a pessoa disse ou escreveu. São começos de palavra, sem acento.
PROMESSAS = {
    "pt": ("garant", "gratis", "gratuit", "gratis", "frete", "descont", "promoc", "oferta", "melhor", "maior", "menor preco", "mais vendid",
           "numero um", "certificad", "aprovad", "comprovad", "exclusiv", "ultim", "limitad", "so hoje", "sem juros", "devolu", "infaliv", "milagr",
           "cura", "premiad", "original", "legitim", "imperdiv", "barat", "economiz", "recomendad", "favorit", "perfeit", "inquebrav", "vitalic"),
    "en": ("guarant", "free", "discount", "sale", "offer", "best", "cheapest", "lowest price", "certified", "approved", "proven", "exclusive",
           "limited", "last chance", "only today", "today only", "refund", "miracle", "cure", "award", "original", "genuine", "authentic", "cheap",
           "save", "recommended", "favorite", "favourite", "perfect", "unbreakable", "lifetime"),
    "es": ("garant", "gratis", "gratuit", "envio", "descuent", "promoc", "oferta", "mejor", "mas vendid", "certificad", "aprobad", "comprobad",
           "exclusiv", "ultim", "limitad", "solo hoy", "sin intereses", "devoluc", "milagr", "cura", "premiad", "original", "legitim", "barat",
           "ahorr", "recomendad", "favorit", "perfect", "irrompib"),
}
_MOEDA = re.compile(r"(?:R\$|US\$|A\$|C\$|[$€£¥])\s*\d|\d[\d.,]*\s*(?:reais|real|dolares|euros?|dollars?|pesos|usd|brl|eur|€|£|¥)\b", re.I)
_NUMERO = re.compile(r"\d+(?:[.,:/]\d+)*")


@dataclass(frozen=True)
class Ficha:
    nome: str = ""
    preco: str = ""
    frase: str = ""
    destaques: tuple[str, ...] = ()
    chamada: str = ""
    texto: str = ""  # tudo o que a pessoa escreveu, como veio
    ficou_fora: tuple[str, ...] = ()  # comprido demais para a tela


def simples(texto: str) -> str:
    """Minúsculas, sem acento e com um espaço só."""
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return re.sub(r"\s+", " ", "".join(c for c in texto if not unicodedata.combining(c))).strip()


def tem_preco(texto: str) -> bool:
    return bool(_MOEDA.search(simples(texto))) or bool(_MOEDA.search(texto))


def _limpa(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().strip("•*").strip()


def _campo(linha: str) -> tuple[str, str]:
    """("nome", "Cafeteira") de "Nome: Cafeteira"; ("", linha) quando não é um campo conhecido."""
    antes, dois_pontos, depois = linha.partition(":")
    if dois_pontos and not depois.startswith("//"):
        dito = simples(antes)
        for campo, nomes in CAMPOS.items():
            if dito in nomes:
                return campo, _limpa(depois)
    return "", linha


def _lista(texto: str) -> list[str]:
    """Vários destaques numa linha só. A vírgula não separa: ela faz parte de "2,5 litros" e de muita frase."""
    return [p for p in (_limpa(p).rstrip(".") for p in re.split(r"[;|•]|\s/\s", texto)) if p]


def ler(texto: str, idioma: str = "pt") -> Ficha:
    """`campo: valor`, uma lista ou um texto corrido. O preço nunca é recortado de dentro de uma frase: "a partir de" e
    "à vista" fazem parte dele."""
    campos: dict[str, str] = {}
    destaques: list[str] = []
    aberto = ""
    frases: list[tuple[str, bool]] = []  # (texto, veio de uma lista)
    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha:
            aberto = ""
            continue
        marcada = bool(re.match(r"^(?:[-–—•*]|\d{1,2}[.)])\s+", linha))
        linha = _limpa(re.sub(r"^(?:[-–—•*]|\d{1,2}[.)])\s+", "", linha))
        campo, valor = _campo(linha)
        if campo:
            aberto = campo if not valor else ""
            if campo == "destaques":
                destaques += _lista(valor)
                aberto = "destaques"
            elif valor and campo not in campos:
                campos[campo] = valor
            continue
        if aberto == "destaques":
            destaques += _lista(linha)
        elif aberto and aberto not in campos:
            campos[aberto] = linha
            aberto = ""
        else:
            frases += [(linha, True)] if marcada else [(f.strip(), False) for f in re.split(r"(?<=[.!?])\s+", linha) if f.strip()]
    for frase, marcada in frases:
        dita = simples(frase)
        if "preco" not in campos and tem_preco(frase):
            campos["preco"] = frase.rstrip(".")
        elif "chamada" not in campos and any(dita.startswith(v) for v in CONVITES.get(idioma, CONVITES["pt"])):
            campos["chamada"] = frase.rstrip(".")
        elif marcada:
            destaques.append(frase.rstrip("."))
        elif "nome" not in campos and len(frase) <= NOME_MAXIMO:
            campos["nome"] = frase.rstrip(".")
        else:
            destaques.append(frase.rstrip("."))
    return _no_tamanho(Ficha(campos.get("nome", ""), campos.get("preco", ""), campos.get("frase", ""), tuple(dict.fromkeys(destaques)),
                             campos.get("chamada", ""), texto.strip()))


def _no_tamanho(ficha: Ficha) -> Ficha:
    """Sem o que não caberia legível na tela. Cortar no meio mudaria o que a pessoa disse: o comprido fica de fora, e ela
    é avisada."""
    fora = [*ficha.ficou_fora, *(d for d in ficha.destaques if len(d) > DESTAQUE_MAXIMO)]
    ficha = replace(ficha, destaques=tuple(d for d in ficha.destaques if len(d) <= DESTAQUE_MAXIMO))
    for campo, limite in (("nome", NOME_MAXIMO + 14), ("preco", PRECO_MAXIMO), ("frase", FRASE_MAXIMA), ("chamada", CHAMADA_MAXIMA)):
        if len(getattr(ficha, campo)) > limite:
            fora.append(getattr(ficha, campo))
            ficha = replace(ficha, **{campo: ""})
    return replace(ficha, ficou_fora=tuple(fora))


# --- a conferência ------------------------------------------------------------------------------------------------------


def _palavras(texto: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", simples(texto))


def _numeros(texto: str, idioma: str) -> set[str]:
    """Os números de um texto, em algarismo ou por extenso, na mesma escrita. "Um" e "uma" são artigos: não contam."""
    ditos = {re.sub(r"[.,](?=\d{3}\b)", "", n).replace(",", ".") for n in _NUMERO.findall(texto)}
    por_extenso = {simples(p): v for p, v in idiomas.NUMEROS.get(idioma, {}).items() if v > 1}
    return ditos | {str(por_extenso[p]) for p in _palavras(texto) if p in por_extenso}


def _raiz(palavra: str) -> str:
    return palavra[:max(4, len(palavra) - 3)] if len(palavra) > 5 else palavra.rstrip("s")


def dito_a_mais(texto: str, base: str, idioma: str, literal: bool = False) -> list[str]:
    """O que `texto` afirma e `base` (a fala e os dados da pessoa) não: número, preço, promessa. Com `literal`, também
    qualquer palavra que não esteja lá: é o caso de benefício, preço e chamada, que só repetem o informado."""
    problemas = []
    tem = _numeros(base, idioma)
    for numero in sorted(_numeros(texto, idioma) - tem):
        problemas.append(f"o número {numero} não está na fala nem nos dados")
    for sinal in re.findall(r"[%$€£¥]", texto):
        if sinal not in base:
            problemas.append(f"\"{sinal}\" não está na fala nem nos dados")
    dita, da_base = simples(texto), simples(base)
    for promessa in dict.fromkeys((*PROMESSAS.get(idioma, ()), *PROMESSAS["en" if idioma != "en" else "pt"][:3])):
        if re.search(rf"\b{re.escape(promessa)}", dita) and not re.search(rf"\b{re.escape(promessa)}", da_base):
            problemas.append(f"\"{promessa}…\" promete o que a pessoa não disse")
    if literal:
        raizes = {_raiz(p) for p in _palavras(base)}
        novas = [p for p in _palavras(texto) if len(p) > 3 and _raiz(p) not in raizes]
        if novas:
            problemas.append(f"palavras que não estão nos dados: {', '.join(dict.fromkeys(novas))}")
    return list(dict.fromkeys(problemas))


def nomes_a_mais(texto: str, base: str) -> list[str]:
    """Os nomes próprios de `texto` que não estão em `base`. A primeira palavra não conta: ela é maiúscula de qualquer jeito."""
    da_base = set(_palavras(base))
    escritas = re.findall(r"[^\W\d_]+", texto)
    return [p for p in dict.fromkeys(escritas[1:]) if p[0].isupper() and not p.isupper() and simples(p) not in da_base]


def com_ajustes(ficha: Ficha, **ajustes: object) -> Ficha:
    """O que a pessoa escreveu nos ajustes vence o arquivo de dados, e passa a fazer parte do que ela disse."""
    novos = {campo: valor for campo, valor in ajustes.items() if valor}
    if not novos:
        return ficha
    escritos = [t for v in novos.values() for t in (v if isinstance(v, (list, tuple)) else [v])]
    novos = {campo: tuple(v) if isinstance(v, (list, tuple)) else str(v).strip() for campo, v in novos.items()}
    return _no_tamanho(replace(ficha, **novos, texto="\n".join([ficha.texto, *map(str, escritos)]).strip()))


def resumo(ficha: Ficha) -> str:
    """O que há para usar, numerado, para a pergunta ao agente."""
    linhas = [f"- {rotulo}: {valor}" for rotulo, valor in (
        ("nome", ficha.nome), ("frase", ficha.frase), ("preço", ficha.preco), ("chamada", ficha.chamada)) if valor]
    linhas += [f"- destaque {n}: {d}" for n, d in enumerate(ficha.destaques, 1)]
    return "\n".join(linhas) or "- nada informado"


def juntar(textos: Sequence[str]) -> str:
    return "\n".join(t for t in textos if t and t.strip())


__all__ = ["CHAMADA_MAXIMA", "DESTAQUE_MAXIMO", "FRASE_MAXIMA", "NOME_MAXIMO", "PRECO_MAXIMO", "Ficha", "com_ajustes", "dito_a_mais", "juntar",
           "ler", "nomes_a_mais", "resumo", "simples", "tem_preco"]
