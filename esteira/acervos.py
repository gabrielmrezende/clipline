"""De onde vêm as fotos da busca conferida, e a prova de que cada uma mostra a pessoa.

Wikimedia Commons por quatro caminhos (a imagem principal do Wikidata, a marca "retrata", a categoria e o texto) e o
acervo da NASA. A licença é conferida foto a foto. Só o caminho pelo texto depende da busca que vive ocupada.
"""

import re
import urllib.parse
from collections.abc import Iterable
from dataclasses import replace

from esteira.identidade import Identidade, citada, normalizar, outras_pessoas
from esteira.servicos import ESPACO_DAS_CATEGORIAS, NASA, WIKIDATA, Servicos
from esteira.wikimedia import (
    LADO_MINIMO,
    LIMITE_AUTOR,
    LIMITE_DESCRICAO,
    BASTAM,
    PEDIDO_DE_FOTOS,
    SO_FOTOS,
    Candidata,
    candidata_da_pagina,
    data_da_foto,
    formas_no_titulo,
    licenca_aceita,
    no_titulo,
    texto_limpo,
)

POR_TEXTO = 20
POR_MARCA = 30
POR_CATEGORIA = 50
CATEGORIAS_POR_BUSCA = 3
LIMITE_RETRATA = 400  # cabem as seis marcas: um nome cortado aqui seria uma pessoa a mais que ninguém viu
LICENCA_NASA = "Public domain (NASA)"
ASSUNTO_DA_NASA = re.compile(
    r"\b(nasa|astrona\w*|cosmona\w*|space\w*|espac\w*|orbit\w*|foguet\w*|rocket\w*|"
    r"lunar|telescop\w*|artemis|apollo|satelit\w*)\b"
)
# A NASA avisa: o acervo tem foto de terceiros, com direito deles. Na dúvida, fora.
DE_TERCEIROS = re.compile(
    r"©|copyright|\b(esa|jaxa|csa|spacex|roscosmos|gctc|blue origin|boeing|getty|ap photo|reuters)\b", re.IGNORECASE
)


class Acervos:
    def __init__(self, servicos: Servicos, aceitas: tuple[str, ...]) -> None:
        self._servicos, self._aceitas = servicos, aceitas

    def _commons(self, params: dict, fonte: str) -> list[Candidata]:
        resposta = self._servicos.commons({"action": "query", **params, **PEDIDO_DE_FOTOS})
        paginas = sorted((resposta.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 0))
        achadas = (candidata_da_pagina(p, self._aceitas) for p in paginas)
        return [replace(c, fonte=fonte) for c in achadas if c]

    def arquivo(self, titulo: str) -> list[Candidata]:
        return self._commons({"titles": titulo}, "principal")

    def marcadas(self, id_: str) -> list[Candidata]:
        """As fotos em que alguém marcou, nos dados do Commons, que retratam este item (P180)."""
        busca = f"haswbstatement:P180={id_} {SO_FOTOS}"
        return self._commons(
            {"generator": "search", "gsrsearch": busca, "gsrnamespace": 6, "gsrlimit": POR_MARCA}, "marcada"
        )

    def da_categoria(self, categoria: str) -> list[Candidata]:
        """As mais novas primeiro: a categoria de uma pessoa ou de um lugar pode ter milhares."""
        return self._commons(
            {
                "generator": "categorymembers",
                "gcmtitle": f"Category:{categoria}",
                "gcmtype": "file",
                "gcmlimit": POR_CATEGORIA,
                "gcmsort": "timestamp",
                "gcmdir": "desc",
            },
            "categoria",
        )

    def pelo_titulo(self, busca: str) -> list[Candidata]:
        """As fotos com as palavras da busca no título; achando poucas, também as que têm só as principais."""
        achadas: dict[str, Candidata] = {}
        for palavras in formas_no_titulo(busca):
            for c in self.pelo_texto(no_titulo(palavras)):
                achadas.setdefault(c.pagina, c)
            if len(achadas) >= BASTAM:
                break
        return list(achadas.values())

    def pelo_texto(self, busca: str) -> list[Candidata]:
        busca = f"{busca} {SO_FOTOS}"
        return self._commons(
            {"generator": "search", "gsrsearch": busca, "gsrnamespace": 6, "gsrlimit": POR_TEXTO}, "texto"
        )

    def das_categorias_parecidas(self, busca: str) -> list[Candidata]:
        """O caminho de reserva quando a busca de fotos está ocupada: as categorias com esse nome, e o que há nelas."""
        achadas = self._servicos.commons(
            {
                "action": "query",
                "list": "search",
                "srsearch": busca,
                "srnamespace": ESPACO_DAS_CATEGORIAS,
                "srlimit": CATEGORIAS_POR_BUSCA,
                "srprop": "",
            }
        )
        nomes = [c["title"].split(":", 1)[-1] for c in (achadas.get("query") or {}).get("search") or []]
        return [c for nome in nomes for c in self.da_categoria(nome)]

    def da_nasa(self, busca: str) -> list[Candidata]:
        if not licenca_aceita(LICENCA_NASA, self._aceitas):
            return []
        resposta = self._servicos.perguntar(NASA, {"q": busca, "media_type": "image", "page_size": POR_TEXTO})
        itens = (resposta.get("collection") or {}).get("items") or []
        return [c for item in itens if (c := _da_nasa(item))]

    def retratos(self, candidatas: list[Candidata]) -> list[Candidata]:
        """As candidatas com o que os dados do Commons dizem que elas retratam, por extenso."""
        ids = {f"M{c.numero}": c for c in candidatas if c.numero}
        if not ids:
            return candidatas
        dados = self._servicos.commons({"action": "wbgetentities", "ids": "|".join(ids)}).get("entities") or {}
        marcas = {m: _retratados(e) for m, e in dados.items() if isinstance(e, dict)}
        itens = sorted({i for lista in marcas.values() for i in lista})[:50]
        if not itens:
            return candidatas
        nomes = (
            self._servicos.perguntar(
                WIKIDATA,
                {
                    "action": "wbgetentities",
                    "ids": "|".join(itens),
                    "props": "labels",
                    "languages": "pt|pt-br|en|mul",
                    "format": "json",
                    "formatversion": 2,
                },
            ).get("entities")
            or {}
        )
        rotulo = {i: next((r["value"] for r in (e.get("labels") or {}).values()), "") for i, e in nomes.items()}
        por_extenso = {
            ids[m].titulo: ", ".join(filter(None, (rotulo.get(i, "") for i in lista)))
            for m, lista in marcas.items()
            if m in ids
        }
        return [replace(c, retrata=texto_limpo(por_extenso.get(c.titulo, ""), LIMITE_RETRATA)) for c in candidatas]


