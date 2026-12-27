"""O que a pessoa pede sobre a aparência de um corte, em português ou inglês, sem gastar uma pergunta ao agente.

"legenda maior", "sem gancho", "muda o estilo para impacto", "captions higher and bigger" viram o `visual` do corte
aqui mesmo. Só vale quando o pedido inteiro foi entendido: sobrou uma parte, e o pedido todo vai para o motor.
"""

import re
import unicodedata

from esteira.aparencia import (
    ESTILOS, LEGENDAS, TAMANHO_MAXIMO, TAMANHO_MINIMO, Visual,
)
from esteira.cartao import GANCHO_MAXIMO
from esteira.tela import FORMATOS, PADRAO, VERTICAL, Tela, do_visual, por_nome

PASSO_DO_TAMANHO, PASSO_DA_ALTURA = 15, 120  # por cento e pixels de 1920
POUCO, MUITO = 0.5, 1.8
SOBE_ATE, DESCE_ATE = 460, 1500  # no vídeo em pé: sem entrar no lugar do cartão nem no texto do post
BOTOES = {
    "legenda-maior": "legenda maior", "legenda-menor": "legenda menor", "legenda-mais-alta": "legenda mais alta",
    "legenda-mais-baixa": "legenda mais baixa", "sem-gancho": "sem gancho", "com-gancho": "com gancho",
    **{f"estilo-{nome}": f"estilo {nome}" for nome in ESTILOS},
    **{f"formato-{nome.replace(':', 'x')}": f"formato {nome}" for nome in FORMATOS},
}

_LEGENDA = r"(?:legendas?|letras?|fontes?|captions?|subtitles?|subs|font|text)"
_GANCHO = r"(?:gancho|titulo(?: na tela)?|cartao(?: do gancho)?|texto do comeco|hook|title(?: card)?|on ?screen hook)"
_APELIDOS = {"classic": "classico", "classica": "classico", "impact": "impacto", "sober": "sobrio", "sobria": "sobrio"}
_LEGENDAS = {"box": "caixa", "boxed": "caixa", "clean": "limpa", "word": "palavra", "giant": "gigante", "huge": "gigante", "plate": "placa"}
_ENFEITE = re.compile(
    r"\b(?:por favor|please|pf|deixa|deixe|deixar|quero|queria|coloca|coloque|colocar|bota|bote|poe|ponha|por|faz|faca|"
    r"make|put|want|i|a|o|as|os|the|um|uma|an|it|ela|ele|corte|clip|do|da|dos|das|of|on|in|na|no|deste|desse|this|"
    r"muda|mude|mudar|troca|troque|trocar|change|switch|set|use|usa|usar|move|mova|mover|para|pra|pro|to|ficar|fica|be|mais|more|bem)\b")


def _simples(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto.lower())
    limpo = re.sub(r"[^\w\s,;+&-]", " ", "".join(c for c in sem_acento if unicodedata.category(c) != "Mn"))
    return " ".join(limpo.split())


def _quanto(parte: str) -> float:
    if re.search(r"\b(?:um pouco|um pouquinho|pouco|pouquinho|a bit|a little|slightly)\b", parte):
        return POUCO
    return MUITO if re.search(r"\b(?:muito|bem mais|much|a lot|way)\b", parte) else 1.0


def _sem_quanto(parte: str) -> str:
    return re.sub(r"\b(?:um pouco|um pouquinho|pouco|pouquinho|a bit|a little|slightly|muito|much|a lot|way)\b", " ", parte)


_FORMATOS = {
    "9:16": r"9 16|9x16|vertical|em pe|portrait",
    "16:9": r"16 9|16x9|horizontal|deitado|deitada|widescreen|landscape",
    "1:1": r"1 1|1x1|quadrado|quadrada|square",
    "4:5": r"4 5|4x5",
}


def _formato(parte: str) -> dict | None:
    """O tamanho do vídeo: "faz na horizontal", "formato 1:1"."""
    for nome, palavras in _FORMATOS.items():
        if re.search(rf"\b(?:{palavras})\b", parte):
            return {"formato": nome} if not _sobra(parte, rf"{palavras}|formato|format|tamanho|size|video|tela|versao|em") else None
    return None


