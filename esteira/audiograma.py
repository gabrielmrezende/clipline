"""O corte de um programa em áudio, ou de um vídeo que é uma imagem parada: a onda da voz e o título na tela.

A onda sai do som do corte pronto, já sem os trechos tirados, e o título é o gancho do corte (sem gancho, o nome dele).
Aqui só se escreve o filtro e o desenho: quem decide que o corte é assim é o `fluxo_planos.py`, e o lugar da imagem é
do `quadro_filtros.py`.
"""

from collections.abc import Callable, Sequence
from pathlib import Path

from esteira.caminhos import FONTES
from esteira.planos import Plano
from esteira.quadro import CARTAO, Fonte, disposicao
from esteira.quadro_filtros import VAO_DA_ONDA, lugar_do_cartao
from esteira.tela import VERTICAL, Tela

BARRAS = 48
CHEIO_DA_BARRA = 0.55  # do passo entre uma barra e a seguinte
LETRA = "Montserrat-Bold.ttf"
TITULO = VERTICAL.titulo  # x0, y0, x1, y1: o lugar que a fonte de só áudio sem capa deixa livre (ver `fonte.py`)
QUADROS_DA_ENTRADA = 15  # do título, a 30 por segundo; o último fica até o fim
LETRA_MAIOR, LETRA_MENOR, LINHAS = 124, 60, 5

Trechos = list[tuple[float, float, Plano]]


def onda(entrada: str, saida: str, largura: int, altura: int, barras: int, cor: str) -> str:
    """A onda de um som, em barras espelhadas da cor `cor` (0xRRGGBB), com o resto transparente."""
    passo = largura // barras
    vao = max(2, round(passo * (1 - CHEIO_DA_BARRA)))
    return (
        f"[{entrada}]aformat=channel_layouts=mono,dynaudnorm=f=250:g=11,showwaves=s={barras}x{altura // 2}:mode=cline:rate=30:"
        f"colors={cor}:scale=sqrt:draw=full,format=rgba,scale={passo * barras}:{altura}:flags=neighbor,"
        f"drawgrid=w={passo}:h={altura * 2}:x={passo - vao // 2}:y={altura}:t={vao}:c=black@0:replace=1[{saida}]"
    )


def _leva_onda(plano: Plano, tela: Tela) -> bool:
    """O cartão, sempre. O título sem capa, só fora do 9:16: ali a onda já vem desenhada na cópia de trabalho."""
    return disposicao(plano) == CARTAO or not tela.em_pe and bool(titulo_dos_planos([plano]))


def intervalos(segmentos: Trechos, tela: Tela = VERTICAL) -> list[tuple[float, float, Plano]]:
    """(início, fim, plano) do que leva a onda, no tempo do corte pronto; os que se encostam viram um só."""
    juntos: list[tuple[float, float, Plano]] = []
    passado = 0.0
    for de, ate, plano in segmentos:
        inicio, passado = passado, passado + ate - de
        if not _leva_onda(plano, tela):
            continue
        if juntos and abs(juntos[-1][1] - inicio) < 1e-3 and juntos[-1][2].divisao == plano.divisao:
            juntos[-1] = (juntos[-1][0], passado, plano)
        else:
            juntos.append((inicio, passado, plano))
    return juntos


