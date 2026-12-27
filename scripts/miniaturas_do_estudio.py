"""Monta as miniaturas de cada Skill do Estúdio com fotos de verdade e com o mesmo motor que faz os vídeos.

Cada Skill ganha três momentos da mesma cena, em português e em inglês: `miniatura.webp`, `miniatura-2.webp`, `miniatura-3.webp` e as
mesmas com `.en` antes do `.webp`. O painel mostra a primeira e passa as três quando a pessoa aponta para ela.
As fotos são do StockSnap, em domínio público (CC0), e não ficam no repositório: o script baixa para `.cache/miniaturas`.
Uso: python scripts/miniaturas_do_estudio.py [skill ...]"""

import sys
import urllib.request
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from esteira import caminhos  # noqa: E402
from esteira.estudio import registro, renderizar  # noqa: E402
from esteira.estudio.linha import Caixa, Linha, Mascara, Movimento, PalavraNaTela, Texto, Trilha, Visual  # noqa: E402

FPS, DURACAO = 30, 90
MOMENTOS = (14, 44, 76)  # os quadros que viram imagem
LARGURA, ALTURA = 540, 960
FOTOS = {  # nome curto: código da foto em stocksnap.io
    "microfone_e_fones": "1KWAKXJW1J", "de_frente": "NJCWWNF3FM", "de_lado": "RWVETLWYA7", "de_costas": "YA3HZPUFYL",
    "microfone_dourado": "H3V72OR6KN", "botas": "WPOWZBGDTU", "lago": "49DRZB7NUN", "montanha": "GKXSAHXHOS", "ciclista": "A4DYF4H2G6",
    "noite": "FXI47GZVBZ", "costa": "GWABYFN45M", "microfone_de_estudio": "IQVHQYS3GL",
}
PASTA = caminhos.AUTOMACAO / ".cache" / "miniaturas"


def baixar(nome: str) -> str:
    arquivo = PASTA / f"{FOTOS[nome]}.jpg"
    if not arquivo.exists():
        PASTA.mkdir(parents=True, exist_ok=True)
        pedido = urllib.request.Request(f"https://cdn.stocksnap.io/img-thumbs/960w/{FOTOS[nome]}.jpg", headers={"User-Agent": "clipline"})
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            arquivo.write_bytes(resposta.read())
    return arquivo.name


class Cena:
    def __init__(self) -> None:
        self.trilhas: list[Trilha] = []

    def _por(self, tipo: str, papel: str, item) -> "Cena":
        self.trilhas.append(Trilha(f"t{len(self.trilhas)}", tipo, papel, (item,)))
        return self

    def foto(self, nome: str, x: float = 0, y: float = 0, w: float = 1, h: float = 1, foco: tuple[float, float] = (0.5, 0.5), zoom: float = 1,
             anda: str = "aproximar", forca: float = 0.12, **mais) -> "Cena":
        return self._por("visual", "principal", Visual(f"v{len(self.trilhas)}", 0, DURACAO, arquivo=baixar(nome), caixa=Caixa(x, y, w, h),
                                                       foco=((0, *foco),), zoom=zoom, movimento=Movimento(anda, forca, "reta"), **mais))

    def cor(self, cor: str, x: float = 0, y: float = 0, w: float = 1, h: float = 1, **mais) -> "Cena":
        return self._por("visual", "principal", Visual(f"v{len(self.trilhas)}", 0, DURACAO, cor_lisa=cor, caixa=Caixa(x, y, w, h), **mais))

    def letra(self, texto: str, estilo: str, x: float, y: float, w: float, h: float, tamanho: float = 0, **mais) -> "Cena":
        mais = {"entrada": "nenhuma", "saida": "nenhuma"} | mais
        return self._por("texto", "titulo", Texto(f"x{len(self.trilhas)}", 0, DURACAO, texto=texto, estilo=estilo, caixa=Caixa(x, y, w, h),
                                                  tamanho=tamanho, **mais))

    def legenda(self, texto: str, estilo: str, y: float, h: float = 0.16, x: float = 0.07, w: float = 0.86, modo: str = "acesa", **mais) -> "Cena":
        """A legenda que segue a fala: cada palavra acende na sua vez."""
        ditas = texto.split()
        passo = DURACAO / len(ditas)
        palavras = tuple(PalavraNaTela(p, round(n * passo), round((n + 1) * passo)) for n, p in enumerate(ditas))
        return self.letra(texto, estilo, x, y, w, h, modo=modo, palavras=palavras, **mais)


