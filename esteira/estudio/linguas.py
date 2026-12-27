"""As palavras que a narração usa em cada língua: moeda, unidade, mês, letra, abreviação, sigla. Só dados: as regras
estão em `por_extenso.py`."""

from dataclasses import dataclass

IDIOMAS = ("pt", "en", "es", "fr")


@dataclass(frozen=True)
class Lingua:
    decimal: str  # o sinal que separa os centavos na escrita
    virgula: str  # como ele é dito
    ponto: str
    menos: str
    mais: str
    por_cento: str
    e: str
    a: str  # "de dez a vinte"
    por: str  # "um metro por dois"
    numero: str
    arroba: str
    ponto_do_site: str
    de_moeda: str  # "um milhão DE reais"
    meses: tuple[str, ...]
    moedas: dict[str, tuple[str, str, str, str, bool]]  # singular, plural, centavo, centavos, feminino
    unidades: dict[str, tuple[str, str, bool]]  # singular, plural, feminino
    letras: dict[str, str]
    abreviacoes: tuple[tuple[str, str], ...]  # (regex, por extenso)
    siglas: dict[str, str]
    faladas: frozenset[str]  # siglas lidas como palavra, que a regra das sílabas não pega
    soletradas: frozenset[str]  # siglas que parecem palavra, mas se soletram
    seculo: str


def _letras(texto: str) -> dict[str, str]:
    return dict(zip("abcdefghijklmnopqrstuvwxyz", texto.split()))


def _unidades(feminino: set[str], **nomes: str) -> dict[str, tuple[str, str, bool]]:
    return {k: (*v.split("|"), k in feminino) for k, v in nomes.items()}


