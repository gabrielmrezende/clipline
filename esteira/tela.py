"""O tamanho do vídeo pronto: em pé (9:16, o de sempre), deitado (16:9), quadrado (1:1) ou 4:5.

Tudo o que depende da tela mora aqui: onde fica cada metade quando ela se divide, até onde a legenda vai e quanto a letra
diminui. A `Tela` anda junto de quem já passa por toda parte: na `quadro.Fonte`, para o enquadramento, e no
`aparencia.Visual`, para a legenda e o gancho. Não há tela "de agora": o painel monta cortes de tamanhos diferentes ao
mesmo tempo.

O formato fica guardado com o corte, em `visual.formato` do montagem.json e em `formato` do enquadramento.json. Sem a
chave, o corte é 9:16: é como estão todos os que foram feitos antes de ela existir.
"""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Painel:
    """Um pedaço da tela, em pixels, e onde a pessoa fica nele, em frações da altura dele."""

    x: int
    y: int
    largura: int
    altura: int
    olhos: float = 0.38
    queixo: float = 0.8  # o queixo não passa daqui
    rosto: float = 0.32  # altura do rosto que se procura

    @property
    def tamanho(self) -> tuple[int, int]:
        return self.largura, self.altura


@dataclass(frozen=True)
class Tela:
    nome: str
    largura: int
    altura: int
    dupla: tuple[Painel, Painel]  # duas pessoas; a segunda é a que mais fala
    apoio: tuple[Painel, Painel]  # a foto ou o slide, e quem fala
    # Quem fala na tela inteira
    rosto_alvo: float  # altura do rosto que se procura, em fração da tela
    zoom_maximo: float
    rosto_maximo: int  # px; mais perto que isso incomoda
    # A imagem que entra sem corte
    topo_livre: int
    topo_do_quadrado: int
    altura_do_inteiro: int
    cartao: tuple[int, int]  # a capa de um programa em áudio: onde começa e a largura maior
    onda: tuple[int, int]  # largura e altura da onda da voz
    titulo: tuple[int, int, int, int]  # x0, y0, x1, y1 do título de um áudio sem capa
    # Legenda
    letra: float  # tamanho da letra em relação ao do vídeo em pé
    linha: float  # quanto a tela de legenda pode ser mais comprida, em letras
    palavras_a_mais: int
    largura_da_legenda: int
    altura_da_legenda: int  # onde ela começa, do topo
    altura_da_fixa: int  # a do estilo "fixa", o de sempre
    topo_da_legenda: int  # até onde ela sobe para desviar de um texto da imagem
    fim_da_legenda: int  # a última linha termina antes disto
    altura_minima: int
    altura_maxima: int
    area_livre: tuple[int, int, int, int]  # x0, y0, x1, y1 do que nenhum aplicativo cobre
    # Cartão do gancho
    gancho: tuple[int, int]  # entre estes y
    largura_do_gancho: tuple[int, int]  # no alto e perto da legenda
    letra_do_gancho: float
    ao_lado: bool = False  # o cartão cabe do lado de quem fala

    @property
    def proporcao(self) -> float:
        return self.largura / self.altura

    @property
    def tamanho(self) -> tuple[int, int]:
        return self.largura, self.altura

    @property
    def em_pe(self) -> bool:
        """A tela de sempre, com a faixa, o recorte 4:5 e as metades uma em cima da outra."""
        return self.nome == PADRAO

    @property
    def deitada(self) -> bool:
        return self.largura > self.altura

    def reduzida(self, largura_em_pe: int) -> tuple[int, int]:
        """O tamanho de uma miniatura com a mesma área que teria a de um vídeo em pé com `largura_em_pe`."""
        escala = largura_em_pe / VERTICAL.largura * (VERTICAL.largura * VERTICAL.altura / (self.largura * self.altura)) ** 0.5
        return round(self.largura * escala), round(self.altura * escala)

    @property
    def medidas(self) -> dict:
        """O que o painel recebe para desenhar o vídeo na proporção certa."""
        return {"formato": self.nome, "largura": self.largura, "altura": self.altura}

    @property
    def no_visual(self) -> dict:
        """O que entra no `visual` do corte; nada no 9:16, para o arquivo de sempre não mudar."""
        return {} if self.em_pe else {"formato": self.nome}


