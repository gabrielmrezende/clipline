"""A timeline do Estúdio (`linha.json`): o que aparece e o que se ouve em cada quadro.

O tempo da timeline é contado em quadros inteiros e o do arquivo de origem em microssegundos inteiros: não há segundo
quebrado para arredondar, e imagem e som nunca se afastam. As medidas na tela são frações da largura e da altura
(0 a 1), então a mesma timeline serve de base para outro formato.

Editar é gravar uma decisão aqui. O arquivo da pessoa nunca muda.
"""

import hashlib
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

from esteira.caminhos import gravar_atomico

ARQUIVO = "linha.json"
VERSAO = 1
FORMATOS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
QUADROS_POR_SEGUNDO = (24, 25, 30, 50, 60)  # todos dividem 48000: cada quadro tem um número inteiro de amostras de som
TIPOS = ("visual", "texto", "som")
PAPEIS = {
    "visual": ("fundo", "principal", "apoio", "enfeite"),
    "texto": ("legenda", "titulo", "detalhe"),
    "som": ("voz", "musica", "efeito"),
}
ENCAIXES = ("cobrir", "caber", "desfocado")
MOVIMENTOS = ("parado", "aproximar", "afastar", "esquerda", "direita", "subir", "descer", "pulso", "flutuar", "tremor")
TRANSICOES = (
    "corte", "fusao", "esquerda", "direita", "subir", "descer", "zoom", "flash", "cortina", "circulo", "chicote",
)
CURVAS = ("reta", "suave", "sai_rapido", "chega_suave", "mola")
QUEM = ("esteira", "pessoa")
MODOS_DO_TEXTO = ("fixo", "acesa", "uma_a_uma", "acumular", "karaoke")
ANIMACOES_DO_TEXTO = ("nenhuma", "fusao", "subir", "pulo", "mola", "digitar", "revelar", "surgir", "crescer", "carimbo", "desfoque")
ALINHAMENTOS = ("centro", "esquerda", "direita")


class ErroLinha(ValueError):
    """Timeline fora do formato. A mensagem diz o item, o campo e o que é aceito."""


@dataclass(frozen=True)
class Caixa:
    """Um retângulo na tela, em frações da largura e da altura."""

    x: float = 0.0
    y: float = 0.0
    w: float = 1.0
    h: float = 1.0

    def pixels(self, largura: int, altura: int) -> tuple[int, int, int, int]:
        """(x, y, w, h) inteiros. As bordas são arredondadas, e não o tamanho: caixas vizinhas nunca deixam fresta."""
        x0, y0 = round(self.x * largura), round(self.y * altura)
        x1, y1 = round((self.x + self.w) * largura), round((self.y + self.h) * altura)
        return x0, y0, max(1, x1 - x0), max(1, y1 - y0)

    @property
    def cheia(self) -> bool:
        return self.x <= 0 and self.y <= 0 and self.x + self.w >= 1 and self.y + self.h >= 1


TELA = Caixa()


@dataclass(frozen=True)
class Movimento:
    tipo: str = "parado"
    forca: float = 0.08  # quanto da imagem anda ou cresce, do começo ao fim do item
    curva: str = "suave"
    fase: int = 0  # quadros já andados antes deste item: um trecho dividido em dois continua o mesmo movimento
    inteiro: int = 0  # quadros do movimento inteiro; 0: a duração do item


@dataclass(frozen=True)
class Transicao:
    tipo: str = "corte"
    duracao: int = 0  # quadros
    curva: str = "sai_rapido"


@dataclass(frozen=True)
class Mascara:
    """Mostra só uma parte da caixa, de `de` a `ate` (frações do eixo), andando entre os quadros `inicio` e
    `inicio + duracao` do item. É a cortina do antes e depois."""

    eixo: str = "x"
    de: float = 0.0
    ate: float = 1.0
    inicio: int = 0
    duracao: int = 0
    curva: str = "suave"
    linha: str = ""  # cor da linha na borda; vazio: sem linha


@dataclass(frozen=True)
class PalavraNaTela:
    texto: str
    quadro: int  # em que quadro do item ela é dita
    ate: int
    destaque: bool = False


@dataclass(frozen=True)
class Prova:
    """De onde veio a decisão: o arquivo e o trecho que a sustentam."""

    arquivo: str = ""
    de_us: int = 0
    ate_us: int = 0
    trecho: str = ""  # a fala ou a medida, em poucas palavras


