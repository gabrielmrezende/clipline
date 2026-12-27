"""As legendas novas, de `aparencia.LEGENDAS_NOVAS`: cada palavra tem o seu lugar na tela e a sua animação.

A fala é dividida em telas pelo tamanho da letra de cada estilo, já no `preparar` (`dividir_fala`), e o montagem.json
guarda as telas como elas aparecem. Se o estilo mudou desde então, elas viram de novo uma fala só, dividida outra vez.
Depois, cada palavra ganha uma posição fixa (`\\pos`), medida com a mesma fonte que o libass desenha: a palavra falada
cresce e acende sem empurrar as vizinhas.

A ideia da palavra que cresce 14% e volta ao tamanho vem do herk-edit-kit (MIT, Copyright (c) Nate Herk;
ver THIRD_PARTY_NOTICES.md), escrita de novo para o libass.
"""

import difflib
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

from esteira import letras
from esteira import quebra as quebras
from esteira.aparencia import PRETO, Visual, cor_acesa, cor_do_texto, para_ass
from esteira.caminhos import FONTES
from esteira.legenda import PONTUACAO_FINAL, _caixa, _chave, _escapar_ass, _tempo_ass
from esteira.modelos import Cue
from esteira.quebra import Falada
from esteira.tela import VERTICAL, Tela

# No vídeo em pé, x de 192 a 888: a coluna de botões do Shorts começa em 888, e a legenda fica no centro.
LARGURA_SEGURA = VERTICAL.largura_da_legenda

FOLGA_DA_MANCHA = 30
MANCHA_MAXIMA = 0.88
DETALHE_CALMO, DETALHE_CHEIO = 5.0, 11.0  # tons de cinza entre pixels vizinhos
ENTRADA = 0.067  # a tela aparece dois quadros antes da primeira palavra
MINIMO_ACESA = 0.067
ESCALA_MINIMA = 0.24  # só a palavra de 27 letras chega perto, na maior das letras
DESTAQUE_MAIOR = 1.08  # a palavra de ênfase, no impacto
EM_MAIUSCULAS = ("impacto", "gigante")
ENCHE_ATE = 0.7  # s: na última palavra antes de uma pausa, a cor não se arrasta pelo silêncio


@dataclass(frozen=True)
class Letra:
    """Uma fonte de assets/fonts e as medidas dela que o libass usa."""

    arquivo: str
    familia: str


@dataclass(frozen=True)
class Estilo:
    letra: Letra
    corpo: float  # tamanho da letra em pixels
    entrelinha: float  # distância entre linhas, em corpos
    espaco: float  # entre palavras, em espaços da fonte
    contorno: float
    folga: float  # o que o contorno ou a caixa passam da letra, de cada lado
    linhas: int
    palavras: int
    alvo: float  # largura total confortável de uma tela, em pixels
    minimo_bom: float
    encolhe: float = 1.0  # até quanto a letra pode diminuir para não deixar uma palavrinha sozinha
    cresce: float = 0.0  # quanto a palavra falada aumenta no pico
    pausa_quebra: bool = False


ANTON = Letra("Anton-Regular.ttf", "Anton")
MONTSERRAT = Letra("Montserrat-ExtraBold.ttf", "Montserrat ExtraBold")
INTER = Letra("Inter-SemiBold.ttf", "Inter SemiBold")
ESTILOS = {
    "impacto": Estilo(ANTON, 124, 1.15, 1.6, 9, 9, 1, 3, 540, 0.6, encolhe=0.72, cresce=0.12, pausa_quebra=True),
    "caixa": Estilo(MONTSERRAT, 64, 1.4, 1.35, 6, 16, 2, 7, 880, 0.8, encolhe=0.9),
    "limpa": Estilo(INTER, 64, 1.28, 1.0, 1.5, 4, 2, 8, 940, 0.9),
    "gigante": Estilo(ANTON, 186, 1.1, 1.1, 13, 13, 1, 2, 420, 0.8, encolhe=0.62, pausa_quebra=True),
    "karaoke": Estilo(MONTSERRAT, 72, 1.3, 1.2, 7, 7, 2, 7, 880, 0.8, encolhe=0.88),
    "placa": Estilo(INTER, 60, 1.36, 1.1, 0, 34, 2, 7, 900, 0.8, encolhe=0.92),
}


