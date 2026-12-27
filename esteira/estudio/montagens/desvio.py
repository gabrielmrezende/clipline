"""A legenda sai de cima do texto que já vem na imagem: a legenda queimada, a tarja de nome, o slide.

`analise.textos` diz onde há letras no arquivo; aqui essas áreas vão para a tela, com o foco e a caixa de cada item. As
telas de legenda seguidas andam juntas, para uma altura só, fora do outro texto e dos rostos; sem espaço, a letra diminui um
pouco. Sem lugar livre, ela fica onde estava: nada é apagado da gravação."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from esteira.estudio.linha import Caixa, Texto, Trilha, Visual

FOLGA = 0.012  # da altura da tela, entre a legenda e o outro texto
PASSO = 0.01
DO_ROSTO, DO_TEXTO = 2.5, 4.0  # quanto cobrir um rosto, ou outro texto, pesa contra andar a tela inteira (1)
JUNTAS = 3.0  # segundos sem texto na imagem, entre dois trechos com texto, em que a legenda ainda não volta ao lugar dela
TAMANHOS = (1.0, 0.88, 0.78)  # da letra, quando não cabe com o tamanho escolhido
PASSAGEIRO_S, PEQUENO = 6.0, (0.14, 0.06)  # a estampa de uma camisa que passa: por menos disto, a legenda não sai do lugar
AINDA_COBRE = 0.35  # fração das telas que continuam em cima de algo: acima disto, o trecho é dividido em dois

Area = tuple[float, float, float, float]  # x0, y0, x1, y1, em frações da tela


def na_tela(c, visto, item: Visual, quadro: int, area: Area) -> Area | None:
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
            textos += [a for x in visto.analise.textos if x[0] - 0.5 <= t <= x[1] + 0.5 and (a := na_tela(c, visto, item, k, x[2:6]))]
            perto = [r for r in visto.analise.rostos if abs(r.tempo - t) < 0.3]
            rostos += [a for r in perto if (a := na_tela(c, visto, item, k, (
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


@dataclass(frozen=True)
class _Tela:
    """Uma tela da legenda e o que há em volta dela na imagem."""

    item: Texto
    letras: tuple[Area | None, ...]  # em cada um dos `TAMANHOS`
    textos: list[Area]
    rostos: list[Area]


def _menor(item: Texto, quanto: float) -> Texto:
    from esteira.estudio.letreiro import estilo_de

    return item if quanto == 1 else replace(item, tamanho=round((item.tamanho or estilo_de(item.estilo).corpo) * quanto, 4))


def _encostam(tela: _Tela, n: int, anda: float) -> tuple[bool, bool]:
    """(em cima de outro texto, em cima de um rosto), com o tamanho `n` e tantas telas para baixo."""
    letras = _andar(tela.letras[n], anda)
    # A testa coberta incomoda menos que os olhos e a boca.
    return any(_cruzam(letras, t, FOLGA) for t in tela.textos), any(_cruzam(letras, (r[0], r[1] + 0.2 * (r[3] - r[1]), r[2], r[3])) for r in tela.rostos)


def _melhor(telas: Sequence[_Tela], topo: float, base: float) -> tuple[float, int, float]:
    """(quanto anda, tamanho, fração das telas que ainda cobrem outro texto)."""
    opcoes = []
    for n, tamanho in enumerate(TAMANHOS):
        alto, baixo = min(t.letras[n][1] for t in telas), max(t.letras[n][3] for t in telas)
        for passo in range(-round(1 / PASSO), round(1 / PASSO) + 1):
            anda = passo * PASSO
            if passo and (alto + anda < topo or baixo + anda > base):
                continue
            tocam = [_encostam(t, n, anda) for t in telas]
            em_texto, em_rosto = (sum(x) / len(telas) for x in zip(*tocam))
            opcoes.append((abs(anda) + (1 - tamanho) + DO_ROSTO * em_rosto + DO_TEXTO * em_texto, anda, n, em_texto))
    _, anda, n, em_texto = min(opcoes, key=lambda o: o[:2])
    return anda, n, em_texto


def _alturas(telas: Sequence[_Tela], topo: float, base: float) -> list[tuple[float, int]]:
    """(quanto anda, tamanho) de cada tela. O trecho inteiro fica numa altura só; quando o texto da imagem muda de lugar no
    meio dele, vira dois."""
    anda, n, sobra = _melhor(telas, topo, base)
    if sobra <= AINDA_COBRE or len(telas) < 4:
        return [(anda, n)] * len(telas)
    return [x for metade in (telas[:len(telas) // 2], telas[len(telas) // 2:]) for x in _alturas(metade, topo, base)]


def _trechos(telas: Sequence[_Tela], fps: int) -> list[tuple[int, int]]:
    """[(da tela i, até a j)] em que a legenda está sobre outro texto, sem voltar ao lugar por pouco tempo."""
    saida: list[tuple[int, int]] = []
    for k, tela in enumerate(telas):
        if tela.letras[0] is None or not _encostam(tela, 0, 0.0)[0]:
            continue
        if saida and tela.item.inicio - telas[saida[-1][1] - 1].item.fim < JUNTAS * fps and all(
                t.letras[0] and t.item.caixa == tela.item.caixa for t in telas[saida[-1][1] - 1:k]):
            saida[-1] = saida[-1][0], k + 1
        else:
            saida.append((k, k + 1))
    # As pontas do vídeo acompanham o trecho vizinho: a legenda não abre num lugar para mudar logo depois.
    if saida and 0 < saida[0][0] and telas[saida[0][0]].item.inicio < JUNTAS * fps and all(t.letras[0] for t in telas[:saida[0][0]]):
        saida[0] = 0, saida[0][1]
    if saida and saida[-1][1] < len(telas) and telas[-1].item.fim - telas[saida[-1][1]].item.inicio < JUNTAS * fps and all(t.letras[0] for t in telas[saida[-1][1]:]):
        saida[-1] = saida[-1][0], len(telas)
    return saida


def _passageiro(telas: Sequence[_Tela], fps: int) -> bool:
    """Um texto pequeno que cruza a legenda por pouco tempo. Mudar de altura por ele chama mais atenção que ele."""
    tocados = [t for tela in telas for t in tela.textos if _cruzam(tela.letras[0], t, FOLGA)]
    return telas[-1].item.fim - telas[0].item.inicio < PASSAGEIRO_S * fps and all(t[2] - t[0] < PEQUENO[0] and t[3] - t[1] < PEQUENO[1] for t in tocados)


def desviar(c, trilhas: Sequence[Trilha]) -> list[Trilha]:
    from esteira.estudio.conferir_linha import AREAS_LIVRES, forma

    vistos = {v.arquivo: v for v in c.materiais if v.medidas and v.medidas.largura}
    if not any(v.analise.textos for v in vistos.values()):
        return list(trilhas)
    visuais = [i for t in trilhas if t.tipo == "visual" for i in t.itens if isinstance(i, Visual) and i.arquivo in vistos]
    _, topo, _, base = AREAS_LIVRES[forma(*c.tamanho)]
    saida, mudou = [], 0
    for trilha in trilhas:
        if trilha.papel != "legenda" or trilha.tipo != "texto":
            saida.append(trilha)
            continue
        itens = list(trilha.itens)
        telas = [_Tela(i, tuple(_letras(_menor(i, x), c) for x in TAMANHOS), *_em_volta(c, visuais, vistos, i.inicio, i.fim)) for i in itens]
        for a, b in _trechos(telas, c.fps):
            if _passageiro(telas[a:b], c.fps):
                continue
            for k, (anda, n) in enumerate(_alturas(telas[a:b], topo, base), a):
                if not anda and not n:
                    continue
                item = _menor(itens[k], TAMANHOS[n])
                meio = item.caixa.y + item.caixa.h / 2 + anda
                h = min(item.caixa.h, 2 * (meio - topo), 2 * (base - meio))
                caixa = Caixa(item.caixa.x, round(meio - h / 2, 4), item.caixa.w, round(h, 4))
                itens[k], mudou = replace(item, caixa=caixa, motivo=item.motivo or "saiu de cima do texto que já está na imagem"), mudou + 1
        saida.append(replace(trilha, itens=tuple(itens)))
    if mudou:
        c.avisos.append("A gravação já tem texto na imagem: a legenda mudou de altura para não ficar por cima dele.")
    return saida


__all__ = ["desviar"]