@dataclass(frozen=True)
class Item:
    id: str
    inicio: int
    duracao: int
    quem: str = "esteira"
    trava: bool = False  # travado: a proposta nova não mexe nele
    motivo: str = ""
    prova: Prova | None = None

    @property
    def fim(self) -> int:
        return self.inicio + self.duracao


@dataclass(frozen=True)
class Visual(Item):
    arquivo: str = ""  # relativo à pasta do projeto; vazio: `cor_lisa`
    cor_lisa: str = ""  # "#rrggbb" (ou "#rrggbbaa"); "#a,#b": degradê de cima para baixo; "#a,#b,redondo": do meio para fora; há também "mancha" e "de_lado", em `compor._lisa`
    entrada_us: int = 0  # em que ponto do arquivo o item começa
    velocidade: float = 1.0
    repetir: bool = False
    caixa: Caixa = TELA
    vem_de: Caixa | None = None  # a caixa em que ele estava: anda dela até `caixa` nos primeiros `vem_em` quadros
    vem_em: int = 0
    encaixe: str = "cobrir"
    foco: tuple[tuple[int, float, float], ...] = ((0, 0.5, 0.5),)  # (quadro do item, x, y); negativo: antes dele
    zoom: float = 1.0
    giro: float = 0.0  # graus
    movimento: Movimento = Movimento()
    cor: str = ""  # tratamento de cor.py
    forca_da_cor: float = 1.0
    opacidade: float = 1.0
    raio: float = 0.0  # canto arredondado, em fração do menor lado da tela
    sombra: float = 0.0
    entrada: Transicao = Transicao()
    saida: Transicao = Transicao()
    mascara: Mascara | None = None
    volume_db: float | None = None  # o som do próprio vídeo; None: mudo
    cresce_na_batida: tuple[int, ...] = ()  # quadros do item em que a imagem dá um pulso


@dataclass(frozen=True)
class Texto(Item):
    texto: str = ""
    estilo: str = "impacto"  # letreiro.ESTILOS
    caixa: Caixa = Caixa(0.08, 0.62, 0.84, 0.16)
    alinhar: str = "centro"
    tamanho: float = 0.0  # altura da letra em fração do menor lado da tela; 0: o do estilo
    cor: str = ""
    cor_de_destaque: str = ""
    fundo: str = ""
    maiusculas: bool | None = None
    modo: str = "fixo"
    palavras: tuple[PalavraNaTela, ...] = ()
    entrada: str = "fusao"
    saida: str = "fusao"
    giro: float = 0.0
    esticada: float = 1.0  # a altura da letra vezes isto, com a mesma largura
    vazado: bool = False  # só o contorno da letra
    movimento: Movimento = Movimento()
    ancora: tuple[float, ...] = ()  # o ponto da tela que fica parado no movimento; vazio: o meio da caixa


@dataclass(frozen=True)
class Som(Item):
    arquivo: str = ""
    entrada_us: int = 0
    velocidade: float = 1.0
    volume_db: float = 0.0
    sobe: int = 0  # quadros de entrada suave
    desce: int = 0
    repetir: bool = False
    abaixa_na_fala: float = 0.0  # quantos dB desce enquanto alguém fala


CLASSES = {"visual": Visual, "texto": Texto, "som": Som}


@dataclass(frozen=True)
class Trilha:
    id: str
    tipo: str
    papel: str
    itens: tuple[Item, ...] = ()
    nome: str = ""
    calada: bool = False  # o som dela não entra na mistura
    escondida: bool = False  # a imagem e o texto dela não aparecem
    trancada: bool = False  # nada nela muda até a pessoa destrancar


MARCAS_DA_TRILHA = ("calada", "escondida", "trancada")


