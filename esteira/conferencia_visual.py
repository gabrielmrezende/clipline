"""O que se lê na tela do corte pronto, conferido em pixels e em segundos: a legenda e o cartão do gancho.

A legenda é montada de novo com as mesmas contas do render e procurada nos quadros do corte.mp4: contraste de cada
palavra com o que está em volta dela, lugar dentro da área livre dos aplicativos, hora de cada palavra contra a
transcrição e fala que ficou sem legenda. O cartão do gancho é procurado no vídeo e comparado com os rostos.
"""

import difflib
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from esteira import cartao, gancho, legenda_animada, letras, quebra
from esteira.aparencia import CONTRASTE_MINIMO, Visual
from esteira.conferencia import AVISO, COBERTURA_DO_ROSTO, FALHA, OK, Caixa, Item, _cobertura, _dentro, _tempo, _trechos
from esteira.dividida import partir_legenda
from esteira.legenda import FONTSIZE_PADRAO, _chave, _no_corte, ocultar_durante, tamanho_que_cabe
from esteira.midia import executar_ffmpeg
from esteira.modelos import Cue, Palavra
from esteira.receita import Receita
from esteira.render import ALTURA_PAINEL, gancho_do_corte

LARGURA, ALTURA, FPS = 1080, 1920, 30
AREA_LIVRE = (192, 220, 888, 1440)  # sem as abas em cima, os botões à direita e o texto do post embaixo
CONTRASTE_FALHA = 3.0  # abaixo disso nem letra grande se lê (WCAG); entre um e outro, vale olhar
SEM_LEGENDA_MINIMO = 0.25  # s; menos que isso é a troca de uma tela para a outra
FORA_DE_HORA = 0.35  # s entre a palavra falada e a tela em que ela está escrita
MUITAS_FORA_DE_HORA = 3
CONTORNO_ANTIGO = 3  # o do CABECALHO_ASS da legenda.py
JUNTAR_FALA = 0.3  # s entre duas palavras sem legenda que contam como um trecho só
SEMELHANCA_DO_CARTAO = 18.0  # diferença média de tom, de 0 a 255, para dizer que o cartão está ali


@dataclass(frozen=True)
class Escrito:
    """Um texto na tela: o centro dele, a linha de base e o tamanho da letra."""

    texto: str
    x: float
    base: float
    corpo: float
    arquivo: str
    volta: int = 4  # até quantos pixels da letra o contraste é medido: o contorno do estilo


@dataclass
class Vista:
    """Uma tela de legenda como aparece no vídeo."""

    cue: Cue
    caixa: Caixa
    olhar: float  # o instante em que ela é medida
    escritos: list[Escrito] = field(default_factory=list)


# --- a legenda como o render a desenhou -----------------------------------------------------------------------------


def _vista_nova(cue: Cue, visual: Visual, emenda: float | None) -> Vista:
    tela = legenda_animada.montar_tela(cue, visual, emenda)
    estilo = legenda_animada.ESTILOS[visual.legenda]
    maior = max(tela.palavras, key=lambda p: p.fim - p.inicio)
    olhar = maior.inicio + 0.7 * (maior.fim - maior.inicio)
    escritos = []
    for p in tela.palavras:
        acesa = p is maior and estilo.cresce > 0
        if acesa and len(tela.palavras) > 1:
            continue  # ainda está mudando de tamanho: as vizinhas medem o mesmo lugar
        escala = legenda_animada._escala(p.destaque, estilo) * (1.05 if acesa else 1.0)
        meio = legenda_animada._meio(p.base, tela.corpo, estilo.letra.arquivo)
        escritos.append(Escrito(p.texto, p.x, meio + (p.base - meio) * escala, tela.corpo * escala, estilo.letra.arquivo))
    return Vista(cue, tela.caixa, olhar, escritos)