def _limites(tela: Tela) -> tuple[int, int]:
    """Até onde a legenda sobe e desce por pedido."""
    if tela.em_pe:
        return SOBE_ATE, DESCE_ATE
    return tela.topo_da_legenda, tela.altura_da_legenda + round(0.04 * tela.altura)


def _estilo(parte: str) -> dict | None:
    if re.search(r"\b(?:uma palavra por vez|one word at a time)\b", parte):
        return {"legenda": "gigante"} if not _sobra(parte, rf"palavra|vez|one|word|at|time|com|with|{_LEGENDA}") else None
    achado = re.search(r"\b(?:estilo|visual|aparencia|cara|style|look)\b", parte)
    palavras = parte.split()
    for palavra in palavras:
        nome = _APELIDOS.get(palavra, palavra)
        if nome in ESTILOS and (achado or len(_ENFEITE.sub(" ", parte).split()) == 1):
            return {"estilo": nome} if not _sobra(parte, rf"estilo|visual|aparencia|cara|style|look|{_LEGENDA}|{palavra}") else None
    for palavra in palavras:
        nome = _LEGENDAS.get(palavra, palavra)
        if nome in LEGENDAS and re.search(rf"\b{_LEGENDA}\b", parte):
            return {"legenda": nome} if not _sobra(parte, rf"estilo|style|em|with|com|{_LEGENDA}|{palavra}") else None
    return None


def _sobra(parte: str, conhecidas: str) -> str:
    """O que resta do pedido depois de tirar o que já foi entendido."""
    return " ".join(_ENFEITE.sub(" ", re.sub(rf"\b(?:{conhecidas})\b", " ", _sem_quanto(parte))).split())


def _gancho(parte: str) -> dict | None:
    if not re.search(rf"\b{_GANCHO}\b", parte):
        return None
    tira = r"sem|tira|tire|tirar|remove|remova|remover|apaga|apague|esconde|without|no|hide|drop|delete|get rid of"
    poe = r"com|mostra|mostre|volta|liga|add|adiciona|show|with|bring back"
    if re.search(rf"\b(?:{tira})\b", parte) and not re.search(r"\bno (?:gancho|cartao|titulo|comeco)\b", parte):
        return {"gancho": False} if not _sobra(parte, f"{tira}|{_GANCHO}") else None
    if re.search(rf"\b(?:{poe}|poe|ponha|coloca|coloque|put)\b", parte):
        return {"gancho": True} if not _sobra(parte, f"{poe}|{_GANCHO}") else None
    return None


def _queimada(parte: str) -> dict | None:
    """A legenda que já vinha desenhada no vídeo: "deixa a legenda original", "cobre a legenda do vídeo"."""
    dela = r"original|originais|queimada|queimadas|antiga|antigas|burned|burnt|existing|(?:do|of the|in the) video"
    if not (re.search(rf"\b{_LEGENDA}\b", parte) and re.search(rf"\b(?:{dela})\b", parte)):
        return None
    acoes = {
        "cobrir": r"cobre|cubra|cobrir|tampa|tampe|tampar|esconde|esconda|esconder|desfoca|desfoque|desfocar|tira|tire|cover|hide|blur|remove",
        "original": r"mantem|mantenha|manter|so|apenas|keep|leave|only|just",
    }
    for modo, palavras in acoes.items():
        if re.search(rf"\b(?:{palavras})\b", parte):
            return {"queimada": modo} if not _sobra(parte, f"{palavras}|{dela}|{_LEGENDA}") else None
    deixa = re.search(r"\b(?:deixa|deixe|deixar|quero|usa|use|volta|volte)\b", parte)
    return {"queimada": "original"} if deixa and not _sobra(parte, rf"volta|volte|{dela}|{_LEGENDA}") else None


