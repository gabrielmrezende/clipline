"""Listas que dependem do idioma falado no canal.

O idioma é o `[transcricao] idioma` do clipline.toml (padrão "pt"): o mesmo código vai para o Whisper e escolhe as
listas abaixo. Sem o arquivo, valem as listas em português, exatamente as de sempre.

Idioma sem lista aqui ainda transcreve. A limpeza então só corta pausas e repetições (não reconhece hesitação nem
protege repetição de propósito), e o filtro de pessoa real usa os cargos de todos os idiomas conhecidos.
"""

from dataclasses import dataclass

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


@dataclass(frozen=True)
class ListaDeQuebra:
    """Onde a legenda não deve (e onde pode) mudar de tela. Tudo sem caixa, com o acento da língua."""

    presas: frozenset[str]  # artigo, preposição, possessivo: nunca terminam uma tela, pedem o que vem depois
    penduradas: frozenset[str]  # conjunção, pronome sujeito, verbo auxiliar: terminam mal uma tela
    abrem: frozenset[str]  # conjunção e preposição: bom começo de tela
    pares: frozenset[tuple[str, str]]  # duas palavras que se leem como uma
    particulas: frozenset[str]  # o "de" de "Ana de Souza"
    interjeicoes: frozenset[str]  # o que quem ouve diz por cima da fala do outro

    @property
    def conjuncoes(self) -> frozenset[str]:
        """"e", "mas", "que", "porque": começam bem uma linha e terminam mal."""
        return self.abrem & self.penduradas


def _p(texto: str) -> frozenset[str]:
    return frozenset(texto.split())


def _pares(texto: str) -> frozenset[tuple[str, str]]:
    return frozenset(tuple(par.split("+")) for par in texto.split())


QUEBRA: dict[str, ListaDeQuebra] = {
    "pt": ListaDeQuebra(
        presas=_p("o a os as um uma uns umas de do da dos das em no na nos nas num numa por pelo pela pelos pelas para "
                  "pra pro pras pros com sem sob sobre entre até desde contra ao aos à às dum duma deste desta desse "
                  "dessa neste nesta nesse nessa naquele naquela daquele daquela meu minha meus minhas seu sua seus "
                  "suas teu tua nosso nossa nossos nossas cada todo toda todos todas algum alguma alguns algumas "
                  "nenhum nenhuma dois duas três"),
        penduradas=_p("e ou mas que se porque quando como enquanto onde quem qual nem eu tu ele ela nós eles elas você "
                      "vocês gente me te lhe não já foi é são era ser está estava estou tem tinha tenho vai vou vão "
                      "pode deve sou somos muito mais tão bem esse essa este esta aquele aquela"),
        abrem=_p("e ou mas que se porque quando como enquanto onde nem então por para pra com sem sobre entre até "
                 "desde de do da em no na pelo pela"),
        pares=_pares("a+gente por+exemplo um+pouco um+pouquinho ou+seja quer+dizer tipo+assim de+novo por+isso sei+lá "
                     "o+que é+que cada+vez vez+mais mais+que para+mim pra+mim ao+redor às+vezes coisa+de deu+certo "
                     "não+é na+verdade com+certeza"),
        particulas=_p("de da do dos das e van von del"),
        interjeicoes=_p("uhum aham ahã hum é tá sim isso certo ok claro exato exatamente né ah oh"),
    ),
    "en": ListaDeQuebra(
        presas=_p("a an the my your his her its our their of in on at to for from with by about into over under between "
                  "through during without within against toward towards onto upon some any no each every these those "
                  "two three four"),
        penduradas=_p("and or but so because if when while as than that who which where what how i you he she it we "
                      "they is are was were am be been have has had do does did will would can could should may might "
                      "must not don't didn't doesn't can't couldn't won't wouldn't isn't aren't wasn't weren't haven't "
                      "hasn't shouldn't i'd i've we've you've i'm you're he's she's it's we're they're that's there's "
                      "i'll we'll "
                      "very really just too more most like this or there"),
        abrem=_p("and or but so because if when while as than that who which where to of in on at for from with by "
                 "about into over under between through during without until"),
        pares=_pares("you+know i+mean kind+of sort+of lot+of of+course each+other oh+no right+away as+well a+lot "
                     "have+to got+to going+to want+to used+to at+all make+sure a+little a+couple out+of all+of "
                     "each+one one+of bit+of just+like"),
        particulas=_p("of de van von der la del"),
        interjeicoes=_p("yeah yes yep right okay ok mm-hmm mmhmm mhm uh-huh hmm hm oh wow sure exactly"),
    ),
    "es": ListaDeQuebra(
        presas=_p("el la los las un una unos unas lo de del a al en con por para sin sobre entre hasta desde contra "
                  "según mi mis tu tus su sus nuestro nuestra nuestros nuestras cada todo toda todos todas algún "
                  "alguna algunos algunas ningún ninguna dos tres"),
        penduradas=_p("y e o u ni pero que si porque cuando como mientras donde quien cual yo tú él ella nosotros "
                      "ellos ellas usted ustedes me te se nos le les no ya es son era fue ser está estaba ha han he "
                      "hay va voy van puede debe muy más tan este esta ese esa aquel aquella"),
        abrem=_p("y e o u pero que si porque cuando como mientras donde entonces por para con sin sobre entre hasta "
                 "desde de del en al"),
        pares=_pares("o+sea por+ejemplo es+decir un+poco de+nuevo lo+que por+eso a+veces sin+embargo para+mí "
                     "tal+vez en+realidad por+supuesto"),
        particulas=_p("de del la los y van von"),
        interjeicoes=_p("ajá sí claro ya ok vale exacto hum oh ah bueno"),
    ),
}


def quebra(idioma: str) -> ListaDeQuebra:
    """Idioma sem lista: só a pontuação, as pausas, os nomes e o tamanho decidem."""
    vazio: frozenset = frozenset()
    return QUEBRA.get(idioma) or ListaDeQuebra(vazio, vazio, vazio, vazio, vazio, vazio)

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


def cargos(idioma: str) -> tuple[str, ...]:
    """Os cargos do idioma do canal e os do inglês (os prompts de imagem costumam ir em inglês).

    Idioma sem lista: os de todos os idiomas conhecidos, porque no filtro de pessoa real sobrar é melhor que faltar."""
    grupos = [CARGOS[idioma], CARGOS["en"]] if idioma in CARGOS else list(CARGOS.values())
    return tuple(dict.fromkeys(cargo for grupo in grupos for cargo in grupo))


# Textos fixos que a esteira escreve na imagem: a linha da fonte do cartão de notícia e o convite do encerramento.
# Idioma sem tradução usa o português, como antes.
TEXTOS_FIXOS: dict[str, dict[str, str]] = {
    "pt": {"fonte": "Fonte", "siga": "SIGA"},
    "en": {"fonte": "Source", "siga": "FOLLOW"},
    "es": {"fonte": "Fuente", "siga": "SIGUE"},
}


# Como dizer ao modelo em que idioma escrever títulos e posts.
NOMES = {"pt": "português do Brasil", "en": "inglês", "es": "espanhol", "fr": "francês", "it": "italiano", "de": "alemão"}


def nome(idioma: str) -> str:
    return NOMES.get(idioma, f'o idioma de código "{idioma}"')


def texto_fixo(idioma: str, chave: str) -> str:
    return TEXTOS_FIXOS.get(idioma, TEXTOS_FIXOS[PADRAO])[chave]
