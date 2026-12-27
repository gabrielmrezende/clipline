"""Desenha a miniatura de cada Skill do Estúdio (`estudio/skills/<id>/miniatura.webp`), com o mesmo motor que faz os vídeos.

São ilustrações feitas de formas: nenhuma foto, nenhuma pessoa, nenhuma palavra que precise de tradução.
Uso: python scripts/miniaturas_do_estudio.py [skill ...]"""

import sys
import tempfile
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from esteira.estudio import registro, renderizar  # noqa: E402
from esteira.estudio.linha import Caixa, Linha, Texto, Trilha, Visual  # noqa: E402

L, A = 360, 640
PELE, PELE_2, CABELO, ROUPA, ROUPA_2 = "#E9B48E", "#8D5A3C", "#2A1E1A", "#F4F1EA", "#E4572E"


class Folha:
    def __init__(self, fundo: str):
        self.itens: list[Visual | Texto] = [Visual("fundo", 0, 1, cor_lisa=fundo)]

    def forma(self, cor: str, x: float, y: float, w: float, h: float, canto: float = 0, giro: float = 0, opacidade: float = 1.0, sombra: float = 0):
        """Em pixels de 360x640."""
        self.itens.append(Visual(f"f{len(self.itens)}", 0, 1, cor_lisa=cor, caixa=Caixa(x / L, y / A, w / L, h / A), raio=min(canto, w / 2, h / 2) / L,
                                 giro=giro, opacidade=opacidade, sombra=sombra))
        return self

    def bola(self, cor: str, x: float, y: float, r: float, **mais):
        return self.forma(cor, x - r, y - r, 2 * r, 2 * r, r, **mais)

    def letra(self, texto: str, x: float, y: float, w: float, h: float, corpo: float, estilo: str = "titulo", cor: str = "#FFFFFF", giro: float = 0):
        self.itens.append(Texto(f"t{len(self.itens)}", 0, 1, texto=texto, estilo=estilo, caixa=Caixa(x / L, y / A, w / L, h / A), tamanho=corpo / L, cor=cor,
                                giro=giro, entrada="nenhuma", saida="nenhuma"))
        return self

    def pessoa(self, x: float, y: float, k: float = 1.0, pele: str = PELE, cabelo: str = CABELO, roupa: str = ROUPA):
        """Um busto: ombros, pescoço, cabelo e rosto. (x, y) é o meio do rosto."""
        self.forma(roupa, x - 105 * k, y + 88 * k, 210 * k, 260 * k, 78 * k)
        self.forma(pele, x - 24 * k, y + 40 * k, 48 * k, 72 * k, 22 * k)
        self.bola(cabelo, x, y - 14 * k, 66 * k)
        return self.forma(pele, x - 48 * k, y - 50 * k, 96 * k, 122 * k, 46 * k)

    def legenda(self, y: float, larguras: list[float], acesa: int, cor: str, alto: float = 26):
        """Uma linha de legenda: um traço por palavra, com a falada acesa."""
        x = (L - sum(larguras) - 9 * (len(larguras) - 1)) / 2
        for n, w in enumerate(larguras):
            self.forma(cor if n == acesa else "#FFFFFF", x, y, w, alto, 7)
            x += w + 9
        return self

    def paisagem(self, x: float, y: float, w: float, h: float, ceu: str, sol: str, monte: str, chao: str, canto: float = 0):
        self.forma(ceu, x, y, w, h, canto)
        self.bola(sol, x + w * 0.68, y + h * 0.40, min(w, h) * 0.13)
        self.forma(monte, x, y + h * 0.58, w, h * 0.42, canto)
        return self.forma(chao, x, y + h * 0.76, w, h * 0.24, canto)


def fala() -> Folha:
    return Folha("#2B3A67,#141B33").pessoa(180, 235, 1.25, roupa="#4C6BD6").legenda(452, [92, 58, 104], 1, "#FFE500", 32).legenda(494, [70, 128], 9, "#FFE500", 32)


def cortes() -> Folha:
    f = Folha("#16213D,#0C1224").forma("#25345E", 24, 56, 312, 176, 14)
    f.pessoa(110, 126, 0.42).pessoa(250, 126, 0.42, PELE_2, "#101010", ROUPA_2).forma("#16213D", 0, 232, 360, 60)
    for n, (pele, roupa) in enumerate(((PELE, ROUPA), (PELE_2, ROUPA_2), (PELE, ROUPA))):
        x = 24 + n * 108
        f.forma("#33477F", x, 330, 96, 171, 12).pessoa(x + 48, 392, 0.42, pele, CABELO, roupa)
        f.forma("#0C1224", x - 6, 501, 108, 60).forma("#FFE500" if n == 1 else "#FFFFFF", x + 20, 470, 56, 13, 4)
    return f


def vitrine() -> Folha:
    f = Folha("#F7C8B4,#EE8F6B").bola("#FBE3D6", 180, 285, 142)
    f.forma("#1E3D36", 128, 190, 104, 218, 26, sombra=0.5).forma("#14302A", 154, 142, 52, 58, 10).forma("#F4F1EA", 128, 266, 104, 78)
    f.forma("#EE8F6B", 148, 288, 64, 9, 4).forma("#1E3D36", 160, 308, 40, 7, 3)
    return f.forma("#1B1B1F", 78, 468, 204, 74, 37).letra("49,90", 78, 468, 204, 74, 42)


