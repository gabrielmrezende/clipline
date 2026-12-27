"""Quem é a pessoa (ou o que é a coisa) citada na fala, pelo Wikidata.

Achar "João Campos" num texto não diz qual João Campos é. Aqui o nome vira um item do Wikidata, e só quando o cargo, a
profissão ou o lugar batem com o contexto que veio junto. Na dúvida, ninguém: foto da pessoa errada é pior que nenhuma.
Nada aqui olha o rosto de alguém.
"""

import re
import unicodedata
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher

from esteira.servicos import WIKIDATA, WIKIPEDIAS, Servicos

IDIOMAS = "pt|pt-br|en|mul"  # "mul": o nome que vale para todos os idiomas, onde está o de muita gente
LOTE = 50  # o máximo que a API aceita por pedido
NOMES_POR_BUSCA = 15
COBERTURA_MINIMA = 0.5  # metade das palavras do contexto precisa aparecer nos fatos da pessoa
SEMELHANCA_DO_NOME = 0.75  # "Chell Lindgren" e "Kjell Lindgren": 0,86
PREFIXO = 5  # "senadora" bate com "senador", "política" com "politician"
HUMANO = "Q5"
# Item que é só um nome, uma página de desambiguação, um artigo ou uma categoria: não é a coisa em si.
NAO_E_COISA = {
    "Q4167410", "Q101352", "Q202444", "Q11879590", "Q12308941", "Q17633526", "Q13442814", "Q4167836", "Q15632617",
}
# profissão, cargo, país, empregador, partido, time, posição, força militar, nascimento, residência, grupo, participou
FATOS_DE_PESSOA = ("P106", "P39", "P27", "P108", "P102", "P54", "P413", "P241", "P19", "P551", "P463", "P1344", "P800")
# é um(a), país, cidade ou estado, sede, dono, fabricante, parte de
FATOS_DE_COISA = ("P31", "P17", "P131", "P159", "P127", "P176", "P361", "P138")
PAISES = {
    "brasi", "brazi", "ameri", "estad", "unite", "state", "eua", "usa", "us", "uk", "eu", "portu", "briti", "ingle",
}
VAZIAS = {
    "para", "pela", "pelo", "como", "mais", "este", "esta", "que", "com", "por", "dos", "das", "uma", "seu", "sua",
    "foi", "former", "from", "with", "the", "and", "for", "antigo", "antiga", "atual", "atuais", "current",
    "nasceu", "born", "ex", "nome", "deu", "lei", "contra", "name", "who", "quem", "pessoa", "person", "conhecido",
    "conhecida", "known",
}


@dataclass(frozen=True)
class Identidade:
    id: str
    nome: str
    descricao: str = ""
    pessoa: bool = False
    foto: str = ""  # a imagem principal no Wikidata (P18), como título do Commons
    categoria: str = ""  # a categoria no Commons (P373), sem o "Category:"
    nomes: tuple[str, ...] = ()  # rótulos e apelidos: servem para conferir títulos e legendas
    morreu: bool = False
    fatos: str = ""  # descrição, cargos, times e datas, para comparar com o contexto
    aviso: str = ""


@dataclass
class Resposta:
    identidade: Identidade | None = None
    motivo: str = ""  # por que ninguém foi confirmado


@dataclass
class _Item:
    id: str
    nomes: list[str]
    descricoes: list[str]
    dados: dict
    fatos: set[str] = field(default_factory=set)  # os ids dos fatos, para pedir os nomes deles
    texto: str = ""


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", sem_acento.lower()))


def termos(texto: str) -> set[str]:
    """As palavras que dizem algo, cortadas para juntar as formas da mesma palavra; sigla e ano ficam inteiros."""
    return {p[:PREFIXO] for p in normalizar(texto).split() if len(p) >= 3 and p not in VAZIAS} | _siglas_escritas(texto)


def _siglas_escritas(texto: str) -> set[str]:
    return {s.lower() for s in re.findall(r"\b[A-Z]{2,5}\b", texto)}


