"""O texto como ele é dito em voz alta, em português, inglês, espanhol e francês.

O modelo de voz lê letra e pontuação; número, moeda, data, hora, sigla e símbolo ele adivinha, e às vezes erra ou pula.
Aqui tudo vira palavra antes de chegar nele. Nada é inventado: o que não tem leitura (emoji, marcação) sai, e um
endereço de internet fica só com o nome do site.
"""

import re
import unicodedata

from esteira.estudio.linguas import (
    DUAS_LETRAS, ESCALA_CURTA, ESCRITAS, FEMININAS, FRACOES, IDIOMAS, LIGACOES, LINGUAS, MASCULINAS, METADE, SIMBOLOS,
    SOBRE, VEZES)
from esteira.estudio.numeros import ANO, ZERO, algarismo, algarismos, ano, ate_mil_en, decada, inteiro, ordinal

# --- números escritos ----------------------------------------------------------------------------------------------

_N = r"\d+(?:[.,\u00a0\u202f ]\d{3})*(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
_ESPACO = r"[ \u00a0\u202f]?"


def _partes(escrito: str, idioma: str) -> tuple[int, str, str]:
    """(inteiro, casas decimais, sinal que as separa). Quem decide é a escrita da língua; na dúvida, o último sinal."""
    limpo = re.sub(r"[\s\u00a0\u202f]", "", escrito)
    decimal = LINGUAS[idioma].decimal
    milhar = "," if decimal == "." else "."
    sinais = [c for c in limpo if c in ".,"]
    if len(set(sinais)) == 2:
        decimal = sinais[-1]
        milhar = "," if decimal == "." else "."
    elif sinais and (sinais[0] == milhar or len(sinais) > 1):
        em_grupos = re.fullmatch(r"[1-9]\d{0,2}(?:[.,]\d{3})+", limpo)
        if not em_grupos:
            decimal, milhar = milhar, decimal  # "GPT 3.5" num texto em português
        elif sinais[0] != milhar:
            decimal, milhar = milhar, decimal
    inteiro_, sinal, casas = limpo.replace(milhar, "").partition(decimal)
    return int(inteiro_), casas, sinal


def numero(escrito: str, idioma: str, feminino: bool = False, antes_de_nome: bool = True) -> str:
    """O número como a pessoa escreveu ("1.299,90", "3.5", "0,5"), por extenso."""
    bruto = escrito.strip()
    if re.fullmatch(r"0\d+", bruto):
        return algarismos(bruto, idioma)
    n, casas, sinal = _partes(bruto, idioma)
    if not casas:
        return inteiro(n, idioma, feminino, antes_de_nome)
    lingua = LINGUAS[idioma]
    if idioma == "en" or len(casas) > 2:
        fim = " ".join(algarismo(c, idioma) for c in casas)
    else:
        zeros = len(casas) - len(casas.lstrip("0"))
        valor = [ZERO[idioma]] * (zeros if casas.strip("0") else len(casas))
        fim = " ".join([*valor, *([inteiro(int(casas), idioma, False, False)] if casas.strip("0") else [])])
    dito = lingua.ponto if sinal == "." else lingua.virgula
    return f"{inteiro(n, idioma, feminino, False)} {dito} {fim}"


def _nome_feminino(palavra: str, idioma: str) -> bool:
    palavra = palavra.lower()
    if idioma == "en" or palavra in MASCULINAS:
        return False
    if palavra in FEMININAS:
        return True
    if idioma == "fr":
        return palavra.endswith(("tion", "tions", "ée", "ées", "ette", "ettes", "euse", "euses"))
    fins = ("a", "as", "ção", "ções", "são", "sões", "dade", "dades", "gem", "gens") if idioma == "pt" else (
        "a", "as", "ción", "ciones", "sión", "siones", "dad", "dades")
    return palavra.endswith(fins)


# --- as regras, na ordem em que rodam -------------------------------------------------------------------------------


_INICIO = {"en": r"[bcdfgpstw]?[rl]|[sctwp]h|th?r|s[ctpkmnwl]r?|tw|dw|qu|kn|wr|[bcdfghjklmnpqrstvwxyz]"}
_FIM = {"en": r"[lnrs]?[bcdfgklmnprstvwxz]s?|ck|ss|ll|ff|[sctg]h|ng|nk"}