def fala(t) -> Cena:
    c = Cena().foto("microfone_e_fones", foco=(0.42, 0.45), cor="natural").cor("#00000000,#000000B0", 0, 0.5, 1, 0.5)
    return c.legenda(t("Cada palavra acende na hora certa", "Every word lights up right on time"), "caixa", 0.68, 0.2, tamanho=0.092,
                     cor_de_destaque="#FFE500")


def cortes(t) -> Cena:
    c = Cena().cor("#0E1326,#060812").foto("de_frente", 0.06, 0.07, 0.88, 0.278, anda="parado", raio=0.03)
    c.cor("#FFFFFF33", 0.06, 0.383, 0.88, 0.008, raio=0.01)
    for n, (nome, foco, texto) in enumerate((("de_costas", (0.3, 0.5), t("O começo", "The start")), ("de_frente", (0.5, 0.5), t("A virada", "The turn")),
                                             ("de_lado", (0.66, 0.5), t("O final", "The end")))):
        x = 0.06 + n * 0.3
        cor = ("#FFE500", "#FF5A36", "#35D0A5")[n]
        c.cor(cor, 0.12 + n * 0.29, 0.379, 0.14, 0.016, raio=0.01)
        c.foto(nome, x, 0.45, 0.28, 0.48, foco, forca=0.16, raio=0.03)
        c.letra(texto, "impacto", x, 0.8, 0.28, 0.09, 0.066, cor=cor)
    return c


def vitrine(t) -> Cena:
    c = Cena().cor("#33251F,#3B2A23").foto("microfone_dourado", 0, 0.24, 1, 0.5, (0.47, 0.5), forca=0.1)
    c.cor("#33251FFF,#33251F00", 0, 0.235, 1, 0.09).cor("#3B2A2300,#3B2A23FF", 0, 0.66, 1, 0.09)
    c.letra(t("Som de estúdio", "Studio sound"), "serifa", 0.07, 0.08, 0.86, 0.2, 0.19, cor="#FFF3DA")
    c.letra(t("na sua mesa", "on your desk"), "serifa_italica", 0.07, 0.69, 0.86, 0.09, 0.115, cor="#F0C46A")
    return c.cor("#F0C46A", 0.27, 0.82, 0.46, 0.075, raio=0.07).letra("49,90" if t("pt", "en") == "pt" else "$49.90", "liso", 0.27, 0.82, 0.46, 0.075, 0.075,
                                                                     cor="#2A1B14")


def anuncio(t) -> Cena:
    c = Cena().foto("botas", foco=(0.5, 0.6), cor="quente", anda="afastar").cor("#00000090,#00000000", 0, 0, 1, 0.4)
    c.letra(t("3 motivos para usar na trilha", "3 reasons to take them hiking"), "titulo", 0.07, 0.09, 0.86, 0.2, 0.108)
    c.legenda(t("Leve, firme e seca rápido", "Light, sturdy and quick to dry"), "limpo", 0.71, 0.09, tamanho=0.066, cor_de_destaque="#FFC247")
    return c.cor("#1F6BFF", 0.14, 0.82, 0.72, 0.08, raio=0.075).letra(t("Ver as botas", "See the boots"), "liso", 0.14, 0.82, 0.72, 0.08, 0.066)


def cinema(t) -> Cena:
    c = Cena().foto("lago", 0, 0.12, 1, 0.76, (0.5, 0.5), 1.0, "afastar", 0.16, cor="cinema").cor("#000000", 0, 0, 1, 0.12).cor("#000000", 0, 0.88, 1, 0.12)
    c.cor("#0B1A24E6,#0B1A2400", 0, 0.12, 1, 0.34)
    c.letra(t("Longe de tudo", "Far from it all"), "serifa", 0.05, 0.165, 0.9, 0.12, 0.18, cor="#FFFFFF")
    return c.letra(t("um filme de viagem", "a travel film"), "espacado", 0.1, 0.272, 0.8, 0.04, 0.038, cor="#FFFFFF")


def sem_rosto(t) -> Cena:
    c = Cena().foto("montanha", foco=(0.5, 0.5), cor="vibrante", anda="direita", forca=0.14).cor("#00000000,#04121CE0", 0, 0.42, 1, 0.58)
    for n, alto in enumerate((18, 34, 62, 40, 84, 52, 104, 70, 46, 92, 58, 30, 66, 38, 22)):  # o desenho da voz
        c.cor("#FFC247", 0.2 + n * 0.041, 0.63 - alto / 1920, 0.018, alto / 960, raio=0.01, movimento=Movimento("pulso", 0.1))
    return c.legenda(t("A voz conta e as imagens acompanham", "The voice tells it and the pictures follow"), "limpo", 0.72, 0.16, tamanho=0.08,
                     cor_de_destaque="#FFC247")


