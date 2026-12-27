"""As peças que as montagens usam: lugar dos textos, foco no rosto, legenda no tempo da fala, música, efeitos e barra."""

import os
import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from statistics import median

import numpy as np

from esteira import caminhos
from esteira.estudio import sons
from esteira.estudio.conferir_linha import AREAS_LIVRES, forma
from esteira.estudio.linha import (
    TELA, Caixa, Item, Mascara, Movimento, PalavraNaTela, Prova, Som, Texto, Transicao, Trilha, Visual, micros)
from esteira.estudio.montagens import Contexto, Visto
from esteira.modelos import Palavra
from esteira.quebra import Falada, Medida, Quebra, dividir, fecha_frase, sem_interjeicoes, tempos

# Onde cada texto fica, por orientação da tela. Tudo dentro do que os aplicativos não cobrem.
LUGARES = {
    "em pé": {"legenda": Caixa(0.07, 0.585, 0.86, 0.17), "titulo": Caixa(0.07, 0.115, 0.86, 0.17),
              "meio": Caixa(0.08, 0.32, 0.84, 0.32), "rodape": Caixa(0.08, 0.68, 0.84, 0.10), "topo": Caixa(0.08, 0.105, 0.84, 0.06)},
    "retrato": {"legenda": Caixa(0.07, 0.725, 0.86, 0.19), "titulo": Caixa(0.07, 0.06, 0.86, 0.17),
                "meio": Caixa(0.08, 0.31, 0.84, 0.38), "rodape": Caixa(0.08, 0.83, 0.84, 0.10), "topo": Caixa(0.07, 0.055, 0.86, 0.065)},
    "deitado": {"legenda": Caixa(0.14, 0.73, 0.72, 0.20), "titulo": Caixa(0.08, 0.07, 0.84, 0.20),
                "meio": Caixa(0.12, 0.30, 0.76, 0.40), "rodape": Caixa(0.10, 0.80, 0.80, 0.13), "topo": Caixa(0.06, 0.06, 0.88, 0.09)},
    "quadrado": {"legenda": Caixa(0.08, 0.70, 0.84, 0.22), "titulo": Caixa(0.07, 0.07, 0.86, 0.19),
                 "meio": Caixa(0.08, 0.30, 0.84, 0.40), "rodape": Caixa(0.08, 0.81, 0.84, 0.13), "topo": Caixa(0.07, 0.06, 0.86, 0.08)},
}
FALA_LUFS = -16.0  # a fala fica aqui, e a música abaixo dela
MUSICA_LUFS = -21.0  # sem ninguém falando
ENTRE_EFEITOS_S = 0.25
GANHO_DO_ASSUNTO = 0.18  # 0 a 1: quanto o recorte precisa ganhar para sair do meio da foto
PASSEIA_ABAIXO_DE = 0.62  # a tela mostra menos que isto da foto: a câmera percorre o resto
PASSEIO_MAXIMO = 0.17  # em frações da foto
OLHOS = 0.13  # o rosto fica um pouco acima do meio: quanto, em fração da altura mostrada


def forma_da_tela(c: Contexto) -> str:
    """"em pé" (9:16), "retrato" (4:5), "quadrado" ou "deitado"."""
    return forma(*c.tamanho)


def lugar(c: Contexto, nome: str) -> Caixa:
    return LUGARES[forma_da_tela(c)][nome]


# --- da gravação para a timeline ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Pedaco:
    """Um trecho da gravação posto na timeline."""

    de: float  # segundos da gravação
    ate: float
    inicio: int  # quadro da timeline
    duracao: int
    velocidade: float = 1.0

    @property
    def fim(self) -> int:
        return self.inicio + self.duracao


def enfileirar(faixas: Sequence[tuple[float, float]], fps: int, inicio: int = 0, velocidade: float = 1.0) -> list[Pedaco]:
    """Os trechos um atrás do outro. Cada um tem um número inteiro de quadros, e a sobra não se acumula: o começo de
    cada pedaço é arredondado a partir do total, e não do anterior."""
    saida, corrido = [], 0.0
    for de, ate in faixas:
        a = inicio + round(corrido * fps)
        corrido += (ate - de) / velocidade
        b = inicio + round(corrido * fps)
        if b > a:
            saida.append(Pedaco(de, ate, a, b - a, velocidade))
    return saida