@lru_cache(maxsize=64)
def estilo_de(visual: Visual) -> Estilo:
    """As medidas do estilo no tamanho do vídeo: fora da tela em pé a letra diminui e a frase vai mais longe na linha."""
    estilo, tela = ESTILOS[visual.legenda], visual.tela
    if tela.em_pe:
        return estilo
    frase = estilo.linhas > 1  # as de uma palavra ou três continuam assim: é o jeito delas
    return replace(
        estilo, corpo=estilo.corpo * tela.letra, contorno=round(estilo.contorno * tela.letra, 1), folga=estilo.folga * tela.letra,
        alvo=estilo.alvo * tela.letra * (tela.linha if frase else 1.0), palavras=estilo.palavras + tela.palavras_a_mais * frase)


def _espaco(estilo: Estilo) -> float:
    return letras.largura(" ", estilo.letra.arquivo) * estilo.espaco


def largura_do_texto(texto: str, estilo: Estilo) -> float:
    """Em corpos, com o espaço do estilo entre as palavras."""
    palavras = texto.split()
    return sum(letras.largura(p, estilo.letra.arquivo) for p in palavras) + _espaco(estilo) * (len(palavras) - 1)


# --- das telas guardadas para as telas do estilo ------------------------------------------------------------------


def _na_tela(texto: str, legenda: str, ultima: bool = False) -> str:
    """A palavra como o estilo a mostra. A vírgula e o ponto ficam no meio da tela ("para ele, ele joga" não se lê sem
    ela) e somem no fim (`ultima`), onde a troca de tela já separa. As reticências de quem hesita somem sempre."""
    if ultima:
        texto = re.sub(r"[,;:]+(?=[\"”’')\]]*$)" if legenda == "limpa" else r"[.,;:…]+(?=[\"”’')\]]*$)", "", texto) or texto
    if legenda == "limpa":
        return texto
    limpo = re.sub(r"(?:\.\.+|…)(?=[\"”’')\]]*$)", "", texto) or texto
    return limpo.upper() if legenda in EM_MAIUSCULAS else limpo


def _igual(escrita: str, original: str, inicio_de_frase: bool) -> bool:
    """A palavra da tela é a da transcrição, só com a caixa e a pontuação que a esteira mudou."""
    sem_ponto = original.rstrip(PONTUACAO_FINAL)
    formas = {original, sem_ponto, _caixa(original, True, set()), _caixa(sem_ponto, True, set())}
    return escrita in formas


def _tempos_estimados(textos: list[str], inicio: float, fim: float) -> list[tuple[float, float]]:
    """Sem o tempo de cada palavra (tela reescrita à mão): reparte o da tela pelo tamanho das palavras."""
    pesos = [len(t) + 1 for t in textos]
    passo, t, saida = (fim - inicio) / sum(pesos), inicio, []
    for peso in pesos:
        saida.append((t, t + peso * passo))
        t += peso * passo
    return saida


def _tempos_da_tela(cue: Cue, textos: list[str]) -> list[tuple[float, float]]:
    if cue.palavras and len(cue.palavras) == len(textos):
        return [(float(a), float(b)) for a, b in cue.palavras]
    return _tempos_estimados(textos, cue.inicio, cue.fim)


def faladas_das_telas(cues: list[Cue]) -> list[Falada]:
    """As telas do montagem.json de volta a uma fala só. O que a pessoa corrigiu no painel vale mais que a
    transcrição; no resto voltam a maiúscula e a pontuação da fala, que dizem onde a frase acaba."""
    saida: list[Falada] = []
    for cue in cues:
        textos = [p for linha in cue.linhas for p in linha.split()]
        if not textos:
            continue
        originais = cue.originais or []
        vozes = cue.vozes or [""] * len(originais)
        casadas = _casar(textos, originais)
        marcada = _chave(cue.destaque) if cue.destaque else ""
        for k, (texto, (inicio, fim)) in enumerate(zip(textos, _tempos_da_tela(cue, textos))):
            o = casadas.get(k)
            voz = vozes[o] if o is not None and o < len(vozes) else ""
            if o is not None and _igual(texto, originais[o], k == 0):
                # A última palavra da transcrição que deixou de ser a última da tela perde o ponto final.
                fechava = o + 1 == len(originais) and k + 1 < len(textos)
                texto = originais[o].rstrip(PONTUACAO_FINAL) if fechava else originais[o]
            elif k + 1 == len(textos) and originais and re.search(r"\w$", texto):
                texto += re.search(r"\W*$", originais[-1]).group()  # a palavra corrigida ainda fecha a frase
            destaque = bool(marcada) and _chave(texto) == marcada
            if destaque:
                marcada = ""
            saida.append(Falada(texto, inicio, fim, voz, destaque))
    return saida


