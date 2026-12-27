"""Nome próprio que a transcrição escreveu errado: sai certo na legenda, e nenhuma outra palavra muda.

O agente só aponta o par: o que está na legenda e a grafia certa. Quem decide é este módulo. Mudar a fala é proibido,
então o par só vale quando tudo isto é verdade:

- cada palavra ouvida é nome próprio na transcrição do episódio (nunca aparece em minúscula), e não é número nem negação;
- a grafia certa soa parecida e não tem mais palavras do que foi dito;
- uma segunda fonte confirma a grafia: o glossário, o título ou a descrição do vídeo, ou o título de um artigo da Wikipédia;
- o nome ouvido não é, ele mesmo, o de outra pessoa.

Na dúvida, ou sem internet, a legenda fica como está e o nome vai para a lista de conferir.
"""

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path
from urllib.parse import quote

from esteira import caminhos, idiomas
from esteira.citacoes import fichas
from esteira.legenda import MAX_CARACTERES, _chave, _disposicao, escrever_srt
from esteira.modelos import Cue, Palavra
from esteira.receita import Receita, gravar_receita

ARQUIVO = "nomes.json"
EDICOES = "edicoes.md"
TITULO_NAS_EDICOES = "## Nomes corrigidos na legenda"
PALAVRA_PARECIDA = 0.6  # "Chell" e "Kjell" ficam em 0,6; "João" e "José", em 0,5
NOME_PARECIDO = 0.75  # o nome inteiro, com o que já estava certo
MAXIMO_DE_PALAVRAS = 5
PRONOME_I = frozenset({"i", "im", "ill", "ive", "id"})  # em inglês, sempre maiúsculo e nunca parte de um nome
_PARTES = re.compile(r"^(\W*)(.*?)((?:['’]s)?\W*)$", re.S | re.I)
_SO_NOME = re.compile(r"[^\W\d_]+(?:[ .'’-]+[^\W\d_]+)*\.?")

Consulta = Callable[[str, dict], dict]  # (idioma da Wikipédia, parâmetros) -> resposta


@dataclass(frozen=True)
class Par:
    ouvido: str  # como está na legenda
    certo: str  # a grafia certa desse pedaço
    completo: str  # o nome inteiro: é ele que a segunda fonte confirma


@dataclass(frozen=True)
class Decisao:
    par: Par
    fonte: str = ""  # quem confirmou
    link: str = ""
    motivo: str = ""  # por que a legenda não muda; vazio: muda

    @property
    def vale(self) -> bool:
        return not self.motivo

    @property
    def texto(self) -> str:
        if self.vale:
            return f"nome corrigido na legenda: “{self.par.ouvido}” virou “{self.par.certo}” ({self.fonte})"
        return f"nome para conferir na legenda: {self.suspeita}"

    @property
    def suspeita(self) -> str:
        """No formato do nomes-suspeitos.json."""
        return f"{self.par.ouvido}: conferir '{self.par.certo}' ({self.motivo})"


# --- palavras ---------------------------------------------------------------------------------------------------

ENDERECO = re.compile(r"[#@]\w|://|\bwww\.|\w\.[a-z]{2,}")


def _partes(palavra: str) -> tuple[str, str, str]:
    """(o que vem antes, o nome, o que vem depois): "“Johnny's" vira ("“", "Johnny", "'s")."""
    return _PARTES.fullmatch(palavra).groups()


def _nome(palavra: str) -> str:
    return "".join(fichas(_partes(palavra)[1]))


def _nomes(texto: str) -> list[str]:
    return [n for n in map(_nome, texto.split()) if n]


def _achar(textos: list[str], procurado: list[str]) -> list[int]:
    """Onde as palavras do nome aparecem seguidas, sem pontuação no meio."""
    n = len(procurado)
    chaves = [_nome(t) for t in textos]
    lugares = []
    for i in range(len(textos) - n + 1) if n else ():
        if chaves[i:i + n] != procurado:
            continue
        partes = [_partes(t) for t in textos[i:i + n]]
        soltas = any(depois and not (depois == "." and len(nome) == 1) for _, nome, depois in partes[:-1])
        if not soltas and not any(antes for antes, _, _ in partes[1:]):
            lugares.append(i)
    return lugares