LINGUAS = {
    "pt": Lingua(
        decimal=",", virgula="vírgula", ponto="ponto", menos="menos", mais="mais", por_cento="por cento", e="e", a="a",
        por="por", numero="número", arroba="arroba", ponto_do_site="ponto", de_moeda="de",
        meses=("janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro").split(),
        moedas={"R$": ("real", "reais", "centavo", "centavos", False),
                "US$": ("dólar", "dólares", "centavo", "centavos", False),
                "$": ("dólar", "dólares", "centavo", "centavos", False),
                "€": ("euro", "euros", "centavo", "centavos", False),
                "£": ("libra", "libras", "centavo", "centavos", True)},
        unidades={**_unidades(
            {"h", "t", "lb", "gal"}, km="quilômetro|quilômetros", m="metro|metros", cm="centímetro|centímetros",
            mm="milímetro|milímetros", kg="quilo|quilos", g="grama|gramas", mg="miligrama|miligramas",
            t="tonelada|toneladas", l="litro|litros", L="litro|litros", ml="mililitro|mililitros",
            mL="mililitro|mililitros", h="hora|horas", min="minuto|minutos", s="segundo|segundos",
            seg="segundo|segundos", ha="hectare|hectares", W="watt|watts", kW="quilowatt|quilowatts",
            MW="megawatt|megawatts", kWh="quilowatt-hora|quilowatts-hora", V="volt|volts", Hz="hertz|hertz",
            kHz="quilohertz|quilohertz", MHz="megahertz|megahertz", GHz="gigahertz|gigahertz", KB="kilobyte|kilobytes",
            MB="megabyte|megabytes", GB="gigabyte|gigabytes", TB="terabyte|terabytes",
            kcal="quilocaloria|quilocalorias",
            cal="caloria|calorias", lb="libra|libras", gal="galão|galões"),
            "km/h": ("quilômetro por hora", "quilômetros por hora", False),
            "m/s": ("metro por segundo", "metros por segundo", False),
            "m²": ("metro quadrado", "metros quadrados", False), "m2": ("metro quadrado", "metros quadrados", False),
            "km²": ("quilômetro quadrado", "quilômetros quadrados", False),
            "km2": ("quilômetro quadrado", "quilômetros quadrados", False),
            "cm²": ("centímetro quadrado", "centímetros quadrados", False),
            "m³": ("metro cúbico", "metros cúbicos", False), "m3": ("metro cúbico", "metros cúbicos", False),
            "°C": ("grau Celsius", "graus Celsius", False), "°F": ("grau Fahrenheit", "graus Fahrenheit", False),
            "°": ("grau", "graus", False)},
        letras=_letras(
            "á bê cê dê é éfe gê agá í jota cá éle ême êne ó pê quê érre ésse tê u vê dáblio xis ípsilon zê"),
        abreviacoes=(
            (r"Srta\.", "senhorita"), (r"Sras\.", "senhoras"), (r"Sra\.", "senhora"), (r"Srs\.", "senhores"),
            (r"Sr\.", "senhor"), (r"Dras\.", "doutoras"), (r"Dra\.", "doutora"), (r"Drs\.", "doutores"),
            (r"Dr\.", "doutor"), (r"Profa\.|Prof\.ª", "professora"), (r"Prof\.", "professor"), (r"Eng\.", "engenheiro"),
            (r"Av\.", "avenida"), (r"Ltda\.?", "limitada"), (r"Cia\.", "companhia"), (r"p\. ?ex\.", "por exemplo"),
            (r"ex\.:", "por exemplo:"), (r"etc\.?", "etcétera"), (r"págs\.", "páginas"), (r"pág\.", "página"),
            (r"vs\.?", "versus"), (r"aprox\.", "aproximadamente"), (r"máx\.", "máximo"), (r"mín\.", "mínimo"),
            (r"tel\.", "telefone"), (r"obs\.", "observação"), (r"séc\.", "século"), (r"a\. ?C\.", "antes de Cristo"),
            (r"d\. ?C\.", "depois de Cristo"), (r"c/", "com "), (r"s/", "sem ")),
        siglas={"EUA": "Estados Unidos", "TV": "tevê", "OK": "oquei", "Wi-Fi": "uai-fai", "WiFi": "uai-fai"},
        faladas=frozenset({"USP", "MASP", "UNESP", "INCRA"}),
        soletradas=frozenset({"HIV", "CEO", "IOF", "OAB", "UTI", "AVC", "OMS"}),
        seculo="século|séculos"),
    "en": Lingua(
        decimal=".", virgula="point", ponto="point", menos="minus", mais="plus", por_cento="percent", e="and", a="to",
        por="by", numero="number", arroba="at", ponto_do_site="dot", de_moeda="",
        meses=("January February March April May June July August September October November December").split(),
        moedas={"R$": ("real", "reais", "cent", "cents", False), "US$": ("dollar", "dollars", "cent", "cents", False),
                "$": ("dollar", "dollars", "cent", "cents", False), "€": ("euro", "euros", "cent", "cents", False),
                "£": ("pound", "pounds", "penny", "pence", False)},
        unidades={**_unidades(
            set(), km="kilometer|kilometers", m="meter|meters", cm="centimeter|centimeters",
            mm="millimeter|millimeters",
            kg="kilogram|kilograms", g="gram|grams", mg="milligram|milligrams", t="ton|tons", l="liter|liters",
            L="liter|liters", ml="milliliter|milliliters", mL="milliliter|milliliters", h="hour|hours",
            hr="hour|hours", hrs="hour|hours", min="minute|minutes", s="second|seconds", sec="second|seconds",
            W="watt|watts", kW="kilowatt|kilowatts", MW="megawatt|megawatts", kWh="kilowatt-hour|kilowatt-hours",
            V="volt|volts", Hz="hertz|hertz", kHz="kilohertz|kilohertz", MHz="megahertz|megahertz",
            GHz="gigahertz|gigahertz", KB="kilobyte|kilobytes", MB="megabyte|megabytes", GB="gigabyte|gigabytes",
            TB="terabyte|terabytes", kcal="kilocalorie|kilocalories", cal="calorie|calories", lb="pound|pounds",
            lbs="pound|pounds", oz="ounce|ounces", ft="foot|feet", mi="mile|miles", yd="yard|yards",
            mph="mile per hour|miles per hour"),
            "km/h": ("kilometer per hour", "kilometers per hour", False),
            "m/s": ("meter per second", "meters per second", False),
            "m²": ("square meter", "square meters", False), "m2": ("square meter", "square meters", False),
            "km²": ("square kilometer", "square kilometers", False),
            "km2": ("square kilometer", "square kilometers", False),
            "cm²": ("square centimeter", "square centimeters", False),
            "m³": ("cubic meter", "cubic meters", False), "m3": ("cubic meter", "cubic meters", False),
            "°C": ("degree Celsius", "degrees Celsius", False),
            "°F": ("degree Fahrenheit", "degrees Fahrenheit", False), "°": ("degree", "degrees", False)},
        letras=_letras("A B C D E F G H I J K L M N O P Q R S T U V W X Y Z"),
        abreviacoes=(
            (r"Mr\.?(?= )", "Mister"), (r"Mrs\.?(?= )", "Missus"), (r"Ms\.?(?= )", "Miz"), (r"Dr\.?(?= )", "Doctor"),
            (r"Prof\.", "Professor"), (r"St\.(?= [A-Z])", "Saint"), (r"Jr\.", "Junior"), (r"Sr\.", "Senior"),
            (r"e\.g\.", "for example"), (r"i\.e\.", "that is"), (r"etc\.?", "et cetera"), (r"vs\.?", "versus"),
            (r"approx\.", "approximately"), (r"Inc\.", "Incorporated"), (r"Ltd\.?", "Limited"), (r"Ave\.", "Avenue"),
            (r"B\.C\.", "B C"), (r"A\.D\.", "A D"), (r"w/o", "without"), (r"w/", "with ")),
        siglas={"OK": "okay", "Wi-Fi": "wai-fai", "WiFi": "wai-fai"},
        faladas=frozenset({"SCOTUS", "POTUS"}),
        soletradas=frozenset({"HIV", "CEO", "US", "USA", "UFO", "VIP", "IRS", "EST", "PST", "CIA", "UAE", "URL"}),
        seculo="century"),
    "es": Lingua(
        decimal=",", virgula="coma", ponto="punto", menos="menos", mais="más", por_cento="por ciento", e="y", a="a",
        por="por", numero="número", arroba="arroba", ponto_do_site="punto", de_moeda="de",
        meses=("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre").split(),
        moedas={"R$": ("real", "reales", "centavo", "centavos", False),
                "US$": ("dólar", "dólares", "centavo", "centavos", False),
                "$": ("dólar", "dólares", "centavo", "centavos", False),
                "€": ("euro", "euros", "céntimo", "céntimos", False),
                "£": ("libra", "libras", "penique", "peniques", True)},
        unidades={**_unidades(
            {"h", "t", "lb"}, km="kilómetro|kilómetros", m="metro|metros", cm="centímetro|centímetros",
            mm="milímetro|milímetros", kg="kilo|kilos", g="gramo|gramos", mg="miligramo|miligramos",
            t="tonelada|toneladas", l="litro|litros", L="litro|litros", ml="mililitro|mililitros",
            mL="mililitro|mililitros", h="hora|horas", min="minuto|minutos", s="segundo|segundos",
            seg="segundo|segundos", ha="hectárea|hectáreas", W="vatio|vatios", kW="kilovatio|kilovatios",
            MW="megavatio|megavatios", kWh="kilovatio hora|kilovatios hora", V="voltio|voltios", Hz="hercio|hercios",
            kHz="kilohercio|kilohercios", MHz="megahercio|megahercios", GHz="gigahercio|gigahercios",
            KB="kilobyte|kilobytes", MB="megabyte|megabytes", GB="gigabyte|gigabytes", TB="terabyte|terabytes",
            kcal="kilocaloría|kilocalorías", cal="caloría|calorías", lb="libra|libras"),
            "km/h": ("kilómetro por hora", "kilómetros por hora", False),
            "m/s": ("metro por segundo", "metros por segundo", False),
            "m²": ("metro cuadrado", "metros cuadrados", False), "m2": ("metro cuadrado", "metros cuadrados", False),
            "km²": ("kilómetro cuadrado", "kilómetros cuadrados", False),
            "km2": ("kilómetro cuadrado", "kilómetros cuadrados", False),
            "cm²": ("centímetro cuadrado", "centímetros cuadrados", False),
            "m³": ("metro cúbico", "metros cúbicos", False), "m3": ("metro cúbico", "metros cúbicos", False),
            "°C": ("grado Celsius", "grados Celsius", False), "°F": ("grado Fahrenheit", "grados Fahrenheit", False),
            "°": ("grado", "grados", False)},
        letras=_letras(
            "a be ce de e efe ge hache i jota ka ele eme ene o pe cu erre ese te u uve uve_doble equis ye zeta"),
        abreviacoes=(
            (r"Srta\.", "señorita"), (r"Sras\.", "señoras"), (r"Sra\.", "señora"), (r"Sres\.", "señores"),
            (r"Sr\.", "señor"), (r"Dra\.", "doctora"), (r"Dr\.", "doctor"), (r"Profa\.", "profesora"),
            (r"Prof\.", "profesor"), (r"Uds\.", "ustedes"), (r"Ud\.", "usted"), (r"Avda\.|Av\.", "avenida"),
            (r"EE\. ?UU\.?|EEUU|EE\.UU\.?", "Estados Unidos"), (r"p\. ?ej\.", "por ejemplo"), (r"etc\.?", "etcétera"),
            (r"págs\.", "páginas"), (r"pág\.", "página"), (r"vs\.?", "versus"), (r"aprox\.", "aproximadamente"),
            (r"máx\.", "máximo"), (r"mín\.", "mínimo"), (r"tel\.", "teléfono"), (r"a\. ?C\.", "antes de Cristo"),
            (r"d\. ?C\.", "después de Cristo"), (r"núm\.", "número"), (r"c/", "con ")),
        siglas={"EUA": "Estados Unidos", "EEUU": "Estados Unidos", "TV": "tele", "OK": "okey", "Wi-Fi": "wifi",
                "WiFi": "wifi"},
        faladas=frozenset({"OVNI"}),
        soletradas=frozenset({"VIH", "CEO", "OMS"}),
        seculo="siglo|siglos"),
    "fr": Lingua(
        decimal=",", virgula="virgule", ponto="point", menos="moins", mais="plus", por_cento="pour cent", e="et", a="à",
        por="sur", numero="numéro", arroba="arobase", ponto_do_site="point", de_moeda="de",
        meses=("janvier février mars avril mai juin juillet août septembre octobre novembre décembre").split(),
        moedas={"R$": ("réal", "réaux", "centime", "centimes", False),
                "US$": ("dollar", "dollars", "cent", "cents", False),
                "$": ("dollar", "dollars", "cent", "cents", False),
                "€": ("euro", "euros", "centime", "centimes", False),
                "£": ("livre", "livres", "penny", "pence", True)},
        unidades={**_unidades(
            {"h", "t", "min", "s", "sec", "lb"}, km="kilomètre|kilomètres", m="mètre|mètres",
            cm="centimètre|centimètres",
            mm="millimètre|millimètres", kg="kilo|kilos", g="gramme|grammes", mg="milligramme|milligrammes",
            t="tonne|tonnes", l="litre|litres", L="litre|litres", ml="millilitre|millilitres",
            mL="millilitre|millilitres", h="heure|heures", min="minute|minutes", s="seconde|secondes",
            sec="seconde|secondes", ha="hectare|hectares", W="watt|watts", kW="kilowatt|kilowatts",
            MW="mégawatt|mégawatts", kWh="kilowattheure|kilowattheures", V="volt|volts", Hz="hertz|hertz",
            kHz="kilohertz|kilohertz", MHz="mégahertz|mégahertz", GHz="gigahertz|gigahertz", KB="kilooctet|kilooctets",
            Ko="kilooctet|kilooctets", MB="mégaoctet|mégaoctets", Mo="mégaoctet|mégaoctets", GB="gigaoctet|gigaoctets",
            Go="gigaoctet|gigaoctets", TB="téraoctet|téraoctets", To="téraoctet|téraoctets",
            kcal="kilocalorie|kilocalories", cal="calorie|calories", lb="livre|livres"),
            "km/h": ("kilomètre heure", "kilomètres heure", False),
            "m/s": ("mètre par seconde", "mètres par seconde", False),
            "m²": ("mètre carré", "mètres carrés", False), "m2": ("mètre carré", "mètres carrés", False),
            "km²": ("kilomètre carré", "kilomètres carrés", False),
            "km2": ("kilomètre carré", "kilomètres carrés", False),
            "cm²": ("centimètre carré", "centimètres carrés", False),
            "m³": ("mètre cube", "mètres cubes", False), "m3": ("mètre cube", "mètres cubes", False),
            "°C": ("degré Celsius", "degrés Celsius", False), "°F": ("degré Fahrenheit", "degrés Fahrenheit", False),
            "°": ("degré", "degrés", False)},
        letras=_letras("a bé cé dé e effe gé ache i ji ka elle emme enne o pé cu erre esse té u vé double_vé ixe "
                       "i_grec zède"),
        abreviacoes=(
            (r"Mmes", "mesdames"), (r"Mme\.?(?= )", "madame"), (r"Mlle\.?(?= )", "mademoiselle"),
            (r"MM\.", "messieurs"),
            (r"M\.(?= [A-ZÀ-Ý])", "monsieur"), (r"Dre\.?(?= )", "docteure"), (r"Dr\.?(?= )", "docteur"),
            (r"Pr\.?(?= [A-ZÀ-Ý])", "professeur"), (r"Ste(?=[- ][A-ZÀ-Ý])", "Sainte"), (r"St(?=[- ][A-ZÀ-Ý])", "Saint"),
            (r"p\. ?ex\.", "par exemple"), (r"etc\.?", "et cetera"), (r"vs\.?", "versus"), (r"env\.", "environ"),
            (r"max\.", "maximum"), (r"min\.(?= )", "minimum"), (r"tél\.", "téléphone"),
            (r"av\. ?J\.?-C\.?", "avant Jésus-Christ"), (r"apr?\. ?J\.?-C\.?", "après Jésus-Christ"),
            (r"av\.", "avenue"),
            (r"É\.-U\.", "États-Unis")),
        siglas={"EUA": "États-Unis", "OK": "okay", "TV": "télé", "Wi-Fi": "wifi", "WiFi": "wifi"},
        faladas=frozenset({"OVNI", "CAPES"}),
        soletradas=frozenset({"VIH", "USA", "OMS"}),
        seculo="siècle|siècles"),
}
ESCRITAS = {"pt": ("mil", "milhão", "milhões", "bilhão", "bilhões", "trilhão", "trilhões", "mi", "bi", "tri"),
             "en": ("thousand", "million", "billion", "trillion", "k", "K", "M", "B", "bn"),
             "es": ("mil", "millón", "millones", "billón", "billones"),
             "fr": ("mille", "million", "millions", "milliard", "milliards", "billion", "billions")}
