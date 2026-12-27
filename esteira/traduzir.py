"""`clipline traduzir`: a legenda dos cortes prontos em outro idioma, num .srt para subir na rede e, com `--video`,
escrita na tela (`corte.en.mp4`). O corte.mp4 não muda, e a voz continua a da pessoa.

Quem traduz é o agente, frase por frase e não tela por tela: uma tela tem três palavras, e três palavras soltas não têm
tradução certa. Cada frase vai com o máximo de letras que dá para ler no tempo em que é dita. Aqui a resposta é conferida
e as palavras voltam a ter tempo, na proporção do tamanho delas dentro da frase."""

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from esteira import caminhos, config, fala, idiomas, julgamento
from esteira.cortar import CORTE_MP4, TRABALHO, ler_aprovados, pasta_do_corte
from esteira.legenda import cues_do_canal, escrever_srt
from esteira.modelos import Corte, Cue, Palavra
from esteira.motor import Motor, Pendente, Pergunta
from esteira.quebra import fecha_frase, fecha_trecho
from esteira.receita import Receita, duracao_principal, ler_receita

PASTA = "legendas"
LETRAS_POR_SEGUNDO = 20  # o que se lê com folga num vídeo curto
PAUSA = 0.7  # segundos; uma pausa maior que isso separa duas falas
FRASE_LONGA = 90  # letras; a partir daqui a frase se divide na primeira vírgula
FRASE_MAXIMA = 130  # sem vírgula nenhuma, aqui
LINHA = 42  # letras por linha do .srt, o costume das legendas de TV e de streaming
NA_TELA = 1.0  # segundos que uma legenda fica, no mínimo, quando a próxima deixa
SEM_LETRA = frozenset({"ar", "fa", "he", "hi", "th", "zh", "ja", "ko", "ur"})  # as fontes da esteira não têm estas letras


class ErroTraducao(Exception):
    pass


@dataclass(frozen=True)
class Frase:
    inicio: float  # no tempo do corte
    fim: float
    texto: str
    voz: str = ""

    @property
    def cabem(self) -> int:
        """Quantas letras a tradução pode ter. Quem fala depressa já passa do que se lê: ali vale o tamanho da fala."""
        return max(12, round((self.fim - self.inicio) * LETRAS_POR_SEGUNDO), round(len(self.texto) * 1.1))


@dataclass
class Resultado:
    estado: str  # "pronto", "esperando" ou "erro"
    mensagem: str = ""
    arquivos: list[Path] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    pedidos: list[Pendente] = field(default_factory=list)


def codigo(idioma: str) -> str:
    """ "en", de "en", "EN" ou "en-US"."""
    limpo = idioma.strip().lower().replace("_", "-").split("-")[0]
    if not re.fullmatch(r"[a-z]{2,3}", limpo):
        raise ErroTraducao(f"idioma desconhecido: {idioma}. Use o código de duas letras, como en, es ou fr")
    return limpo


# --- da legenda às frases ---------------------------------------------------------------------------------------


def _so_letras(palavras: Sequence[str]) -> str:
    return re.sub(r"\W", "", "".join(palavras)).casefold()


def _palavras(telas: Sequence[Cue]) -> list[Palavra]:
    """Cada palavra da legenda com a escrita da fala, o tempo dela no corte e quem a disse."""
    achadas = []
    for tela in telas:
        escritas = " ".join(tela.linhas).split()
        textos = tela.originais if tela.originais and _so_letras(tela.originais) == _so_letras(escritas) else escritas
        tempos = tela.palavras or []
        if len(tempos) != len(textos):  # a pessoa mudou o número de palavras da tela: o tempo se divide entre elas
            passo = (tela.fim - tela.inicio) / max(1, len(textos))
            tempos = [[tela.inicio + i * passo, tela.inicio + (i + 1) * passo] for i in range(len(textos))]
        vozes = tela.vozes if tela.vozes and len(tela.vozes) == len(textos) else [""] * len(textos)
        achadas += [Palavra(t, a, b, v or "") for t, (a, b), v in zip(textos, tempos, vozes)]
    return achadas