def _parecido(a: str, b: str) -> float:
    return max(SequenceMatcher(None, x, y, autojunk=False).ratio() for x, y in ((a, b), (b, a)))


def _alinhar(ouvidas: list[str], certas: list[str]) -> list[int] | None:
    """Quantas palavras ouvidas viram cada palavra certa ("Kay Jell Lindgren", "Kjell Lindgren": [2, 1]).

    None: não soa parecido, ou sobraria uma palavra dita ("Doutor Lindgren" não pode virar "Lindgren")."""
    melhor, tamanhos = 0.0, None
    for cortes in combinations(range(1, len(ouvidas)), len(certas) - 1):
        pontas = (0, *cortes, len(ouvidas))
        grupos = [ouvidas[a:b] for a, b in zip(pontas, pontas[1:])]
        if any(len(g) > 1 and certa in ("".join(g[:-1]), "".join(g[1:]), *g) for g, certa in zip(grupos, certas)):
            continue
        nota = min(_parecido("".join(g), certa) for g, certa in zip(grupos, certas))
        if nota > melhor:
            melhor, tamanhos = nota, [len(g) for g in grupos]
    return tamanhos if melhor >= PALAVRA_PARECIDA else None


# --- o que a transcrição diz ------------------------------------------------------------------------------------


def _comeca_frase(palavras: list[Palavra], i: int) -> bool:
    return i == 0 or palavras[i - 1].texto.rstrip("\"”’')").endswith((".", "?", "!", "…", ":"))


def _nao_e_nome(ouvidas: list[str], palavras: list[Palavra]) -> str:
    """O motivo, quando alguma das palavras ouvidas não é nome próprio."""
    no_meio = False
    for nome in ouvidas:
        ditas = [(i, _partes(p.texto)[1]) for i, p in enumerate(palavras) if _nome(p.texto) == nome]
        if not ditas or not all(dita[:1].isupper() for _, dita in ditas):
            return f"“{nome}” não é nome próprio na transcrição"
        no_meio = no_meio or any(not _comeca_frase(palavras, i) for i, _ in ditas)
    return "" if no_meio else "só aparece em começo de frase, onde toda palavra tem maiúscula"


def _outra_pessoa(ouvidas: list[str], antes: list[str], depois: list[str], palavras: list[Palavra]) -> bool:
    """O mesmo nome aparece no episódio com outro sobrenome?"""
    textos = [p.texto for p in palavras]

    def nome_ao_lado(i: int) -> str:
        nome = _partes(textos[i])[1]
        return _nome(textos[i]) if nome[:1].isupper() and _nome(nome) not in PRONOME_I else ""

    for i in _achar(textos, ouvidas):
        fim = i + len(ouvidas)
        if depois and fim < len(textos) and not _partes(textos[fim - 1])[2] and nome_ao_lado(fim) not in ("", depois[0]):
            return True
        if antes and i and not _comeca_frase(palavras, i) and not _comeca_frase(palavras, i - 1) \
                and not _partes(textos[i - 1])[2] and nome_ao_lado(i - 1) not in ("", antes[-1]):
            return True
    return False


def _sozinho(par: Par) -> tuple[list[str], list[str]]:
    """O que o nome completo tem antes e depois do pedaço corrigido."""
    certas, completo = _nomes(par.certo), _nomes(par.completo)
    i = next((i for i in range(len(completo) - len(certas) + 1) if completo[i:i + len(certas)] == certas), None)
    return ([], []) if i is None else (completo[:i], completo[i + len(certas):])