def _retratados(entidade: dict) -> list[str]:
    afirmacoes = entidade.get("statements") or {}
    marcas = afirmacoes.get("P180", []) if isinstance(afirmacoes, dict) else []
    valores = (((m.get("mainsnak") or {}).get("datavalue") or {}).get("value") for m in marcas)
    return [v["id"] for v in valores if isinstance(v, dict) and v.get("id")][:6]


def _da_nasa(item: dict) -> Candidata | None:
    dados = (item.get("data") or [{}])[0]
    tamanhos = {
        t.group(1): e
        for e in item.get("links") or []
        if (t := re.search(r"~(\w+)\.(?:jpe?g|png)$", str(e.get("href")), re.I))
    }
    maior, pequena = tamanhos.get("orig") or tamanhos.get("large"), tamanhos.get("small") or tamanhos.get("thumb")
    grande = tamanhos.get("large") or maior
    if not maior or not pequena or min(maior.get("width") or 0, maior.get("height") or 0) < LADO_MINIMO:
        return None
    campos = {
        c: texto_limpo(str(dados.get(c) or ""))
        for c in ("title", "description", "photographer", "secondary_creator", "location")
    }
    if DE_TERCEIROS.search(" ".join(campos.values())):
        return None
    autor = campos["photographer"] or campos["secondary_creator"]
    autor = autor if "nasa" in autor.lower() else f"NASA/{autor}" if autor else "NASA"
    id_ = str(dados.get("nasa_id") or "")
    return Candidata(
        campos["title"] or id_,
        f"https://images.nasa.gov/details/{urllib.parse.quote(id_)}",
        _seguro(pequena["href"]),
        maior["width"],
        maior["height"],
        texto_limpo(autor, LIMITE_AUTOR),
        LICENCA_NASA,
        texto_limpo(campos["description"], LIMITE_DESCRICAO),
        descricao_inteira=campos["description"],
        data=data_da_foto(str(dados.get("date_created") or "")),
        fonte="nasa",
        grande=_seguro(grande["href"]),
        lugar=texto_limpo(campos["location"], 60),
    )


def _seguro(url: str) -> str:
    partes = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(
        ("https", partes.netloc, urllib.parse.quote(urllib.parse.unquote(partes.path)), "", "")
    )


def assunto_da_nasa(*textos: str) -> bool:
    return bool(ASSUNTO_DA_NASA.search(normalizar(" ".join(textos))))


def com_prova(candidatas: Iterable[Candidata], quem: Identidade) -> list[Candidata]:
    """Só as fotos em que uma fonte diz que é a pessoa. O texto achado na busca não prova: pode ser um xará."""
    provadas = []
    for c in candidatas:
        cita = citada(quem, c.titulo, c.descricao)
        prova = {
            "principal": f"é a imagem principal de {quem.nome} no Wikidata",
            "marcada": f"o Commons marca {quem.nome} nesta foto" if cita or _na_categoria(quem, c) else "",
            "categoria": f"está na categoria de {quem.nome} no Commons, com o nome no título ou na descrição"
            if cita
            else "",
            "nasa": f"a legenda da NASA diz que é {quem.nome}" if cita and assunto_da_nasa(quem.fatos) else "",
        }.get(c.fonte, "")
        if prova and so_fala_de(quem, c):
            provadas.append(replace(c, prova=prova))
    return provadas


def _na_categoria(quem: Identidade, c: Candidata) -> bool:
    """A marca sozinha não basta: há foto do museu de Cristiano Ronaldo marcada como Ronaldo Nazário."""
    categorias = normalizar(c.categorias)
    return bool(quem.categoria) and normalizar(quem.categoria) in categorias or citada(quem, c.categorias)


def so_fala_de(quem: Identidade, c: Candidata) -> bool:
    """Se o texto cita mais gente, o único rosto em destaque pode ser o do outro, e pela aparência não se confirma.

    O título com o nome da pessoa, e de mais ninguém, basta: a descrição costuma citar quem só estava no evento.
    Sem isso vale a descrição inteira: a Agência Senado abre com o assunto da sessão e só no fim diz quem aparece."""
    if c.fonte == "principal":
        return True
    if any(outras_pessoas(quem, marca) for marca in c.retrata.split(", ")):
        return False
    textos = (c.titulo,) if citada(quem, c.titulo) else (c.titulo, c.descricao_inteira or c.descricao)
    autor = normalizar(c.autor)
    return not any(normalizar(nome) not in autor for nome in outras_pessoas(quem, *textos))