@dataclass(frozen=True)
class Linha:
    largura: int = 1080
    altura: int = 1920
    fps: int = 30
    duracao: int = 0  # quadros
    fundo: str = "#0f1014"
    fonte: str = ""  # a letra do vídeo inteiro (meus.py); vazio: a de cada estilo
    trilhas: tuple[Trilha, ...] = ()  # de baixo para cima
    skill: str = ""
    preset: str = ""
    lufs: float = -14.0
    notas: tuple[str, ...] = field(default=())  # o que a proposta quer dizer à pessoa, em frases prontas

    @property
    def segundos(self) -> float:
        return self.duracao / self.fps

    def itens(self, tipo: str = "") -> Iterator[tuple[Trilha, Item]]:
        for trilha in self.trilhas:
            if not tipo or trilha.tipo == tipo:
                for item in trilha.itens:
                    yield trilha, item

    def como_aparece(self) -> "Linha":
        """A linha sem o que está calado ou escondido: é ela que vira vídeo."""
        if not any(t.calada or t.escondida for t in self.trilhas):
            return self
        trilhas = []
        for t in self.trilhas:
            if t.escondida and t.tipo != "som":  # quem esconde a imagem ainda ouve o som dela, se não a calou
                if t.tipo == "visual" and not t.calada and (sons := _so_o_som(t)):
                    trilhas.append(Trilha(f"som-de-{t.id}", "som", "voz", sons))
                continue
            if t.calada and t.tipo == "som":
                continue
            if t.calada and t.tipo == "visual":
                t = replace(t, itens=tuple(replace(i, volume_db=None) for i in t.itens))
            trilhas.append(t)
        return replace(self, trilhas=tuple(trilhas))

    def achar(self, identificador: str) -> tuple[Trilha, Item] | None:
        return next(((t, i) for t, i in self.itens() if i.id == identificador), None)

    def com_trilha(self, trilha: Trilha) -> "Linha":
        """A linha com `trilha` no lugar da que tem o mesmo id ou, se não houver, por cima das outras."""
        if any(t.id == trilha.id for t in self.trilhas):
            return replace(self, trilhas=tuple(trilha if t.id == trilha.id else t for t in self.trilhas))
        return replace(self, trilhas=(*self.trilhas, trilha))


def _so_o_som(trilha: Trilha) -> tuple[Item, ...]:
    return tuple(Som(f"som-{i.id}", i.inicio, i.duracao, arquivo=i.arquivo, entrada_us=i.entrada_us, velocidade=i.velocidade,
                     volume_db=i.volume_db)
                 for i in trilha.itens if isinstance(i, Visual) and i.arquivo and i.volume_db is not None)


def quadros(segundos: float, fps: int) -> int:
    return round(segundos * fps)


def micros(segundos: float) -> int:
    return round(segundos * 1_000_000)


# --- gravar e ler -----------------------------------------------------------------------------------------------


def _para_dado(valor):
    if hasattr(valor, "__dataclass_fields__"):
        return como_dict(valor)
    if isinstance(valor, tuple):
        return [_para_dado(v) for v in valor]
    if isinstance(valor, float) and valor.is_integer():  # 10.0 e 10 são o mesmo número: o arquivo sai sempre igual
        return int(valor)
    return valor


def como_dict(objeto) -> dict:
    """Só o que difere do padrão: o arquivo fica curto e legível, e uma chave nova não muda os antigos."""
    dados = {}
    for campo in fields(objeto):
        valor = getattr(objeto, campo.name)
        if campo.name in ("id", "inicio", "duracao", "tipo", "papel", "largura", "altura", "fps") or valor != campo.default:
            dados[campo.name] = _para_dado(valor)
    return dados


def para_json(linha: Linha) -> str:
    return json.dumps({"versao": VERSAO, **como_dict(linha)}, ensure_ascii=False, indent=1) + "\n"


def _numero(valor, onde: str, inteiro: bool = False, minimo: float | None = None, maximo: float | None = None):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor != valor or abs(valor) == float("inf"):
        raise ErroLinha(f"{onde}: precisa ser um número")
    if inteiro and valor != int(valor):
        raise ErroLinha(f"{onde}: precisa ser um número inteiro")
    if minimo is not None and valor < minimo or maximo is not None and valor > maximo:
        faixa = f"de {minimo:g} a {maximo:g}" if minimo is not None and maximo is not None else \
            f"a partir de {minimo:g}" if minimo is not None else f"até {maximo:g}"
        raise ErroLinha(f"{onde}: fora do limite ({faixa})")
    return int(valor) if inteiro else float(valor)


def _um_de(valor, aceitos, onde: str) -> str:
    if valor not in aceitos:
        raise ErroLinha(f"{onde}: use um destes: {', '.join(aceitos)}")
    return valor


def _objeto(valor, onde: str) -> Mapping:
    if not isinstance(valor, Mapping):
        raise ErroLinha(f"{onde}: precisa ser um objeto")
    return valor