def _recusa(par: Par, palavras: list[Palavra], idioma: str) -> str:
    """O motivo para não trocar que não depende de outra fonte; vazio: pode seguir."""
    ouvidas, certas = _nomes(par.ouvido), _nomes(par.certo)
    if not all(_SO_NOME.fullmatch(t) for t in (par.ouvido, par.certo, par.completo)) or len(ouvidas) > MAXIMO_DE_PALAVRAS:
        return "não é só um nome"
    exatas = {f for i in {idioma, "en"} for p in (*idiomas.NUMEROS.get(i, ()), *idiomas.negacoes(i)) for f in fichas(p)}
    if exatas & {*ouvidas, *certas}:
        return "número e negação nunca mudam"
    if len(certas) > len(ouvidas):
        return "o certo tem mais palavras do que foi dito"
    if motivo := _nao_e_nome(ouvidas, palavras):
        return motivo
    if any(not _partes(t)[1][:1].isupper() for t in par.certo.split() if _nome(t) not in ouvidas):
        return "o certo não está escrito como nome próprio"
    antes, depois = _sozinho(par)
    inteiro = _parecido("".join([*antes, *ouvidas, *depois]), "".join([*antes, *certas, *depois]))
    if _alinhar(ouvidas, certas) is None or inteiro < NOME_PARECIDO:
        return "não soa parecido com o que foi dito"
    if antes or depois:
        textos = [p.texto for p in palavras]
        if not _achar(textos, [*antes, *ouvidas, *depois]) and not _achar(textos, _nomes(par.completo)):
            return f"“{par.ouvido}” sozinho não diz quem é: o episódio não fala “{par.completo}”"
        if _outra_pessoa(ouvidas, antes, depois, palavras):
            return f"há mais de um “{par.ouvido}” no episódio"
    return ""


# --- a segunda fonte --------------------------------------------------------------------------------------------


def _palavras_exatas(texto: str) -> list[str]:
    """Aqui o acento conta: é a grafia que está em jogo."""
    return re.findall(r"[^\W_]+", texto.casefold())


def _escreve(texto: str, nome: str) -> bool:
    dentro, procurado = _palavras_exatas(texto), _palavras_exatas(nome)
    return any(dentro[i:i + len(procurado)] == procurado for i in range(len(dentro) - len(procurado) + 1))


def _na_wikipedia(certo: str, ouvido: str, idioma: str, consultar: Consulta) -> tuple[str, str]:
    """(título do artigo, motivo da recusa). Os dois vazios: esta Wikipédia não conhece o nome."""
    resposta = consultar(idioma, {
        "action": "query", "titles": f"{certo}|{ouvido}", "redirects": 1, "prop": "pageprops", "ppprop": "disambiguation"})
    consulta = resposta.get("query") or {}
    leva = {d["from"]: d["to"] for chave in ("normalized", "redirects") for d in consulta.get(chave) or []}
    paginas = {p["title"]: p for p in consulta.get("pages") or [] if not p.get("missing") and not p.get("invalid")}

    def artigo(nome: str) -> str:
        for _ in range(3):  # normalizado, redirecionado
            nome = leva.get(nome, nome)
        return nome if nome in paginas else ""

    titulo, do_ouvido = artigo(certo), artigo(ouvido)
    # "Johnny Kim" leva a "Jonny Kim": o desvio existe porque a grafia dele é a errada.
    if not titulo or "pageprops" in paginas[titulo] or not set(_palavras_exatas(certo)) <= set(_palavras_exatas(titulo)):
        return "", ""
    if do_ouvido and do_ouvido != titulo:
        return "", "os dois nomes existem na Wikipédia: pode ser outra pessoa"
    return titulo, ""


def _confirmar(par: Par, fontes: Iterable[tuple[str, str]], idioma: str, consultar: Consulta) -> Decisao:
    """`fontes`: (como chamar, texto) do que o canal já tem: glossário, título e descrição do vídeo."""
    antes, depois = _sozinho(par)
    completo = par.completo.split()
    ouvido = " ".join([*completo[:len(antes)], par.ouvido, *(completo[-len(depois):] if depois else ())])
    fontes = list(fontes)
    como_esta = next((rotulo for rotulo, texto in fontes if _escreve(texto, ouvido)), "")
    if como_esta:
        return Decisao(par, motivo=f"{como_esta} escreve como está na legenda")
    rotulo = next((rotulo for rotulo, texto in fontes if _escreve(texto, par.completo)), "")
    if rotulo:
        return Decisao(par, f"confere com {rotulo}")
    try:
        for lingua in dict.fromkeys((idioma if re.fullmatch(r"[a-z]{2,3}", idioma) else "en", "en")):
            titulo, motivo = _na_wikipedia(par.completo, ouvido, lingua, consultar)
            if motivo:
                return Decisao(par, motivo=motivo)
            if titulo:
                link = f"https://{lingua}.wikipedia.org/wiki/{quote(titulo.replace(' ', '_'))}"
                return Decisao(par, f"confirmado na Wikipédia: {titulo}", link)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return Decisao(par, motivo="não consegui consultar a Wikipédia para confirmar")
    return Decisao(par, motivo="nem o glossário, nem o título do vídeo, nem a Wikipédia confirmam a grafia")