def anuncio() -> Folha:
    f = Folha("#D9E7DC,#A9C7B2").pessoa(150, 230, 1.15, PELE_2, "#1B1412", "#2F6B4F")
    f.forma(PELE_2, 232, 330, 58, 74, 26).forma("#F2C14E", 236, 226, 56, 122, 14, sombra=0.4).forma("#FFFFFF", 236, 268, 56, 38)
    f.legenda(462, [84, 120], 1, "#1F6BFF", 32)
    return f.forma("#1F6BFF", 70, 516, 220, 58, 29).forma("#FFFFFF", 126, 540, 108, 10, 5)


def cinema() -> Folha:
    f = Folha("#0A0A0C").paisagem(0, 92, 360, 456, "#F0A868,#7A3B4E", "#FFE3B0", "#4A2740", "#23131F")
    return f.forma("#0A0A0C", 0, 0, 360, 92).forma("#0A0A0C", 0, 548, 360, 92).forma("#FFFFFF", 116, 470, 128, 4).forma("#FFFFFF", 146, 488, 68, 4, opacidade=0.7)


def sem_rosto() -> Folha:
    f = Folha("#10243E,#0A1728").paisagem(36, 84, 288, 300, "#7FB7D6,#CDE6EE", "#FFF3C9", "#3F7D6B", "#27564A", 18)
    for n, h in enumerate((18, 34, 58, 40, 74, 52, 86, 46, 64, 30, 48, 22)):  # a voz
        f.forma("#FFC247", 64 + n * 20, 446 - h / 2, 10, h, 5)
    return f.legenda(512, [66, 96, 74], 1, "#FFC247", 24)


def tipografia() -> Folha:
    f = Folha("#FF4B2E").letra("3", 8, 40, 170, 230, 230, "cartaz", "#1A0B08").letra("2", 176, 70, 100, 150, 130, "cartaz", "#FFFFFF")
    f.letra("1", 268, 96, 70, 100, 80, "cartaz", "#1A0B08")
    return f.forma("#1A0B08", 0, 300, 360, 176).letra("100%", 6, 300, 348, 176, 150, "cartaz", "#FFFFFF").forma("#FFFFFF", 40, 516, 280, 16, 8, giro=-2)


def dividida() -> Folha:
    f = Folha("#14181F").forma("#3C6E8F", 0, 0, 360, 316)
    f.forma("#27506B", 40, 60, 280, 190, 14).forma("#FFFFFF", 158, 118, 44, 74, 10)
    return f.forma("#8C3B52", 0, 324, 360, 316).pessoa(180, 446, 0.86).forma("#14181F", 0, 316, 360, 8).legenda(298, [80, 112], 0, "#FFE500", 40)


def historia() -> Folha:
    f = Folha("#1B2036,#05060C").bola("#D8E1F0", 262, 128, 40)
    f.forma("#0B0E1A", 92, 246, 176, 330, 6).forma("#F6C667", 134, 296, 92, 280, 4).forma("#05060C", 0, 560, 360, 80)
    return f.forma("#05060C", 160, 404, 40, 160, 18).bola("#05060C", 180, 388, 20).forma("#D8E1F0", 140, 592, 80, 6, 3)


def antes_e_depois() -> Folha:
    f = Folha("#8B8D90")
    f.forma("#6F7174", 0, 420, 360, 220).forma("#5E5F62", 40, 330, 280, 130, 14).forma("#747679", 60, 180, 90, 110, 4, giro=-4)
    f.forma("#F3DFC4", 180, 0, 180, 640).forma("#C98F5E", 180, 420, 180, 220).forma("#2F7D6E", 180, 330, 140, 130, 14).forma("#2F7D6E", 180, 330, 40, 130)
    f.forma("#FFFFFF", 214, 180, 90, 110, 4).bola("#E4572E", 259, 235, 26)
    return f.forma("#FFFFFF", 176, 0, 8, 640).bola("#FFFFFF", 180, 320, 30, sombra=0.4).forma("#1B1B1F", 166, 311, 9, 18, 4).forma("#1B1B1F", 185, 311, 9, 18, 4)


DESENHOS = {
    "fala-com-legenda": fala, "cortes-de-podcast": cortes, "vitrine-de-produto": vitrine, "anuncio-de-criador": anuncio, "cinematografico": cinema,
    "sem-rosto": sem_rosto, "tipografia-animada": tipografia, "tela-dividida": dividida, "historia": historia, "antes-e-depois": antes_e_depois,
}


def main(pedidas: list[str]) -> None:
    with tempfile.TemporaryDirectory() as pasta:
        for skill in pedidas or DESENHOS:
            itens = DESENHOS[skill]().itens
            trilhas = tuple(Trilha(f"t{n}", "texto" if isinstance(i, Texto) else "visual", "titulo" if isinstance(i, Texto) else "principal", (i,))
                            for n, i in enumerate(itens))
            quadro = renderizar.desenhar(Linha(largura=1080, altura=1920, duracao=1, trilhas=trilhas), Path(pasta), 0, L * 2, A * 2)
            menor = cv2.resize(quadro, (L, A), interpolation=cv2.INTER_AREA)
            certo, dados = cv2.imencode(".webp", menor, [cv2.IMWRITE_WEBP_QUALITY, 88])
            if not certo:
                raise SystemExit(f"não consegui gravar {skill}")
            destino = registro.PASTA / skill / "miniatura.webp"
            destino.write_bytes(dados.tobytes())
            print(f"{destino} ({len(dados) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1:])