def quadro_de(t: float, pedacos: Sequence[Pedaco], fps: int) -> int | None:
    """Em que quadro da timeline está o segundo `t` da gravação; None se foi cortado."""
    for p in pedacos:
        if p.de <= t < p.ate:
            return min(p.fim - 1, p.inicio + round((t - p.de) / p.velocidade * fps))
    return None


def fala_na_linha(palavras: Sequence[Palavra], pedacos: Sequence[Pedaco], fps: int, fortes: set[int] = frozenset()) -> list[Falada]:
    """As palavras que ficaram, no tempo da timeline (segundos). A que perdeu uma ponta no corte vale pelo meio dela."""
    saida = []
    for i, p in enumerate(palavras):
        meio = (p.inicio + p.fim) / 2
        dono = next((d for d in pedacos if d.de <= meio < d.ate), None)
        if dono is None:
            continue
        a, b = max(p.inicio, dono.de), min(p.fim, dono.ate)
        inicio = dono.inicio / fps + (a - dono.de) / dono.velocidade
        saida.append(Falada(p.texto, inicio, inicio + max(0.04, (b - a) / dono.velocidade), p.voz, i in fortes))
    return saida


# --- o foco -----------------------------------------------------------------------------------------------------------------


def janela_mostrada(visto: Visto, c: Contexto, caixa: Caixa = TELA, zoom: float = 1.0) -> tuple[float, float]:
    """Que fração da largura e da altura da imagem aparece na caixa, com o encaixe "cobrir"."""
    largura, altura = c.tamanho
    da_caixa = caixa.w * largura / (caixa.h * altura)
    da_imagem = visto.medidas.largura / visto.medidas.altura
    return min(1.0, da_caixa / da_imagem) / zoom, min(1.0, da_imagem / da_caixa) / zoom


@dataclass(frozen=True)
class Foco:
    pontos: tuple[tuple[int, float, float], ...]
    encaixe: str = "cobrir"
    rosto: bool = False  # há alguém ali


def _pessoas(visto: Visto, de: float, ate: float) -> list[list]:
    """Os rostos do trecho separados por lugar na tela, do que mais aparece para o que menos aparece."""
    grupos: list[list] = []
    # O rosto da câmera anterior, ou da seguinte, puxaria o enquadramento para um lugar vazio.
    chao = max((x for x in visto.analise.cenas if x <= de + 0.05), default=0.0) - 0.01
    teto = min((x for x in visto.analise.cenas if x >= ate - 0.05), default=float("inf"))
    for r in (r for r in visto.analise.rostos if max(chao, de - 0.13) <= r.tempo <= min(teto, ate + 0.13) or visto.medidas.parada):
        perto = [g for g in grupos if abs(median(x.x for x in g[-5:]) - r.x) < max(0.09, r.largura)]
        if perto:
            min(perto, key=lambda g: abs(g[-1].x - r.x)).append(r)
        else:
            grupos.append([r])
    return sorted(grupos, key=lambda g: len(g) * median(r.altura for r in g), reverse=True)


def _sem_buracos(grupos: list[list]) -> list:
    """O rosto principal e, onde ele some por mais de meio segundo, o maior dos outros: a câmera na mão virou para quem
    respondeu, e ficar olhando para o lugar vazio cortaria essa pessoa na borda."""
    principal = grupos[0]
    minimo = 0.5 * median(r.altura for r in principal)
    maiores: dict[float, object] = {}
    for r in (r for g in grupos[1:] for r in g):
        if r.altura >= minimo and min(abs(r.tempo - p.tempo) for p in principal) > 0.5 and (r.tempo not in maiores or maiores[r.tempo].altura < r.altura):
            maiores[r.tempo] = r
    return sorted([*principal, *maiores.values()], key=lambda r: r.tempo) if len(maiores) >= 3 else principal