# Limites dos campos numéricos: (inteiro, mínimo, máximo).
_LIMITES: dict[str, tuple[bool, float | None, float | None]] = {
    "inicio": (True, 0, None), "duracao": (True, 0, None), "entrada_us": (True, 0, None), "velocidade": (False, 0.1, 8),
    "zoom": (False, 0.2, 8), "giro": (False, -360, 360), "forca": (False, 0, 1), "forca_da_cor": (False, 0, 1),
    "opacidade": (False, 0, 1), "raio": (False, 0, 0.5), "sombra": (False, 0, 1), "tamanho": (False, 0, 1),
    "esticada": (False, 0.3, 4),
    "volume_db": (False, -60, 24), "sobe": (True, 0, None), "desce": (True, 0, None), "abaixa_na_fala": (False, 0, 40),
    "fase": (True, 0, None), "inteiro": (True, 0, None), "vem_em": (True, 0, None), "de": (False, 0, 1), "ate": (False, 0, None),
    "quadro": (True, 0, None), "de_us": (True, 0, None),
    "ate_us": (True, 0, None), "x": (False, -2, 3), "y": (False, -2, 3), "w": (False, 0.001, 4), "h": (False, 0.001, 4),
}
_ESCOLHAS = {
    "encaixe": ENCAIXES, "curva": CURVAS, "quem": QUEM, "alinhar": ALINHAMENTOS, "modo": MODOS_DO_TEXTO, "eixo": ("x", "y"),
}
_COMPOSTOS = {"caixa": Caixa, "vem_de": Caixa, "movimento": Movimento, "mascara": Mascara, "prova": Prova}


def _campo(classe, nome: str, valor, onde: str):
    if nome in _COMPOSTOS:
        return None if valor is None else _montar(_COMPOSTOS[nome], valor, onde)
    if nome in ("entrada", "saida"):
        if classe is Texto:
            return _um_de(valor, ANIMACOES_DO_TEXTO, onde)
        return _montar(Transicao, valor, onde)
    if nome == "tipo":
        return _um_de(valor, MOVIMENTOS if classe is Movimento else TRANSICOES, onde)
    if nome == "volume_db" and valor is None and classe is Visual:
        return None
    if nome == "maiusculas" and valor is None:
        return None
    if nome == "duracao" and issubclass(classe, Item):
        return _numero(valor, onde, True, 1)
    if nome == "ate" and classe is PalavraNaTela:
        return _numero(valor, onde, True, 0)
    if nome == "ate" and classe is Mascara:
        return _numero(valor, onde, False, 0, 1)
    if nome in _LIMITES:
        return _numero(valor, onde, *_LIMITES[nome])
    if nome in _ESCOLHAS:
        return _um_de(valor, _ESCOLHAS[nome], onde)
    if nome == "foco":
        if not isinstance(valor, (list, tuple)) or not valor or not all(isinstance(p, (list, tuple)) and len(p) == 3 for p in valor):
            raise ErroLinha(f"{onde}: precisa ser uma lista de [quadro, x, y]")
        pontos = tuple((_numero(q, onde, True), _numero(x, onde, False, 0, 1), _numero(y, onde, False, 0, 1))
                       for q, x, y in valor)
        if [p[0] for p in pontos] != sorted({p[0] for p in pontos}):
            raise ErroLinha(f"{onde}: os quadros precisam estar em ordem, sem repetir")
        return pontos
    if nome == "ancora":
        if not isinstance(valor, (list, tuple)) or len(valor) not in (0, 2):
            raise ErroLinha(f"{onde}: precisa ser [x, y] ou []")
        return tuple(_numero(v, onde, False, -2, 3) for v in valor)
    if nome == "cresce_na_batida":
        if not isinstance(valor, (list, tuple)):
            raise ErroLinha(f"{onde}: precisa ser uma lista de quadros")
        return tuple(_numero(q, onde, True, 0) for q in valor)
    if nome == "palavras":
        if not isinstance(valor, (list, tuple)):
            raise ErroLinha(f"{onde}: precisa ser uma lista")
        return tuple(_montar(PalavraNaTela, p, f"{onde}[{i}]") for i, p in enumerate(valor))
    if nome in ("trava", "repetir", "destaque", "maiusculas", "vazado"):
        if not isinstance(valor, bool):
            raise ErroLinha(f"{onde}: precisa ser true ou false")
        return valor
    if not isinstance(valor, str):
        raise ErroLinha(f"{onde}: precisa ser um texto")
    return valor


def _montar(classe, dados, onde: str):
    dados = _objeto(dados, onde)
    aceitos = {c.name for c in fields(classe)}
    estranhos = sorted(set(dados) - aceitos)
    if estranhos:
        raise ErroLinha(f"{onde}.{estranhos[0]}: campo desconhecido; aceitos: {', '.join(sorted(aceitos))}")
    valores = {nome: _campo(classe, nome, valor, f"{onde}.{nome}") for nome, valor in dados.items()}
    try:
        return classe(**valores)
    except TypeError as erro:
        raise ErroLinha(f"{onde}: falta um campo obrigatório ({erro})") from None