def _sigla_de(nome: str) -> str:
    """ "Partido Socialista Brasileiro" também se chama PSB; "National Aeronautics and Space Administration", NASA."""
    iniciais = "".join(p[0] for p in nome.split() if p[:1].isupper())
    return iniciais.lower() if len(iniciais) >= 2 else ""


def _valores(dados: dict, propriedade: str) -> list:
    afirmacoes = (dados.get("claims") or {}).get(propriedade) or []
    boas = [a for a in afirmacoes if a.get("rank") != "deprecated"]
    boas = [a for a in boas if a.get("rank") == "preferred"] or boas if propriedade in ("P18", "P373") else boas
    return [v for a in boas if (v := ((a.get("mainsnak") or {}).get("datavalue") or {}).get("value")) is not None]


def _ids(dados: dict, propriedade: str) -> list[str]:
    return [v["id"] for v in _valores(dados, propriedade) if isinstance(v, dict) and v.get("id")]


def _anos(dados: dict) -> str:
    return " ".join(
        str(v.get("time", ""))[1:5]
        for p in ("P569", "P570", "P571", "P585")
        for v in _valores(dados, p)
        if isinstance(v, dict)
    )


class Identificador:
    """As perguntas de identidade de um corte. Os títulos de todos os momentos vão juntos, num pedido por idioma."""

    def __init__(self, servicos: Servicos) -> None:
        self._servicos = servicos
        self._titulos: dict[str, list[str]] = {}

    def preparar(self, nomes: list[str]) -> None:
        """Pergunta de uma vez pelos artigos da Wikipédia com estes títulos: resolve a maioria em um pedido."""
        novos = [n for n in dict.fromkeys(nomes) if n and n not in self._titulos][:LOTE]
        if not novos:
            return
        achados: dict[str, list[str]] = {n: [] for n in novos}
        for wikipedia in WIKIPEDIAS:
            consulta = (
                self._perguntar(
                    wikipedia,
                    {
                        "action": "query",
                        "titles": "|".join(novos),
                        "redirects": 1,
                        "prop": "pageprops",
                        "ppprop": "wikibase_item|disambiguation",
                    },
                ).get("query")
                or {}
            )
            trocas = {t["from"]: t["to"] for lista in ("normalized", "redirects") for t in consulta.get(lista) or []}
            paginas = {p.get("title"): p.get("pageprops") or {} for p in consulta.get("pages") or []}
            for nome in novos:
                titulo = nome
                for _ in range(3):  # a normalização e, depois, o redirecionamento
                    titulo = trocas.get(titulo, titulo)
                props = paginas.get(titulo) or {}
                if props.get("wikibase_item") and "disambiguation" not in props:
                    achados[nome].append(props["wikibase_item"])
        self._titulos.update(achados)

    def pessoa(self, nome: str, contexto: str) -> Resposta:
        """Quem é: o nome bate, metade do contexto bate, e ninguém mais com o mesmo nome bate tanto quanto."""
        if not _do_papel(contexto, nome):
            return Resposta(motivo=f"falta dizer quem é {nome} (o cargo, a profissão ou o lugar)")
        self.preparar([nome])
        do_artigo = self._itens(self._titulos[nome], True)
        diferentes = {i.id for i in do_artigo if not _nome_bate(nome, i.nomes)}  # vieram por um redirecionamento
        rapida = self._escolher(do_artigo, nome, contexto, minimo=2, com_o_nome=diferentes)
        if rapida.identidade:  # o artigo com esse título e duas provas no contexto: não precisa procurar xarás
            return _com_aviso(rapida.identidade, nome) if rapida.identidade.id in diferentes else rapida
        resposta = self._escolher(self._itens(self._ids_pelo_nome(nome), True), nome, contexto)
        return (
            resposta
            if resposta.identidade or "mais de uma" in resposta.motivo
            else self._nome_parecido(nome, contexto, resposta)
        )

    def unica_pessoa(self, nome: str) -> Identidade | None:
        """Quem é, sem contexto nenhum: só quando existe uma única pessoa com exatamente este nome e sobrenome."""
        if len(nome.split()) < 2:
            return None
        self.preparar([nome])
        iguais = [i for i in self._itens(self._ids_pelo_nome(nome), True) if _nome_bate(nome, i.nomes, exato=True)]
        return _identidade(iguais[0], True) if len(iguais) == 1 else None

    def coisa(self, nome: str, contexto: str, so_o_titulo: bool = False) -> Resposta:
        """O lugar, a instituição, o objeto ou o acontecimento com exatamente este nome."""
        self.preparar([nome])
        itens = self._itens(self._titulos[nome], False)
        if not itens and not so_o_titulo:
            itens = [i for i in self._itens(self._ids_pelo_nome(nome), False) if _nome_bate(nome, i.nomes, exato=True)]
        if not itens:
            return Resposta(motivo=f"o Wikidata não tem {nome}")
        do_contexto = termos(contexto) - termos(nome)
        melhor = max(itens, key=lambda i: (len(do_contexto & termos(i.texto)), len(i.dados.get("sitelinks") or {})))
        return Resposta(_identidade(melhor, False))

    def _perguntar(self, servico, params: dict, porta: str = "") -> dict:
        return self._servicos.perguntar(servico, {**params, "format": "json", "formatversion": 2}, porta)

    def _ids_pelo_nome(self, nome: str) -> list[str]:
        ids = list(self._titulos.get(nome) or [])
        for idioma in ("pt", "en"):
            achados = self._perguntar(
                WIKIDATA,
                {
                    "action": "wbsearchentities",
                    "search": nome,
                    "language": idioma,
                    "uselang": idioma,
                    "type": "item",
                    "limit": NOMES_POR_BUSCA,
                },
                "nomes",
            )
            ids += [a["id"] for a in achados.get("search") or []]
        return list(dict.fromkeys(ids))[:LOTE]

    def _itens(self, ids: list[str], pessoas: bool) -> list[_Item]:
        if not ids:
            return []
        entidades = self._entidades(ids, "labels|descriptions|aliases|claims|sitelinks")
        itens = []
        for id_, dados in entidades.items():
            tipos = set(_ids(dados, "P31"))
            if (HUMANO in tipos) != pessoas or tipos & NAO_E_COISA:
                continue
            nomes = [r["value"] for r in (dados.get("labels") or {}).values()]
            nomes += [a["value"] for lista in (dados.get("aliases") or {}).values() for a in lista]
            descricoes = [d["value"] for d in (dados.get("descriptions") or {}).values()]
            fatos = {f for p in (FATOS_DE_PESSOA if pessoas else FATOS_DE_COISA) for f in _ids(dados, p)}
            itens.append(_Item(id_, list(dict.fromkeys(nomes)), descricoes, dados, fatos))
        self._por_extenso(itens)
        return itens

    def _entidades(self, ids: list[str], props: str) -> dict[str, dict]:
        juntas: dict[str, dict] = {}
        for i in range(0, len(ids), LOTE):
            juntas.update(
                self._perguntar(
                    WIKIDATA,
                    {
                        "action": "wbgetentities",
                        "ids": "|".join(ids[i : i + LOTE]),
                        "props": props,
                        "languages": IDIOMAS,
                    },
                ).get("entities")
                or {}
            )
        return {i: e for i, e in juntas.items() if "missing" not in e}

    def _por_extenso(self, itens: list[_Item]) -> None:
        """O texto de cada item: descrições, anos e os nomes dos fatos (cargo, partido, time), com as siglas."""
        fatos = sorted({f for i in itens for f in i.fatos})[: LOTE * 4]
        rotulos = {
            f: [r["value"] for r in (e.get("labels") or {}).values()]
            for f, e in self._entidades(fatos, "labels").items()
        }
        for item in itens:
            nomes = [n for f in item.fatos for n in rotulos.get(f, [])]
            siglas = [s.upper() for n in nomes if (s := _sigla_de(n))]
            item.texto = " ".join([*item.descricoes, *nomes, *siglas, _anos(item.dados)])

    def _escolher(
        self, itens: list[_Item], nome: str, contexto: str, minimo: int = 1, com_o_nome: set[str] = frozenset()
    ) -> Resposta:
        """`com_o_nome`: itens que já se sabe que têm este nome, mesmo escrito de outro jeito."""
        xaras = [i for i in itens if i.id in com_o_nome or _nome_bate(nome, i.nomes)]
        if not xaras:
            return Resposta(motivo=f"o Wikidata não tem {nome}")
        papel = _do_papel(contexto, nome)
        notas = sorted(((len(papel & termos(i.texto)), i) for i in xaras), key=lambda n: -n[0])
        nota, melhor = notas[0]
        if nota < minimo or nota / len(papel) < COBERTURA_MINIMA:
            return Resposta(motivo=f'nenhum {nome} do Wikidata combina com "{contexto}"')
        if len(notas) > 1 and (notas[1][0] == nota or nota == 1):
            return Resposta(
                motivo=f'existe mais de uma pessoa chamada {nome}, e "{contexto}" não basta para saber qual é'
            )
        return Resposta(_identidade(melhor, True))

    def _nome_parecido(self, nome: str, contexto: str, primeira: Resposta) -> Resposta:
        """A transcrição erra nome próprio ("Chell" por "Kjell"). Procura o sobrenome com o que a pessoa faz, e só
        aceita um nome quase igual, único, com duas provas no contexto. O nome certo vai no aviso."""
        partes = nome.split()
        if len(partes) < 2:
            return primeira
        papeis = [
            p
            for p in re.findall(r"\w{4,}", contexto)
            if termos(p) and not termos(p) & PAISES and p.lower() not in VAZIAS
        ]
        for papel in papeis[:2]:
            achados = self._perguntar(
                WIKIDATA,
                {
                    "action": "query",
                    "list": "search",
                    "srlimit": NOMES_POR_BUSCA,
                    "srprop": "",
                    "srsearch": f"{partes[-1]} {papel} haswbstatement:P31={HUMANO}",
                },
                "busca",
            )
            ids = [a["title"] for a in (achados.get("query") or {}).get("search") or []]
            parecidos = [i for i in self._itens(ids, True) if _semelhanca(nome, i.nomes) >= SEMELHANCA_DO_NOME]
            resposta = self._escolher(parecidos, nome, contexto, minimo=2, com_o_nome={i.id for i in parecidos})
            if resposta.identidade:
                return _com_aviso(resposta.identidade, nome)
        return primeira


