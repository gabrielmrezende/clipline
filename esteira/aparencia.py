"""A cara dos cortes: legenda, gancho escrito na tela, tamanhos e cores, num nome só.

`[visual] estilo` no clipline.toml escolhe um conjunto pronto; cada chave de [legenda] e [gancho] escrita no arquivo
vale mais que ele; o que a pessoa pediu para um corte (`visual` no montagem.json, gravado pelo `refazer`) vale mais que
tudo. Sem a chave, ou com "classico", fica a aparência de sempre.
"""

import colorsys
import json
from dataclasses import dataclass, fields, replace
from pathlib import Path

from esteira import tela as telas
from esteira.tela import VERTICAL, Tela

LEGENDAS_NOVAS = ("impacto", "caixa", "limpa", "gigante", "karaoke", "placa")  # desenhadas palavra por palavra em legenda_animada.py
LEGENDAS = ("fixa", "palavra", *LEGENDAS_NOVAS)
QUEBRAS = ("simples", "equilibrada")
CARTOES = ("bloco", "papel", "vidro")
QUEIMADAS = ("cobrir", "desviar", "original")  # o que fazer com a legenda que já vem na imagem (lugar_da_legenda.py)
# As medidas da tela em pé; as das outras estão em tela.py.
FIM_DA_AREA_LIVRE = VERTICAL.fim_da_legenda  # onde o TikTok começa a cobrir o vídeo; o Shorts e os Reels, em 1500
ALTURA_LIVRE = VERTICAL.altura_da_legenda  # duas linhas terminam antes dele
TAMANHO_MINIMO, TAMANHO_MAXIMO = 70, 140
CONTRASTE_MINIMO = 4.5  # WCAG AA
PRETO, BRANCO = "#0B0B0F", "#FFFFFF"

ESTILOS: dict[str, dict] = {
    "classico": {},
    "impacto": {"legenda": "impacto", "altura": ALTURA_LIVRE, "enfase": True, "gancho": True, "cartao": "bloco"},
    "podcast": {"legenda": "caixa", "altura": ALTURA_LIVRE, "enfase": True, "gancho": True, "cartao": "papel"},
    "sobrio": {"legenda": "limpa", "altura": ALTURA_LIVRE, "enfase": False, "gancho": True, "cartao": "vidro"},
    "gigante": {"legenda": "gigante", "altura": ALTURA_LIVRE, "enfase": True, "gancho": True, "cartao": "bloco"},
    "karaoke": {"legenda": "karaoke", "altura": ALTURA_LIVRE, "enfase": False, "gancho": True, "cartao": "papel"},
    "placa": {"legenda": "placa", "altura": ALTURA_LIVRE, "enfase": False, "gancho": True, "cartao": "vidro"},
}
ESTILO_DE_CANAL_NOVO = "podcast"  # o que o init escreve
DESCRICOES = {
    "classico": "legenda branca em bloco, como sempre foi",
    "impacto": "poucas palavras, grandes, em maiúsculas; a falada salta na cor do canal",
    "podcast": "a palavra falada fica numa caixa na cor do canal, que anda de uma palavra para a outra",
    "sobrio": "frase inteira, letra média e sombra leve, para assunto sério",
    "gigante": "uma palavra por vez, muito grande, no ritmo da fala",
    "karaoke": "a frase se enche com a cor do canal, junto com a voz",
    "placa": "a frase numa placa escura, que se lê em qualquer imagem; a falada acende na cor do canal",
}


@dataclass(frozen=True)
class Visual:
    legenda: str = "fixa"
    altura: int = 1530  # onde a legenda começa, em pixels do topo
    tamanho: int = 100  # por cento do tamanho do estilo
    cor: str = "#FFE500"  # da palavra falada, da caixa e do cartão do gancho
    cor_ass: str = "&H0000E5FF"  # a mesma, como o estilo "palavra" sempre recebeu
    enfase: bool = False
    quebra: str = "simples"
    sobre_imagens: bool = False  # a legenda continua por cima das fotos
    gancho: bool = False
    cartao: str = "papel"
    estilo: str = "classico"
    queimada: str = "cobrir"  # a legenda que já vem na imagem do episódio: uma de QUEIMADAS
    tela: Tela = VERTICAL  # o tamanho do vídeo pronto; as alturas acima são em pixels dela

    @property
    def nova(self) -> bool:
        return self.legenda in LEGENDAS_NOVAS

    @property
    def frase(self) -> bool:
        """A legenda guarda a maiúscula e a pontuação da fala (as antigas começam tudo em minúscula)."""
        return self.nova


# --- cores -------------------------------------------------------------------------------------------------------


def rgb(cor: str) -> tuple[int, int, int]:
    return tuple(int(cor.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))