PADRAO = "9:16"
_DE_CIMA = Painel(0, 0, 1080, 884, 0.43, 0.88)
_DE_BAIXO = Painel(0, 884, 1080, 1036, 0.34, 0.53)
VERTICAL = Tela(
    PADRAO, 1080, 1920, dupla=(_DE_CIMA, _DE_BAIXO), apoio=(_DE_CIMA, _DE_BAIXO),
    rosto_alvo=0.30, zoom_maximo=1.2, rosto_maximo=780,
    topo_livre=460, topo_do_quadrado=190, altura_do_inteiro=1036, cartao=(300, 984), onda=(760, 120), titulo=(100, 400, 980, 860),
    letra=1.0, linha=1.0, palavras_a_mais=0, largura_da_legenda=696, altura_da_legenda=1240, altura_da_fixa=1530,
    topo_da_legenda=460, fim_da_legenda=1440, altura_minima=200, altura_maxima=1700, area_livre=(192, 220, 888, 1440),
    gancho=(230, 450), largura_do_gancho=(900, 696), letra_do_gancho=1.0,
)
_ESQUERDA, _DIREITA = Painel(0, 0, 960, 1080, 0.37, 0.74, 0.30), Painel(960, 0, 960, 1080, 0.37, 0.74, 0.30)
DEITADA = Tela(
    "16:9", 1920, 1080, dupla=(_ESQUERDA, _DIREITA), apoio=(_ESQUERDA, _DIREITA),
    rosto_alvo=0.30, zoom_maximo=1.8, rosto_maximo=600,
    topo_livre=0, topo_do_quadrado=0, altura_do_inteiro=1080, cartao=(70, 1100), onda=(760, 90), titulo=(260, 170, 1660, 560),
    letra=0.72, linha=1.45, palavras_a_mais=3, largura_da_legenda=1240, altura_da_legenda=880, altura_da_fixa=880,
    topo_da_legenda=60, fim_da_legenda=1030, altura_minima=40, altura_maxima=960, area_livre=(96, 54, 1824, 1040),
    gancho=(70, 250), largura_do_gancho=(620, 1000), letra_do_gancho=0.86, ao_lado=True,
)
QUADRADA = Tela(
    "1:1", 1080, 1080,
    dupla=(Painel(0, 0, 540, 1080, 0.37, 0.72, 0.27), Painel(540, 0, 540, 1080, 0.37, 0.72, 0.27)),
    apoio=(Painel(0, 0, 1080, 560), Painel(0, 560, 1080, 520, 0.45, 0.82, 0.35)),
    rosto_alvo=0.32, zoom_maximo=1.7, rosto_maximo=560,
    topo_livre=60, topo_do_quadrado=0, altura_do_inteiro=760, cartao=(60, 860), onda=(620, 90), titulo=(90, 170, 990, 600),
    letra=0.78, linha=1.2, palavras_a_mais=0, largura_da_legenda=900, altura_da_legenda=850, altura_da_fixa=850,
    topo_da_legenda=60, fim_da_legenda=1030, altura_minima=40, altura_maxima=960, area_livre=(54, 54, 1026, 1040),
    gancho=(60, 240), largura_do_gancho=(900, 900), letra_do_gancho=0.84,
)
_DE_CIMA_4X5 = Painel(0, 0, 1080, 650, 0.45, 0.86, 0.36)
_DE_BAIXO_4X5 = Painel(0, 650, 1080, 700, 0.43, 0.76, 0.33)
RETRATO = Tela(
    "4:5", 1080, 1350, dupla=(_DE_CIMA_4X5, _DE_BAIXO_4X5), apoio=(_DE_CIMA_4X5, _DE_BAIXO_4X5),
    rosto_alvo=0.30, zoom_maximo=1.6, rosto_maximo=640,
    topo_livre=90, topo_do_quadrado=40, altura_do_inteiro=940, cartao=(80, 940), onda=(700, 100), titulo=(90, 230, 990, 760),
    letra=0.88, linha=1.08, palavras_a_mais=0, largura_da_legenda=900, altura_da_legenda=1080, altura_da_fixa=1080,
    topo_da_legenda=80, fim_da_legenda=1290, altura_minima=60, altura_maxima=1200, area_livre=(54, 60, 1026, 1296),
    gancho=(80, 280), largura_do_gancho=(920, 900), letra_do_gancho=0.92,
)
FORMATOS = {t.nome: t for t in (VERTICAL, DEITADA, QUADRADA, RETRATO)}
DESCRICOES = {
    "9:16": "em pé, para Shorts, Reels e TikTok", "16:9": "deitado, para o YouTube de sempre", "1:1": "quadrado, para o feed",
    "4:5": "quase em pé, para o feed do Instagram",
}


def por_nome(nome: object) -> Tela:
    """A tela de um formato escrito pela pessoa ou num arquivo. "16x9" e "16/9" também valem."""
    limpo = str(nome).strip().lower().replace("x", ":").replace("/", ":").replace(" ", "")
    if limpo not in FORMATOS:
        raise ValueError(f"formato {nome!r} não existe; use {', '.join(FORMATOS)}")
    return FORMATOS[limpo]


def do_tamanho(largura: int, altura: int) -> Tela:
    """A tela de um vídeo pronto, pelo tamanho dele. Um tamanho que a esteira não faz conta como o de sempre."""
    return next((t for t in FORMATOS.values() if t.tamanho == (largura, altura)), VERTICAL)


def do_visual(visual: dict | None) -> Tela:
    """A tela do `visual` de um corte."""
    return por_nome((visual or {}).get("formato") or PADRAO)


def _ler(arquivo: Path) -> dict | None:
    try:
        dados = json.loads(arquivo.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


def _da_chave(dados: dict | None) -> Tela:
    try:
        return do_visual(dados)
    except (ValueError, AttributeError):
        return VERTICAL


def do_episodio(pasta: Path) -> Tela:
    """A tela dos cortes novos de um episódio: a do pedido (`fazer --formato`) ou a de `[video] formato`. O episódio feito
    antes de haver formato é 9:16, mesmo que o canal mude depois. `pasta`: a do episódio, ou a de um corte dele."""
    from esteira import config

    onde = next((p for p in (Path(pasta), *Path(pasta).parents[:2]) if (p / "fazer.json").is_file()), None)
    if onde is None:
        return por_nome(config.atual().video_formato)
    return _da_chave((_ler(onde / "fazer.json") or {}).get("opcoes"))


def do_corte(destino: Path) -> Tela:
    """A tela de um corte, pela pasta dele. Vale o que está gravado com o corte; o que ainda não foi enquadrado segue o
    episódio."""
    trabalho = Path(destino) / "trabalho"
    if (trabalho / "montagem.json").is_file():
        return _da_chave((_ler(trabalho / "montagem.json") or {}).get("visual"))
    if (trabalho / "enquadramento.json").is_file():
        return _da_chave(_ler(trabalho / "enquadramento.json"))
    return do_episodio(destino)
