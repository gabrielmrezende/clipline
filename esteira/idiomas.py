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
    retomam: frozenset[str] = frozenset()  # "e", "mas", "então": começam outra ideia mesmo sem vírgula antes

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
                      "pode deve sou somos muito mais tão bem esse essa este esta aquele aquela sendo estão estar será seria "
                      "foram eram têm havia há tinham seja sejam podem devem podia quer quero querem vamos estamos "
                      "tenha tivesse outro outra outros outras mesmo mesma primeiro primeira último última próprio "
                      "própria grande grandes melhor pior qualquer quais quanto quanta aqueles aquelas esses essas ficou ficaram fica ficam"),
        abrem=_p("e ou mas que se porque quando como enquanto onde nem qual quais quem então por para pra com sem sobre entre até "
                 "desde em no na pelo pela"),
        pares=_pares("a+gente por+exemplo um+pouco um+pouquinho ou+seja quer+dizer tipo+assim de+novo por+isso sei+lá "
                     "o+que é+que cada+vez vez+mais mais+que para+mim pra+mim ao+redor às+vezes coisa+de deu+certo "
                     "não+é na+verdade com+certeza"),
        particulas=_p("de da do dos das e van von del"),
        interjeicoes=_p("uhum aham ahã hum é tá sim isso certo ok claro exato exatamente né ah oh"),
        retomam=_p("e mas porque então portanto aí só"),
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
                      "very really just too more most like this or there being having may let let's you'll they'll "
                      "they've it'll another other same first last next own such many much few good great big new"),
        abrem=_p("and or but so because if when while as than that who which where to in on at for from with by "
                 "about into over under between through during without until"),
        pares=_pares("you+know i+mean kind+of sort+of lot+of of+course each+other oh+no right+away as+well a+lot "
                     "have+to got+to going+to want+to used+to at+all make+sure a+little a+couple out+of all+of "
                     "each+one one+of bit+of just+like"),
        particulas=_p("of de van von der la del"),
        interjeicoes=_p("yeah yes yep right okay ok mm-hmm mmhmm mhm uh-huh hmm hm oh wow sure exactly"),
        retomam=_p("and but because so then"),
    ),
    "es": ListaDeQuebra(
        presas=_p("el la los las un una unos unas lo de del a al en con por para sin sobre entre hasta desde contra "
                  "según mi mis tu tus su sus nuestro nuestra nuestros nuestras cada todo toda todos todas algún "
                  "alguna algunos algunas ningún ninguna dos tres"),
        penduradas=_p("y e o u ni pero que si porque cuando como mientras donde quien cual yo tú él ella nosotros "
                      "ellos ellas usted ustedes me te se nos le les no ya es son era fue ser está estaba ha han he "
                      "hay va voy van puede debe muy más tan este esta ese esa aquel aquella siendo están estar será sería "
                      "fueron eran tengo tiene tienen tienes tenía había sea sean pueden deben quiero quiere quieren "
                      "vamos estamos otro otra otros otras mismo misma primer primera último última gran grandes mejor "
                      "peor cualquier cuál qué cuánto estos estas esos esas"),
        abrem=_p("y e o u pero que si porque cuando como mientras donde entonces por para con sin sobre entre hasta "
                 "desde en al"),
        pares=_pares("o+sea por+ejemplo es+decir un+poco de+nuevo lo+que por+eso a+veces sin+embargo para+mí "
                     "tal+vez en+realidad por+supuesto"),
        particulas=_p("de del la los y van von"),
        interjeicoes=_p("ajá sí claro ya ok vale exacto hum oh ah bueno"),
        retomam=_p("y pero porque entonces además pues"),
    ),
    "fr": ListaDeQuebra(
        presas=_p("le la les l' un une des du de d' au aux à en dans sur sous avec sans pour par chez vers entre contre "
                  "depuis pendant avant après mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs ce cet cette "
                  "ces chaque tout toute toutes quelque quelques aucun aucune plusieurs deux trois quatre ne n' j' m' t' s' "
                  "c' qu' jusqu' lorsqu'"),
        penduradas=_p("et ou mais que qui si car parce quand comme où dont lorsque puisque donc je tu il elle on nous vous "
                      "ils elles me te se lui y est sont était étaient été être a ai as avons avez ont avait avaient "
                      "avoir va vont peut peuvent doit doivent fait très plus trop si bien aussi pas c'est j'ai j'étais "
                      "c'était qu'il qu'elle qu'on n'est n'a il faut premier première dernier dernière autre autres même "
                      "grand grande petit petite nouveau nouvelle bon bonne quel quelle"),
        abrem=_p("et ou mais que qui si car parce quand comme où dont lorsque puisque donc à en dans sur sous avec sans pour "
                 "par chez vers entre contre depuis pendant avant après"),
        pares=_pares("parce+que est+ce ce+que ce+qui tout+le par+exemple un+peu tout+à d'abord+on peut+être il+y y+a y+avait "
                     "c'est+à à+dire bien+sûr en+fait du+coup tout+de quand+même des+fois ne+pas"),
        particulas=_p("de du des d' la le van von"),
        interjeicoes=_p("oui ouais ok d'accord voilà hum euh ah oh exactement"),
        retomam=_p("et mais parce donc alors puis"),
    ),
    "it": ListaDeQuebra(
        presas=_p("il lo la i gli le l' un uno una un' di del dello della dei degli delle dell' a ad al allo alla ai agli alle "
                  "all' da dal dallo dalla dai dagli dalle dall' in nel nello nella nei negli nelle nell' su sul sullo sulla "
                  "sui sugli sulle sull' con per tra fra senza verso contro dopo prima mio mia miei mie tuo tua tuoi tue suo "
                  "sua suoi sue nostro nostra nostri nostre vostro vostra ogni tutto tutta tutti tutte qualche nessun nessuna "
                  "due tre quattro"),
        penduradas=_p("e ed o ma che se perché quando come mentre dove chi quale né io tu lui lei noi voi loro mi ti si ci vi "
                      "ne non già è sono sei siamo era erano stato essere sta sto stanno ho hai ha abbiamo hanno avevo aveva "
                      "avere va vado vanno può possono deve devono molto più tanto così questo questa questi queste quello "
                      "quella quei quelle altro altra altri altre stesso stessa primo prima ultimo ultima grande nuovo nuova"),
        abrem=_p("e ed o ma che se perché quando come mentre dove quindi in con per su tra fra senza verso contro dopo da a"),
        pares=_pares("un+po' per+esempio cioè+che a+volte in+realtà per+forza di+nuovo quello+che per+questo d'accordo+con "
                     "va+bene al+massimo"),
        particulas=_p("di de del della da d' van von"),
        interjeicoes=_p("sì ok certo ecco esatto già ah eh oh mh"),
        retomam=_p("e ed ma perché quindi allora poi"),
    ),
    "de": ListaDeQuebra(
        presas=_p("der die das den dem des ein eine einen einem einer eines kein keine keinen in im ins an am ans auf aus bei "
                  "beim mit nach von vom vor zu zum zur über unter durch für gegen ohne um seit bis zwischen hinter neben mein "
                  "meine meinen meinem meiner dein deine sein seine seinen ihr ihre ihren unser unsere euer jeder jede jedes "
                  "alle viele einige zwei drei vier dieser diese dieses diesen diesem"),
        penduradas=_p("und oder aber denn dass weil wenn als ob wie wo wer was sondern damit während obwohl ich du er sie es "
                      "wir man mich dich sich mir dir uns euch ihm ihn ihnen nicht auch noch schon ist sind war waren bin bist "
                      "sein gewesen wird werden wurde wurden worden hat habe haben hatte hatten kann können konnte muss müssen "
                      "soll sollen will wollen darf sehr mehr so ganz nur andere anderen erste ersten letzte letzten große "
                      "großen neue neuen gute guten"),
        abrem=_p("und oder aber denn dass weil wenn als ob wie wo sondern damit während obwohl in im an am auf aus bei mit nach "
                 "vor zu zum zur über unter durch für gegen ohne um seit bis zwischen"),
        pares=_pares("zum+beispiel ein+bisschen ein+paar das+heißt gar+nicht nicht+mehr immer+noch noch+nicht auf+jeden "
                     "jeden+fall vor+allem"),
        particulas=_p("von der den zu zur van de"),
        interjeicoes=_p("ja genau ok okay klar aha hm ah oh stimmt"),
        retomam=_p("und aber denn weil dann also"),
    ),
}