def _vista_antiga(cue: Cue, visual: Visual, emenda: float | None) -> Vista:
    arquivo = letras.MONTSERRAT_BOLD
    fontsize = FONTSIZE_PADRAO if visual.tamanho == 100 else tamanho_que_cabe(cue.linhas, FONTSIZE_PADRAO * visual.tamanho / 100)
    corpo, subida = letras.corpo_do_fontsize(fontsize, arquivo), letras.medidas(arquivo)[0]
    altura = fontsize * len(cue.linhas)
    topo = visual.altura if emenda is None else emenda - altura / 2
    largura = max(letras.largura(linha, arquivo) for linha in cue.linhas) * corpo
    escritos = [Escrito(linha, LARGURA / 2, topo + n * fontsize + subida * corpo, corpo, arquivo, CONTORNO_ANTIGO)
                for n, linha in enumerate(cue.linhas)]
    return Vista(cue, (LARGURA / 2 - largura / 2, topo, LARGURA / 2 + largura / 2, topo + altura),
                 (cue.inicio + cue.fim) / 2, escritos)


def vistas(
    receita: Receita, visual: Visual, idioma: str, cobertos: list[tuple[float, float]], divididos: Sequence[tuple[float, float]]
) -> list[Vista]:
    telas = legenda_animada.telas(receita.legenda, visual, idioma)
    if not visual.sobre_imagens:
        telas = ocultar_durante(telas, cobertos)
    telas = partir_legenda(telas, list(divididos)) if divididos else telas
    emendas = [(d[0], d[1], getattr(d, "y", ALTURA_PAINEL)) for d in divididos]
    montar = _vista_nova if visual.nova else _vista_antiga
    return [montar(c, visual, legenda_animada.emenda_da_tela(c, emendas)) for c in telas if c.linhas]


# --- contraste ------------------------------------------------------------------------------------------------------


def _quadros(video: Path, tempos: list[float], y0: int, y1: int, pasta: Path):
    """Os quadros de `tempos` numa leitura só do vídeo, cortados na altura da legenda."""
    import numpy as np

    numeros = sorted({round(t * FPS) for t in tempos})
    escolha = "+".join(f"eq(n,{n})" for n in numeros)
    saida = pasta / "quadros.rgb"
    executar_ffmpeg(["-y", "-t", f"{numeros[-1] / FPS + 0.5:.3f}", "-i", str(video), "-an", "-vf",
                     f"select='{escolha}',crop={LARGURA}:{y1 - y0}:0:{y0},format=rgb24", "-fps_mode", "passthrough",
                     "-f", "rawvideo", str(saida)])
    dados = np.fromfile(saida, np.uint8)
    tamanho = LARGURA * (y1 - y0) * 3
    lidos = len(dados) // tamanho
    return {n: dados[k * tamanho:(k + 1) * tamanho].reshape(y1 - y0, LARGURA, 3) for k, n in enumerate(numeros[:lidos])}