def _com_aviso(certo: Identidade, nome: str) -> Resposta:
    aviso = f'a transcrição diz "{nome}"; pelo contexto é {certo.nome} (confira o nome na legenda do vídeo)'
    return Resposta(replace(certo, aviso=aviso))


def _do_papel(contexto: str, nome: str) -> set[str]:
    """O que o contexto diz da pessoa além do nome e do país: só o país não separa duas pessoas."""
    return termos(contexto) - termos(nome) - PAISES


def _semelhanca(nome: str, nomes: list[str]) -> float:
    return max((SequenceMatcher(None, normalizar(nome), normalizar(n)).ratio() for n in nomes), default=0.0)


def _nome_bate(nome: str, nomes: list[str], exato: bool = False) -> bool:
    """O nome inteiro, ou todas as palavras dele num nome mais longo ("Luiza Trajano" em "Luiza Helena Trajano")."""
    pedido = normalizar(nome)
    if exato:
        return any(pedido == normalizar(n) for n in nomes)
    return bool(pedido) and any(set(pedido.split()) <= set(normalizar(n).split()) for n in nomes)


def _identidade(item: _Item, pessoa: bool) -> Identidade:
    rotulos = item.dados.get("labels") or {}
    nome = next(
        (rotulos[i]["value"] for i in IDIOMAS.split("|") if i in rotulos), item.nomes[0] if item.nomes else item.id
    )
    descricoes = item.dados.get("descriptions") or {}
    descricao = next((descricoes[i]["value"] for i in IDIOMAS.split("|") if i in descricoes), "")
    foto = next((v for v in _valores(item.dados, "P18") if isinstance(v, str)), "")
    categoria = next((v for v in _valores(item.dados, "P373") if isinstance(v, str)), "")
    nomes = list(item.nomes)
    if pessoa and _e_nome_dela(categoria, nomes):
        nomes.append(re.sub(r"\s*\(.*\)", "", categoria))
    return Identidade(item.id, nome, descricao, pessoa, f"File:{foto}" if foto else "", categoria, tuple(nomes),
                      bool(_valores(item.dados, "P570")), item.texto)