ESCALA_CURTA = {"mi": "milhões", "bi": "bilhões", "tri": "trilhões", "k": "thousand", "K": "thousand", "M": "million",
                 "B": "billion", "bn": "billion"}


FRACOES = {
    "pt": {"1/2": "meio", "1/3": "um terço", "2/3": "dois terços", "1/4": "um quarto", "3/4": "três quartos",
           "24/7": "vinte e quatro por sete"},
    "en": {"1/2": "half", "1/3": "a third", "2/3": "two thirds", "1/4": "a quarter", "3/4": "three quarters",
           "24/7": "twenty-four seven"},
    "es": {"1/2": "medio", "1/3": "un tercio", "2/3": "dos tercios", "1/4": "un cuarto", "3/4": "tres cuartos",
           "24/7": "veinticuatro siete"},
    "fr": {"1/2": "un demi", "1/3": "un tiers", "2/3": "deux tiers", "1/4": "un quart", "3/4": "trois quarts",
           "24/7": "vingt-quatre heures sur vingt-quatre"},
}
METADE = {"pt": "metade", "en": "half", "es": "la mitad", "fr": "la moitié"}
SOBRE = {"pt": "de", "en": "out of", "es": "de", "fr": "sur"}
VEZES = {"pt": ("vez", "vezes"), "en": ("time", "times"), "es": ("vez", "veces"), "fr": ("fois", "fois")}