# --- trocar -----------------------------------------------------------------------------------------------------


def _trocar(textos: list[str], par: Par) -> dict[int, tuple[int, str]] | None:
    """{posição: (quantas palavras saem dali, a que entra)}."""
    ouvidas = _nomes(par.ouvido)
    certas = [t if len(t) == 2 else _partes(t)[1] for t in par.certo.split()]  # "N." fica com o ponto
    tamanhos = _alinhar(ouvidas, _nomes(par.certo)) if ouvidas and len(certas) == len(_nomes(par.certo)) else None
    if tamanhos is None:
        return None
    trocas: dict[int, tuple[int, str]] = {}
    for lugar in _achar(textos, ouvidas):
        for tamanho, certa in zip(tamanhos, certas):
            primeira, ultima = _partes(textos[lugar]), _partes(textos[lugar + tamanho - 1])
            trocas[lugar] = (tamanho, primeira[0] + certa + ultima[2])
            lugar += tamanho
    return trocas


def trocar_no_texto(texto: str, pares: Iterable[Par]) -> str:
    """O nome certo no texto corrido. Hashtag, @ e endereço ficam: "#Wikipédia" é outra página, e o link deixa de abrir."""
    for par in pares:
        pedacos = re.split(r"(\s+)", texto)  # palavra, espaço, palavra...
        trocas = _trocar(["" if ENDERECO.search(p) else p for p in pedacos[::2]], par) or {}
        for lugar in sorted(trocas, reverse=True):
            tamanho, nova = trocas[lugar]
            pedacos[2 * lugar:2 * (lugar + tamanho) - 1] = [nova]
        texto = "".join(pedacos)
    return texto


def _tela_nova(cue: Cue, trocas: dict[int, tuple[int, str]]) -> Cue | None:
    """A tela com as palavras trocadas e os mesmos tempos. None: o nome certo não cabe nela."""
    velhas = [(palavra, k) for k, linha in enumerate(cue.linhas) for palavra in linha.split(" ")]
    com_tempo = cue.palavras is not None and len(cue.palavras) == len(velhas)
    novas, tempos, i = [], [], 0
    while i < len(velhas):
        tamanho, texto = trocas.get(i, (1, velhas[i][0]))
        novas.append((texto, velhas[i][1]))
        if com_tempo:
            tempos.append([cue.palavras[i][0], cue.palavras[i + tamanho - 1][1]])
        i += tamanho
    linhas = [" ".join(t for t, k in novas if k == linha) for linha in range(len(cue.linhas))]
    if any(len(linha) > max(MAX_CARACTERES, len(velha)) for linha, velha in zip(linhas, cue.linhas)):
        linhas = _disposicao([t for t, _ in novas])
        if linhas is None:
            return None
    destaque = cue.destaque
    if destaque and _chave(destaque) not in {_chave(t) for t, _ in novas}:
        destaque = next((_partes(t)[1] for i, (_, t) in sorted(trocas.items()) if _chave(velhas[i][0]) == _chave(destaque)), None)
    return replace(cue, linhas=[linha for linha in linhas if linha], destaque=destaque, palavras=tempos if com_tempo else cue.palavras)


def trocar_na_legenda(cues: list[Cue], par: Par) -> tuple[list[Cue], list[float]] | None:
    """(a legenda com o nome certo, os segundos em que ele aparece). None: não dá para trocar sem mexer no resto."""
    textos = [palavra for cue in cues for linha in cue.linhas for palavra in linha.split(" ")]
    tela_de = [t for t, cue in enumerate(cues) for linha in cue.linhas for _ in linha.split(" ")]
    trocas = _trocar(textos, par)
    if trocas is None:
        return None
    por_tela: dict[int, dict[int, tuple[int, str]]] = {}
    for i, (tamanho, nova) in trocas.items():
        tela = tela_de[i]
        if tela_de[i + tamanho - 1] != tela:
            return None  # duas palavras viram uma, e cada uma está numa tela
        if tamanho > 1 or textos[i] != nova:
            por_tela.setdefault(tela, {})[i - tela_de.index(tela)] = (tamanho, nova)
    novas, tempos = list(cues), []
    for tela, mudancas in sorted(por_tela.items()):
        nova = _tela_nova(cues[tela], mudancas)
        if nova is None:
            return None
        novas[tela] = nova
        tempos.append(round(cues[tela].inicio, 2))
    return novas, tempos