def _luminancia(pixels):
    import numpy as np

    v = pixels.astype(np.float32) / 255
    linear = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    return linear @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def contraste_do_escrito(quadro, y0: int, escrito: Escrito) -> float | None:
    """O contraste entre a letra e os pixels logo em volta dela, no quadro de verdade. None: não dá para medir."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    from esteira.caminhos import FONTES

    fonte = ImageFont.truetype(str(FONTES / escrito.arquivo), escrito.corpo)
    meia = fonte.getlength(escrito.texto) / 2
    a, b = max(0, int(escrito.x - meia) - 12), min(LARGURA, int(escrito.x + meia) + 12)
    c, d = max(y0, int(escrito.base - escrito.corpo)), min(y0 + quadro.shape[0], int(escrito.base + 0.35 * escrito.corpo))
    if b - a < 8 or d - c < 8:
        return None
    mascara = Image.new("L", (b - a, d - c), 0)
    ImageDraw.Draw(mascara).text((escrito.x - a, escrito.base - c), escrito.texto, font=fonte, fill=255, anchor="ms")
    dentro = np.asarray(mascara.filter(ImageFilter.MinFilter(3))) > 200
    volta = (np.asarray(mascara.filter(ImageFilter.MaxFilter(2 * escrito.volta + 1))) > 128) & (
        np.asarray(mascara.filter(ImageFilter.MaxFilter(3))) == 0)
    if dentro.sum() < 30 or volta.sum() < 30:
        return None
    luz = _luminancia(quadro[c - y0:d - y0, a:b])
    letra = float(np.median(luz[dentro]))
    # Mais da metade da volta tem de ser diferente da letra: um contorno fino perde pixels na compressão.
    clara = letra > float(np.median(luz[volta]))
    fundo = float(np.percentile(luz[volta], 60 if clara else 40))
    alto, baixo = max(letra, fundo), min(letra, fundo)
    return (alto + 0.05) / (baixo + 0.05)


def medir_contraste(video: Path, telas: list[Vista]) -> list[tuple[float, Vista]]:
    """O pior contraste de cada tela, no quadro em que ela é olhada."""
    if not telas:
        return []
    y0 = max(0, int(min(v.caixa[1] for v in telas)) - 12)
    y1 = min(ALTURA, int(max(v.caixa[3] for v in telas)) + 12)
    y1 -= (y1 - y0) % 2
    with tempfile.TemporaryDirectory(prefix="contraste-", ignore_cleanup_errors=True) as pasta:
        quadros = _quadros(video, [v.olhar for v in telas], y0, y1, Path(pasta))
    medidos = []
    for v in telas:
        quadro = quadros.get(round(v.olhar * FPS))
        if quadro is None:
            continue
        valores = [c for e in v.escritos if (c := contraste_do_escrito(quadro, y0, e)) is not None]
        if valores:
            medidos.append((min(valores), v))
    return medidos


def julgar_contraste(medidos: list[tuple[float, Vista]]) -> list[Item]:
    if not medidos:
        return []
    fracas = sorted(((c, v) for c, v in medidos if c < CONTRASTE_MINIMO), key=lambda m: m[0])
    if not fracas:
        return [Item("contraste", OK, f"a legenda se lê em todas as {len(medidos)} telas (contraste de {min(m[0] for m in medidos):.1f} para cima)")]
    pior, vista = fracas[0]
    return [Item("contraste", FALHA if pior < CONTRASTE_FALHA else AVISO,
                 f"a legenda se confunde com o fundo em {len(fracas)} de {len(medidos)} telas; a pior é \"{' '.join(vista.cue.linhas)}\", em "
                 f"{_tempo(vista.cue.inicio)} (contraste de {pior:.1f}; o mínimo é {CONTRASTE_MINIMO:g})",
                 "peça \"muda o estilo para podcast\" em Refazer", vista.cue.inicio)]


# --- lugar ----------------------------------------------------------------------------------------------------------


def julgar_lugar(telas: list[Vista], rostos: dict[float, list[Caixa]], *, consertavel: bool = False) -> list[Item]:
    """Só para os estilos novos: dentro da área livre dos aplicativos e fora do rosto."""
    itens, (esquerda, cima, direita, baixo) = [], AREA_LIVRE
    fora = [v for v in telas if v.caixa[0] < esquerda - 2 or v.caixa[2] > direita + 2]
    if fora:
        itens.append(Item("legenda", FALHA, f"a legenda passa da área livre em {_tempo(fora[0].cue.inicio)}: \"{' '.join(fora[0].cue.linhas)}\"",
                          "peça \"legenda menor\" em Refazer", fora[0].cue.inicio))
    por_cima = [t for v in telas for t, faces in rostos.items()
                if v.cue.inicio <= t < v.cue.fim and any(_cobertura(face, v.caixa) > COBERTURA_DO_ROSTO for face in faces)]
    if por_cima:
        itens.append(Item("legenda", FALHA, f"a legenda passa por cima do rosto em {len(por_cima)} momentos, o primeiro em "
                          f"{_tempo(min(por_cima))}", "peça \"legenda mais para baixo\" em Refazer ou ajuste o enquadramento no painel",
                          min(por_cima), "quadro" if consertavel else ""))
    fundo, topo = max(v.caixa[3] for v in telas), min(v.caixa[1] for v in telas)
    if fundo > baixo + 2:
        itens.append(Item("legenda-apps", AVISO, f"a legenda vai até a altura {fundo:.0f}, e o TikTok cobre o vídeo a partir de {baixo} com o "
                          "nome e o texto do post", "peça \"legenda mais para cima\" em Refazer; para todos os cortes, [legenda] altura no clipline.toml"))
    if topo < cima - 2:
        itens.append(Item("legenda-apps", AVISO, f"a legenda começa na altura {topo:.0f}, embaixo das abas dos aplicativos",
                          "peça \"legenda mais para baixo\" em Refazer"))
    return itens or [Item("legenda", OK, f"{len(telas)} telas de legenda, fora do rosto e na área livre dos aplicativos")]


# --- hora e falta de legenda ----------------------------------------------------------------------------------------


def _descoberto(inicio: float, fim: float, telas: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Os pedaços de [inicio, fim] sem nenhuma tela."""
    livres, t = [], inicio
    for a, b in telas:
        if b <= t or a >= fim:
            continue
        if a > t:
            livres.append((t, a))
        t = max(t, b)
    return livres + ([(t, fim)] if t < fim else [])


