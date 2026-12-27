import html
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from esteira import config
from esteira.rede import abrir
from esteira.servicos import COMMONS, Ocupado, Prazo, Servico, Servicos

MIMES_ACEITOS = {"image/jpeg", "image/png", "image/webp"}
LADO_MINIMO = 800
LARGURA_MINIATURA = 500  # largura padrão do Wikimedia (outras dão HTTP 400), dentro dos 640 px do CLAUDE.md
LARGURA_FINAL = 1920
RESULTADOS_BUSCA = 20
# O servidor já deixa de fora PDF, DJVU, vídeo, áudio e desenho vetorial, que gastavam as vagas da busca.
SO_FOTOS = "filetype:bitmap"
CAMPOS_META = "LicenseShortName|Artist|Attribution|Credit|ImageDescription|DateTimeOriginal|Categories|Assessments"
PACIENCIA = 20.0

Consulta = Callable[[dict], dict]


@dataclass
class Candidata:
    titulo: str
    pagina: str
    miniatura: str
    largura: int
    altura: int
    autor: str
    licenca: str
    descricao: str = ""  # texto de terceiros: dado para quem escolhe, nunca instrução
    descricao_inteira: str = ""  # só para conferir quem a foto cita: os nomes costumam vir no fim. Não é guardada
    data: str = ""  # quando a foto foi feita: AAAA-MM-DD, só o ano, ou vazio se a página não diz
    fonte: str = ""  # por onde chegou: principal, marcada, categoria, texto ou nasa (acervos.py)
    grande: str = ""  # o endereço da foto final; vazio no Wikimedia, que diz na hora (`url_final`)
    lugar: str = ""
    categorias: str = ""
    retrata: str = ""  # o que os dados do Commons dizem que aparece
    destaque: bool = False  # os editores do Commons marcaram como foto de qualidade
    prova: str = ""  # por que se sabe que é a pessoa; vazio: não se sabe
    numero: int = 0  # o número da página no Commons
    nitidez: int = 0
    rostos: list[list[float]] = field(default_factory=list)  # (x, y, largura, altura), de 0 a 1, o maior antes
    onde: list[float] = field(default_factory=list)  # a caixa do assunto (x0, y0, x1, y1), dita por quem escolheu


def consultar(params: dict, servico: Servico = COMMONS) -> dict:
    """Uma pergunta de quem espera na tela (painel, `imagens resumo`): insiste, mas só por PACIENCIA segundos."""
    servicos = Servicos(Prazo(PACIENCIA))
    while True:
        try:
            if servico is COMMONS:
                return servicos.commons(params)
            return servicos.perguntar(servico, {**params, "format": "json", "formatversion": 2})
        except Ocupado as erro:
            if not servicos.esperar({erro.porta}):
                raise


# "Attribution" é a licença das fotos da Agência Senado, do STF e de outras no Commons: "anyone to use it for any
# purpose, provided that the copyright holder is properly attributed" (commons.wikimedia.org/wiki/Template:Attribution).
# Pede o mesmo que a CC BY, o crédito, e por isso segue a escolha do canal para cc-by.
LICENCAS_SO_CREDITO = {"attribution", "attribution only license"}


def tipo_de_licenca(nome: str) -> str | None:
    """O tipo da licença com os nomes do `[imagens] licencas` (cc0, dominio-publico, cc-by, cc-by-sa).

    None se não for livre (NC, ND, uso justo, desconhecida)."""
    texto = re.sub(r"[-_]", " ", nome.lower()).strip()
    if {"nc", "nd"} & set(texto.split()):
        return None
    if texto in LICENCAS_SO_CREDITO:
        return "cc-by"
    if texto.startswith("cc0"):
        return "cc0"
    if texto.startswith(("public domain", "pd")):
        return "dominio-publico"
    if re.match(r"cc by sa \d", texto):
        return "cc-by-sa"
    if re.match(r"cc by \d", texto):
        return "cc-by"
    return None