def frases(telas: Sequence[Cue]) -> list[Frase]:
    resultado: list[Frase] = []
    atual: list[Palavra] = []

    def fechar() -> None:
        if atual:
            resultado.append(Frase(round(atual[0].inicio, 3), round(atual[-1].fim, 3), " ".join(p.texto for p in atual), atual[0].voz))
            atual.clear()

    for palavra in _palavras(telas):
        if atual and (palavra.inicio - atual[-1].fim > PAUSA or palavra.voz != atual[-1].voz):
            fechar()
        atual.append(palavra)
        tamanho = sum(len(p.texto) + 1 for p in atual)
        if fecha_frase(palavra.texto) or tamanho > FRASE_MAXIMA or (tamanho > FRASE_LONGA and fecha_trecho(palavra.texto)):
            fechar()
    fechar()
    return resultado


# --- a pergunta e a conferência ---------------------------------------------------------------------------------


def _numeros(texto: str) -> list[str]:
    return sorted(re.sub(r"\D", "", n) for n in re.findall(r"\d+(?:[.,]\d+)*", texto))


def pergunta(pasta: Path, corte: Corte, ditas: Sequence[Frase], gancho: str, para: str) -> Pergunta:
    de, em = idiomas.nome(fala.do_episodio(pasta)), idiomas.nome(para)
    dados = {"titulo": corte.titulo, "gancho": gancho,
             "frases": [{"n": i, "texto": f.texto, "ate": f.cabem, **({"voz": f.voz} if f.voz else {})} for i, f in enumerate(ditas, 1)]}
    texto = f"""{julgamento.CABECALHO}
# Tarefa

Traduza a legenda deste corte de {de} para {em}. É a fala de uma pessoa de verdade, com a voz original no vídeo:

- diga o mesmo que ela disse, no tom em que ela disse. Nada a mais, nada a menos, nada corrigido;
- escreva como um nativo falaria, não palavra por palavra. Expressão do idioma vira a expressão equivalente;
- cada frase é lida enquanto é dita: não passe do número de letras em "ate". Se não couber, encurte sem mudar o sentido;
- leia o corte inteiro antes de começar. Uma frase que continua na outra continua também na tradução;
- nomes de pessoas, marcas, lugares e números ficam como são. Sigla que só o país de origem conhece pode ganhar o nome curto;
- a fala foi transcrita por uma máquina. Se uma palavra parece mal ouvida, traduza o que o resto do corte deixa claro e ponha
  o número da frase em "duvidas". Nunca invente o que ela teria dito.

# Resposta

{{"frases": ["a tradução da frase 1", "a da frase 2"], "gancho": "o gancho em {em}, ou vazio se não houver", "duvidas": []}}

Uma tradução para cada frase, na mesma ordem: {len(ditas)} no total.

<dados>
{json.dumps(dados, ensure_ascii=False, indent=1)}
</dados>
"""
    return Pergunta(f"{corte.numero:02d}-traducao-{para}", texto)


def conferir(dados: dict, ditas: Sequence[Frase], gancho: str, para: str) -> list[str]:
    lista = dados.get("frases")
    if not isinstance(lista, list) or not all(isinstance(t, str) for t in lista):
        return ['"frases" precisa ser uma lista de textos']
    if len(lista) != len(ditas):
        return [f'"frases" tem {len(lista)} itens, e são {len(ditas)} frases: uma tradução para cada uma, na ordem']
    problemas = []
    for i, (texto, dita) in enumerate(zip(lista, ditas), 1):
        texto = " ".join(texto.split())
        if not texto:
            problemas.append(f"a frase {i} ficou vazia")
        elif len(texto) > dita.cabem * 1.1:
            problemas.append(f"a frase {i} tem {len(texto)} letras, e só dá tempo de ler {dita.cabem}: encurte sem mudar o sentido")
        elif _numeros(texto) != _numeros(dita.texto) and set(_numeros(dita.texto)) - set(_numeros(texto)):
            problemas.append(f"a frase {i} perdeu um número: na fala está “{dita.texto}”")
    if gancho and not str(dados.get("gancho") or "").strip():
        problemas.append('falta o "gancho" traduzido')
    juntas = " ".join(lista)
    if not problemas and para != fala.idioma() and len(juntas) > 60 and juntas.casefold() == " ".join(f.texto for f in ditas).casefold():
        problemas.append("a tradução está igual à fala original")
    return problemas


