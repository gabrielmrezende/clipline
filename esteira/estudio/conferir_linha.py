"""O que uma timeline tem de errado, antes de gastar tempo montando: arquivo que falta, trecho além do fim da gravação,
itens que se atropelam, texto fora da área livre e pedaço sem imagem. Cada problema diz o item e o que fazer."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from esteira.estudio.linha import Caixa, Linha, Som, Texto, Trilha, Visual

ERRO, AVISO = "erro", "aviso"
FOLGA_DO_FIM_US = 60_000  # um quadro e pouco: a duração escrita no arquivo passa um pouco da do último quadro
MAXIMO_DE_MINUTOS = 20

# O que TikTok, Reels e Shorts não cobrem com botão, nome e legenda do post: (x, y, x final, y final), em frações.
AREAS_LIVRES = {
    "em pé": (0.06, 0.10, 0.94, 0.79),
    "retrato": (0.05, 0.05, 0.95, 0.95),  # 4:5, no feed: os botões ficam embaixo da imagem, e não em cima dela
    "deitado": (0.04, 0.05, 0.96, 0.95),
    "quadrado": (0.05, 0.05, 0.95, 0.95),
}


@dataclass(frozen=True)
class Problema:
    nivel: str
    item: str
    mensagem: str

    def __str__(self) -> str:
        return f"{self.item}: {self.mensagem}" if self.item else self.mensagem


def orientacao(linha: Linha) -> str:
    return forma(linha.largura, linha.altura)


def forma(largura: int, altura: int) -> str:
    """O nome da tela em `AREAS_LIVRES`."""
    proporcao = largura / altura
    return "em pé" if proporcao < 0.7 else "retrato" if proporcao < 0.9 else "deitado" if proporcao > 1.1 else "quadrado"


def area_livre(linha: Linha) -> tuple[float, float, float, float]:
    return AREAS_LIVRES[orientacao(linha)]


def _arquivos(linha: Linha, pasta: Path, duracoes: Mapping[str, float]) -> list[Problema]:
    problemas = []
    raiz = Path(pasta).resolve()
    for _, item in linha.itens():
        if isinstance(item, Texto):
            continue
        if not item.arquivo:
            if isinstance(item, Som) or not item.cor_lisa:
                problemas.append(Problema(ERRO, item.id, "falta o arquivo"))
            continue
        caminho = (raiz / item.arquivo).resolve()
        if not caminho.is_relative_to(raiz):
            problemas.append(Problema(ERRO, item.id, f"o arquivo precisa estar na pasta do projeto: {item.arquivo}"))
            continue
        if not caminho.is_file():
            problemas.append(Problema(ERRO, item.id, f"não achei o arquivo {item.arquivo}"))
            continue
        tempo = duracoes.get(item.arquivo)
        if tempo is None or item.repetir:  # imagem parada, ou repete quando acaba
            continue
        fim_us = item.entrada_us + round(item.duracao / linha.fps * item.velocidade * 1_000_000)
        if fim_us > tempo * 1_000_000 + FOLGA_DO_FIM_US:
            sobra = (fim_us / 1_000_000 - tempo) / item.velocidade
            problemas.append(Problema(ERRO, item.id, f"passa {sobra:.1f} s do fim de {item.arquivo}: encurte ou repita"))
    return problemas


def _atropelos(trilha: Trilha) -> list[Problema]:
    """Na mesma trilha, dois itens só ficam juntos durante a transição de entrada do segundo (ou, no som, a emenda)."""
    problemas = []
    itens = sorted(trilha.itens, key=lambda i: (i.inicio, i.fim))
    for antes, depois in zip(itens, itens[1:]):
        junto = antes.fim - depois.inicio
        if junto <= 0:
            continue
        if isinstance(depois, Visual):
            permitido = depois.entrada.duracao
        elif isinstance(depois, Som):
            permitido = max(depois.sobe, antes.desce)
        else:
            permitido = 0
        if junto > permitido:
            problemas.append(Problema(ERRO, depois.id, f"começa {junto} quadros antes de {antes.id} acabar, na mesma trilha"))
    return problemas


def _caixa_na_tela(item: Texto, linha: Linha) -> Caixa:
    """A caixa do texto como ela aparece: um texto em pé (girado um quarto de volta) troca largura por altura."""
    if abs(math.sin(math.radians(item.giro))) < 0.7:
        return item.caixa
    c, proporcao = item.caixa, linha.largura / linha.altura
    w, h = c.h / proporcao, c.w * proporcao
    return Caixa(c.x + (c.w - w) / 2, c.y + (c.h - h) / 2, w, h)


def buracos(linha: Linha) -> list[tuple[int, int]]:
    """Os pedaços da timeline em que não há imagem nenhuma nem texto: a tela fica só na cor do fundo."""
    ocupados = sorted((i.inicio, i.fim) for t, i in linha.itens() if t.tipo != "som")
    vazios, ate = [], 0
    for inicio, fim in ocupados:
        if inicio > ate:
            vazios.append((ate, inicio))
        ate = max(ate, fim)
    if ate < linha.duracao:
        vazios.append((ate, linha.duracao))
    return vazios


def conferir(linha: Linha, pasta: Path, duracoes: Mapping[str, float] | None = None) -> list[Problema]:
    """`duracoes`: os segundos de cada vídeo e som, pelo caminho relativo. Sem eles, o fim do arquivo não é conferido."""
    if linha.duracao <= 0:
        return [Problema(ERRO, "", "a timeline está vazia")]
    problemas = []
    if linha.segundos > MAXIMO_DE_MINUTOS * 60:
        problemas.append(Problema(ERRO, "", f"o Estúdio monta até {MAXIMO_DE_MINUTOS} minutos; este vídeo passa disso"))
    for _, item in linha.itens():
        if item.duracao <= 0:
            problemas.append(Problema(ERRO, item.id, "tem duração zero"))
        elif item.fim > linha.duracao:
            problemas.append(Problema(ERRO, item.id, f"passa {item.fim - linha.duracao} quadros do fim do vídeo"))
        if isinstance(item, Visual) and item.entrada.duracao + item.saida.duracao > item.duracao > 0:
            problemas.append(Problema(ERRO, item.id, "as transições duram mais que o item"))
    problemas += _arquivos(linha, pasta, duracoes or {})
    for trilha in linha.trilhas:
        problemas += _atropelos(trilha)
    x0, y0, x1, y1 = area_livre(linha)
    for trilha, item in linha.itens("texto"):
        caixa = _caixa_na_tela(item, linha)
        if caixa.x < 0 or caixa.y < 0 or caixa.x + caixa.w > 1.0001 or caixa.y + caixa.h > 1.0001:
            problemas.append(Problema(ERRO, item.id, "o texto sai da tela"))
        elif trilha.papel != "detalhe" and (caixa.x < x0 - 0.001 or caixa.y < y0 - 0.001
                                            or caixa.x + caixa.w > x1 + 0.001 or caixa.y + caixa.h > y1 + 0.001):
            problemas.append(Problema(AVISO, item.id, "o texto entra na área que os aplicativos cobrem com botões"))
        if not item.texto.strip():
            problemas.append(Problema(ERRO, item.id, "está sem texto"))
        elif item.palavras and "".join("".join(p.texto.split()) for p in item.palavras) != "".join(item.texto.split()):
            problemas.append(Problema(ERRO, item.id, "as palavras marcadas não são as do texto"))
    for de, ate in buracos(linha):
        problemas.append(Problema(ERRO, "", f"sem imagem de {de / linha.fps:.1f} a {ate / linha.fps:.1f} s"))
    return problemas


def erros(problemas: list[Problema]) -> list[Problema]:
    return [p for p in problemas if p.nivel == ERRO]