def fala_sem_legenda(faladas: list[quebra.Falada], telas: list[Cue]) -> list[tuple[float, float]]:
    """Os trechos do corte em que alguém fala e nada está escrito. Palavras seguidas contam como um trecho só."""
    abertas = sorted((c.inicio, c.fim) for c in telas)
    trechos: list[tuple[float, float]] = []
    for p in faladas:
        for a, b in _descoberto(p.inicio, p.fim, abertas):
            if trechos and a - trechos[-1][1] < JUNTAR_FALA:
                trechos[-1] = (trechos[-1][0], max(b, trechos[-1][1]))
            else:
                trechos.append((a, b))
    return [(a, b) for a, b in trechos if b - a >= SEM_LEGENDA_MINIMO]


def julgar_cobertura(faladas: list[quebra.Falada], telas: list[Cue], cobertos: list[tuple[float, float]], visual: Visual) -> list[Item]:
    trechos = fala_sem_legenda(faladas, telas)
    if not trechos:
        return [Item("sem-legenda", OK, "toda a fala tem legenda")]
    total = sum(b - a for a, b in trechos)
    texto = f"{total:.1f} s de fala sem legenda ({_trechos(trechos)})"
    if not visual.sobre_imagens and all(_dentro((a + b) / 2, cobertos) for a, b in trechos):
        # O jeito de sempre: quem já usa a esteira só ganha a legenda por cima das fotos se pedir.
        return [Item("sem-legenda", AVISO, f"{texto}: a imagem esconde a legenda, e quem vê sem som perde a frase",
                     "ponha sobre_imagens = true em [legenda], no clipline.toml", trechos[0][0])]
    return [Item("sem-legenda", FALHA, texto, "escreva a legenda desse trecho no painel, em edição avançada", trechos[0][0])]


def julgar_hora(faladas: list[quebra.Falada], telas: list[Cue]) -> list[Item]:
    """Cada palavra escrita aparece quando é dita: a tela dela, com folga, contém o meio da palavra na transcrição."""
    escritas = [(_chave(p), c) for c in telas for linha in c.linhas for p in linha.split() if _chave(p)]
    ditas = [(_chave(p.texto), p) for p in faladas if _chave(p.texto)]
    if not escritas or not ditas:
        return []
    fora = []
    blocos = difflib.SequenceMatcher(None, [c for c, _ in escritas], [c for c, _ in ditas], autojunk=False).get_matching_blocks()
    for a, b, tamanho in blocos:
        for k in range(tamanho):
            cue, p = escritas[a + k][1], ditas[b + k][1]
            meio = (p.inicio + p.fim) / 2
            desvio = max(cue.inicio - meio, meio - cue.fim)
            if desvio > FORA_DE_HORA:
                fora.append((desvio, p))
    if not fora:
        return [Item("hora", OK, "a legenda aparece junto com a fala")]
    pior, palavra = max(fora, key=lambda f: f[0])
    return [Item("hora", FALHA if len(fora) >= MUITAS_FORA_DE_HORA else AVISO,
                 f"{len(fora)} palavra(s) da legenda fora da hora da fala; a pior é \"{palavra.texto}\", {pior:.1f} s, em {_tempo(palavra.inicio)}",
                 "acerte o tempo dessa tela no painel, em edição avançada", palavra.inicio)]


