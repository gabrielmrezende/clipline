"""A trava de sentido de quem tira uma frase do meio do corte.

Uma negação, uma ressalva, a pergunta de uma resposta que fica ou a resposta de uma pergunta que fica nunca saem: sem
elas, a pessoa passa a dizer outra coisa. A trava é uma lista de palavras: pega os casos comuns e erra para o lado de não
tirar. Ela não entende ironia nem o assunto, e por isso a tela sempre mostra como a fala ficou.
"""

import re

from esteira import frases

NEGACOES: dict[str, tuple[str, ...]] = {
    "pt": ("não", "nao", "nunca", "jamais", "nem", "nenhum", "nenhuma", "nenhuns", "nenhumas", "ninguém", "ninguem", "nada",
           "sem", "tampouco", "negativo"),
    "en": ("no", "not", "never", "none", "nobody", "nothing", "neither", "nor", "without", "cannot", "nope", "ain't", "don't",
           "doesn't", "didn't", "isn't", "aren't", "wasn't", "weren't", "won't", "wouldn't", "can't", "couldn't", "shouldn't",
           "haven't", "hasn't", "hadn't"),
    "es": ("no", "nunca", "jamás", "ni", "ningún", "ninguno", "ninguna", "nadie", "nada", "sin", "tampoco"),
    "fr": ("non", "pas", "jamais", "rien", "personne", "aucun", "aucune", "ni", "sans", "guère"),
    "it": ("no", "non", "mai", "niente", "nulla", "nessuno", "nessun", "nessuna", "né", "senza", "neanche", "nemmeno"),
    "de": ("nein", "nicht", "nichts", "nie", "niemals", "niemand", "kein", "keine", "keinen", "keinem", "keiner",
           "ohne", "weder"),
}
RESSALVAS: dict[str, tuple[str, ...]] = {
    "pt": ("mas", "porém", "contudo", "todavia", "entretanto", "no entanto", "só que", "exceto", "a não ser", "a menos que",
           "embora", "apesar", "talvez", "supostamente", "aparentemente", "em tese", "na minha opinião", "desde que",
           "que eu saiba", "se não me engano", "mentira", "falso", "falsa", "brincadeira", "brincando", "ironia", "discordo",
           "pelo contrário", "ao contrário", "acho eu"),
    "en": ("but", "however", "although", "though", "except", "unless", "maybe", "perhaps", "supposedly", "allegedly",
           "apparently", "in theory", "in my opinion", "as far as i know", "as long as", "if i'm not mistaken", "lie", "false",
           "joking", "kidding", "irony", "disagree", "on the contrary"),
    "es": ("pero", "aunque", "sin embargo", "excepto", "salvo", "a menos que", "quizás", "quizá", "tal vez", "supuestamente",
           "aparentemente", "en teoría", "en mi opinión", "que yo sepa", "siempre que", "mentira", "falso", "falsa", "broma",
           "ironía", "al contrario"),
}
# Só no começo da frase: "Se o Senado aprovar.", "Só em São Paulo.", "Menos no Nordeste." restringem o que veio antes.
ABERTURAS: dict[str, tuple[str, ...]] = {
    "pt": ("se", "caso", "só", "somente", "apenas", "menos", "salvo"),
    "en": ("if", "only", "provided"),
    "es": ("si", "sólo", "solo", "solamente", "menos"),
}
RESPOSTAS: dict[str, tuple[str, ...]] = {
    "pt": ("sim", "claro", "exato", "exatamente", "lógico", "com certeza", "isso", "concordo", "positivo", "certo", "acho"),
    "en": ("yes", "yeah", "yep", "sure", "exactly", "of course", "right", "absolutely", "definitely"),
    "es": ("sí", "claro", "exacto", "exactamente", "por supuesto", "eso", "correcto"),
}
RESPOSTA_CURTA = 3  # palavras: "Foi ele.", "Em 2020.", "Uns dez."


def _do_idioma(listas: dict[str, tuple[str, ...]], idioma: str) -> tuple[str, ...]:
    """Idioma sem lista: as de todos. Aqui, travar demais é melhor do que mudar o que alguém disse."""
    return listas[idioma] if idioma in listas else tuple(dict.fromkeys(p for lista in listas.values() for p in lista))


def _palavras(texto: str) -> list[str]:
    return re.findall(r"[\w']+", texto.replace("’", "'").casefold())


def _achadas(palavras: list[str], expressoes: tuple[str, ...]) -> list[str]:
    corrida = f" {' '.join(palavras)} "
    return [e for e in expressoes if f" {e} " in corrida]


def negacoes(texto: str, idioma: str) -> list[str]:
    """Cada negação do texto, na ordem e com as repetidas."""
    listadas = _do_idioma(NEGACOES, idioma)
    return [p for p in _palavras(texto) if p in listadas]


def travas(texto: str, idioma: str) -> list[str]:
    """As negações e as ressalvas do texto."""
    palavras = _palavras(texto)
    achadas = _achadas(palavras, _do_idioma(NEGACOES, idioma)) + _achadas(palavras, _do_idioma(RESSALVAS, idioma))
    if palavras and palavras[0] in _do_idioma(ABERTURAS, idioma):
        achadas.append(palavras[0])
    return achadas


def _pergunta(texto: str) -> bool:
    return texto.rstrip("\"”’')]").endswith("?")


def _responde(texto: str, idioma: str) -> bool:
    palavras = _palavras(texto)
    if not palavras:
        return False
    comecos = _do_idioma(RESPOSTAS, idioma) + _do_idioma(NEGACOES, idioma)
    corrida = f"{' '.join(palavras)} "
    return len(palavras) <= RESPOSTA_CURTA or any(corrida.startswith(f"{c} ") for c in comecos)


def por_que_nao_tirar(tirada: str, antes: str, depois: str, idioma: str) -> str:
    """Por que as frases inteiras `tirada` precisam ficar; vazio se podem sair. `antes` e `depois`: as vizinhas que ficam."""
    presas = travas(tirada, idioma)
    if presas:
        return f"ela tem “{presas[0]}”, e sem ela a fala pode mudar de sentido"
    if _pergunta(tirada) and _responde(depois, idioma):
        return f"ela é a pergunta que “{depois}” responde: a resposta passaria a valer para outra coisa"
    if _pergunta(antes) and not _pergunta(tirada) and _responde(tirada, idioma):
        return f"ela responde a “{antes}”: sem ela, a pergunta fica sem resposta. Tire as duas juntas ou nenhuma"
    return ""


def perdidas(tirada: str, repetida: str, idioma: str) -> list[str]:
    """As negações e as ressalvas de um recomeço que a segunda vez não repete."""
    ficam = frases.chaves(travas(repetida, idioma))
    return [t for t in travas(tirada, idioma) if frases.chaves([t])[0] not in ficam]