def _pronunciavel(sigla: str, idioma: str) -> bool:
    """ONU e NASA têm sílabas; INSS e CNPJ não."""
    if len(sigla) < 3:
        return False
    inicio = _INICIO.get(idioma, r"[bcdfgpt][rl]|ch|qu|gu|[bcdfghjklmnpqrstvwxyz]")
    fim = _FIM.get(idioma, r"[bcdfgklmnprstxz]|ng|ns")
    return bool(re.fullmatch(
        rf"(?:(?:{inicio})?[aeiouy]{{1,2}}(?:[mnrlsz](?![aeiouy]))?)+(?:(?<=[aeiouy])(?:{fim}))?", sigla.lower()))


def soletrar(letras: str, idioma: str) -> str:
    nomes = LINGUAS[idioma].letras
    return " ".join(nomes.get(_sem_acento(c), c) for c in letras.lower()).replace("_", " ")


def _sem_acento(c: str) -> str:
    return unicodedata.normalize("NFD", c)[0]


def _sigla(achado: re.Match, idioma: str, gritado: bool) -> str:
    sigla, plural = achado["sigla"], achado["plural"] or ""
    lingua = LINGUAS[idioma]
    if sigla in lingua.siglas:
        return lingua.siglas[sigla] + (plural if sigla == "TV" else "")
    if sigla in lingua.soletradas and not gritado:
        return soletrar(sigla, idioma) + plural
    palavra = sigla in lingua.faladas or sigla.lower() in DUAS_LETRAS[idioma] or not sigla.isascii() or (
        bool(re.search(r"[AEIOUY]", sigla)) and (gritado or len(sigla) > 5 or _pronunciavel(sigla, idioma)))
    return (sigla.lower() if palavra else soletrar(sigla, idioma)) + plural


_ROMANO = re.compile(r"\b(?=[IVX]{2,}\b)X{0,3}(?:IX|IV|V?I{0,3})\b")


def _valor_romano(texto: str) -> int:
    valores = [{"I": 1, "V": 5, "X": 10}[c] for c in texto]
    return sum(-v if v < proximo else v for v, proximo in zip(valores, [*valores[1:], 0]))


_SITE = re.compile(
    r"(?:https?://|www\.)[^\s<>\"'()]+|"
    r"\b(?:[a-z0-9-]+\.)+(?:com|org|net|gov|edu|io|ai|app|dev|tv|info)(?:\.[a-z]{2})?\b(?:/[^\s<>\"'()]*)?",
    re.IGNORECASE)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")


def _dito_do_site(endereco: str, idioma: str) -> str:
    """Só o nome do site: o caminho e os códigos não dizem nada a quem ouve."""
    casa = re.split(r"[/?#:]", re.sub(r"^(?:https?://)?(?:www\.)?", "", endereco, flags=re.IGNORECASE))[0]
    partes = [p for p in casa.rstrip(".").split(".") if p]
    ditas = [soletrar(p, idioma) if i and len(p) == 2 else p.replace("-", " ") for i, p in enumerate(partes)]
    return f" {LINGUAS[idioma].ponto_do_site} ".join(ditas)


def _site(achado: re.Match, idioma: str) -> str:
    fim = re.search(r"[.,;:!?…]+$", achado[0])
    return _dito_do_site(achado[0], idioma) + (fim[0] if fim else "")


def _email(achado: re.Match, idioma: str) -> str:
    nome, _, casa = achado[0].partition("@")
    ponto = f" {LINGUAS[idioma].ponto_do_site} "
    return f"{ponto.join(re.split(r'[._+-]', nome))} {LINGUAS[idioma].arroba} {_dito_do_site(casa, idioma)}"


_FICAM = "°º©®™"