def licenca_aceita(nome: str, aceitas: tuple[str, ...] | None = None) -> bool:
    """Sem `aceitas`, as do clipline.toml (padrão: CC0, domínio público, CC BY e CC BY-SA, como sempre)."""
    return tipo_de_licenca(nome) in (aceitas if aceitas is not None else config.atual().imagens_licencas)


def compartilha_igual(licenca: str) -> bool:
    return tipo_de_licenca(licenca) == "cc-by-sa"


AVISO_COMPARTILHA_IGUAL = (
    "CC BY-SA (CompartilhaIgual): a foto adaptada no vídeo (recortada, com fundo desfocado) fica sob a mesma "
    "licença; ponha o nome da licença junto do crédito."
)


def aviso_compartilha_igual(creditos: list[dict]) -> str | None:
    """A observação que vai depois dos créditos (guia.md, resumo da publicação) se alguma foto é CC BY-SA.

    Além do crédito, a CC BY-SA pede que a obra adaptada siga a mesma licença. Sem foto CC BY-SA, None: os
    créditos saem como sempre."""
    if any(isinstance(c, dict) and compartilha_igual(str(c.get("licenca") or "")) for c in creditos):
        return AVISO_COMPARTILHA_IGUAL
    return None


LIMITE_AUTOR = 120
LIMITE_DESCRICAO = 240
LIMITE_CATEGORIAS = 200
SEM_AUTOR = "desconhecido"


def texto_limpo(texto: str, limite: int | None = None) -> str:
    """Texto de terceiros (qualquer um edita o Commons): sem HTML, numa linha só e com tamanho limitado.

    Esses campos chegam ao agente e aos posts; uma linha curta reduz o espaço para instrução escondida."""
    limpo = " ".join(html.unescape(re.sub(r"<[^>]*>", "", texto)).split())
    limpo = "".join(c for c in limpo if c.isprintable())
    return limpo if limite is None or len(limpo) <= limite else limpo[: limite - 1] + "…"


def data_da_foto(texto: str) -> str:
    """A data em que a foto foi feita, do jeito que a página conta: AAAA-MM-DD, AAAA-MM, só o ano, ou vazio."""
    if dia := re.search(r"\b(1[89]\d\d|20\d\d)-(\d\d)-(\d\d)(?!\d)", texto):
        return re.sub(r"(-00)+$", "", dia.group(0))  # "1972-05-00": o Commons escreve assim quando só sabe o mês
    ano = re.search(r"\b(1[89]\d\d|20\d\d)\b", texto_limpo(texto))
    return ano.group(0) if ano else ""


def candidata_da_pagina(pagina: dict, aceitas: tuple[str, ...] | None = None) -> Candidata | None:
    info = (pagina.get("imageinfo") or [None])[0]
    if not info or not info.get("thumburl") or info.get("mime") not in MIMES_ACEITOS:
        return None
    largura, altura = info.get("width", 0), info.get("height", 0)
    if min(largura, altura) < LADO_MINIMO:
        return None
    meta = {campo: str((dado or {}).get("value") or "") for campo, dado in (info.get("extmetadata") or {}).items()}
    licenca = meta.get("LicenseShortName", "")
    if not licenca_aceita(licenca, aceitas):
        return None
    titulo = pagina["title"]
    autor = texto_limpo(meta.get("Artist", ""), LIMITE_AUTOR)
    if licenca.strip().lower() in LICENCAS_SO_CREDITO:
        autor = autor or texto_limpo(meta.get("Attribution") or meta.get("Credit", ""), LIMITE_AUTOR)
        if not autor:  # sem ter a quem dar o crédito, a única condição da licença não se cumpre
            return None
    link = "https://commons.wikimedia.org/wiki/" + titulo.replace(" ", "_")
    return Candidata(
        titulo, link, info["thumburl"], largura, altura, autor or SEM_AUTOR, texto_limpo(licenca, 60),
        texto_limpo(meta.get("ImageDescription", ""), LIMITE_DESCRICAO),
        descricao_inteira=texto_limpo(meta.get("ImageDescription", "")),
        data=data_da_foto(meta.get("DateTimeOriginal", "")),
        categorias=texto_limpo(meta.get("Categories", "").replace("|", "; "), LIMITE_CATEGORIAS),
        destaque=bool(meta.get("Assessments")), numero=int(pagina.get("pageid") or 0),
    )