def _e_nome_dela(categoria: str, nomes: list[str]) -> bool:
    """A categoria da pessoa costuma ser o nome que os títulos das fotos usam ("João Henrique Campos" por João Campos).

    Só vale se nome e sobrenome são os de um nome dela: "Fotos de Fulano" não vira nome."""
    da_categoria = normalizar(re.sub(r"\(.*\)", "", categoria)).split()
    pontas = {(n[0], n[-1]) for nome in nomes if len(n := normalizar(nome).split()) >= 2}
    return len(da_categoria) >= 2 and (da_categoria[0], da_categoria[-1]) in pontas


# Cargo antes do nome: "Senadora Fulana de Tal" fala de uma pessoa, "Ministério da Justiça" não.
CARGOS = {
    "presidente", "presidenta", "vice", "ministro", "ministra", "senador", "senadora", "deputado", "deputada",
    "governador", "governadora", "prefeito", "prefeita", "vereador", "vereadora", "secretario", "secretaria",
    "juiz", "juiza", "general", "dom", "dona", "doutor", "doutora", "dr", "dra", "mr", "mrs", "ms", "sir",
    "president", "minister", "senator", "representative", "secretary", "governor", "mayor", "judge", "justice",
    "administrator", "director", "astronaut", "astronauts", "cosmonaut", "cosmonauts", "commander", "pilot",
    "captain", "colonel", "professor", "engineer", "specialist", "jogador", "jogadora", "tecnico", "coach",
    "chairman", "chief", "candidate", "engineers", "commanders", "presidents", "senators", "ministers", "ministros",
    "ministras", "senadores", "deputados", "governadores", "prefeitos", "specialists", "doctor", "doctors",
}
# Palavras que fazem de uma sequência de maiúsculas o nome de um lugar, órgão, evento ou assunto, e não de alguém.
NAO_E_NOME = set(
    """
    senado camara congresso tribunal supremo superior federal municipal estadual ministerio plenario palacio
    presidencia republica comissao governo estado agencia nacional brasil brasilia brazil brazilian brasileira
    brasileiro partido universidade instituto praca rio sao santa santo sul norte porto alegre asa copa mundo world
    cup league liga fc club clube olympic olympics olimpicos olimpicas jogos games selecao futebol football soccer
    pride estadio stadium arena circuit autodromo nasa space station center centre laboratory expedition crew soyuz
    flight mission operations launch landing facility field complex training rehearsal emergency scenarios
    international internacional institute institutes university house white united states american america russian
    department army navy naval air force fort conference summit web week foundation museum museu grand prix gp
    championship championships campeonato cerimonia ceremony solenidade posse reuniao encontro sessao seminario
    entrevista entrevistas diversas visita visitas avenida rua new york south north san los angeles washington
    european union europeia uniao wikimedia commons january february march april june july august september october
    november december janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro
    public domain ordem merito medalha premio award prize official portrait photo foto health medicine ministry
    conselho council banco bank climate change environment meio ambiente senate acao penal lei plano programa
    projeto proposta dia lancamento direitos justica economia educacao saude cultura agricultura orcamentaria junta
    setor esplanada ministerios school academy hall office agency exploration research collections keywords fever
    act event media speech anniversary science glovebox national aeronautics cataratas images magazine centro the
""".split()
)
LIGACOES = {"de", "da", "do", "dos", "das", "e", "van", "von", "di", "del"}
MAIUSCULA = r"[A-ZÀ-Ý](?:[a-zà-ÿ'’]+|\.)"
SEQUENCIA_DE_NOME = re.compile(rf"\b{MAIUSCULA}(?:\s+(?:(?:d[aeo]s?|e|van|von|di|del)\s+)?{MAIUSCULA})+")
CREDITO = re.compile(
    r"\b(?:foto(?:s|grafia|graf[oa])?|photo(?:s|graph|grapher)?|cr[eé]ditos?|credits?|click)\s*(?:by\b|de\b|:).*",
    re.IGNORECASE | re.DOTALL,
)


