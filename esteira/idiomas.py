"""Listas que dependem do idioma falado no canal.

O idioma é o `[transcricao] idioma` do clipline.toml (padrão "pt"): o mesmo código vai para o Whisper e escolhe as
listas abaixo. Sem o arquivo, valem as listas em português, exatamente as de sempre.

Idioma sem lista aqui ainda transcreve. A limpeza então só corta pausas e repetições (não reconhece hesitação nem
protege repetição de propósito), e o filtro de pessoa real usa os cargos de todos os idiomas conhecidos.
"""

PADRAO = "pt"

# Sons de hesitação que a limpeza corta. Palavras que também têm sentido ficam ("é", "né", "tipo"; "like",
# "you know"; "este", "pues"): cortá-las poderia mudar a fala.
HESITACOES: dict[str, frozenset[str]] = {
    "pt": frozenset({"hum", "hã", "ahn", "éé", "hmm", "ãh", "eh"}),
    "en": frozenset({"um", "umm", "uh", "uhm", "er", "erm", "hmm", "mm"}),
    "es": frozenset({"eh", "ehm", "em", "mmm", "hmm", "mm"}),
}

# Palavras cuja repetição costuma ser de propósito ("não, não", "very very", "sí, sí"): a limpeza não corta.
PROTEGIDAS: dict[str, frozenset[str]] = {
    "pt": frozenset({"né", "tá", "não", "muito", "nunca", "sim", "isso"}),
    "en": frozenset({"no", "not", "very", "never", "yes", "yeah", "really", "so", "that", "had"}),
    "es": frozenset({"no", "sí", "si", "muy", "nunca", "eso", "ya"}),
}

# Palavras que abrem um corte sem dizer nada. Só geram aviso na conferência: a limpeza não as corta.
MULETAS: dict[str, frozenset[str]] = {
    "pt": frozenset({"então", "bom", "é", "né", "assim", "tipo", "olha", "enfim", "aí", "e", "mas", "porque"}),
    "en": frozenset({"so", "well", "like", "okay", "ok", "and", "but", "because", "anyway", "um", "uh"}),
    "es": frozenset({"bueno", "entonces", "pues", "o", "y", "pero", "porque", "digamos", "eh"}),
}

# Palavras que, sozinhas numa frase ("Right.", "É."), são só quem ouve acompanhando: um corte não começa nem termina
# nelas. "Sim" e "não" ficam de fora, porque podem ser a resposta que o corte promete.
RESPOSTAS_SOLTAS: dict[str, frozenset[str]] = {
    "pt": frozenset({"então", "é", "né", "tá", "certo", "isso", "aham", "uhum", "ok", "okay", "bom", "exato", "claro", "ah"}),
    "en": frozenset({"right", "yeah", "yep", "okay", "ok", "so", "well", "sure", "mhm", "mm", "hmm", "uh", "um", "oh", "exactly"}),
    "es": frozenset({"bueno", "entonces", "claro", "vale", "ya", "ok", "okay", "ajá", "exacto", "pues", "ah"}),
}

# Antes de uma citação, viram o sentido dela: "não votei a favor" não pode virar "votei a favor".
NEGACOES: dict[str, frozenset[str]] = {
    "pt": frozenset({"não", "nunca", "jamais", "nem", "sem"}),
    "en": frozenset({"not", "no", "never", "nor", "without", "cannot", "can't", "don't", "doesn't", "didn't", "isn't",
                     "aren't", "wasn't", "weren't", "won't", "wouldn't", "couldn't", "shouldn't", "haven't", "hasn't", "hadn't"}),
    "es": frozenset({"no", "nunca", "jamás", "ni", "sin", "tampoco"}),
}

# Promessa que serve para qualquer vídeo. Só passa se a pessoa disse isso no corte.
ISCAS: dict[str, tuple[str, ...]] = {
    "pt": ("você não vai acreditar", "vocês não vão acreditar", "ninguém te conta", "ninguém te contou", "vai te chocar",
           "chocou a internet", "vai mudar sua vida", "vai mudar a sua vida", "vai te surpreender", "vai explodir sua cabeça",
           "não querem que você saiba", "assista até o final", "veja até o final", "assista até o fim", "veja até o fim"),
    "en": ("you won't believe", "you will not believe", "what happens next", "will shock you", "will blow your mind",
           "nobody tells you", "no one tells you", "don't want you to know", "will change your life", "changes everything",
           "wait for the end", "watch till the end", "watch until the end"),
    "es": ("no vas a creer", "no lo vas a creer", "no creerás", "nadie te cuenta", "te va a sorprender", "te sorprenderá",
           "te dejará sin palabras", "no quieren que sepas", "mira hasta el final", "cambiará tu vida"),
}

# Primeira linha que gasta a atenção de quem lê sem dizer o assunto.
ABERTURAS_VAZIAS: dict[str, tuple[str, ...]] = {
    "pt": ("neste corte", "nesse corte", "neste vídeo", "nesse vídeo", "neste episódio", "nesse episódio", "confira", "assista",
           "veja o que", "vem ver"),
    "en": ("in this clip", "in this video", "in this episode", "check out", "watch as", "watch this", "here's a clip"),
    "es": ("en este clip", "en este corte", "en este video", "en este vídeo", "en este episodio", "mira este", "no te pierdas"),
}