def sem_enfeite(texto: str) -> str:
    """Tira emoji, marcação de texto e etiquetas, sem colar as palavras vizinhas."""
    texto = unicodedata.normalize("NFC", texto)
    texto = re.sub(r"[0-9#*]\ufe0f?\u20e3", " ", texto)  # 1️⃣
    for fracao, escrita in (("½", "1/2"), ("¼", "1/4"), ("¾", "3/4")):
        texto = re.sub(rf"\s?{fracao}", f" {escrita}", texto)
    texto = re.sub(r"<[^<>]{0,60}>", " ", texto)  # o modelo trata <laugh> como ordem; aqui é só texto
    saida = []
    for c in texto:
        categoria = unicodedata.category(c)
        if c in _FICAM:
            saida.append("" if c in "©®™" else c)
        elif categoria in ("So", "Cs", "Co", "Cn") or "\U0001f3fb" <= c <= "\U0001f3ff" or c in "\u200d\ufe0f\ufe0e":
            saida.append(" ")
        elif categoria == "Cf" or categoria == "Cc" and c not in "\n\t":
            continue
        else:
            saida.append(c)
    texto = "".join(saida)
    texto = re.sub(r"[*_~`|\\^{}\[\]•·]+", " ", texto)
    return re.sub(r"#(?=[^\W\d])", "", texto)  # #podcast vira podcast


def _dinheiro(texto: str, idioma: str) -> str:
    lingua = LINGUAS[idioma]
    texto = texto.replace("U$", "US$")
    simbolo = r"R\$|US\$|€|£|\$"
    escala = rf"(?:{_ESPACO}(?P<escala>{'|'.join(sorted(ESCRITAS[idioma], key=len, reverse=True))})\b)?"

    def dizer(achado: re.Match) -> str:
        singular, plural, centavo, centavos, feminino = lingua.moedas[achado["moeda"]]
        n, casas, _ = _partes(achado["valor"], idioma)
        if achado["escala"]:
            dita = ESCALA_CURTA.get(achado["escala"], achado["escala"])
            valor = numero(achado["valor"], idioma, feminino and dita in ("mil", "mille"))
            if (valor, dita) in (("um", "mil"), ("un", "mil"), ("un", "mille")):
                valor = ""
            liga = "" if dita in ("mil", "mille", "thousand") or not lingua.de_moeda else (
                "d'" if idioma == "fr" and plural[0] in "aeiou" else f"{lingua.de_moeda} ")
            return f"{valor} {dita} {liga}{plural}".strip()
        partes = []
        if len(casas) > 2:  # preço de combustível: R$ 5,899
            return f"{numero(achado['valor'], idioma, feminino)} {plural}"
        moedinhas = int(casas.ljust(2, "0")) if casas else 0
        if n or not moedinhas:
            liga = " "
            if n >= 10 ** 6 and n % 10 ** 6 == 0 and lingua.de_moeda:
                liga = " d'" if idioma == "fr" and plural[0] in "aeiou" else f" {lingua.de_moeda} "
            partes.append(f"{inteiro(n, idioma, feminino)}{liga}{singular if n == 1 else plural}")
        if moedinhas:
            partes.append(f"{inteiro(moedinhas, idioma)} {centavo if moedinhas == 1 else centavos}")
        return f" {lingua.e} ".join(partes)

    texto = re.sub(rf"(?P<moeda>{simbolo}){_ESPACO}(?P<valor>{_N}){escala}", dizer, texto)
    return re.sub(rf"(?P<valor>{_N}){escala}{_ESPACO}(?P<moeda>€|£|R\$|US\$|\$)", dizer, texto)


def _data(dia: int, mes: int, ano_: int | None, idioma: str) -> str:
    nome = LINGUAS[idioma].meses[mes - 1]
    if idioma == "en":
        return f"{nome} {ordinal(dia, 'en')}" + (f", {ano(ano_, 'en')}" if ano_ else "")
    dito = ordinal(1, idioma) if dia == 1 else inteiro(dia, idioma, antes_de_nome=False)
    if idioma == "fr":
        return f"{dito} {nome}" + (f" {inteiro(ano_, 'fr')}" if ano_ else "")
    return f"{dito} de {nome}" + (f" de {inteiro(ano_, idioma, antes_de_nome=False)}" if ano_ else "")


