"""A pergunta sobre os pontos em que as escutas não combinam, e o que vale da resposta.

O agente lê a fala inteira, compara as versões e diz o que a pessoa falou. Aqui se confere que ele corrigiu o que foi
mal ouvido, e não melhorou o que foi dito: a troca vale se alguma escuta ouviu aquilo ou se soa parecido. Negação e
número só mudam quando alguma escuta ouviu a mudança.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from esteira import correcoes
from esteira.correcoes import Correcao
from esteira.frases import ocorrencias
from esteira.modelos import Corte, Palavra
from esteira.pronuncia import parecido
from esteira.segunda_escuta import Lugar, Versao, mesma_fala, muda_o_sentido, nega_por_prefixo

CHAVE = "escuta"
SOA_PARECIDO = 0.6  # "like" e "lack", "titulle" e "titubee" passam; "siempre" e "también" ficam em 0,33
SOA_QUASE_IGUAL = 0.8
VERSOES = 4  # as mais ouvidas; mais do que isto só confunde
LETRAS_DAS_VERSOES = "abcdefgh"
CONTEXTO = 40  # palavras antes e depois do corte

TAREFA = """Para o corte {numero} ("{titulo}"), diga o que a pessoa falou em cada ponto marcado com [1], [2]...

A transcrição ouviu este trecho uma vez, e a esteira ouviu de novo de outros jeitos ({escutas}). Os pontos marcados são
os lugares em que as escutas não combinam, ou em que a transcrição quase não teve certeza. O que você escolher vira a
legenda.

- Leia a fala inteira primeiro, com o que vem antes e depois. Vale a versão que a pessoa pode mesmo ter dito ali.
- Responda com a letra. "a" é o que está escrito hoje. Quantas escutas ouviram cada versão ajuda, mas não decide: o
  mesmo erro pode se repetir em todas.
- Se nenhuma versão faz sentido, escreva em "texto" o que a pessoa disse: só o que entra no lugar do que está entre
  colchetes, e que soe parecido com o que foi ouvido.
- Corrija só o que foi mal ouvido. Repetição, gíria, concordância errada e frase largada no meio são da pessoa e ficam.
- Palavra que não existe, ou que não cabe na frase, fora dos pontos marcados: ponha em "outras", com "ouvido" copiado da
  fala e "certo" com o que ela disse. Ponha também o que ficou sem ponto marcado porque todas as escutas erraram igual.
- Ponto com "muda o sentido" tem negação ou número. Escolha com cuidado redobrado.
- Se não dá para saber, fique com "a" e explique em "duvidas": a pessoa ouve e decide. Nunca invente.
- A grafia de nome de pessoa, lugar ou empresa é assunto de outra pergunta: aqui, escolha entre as versões ouvidas."""
RESPOSTA = """{"pontos": {"1": "b", "2": "a", "3": {"texto": "as palavras que entram no lugar"}},
 "outras": [{"ouvido": "três ou mais palavras da fala, com a errada", "certo": "as mesmas palavras, com a certa"}],
 "duvidas": ["2: pode ser 'sessão' ou 'seção'"]}