# --- do pedido do agente à legenda ------------------------------------------------------------------------------


def ler_pares(dados: dict) -> list[Par]:
    """Os pares da resposta do agente: [{"ouvido": "Chell", "certo": "Kjell", "completo": "Kjell Lindgren"}]."""
    pares = []
    for item in dados.get("nomes") or []:
        campos = {c: " ".join(str(item.get(c) or "").split()) for c in ("ouvido", "certo", "completo")}
        if not campos["ouvido"] or not campos["certo"] or campos["ouvido"] == campos["certo"]:
            continue
        if not _escreve(campos["completo"], campos["certo"]):
            campos["completo"] = campos["certo"]
        pares.append(Par(**campos))
    return list(dict.fromkeys(pares))


def problemas_de_formato(dados: dict) -> list[str]:
    lista = dados.get("nomes")
    if lista is None or isinstance(lista, list) and all(isinstance(i, dict) for i in lista):
        return []
    return ['nomes precisa ser uma lista de {"ouvido": "...", "certo": "...", "completo": "..."}']


def _soltos(par: Par, textos: list[str]) -> list[Par]:
    """Confirmado "Kjell Lindgren", o "Chell" que aparece sozinho também precisa mudar."""
    ouvidas, certas = par.ouvido.split(), par.certo.split()
    if len(ouvidas) < 2 or len(ouvidas) != len(certas):
        return []
    juntas = {i + k for i in _achar(textos, _nomes(par.ouvido)) for k in range(len(ouvidas))}
    return [Par(o, c, par.completo) for o, c in zip(ouvidas, certas)
            if o != c and any(i not in juntas for i in _achar(textos, _nomes(o)))]


class Conferente:
    """Decide os pares de um corte. Guarda o que já decidiu: a resposta do agente pode ser conferida duas vezes."""

    def __init__(self, legenda: list[Cue], palavras: list[Palavra], fontes: Iterable[tuple[str, str]], idioma: str,
                 consultar: Consulta, parado: str = "") -> None:
        """`parado`: o motivo para só avisar neste corte (chave desligada, legenda que a pessoa já mudou)."""
        self._legenda, self._palavras, self._fontes = legenda, palavras, list(fontes)
        self._idioma, self._consultar, self._parado = idioma, consultar, parado
        self._textos = [p for cue in legenda for linha in cue.linhas for p in linha.split(" ")]
        self._decididos: dict[Par, Decisao] = {}

    def _decidir(self, par: Par) -> Decisao:
        if par not in self._decididos:
            motivo = self._parado or _recusa(par, self._palavras, self._idioma)
            if not motivo and trocar_na_legenda(self._legenda, par) is None:
                motivo = "não cabe na tela sem mexer no resto da legenda"
            self._decididos[par] = Decisao(par, motivo=motivo) if motivo else _confirmar(
                par, self._fontes, self._idioma, self._consultar)
        return self._decididos[par]

    def decidir(self, dados: dict) -> list[Decisao]:
        """Uma decisão por par que está mesmo neste corte."""
        if problemas_de_formato(dados):
            return []
        pares = [p for p in ler_pares(dados) if _achar(self._textos, _nomes(p.ouvido))]
        decisoes = [self._decidir(p) for p in pares]
        pedidos = {tuple(_nomes(p.ouvido)) for p in pares}
        soltos = [s for d in decisoes if d.vale for s in _soltos(d.par, self._textos) if tuple(_nomes(s.ouvido)) not in pedidos]
        return decisoes + [self._decidir(s) for s in dict.fromkeys(soltos)]

    def trocas(self, dados: dict) -> list[Par]:
        return em_ordem(self.decidir(dados))