def outras_pessoas(quem: Identidade, *textos: str) -> list[str]:
    """Nomes que parecem de outra gente: a foto pode mostrar essa pessoa, e não `quem`. Na dúvida, conta como gente.

    Um parente divide o sobrenome: só é a própria pessoa quem tem nome e sobrenome dela, ou nada além do nome dela."""
    nomes = [n for nome in (*quem.nomes, quem.nome) if (n := normalizar(nome).split())]
    meus, pontas = {p for n in nomes for p in n}, {(n[0], n[-1]) for n in nomes if len(n) >= 2}
    achados = []
    for texto in textos:
        texto = CREDITO.sub("", texto)
        for sequencia in SEQUENCIA_DE_NOME.findall(texto):
            for palavras, tinha_cargo in _pedacos(normalizar(sequencia).split()):
                cheias = [p for p in palavras if p not in LIGACOES]
                # "Ministro Fulano" é alguém; "Ministra da Cultura" é o cargo; "Ministra da Cultura Fulana" é alguém.
                if tinha_cargo:
                    parece_nome = len(cheias) >= (3 if palavras[0] in LIGACOES else 1)
                else:
                    parece_nome = len(cheias) >= 2
                if parece_nome and not set(cheias) <= meus and (cheias[0], cheias[-1]) not in pontas:
                    achados.append(" ".join(palavras))
        achados += _junto_de(quem, texto)
    return achados