def _mal_ouvidas(resposta: dict, textos: Sequence[str], ditas: Sequence[Frase]) -> list[str]:
    duvidas = resposta.get("duvidas")
    numeros = sorted({n for n in duvidas if isinstance(n, int) and 0 < n <= len(ditas)}) if isinstance(duvidas, list) else []
    return [f"ouça o trecho “{ditas[n - 1].texto}”: a transcrição parece errada, e a tradução seguiu o sentido (“{textos[n - 1]}”)"
            for n in numeros]


def _avisos(textos: Sequence[str], ditas: Sequence[Frase], de: str, para: str) -> list[str]:
    """Uma negação que some é o jeito mais fácil de uma tradução virar mentira. Pode ser só outro jeito de dizer, então
    quem decide é a pessoa."""
    nega_aqui, nega_la = idiomas.negacoes(de), idiomas.negacoes(para)
    if not nega_aqui or not nega_la:
        return []
    tem = lambda texto, lista: any(p in lista for p in re.findall(r"[^\W\d_]+(?:'t)?", texto.casefold().replace("’", "'")))  # noqa: E731
    return [f"confira a frase “{f.texto}”: tem uma negação, e a tradução não (“{t}”)"
            for t, f in zip(textos, ditas) if tem(f.texto, nega_aqui) and not tem(t, nega_la) and "n't" not in t.replace("’", "'")]


# --- das frases às telas ----------------------------------------------------------------------------------------


def palavras_no_tempo(textos: Sequence[str], ditas: Sequence[Frase]) -> list[Palavra]:
    resultado = []
    for texto, dita in zip(textos, ditas):
        partes = texto.split()
        letras = sum(len(p) + 1 for p in partes)
        agora = dita.inicio
        for parte in partes:
            depois = agora + (dita.fim - dita.inicio) * (len(parte) + 1) / letras
            resultado.append(Palavra(parte, round(agora, 3), round(depois, 3), dita.voz))
            agora = depois
    return resultado


def _duas_linhas(palavras: Sequence[str]) -> list[str]:
    inteira = " ".join(palavras)
    if len(inteira) <= LINHA:
        return [inteira]
    cortes = [(" ".join(palavras[:i]), " ".join(palavras[i:])) for i in range(1, len(palavras))]
    if not cortes:
        return [inteira]
    return list(min(cortes, key=lambda par: (max(map(len, par)) > LINHA, abs(len(par[0]) - len(par[1])))))