def _tamanho_e_altura(parte: str, visual: Visual, em_legenda: bool) -> dict | None:
    """`em_legenda`: a parte anterior falava da legenda ("legenda maior e mais para cima")."""
    if not em_legenda and not re.search(rf"\b{_LEGENDA}\b", parte):
        return None
    listas = {
        ("tamanho", 1): r"maior(?:es)?|grande|grandes|aumenta|aumente|aumentar|bigger|larger|increase|enlarge|big",
        ("tamanho", -1): r"menor(?:es)?|pequena|pequenas|diminui|diminua|diminuir|smaller|decrease|reduce|small",
        ("altura", -1): r"cima|acima|alta|altas|sobe|suba|subir|higher|up|raise|above",
        ("altura", 1): r"baixo|abaixo|baixa|baixas|desce|desca|descer|abaixa|lower|down",
    }
    for (chave, sinal), palavras in listas.items():
        if not re.search(rf"\b(?:{palavras})\b", parte):
            continue
        if _sobra(parte, f"{palavras}|{_LEGENDA}"):
            return None
        if chave == "tamanho":
            novo = round(visual.tamanho + sinal * PASSO_DO_TAMANHO * _quanto(parte))
            return {"tamanho": min(TAMANHO_MAXIMO, max(TAMANHO_MINIMO, novo))}
        tela = visual.tela
        sobe_ate, desce_ate = _limites(tela)
        novo = round(visual.altura + sinal * PASSO_DA_ALTURA * tela.altura / VERTICAL.altura * _quanto(parte))
        # Nunca passa do limite do lado para onde anda, e nunca anda para o lado contrário do pedido.
        limite = max(sobe_ate, novo) if sinal < 0 else min(desce_ate, novo)
        limite = min(limite, visual.altura) if sinal < 0 else max(limite, visual.altura)
        return {"altura": min(tela.altura_maxima, max(tela.altura_minima, limite))}
    return None


def _texto_do_gancho(pedido: str) -> dict | None:
    """'muda o gancho para "Ela largou tudo"': o texto vem entre aspas, com as palavras da pessoa."""
    achado = re.fullmatch(r"[^\"“”]*\b(?:gancho|título|titulo|hook|title)\b[^\"“”]*[\"“]([^\"“”]+)[\"”]\s*[.!]?\s*", pedido, re.I)
    if not achado:
        return None
    texto = " ".join(achado[1].split())
    return {"gancho": True, "gancho_texto": texto} if 0 < len(texto) <= GANCHO_MAXIMO else None


def entender(pedido: str, visual: Visual) -> dict | None:
    """O `visual` que o pedido muda, ou None se alguma parte dele não é sobre a aparência ou não foi entendida."""
    if com_texto := _texto_do_gancho(" ".join(pedido.split())):
        return com_texto
    mudancas: dict = {}
    em_legenda = False
    for parte in re.split(r"\s*(?:,|;|\+|&|\be\b|\band\b|\bmas\b|\bbut\b)\s*", _simples(pedido)):
        if not _ENFEITE.sub(" ", parte).split():
            continue
        achada = _gancho(parte) or _queimada(parte) or _formato(parte) or _estilo(parte) or _tamanho_e_altura(parte, visual, em_legenda)
        if achada is None:
            return None
        em_legenda = bool(re.search(rf"\b{_LEGENDA}\b", parte)) or em_legenda
        mudancas.update(achada)
    return mudancas or None


def do_botao(botao: str, visual: Visual) -> dict:
    """O pedido de um dos botões prontos de BOTOES."""
    return entender(BOTOES[botao], visual) or {}


def juntar(guardado: dict, mudancas: dict) -> dict:
    """O `visual` do corte com as mudanças. Um estilo novo traz a legenda dele: a escolhida antes deixa de valer. Num formato
    novo, a altura de antes também: ela é em pixels da outra tela."""
    antes = {c: v for c, v in guardado.items() if not (c == "legenda" and "estilo" in mudancas)}
    if "formato" not in mudancas:
        return {**antes, **mudancas}
    if por_nome(mudancas["formato"] or PADRAO) != do_visual(guardado):
        antes.pop("altura", None)
    antes.pop("formato", None)
    return {**antes, **{c: v for c, v in mudancas.items() if c != "formato"}, **por_nome(mudancas["formato"] or PADRAO).no_visual}