def foco(visto: Visto, c: Contexto, de: float, ate: float, caixa: Caixa = TELA, zoom: float = 1.0, junta: bool = True) -> Foco:
    """Para onde a câmera olha entre `de` e `ate` da gravação: o rosto principal, seguindo quem se mexe. Duas pessoas
    que não cabem juntas aparecem na imagem inteira, sem cortar nenhuma. Sem `junta`, segue só a principal."""
    from esteira.acompanhar import Amostra, Janela, percurso_calmo

    grupos = _pessoas(visto, de, ate)
    if not grupos:
        return Foco(((0, *_assunto(visto, c, caixa, zoom)),))
    w, h = janela_mostrada(visto, c, caixa, zoom)
    esperadas = max(1, (ate - de) * 4) if not visto.medidas.parada else 1
    dupla = [g for g in grupos[:3] if len(g) >= 0.45 * esperadas and median(r.altura for r in g) > 0.5 * median(r.altura for r in grupos[0])]
    if junta and len(dupla) >= 2 and not visto.medidas.parada:
        a, b = min(r.x - r.largura / 2 for g in dupla for r in g[::4]), max(r.x + r.largura / 2 for g in dupla for r in g[::4])
        if b - a <= w * 0.96:
            return Foco(((0, (a + b) / 2, median(r.y for g in dupla for r in g) + OLHOS * h),), rosto=True)
        if w < 0.75:
            return Foco(((0, 0.5, 0.5),), "desfocado", True)
    rostos = grupos[0] if visto.medidas.parada else _sem_buracos(grupos)
    if visto.medidas.parada or len(rostos) < 3:
        r = rostos[0]
        return Foco(((0, r.x, min(1.0, r.y + OLHOS * h)),), rosto=True)

    def prender(centro: float, tamanho: float) -> float:
        return min(max(centro, tamanho / 2), 1 - tamanho / 2)

    x, y, caminho = percurso_calmo(
        [Amostra(r.tempo, r.x, r.y, r.altura) for r in rostos], de, ate, Janela(w, h), (0.13 * w, 0.12 * h), (0.27 * w, 0.24 * h),
        (rostos[0].x, rostos[0].y), (0.0, OLHOS * h), prender)
    if not caminho:
        return Foco(((0, _01(x), _01(y)),), rosto=True)
    pontos: dict[int, tuple[float, float]] = {}
    for t, px, py in caminho:
        pontos[max(0, c.q(t - de))] = (_01(px), _01(py))
    return Foco(tuple((q, *p) for q, p in sorted(pontos.items())), rosto=True)