def legenda_de_arquivo(textos: Sequence[str], ditas: Sequence[Frase]) -> list[Cue]:
    """O .srt: até duas linhas por vez, com pontuação, como as legendas que o YouTube e os players mostram."""
    telas: list[Cue] = []
    for texto, dita in zip(textos, ditas):
        palavras = palavras_no_tempo([texto], [dita])
        partes = max(1, -(-len(texto) // (2 * LINHA - 6)))  # -6: a palavra que não cabe no fim da linha
        alvo, grupo = len(texto) / partes, []
        for i, palavra in enumerate(palavras):
            grupo.append(palavra)
            cheio = sum(len(p.texto) + 1 for p in grupo) >= alvo
            if i == len(palavras) - 1 or cheio:
                telas.append(Cue(grupo[0].inicio, grupo[-1].fim, _duas_linhas([p.texto for p in grupo])))
                grupo = []
    for tela, proxima in zip(telas, [*telas[1:], None]):
        limite = proxima.inicio if proxima else tela.fim + NA_TELA
        tela.fim = round(max(tela.fim, min(limite, tela.inicio + NA_TELA)), 3)
    return telas


def receita_traduzida(receita: Receita, textos: Sequence[str], ditas: Sequence[Frase], gancho: str, para: str) -> Receita:
    """A receita do corte com as telas e o gancho no outro idioma. Chame dentro de `fala.em(para)`."""
    faixa = [(0.0, duracao_principal(receita))]
    telas = cues_do_canal(palavras_no_tempo(textos, ditas), faixa, [], receita.visual)
    visual = {**receita.visual, "gancho_texto": gancho} if gancho else receita.visual
    return replace(receita, legenda=telas, visual=visual)


# --- o comando --------------------------------------------------------------------------------------------------


def _um_corte(pasta: Path, corte: Corte, para: str, motor: Motor, com_video: bool, avisar: Callable[[str], None]) -> tuple[list[Path], list[str]]:
    from esteira import montar
    from esteira.aparencia import resolver
    from esteira.render import gancho_do_corte

    destino = pasta_do_corte(pasta, corte)
    receita = ler_receita(destino / TRABALHO)
    ditas = frases(receita.legenda)
    if not ditas:
        return [], [f"corte {corte.numero}: sem legenda, nada a traduzir"]
    gancho = gancho_do_corte(receita, resolver(config.atual(), receita.visual))
    resposta = motor.perguntar(
        pasta, pergunta(pasta, corte, ditas, gancho, para), lambda dados: conferir(dados, ditas, gancho, para))
    textos = [" ".join(t.split()) for t in resposta["frases"]]
    legendas = caminhos.garantir_escrita(destino / PASTA, base_extra=pasta)
    legendas.mkdir(exist_ok=True)
    de = fala.do_episodio(pasta)
    arquivos = [legendas / f"{de}.srt", legendas / f"{para}.srt"]
    escrever_srt(legenda_de_arquivo([f.texto for f in ditas], ditas), arquivos[0])
    escrever_srt(legenda_de_arquivo(textos, ditas), arquivos[1])
    avisos = [f"corte {corte.numero}: {a}" for a in _mal_ouvidas(resposta, textos, ditas) + _avisos(textos, ditas, de, para)]
    if com_video:
        avisar(f"Corte {corte.numero}: montando com a legenda em {idiomas.nome(para)}...")
        saida = destino / CORTE_MP4.replace(".mp4", f".{para}.mp4")
        with fala.em(para):
            nova = receita_traduzida(receita, textos, ditas, str(resposta.get("gancho") or "").strip() if gancho else "", para)
            avisos += [f"corte {corte.numero}: {a}" for a in montar.montar_outra_versao(pasta, corte, nova, saida)]
        arquivos.append(saida)
    return arquivos, avisos


@fala.no_idioma_do_episodio
def traduzir(
    pasta: Path, para: str, motor: Motor, numeros: set[int] | None = None, com_video: bool = False,
    avisar: Callable[[str], None] = print,
) -> Resultado:
    """Traduz os cortes montados. Com o motor `sessao`, junta as perguntas de todos antes de parar."""
    pasta = Path(pasta)
    para = codigo(para)
    if para == fala.idioma():
        raise ErroTraducao(f"o episódio já está em {idiomas.nome(para)}")
    if com_video and para in SEM_LETRA:
        raise ErroTraducao(f"as fontes da legenda não têm as letras de {idiomas.nome(para)}: use sem --video, que gera só o .srt")
    cortes = [c for c in ler_aprovados(pasta) if (numeros is None or c.numero in numeros)
              and (pasta_do_corte(pasta, c) / TRABALHO / "montagem.json").is_file()]
    if not cortes:
        raise ErroTraducao("nenhum corte preparado para traduzir")
    resultado = Resultado("pronto")
    for corte in cortes:
        try:
            arquivos, avisos = _um_corte(pasta, corte, para, motor, com_video, avisar)
        except Pendente as pendente:
            resultado.pedidos.append(pendente)
            continue
        resultado.arquivos += arquivos
        resultado.avisos += avisos
    if resultado.pedidos:
        resultado.estado = "esperando"
        resultado.mensagem = f"Falta traduzir {len(resultado.pedidos)} de {len(cortes)} cortes."
    else:
        resultado.mensagem = f"{len(cortes)} corte{'s' if len(cortes) > 1 else ''} com legenda em {idiomas.nome(para)}."
    return resultado