def _casar(textos: list[str], originais: list[str]) -> dict[int, int]:
    """Posição na tela -> posição na transcrição."""
    if len(textos) == len(originais):
        return {k: k for k in range(len(textos))}
    casadas: dict[int, int] = {}
    blocos = difflib.SequenceMatcher(None, [_chave(t) for t in textos], [_chave(o) for o in originais], autojunk=False)
    for a, b, tamanho in blocos.get_matching_blocks():
        casadas.update({a + n: b + n for n in range(tamanho)})
    return casadas


def assinatura(visual: Visual) -> str:
    """O que decide quanto texto cabe numa tela: a letra, o tamanho dela e o do vídeo."""
    return f"{visual.legenda}-{visual.tamanho}" + ("" if visual.tela.em_pe else f"-{visual.tela.nome}")


def _limite(estilo: Estilo, tela: Tela = VERTICAL) -> float:
    """A linha mais larga, em pixels, antes de a letra encolher para caber."""
    return (tela.largura_da_legenda - 2 * estilo.folga) / estilo.encolhe


def _medida(visual: Visual) -> quebras.Medida:
    estilo, corpo = estilo_de(visual), _corpo(visual)

    def largura(texto: str) -> float:
        return largura_do_texto(" ".join(_na_tela(p, visual.legenda) for p in texto.split()), estilo) * corpo

    return quebras.Medida(
        largura, limite=_limite(estilo, visual.tela), alvo=estilo.alvo * visual.tamanho / 100, linhas=estilo.linhas,
        palavras=estilo.palavras, minimo_bom=estilo.minimo_bom, pausa_quebra=estilo.pausa_quebra,
    )


def dividir_fala(faladas: Sequence[Falada], visual: Visual, idioma: str, nomes: Sequence[str] = ()) -> list[Cue]:
    """A fala em telas, com o texto que vai aparecer (as maiúsculas de EM_MAIUSCULAS só entram ao desenhar)."""
    if not faladas:
        return []
    escrita = "caixa" if visual.legenda in EM_MAIUSCULAS else visual.legenda
    medida, q = _medida(visual), quebras.Quebra(faladas, idioma, nomes)
    divisao = quebras.dividir(q, medida)
    saida = []
    for (i, j), (inicio, fim) in zip(divisao, quebras.tempos(q, divisao)):
        disposicao = quebras.linhas_da_tela(q, i, j, medida)
        textos = [_na_tela(p.texto, escrita, k + 1 == j) for k, p in enumerate(faladas[i:j], i)]
        vozes = [p.voz for p in faladas[i:j]]
        saida.append(Cue(
            round(inicio, 3), round(fim, 3),
            [" ".join(textos[a - i:b - i]) for a, b in (disposicao[1] if disposicao else [(i, j)])],
            destaque=next((t for t, p in zip(textos, faladas[i:j]) if p.destaque), None),
            palavras=[[round(p.inicio, 3), round(p.fim, 3)] for p in faladas[i:j]], originais=[p.texto for p in faladas[i:j]],
            vozes=vozes if any(vozes) else None, medida=assinatura(visual),
        ))
    return saida


def telas(cues: list[Cue], visual: Visual, idioma: str) -> list[Cue]:
    """As telas como aparecem no vídeo. Nos estilos de sempre, são as próprias `cues`; nos animados também, quando
    foram divididas para esta letra. Só a tela que a pessoa reescreveu e não cabe mais é dividida de novo."""
    if not visual.nova:
        return cues
    if cues and all(c.medida == assinatura(visual) for c in cues):
        prontas = [parte for c in cues for parte in ([c] if _cabe(c, visual) else _dividir_uma(c, visual, idioma))]
    else:
        prontas = dividir_fala(quebras.em_ordem(faladas_das_telas(cues)), visual, idioma)
        if prontas:
            prontas[-1] = replace(prontas[-1], fim=max(prontas[-1].fim, cues[-1].fim))  # até o corte acabar (legenda._ate_o_fim)
    tempos = _adiantar([(c.inicio, c.fim) for c in prontas])
    return [replace(c, inicio=a, fim=b, linhas=[_ao_desenhar(l, visual) for l in c.linhas],
                    destaque=c.destaque and _ao_desenhar(c.destaque, visual)) for c, (a, b) in zip(prontas, tempos)]