def quebra(idioma: str) -> ListaDeQuebra:
    """Idioma sem lista: a pontuação, as pausas, os nomes e o tamanho decidem (quebra.py ainda segura a palavra curta)."""
    vazio: frozenset = frozenset()
    return QUEBRA.get(idioma) or ListaDeQuebra(vazio, vazio, vazio, vazio, vazio, vazio)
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

# Cargos que apontam para uma pessoa real, seja qual for o assunto do canal ("o presidente" é o presidente de agora).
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
    "fr": {"fonte": "Source", "siga": "SUIVEZ", "foto": "Photo", "autor_desconhecido": "auteur inconnu"},
    "it": {"fonte": "Fonte", "siga": "SEGUI", "foto": "Foto", "autor_desconhecido": "autore sconosciuto"},
    "de": {"fonte": "Quelle", "siga": "FOLGE", "foto": "Foto", "autor_desconhecido": "unbekannter Autor"},
}


# Como dizer ao modelo em que idioma escrever títulos e posts.
NOMES = {"pt": "português do Brasil", "en": "inglês", "es": "espanhol", "fr": "francês", "it": "italiano", "de": "alemão"}


def nome(idioma: str) -> str:
    return NOMES.get(idioma, f'o idioma de código "{idioma}"')


def texto_fixo(idioma: str, chave: str) -> str:
    return TEXTOS_FIXOS.get(idioma, TEXTOS_FIXOS[PADRAO])[chave]