def _datas(texto: str, idioma: str) -> str:
    def certa(dia: int, mes: int) -> bool:
        return 1 <= dia <= 31 and 1 <= mes <= 12

    def iso(m: re.Match) -> str:
        a, mes, dia = int(m[1]), int(m[2]), int(m[3])
        return _data(dia, mes, a, idioma) if certa(dia, mes) else m[0]

    def barras(m: re.Match) -> str:
        a, b = int(m[1]), int(m[2])
        ano_ = int(m[3]) if m[3] else None
        if ano_ is not None and ano_ < 100:
            ano_ += 2000 if ano_ < 50 else 1900
        dia, mes = (b, a) if idioma == "en" and certa(b, a) else (a, b)
        return _data(dia, mes, ano_, idioma) if certa(dia, mes) else m[0]

    texto = re.sub(r"\b(\d{4})-(\d\d)-(\d\d)\b", iso, texto)
    texto = re.sub(r"(?<![\d/])(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?![\d/])", barras, texto)
    texto = re.sub(r"(?<![\d/])(\d{1,2})/(\d{1,2})/(\d{2})(?![\d/])", barras, texto)
    texto = re.sub(r"(?<![\d/])(\d\d)/(\d\d)()(?![\d/])", lambda m: barras(m), texto)
    meses = "|".join(LINGUAS[idioma].meses)
    if idioma == "en":
        texto = re.sub(rf"\b({meses}) (\d{{1,2}})(?:st|nd|rd|th)?\b(?:, (\d{{4}}))?", lambda m: (
            f"{m[1]} {ordinal(int(m[2]), 'en')}" + (f", {ano(int(m[3]), 'en')}" if m[3] else ""))
            if 1 <= int(m[2]) <= 31 else m[0], texto)
        return re.sub(rf"\b({meses}) (\d{{4}})\b", lambda m: f"{m[1]} {ano(int(m[2]), 'en')}", texto)
    primeiro = r"\b1(?:º|°|o|er|\.º)?"
    return re.sub(rf"{primeiro}(?= (?:de )?(?:{meses})\b)", ordinal(1, idioma), texto, flags=re.IGNORECASE)


def _horas(texto: str, idioma: str) -> str:
    lingua = LINGUAS[idioma]
    um, varias, _ = lingua.unidades["h"]
    minuto, minutos, minuto_feminino = lingua.unidades["min"]

    def dizer(m: re.Match) -> str:
        h, resto = int(m["h"]), int(m["min"] or 0)
        if h > 24 or resto > 59:
            return m[0]
        prefixo = m["antes"] or ""
        if idioma == "pt" and h <= 1:  # "à uma", "à zero hora"
            prefixo = re.sub(r"s $", " ", prefixo) if prefixo.lower() in ("às ", "das ") else prefixo
        if idioma == "en":
            sufixo = (m["ampm"] or "").replace(".", "").replace(" ", "").upper()
            dito = ate_mil_en(h) or "zero"
            dito += f" oh {algarismo(str(resto), 'en')}" if 0 < resto < 10 else f" {ate_mil_en(resto)}" if resto else (
                "" if sufixo else " o'clock" if 0 < h <= 12 else " hundred hours")
            return prefixo + dito + (f" {' '.join(sufixo)}" if sufixo else "")
        horas = f"{inteiro(h, idioma, True)} {um if h <= 1 and idioma != 'es' or h == 1 else varias}"
        if not resto:
            return prefixo + horas
        if idioma == "fr":
            return f"{prefixo}{horas} {inteiro(resto, 'fr', True)}"
        if h and (prefixo or ":" in m[0]):  # hora do relógio: "às quatorze e trinta"
            return f"{prefixo}{inteiro(h, idioma, True)} {lingua.e} {inteiro(resto, idioma, antes_de_nome=False)}"
        do_fim = minuto if resto == 1 else minutos
        return f"{prefixo}{horas} {lingua.e} {inteiro(resto, idioma, minuto_feminino)} {do_fim}"

    antes = {"pt": r"(?P<antes>\b(?:às|das|as|até as|pelas|desde as|à|a) )?", "es": r"(?P<antes>\b(?:las|la) )?"}.get(
        idioma, r"(?P<antes>(?!))?")
    ampm = r"(?: ?(?P<ampm>[ap]\.? ?m\b\.?|[AP]\.? ?M\b\.?))" if idioma == "en" else r"(?P<ampm>(?!))?"
    if idioma == "en":
        texto = re.sub(rf"\b{antes}(?P<h>\d{{1,2}})(?::(?P<min>\d\d))?{ampm}", dizer, texto)
        return re.sub(rf"\b{antes}(?P<h>\d{{1,2}}):(?P<min>\d\d)(?P<ampm>(?!))?\b(?!:)", dizer, texto)
    texto = re.sub(rf"{antes}\b(?P<h>\d{{1,2}}) ?h ?(?P<min>\d\d)(?: ?min)?\b{ampm}", dizer, texto, flags=re.IGNORECASE)
    texto = re.sub(rf"{antes}\b(?P<h>\d{{1,2}}):(?P<min>\d\d)\b(?!:){ampm}", dizer, texto, flags=re.IGNORECASE)
    return re.sub(rf"{antes}\b(?P<h>\d{{1,2}}) ?h(?P<min>(?!))?s?\b(?! ?\d){ampm}", dizer, texto, flags=re.IGNORECASE)