def em_ordem(decisoes: list[Decisao]) -> list[Par]:
    """Os pares que valem, do nome mais comprido para o mais curto."""
    return sorted((d.par for d in decisoes if d.vale), key=lambda p: -len(p.ouvido.split()))


def _gravadas(trabalho: Path) -> list[dict]:
    try:
        trocas = json.loads((Path(trabalho) / ARQUIVO).read_text("utf-8"))["trocas"]
        return [t for t in trocas if t["ouvido"] and t["certo"] and t["tempos"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def ja_trocados(trabalho: Path) -> list[Par]:
    """O que uma rodada anterior já corrigiu neste corte: os textos escritos depois usam a mesma grafia."""
    return [Par(t["ouvido"], t["certo"], t.get("completo") or t["certo"]) for t in _gravadas(trabalho)]


def reaplicar(trabalho: Path, cues: list[Cue]) -> list[Cue]:
    """Os nomes já confirmados neste corte, em telas geradas de novo da transcrição (que continua com o erro)."""
    return _de_novo(trabalho, cues)[0]


def _de_novo(trabalho: Path, cues: list[Cue]) -> tuple[list[Cue], list[dict]]:
    trocas = []
    for t in sorted(_gravadas(trabalho), key=lambda t: -len(t["ouvido"].split())):
        feito = trocar_na_legenda(cues, Par(t["ouvido"], t["certo"], t.get("completo") or t["certo"]))
        if feito is not None and feito[1]:
            cues = feito[0]
            trocas.append({**t, "tempos": feito[1]})
    return cues, trocas


def reaplicar_no_corte(trabalho: Path, receita: Receita) -> None:
    """O mesmo, num corte preparado de novo. O nomes.json não muda: uma frase devolvida traz o nome de volta."""
    receita.legenda, trocas = _de_novo(trabalho, receita.legenda)
    _anotar_nas_edicoes(Path(trabalho) / EDICOES, trocas)


def corrigir(trabalho: Path, receita: Receita, decisoes: list[Decisao], base: Path) -> list[Par]:
    """Troca na receita e no legenda.srt, e deixa escrito o que mudou, onde e por quê (nomes.json e edicoes.md)."""
    if not decisoes:
        return []
    tempos: dict[Par, list[float]] = {}
    for par in em_ordem(decisoes):
        feito = trocar_na_legenda(receita.legenda, par)
        if feito is not None and feito[1]:
            receita.legenda, tempos[par] = feito
    trabalho = Path(trabalho)
    if tempos:
        caminhos.garantir_escrita(trabalho / "legenda.srt", base_extra=base)
        gravar_receita(trabalho, receita)
        escrever_srt(receita.legenda, trabalho / "legenda.srt")
    novas = [{"ouvido": d.par.ouvido, "certo": d.par.certo, "completo": d.par.completo, "tempos": tempos[d.par],
              "fonte": d.fonte, "link": d.link} for d in decisoes if d.par in tempos]
    recusadas = [{"ouvido": d.par.ouvido, "certo": d.par.certo, "motivo": d.motivo} for d in decisoes if not d.vale]
    dados = {"versao": 1, "trocas": [*_gravadas(trabalho), *novas], "recusadas": recusadas}
    caminhos.gravar_atomico(caminhos.garantir_escrita(trabalho / ARQUIVO, base_extra=base),
                            json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    _anotar_nas_edicoes(trabalho / EDICOES, dados["trocas"])
    return list(tempos)


def _anotar_nas_edicoes(arquivo: Path, trocas: list[dict]) -> None:
    if not trocas or not arquivo.is_file():
        return
    antes = arquivo.read_text("utf-8").split(TITULO_NAS_EDICOES)[0].rstrip()
    linhas = [f"- “{t['ouvido']}” virou “{t['certo']}”: {t['fonte']}{' ' + t['link'] if t['link'] else ''}. "
              f"Em {', '.join(f'{s:.1f} s' for s in t['tempos'])}." for t in trocas]
    texto = f"{antes}\n\n{TITULO_NAS_EDICOES}\n\nSó a grafia do nome mudou; a fala é a mesma.\n\n" + "\n".join(linhas) + "\n"
    arquivo.write_text(texto, "utf-8")
