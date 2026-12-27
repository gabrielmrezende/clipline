"""O que sobra das fotos antes de alguém olhar: sem logotipo, mapa e documento, sem repetida, as melhores na frente."""

import re
from dataclasses import dataclass, replace
from pathlib import Path

from esteira.identidade import normalizar, termos
from esteira.wikimedia import Candidata

NA_FOLHA = 9
POR_BAIXAR = 14  # miniaturas baixadas para ficar com NA_FOLHA depois das repetidas e das que não são foto
# Palavras do título ou das categorias que dizem que o arquivo não é uma foto de alguma coisa.
NAO_E_FOTO = re.compile(
    r"\b(logo|logos|logotipo\w*|logotype\w*|wordmark|mapa|mapas|map|maps|locator|bandeira|flag|flags|brasao|"
    r"coat of arms|grafico|graficos|chart|charts|graph|graphs|diagram\w*|infograf\w*|infograph\w*|"
    r"esquema|scan|scans|scanned|digitalizad\w*|"
    r"manuscri\w*|signature|signatures|assinatura|autograph\w*|stamp|stamps|selo|selos|screenshot\w*|captura de tela|"
    r"poster|posters|cartaz|cartazes|icon|icons|icone|svg|coin|coins|moeda|moedas|cedula|banknote\w*|book cover\w*|"
    r"capa|title page|book|books|newspaper\w*|jornal|patch|patches|insignia\w*|emblem\w*|caricatur\w*|cartoon\w*|"
    r"drawing\w*|desenho\w*|illustration\w*|ilustrac\w*|painting\w*|pintura\w*|engraving\w*|"
    r"bust|busto|statue\w*|estatua\w*|"
    r"sculptur\w*|escultura\w*|plaque\w*|placa comemorativa|grave|graves|tumulo|wax|cera|"
    r"qr code|text|texto|document\w*)\b"
)
LADO_DA_ANALISE = 160
CORES_DE_FOTO = 400  # num quadro de 160 px; logotipo e mapa liso ficam bem abaixo
QUASE_BRANCO, PAGINA = 225, 0.5  # metade da imagem quase branca
FUNDO_LISO = 0.55  # parte da imagem com exatamente a mesma cor
DISTANCIA_DE_REPETIDA = 8  # bits diferentes, de 64
ROSTO_DOMINANTE = 1.8  # quantas vezes o maior rosto é maior que o segundo
ROSTOS_GUARDADOS = 6
ROSTO_VISIVEL = 0.10  # altura do rosto, na altura da foto


@dataclass(frozen=True)
class Medidas:
    impressao: int  # dHash de 64 bits
    nitidez: float
    lisa: bool  # poucas cores ou fundo de uma cor só: não é foto
    clara: bool = False  # quase toda branca: página, placa ou gráfico (e, às vezes, um objeto em fundo branco)


def parece_foto(c: Candidata, pedido: str = "") -> bool:
    """Pelo que está escrito. O que o próprio pedido cita ("placa", "mapa") não elimina."""
    pedido = normalizar(pedido)
    return all(achado in pedido for achado in NAO_E_FOTO.findall(normalizar(f"{c.titulo} {c.categorias}")))


def medir(caminho: Path) -> Medidas:
    import cv2
    import numpy as np
    from PIL import Image

    with Image.open(caminho) as aberta:
        foto = aberta.convert("RGB")
    cinza = np.asarray(foto.convert("L").resize((9, 8), Image.Resampling.LANCZOS), dtype=np.int16)
    bits = (cinza[:, 1:] > cinza[:, :-1]).flatten()
    pequena = foto.copy()
    pequena.thumbnail((LADO_DA_ANALISE, LADO_DA_ANALISE), Image.Resampling.NEAREST)
    cores, vezes = np.unique(np.asarray(pequena).reshape(-1, 3), axis=0, return_counts=True)
    lisa = len(cores) < CORES_DE_FOTO or vezes.max() / vezes.sum() > FUNDO_LISO
    foto.thumbnail((500, 500))
    nitidez = float(cv2.Laplacian(np.asarray(foto.convert("L")), cv2.CV_64F).var())
    clara = (np.asarray(pequena).min(axis=2) >= QUASE_BRANCO).mean() > PAGINA
    return Medidas(int("".join("1" if b else "0" for b in bits), 2), nitidez, bool(lisa), bool(clara))


