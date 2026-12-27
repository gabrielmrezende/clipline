"""A legenda sai de cima do texto que já vem na imagem: a legenda queimada, a tarja de nome, o slide.

`analise.textos` diz onde há letras no arquivo; aqui essas áreas vão para a tela, com o foco e a caixa de cada item, e cada
tela de legenda anda só o que precisa. Sem lugar livre, ela fica onde estava: nada é apagado da gravação."""

from collections.abc import Sequence
from dataclasses import replace

from esteira.estudio.linha import Caixa, Texto, Trilha, Visual

FOLGA = 0.012  # da altura da tela, entre a legenda e o outro texto
PASSO = 0.01
DO_ROSTO = 1.5  # quanto cobrir um rosto pesa, contra andar a tela inteira (1)
JUNTAS = 1.0  # segundos entre duas telas que ainda ficam na mesma altura

Area = tuple[float, float, float, float]  # x0, y0, x1, y1, em frações da tela


def _na_tela(c, visto, item: Visual, quadro: int, area: Area) -> Area | None:
    """A área do arquivo como ela aparece no quadro `quadro` do item; None se o enquadramento a deixou de fora."""
    from esteira.estudio.montagens.pecas import janela_mostrada
    from esteira.estudio.movimento import foco_no_quadro

    caixa = item.caixa
    if item.encaixe == "cobrir":
        w, h = janela_mostrada(visto, c, caixa, item.zoom)
        fx, fy = foco_no_quadro(item.foco, quadro)
        x, y = (min(max(f - lado / 2, 0.0), 1 - lado) for f, lado in ((fx, w), (fy, h)))
    else:  # a imagem inteira, encolhida no meio da caixa
        largura, altura = c.tamanho
        da_caixa = caixa.w * largura / (caixa.h * altura)
        da_imagem = visto.medidas.largura / visto.medidas.altura
        w, h = max(1.0, da_caixa / da_imagem), max(1.0, da_imagem / da_caixa)
        x, y = (1 - w) / 2, (1 - h) / 2
    x0, x1 = ((v - x) / w for v in (area[0], area[2]))
    y0, y1 = ((v - y) / h for v in (area[1], area[3]))
    x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)
    if x1 - x0 < 0.01 or y1 - y0 < 0.004:
        return None
    return caixa.x + x0 * caixa.w, caixa.y + y0 * caixa.h, caixa.x + x1 * caixa.w, caixa.y + y1 * caixa.h


def _em_volta(c, visuais: Sequence[Visual], vistos: dict, inicio: int, fim: int) -> tuple[list[Area], list[Area]]:
    """(os textos, os rostos) que aparecem na tela entre os dois quadros."""
    textos, rostos = [], []
    for item in visuais:
        visto = vistos.get(item.arquivo)
        if visto is None or item.fim <= inicio or item.inicio >= fim or item.opacidade < 0.4:
            continue
        for quadro in {max(inicio, item.inicio), (max(inicio, item.inicio) + min(fim, item.fim)) // 2, min(fim, item.fim) - 1}:
            k = quadro - item.inicio
            t = item.entrada_us / 1e6 + k / c.fps * item.velocidade
            textos += [a for x in visto.analise.textos if x[0] - 0.5 <= t <= x[1] + 0.5 and (a := _na_tela(c, visto, item, k, x[2:6]))]
            perto = [r for r in visto.analise.rostos if abs(r.tempo - t) < 0.3]
            rostos += [a for r in perto if (a := _na_tela(c, visto, item, k, (
                r.x - r.largura / 2, r.y - r.altura / 2, r.x + r.largura / 2, r.y + r.altura / 2)))]
    return textos, rostos


def _cruzam(a: Area, b: Area, folga: float = 0.0) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] - folga < b[3] and b[1] - folga < a[3]


def _letras(item: Texto, c) -> Area | None:
    """O que o texto ocupa de verdade: a caixa dele costuma ser bem maior."""
    from esteira.estudio.letreiro import dispor

    largura, altura = c.tamanho
    d = dispor(item, largura, altura, c.idioma)
    if not d.linhas:
        return None
    x0, x1 = min(x for x, _, _ in d.linhas), max(x + w for x, _, w in d.linhas)
    y0, y1 = min(b for _, b, _ in d.linhas) - d.subida, max(b for _, b, _ in d.linhas) + 0.28 * d.corpo
    return x0 / largura, y0 / altura, x1 / largura, y1 / altura


def _andar(area: Area, quanto: float) -> Area:
    return area[0], area[1] + quanto, area[2], area[3] + quanto


def desviar(c, trilhas: Sequence[Trilha]) -> list[Trilha]:
    from esteira.estudio.conferir_linha import AREAS_LIVRES

    vistos = {v.arquivo: v for v in c.materiais if v.medidas and v.medidas.largura and v.analise.textos}
    visuais = [i for t in trilhas if t.tipo == "visual" for i in t.itens if isinstance(i, Visual) and i.arquivo in vistos]
    if not visuais:
        return list(trilhas)
    _, topo, _, base = AREAS_LIVRES[c.orientacao]
    saida, mudou = [], 0
    for trilha in trilhas:
        if trilha.papel != "legenda" or trilha.tipo != "texto":
            saida.append(trilha)
            continue
        itens, antes, ate = [], 0.0, -10 * c.fps
        for item in trilha.itens:
            letras = _letras(item, c)
            textos, rostos = _em_volta(c, visuais, vistos, item.inicio, item.fim) if letras else ([], [])
            quanto = 0.0
            if letras and any(_cruzam(letras, t, FOLGA) for t in textos):
                livres = [d for n in range(round(1 / PASSO)) for d in ({n * PASSO, -n * PASSO})
                          if letras[1] + d >= topo and letras[3] + d <= base and not any(_cruzam(_andar(letras, d), t, FOLGA) for t in textos)]
                if antes in livres and item.inicio - ate < JUNTAS * c.fps:
                    quanto = antes  # a mesma altura da tela anterior: a legenda não fica pulando
                elif livres:
                    quanto = min(livres, key=lambda d: abs(d) + DO_ROSTO * any(_cruzam(_andar(letras, d), r) for r in rostos))
            if quanto:
                meio = item.caixa.y + item.caixa.h / 2 + quanto
                h = min(item.caixa.h, 2 * (meio - topo), 2 * (base - meio))
                caixa = Caixa(item.caixa.x, round(meio - h / 2, 4), item.caixa.w, round(h, 4))
                item, mudou = replace(item, caixa=caixa, motivo=item.motivo or "saiu de cima do texto que já está na imagem"), mudou + 1
            antes, ate = quanto, item.fim
            itens.append(item)
        saida.append(replace(trilha, itens=tuple(itens)))
    if mudou:
        c.avisos.append("A gravação já tem texto na imagem: a legenda mudou de altura para não ficar por cima dele.")
    return saida


__all__ = ["desviar"]