def _ordinais(texto: str, idioma: str) -> str:
    def dizer(m: re.Match) -> str:
        sinal = m[2].lower()
        n = int(re.sub(r"\D", "", m[1]))
        if idioma == "es" and sinal == "er":
            return {1: "primer", 3: "tercer"}.get(n, ordinal(n, "es"))
        feminino = sinal.strip(".") in ("ª", "a", "re", "ère", "ra", "nda", "da", "ta")
        return ordinal(n, idioma, feminino)

    sinais = {"pt": r"\.?[ºª]|°(?![CF])(?= [a-zà-ú])", "en": r"st|nd|rd|th", "es": r"\.?[ºª]|er|°(?![CF])(?= [a-zà-ú])",
              "fr": r"ers?|re|ère|èmes?|e|es"}[idioma]
    if idioma == "fr":
        texto = re.sub(r"\b([IVX]+)e(?=\b)", lambda m: f"{_valor_romano(m[1])}e", texto)
    if idioma == "en":
        texto = re.sub(r"(?<![\w'])'?(\d0)s\b", lambda m: decada(int(m[1])), texto)
        texto = re.sub(r"\b(1\d|20)(\d0)s\b", lambda m: f"{ate_mil_en(int(m[1]))} {decada(int(m[2]))}", texto)
    return re.sub(rf"\b(\d{{1,3}})({sinais})(?![\wºª])", dizer, texto)


def _romanos(texto: str, idioma: str) -> str:
    """Século XXI, Dom Pedro II, capítulo IV. Uma letra só fica de fora: "V" e "I" são quase sempre outra coisa."""
    seculo = LINGUAS[idioma].seculo

    def no_seculo(m: re.Match) -> str:
        n = _valor_romano(m[2])
        em_ordem = idioma == "pt" and n <= 10
        return f"{m[1]} {ordinal(n, idioma) if em_ordem else inteiro(n, idioma, antes_de_nome=False)}"

    if idioma in ("pt", "es"):
        texto = re.sub(rf"\b({seculo}) ([IVX]+)\b", no_seculo, texto, flags=re.IGNORECASE)

    def dizer(m: re.Match) -> str:
        n = _valor_romano(m[0])
        depois_de_nome = re.search(r"\b[A-ZÀ-Ý][a-zà-ÿ]+ $", texto[:m.start()])
        capitulo = re.search(r"\b(?:cap[ií]tulo|parte|tomo|volume|chapter|part|act|ato|acto|acte|chapitre|partie|tome|"
                             r"world war|guerra|guerre mondiale) $", texto[:m.start()], re.IGNORECASE)
        if depois_de_nome and not capitulo:
            if idioma == "en":
                return f"the {ordinal(n, 'en')}"
            if idioma in ("pt", "es") and n <= 10:
                return ordinal(n, idioma)
        return inteiro(n, idioma, antes_de_nome=False)

    return _ROMANO.sub(dizer, texto)