def _pedacos(palavras: list[str]) -> list[tuple[list[str], bool]]:
    """Corta a sequência nos cargos e nas palavras de lugar, órgão e evento.

    De "Flight Engineers Fulano de Tal" fica "fulano de tal"."""
    pedacos, atual, tinha_cargo = [], [], False
    for palavra in [*palavras, ""]:
        if palavra and palavra not in CARGOS and palavra not in NAO_E_NOME:
            atual.append(palavra)
            continue
        if any(p not in LIGACOES for p in atual):
            pedacos.append((atual, tinha_cargo))
        atual, tinha_cargo = [], palavra in CARGOS
    return pedacos


def _junto_de(quem: Identidade, texto: str) -> list[str]:
    """ "Roosevelt conversando com Fulano", "Fulano e Beltrano": a companhia aparece mesmo com um nome só."""
    achados = []
    for nome in {n for n in (*quem.nomes, quem.nome) if len(n.split()) >= 2}:
        escrito = re.escape(nome)
        achados += re.findall(rf"\b(?:com|with|and|e|&|ao lado de|next to|alongside)\s+{escrito}\b", texto)
        achados += re.findall(
            rf"\b{escrito}\s*(?:,|com|with|and|e|&|ao lado de|next to|alongside)\s+"
            r"[A-ZÀ-Ý][a-zà-ÿ]+(?=\s+[A-ZÀ-Ý]|\s+(?:and|e)\b|\.|$)",
            texto,
        )
    return achados


def citada(identidade: Identidade, *textos: str) -> bool:
    """Um destes textos (título, descrição) traz o nome da pessoa, com nome e sobrenome juntos?

    O apelido de uma palavra só ("Ronaldo") não prova nada: existem outros."""
    junto = f" {normalizar(' | '.join(textos))} "
    for nome in {normalizar(n) for n in identidade.nomes}:
        palavras = nome.split()
        curto = f"{palavras[0]} {palavras[-1]}" if palavras else ""
        if len(palavras) >= 2 and (f" {nome} " in junto or f" {curto} " in junto):
            return True
    return False