def repetida(a: Medidas, b: Medidas) -> bool:
    return (a.impressao ^ b.impressao).bit_count() <= DISTANCIA_DE_REPETIDA


def nota(c: Candidata, pedido: str, posicao: int, ano: int | None = None) -> float:
    """Quanto vale mostrar esta candidata a quem escolhe. `ano`: a época de que a fala trata, se ela diz."""
    palavras = termos(pedido)
    pontos = {"principal": 1.5, "marcada": 0.8, "categoria": 0.6, "nasa": 0.5, "texto": 0.4}.get(c.fonte, 0.0)
    pontos += 2.0 * len(palavras & termos(f"{c.titulo} {c.descricao}")) / max(1, len(palavras))
    pontos += 0.5 * len(palavras & termos(c.categorias)) / max(1, len(palavras))
    pontos += 0.8 / (1 + posicao / 5)  # a ordem em que o serviço respondeu ainda diz alguma coisa
    pontos += 0.4 if c.destaque else 0.0  # os editores do Commons escolheram como foto boa
    pontos += 0.3 if min(c.largura, c.altura) >= 1600 else 0.0
    pontos += 0.2 if c.altura >= c.largura else 0.0  # a tela é vertical
    da_foto = int(c.data[:4]) if c.data[:4].isdigit() else None
    if ano and da_foto:
        pontos -= min(1.5, 0.1 * abs(ano - da_foto))
    return pontos


def juntar(listas: list[list[Candidata]]) -> list[tuple[int, Candidata]]:
    """Todas as fontes, cada foto uma vez, com a posição que ela tinha na fonte. A prova mais forte vem primeiro."""
    juntas: dict[str, tuple[int, Candidata]] = {}
    for lista in listas:
        for posicao, c in enumerate(lista):
            juntas.setdefault(c.pagina, (posicao, c))
    return list(juntas.values())


def ordenar(listas: list[list[Candidata]], pedido: str, ano: int | None = None) -> list[Candidata]:
    boas = [(posicao, c) for posicao, c in juntar(listas) if parece_foto(c, pedido)]
    return [c for _, c in sorted(((nota(c, pedido, p, ano), c) for p, c in boas), key=lambda n: -n[0])]


def sem_repetidas(candidatas: list[Candidata], minis: list[Path]) -> list[tuple[Candidata, Path]]:
    """Tira as que não são foto e as quase iguais (fica a de nota maior). As que parecem página vão para o fim."""
    ficam: list[tuple[Candidata, Path, Medidas]] = []
    for c, mini in zip(candidatas, minis):
        try:
            medidas = medir(mini)
        except (OSError, ValueError):  # miniatura quebrada
            continue
        if not medidas.lisa and not any(repetida(medidas, m) for _, _, m in ficam):
            ficam.append((c, mini, medidas))
    ficam.sort(key=lambda f: f[2].clara)
    return [(replace(c, nitidez=round(m.nitidez)), mini) for c, mini, m in ficam]


def rostos_da_foto(mini: Path, detector) -> list[tuple[float, float, float, float]]:
    """As caixas dos rostos (x, y, largura, altura, de 0 a 1), do maior para o menor. Só acha; não diz de quem são."""
    import numpy as np
    from PIL import Image

    with Image.open(mini) as aberta:
        foto = aberta.convert("RGB")
    caixas = [caixa for caixa, *_ in detector(np.asarray(foto))]
    largura, altura = foto.size
    return sorted(
        ((x / largura, y / altura, w / largura, h / altura) for x, y, w, h in caixas), key=lambda c: -c[2] * c[3]
    )


def uma_pessoa_so(rostos: list[tuple[float, float, float, float]]) -> bool:
    """Num grupo, a fonte diz que a pessoa está ali, mas não qual delas é; adivinhar pelo rosto não pode."""
    if len(rostos) < 2:
        return True
    (_, _, l1, a1), (_, _, l2, a2) = rostos[:2]
    return l1 * a1 >= ROSTO_DOMINANTE * l2 * a2