def com_a_onda(partes: list[str], video: str, segmentos: Trechos, fonte: Fonte, topo_da_legenda: int, cor: str) -> str:
    """Põe a onda embaixo de cada cartão e devolve o rótulo novo do vídeo. O som do corte, [aprin], continua lá."""
    cartoes = intervalos(segmentos, fonte.tela)
    if not cartoes:
        return video
    ultimo = partes.pop()
    partes.append(ultimo.removesuffix("[aprin]") + "[avoz]")
    partes.append(f"[avoz]asplit={len(cartoes) + 1}[aprin]" + "".join(f"[aonda{i}]" for i in range(len(cartoes))))
    for i, (inicio, fim, plano) in enumerate(cartoes):
        _, altura, _, y = lugar_do_cartao(plano, fonte, topo_da_legenda)
        larga, alta = fonte.tela.onda
        base = y + altura if disposicao(plano) == CARTAO else fonte.tela.titulo[3]
        x, y = (fonte.tela.largura - larga // BARRAS * BARRAS) // 2, base + VAO_DA_ONDA
        partes.append(onda(f"aonda{i}", f"onda{i}", larga, alta, BARRAS, cor))
        partes.append(f"[{video}][onda{i}]overlay={x}:{y}:enable='between(t,{inicio:.3f},{fim:.3f})':eof_action=pass[vonda{i}]")
        video = f"vonda{i}"
    return video


def titulo_dos_planos(planos: Sequence[Plano]) -> str:
    """O título que o enquadramento pediu para ficar na tela (só áudio, sem capa), ou vazio."""
    return next((str(p["titulo"]).strip() for plano in planos for p in plano.divisao or []
                 if isinstance(p, dict) and p.get("titulo")), "")


def quebrar(texto: str, medir: Callable[[str], float], largura: float) -> list[str]:
    linhas: list[str] = []
    for palavra in texto.split():
        if linhas and medir(f"{linhas[-1]} {palavra}") <= largura:
            linhas[-1] += f" {palavra}"
        else:
            linhas.append(palavra)
    return linhas or [""]


def _equilibrar(texto: str, medir: Callable[[str], float], largura: float) -> list[str]:
    """As mesmas linhas, com comprimentos parecidos: uma palavra sozinha na última linha é a marca de título mal feito."""
    linhas = quebrar(texto, medir, largura)
    menor, maior = largura * 0.4, largura
    while maior - menor > 8:
        meio = (menor + maior) / 2
        tentativa = quebrar(texto, medir, meio)
        cabe = len(tentativa) == len(linhas) and all(medir(linha) <= meio for linha in tentativa)
        menor, maior = (menor, meio) if cabe else (meio, maior)
    return quebrar(texto, medir, maior)


def desenhar_titulo(texto: str, saida: Path, tela: Tela = VERTICAL) -> Path:
    """O título em letra grande, centralizado, num PNG transparente do tamanho do lugar dele."""
    from PIL import Image, ImageDraw, ImageFont

    x0, y0, x1, y1 = tela.titulo
    largura, altura = x1 - x0, y1 - y0
    imagem = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(imagem)
    for tamanho in range(LETRA_MAIOR, LETRA_MENOR - 1, -4):
        letra = ImageFont.truetype(str(FONTES / LETRA), tamanho)

        def medir(t: str, letra=letra) -> float:
            return desenho.textlength(t, font=letra)

        linhas, passo = _equilibrar(texto, medir, largura - 8), round(tamanho * 1.14)
        cabe = len(linhas) <= LINHAS and passo * len(linhas) <= altura and all(medir(linha) <= largura for linha in linhas)
        if cabe:
            break
    else:
        linhas = linhas[:altura // passo]
    y = (altura - passo * len(linhas)) / 2
    for linha in linhas:
        desenho.text(((largura - medir(linha)) / 2, y), linha, font=letra, fill=(255, 255, 255, 255))
        y += passo
    imagem.save(saida)
    return saida


def filtro_do_titulo(entrada: int, video: str, saida: str, tela: Tela = VERTICAL) -> str:
    """O título fica na tela o corte todo, e entra subindo um pouco, de leve."""
    x0, y0, _, _ = tela.titulo
    return (
        f"[{entrada}:v]format=rgba,loop=loop={QUADROS_DA_ENTRADA}:size=1:start=0,setpts=N/30/TB,"  # um PNG tem um quadro só
        f"fade=t=in:st=0:d=0.35:alpha=1[{saida}t];"
        f"[{video}][{saida}t]overlay={x0}:'{y0}+24*pow(1-min(t/0.5,1),3)':eof_action=repeat[{saida}]"
    )