"pontos" leva todos os números. Sem nada para pôr, "outras" e "duvidas" são listas vazias."""


@dataclass(frozen=True)
class Trecho:
    """O que se sabe da fala de um corte: as palavras da transcrição (com folga), as do corte e os pontos em dúvida."""

    corte: Corte
    palavras: list[Palavra]
    lugares: list[Lugar]
    escutas: int
    idioma: str

    def do_corte(self) -> tuple[int, int]:
        dentro = [i for i, p in enumerate(self.palavras) if p.fim > self.corte.inicio and p.inicio < self.corte.fim]
        return (dentro[0], dentro[-1] + 1) if dentro else (0, 0)


@dataclass
class Decisoes:
    correcoes: list[Correcao] = field(default_factory=list)
    duvidas: list[str] = field(default_factory=list)


# --- a pergunta -------------------------------------------------------------------------------------------------


def _texto(palavras: Iterable[Palavra]) -> str:
    return " ".join(p.texto for p in palavras)


def _relogio(segundos: float) -> str:
    return f"{int(max(0, segundos)) // 60}:{int(max(0, segundos)) % 60:02d}"


def _marcada(t: Trecho) -> str:
    """A fala do corte, com cada ponto no lugar dele: "se [1: les cuesta] más"."""
    de, ate = t.do_corte()
    partes, i = [], de
    for numero, lugar in enumerate(t.lugares, 1):
        partes += [p.texto for p in t.palavras[i:lugar.de]]
        partes.append(f"[{numero}: {lugar.escrito or 'nada escrito aqui'}]")
        i = lugar.ate
    return " ".join([*partes, *(p.texto for p in t.palavras[i:ate])])


def _versoes(lugar: Lugar) -> list[Versao]:
    """"a" é sempre o que está escrito. Sem outra versão, quem responde escreve o texto."""
    return [Versao(lugar.escrito, lugar.iguais), *lugar.versoes[:VERSOES]]


def _ponto(numero: int, lugar: Lugar, t: Trecho) -> str:
    onde = t.palavras[min(lugar.de, len(t.palavras) - 1)].inicio - t.corte.inicio
    cabeca = f"[{numero}] em {_relogio(onde)}" + (" (muda o sentido)" if lugar.muda_sentido else "")
    if not lugar.versoes:
        como = "ouviram “{0}” sem firmeza, e pode ser outra palavra de som parecido" if lugar.negacao_incerta else (
            "ouviram o mesmo, mas a transcrição quase não teve certeza de “{0}”")
        return f"{cabeca}: as escutas {como.format(lugar.escrito)}\n  a) {lugar.escrito}"
    linhas = [f"  {letra}) {v.texto or '(nada: ninguém fala aqui)'} | {v.votos} de {t.escutas} escutas"
              for letra, v in zip(LETRAS_DAS_VERSOES, _versoes(lugar))]
    return "\n".join([cabeca, *linhas])


def textos_da_pergunta(t: Trecho) -> tuple[str, str, str]:
    """(tarefa, formato da resposta, dados)."""
    de, ate = t.do_corte()
    vezes = f"{t.escutas} vezes" if t.escutas > 1 else "uma vez"
    tarefa = TAREFA.format(numero=t.corte.numero, titulo=t.corte.titulo, escutas=vezes)
    pontos = "\n".join(_ponto(n, lugar, t) for n, lugar in enumerate(t.lugares, 1))
    dados = f"""<antes>
{_texto(t.palavras[max(0, de - CONTEXTO):de])}
</antes>
<fala>
{_marcada(t)}
</fala>
<depois>
{_texto(t.palavras[ate:ate + CONTEXTO])}
</depois>
<pontos>
{pontos}
</pontos>"""
    return tarefa, RESPOSTA, dados


# --- a resposta -------------------------------------------------------------------------------------------------


def _limpo(valor) -> str:
    return " ".join(valor.split()) if isinstance(valor, str) else ""


def _miolo(a: str, b: str) -> tuple[str, str]:
    """Sem as palavras iguais das pontas, que fariam qualquer troca parecer pequena."""
    x, y = a.split(), b.split()
    while x and y and x[0].casefold() == y[0].casefold():
        x, y = x[1:], y[1:]
    while x and y and x[-1].casefold() == y[-1].casefold():
        x, y = x[:-1], y[:-1]
    return " ".join(x), " ".join(y)


def _semelhanca(certo: str, ouvido: str, idioma: str) -> float:
    no_todo = parecido(ouvido, certo, idioma) if len(certo.split()) <= 3 else 0.0
    return max(parecido(*_miolo(ouvido, certo), idioma), no_todo)


def _nome_novo(certo: str, conhecidos: str) -> str:
    """Um nome próprio que nenhuma escuta escreveu."""
    vistos = {re.sub(r"\W", "", p).casefold() for p in conhecidos.split()}
    return next((p for p in certo.split()[1:] if p[:1].isupper() and re.sub(r"\W", "", p).casefold() not in vistos), "")


def _julgar(certo: str, lugar: Lugar, idioma: str) -> tuple[str, Versao | None, str]:
    """(o que sustenta a troca, a versão com os tempos, o motivo da recusa)."""
    if mesma_fala(certo, lugar.escrito, idioma):
        return "só muda a pontuação", None, ""
    exata = next((v for v in lugar.versoes if mesma_fala(certo, v.texto, idioma)), None)
    if exata is not None:
        return f"ouvido em {exata.votos} de {lugar.iguais + sum(v.votos for v in lugar.versoes)} escutas", exata, ""
    ouvidas = [lugar.escrito, *(v.texto for v in lugar.versoes)]
    if not certo:
        return "", None, "todas as escutas ouviram isto: a fala não sai da legenda"
    # A negação ouvida sem firmeza pode ser outra palavra de som quase igual: "no" e "uno".
    era_outra = lugar.negacao_incerta and parecido(lugar.escrito, certo, idioma) >= SOA_QUASE_IGUAL
    ditas = [o for o in ouvidas if o]
    contrario = all(muda_o_sentido(certo, o, idioma) for o in ditas) or any(nega_por_prefixo(certo, o) for o in ditas)
    if contrario and not era_outra:
        return "", None, ("troca uma negação ou um número que nenhuma escuta ouviu assim. Escolha uma das versões ou "
                          "fique com \"a\" e explique em \"duvidas\"")
    if nome := _nome_novo(certo, " ".join(ouvidas)):
        return "", None, f"“{nome}” é um nome que nenhuma escuta ouviu: os nomes são conferidos em outra pergunta"
    notas = [(_semelhanca(certo, o, idioma), o) for o in ditas]
    nota, qual = max(notas, default=(0.0, ""))
    if nota >= SOA_PARECIDO:
        return "soa parecido com o que foi ouvido", next((v for v in lugar.versoes if v.texto == qual), None), ""
    lidas = " ou ".join(f"“{o}”" for o in ditas) or "nada"
    return "", None, (f"“{certo}” não soa como {lidas}. Escreva o que a pessoa disse, e não o que faria sentido; se "
                      "não dá para saber, fique com \"a\" e explique em \"duvidas\"")


def _ponto_respondido(valor, lugar: Lugar) -> tuple[str | None, str]:
    """(o texto escolhido, o problema de formato). None com problema vazio: fica como está."""
    versoes = _versoes(lugar)
    if isinstance(valor, dict):
        texto = _limpo(valor.get("texto"))
        return (texto, "") if texto else (None, 'precisa de "texto" com as palavras certas')
    letra = _limpo(valor).casefold()
    if len(letra) != 1 or letra not in LETRAS_DAS_VERSOES[:len(versoes)]:
        ultima = LETRAS_DAS_VERSOES[len(versoes) - 1]
        return None, f"responda com uma letra de a até {ultima}, ou com {{\"texto\": \"...\"}}"
    return (None if letra == "a" else versoes[LETRAS_DAS_VERSOES.index(letra)].texto), ""


def _das_outras(dados: dict, t: Trecho) -> tuple[list[tuple[int, int, str]], list[str]]:
    """As trocas fora dos pontos: (de, ate, texto certo), só com as palavras que mudam."""
    achadas, problemas = [], []
    de, ate = t.do_corte()
    textos = [p.texto for p in t.palavras[de:ate]]
    for item in dados.get("outras") or []:
        ouvido, certo = (_limpo(item.get(c)) if isinstance(item, dict) else "" for c in ("ouvido", "certo"))
        if not ouvido or not certo:
            problemas.append('cada item de "outras" precisa de "ouvido" e "certo"')
            continue
        lugares = ocorrencias(ouvido, textos)
        if len(lugares) != 1:
            quantas = "não está na fala do corte com essas palavras" if not lugares else "aparece mais de uma vez"
            problemas.append(f"outras: “{ouvido}” {quantas}; copie um pedaço maior, igual ao da fala")
            continue
        a, b = de + lugares[0][0], de + lugares[0][1] + 1
        antigas, novas = [p.texto for p in t.palavras[a:b]], certo.split()
        while antigas and novas and antigas[0] == novas[0]:
            antigas, novas, a = antigas[1:], novas[1:], a + 1
        while antigas and novas and antigas[-1] == novas[-1]:
            antigas, novas, b = antigas[:-1], novas[:-1], b - 1
        if antigas or novas:
            achadas.append((a, b, " ".join(novas)))
    return achadas, problemas


def decidir(dados: dict, t: Trecho) -> tuple[Decisoes, list[str]]:
    """O que muda na fala e o que impede a resposta de valer."""
    pontos, decisoes, problemas = dados.get("pontos"), Decisoes(), []
    if not isinstance(pontos, dict):
        return decisoes, ['falta o objeto "pontos"']
    duvidas = dados.get("duvidas") or []
    if not isinstance(dados.get("outras") or [], list) or not isinstance(duvidas, list):
        return decisoes, ['"outras" e "duvidas" precisam ser listas']
    decisoes.duvidas = [_limpo(d) for d in duvidas if _limpo(d)]
    em_duvida = {n for d in decisoes.duvidas for n in re.findall(r"^\W*(\d+)", d)}
    ocupados: list[tuple[int, int]] = []

    def trocar(de: int, ate: int, certo: str, lugar: Lugar, rotulo: str) -> None:
        como, versao, recusa = _julgar(certo, lugar, t.idioma)
        if recusa:
            problemas.append(f"{rotulo}: {recusa}")
            return
        ouvidas = versao.palavras if versao and mesma_fala(certo, versao.texto, t.idioma) else ()
        decisoes.correcoes.append(correcoes.nova(
            t.palavras, de, ate, certo.split(), ouvidas, como=como, corte=t.corte.numero,
            muda_sentido=muda_o_sentido(lugar.escrito, certo, t.idioma)))

    for numero, lugar in enumerate(t.lugares, 1):
        ocupados.append((lugar.de, lugar.ate))
        if str(numero) not in pontos:
            problemas.append(f"ponto {numero}: sem resposta (use \"a\" se o que está escrito é o certo)")
            continue
        certo, problema = _ponto_respondido(pontos[str(numero)], lugar)
        if problema:
            problemas.append(f"ponto {numero}: {problema}")
        elif certo is not None and not mesma_fala(certo, lugar.escrito, t.idioma):
            trocar(lugar.de, lugar.ate, certo, lugar, f"ponto {numero}")
        elif lugar.escrito and str(numero) not in em_duvida:
            decisoes.correcoes.append(correcoes.nova(  # ouvida de novo e confirmada: deixa de ser dúvida
                t.palavras, lugar.de, lugar.ate, lugar.escrito.split(), t.palavras[lugar.de:lugar.ate],
                corte=t.corte.numero))
    fora, das_outras = _das_outras(dados, t)
    problemas += das_outras
    for de, ate, certo in fora:
        if any(de < b and a < ate or de == a and ate == b for a, b in ocupados):
            problemas.append(f"outras: “{_texto(t.palavras[de:ate])}” já é um ponto marcado; responda lá")
            continue
        ocupados.append((de, ate))
        escrito = _texto(t.palavras[de:ate])
        trocar(de, ate, certo, Lugar(de, ate, escrito, (), 0, False), f"outras, “{escrito}”")
    return (decisoes if not problemas else Decisoes()), problemas