_TELEFONE = re.compile(r"(?<![\d.,])(?:\+\d{1,3}[ -]?)?(?:(?:\(\d{2,3}\) ?|\d{2,3}[ -])\d{3,5}|\d{5})-\d{4}(?![\d-])")
_CODIGO = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d\d\b|\b\d\d\.\d{3}\.\d{3}/\d{4}-\d\d\b|\b\d{5}-\d{3}\b")


def _contas(texto: str, idioma: str) -> str:
    """Porcentagem, faixa, unidade de medida, fração, multiplicação e número com nº na frente."""
    lingua = LINGUAS[idioma]
    texto = _TELEFONE.sub(lambda m: algarismos(m[0], idioma), _CODIGO.sub(lambda m: algarismos(m[0], idioma), texto))
    texto = re.sub(r"(?<!\w)(?:[nN][º°]s?|[nN]\.[º°]|№|#)\s?(?=\d)", f"{lingua.numero} ", texto)
    if idioma == "en":
        texto = re.sub(r"\bNos?\. ?(?=\d)", "number ", texto)
    texto = re.sub(r"(?<![\d/])1/2(?= (?:d[aeo]s?|del|du|des|d')\b)", METADE[idioma], texto)
    texto = re.sub(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])", lambda m: FRACOES[idioma].get(m[0]) or (
        f" {SOBRE[idioma]} ".join(numero(n, idioma, antes_de_nome=False) for n in m.groups())), texto)
    # Faixa: 10-20%, 2020–2024. O sinal solto antes de um número é "menos".
    texto = re.sub(rf"(?<![\w.,-])({_N})(%?) ?[-–—] ?(?={_N})(?!\d+-)", rf"\1\2 {lingua.a} ", texto)
    texto = re.sub(r"(?<![\w)])[-−–](?=\d)", f"{lingua.menos} ", texto)
    texto = re.sub(r"(?<!\w)\+ ?(?=\d)", f"{lingua.mais} ", texto)
    texto = re.sub(rf"({_N}) ?[xX×] ?(?=\d)", rf"\1 {lingua.por} ", texto)
    vez, vezes = VEZES[idioma]
    texto = re.sub(rf"\b({_N})[xX×]\b", lambda m: (
        f"{numero(m[1], idioma, idioma != 'en')} {vez if m[1] == '1' else vezes}"), texto)
    texto = re.sub(rf"({_N}){_ESPACO}%", lambda m: (
        f"{numero(m[1], idioma, antes_de_nome=False)} {lingua.por_cento}"), texto)
    texto = texto.replace("%", f" {lingua.por_cento}")
    texto = re.sub(r"º(?=[CF]\b)", "°", texto)
    nomes = "|".join(re.escape(u) for u in sorted(lingua.unidades, key=len, reverse=True))

    def medida(m: re.Match) -> str:
        singular, plural, feminino = lingua.unidades[m[2]]
        n, casas, _ = _partes(m[1], idioma)
        return f"{numero(m[1], idioma, feminino)} {singular if n == 1 and not casas else plural}"

    return re.sub(rf"(?<![\w.,])({_N}){_ESPACO}({nomes})(?![\w/²³])", medida, texto)


def _numeros(texto: str, idioma: str) -> str:
    def dizer(m: re.Match) -> str:
        escrito = m[0]
        if re.fullmatch(r"\d{8,}", escrito):
            return algarismos(escrito, idioma)
        if idioma == "en" and ANO.fullmatch(escrito):
            return ano(int(escrito), "en")
        depois = re.match(r"[ \u00a0]([^\W\d]+)", texto[m.end():])
        proxima = depois[1] if depois else ""
        if proxima in ("mil", "mille"):  # "2 mil pessoas"
            outra = re.match(r"[ \u00a0][^\W\d]+ ([^\W\d]+)", texto[m.end():])
            proxima = outra[1] if outra else ""
        nome = len(proxima) > 1 and proxima.lower() not in DUAS_LETRAS[idioma] and proxima.lower() not in LIGACOES
        return numero(escrito, idioma, nome and _nome_feminino(proxima, idioma), nome)

    texto = re.sub(rf"(?<!\d)(?:{_N})(?!\d)", dizer, texto)
    return re.sub(r"\d", lambda m: f" {algarismo(m[0], idioma)} ", texto)