def hexa(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{min(255, max(0, round(v))):02X}" for v in (r, g, b))


def luminancia(cor: tuple[float, float, float] | str) -> float:
    canais = [v / 255 for v in (rgb(cor) if isinstance(cor, str) else cor)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b) -> float:
    """De 1 (iguais) a 21 (preto no branco), pela conta da WCAG."""
    clara, escura = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (clara + 0.05) / (escura + 0.05)


def cor_do_texto(fundo: str) -> str:
    """Branco ou quase preto: o que se lê melhor sobre `fundo`. O branco ganha quando passa do mínimo com folga."""
    if contraste(BRANCO, fundo) >= CONTRASTE_MINIMO:
        return BRANCO
    return PRETO if contraste(PRETO, fundo) >= CONTRASTE_MINIMO else max((BRANCO, "#000000"), key=lambda c: contraste(c, fundo))


def cor_acesa(cor: str, fundo: str = "#000000", minimo: float = 7.0) -> str:
    """A cor do canal clareada, no mesmo tom, até se ler sobre o contorno escuro da legenda."""
    if contraste(cor, fundo) >= minimo:
        return cor.upper()
    r, g, b = (v / 255 for v in rgb(cor))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    while l < 1.0:
        l = min(1.0, l + 0.02)
        clareada = hexa(*(v * 255 for v in colorsys.hls_to_rgb(h, l, s)))
        if contraste(clareada, fundo) >= minimo:
            return clareada
    return BRANCO


def cor_de_ass(cor: str) -> str:
    """"&HAABBGGRR" -> "#RRGGBB"."""
    d = cor.upper().removeprefix("&H").rstrip("&")[-6:].rjust(6, "0")
    return f"#{d[4:6]}{d[2:4]}{d[0:2]}"


def para_ass(cor: str) -> str:
    """"#RRGGBB" -> "&HBBGGRR&", o formato da tag \\c."""
    r, g, b = rgb(cor)
    return f"&H{b:02X}{g:02X}{r:02X}&"


# --- resolver ----------------------------------------------------------------------------------------------------


# chave de `Visual` -> campo da Config que a pessoa pode ter escrito no clipline.toml
_CHAVES = {
    "legenda": "legenda_estilo", "altura": "legenda_altura", "tamanho": "legenda_tamanho", "enfase": "legenda_enfase",
    "gancho": "gancho_ligado", "cartao": "gancho_cartao", "queimada": "legenda_queimada",
}
CAMPOS_DO_CORTE = ("estilo", "legenda", "altura", "tamanho", "gancho", "gancho_texto", "queimada", "formato")


def _escrita(ajustes, campo: str) -> bool:
    """A pessoa escolheu este valor: está no arquivo, ou difere do padrão."""
    from esteira.config import Config

    return campo in ajustes.escritas or getattr(ajustes, campo) != Config.__dataclass_fields__[campo].default


def _cor(ajustes) -> tuple[str, str]:
    """(hexadecimal, ASS) do destaque: [legenda] cor_destaque, [canal] cor ou o amarelo de sempre, nesta ordem."""
    if not _escrita(ajustes, "legenda_cor_destaque") and _escrita(ajustes, "cor"):
        return ajustes.cor.upper(), para_ass(cor_acesa(ajustes.cor))
    return cor_de_ass(ajustes.legenda_cor_destaque), ajustes.legenda_cor_destaque


def resolver(ajustes, do_corte: dict | None = None) -> Visual:
    """A aparência de um corte. `ajustes`: a Config; `do_corte`: o `visual` do montagem.json, quando há. É ele que diz o
    tamanho do vídeo: sem `formato`, 9:16."""
    do_corte = do_corte or {}
    tela = telas.do_visual(do_corte)
    estilo = do_corte.get("estilo") or ajustes.visual_estilo or "classico"
    conjunto = ESTILOS[estilo]
    valores: dict = {"estilo": estilo}
    for chave, campo in _CHAVES.items():
        # Um conjunto pedido para o corte troca tudo; as chaves do arquivo só mandam sobre o conjunto do arquivo.
        manda = _escrita(ajustes, campo) and not (do_corte.get("estilo") and chave in conjunto and chave != "altura")
        valores[chave] = getattr(ajustes, campo) if manda or chave not in conjunto else conjunto[chave]
    if do_corte.get("estilo") == "classico":
        valores.update(legenda="fixa", gancho=False, enfase=False)
    if conjunto:
        valores["cor"], valores["cor_ass"] = _cor(ajustes)
    else:
        valores["cor"], valores["cor_ass"] = cor_de_ass(ajustes.legenda_cor_destaque), ajustes.legenda_cor_destaque
    for chave in ("legenda", "altura", "tamanho", "gancho", "queimada"):
        if chave in do_corte:
            valores[chave] = do_corte[chave]
    if valores["legenda"] in LEGENDAS_NOVAS and not conjunto:
        valores["cor"], valores["cor_ass"] = _cor(ajustes)
        if "altura" not in do_corte and not _escrita(ajustes, "legenda_altura"):
            valores["altura"] = ALTURA_LIVRE  # 1530 é o lugar da "fixa", já atrás do texto dos aplicativos
    if not tela.em_pe and "altura" not in do_corte:  # [legenda] altura é em pixels da tela em pé
        valores["altura"] = tela.altura_da_legenda if valores["legenda"] in LEGENDAS_NOVAS else tela.altura_da_fixa
    nova = bool(conjunto) or valores["legenda"] in LEGENDAS_NOVAS
    valores["sobre_imagens"] = ajustes.legenda_sobre_imagens if _escrita(ajustes, "legenda_sobre_imagens") else nova
    # Quem já usava "palavra" continua com a quebra de sempre até pedir a outra.
    valores["quebra"] = ajustes.legenda_quebra or ("equilibrada" if nova and valores["legenda"] != "fixa" else "simples")
    return _na_area_livre(Visual(**valores, tela=tela))


def _na_area_livre(visual: Visual) -> Visual:
    """A letra maior desce mais: quem está na área livre dos aplicativos sobe o bastante para continuar nela. A altura que
    a pessoa escreveu mais para baixo fica como está, e a conferência avisa."""
    if not visual.nova or visual.altura > visual.tela.altura_da_legenda:
        return visual
    from esteira import legenda_animada

    return replace(visual, altura=min(visual.altura, visual.tela.fim_da_legenda - legenda_animada.descida(visual)))


def chaves_no_caminho(ajustes) -> list[str]:
    """As chaves copiadas do exemplo antigo com o valor de sempre, que seguram a aparência escolhida em [visual]."""
    from esteira.config import Config

    conjunto = ESTILOS[ajustes.visual_estilo or "classico"]
    nomes = {"legenda": "[legenda] estilo", "altura": "[legenda] altura", "gancho": "[gancho] ligado"}
    return [nome for chave, nome in nomes.items()
            if chave in conjunto and _CHAVES[chave] in ajustes.escritas
            and getattr(ajustes, _CHAVES[chave]) == Config.__dataclass_fields__[_CHAVES[chave]].default]


def do_episodio(pasta: Path) -> dict:
    """O `visual` com que nascem os cortes de um episódio pedido com `fazer --estilo` ou `--formato`. Vazio: vale o do
    canal. `pasta`: a do episódio, ou a de um corte dele."""
    return {**_estilo_do_episodio(pasta), **telas.do_episodio(pasta).no_visual}


def _estilo_do_episodio(pasta: Path) -> dict:
    onde = next((p for p in (Path(pasta), *Path(pasta).parents[:2]) if (p / "fazer.json").is_file()), None)
    if onde is None:
        return {}
    try:
        estilo = json.loads((onde / "fazer.json").read_text("utf-8"))["opcoes"].get("estilo")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
    return {"estilo": estilo} if estilo in ESTILOS else {}


def do_canal() -> Visual:
    from esteira import config

    return resolver(config.atual())


def conferir_do_corte(dados: dict) -> list[str]:
    """Os problemas do `visual` de um corte (montagem.json ou pedido de `refazer`)."""
    problemas = [f"visual.{c} não existe; use {', '.join(CAMPOS_DO_CORTE)}" for c in sorted(set(dados) - set(CAMPOS_DO_CORTE))]
    if "estilo" in dados and dados["estilo"] not in ESTILOS:
        problemas.append(f"visual.estilo precisa ser um destes: {', '.join(ESTILOS)}")
    if "legenda" in dados and dados["legenda"] not in LEGENDAS:
        problemas.append(f"visual.legenda precisa ser um destes: {', '.join(LEGENDAS)}")
    try:
        tela = telas.por_nome(dados["formato"]) if "formato" in dados else VERTICAL  # vazio não vale como 9:16
    except ValueError as erro:
        problemas.append(f"visual.formato: {erro}")
        tela = VERTICAL
    for campo, minimo, maximo in (
            ("altura", tela.altura_minima, tela.altura_maxima), ("tamanho", TAMANHO_MINIMO, TAMANHO_MAXIMO)):
        valor = dados.get(campo, minimo)
        if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
            problemas.append(f"visual.{campo} vai de {minimo} a {maximo}")
    if "queimada" in dados and dados["queimada"] not in QUEIMADAS:
        problemas.append(f"visual.queimada precisa ser um destes: {', '.join(QUEIMADAS)}")
    if not isinstance(dados.get("gancho", True), bool):
        problemas.append("visual.gancho precisa ser true ou false")
    if not isinstance(dados.get("gancho_texto", ""), str):
        problemas.append("visual.gancho_texto precisa ser um texto")
    return problemas