def montar_item(tipo: str, dados: Mapping, onde: str = "item") -> Item:
    """Um item conferido, a partir do que veio do JSON, do painel ou do agente."""
    return _montar(CLASSES[_um_de(tipo, TIPOS, onde)], dados, onde)


# Cada versão antiga vira a seguinte: {1: função que recebe a versão 1 e devolve a 2}.
CONVERSOES: dict[int, object] = {}


def de_dict(dados: Mapping) -> Linha:
    dados = dict(_objeto(dados, ARQUIVO))
    versao = dados.pop("versao", None)
    if not isinstance(versao, int) or isinstance(versao, bool) or versao < 1:
        raise ErroLinha("versao: falta o número da versão")
    if versao > VERSAO:
        raise ErroLinha(f"versao: este projeto foi feito num Clipline mais novo (formato {versao}). Atualize o programa.")
    while versao < VERSAO:
        dados = CONVERSOES[versao](dados)
        versao += 1
    aceitos = {c.name for c in fields(Linha)}
    if estranhos := sorted(set(dados) - aceitos):
        raise ErroLinha(f"{estranhos[0]}: campo desconhecido; aceitos: {', '.join(sorted(aceitos))}")
    trilhas = []
    for i, bruta in enumerate(dados.get("trilhas", [])):
        onde = f"trilhas[{i}]"
        bruta = _objeto(bruta, onde)
        tipo = _um_de(bruta.get("tipo"), TIPOS, f"{onde}.tipo")
        papel = _um_de(bruta.get("papel"), PAPEIS[tipo], f"{onde}.papel")
        itens = tuple(montar_item(tipo, item, f"{onde}.itens[{k}]") for k, item in enumerate(bruta.get("itens", [])))
        marcas = {nome: _sim_nao(bruta.get(nome, False), f"{onde}.{nome}") for nome in MARCAS_DA_TRILHA}
        trilhas.append(Trilha(str(bruta.get("id") or f"{papel}-{i}"), tipo, papel, itens, str(bruta.get("nome") or ""), **marcas))
    linha = Linha(
        largura=_numero(dados.get("largura", 1080), "largura", True, 16, 3840),
        altura=_numero(dados.get("altura", 1920), "altura", True, 16, 3840),
        fps=_numero(dados.get("fps", 30), "fps", True), duracao=_numero(dados.get("duracao", 0), "duracao", True, 0),
        fundo=str(dados.get("fundo", Linha.fundo)), fonte=str(dados.get("fonte", "")), trilhas=tuple(trilhas), skill=str(dados.get("skill", "")),
        preset=str(dados.get("preset", "")), lufs=_numero(dados.get("lufs", -14.0), "lufs", False, -40, -5),
        notas=tuple(str(n) for n in dados.get("notas", [])),
    )
    if linha.fps not in QUADROS_POR_SEGUNDO:
        raise ErroLinha(f"fps: use um destes: {', '.join(map(str, QUADROS_POR_SEGUNDO))}")
    if linha.largura % 2 or linha.altura % 2:
        raise ErroLinha("largura e altura precisam ser pares")
    vistos: set[str] = set()
    for _, item in linha.itens():
        if not item.id or item.id in vistos:
            raise ErroLinha(f"id repetido ou vazio: {item.id!r}")
        vistos.add(item.id)
    return linha


def _sim_nao(valor, onde: str) -> bool:
    if not isinstance(valor, bool):
        raise ErroLinha(f"{onde}: precisa ser true ou false")
    return valor


def impressao(linha: Linha) -> str:
    """A digital da edição: só muda quando o vídeo muda. Motivo, prova e avisos ficam de fora."""
    dados = como_dict(linha)
    dados.pop("notas", None)
    for trilha in dados.get("trilhas", []):
        trilha.pop("trancada", None)
        for item in trilha.get("itens", []):
            for campo in ("motivo", "prova", "quem", "trava"):
                item.pop(campo, None)
    return hashlib.sha256(json.dumps(dados, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def ler(arquivo: Path) -> Linha:
    try:
        dados = json.loads(Path(arquivo).read_text("utf-8"))
    except FileNotFoundError:
        raise ErroLinha(f"não achei {arquivo}") from None
    except (OSError, ValueError) as erro:
        raise ErroLinha(f"{Path(arquivo).name} está ilegível: {erro}") from None
    return de_dict(dados)


def gravar(linha: Linha, arquivo: Path) -> None:
    gravar_atomico(Path(arquivo), para_json(linha), newline="\n")