def julgar_leitura(telas: list[Cue]) -> list[Item]:
    piscam = [c for c in telas if c.fim - c.inicio < quebra.TELA_MINIMA - 0.005]
    if not piscam:
        return []
    return [Item("leitura", AVISO, f"{len(piscam)} tela(s) de legenda ficam menos de {quebra.TELA_MINIMA:g} s, sem tempo de ler: "
                 f"\"{' '.join(piscam[0].linhas)}\" em {_tempo(piscam[0].inicio)}", "junte essa tela com a vizinha no painel, em edição avançada",
                 piscam[0].inicio)]


# --- o cartão do gancho ---------------------------------------------------------------------------------------------


def achar_cartao(quadro, imagem) -> tuple[Caixa, float] | None:
    """Onde o cartão está no quadro (centrado na largura) e quanto ele difere do desenho, de 0 a 255."""
    import numpy as np

    desenho = np.asarray(imagem.convert("RGBA")).astype(np.float32)
    opaco = desenho[..., 3] > 250
    if not opaco.any():
        return None
    ys, xs = np.nonzero(opaco)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    certo, mascara = desenho[y0:y1:4, x0:x1:4, :3], opaco[y0:y1:4, x0:x1:4]
    esquerda = (LARGURA - imagem.width) // 2 + x0
    tela = np.asarray(quadro.convert("RGB")).astype(np.float32)[:, esquerda:esquerda + (x1 - x0):4]
    altura, melhor = y1 - y0, None
    for y in range(gancho.TOPO - 30, ALTURA - 400 - altura):
        diferenca = float(np.abs(tela[y:y + altura:4] - certo)[mascara].mean())
        if melhor is None or diferenca < melhor[1]:
            melhor = ((esquerda, y, esquerda + (x1 - x0), y + altura), diferenca)
    return melhor


def julgar_cartao(video: Path, receita: Receita, visual: Visual, idioma: str, rostos: dict[float, list[Caixa]], duracao: float) -> list[Item]:
    from PIL import Image

    texto = gancho_do_corte(receita, visual)
    if not texto:
        return []
    mostra = min(gancho.DURACAO, duracao)
    with tempfile.TemporaryDirectory(prefix="gancho-", ignore_cleanup_errors=True) as pasta:
        arquivo = Path(pasta) / "quadro.png"
        executar_ffmpeg(["-ss", f"{mostra / 2:.3f}", "-i", str(video), "-frames:v", "1", str(arquivo)])
        with Image.open(arquivo) as aberto:
            quadro = aberto.convert("RGB")
    achados = [achar_cartao(quadro, cartao.desenhar_gancho(texto, visual.cartao, visual.cor, largura, idioma))
               for largura in (gancho.LARGURA_NO_ALTO, gancho.LARGURA_EMBAIXO)]
    lugar, diferenca = min((a for a in achados if a), key=lambda a: a[1], default=((0, 0, 0, 0), 255.0))
    if diferenca > SEMELHANCA_DO_CARTAO:
        return [Item("gancho-na-tela", AVISO, "o gancho escrito não apareceu: o rosto ocupa o lugar dele",
                     "peça \"sem gancho\" em Refazer ou ajuste o enquadramento do começo", 0.0)]
    # Logo depois que o cartão sai, os rostos que ele poderia estar tapando voltam a aparecer.
    faces = [f for t, caixas in rostos.items() if t <= mostra + 0.5 for f in caixas]
    if any(_cobertura(face, lugar) > 0 for face in faces):
        return [Item("gancho-na-tela", FALHA, "o gancho escrito passa por cima do rosto", "peça \"sem gancho\" em Refazer", 0.0)]
    return [Item("gancho-na-tela", OK, f"o gancho está escrito nos {mostra:.1f} primeiros segundos, fora do rosto")]


# --- tudo ----------------------------------------------------------------------------------------------------------


def faladas_do_corte(palavras: list[Palavra], receita: Receita, idioma: str) -> list[quebra.Falada]:
    """O que se fala no corte, sem as interjeições que a legenda pula."""
    return quebra.limpar(_no_corte(palavras, receita.faixas), idioma)


def com_a_fala(receita: Receita, palavras: list[Palavra] | None, visual: Visual) -> Receita:
    """A receita com a caixa e a pontuação da fala, como o `montar` a entrega ao render."""
    from esteira.legenda import lembrar_originais

    return replace(receita, legenda=lembrar_originais(receita.legenda, palavras, receita.faixas)) if visual.nova and palavras else receita