# As palavras mais comuns que só existem em um dos três: dizem em que idioma um texto está.
PALAVRAS_COMUNS: dict[str, frozenset[str]] = {
    "pt": frozenset({"não", "você", "uma", "os", "ao", "são", "isso", "com", "mais", "ele", "ela", "da", "em", "foi", "na",
                     "muito", "é", "seu", "sua", "quem"}),
    "en": frozenset({"the", "and", "of", "to", "is", "was", "you", "that", "for", "it", "with", "what", "this", "she", "he",
                     "they", "in", "when", "her", "his"}),
    "es": frozenset({"el", "los", "las", "una", "del", "y", "con", "es", "son", "pero", "más", "en", "fue", "muy", "lo",
                     "él", "su", "qué", "quién", "hay"}),
}

# Número dito por extenso e escrito em algarismo é o mesmo número.
NUMEROS: dict[str, dict[str, int]] = {
    "pt": {"um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
           "nove": 9, "dez": 10, "onze": 11, "doze": 12, "quinze": 15, "vinte": 20, "trinta": 30, "quarenta": 40,
           "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100, "mil": 1000},
    "en": {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
           "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000},
    "es": {"uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
           "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50,
           "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100, "mil": 1000},
}

# Cargos que, num canal de política, apontam para uma pessoa real ("o presidente" é o presidente de agora).
# Sem acento: a comparação normaliza.
CARGOS: dict[str, tuple[str, ...]] = {
    "pt": (
        "presidente", "presidenta", "vice-presidente", "ex-presidente", "primeiro-ministro", "primeira-ministra",
        "ministro", "ministra", "senador", "senadora", "deputado", "deputada", "governador", "governadora",
        "prefeito", "prefeita", "vereador", "vereadora", "chanceler", "papa", "rei", "rainha", "principe", "princesa",
        "candidato", "candidata", "ditador", "ditadora", "stf",
    ),
    "en": (
        "president", "vice president", "prime minister", "minister", "senator", "congressman", "congresswoman",
        "member of congress", "governor", "mayor", "chancellor", "pope", "king", "queen", "prince", "princess",
        "dictator", "candidate", "head of state", "supreme court justice",
    ),
    "es": (
        "presidente", "presidenta", "vicepresidente", "vicepresidenta", "expresidente", "expresidenta",
        "primer ministro", "primera ministra", "ministro", "ministra", "senador", "senadora", "diputado", "diputada",
        "gobernador", "gobernadora", "alcalde", "alcaldesa", "concejal", "concejala", "canciller", "papa", "rey",
        "reina", "principe", "princesa", "candidato", "candidata", "dictador", "dictadora", "jefe de estado",
        "jefa de estado",
    ),
}


def hesitacoes(idioma: str) -> frozenset[str]:
    return HESITACOES.get(idioma, frozenset())


def protegidas(idioma: str) -> frozenset[str]:
    return PROTEGIDAS.get(idioma, frozenset())


def muletas(idioma: str) -> frozenset[str]:
    return MULETAS.get(idioma, frozenset())


def respostas_soltas(idioma: str) -> frozenset[str]:
    return RESPOSTAS_SOLTAS.get(idioma, frozenset())


def negacoes(idioma: str) -> frozenset[str]:
    return NEGACOES.get(idioma, frozenset())


def cargos(idioma: str) -> tuple[str, ...]:
    """Os cargos do idioma do canal e os do inglês (os prompts de imagem costumam ir em inglês).

    Idioma sem lista: os de todos os idiomas conhecidos, porque no filtro de pessoa real sobrar é melhor que faltar."""
    grupos = [CARGOS[idioma], CARGOS["en"]] if idioma in CARGOS else list(CARGOS.values())
    return tuple(dict.fromkeys(cargo for grupo in grupos for cargo in grupo))


# Textos fixos que a esteira escreve: a linha da fonte do cartão de notícia, o convite do encerramento e o crédito das
# fotos nos textos das redes.
# Idioma sem tradução usa o português, como antes.
TEXTOS_FIXOS: dict[str, dict[str, str]] = {
    "pt": {"fonte": "Fonte", "siga": "SIGA", "foto": "Foto", "autor_desconhecido": "autor desconhecido"},
    "en": {"fonte": "Source", "siga": "FOLLOW", "foto": "Photo", "autor_desconhecido": "unknown author"},
    "es": {"fonte": "Fuente", "siga": "SIGUE", "foto": "Foto", "autor_desconhecido": "autor desconocido"},
}


# Como dizer ao modelo em que idioma escrever títulos e posts.
NOMES = {"pt": "português do Brasil", "en": "inglês", "es": "espanhol", "fr": "francês", "it": "italiano", "de": "alemão"}


def nome(idioma: str) -> str:
    return NOMES.get(idioma, f'o idioma de código "{idioma}"')


def texto_fixo(idioma: str, chave: str) -> str:
    return TEXTOS_FIXOS.get(idioma, TEXTOS_FIXOS[PADRAO])[chave]
