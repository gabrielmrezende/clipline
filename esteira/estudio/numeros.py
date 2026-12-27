"""Número por extenso em português, inglês, espanhol e francês: inteiro, ordinal, ano e algarismo por algarismo."""

import re
from collections.abc import Callable

MAIOR = 10 ** 15  # daqui para cima, algarismo por algarismo


# --- números inteiros ----------------------------------------------------------------------------------------------

_PT = (
    "zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis "
    "dezessete dezoito dezenove").split()
_PT_DEZENAS = "vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
_PT_CENTENAS = ("cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos").split()
_ES = (
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis "
    "diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco "
    "veintiséis veintisiete veintiocho veintinueve").split()
_ES_DEZENAS = "treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
_ES_CENTENAS = ("ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos "
                "novecientos").split()
_EN = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen").split()
_EN_DEZENAS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_FR = (
    "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept "
    "dix-huit dix-neuf").split()
_FR_DEZENAS = "vingt trente quarante cinquante soixante".split()


def _ate_mil_pt(n: int, feminino: bool) -> str:
    if n == 100:
        return "cem"
    partes = []
    if n >= 100:
        centena = _PT_CENTENAS[n // 100 - 1]
        partes.append(centena[:-2] + "as" if feminino and n >= 200 else centena)
        n %= 100
    if n >= 20:
        partes.append(_PT_DEZENAS[n // 10 - 2])
        n %= 10
    if n:
        partes.append({1: "uma", 2: "duas"}.get(n, _PT[n]) if feminino else _PT[n])
    return " e ".join(partes)


def _ate_mil_es(n: int, feminino: bool) -> str:
    """Termina em "un" quando termina em um: quem sabe se vem um nome depois é quem chama."""
    if n == 100:
        return "cien"
    partes = []
    if n >= 100:
        centena = _ES_CENTENAS[n // 100 - 1]
        partes.append(centena[:-2] + "as" if feminino and n >= 200 else centena)
        n %= 100
    if n >= 30:
        resto = _um_es(n % 10, feminino)
        partes.append(_ES_DEZENAS[n // 10 - 3] + (f" y {resto}" if n % 10 else ""))
    elif n:
        partes.append(_um_es(n, feminino))
    return " ".join(partes)


def _um_es(n: int, feminino: bool) -> str:
    return {1: "una" if feminino else "un", 21: "veintiuna" if feminino else "veintiún"}.get(n, _ES[n])


def ate_mil_en(n: int, feminino: bool = False) -> str:
    partes = []
    if n >= 100:
        partes.append(_EN[n // 100] + " hundred")
        n %= 100
    if n >= 20:
        partes.append(_EN_DEZENAS[n // 10 - 2] + (f"-{_EN[n % 10]}" if n % 10 else ""))
    elif n:
        partes.append(_EN[n])
    return " ".join(partes)


def _ate_cem_fr(n: int, feminino: bool) -> str:
    um = "une" if feminino else "un"
    if n < 20:
        return um if n == 1 else _FR[n]
    if n < 70:
        dezena, resto = _FR_DEZENAS[n // 10 - 2], n % 10
        return dezena if not resto else f"{dezena} et {um}" if resto == 1 else f"{dezena}-{_FR[resto]}"
    if n < 80:
        return "soixante et onze" if n == 71 else f"soixante-{_FR[n - 60]}"
    if n == 80:
        return "quatre-vingts"
    return f"quatre-vingt-{um if n == 81 else _FR[n - 80]}"


def _ate_mil_fr(n: int, feminino: bool) -> str:
    centena, resto = divmod(n, 100)
    partes = []
    if centena:
        partes.append(("" if centena == 1 else _FR[centena] + " ") + ("cents" if centena > 1 and not resto else "cent"))
    if resto:
        partes.append(_ate_cem_fr(resto, feminino))
    return " ".join(partes)


_ATE_MIL = {"pt": _ate_mil_pt, "es": _ate_mil_es, "en": ate_mil_en, "fr": _ate_mil_fr}
_ESCALAS = {  # (singular, plural) de mil, milhão, bilhão e trilhão
    "pt": (("mil", "mil"), ("milhão", "milhões"), ("bilhão", "bilhões"), ("trilhão", "trilhões")),
    "es": (("mil", "mil"), ("millón", "millones"), ("mil millones", "mil millones"), ("billón", "billones")),
    "en": (("thousand",) * 2, ("million",) * 2, ("billion",) * 2, ("trillion",) * 2),
    "fr": (("mille", "mille"), ("million", "millions"), ("milliard", "milliards"), ("billion", "billions")),
}
ZERO = {"pt": "zero", "es": "cero", "en": "zero", "fr": "zéro"}


def inteiro(n: int, idioma: str, feminino: bool = False, antes_de_nome: bool = True) -> str:
    """1299 vira "mil duzentos e noventa e nove". `feminino`: "duas mil"; `antes_de_nome` é o "un" do espanhol."""
    if n < 0 or n >= MAIOR:
        return " ".join(algarismo(c, idioma) for c in str(abs(n)))
    if n == 0:
        return ZERO[idioma]
    ate_mil, escalas = _ATE_MIL[idioma], _ESCALAS[idioma]
    grupos = []  # (valor, texto), do maior para o menor
    resto, casa = n, 0
    while resto:
        resto, valor = divmod(resto, 1000)
        if valor:
            grupos.insert(0, (valor, _grupo(valor, casa, idioma, feminino, ate_mil, escalas)))
        casa += 1
    textos = [t for _, t in grupos]
    if idioma == "pt" and len(textos) > 1 and n % 1000 and (n % 1000 < 100 or n % 100 == 0):
        saida = " ".join(textos[:-1]) + " e " + textos[-1]
    else:
        saida = " ".join(textos)
    if idioma == "es" and not antes_de_nome and not feminino:
        saida = re.sub(r"veintiún$", "veintiuno", re.sub(r"\bun$", "uno", saida))
    return saida


def _grupo(valor: int, casa: int, idioma: str, feminino: bool, ate_mil: Callable, escalas) -> str:
    if casa == 0:
        return ate_mil(valor, feminino)
    singular, plural = escalas[casa - 1]
    if casa == 1 and valor == 1 and idioma != "en":
        return singular  # "mil", e não "um mil"
    if casa == 3 and idioma == "es" and valor == 1:
        return "mil millones"
    # "mil" concorda com o nome (duas mil casas); milhão é masculino sempre.
    texto = ate_mil(valor, feminino and casa == 1)
    if idioma == "fr" and casa == 1:
        texto = texto.removesuffix("s") if texto.endswith(("cents", "vingts")) else texto
    return f"{texto} {singular if valor == 1 else plural}"


def algarismo(c: str, idioma: str) -> str:
    return {"pt": _PT, "es": _ES, "en": _EN, "fr": _FR}[idioma][int(c)]


def algarismos(texto: str, idioma: str) -> str:
    """Telefone, CEP e código: um por um, com uma pausa curta onde a pessoa pôs um separador."""
    blocos = [" ".join(algarismo(c, idioma) for c in bloco) for bloco in re.findall(r"\d+", texto)]
    return ", ".join(blocos)


# --- ordinais ------------------------------------------------------------------------------------------------------

_ORD_PT = (("", "primeiro", "segundo", "terceiro", "quarto", "quinto", "sexto", "sétimo", "oitavo", "nono"),
           ("", "décimo", "vigésimo", "trigésimo", "quadragésimo", "quinquagésimo", "sexagésimo", "septuagésimo",
            "octogésimo", "nonagésimo"),
           ("", "centésimo", "ducentésimo", "trecentésimo", "quadringentésimo", "quingentésimo", "sexcentésimo",
            "septingentésimo", "octingentésimo", "nongentésimo"))
_ORD_ES = (("", "primero", "segundo", "tercero", "cuarto", "quinto", "sexto", "séptimo", "octavo", "noveno"),
           ("", "décimo", "vigésimo", "trigésimo", "cuadragésimo", "quincuagésimo", "sexagésimo", "septuagésimo",
            "octogésimo", "nonagésimo"),
           ("", "centésimo", "ducentésimo", "tricentésimo", "cuadringentésimo", "quingentésimo", "sexcentésimo",
            "septingentésimo", "octingentésimo", "noningentésimo"))
_ORD_EN = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
           "twelve": "twelfth"}


def ordinal(n: int, idioma: str, feminino: bool = False) -> str:
    if idioma == "en":
        texto = inteiro(n, "en")
        comeco, _, fim = texto.rpartition(" ") if "-" not in texto.rsplit(" ", 1)[-1] else texto.rpartition("-")
        separador = "" if not comeco else "-" if texto[len(comeco)] == "-" else " "
        return comeco + separador + _ORD_EN.get(fim, fim[:-1] + "ieth" if fim.endswith("y") else fim + "th")
    if idioma == "fr":
        if n == 1:
            return "première" if feminino else "premier"
        texto = inteiro(n, "fr").removesuffix("s") if n != 3 and not str(n).endswith(("3", "6")) else inteiro(n, "fr")
        for fim, troca in (("cinq", "cinquième"), ("neuf", "neuvième")):
            if texto.endswith(fim):
                return texto.removesuffix(fim) + troca
        return texto.removesuffix("e") + "ième"
    if not 0 < n < 1000:
        return inteiro(n, idioma, feminino)
    tabela = _ORD_PT if idioma == "pt" else _ORD_ES
    especiais = {11: "undécimo", 12: "duodécimo"} if idioma == "es" else {}
    if n in especiais:
        partes = [especiais[n]]
    else:
        partes = [tabela[2][n // 100], tabela[1][n // 10 % 10], tabela[0][n % 10]]
    if feminino:
        partes = [p[:-1] + "a" if p else p for p in partes]
    return " ".join(p for p in partes if p)


ANO = re.compile(r"1[1-9]\d\d|20\d\d")


def ano(n: int, idioma: str) -> str:
    """Só o inglês diz o ano em pares: 1998 é "nineteen ninety-eight"."""
    if idioma != "en" or not 1100 <= n <= 2099 or 2000 <= n <= 2009:
        return inteiro(n, idioma, antes_de_nome=False)
    seculo, resto = divmod(n, 100)
    fim = "hundred" if not resto else f"oh {_EN[resto]}" if resto < 10 else ate_mil_en(resto)
    return f"{ate_mil_en(seculo)} {fim}"


def decada(n: int) -> str:
    if n == 0:
        return "hundreds"
    texto = ate_mil_en(n)
    return texto[:-1] + "ies" if texto.endswith("y") else texto + "s"