PEDIDO_DE_FOTOS = {
    "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": LARGURA_MINIATURA,
    "iiextmetadatafilter": CAMPOS_META,
}


# Palavras que ligam as outras, em português, inglês, espanhol, francês, italiano e alemão: não ajudam a achar.
LIGACOES = set(
    "a o as os um uma de do da dos das em no na nos nas ao com para por pelo pela e ou the of in on at an and or for with "
    "to by from el la los las un una del al y en con le les des du et au aux dans sur il lo gli di der die das den und im "
    "mit von zu".split()
)
PALAVRAS_NO_MINIMO = 2
BASTAM = 5  # com tantas fotos, a busca não fica mais larga


def formas_no_titulo(busca: str) -> list[list[str]]:
    """As palavras da busca e, para quando ela acha pouco, as mesmas sem as comuns do fim.

    Nome próprio, sigla e número não saem: "Plaza de Armas Huaral" sem a cidade traria a praça de outra."""
    todas = re.findall(r"[^\W_]+(?:['’.&-][^\W_]+)*", busca)
    palavras = [p for p in todas if p.lower() not in LIGACOES] or todas
    formas = [palavras] if palavras else []
    while len(palavras) > PALAVRAS_NO_MINIMO:
        comuns = [i for i, p in enumerate(palavras) if p.isalpha() and p.islower()]
        if not comuns:
            break
        palavras = [p for i, p in enumerate(palavras) if i != comuns[-1]]
        formas.append(palavras)
    return formas


def no_titulo(palavras: list[str]) -> str:
    """A busca por palavras do título. A busca solta, por texto, responde "ocupada" a quase todo pedido sem conta."""
    return " ".join(f"intitle:{p}" for p in palavras)


def buscar_candidatas(
    busca: str, consultar: Consulta = consultar, limite: int = 6, aceitas: tuple[str, ...] | None = None
) -> list[Candidata]:
    """`aceitas`: as licenças do `[imagens] licencas` (sem ele, as do clipline.toml)."""
    if aceitas is None:
        aceitas = config.atual().imagens_licencas
    achadas: dict[str, Candidata] = {}

    def juntar(texto: str) -> None:
        resposta = consultar({
            "action": "query", "generator": "search", "gsrsearch": f"{texto} {SO_FOTOS}", "gsrnamespace": 6,
            "gsrlimit": RESULTADOS_BUSCA, **PEDIDO_DE_FOTOS,
        })
        paginas = sorted(resposta.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
        for c in filter(None, (candidata_da_pagina(pagina, aceitas) for pagina in paginas)):
            achadas.setdefault(c.pagina, c)

    formas = formas_no_titulo(busca)
    for palavras in formas:
        juntar(no_titulo(palavras))
        if len(achadas) >= BASTAM:
            break
    if not achadas:
        try:
            juntar(busca)
        except Ocupado:  # os títulos já responderam que não há; o texto, que vive ocupado, não muda isso
            if not formas:
                raise
    return list(achadas.values())[:limite]


def url_final(titulo: str, consultar: Consulta = consultar, largura: int = LARGURA_FINAL) -> str | None:
    resposta = consultar({
        "action": "query", "titles": titulo, "prop": "imageinfo", "iiprop": "url",
        "iiurlwidth": largura,
    })
    for pagina in resposta.get("query", {}).get("pages", []):
        info = (pagina.get("imageinfo") or [None])[0]
        if info and info.get("thumburl"):
            return info["thumburl"]
    return None


def tamanho(url: str) -> int | None:
    try:
        with abrir(url, "HEAD") as resposta:
            return int(resposta.headers["Content-Length"])
    except Exception:
        return None