SIMBOLOS = {"pt": {"&": "e", "+": "mais", "=": "igual a", "@": "arroba"},
             "en": {"&": "and", "+": "plus", "=": "equals", "@": "at"},
             "es": {"&": "y", "+": "más", "=": "igual a", "@": "arroba"},
             "fr": {"&": "et", "+": "plus", "=": "égale", "@": "arobase"}}


DUAS_LETRAS = {  # palavras de duas letras que às vezes vêm em maiúsculas para dar força
    "pt": frozenset(
        "eu tu ou se só já aí ai em um de do da no na os as ao me te lá cá vi vá dá há oi ir pé pó fé nó".split()),
    "en": frozenset(
        "i a no so go we he me my if in is it of on or up at as an am be by do to us oh hi ok".split()),
    "es": frozenset("yo tú tu el él la lo ya sí si no de en es un al ir va ve me te se le mi su ay oh".split()),
    "fr": frozenset("je tu il on ce se me te le la un du de et ou où en au si ne ni va vu as ai a à ça oh là".split()),
}


FEMININAS = frozenset("""
année années base bases chave chaves chose choses clase clases classe classes cor cores fase fases femme femmes fille
filles flor flores fois frase frases gerações heure heures image imagens images imágenes journée journées lei leis ley
leyes llave llaves luces luz luzes madre madres maison maisons manos minute minutes mujer mujeres mulher mulheres mãe
mães mão mãos noches noite noites nuits ordens page pages parte partes partie parties personne personnes pessoas photo
photos ponte pontes páginas question questions raison raisons raiz raízes rede redes seconde secondes semaine semaines
tarde tardes veces vez vezes viagens vidéo vidéos ville villes voces voix voz vozes árvore árvores étape étapes
""".split())
MASCULINAS = frozenset("""
aroma aromas artista artistas atleta atletas cinema cinemas clima climas dia dias dilema dilemas diploma diplomas
drama dramas día días esquema esquemas fantasma fantasmas grama gramas guardas idioma idiomas idiota mapa mapas
miligrama panorama pirata piratas planeta planetas poema poemas problema problemas programa programas quilograma
quilogramas sistema sistemas sofá sofás telefonema tema temas trauma traumas
""".split())
LIGACOES = frozenset(  # depois de um número, não são o nome que ele conta
    "por para como com sem mais menos pero que y e ou o and or but than plus moins et mais".split())