def tipografia(t) -> Cena:
    c = Cena().cor("#FF4B2E").letra(t("Sem", "No"), "cartaz", 0.06, 0.05, 0.88, 0.2, 0.36, cor="#1A0B08", alinhar="esquerda")
    c.cor("#1A0B08", 0, 0.27, 1, 0.26).letra(t("câmera", "camera"), "cartaz", 0.02, 0.3, 0.96, 0.22, 0.31, cor="#FFFFFF")
    c.letra(t("só o", "just"), "serifa_italica", 0.06, 0.545, 0.88, 0.12, 0.2, cor="#1A0B08", alinhar="direita")
    return c.legenda(t("ritmo", "rhythm"), "cartaz", 0.66, 0.24, 0.04, 0.92, "fixo", tamanho=t(0.4, 0.305), cor="#FFFFFF", movimento=Movimento("aproximar", 0.12, "reta"))


def dividida(t) -> Cena:
    c = Cena().foto("ciclista", 0, 0, 1, 0.497, (0.5, 0.66), forca=0.22).cor("#FFFFFF", 0, 0.497, 1, 0.006).foto("de_frente", 0, 0.503, 1, 0.497, (0.5, 0.45), forca=0.06)
    return c.legenda(t("Olha essa curva", "Watch this turn"), "impacto", 0.43, 0.14, tamanho=0.15, cor_de_destaque="#FFE500")


def historia(t) -> Cena:
    c = Cena().foto("noite", foco=(0.5, 0.62), zoom=1.15, cor="noite", forca=0.3)
    c.letra(t("Capítulo 1", "Chapter 1"), "espacado", 0.1, 0.1, 0.8, 0.04, 0.04, cor="#C9D6EE")
    c.letra(t("A luz na estrada", "The light on the road"), "serifa", 0.07, 0.14, 0.86, 0.22, 0.19, cor="#F4F7FF")
    return c.legenda(t("Ele jurou que estava sozinho", "He swore he was alone"), "limpo", 0.76, 0.13, tamanho=0.076, cor_de_destaque="#9CC2FF")


def antes_e_depois(t) -> Cena:
    c = Cena().foto("costa", cor="vibrante", anda="parado")
    c.foto("costa", cor="preto_e_branco", anda="parado", mascara=Mascara("x", 0.2, 0.84, 6, 66, linha="#FFFFFF"))
    c.cor("#0B0B0FCC", 0.05, 0.06, 0.3, 0.05, raio=0.045).letra(t("Antes", "Before"), "liso", 0.05, 0.06, 0.3, 0.05, 0.05)
    return c.cor("#FFFFFF", 0.65, 0.06, 0.3, 0.05, raio=0.045).letra(t("Depois", "After"), "liso", 0.65, 0.06, 0.3, 0.05, 0.05, cor="#0B0B0F")


CENAS = {
    "fala-com-legenda": fala, "cortes-de-podcast": cortes, "vitrine-de-produto": vitrine, "anuncio-de-criador": anuncio, "cinematografico": cinema,
    "sem-rosto": sem_rosto, "tipografia-animada": tipografia, "tela-dividida": dividida, "historia": historia, "antes-e-depois": antes_e_depois,
}


def nome_do_arquivo(momento: int, idioma: str) -> str:
    return f"miniatura{f'-{momento}' if momento > 1 else ''}{'.en' if idioma == 'en' else ''}.webp"


def main(pedidas: list[str]) -> None:
    for skill in pedidas or CENAS:
        total = 0
        for idioma in ("pt", "en"):
            cena = CENAS[skill](lambda pt, en, ingles=idioma == "en": en if ingles else pt)
            linha = Linha(largura=1080, altura=1920, fps=FPS, duracao=DURACAO, trilhas=tuple(cena.trilhas))
            for n, quadro in enumerate(MOMENTOS, 1):
                grande = renderizar.desenhar(linha, PASTA, quadro, LARGURA * 2, ALTURA * 2, idioma)
                menor = cv2.resize(grande, (LARGURA, ALTURA), interpolation=cv2.INTER_AREA)
                certo, dados = cv2.imencode(".webp", menor, [cv2.IMWRITE_WEBP_QUALITY, 72])
                if not certo:
                    raise SystemExit(f"não consegui gravar {skill}")
                (registro.PASTA / skill / nome_do_arquivo(n, idioma)).write_bytes(dados.tobytes())
                total += len(dados)
        print(f"{skill}: {total // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1:])