def _ao_desenhar(texto: str, visual: Visual) -> str:
    return texto.upper() if visual.legenda in EM_MAIUSCULAS else texto


def _cabe(cue: Cue, visual: Visual) -> bool:
    estilo, corpo = estilo_de(visual), _corpo(visual)
    linhas = [linha for linha in cue.linhas if linha.split()]
    larga = max((largura_do_texto(_ao_desenhar(l, visual), estilo) * corpo for l in linhas), default=0.0)
    return bool(linhas) and len(linhas) <= estilo.linhas and (larga <= _limite(estilo, visual.tela) + 1 or len(cue.linhas[0].split()) == 1)


def _dividir_uma(cue: Cue, visual: Visual, idioma: str) -> list[Cue]:
    partes = dividir_fala(quebras.em_ordem(faladas_das_telas([cue])), visual, idioma)
    if partes:
        partes[-1].fim = max(partes[-1].inicio, cue.fim)  # ela espera a próxima tela, como antes
    return partes


def _adiantar(tempos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Cada tela entra dois quadros antes da fala, e a anterior sai na mesma hora."""
    inicios = [max(0.0, a - ENTRADA) for a, _ in tempos]
    return [(a, min(b, inicios[n + 1]) if n + 1 < len(tempos) else b) for n, (a, (_, b)) in enumerate(zip(inicios, tempos))]


# --- onde cada palavra fica ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class NaTela:
    texto: str
    x: float  # centro
    base: float  # y da linha de base
    largura: float
    linha: int
    inicio: float
    fim: float
    destaque: bool


@dataclass
class Montada:
    inicio: float
    fim: float
    corpo: float
    palavras: list[NaTela] = field(default_factory=list)
    caixa: tuple[float, float, float, float] = (0, 0, 0, 0)  # x0, y0, x1, y1 do bloco, com o contorno


def _corpo(visual: Visual) -> float:
    return estilo_de(visual).corpo * visual.tamanho / 100


def montar_tela(cue: Cue, visual: Visual, emenda: float | None = None) -> Montada:
    """`emenda`: o y onde as duas metades da tela dividida se encontram. A primeira linha fica em cima dela e a segunda,
    embaixo: uma linha só, centrada, sairia riscada pelo traço que separa as metades."""
    estilo, corpo = estilo_de(visual), _corpo(visual)
    limite = visual.tela.largura_da_legenda - 2 * estilo.folga
    marcada, k = _chave(cue.destaque) if cue.destaque else "", 0
    mais_larga = max(_largura_no_pico(linha, estilo, marcada) for linha in cue.linhas) * corpo
    corpo *= max(ESCALA_MINIMA, min(1.0, limite / mais_larga)) if mais_larga else 1.0  # palavra comprida encolhe
    arquivo = estilo.letra.arquivo
    maiuscula = letras.medidas(arquivo)[2] * corpo
    passo = estilo.entrelinha * corpo
    altura = maiuscula + passo * (len(cue.linhas) - 1)
    topo = visual.altura + (passo - maiuscula) / 2 if emenda is None else emenda - (maiuscula + passo) / 2
    textos = [p for linha in cue.linhas for p in linha.split()]
    tempos = _acesas(cue, _tempos_da_tela(cue, textos))
    tela = Montada(cue.inicio, cue.fim, corpo)
    for n, linha in enumerate(cue.linhas):
        x = visual.tela.largura / 2 - largura_do_texto(linha, estilo) * corpo / 2
        for texto in linha.split():
            largura = letras.largura(texto, arquivo) * corpo
            destaque = bool(marcada) and _chave(texto) == marcada
            marcada = "" if destaque else marcada
            tela.palavras.append(NaTela(texto, x + largura / 2, topo + maiuscula + passo * n, largura, n, *tempos[k], destaque))
            x, k = x + largura + _espaco(estilo) * corpo, k + 1
    meias = [p.largura / 2 * _escala(p.destaque, estilo) * (1 + estilo.cresce) for p in tela.palavras]
    folga, cresce = estilo.folga, estilo.cresce / 2 * maiuscula
    acento, cauda = (0.22, 0.31) if visual.legenda in EM_MAIUSCULAS else (0.12, 0.22)  # o til e a cedilha, em corpos
    tela.caixa = (
        min(p.x - m for p, m in zip(tela.palavras, meias)) - folga, topo - acento * corpo - cresce - folga,
        max(p.x + m for p, m in zip(tela.palavras, meias)) + folga, topo + altura + cauda * corpo + cresce + folga,
    )
    return tela


def descida(visual: Visual) -> int:
    """Quantos pixels abaixo de `visual.altura` vai a tela mais cheia do estilo."""
    cheia = Cue(0.0, 1.0, ["Ég"] * ESTILOS[visual.legenda].linhas)
    return math.ceil(montar_tela(cheia, replace(visual, altura=0)).caixa[3])


def _largura_no_pico(linha: str, estilo: Estilo, marcada: str) -> float:
    """A linha com a palavra da ponta no maior tamanho que ela alcança, em corpos."""
    ponta = max((_escala(_chave(p) == marcada, estilo) * (1 + estilo.cresce) - 1) * letras.largura(p, estilo.letra.arquivo)
                for p in (linha.split()[0], linha.split()[-1]))
    return largura_do_texto(linha, estilo) + max(0.0, ponta)


def _escala(destaque: bool, estilo: Estilo) -> float:
    return DESTAQUE_MAIOR if destaque and estilo.cresce else 1.0


def _acesas(cue: Cue, tempos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Quando cada palavra fica acesa: do começo dela ao começo da próxima, sem passar das pontas da tela."""
    inicios = [min(max(a, cue.inicio), cue.fim) for a, _ in tempos]
    return [(a, inicios[n + 1] if n + 1 < len(inicios) else cue.fim) for n, a in enumerate(inicios)]


# --- o arquivo .ass -----------------------------------------------------------------------------------------------


CABECALHO = """[Script Info]
ScriptType: v4.00+
PlayResX: {largura}
PlayResY: {altura}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: None

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Legenda,{familia},{corpo:.2f},&H00FFFFFF,&H00FFFFFF,&H000F0B0B,&H000F0B0B,0,0,0,0,100,100,0,0,1,{contorno:g},0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _evento(camada: int, inicio: float, fim: float, texto: str) -> str:
    return f"Dialogue: {camada},{_tempo_ass(inicio)},{_tempo_ass(fim)},Legenda,,0,0,0,,{texto}"


def _meio(base: float, corpo: float, arquivo: str) -> float:
    """O y do centro da linha para o libass (`\\an5`), dada a linha de base."""
    subida, descida, _ = letras.medidas(arquivo)
    return base - (subida - descida) / 2 * corpo


def _ms(t: float, tela: Montada) -> int:
    return max(0, round((t - tela.inicio) * 1000))


def _eventos_impacto(tela: Montada, estilo: Estilo, visual: Visual) -> list[str]:
    acesa = para_ass(cor_acesa(visual.cor))
    eventos = []
    for p in tela.palavras:
        y, tam = _meio(p.base, tela.corpo, estilo.letra.arquivo), round(100 * _escala(p.destaque, estilo))
        pico = round(tam * (1 + estilo.cresce))
        a, b = _ms(p.inicio, tela), _ms(p.fim, tela)
        subir = min(80, max(1, (b - a) // 2))
        tags = rf"\pos({p.x:.1f},{y:.1f})\fs{letras.fontsize_do_corpo(tela.corpo, estilo.letra.arquivo):.2f}\fscx{tam}\fscy{tam}"
        tags += rf"\t({a},{a + 1},\c{acesa})\t({a},{a + subir},0.6,\fscx{pico}\fscy{pico})"
        tags += rf"\t({a + subir},{a + subir + 110},\fscx{tam + 5}\fscy{tam + 5})"
        if p.fim < tela.fim - 0.001:
            tags += rf"\t({b},{b + 70},\fscx{tam}\fscy{tam})" + ("" if p.destaque else rf"\t({b},{b + 1},\c&HFFFFFF&)")
        eventos.append(_evento(1, tela.inicio, tela.fim, "{" + tags + "}" + _escapar_ass(p.texto)))
    return eventos


def _retangulo(largura: float, altura: float, raio: float) -> str:
    """Um retângulo de cantos redondos como desenho do .ass, com a origem no canto de cima à esquerda."""
    w, h, r = largura, altura, min(raio, largura / 2, altura / 2)
    k = r * 0.4477  # controle da curva que imita um quarto de círculo
    pontos = (
        f"m {r:.1f} 0 l {w - r:.1f} 0 b {w - k:.1f} 0 {w:.1f} {k:.1f} {w:.1f} {r:.1f} "
        f"l {w:.1f} {h - r:.1f} b {w:.1f} {h - k:.1f} {w - k:.1f} {h:.1f} {w - r:.1f} {h:.1f} "
        f"l {r:.1f} {h:.1f} b {k:.1f} {h:.1f} 0 {h - k:.1f} 0 {h - r:.1f} "
        f"l 0 {r:.1f} b 0 {k:.1f} {k:.1f} 0 {r:.1f} 0"
    )
    return pontos


def _eventos_caixa(tela: Montada, estilo: Estilo, visual: Visual) -> list[str]:
    corpo, maiuscula = tela.corpo, letras.medidas(estilo.letra.arquivo)[2] * tela.corpo
    escrita = para_ass(cor_do_texto(visual.cor))
    fundo, marcada = para_ass(visual.cor), para_ass(cor_acesa(visual.cor))
    lado, cima, baixo = 0.24 * corpo, 0.25 * corpo, 0.29 * corpo
    altura = maiuscula + cima + baixo
    eventos, anterior = [], None
    for p in tela.palavras:
        y = _meio(p.base, corpo, estilo.letra.arquivo)
        lugar = rf"\pos({p.x:.1f},{y:.1f})\fs{letras.fontsize_do_corpo(corpo, estilo.letra.arquivo):.2f}"
        cor = rf"\c{marcada}" if p.destaque else ""
        eventos.append(_evento(1, tela.inicio, tela.fim, "{" + lugar + cor + "}" + _escapar_ass(p.texto)))
        if p.fim - p.inicio < 0.01:
            continue
        x0, y0, largura = p.x - p.largura / 2 - lado, p.base - maiuscula - cima, p.largura + 2 * lado
        anda, corte = rf"\pos({x0:.1f},{y0:.1f})", ""
        if anterior and anterior[2] == p.linha:
            # A caixa desliza da palavra anterior para esta; a letra só escurece onde a caixa já chegou.
            passo = min(90, round((p.fim - p.inicio) * 500))
            anda = rf"\move({anterior[0]:.1f},{y0:.1f},{x0:.1f},{y0:.1f},0,{passo})"
            anda += rf"\fscx{anterior[1] / largura * 100:.1f}\t(0,{passo},\fscx100)"
            corte = _recorte(anterior[0], y0, anterior[1], altura)
            corte += rf"\t(0,{passo},{_recorte(x0, y0, largura, altura)})"
            eventos.append(_evento(3, p.inicio, p.inicio + passo / 1000, "{" + anterior[3] + corte
                                   + rf"\bord0\shad0\c{escrita}" + "}" + anterior[4]))
        eventos.append(_evento(2, p.inicio, p.fim, "{\\an7" + anda + rf"\bord0\shad0\c{fundo}\p1" + "}"
                               + _retangulo(largura, altura, 0.26 * corpo)))
        eventos.append(_evento(3, p.inicio, p.fim, "{" + lugar + corte + rf"\bord0\shad0\c{escrita}" + "}"
                               + _escapar_ass(p.texto)))
        anterior = (x0, largura, p.linha, lugar, _escapar_ass(p.texto))
    return eventos


def _recorte(x: float, y: float, largura: float, altura: float) -> str:
    return rf"\clip({x:.0f},{y:.0f},{x + largura:.0f},{y + altura:.0f})"


def _eventos_limpa(tela: Montada, estilo: Estilo, visual: Visual) -> list[str]:
    marcada = para_ass(cor_acesa(visual.cor, minimo=9.0))
    eventos = []
    for p in tela.palavras:
        lugar = rf"\pos({p.x:.1f},{_meio(p.base, tela.corpo, estilo.letra.arquivo):.1f})" + \
            rf"\fs{letras.fontsize_do_corpo(tela.corpo, estilo.letra.arquivo):.2f}\fad(60,0)"
        texto = _escapar_ass(p.texto)
        sombra = rf"\bord{0.13 * tela.corpo:.1f}\blur{0.1 * tela.corpo:.1f}\1a&HFF&\3a&H48&"
        eventos.append(_evento(1, tela.inicio, tela.fim, "{" + lugar + sombra + "}" + texto))
        cor = rf"\c{marcada}" if p.destaque else ""
        eventos.append(_evento(2, tela.inicio, tela.fim, "{" + lugar + r"\blur0.6" + cor + "}" + texto))
    return eventos


def _eventos_gigante(tela: Montada, estilo: Estilo, visual: Visual) -> list[str]:
    """Uma palavra por vez, que entra crescendo. A dita com mais força sai na cor do canal."""
    acesa = para_ass(cor_acesa(visual.cor))
    eventos = []
    for p in tela.palavras:
        y = _meio(p.base, tela.corpo, estilo.letra.arquivo)
        tags = rf"\pos({p.x:.1f},{y:.1f})\fs{letras.fontsize_do_corpo(tela.corpo, estilo.letra.arquivo):.2f}"
        tags += r"\fscx82\fscy82\t(0,90,0.6,\fscx100\fscy100)" + (rf"\c{acesa}" if p.destaque else "")
        eventos.append(_evento(1, tela.inicio, tela.fim, "{" + tags + "}" + _escapar_ass(p.texto)))
    return eventos


def _eventos_karaoke(tela: Montada, estilo: Estilo, visual: Visual) -> list[str]:
    """A frase branca que se enche com a cor do canal, da esquerda para a direita, junto com a voz."""
    acesa, corpo, folga = para_ass(cor_acesa(visual.cor)), tela.corpo, estilo.contorno
    eventos = []
    for p in tela.palavras:
        y = _meio(p.base, corpo, estilo.letra.arquivo)
        lugar = rf"\pos({p.x:.1f},{y:.1f})\fs{letras.fontsize_do_corpo(corpo, estilo.letra.arquivo):.2f}"
        texto = _escapar_ass(p.texto)
        eventos.append(_evento(1, tela.inicio, tela.fim, "{" + lugar + "}" + texto))
        x, topo, altura = p.x - p.largura / 2 - folga, p.base - 1.2 * corpo, 1.6 * corpo
        enche = max(1, round(1000 * min(p.fim - p.inicio, ENCHE_ATE)))
        corte = _recorte(x, topo, 0, altura) + rf"\t(0,{enche},{_recorte(x, topo, p.largura + 2 * folga, altura)})"
        eventos.append(_evento(2, p.inicio, tela.fim, "{" + lugar + corte + rf"\bord0\shad0\c{acesa}" + "}" + texto))
    return eventos


def _eventos_placa(tela: Montada, estilo: Estilo, visual: Visual) -> list[str]:
    """A frase numa placa escura de cantos redondos, com a palavra falada na cor do canal."""
    acesa, corpo = para_ass(cor_acesa(visual.cor, PRETO)), tela.corpo
    x0, y0, x1, y1 = tela.caixa
    eventos = [_evento(0, tela.inicio, tela.fim, rf"{{\an7\pos({x0:.1f},{y0:.1f})\bord0\shad0\c{para_ass(PRETO)}\1a&H26&\p1}}"
                       + _retangulo(x1 - x0, y1 - y0, 0.42 * corpo))]
    for p in tela.palavras:
        y = _meio(p.base, corpo, estilo.letra.arquivo)
        a, b = _ms(p.inicio, tela), _ms(p.fim, tela)
        tags = rf"\pos({p.x:.1f},{y:.1f})\fs{letras.fontsize_do_corpo(corpo, estilo.letra.arquivo):.2f}\bord0\shad0"
        tags += rf"\t({a},{a + 60},\c{acesa})" + (rf"\t({b},{b + 90},\c&HFFFFFF&)" if p.fim < tela.fim - 0.001 else "")
        eventos.append(_evento(1, tela.inicio, tela.fim, "{" + tags + "}" + _escapar_ass(p.texto)))
    return eventos


_DESENHAR = {
    "impacto": _eventos_impacto, "caixa": _eventos_caixa, "limpa": _eventos_limpa, "gigante": _eventos_gigante,
    "karaoke": _eventos_karaoke, "placa": _eventos_placa,
}


def emenda_da_tela(cue: Cue, emendas: Sequence[tuple[float, float, float]]) -> float | None:
    meio = (cue.inicio + cue.fim) / 2
    return next((y for a, b, y in emendas if a <= meio < b), None)


def _fundo_da_foto(tela: Montada, fotos: Sequence[tuple[float, float, Path]], do_video: Tela = VERTICAL) -> list[str]:
    """Uma mancha escura e macia atrás da legenda, só onde a foto tem texto ou detalhe demais para ler por cima."""
    eventos = []
    for inicio, fim, arquivo in fotos:
        de, ate = max(inicio, tela.inicio), min(fim, tela.fim)
        if ate - de < 0.02:
            continue
        x0, y0, x1, y1 = tela.caixa
        try:
            data = Path(arquivo).stat().st_mtime_ns  # a foto trocada pelo painel guarda o mesmo nome
        except OSError:
            data = 0
        forca = _detalhe_da_foto(str(arquivo), round(y0 / 60) * 60, round(y1 / 60) * 60, data, do_video)
        if forca <= 0:
            continue
        lugar = rf"\an7\pos({x0 - FOLGA_DA_MANCHA:.0f},{y0 - FOLGA_DA_MANCHA:.0f})\bord0\shad0\blur14"
        eventos.append(_evento(0, de, ate, "{" + lugar + rf"\c&H000000&\1a&H{round(255 * (1 - forca)):02X}&\p1" + "}"
                               + _retangulo(x1 - x0 + 2 * FOLGA_DA_MANCHA, y1 - y0 + 2 * FOLGA_DA_MANCHA, 40)))
    return eventos


@lru_cache(maxsize=128)
def _detalhe_da_foto(arquivo: str, y0: int, y1: int, data: int = 0, tela: Tela = VERTICAL) -> float:
    """De 0 (céu, parede) a MANCHA_MAXIMA (página de jornal): a mudança média entre pixels vizinhos na altura da
    legenda, com a foto do jeito que o render a corta (cobrindo a tela)."""
    from PIL import Image, ImageChops, ImageOps, ImageStat

    try:
        with Image.open(arquivo) as aberta:
            foto = ImageOps.fit(aberta.convert("L"), (tela.largura // 2, tela.altura // 2), Image.BILINEAR)
    except (OSError, ValueError):
        return MANCHA_MAXIMA
    segura = tela.largura_da_legenda
    faixa = foto.crop(((tela.largura - segura) // 4, y0 // 2, (tela.largura + segura) // 4, max(y0 + 60, y1) // 2))
    vizinha = ImageChops.offset(faixa, 1, 1)
    mudanca = ImageStat.Stat(ImageChops.difference(faixa, vizinha).crop((1, 1, faixa.width, faixa.height))).mean[0]
    return MANCHA_MAXIMA * min(1.0, max(0.0, (mudanca - DETALHE_CALMO) / (DETALHE_CHEIO - DETALHE_CALMO)))


def escrever(
    cues: list[Cue], caminho: Path, visual: Visual, emendas: Sequence[tuple[float, float, float]] = (),
    fotos: Sequence[tuple[float, float, Path]] = (), alturas: Sequence[int] = (),
) -> None:
    """`cues`: as de `telas`. `emendas`: (de, até, y) dos trechos de tela dividida, para a legenda ficar entre as
    metades. `fotos`: (de, até, arquivo) das imagens que ficam por baixo da legenda. `alturas`: a de cada tela, quando
    não é a mesma para todas (lugar_da_legenda.py)."""
    estilo = estilo_de(visual)
    eventos: list[str] = []
    for n, cue in enumerate(cues):
        if cue.fim - cue.inicio < 0.02:
            continue
        do_lugar = replace(visual, altura=alturas[n]) if alturas else visual
        tela = montar_tela(cue, do_lugar, emenda_da_tela(cue, emendas))
        eventos += _fundo_da_foto(tela, fotos, visual.tela) + _DESENHAR[visual.legenda](tela, estilo, visual)
    cabecalho = CABECALHO.format(familia=estilo.letra.familia, corpo=letras.fontsize_do_corpo(_corpo(visual), estilo.letra.arquivo),
                                 contorno=estilo.contorno, largura=visual.tela.largura, altura=visual.tela.altura)
    Path(caminho).write_text(cabecalho + "\n".join(eventos) + "\n", "utf-8", newline="\n")


def arquivos_de_fonte(visual: Visual) -> list[Path]:
    """As fontes que o ffmpeg precisa achar ao lado do .ass."""
    return [FONTES / ESTILOS[visual.legenda].letra.arquivo] if visual.nova else [FONTES / letras.MONTSERRAT_BOLD]