def _gritado(texto: str) -> bool:
    """A frase inteira em maiúsculas é ênfase, e não uma fila de siglas."""
    palavras = re.findall(r"[^\W\d_]+", texto)
    return len(palavras) >= 2 and all(p.isupper() for p in palavras)


def _siglas(texto: str, idioma: str) -> str:
    texto = re.sub(r"\b(?:[A-Z]\.){2,}", lambda m: m[0].replace(".", ""), texto)  # E.U.A.
    texto = re.sub(r"\b([A-Z])\. (?=[A-Z]\. |[A-Z][a-zà-ÿ]+)(?<=[A-Z]\. [A-Z]\. )|(?<![\w.])([A-Z])\. (?=[A-Z]\. )",
                   lambda m: f"{m[1] or m[2]} ", texto)  # J. R. R. Tolkien
    for escrita, dita in LINGUAS[idioma].siglas.items():
        if not escrita.isupper():
            texto = re.sub(rf"\b{re.escape(escrita)}\b", dita, texto)
    texto = re.sub(r"(?<=[A-Za-z])-?(?=\d)|(?<=\d)-?(?=[A-Za-z])", " ", texto)  # GPT-4, MP3, 4K

    def dizer(frase: str) -> str:
        gritado = _gritado(frase)
        return re.sub(r"\b(?P<sigla>[A-ZÀ-Ý]{2,})(?P<plural>s?)\b", lambda m: _sigla(m, idioma, gritado), frase)

    return "".join(map(dizer, re.split(r"(?<=[.!?…])(?=\s)", texto)))


def _letra_solta(texto: str, idioma: str) -> str:
    """O K de "4K" e o B de "plano B". Em inglês o modelo já lê a letra; "A", "E" e "O" sozinhas são palavras."""
    if idioma == "en":
        return texto
    return re.sub(r"(?<![\w'’])([B-DF-HJ-NP-Z])(?![\w'’])", lambda m: soletrar(m[1], idioma), texto)


def falar(texto: str, idioma: str) -> str:
    """O texto pronto para a voz, sem algarismo, sigla, símbolo nem emoji. Vazio quando não sobra nada a dizer."""
    if idioma not in LINGUAS:
        raise ValueError(f"idioma sem leitura por extenso: {idioma}. Use um destes: {', '.join(IDIOMAS)}")
    texto = _EMAIL.sub(lambda m: _email(m, idioma), sem_enfeite(texto))
    texto = _SITE.sub(lambda m: _site(m, idioma), texto)
    for regex, extenso in LINGUAS[idioma].abreviacoes:
        texto = re.sub(rf"(?<![\w.]){regex}(?!\w)", extenso + ("." if regex.startswith("etc") else ""), texto)
    texto = re.sub(r"\bet ?c[ée]tera\.(?=[,;:!?.]| [a-zà-ÿ])", lambda m: m[0][:-1], texto)
    for regra in (_datas, _horas, _dinheiro, _ordinais, _romanos, _contas, _siglas, _numeros, _letra_solta):
        texto = regra(texto, idioma)
    for simbolo, dito in SIMBOLOS[idioma].items():
        texto = texto.replace(simbolo, f" {dito} ")
    return _arrumar(texto)


def _arrumar(texto: str) -> str:
    texto = re.sub(r"[$#/°ºª]", " ", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "No")  # um ² que sobrou sem unidade
    texto = re.sub(r"(?<=\w)[:](?=\w)", " ", texto)
    texto = re.sub(r"\s*[–—]\s*|\s+-\s+", ", ", texto)
    texto = re.sub(r"\s+([,.;:!?…])", r"\1", re.sub(r"\s+", " ", texto))
    texto = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", texto)
    texto = re.sub(r"^[\s,;:.)]+", "", texto).strip()
    return texto if re.search(r"\w", texto) else ""