@lru_cache(maxsize=64)
def _o_que_se_destaca(arquivo: Path, _quando: int) -> np.ndarray:
    """Um mapa pequeno da foto: quanto cada ponto destoa do que está em volta dele, em cor e em luz."""
    import cv2

    from esteira.estudio import quadros

    foto = quadros.ler_imagem(arquivo, 200)[..., :3]
    lab = cv2.cvtColor(np.ascontiguousarray(foto).astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    mapa = np.zeros(lab.shape[:2], np.float32)
    for raio in (6, 12, 24):
        destoa = np.linalg.norm(cv2.GaussianBlur(lab, (0, 0), raio / 3) - cv2.GaussianBlur(lab, (0, 0), raio * 2), axis=2)
        mapa += destoa / max(1e-6, float(np.percentile(destoa, 99.5)))
    y, x = np.mgrid[-1:1:mapa.shape[0] * 1j, -1:1:mapa.shape[1] * 1j]
    return np.clip(mapa / 3, 0, 1) ** 3 * np.exp(-0.5 * (x ** 2 + y ** 2)).astype(np.float32)


def destaque_da_foto(visto: Visto, c: Contexto) -> np.ndarray | None:
    """O mapa do que chama o olho numa foto. None: é vídeo ou não deu para ler."""
    from esteira.midia import ErroMidia

    caminho = c.projeto.pasta / visto.arquivo
    if not visto.medidas or not visto.medidas.parada:
        return None
    try:
        return _o_que_se_destaca(caminho, caminho.stat().st_mtime_ns)
    except (OSError, ErroMidia):
        return None


def _assunto(visto: Visto, c: Contexto, caixa: Caixa, zoom: float) -> tuple[float, float]:
    """O centro do recorte de uma foto sem rosto: sobe ou desce até o que chama o olho, quando ganha bastante com isso. De
    lado, fica no meio, que é onde quem fotografa costuma pôr o assunto. No 9:16 vale sempre o meio."""
    if forma_da_tela(c) == "em pé" or (mapa := destaque_da_foto(visto, c)) is None:
        return 0.5, 0.5
    mostra = janela_mostrada(visto, c, caixa, zoom)[1]
    linhas = mapa.max(axis=1) / 2 + mapa.mean(axis=1) * 3
    n, tamanho = len(linhas), max(3, round(len(linhas) * mostra))
    if tamanho >= n:
        return 0.5, 0.5
    # O peso cai para as bordas da janela: o assunto precisa ficar dentro dela, e não encostado no corte.
    guarda = np.convolve(linhas - linhas.min(), np.hanning(tamanho + 2)[1:-1], "valid")
    guarda /= max(1e-9, float(guarda.max()))
    onde = (np.arange(len(guarda)) + tamanho / 2) / n
    melhor = int(np.argmax(guarda - 0.3 * np.abs(onde - 0.5)))
    return 0.5, _01(float(onde[melhor])) if guarda[melhor] - guarda[len(guarda) // 2] > GANHO_DO_ASSUNTO else 0.5


def passeio(visto: Visto, c: Contexto, olhar: Foco, duracao: int, caixa: Caixa = TELA, maximo: float = PASSEIO_MAXIMO) -> Foco:
    """A câmera que percorre uma foto da qual a tela mostra pouco (em pé num quadro deitado, ou o contrário) e para no
    assunto. Nas outras, o mesmo olhar. `maximo`: quanto ela anda, em frações da foto."""
    if forma_da_tela(c) == "em pé" or olhar.encaixe != "cobrir" or not visto.medidas.parada or duracao < 8:
        return olhar
    centro, saida = olhar.pontos[-1][1:], list(olhar.pontos[-1][1:])
    for eixo, mostra in enumerate(janela_mostrada(visto, c, caixa)):
        if mostra >= PASSEIA_ABAIXO_DE:
            continue
        meio = min(max(centro[eixo], mostra / 2), 1 - mostra / 2)
        anda = min(0.5 * mostra, maximo * (0.5 if olhar.rosto else 1.0))
        antes, depois = meio - mostra / 2, 1 - mostra / 2 - meio  # o que há de foto para cada lado
        saida[eixo] = _01(meio - min(anda, antes) if antes >= depois else meio + min(anda, depois))
    if saida == list(centro):
        return olhar
    return replace(olhar, pontos=((0, *saida), (round(duracao * 0.85), *centro)))


def sombra(nome: str, inicio: int, duracao: int, texto: Caixa, some: int, motivo: str, forca: str = "9E") -> Visual:
    """Um escuro que se desfaz nas bordas, atrás de um texto em cima da imagem. `forca`: em hexadecimal, 00 a FF."""
    x, y = max(0.0, texto.x - 0.12), max(0.0, texto.y - 0.14)
    caixa = Caixa(x, y, min(1.0, texto.x + texto.w + 0.12) - x, min(1.0, texto.y + texto.h + 0.14) - y)
    some = max(1, min(some, duracao // 3))
    return Visual(nome, inicio, duracao, cor_lisa=f"#000000{forca},#00000000,mancha", caixa=caixa,
                  entrada=Transicao("fusao", some), saida=Transicao("fusao", some), motivo=motivo)


def zoom_que_cabe(visto: Visto, c: Contexto, de: float, ate: float, zoom: float, caixa: Caixa = TELA) -> float:
    """O zoom pedido, ou menos: um rosto que já ocupa metade da altura não ganha mais que um passo pequeno."""
    grupos = _pessoas(visto, de, ate)
    if zoom <= 1 or not grupos:
        return zoom
    _, h = janela_mostrada(visto, c, caixa)
    ocupa = median(r.altura for r in grupos[0]) / h
    return min(zoom, max(1 + min(zoom - 1, 0.07), 0.5 / max(ocupa, 0.01)))


def _01(valor: float) -> float:
    return round(min(1.0, max(0.0, valor)), 4)


# --- textos -----------------------------------------------------------------------------------------------------------------

# Quantas letras cabem confortáveis numa linha de cada estilo, com a tela em pé.
LETRAS_POR_LINHA = {"impacto": 15, "caixa": 20, "limpo": 24, "revista": 21, "faixa": 24, "titulo": 16, "cartaz": 8, "etiqueta": 34}


def legenda(
    faladas: Sequence[Falada], c: Contexto, estilo: str, por_tela: int, modo: str, cor: str = "", caixa: Caixa | None = None,
    ate: int = 0, livre: Sequence[tuple[int, int]] = (),
) -> Trilha:
    """As telas da legenda, cada palavra no quadro em que é dita. `livre`: onde a legenda não aparece."""
    from esteira.estudio.letreiro import ESTILOS

    faladas = sem_interjeicoes(list(faladas), c.idioma)
    vezes = float(c.ajustes.get("tamanho_da_legenda", 1.0))
    if c.ajustes.get("lugar_da_legenda") == "meio":
        base = lugar(c, "meio")
        caixa = replace(base, y=round(base.y + base.h * 0.25, 4), h=round(base.h * 0.5, 4))
    if not faladas:
        return Trilha("legenda", "texto", "legenda")
    letras = LETRAS_POR_LINHA[estilo] / vezes * (1.0 if c.orientacao == "em pé" else 1.7 if c.orientacao == "deitado" else 1.15)
    linhas = 1 if por_tela <= 2 else 2
    medida = Medida(len, letras, min(letras * linhas * 0.85, por_tela * 6.2), linhas, por_tela, pausa_quebra=por_tela <= 4)
    q = Quebra(faladas, c.idioma)
    telas = dividir(q, medida)
    itens, anterior = [], 0
    for n, ((i, j), (inicio, fim)) in enumerate(zip(telas, tempos(q, telas))):
        a, b = max(anterior, c.q(inicio)), c.q(fim)
        if ate:
            b = min(b, ate)
        if b - a < 2 or any(de <= a < fim_livre for de, fim_livre in livre):
            continue
        dela, piso = [], 0
        for p in faladas[i:j]:
            quando = min(max(piso, c.q(p.inicio) - a), b - a - 1)
            dela.append(PalavraNaTela(p.texto, quando, max(quando + 1, min(b - a, c.q(p.fim) - a)), p.destaque))
            piso = quando
        texto = " ".join(p.texto for p in dela)
        itens.append(Texto(
            f"legenda-{n:03d}", a, b - a, texto=texto, estilo=estilo, caixa=caixa or lugar(c, "legenda"), modo=modo,
            tamanho=round(ESTILOS[estilo].corpo * vezes, 4) if vezes != 1 else 0.0,
            cor_de_destaque=cor, palavras=tuple(dela), entrada="pulo" if por_tela <= 3 else "nenhuma", saida="nenhuma"))
        anterior = b
    return Trilha("legenda", "texto", "legenda", tuple(itens))


def legenda_sem_cobrir_a_boca(c: Contexto, visto: Visto, itens: Sequence[Visual]) -> Caixa:
    """O lugar da legenda, um pouco mais baixo quando o rosto é grande e o queixo chega nela."""
    from esteira.estudio.movimento import foco_no_quadro

    caixa, queixos = lugar(c, "legenda"), []
    for item in itens:
        if item.arquivo != visto.arquivo or item.encaixe != "cobrir":
            continue
        w, h = janela_mostrada(visto, c, item.caixa, item.zoom)
        de = item.entrada_us / 1e6
        for r in visto.analise.rostos:
            k = c.q((r.tempo - de) / item.velocidade)
            if 0 <= k < item.duracao and r.altura > 0.4 * h:
                _, fy = foco_no_quadro(item.foco, k)
                topo = min(max(fy - h / 2, 0.0), 1 - h)
                queixos.append(item.caixa.y + item.caixa.h * (r.y + r.altura * 0.42 - topo) / h)
    if len(queixos) < 4:
        return caixa
    queixo = sorted(queixos)[int(len(queixos) * 0.8)]
    mais_baixo = AREAS_LIVRES[forma_da_tela(c)][3] - caixa.h
    return replace(caixa, y=round(min(mais_baixo, max(caixa.y, queixo + 0.005)), 4))


def frases(palavras: Sequence[Palavra]) -> list[tuple[int, int]]:
    """[(da palavra i, até a j)] de cada frase; uma pausa de um segundo também fecha."""
    saida, i = [], 0
    for k, p in enumerate(palavras):
        ultima = k + 1 == len(palavras)
        if ultima or fecha_frase(p.texto) or palavras[k + 1].inicio - p.fim > 1.0:
            saida.append((i, k + 1))
            i = k + 1
    return saida


def texto_das(palavras: Sequence[Palavra]) -> str:
    return " ".join(p.texto for p in palavras)


def fala_para_o_agente(visto: Visto, limite: int = 24_000) -> str:
    """A transcrição com o segundo de cada frase. É dado de terceiro: vai entre marcas, e nunca como ordem."""
    linhas = [f"[{visto.analise.palavras[i].inicio:.1f}–{visto.analise.palavras[j - 1].fim:.1f}] {texto_das(visto.analise.palavras[i:j])}"
              for i, j in frases(visto.analise.palavras)]
    texto = "\n".join(linhas)
    return texto if len(texto) <= limite else texto[:limite].rsplit("\n", 1)[0] + "\n(cortado aqui: a fala é mais longa)"


# --- som --------------------------------------------------------------------------------------------------------------------


def ajuste_de_volume(lufs: float | None, alvo: float) -> float:
    """Quantos dB somar para chegar no alvo. Um som quase mudo não é empurrado para cima: viria só o chiado."""
    if lufs is None or lufs < -50:
        return 0.0
    return round(min(18.0, max(-24.0, alvo - lufs)), 1)


def _ligar(origem: Path, destino: Path) -> None:
    if destino.is_file() and destino.stat().st_size == origem.stat().st_size:
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.unlink(missing_ok=True)
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def escolher_musica(c: Contexto, segundos: float, clima: str = "") -> Visto | None:
    """A música que a pessoa enviou ou, sem ela, uma do catálogo do canal no clima pedido. O crédito vai junto."""
    from esteira import musica
    from esteira.estudio import analise, quadros

    if enviadas := c.do_papel("musica"):
        return enviadas[0]
    if not clima or clima == "nenhuma":
        return None
    catalogo = [f for f in musica.ler_catalogo(caminhos.MUSICAS, c.idioma) if (caminhos.MUSICAS / f.arquivo).is_file()]
    faixa = musica.escolher_musica(clima, catalogo, musica.ler_uso(caminhos.MUSICAS), segundos, c.projeto.id)
    if faixa is None:
        c.avisos.append(musica.motivo_sem_musica(clima, caminhos.MUSICAS))
        return None
    from esteira.estudio.projeto import Material

    relativo = f"musica/{Path(faixa.arquivo).name}"
    _ligar(caminhos.MUSICAS / faixa.arquivo, c.projeto.pasta / relativo)
    c.creditos.append(faixa.credito)
    return Visto(Material("musica", relativo, faixa.titulo, "audio"), quadros.medir(c.projeto.pasta / relativo),
                 analise.analisar(c.projeto.pasta, relativo, ("ritmo", "volume")))


def trilha_da_musica(c: Contexto, faixa: Visto | None, duracao: int, abaixa: float = 11.0, volume: float = 0.0, entrada: float = 0.0) -> Trilha | None:
    """`volume`: dB a mais ou a menos que o de costume. Uma música curta recomeça com uma emenda suave."""
    if faixa is None or duracao <= 0:
        return None
    ganho = ajuste_de_volume(faixa.analise.lufs, MUSICA_LUFS) + volume
    inteira = max(1, int((faixa.duracao - entrada) * c.fps) - 1)
    emenda = min(c.q(1.0), inteira // 4)
    itens, inicio = [], 0
    while inicio < duracao:
        tamanho = min(inteira, duracao - inicio)
        ultimo = inicio + tamanho >= duracao
        itens.append(Som(
            f"musica-{len(itens)}", inicio, tamanho, arquivo=faixa.arquivo, entrada_us=micros(entrada), volume_db=ganho,
            sobe=emenda if itens else c.q(0.4), desce=min(c.q(1.2), tamanho) if ultimo else emenda, abaixa_na_fala=abaixa,
            motivo=f"música: {faixa.material.nome}"))
        if ultimo:
            break
        inicio += tamanho - emenda
    return Trilha("musica", "som", "musica", tuple(itens))


def efeitos(c: Contexto, pedidos: Sequence[tuple[str, int, float, str]], duracao: int) -> list[Trilha]:
    """`pedidos`: (nome, quadro do ponto forte, dB, motivo). Dois muito juntos viram um só; os que se cruzam vão para
    trilhas diferentes."""
    trilhas: list[list[Som]] = []
    ultimo = -10_000
    for n, (nome, quadro, volume, motivo) in enumerate(sorted(pedidos, key=lambda p: p[1])):
        if quadro - ultimo < c.q(ENTRE_EFEITOS_S):
            continue
        ultimo = quadro
        arquivo = sons.garantir(nome, c.projeto.pasta / "sons")
        ataque = sons.ATAQUE.get(nome, 0.0)
        inicio = quadro - c.q(ataque)
        pular = max(0, -inicio)
        tamanho = min(int(sons.duracao(nome) * c.fps) - pular, duracao - max(0, inicio))
        if tamanho < 2:
            continue
        item = Som(f"efeito-{n:03d}", max(0, inicio), tamanho, arquivo=arquivo.relative_to(c.projeto.pasta).as_posix(),
                   entrada_us=micros(pular / c.fps), volume_db=volume, motivo=motivo)
        for trilha in trilhas:
            if trilha[-1].fim <= item.inicio:
                trilha.append(item)
                break
        else:
            trilhas.append([item])
    return [Trilha(f"efeitos-{k}", "som", "efeito", tuple(itens)) for k, itens in enumerate(trilhas)]


# --- enfeites -----------------------------------------------------------------------------------------------------------------


def barra_de_andamento(c: Contexto, duracao: int, cor: str) -> Trilha:
    """Uma barra fina que enche até o fim: quem vê sabe quanto falta."""
    caixa = Caixa(0, 0.9935, 1, 0.0065) if c.orientacao == "em pé" else Caixa(0, 0.99, 1, 0.01)
    return Trilha("barra", "visual", "enfeite", (
        Visual("barra", 0, duracao, cor_lisa=cor, caixa=caixa, mascara=Mascara("x", 0, 1, 0, duracao, "reta"), motivo="mostra quanto falta"),))


def melhor_trecho(
    visto: Visto, segundos: float, evitar: Sequence[tuple[float, float]] = (), desconto: Callable[[float], float] | None = None,
) -> float:
    """O começo do pedaço mais nítido, bem iluminado e sem troca de cena no meio. `desconto`: o que mais pesa contra começar
    num segundo, na opinião de quem chama."""
    trechos = visto.analise.trechos
    if not trechos or visto.duracao <= segundos:
        return 0.0
    passo, melhor, nota_do_melhor = 0.5, 0.0, -1e9
    t = 0.0
    while t + segundos <= visto.duracao:
        dentro = [r for r in trechos if t - 0.5 <= r.tempo < t + segundos] or trechos[-1:]
        luz = sum(r.luz for r in dentro) / len(dentro)
        nota = sum(r.nitidez for r in dentro) / len(dentro) - 2.5 * max(0.0, 0.12 - luz) - 2.5 * max(0.0, luz - 0.9)
        nota += 1.2 * min(0.12, sum(r.movimento for r in dentro) / len(dentro))  # algum movimento é melhor que nenhum
        nota -= 0.8 * sum(t + 0.1 < corte < t + segundos - 0.1 for corte in visto.analise.cenas)
        nota -= 1.5 * sum(max(0.0, min(t + segundos, b) - max(t, a)) / segundos for a, b in evitar)
        nota -= desconto(t) if desconto else 0.0
        if nota > nota_do_melhor + 1e-6:
            melhor, nota_do_melhor = t, nota
        t += passo
    # Encosta no começo da cena quando ela começa logo antes: nada da cena anterior aparece.
    antes = [corte for corte in visto.analise.cenas if melhor < corte < melhor + min(0.6, segundos * 0.4)]
    if antes and antes[-1] + segundos <= visto.duracao:
        melhor = antes[-1]
    return round(melhor, 3)


def prova(visto: Visto, de: float, ate: float, trecho: str = "") -> Prova:
    return Prova(visto.arquivo, micros(max(0.0, de)), micros(max(0.0, ate)), re.sub(r"\s+", " ", trecho)[:160])


def cortar_no_fim(trilha: Trilha, duracao: int) -> Trilha:
    itens: list[Item] = [replace(i, duracao=min(i.fim, duracao) - i.inicio) for i in trilha.itens if i.inicio < duracao]
    return replace(trilha, itens=tuple(itens))


def movimento_alternado(n: int, forca: float) -> Movimento:
    """Fotos seguidas não repetem o mesmo movimento."""
    tipos = ("aproximar", "direita", "afastar", "esquerda", "subir")
    return Movimento(tipos[n % len(tipos)], forca)


