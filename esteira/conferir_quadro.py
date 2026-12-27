"""O enquadramento do corte pronto: rosto inteiro na tela, recorte que anda devagar e rosto nítido.

As duas primeiras são contas (`na_tela.py`) em cima do que o `planos` viu na imagem do episódio. A nitidez é medida nos
quadros do corte pronto. Cada `Defeito` diz o plano e a pessoa: é o que o conserto usa para voltar à faixa só ali.

Só reprova o rosto de quem o plano mostra. O vizinho que entra pela metade na borda é aviso: trocar o plano por causa
dele costuma tirar da tela, ou deixar pequeno, quem está falando.
"""

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from esteira.acompanhar import Amostra
from esteira.enquadrar import Cena, Rosto, enquadrar_rosto
from esteira.leitura import QuemOnde
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.na_tela import NaTela, janelas, onde_aparece
from esteira.moldura import INTEIRA
from esteira.nitidez import largura_das_bordas
from esteira.planos import Plano
from esteira.quadro import (
    CHEIO, FOLGA_DA_LEGENDA, FUNDO_LIMPO, INTEIRO, PRINCIPAL, SANGRIA, Fonte, area_do_grupo, area_do_plano, disposicao, encher_a_tela, plano_inteiro,
    preso, rostos_do_plano, seguir_na_faixa, tamanho_do_recorte,
)

PASSO = 0.25  # s entre os momentos olhados
ROSTO_INTEIRO = 0.95  # fração dos momentos com rosto em que ninguém aparece cortado
INTEIRO_DE_VERDADE = 0.97  # do rosto dentro da tela; menos que isso é rosto cortado
VISIVEL = 0.8  # do rosto: dá para ver a pessoa, mesmo com um pedaço de fora
SOBRA_NA_BORDA = 0.2  # menos que isso do rosto é um pedaço de cabelo na borda, não um rosto cortado
CORTADO_SEGUIDO = 1.0  # s
CORRERIA = 0.7  # telas por segundo; o recorte calmo anda a 0,45
PASSO_DA_VELOCIDADE = 0.1
ROSTOS_MEDIDOS = 8  # quadros do corte abertos para medir a nitidez
VISTO_PARA_SABER = 20  # medidas de um rosto (dez segundos) para dizer se é foto
TREMOR_DA_MEDIDA = 0.05  # em tamanhos de rosto; medido: fotos até 0,03, gente a partir de 0,08
CORTADO, RAPIDO, BORRADO, LEGENDA = "cortado", "rapido", "borrado", "legenda"
VIZINHO = "vizinho"  # cortado, mas o plano é de outra pessoa

Segmento = tuple[float, float, Plano]
Caixa = tuple[float, float, float, float]


@dataclass(frozen=True)
class Defeito:
    motivo: str
    plano: float  # começo do plano, no episódio
    pessoa: str  # "" quando não se sabe
    tempo: float  # do corte


def momentos(segmentos: list[Segmento], passo: float = PASSO) -> list[tuple[float, float, Plano]]:
    """(tempo do corte, tempo do episódio, plano) a cada `passo`."""
    saida, comeco = [], 0.0
    for de, ate, plano in segmentos:
        quantos = max(1, round((ate - de) / passo))
        saida += [(comeco + (k + 0.5) * (ate - de) / quantos, de + (k + 0.5) * (ate - de) / quantos, plano) for k in range(quantos)]
        comeco += ate - de
    return saida


def rostos_na_tela(quem: QuemOnde, plano: Plano, tempo: float, fonte: Fonte, topo: int) -> dict[str, NaTela]:
    """Cada pessoa que se vê nesse momento. Sem quem a própria câmera cortou, nem quem está pequeno no fundo."""
    vistas, achados = janelas(plano, tempo, fonte, topo), {}
    for pessoa in quem.lugares:
        lugar = quem.lugar(pessoa, tempo)
        if lugar is None:
            continue
        x, y, largura, altura = lugar
        if min(x - largura / 2, y - altura / 2) < SANGRIA or max(x + largura / 2, y + altura / 2) > 1 - SANGRIA:
            continue
        visto = onde_aparece(lugar, vistas)
        if visto is not None and visto.fracao >= SOBRA_NA_BORDA:
            achados[pessoa] = altura, visto
    maior = max((altura for altura, _ in achados.values()), default=0.0)
    return {pessoa: visto for pessoa, (altura, visto) in achados.items() if altura >= PRINCIPAL * maior}


def presenca(
    quem: QuemOnde, segmentos: list[Segmento], fonte: Fonte, topo: int, tempos: list[float]
) -> dict[float, bool]:
    """{instante do corte: dá para ver algum rosto?}, só nos instantes em que a câmera do episódio mostra alguém. É
    conta, sem abrir o vídeo pronto: o detector perde o rosto escuro, de lado, pequeno ou que enche a tela."""
    achados, comeco = {}, 0.0
    for de, ate, plano in segmentos:
        for t in tempos:
            if comeco <= t < comeco + ate - de:
                no_episodio = de + t - comeco
                lugares = [lugar for p in quem.lugares if (lugar := quem.lugar(p, no_episodio)) is not None]
                if lugares:
                    vistas = janelas(plano, no_episodio, fonte, topo)
                    vistos = [onde_aparece(lugar, vistas) for lugar in lugares]
                    achados[t] = any(v is not None and v.fracao >= VISIVEL for v in vistos)
        comeco += ate - de
    return achados


def so_foto(quem: QuemOnde) -> bool:
    """Os rostos do episódio são de uma foto (a capa, com uma onda ou um enfeite que se mexe)? Quem está vivo na frente da
    câmera anda ao menos um décimo do próprio rosto em meio minuto; numa foto, só treme a medida."""
    medidos = [vistos for vistos in quem.lugares.values() if len(vistos) >= VISTO_PARA_SABER]
    return bool(medidos) and not any(
        max(_vai_e_vem([v[1] for v in vistos]) / vistos[0][3], _vai_e_vem([v[2] for v in vistos]) / vistos[0][4]) > TREMOR_DA_MEDIDA
        for vistos in medidos)


def _vai_e_vem(valores: list[float]) -> float:
    """Do 5 ao 95 por cento: uma medida errada não vira movimento."""
    em_ordem = sorted(valores)
    sobra = len(em_ordem) // 20
    return em_ordem[-1 - sobra] - em_ordem[sobra]


def donos_do_plano(quem: QuemOnde, plano: Plano, fonte: Fonte, topo: int) -> set[str] | None:
    """As pessoas que o plano mostra. None: todas (a imagem inteira). Na faixa, que não guarda quem enquadrou, é quem fica
    mais perto do meio de cada parte da tela."""
    if disposicao(plano) == INTEIRO:
        return None
    nomes = {str(p["pessoa"]) for p in plano.divisao or [] if isinstance(p, dict) and p.get("pessoa")}
    if nomes:
        return nomes
    longe: dict[tuple[int, str], list[float]] = {}
    for pessoa, vistos in quem.lugares.items():
        for tempo, *lugar in vistos:
            if not plano.inicio <= tempo < plano.fim:
                continue
            for k, janela in enumerate(janelas(plano, tempo, fonte, topo)):
                x0, _, x1, _ = janela.fonte
                if x0 <= lugar[0] <= x1:
                    longe.setdefault((k, pessoa), []).append(abs(lugar[0] - (x0 + x1) / 2) / lugar[3])
    donos = set()
    for k in {k for k, _ in longe}:
        # Conta a distância e o tempo na tela: quem passou um instante pelo meio não vira o dono do plano.
        donos.add(max((p for j, p in longe if j == k), key=lambda p: sum(1 / (1 + d) for d in longe[k, p])))
    return donos


def rostos_cortados(
    quem: QuemOnde, segmentos: list[Segmento], fonte: Fonte, topo: int, coberto: Callable[[float], bool]
) -> tuple[float, list[Defeito]]:
    """(fração dos momentos com rosto em que quem o plano mostra aparece inteiro, os cortes). Quem fala conta sempre; o
    vizinho cortado sai como VIZINHO, sem baixar a fração."""
    com_rosto, defeitos, vizinhos = 0, [], []
    donos = {plano.inicio: donos_do_plano(quem, plano, fonte, topo) for _, _, plano in segmentos}
    for no_corte, tempo, plano in momentos(segmentos):
        vistos = {} if coberto(no_corte) else rostos_na_tela(quem, plano, tempo, fonte, topo)
        com_rosto += bool(vistos)
        partidos = [p for p, visto in vistos.items() if visto.fracao < INTEIRO_DE_VERDADE]
        seus = donos[plano.inicio]
        contam = [p for p in partidos if seus is None or p in seus or p == quem.falando(tempo)]
        if contam:
            defeitos.append(Defeito(CORTADO, plano.inicio, contam[0], no_corte))
        elif partidos:
            vizinhos.append(Defeito(VIZINHO, plano.inicio, partidos[0], no_corte))
    return (1 - len(defeitos) / com_rosto if com_rosto else 1.0), defeitos + vizinhos


def tamanho_de_quem_fala(
    quem: QuemOnde, segmentos: list[Segmento], fonte: Fonte, topo: int, coberto: Callable[[float], bool]
) -> float | None:
    """A altura média do rosto de quem fala, em fração da tela, nos momentos em que a câmera do episódio o mostra. Fora da
    tela conta zero. None: não se sabe quem fala, ou a câmera nunca mostra."""
    alturas = []
    for no_corte, tempo, plano in momentos(segmentos):
        pessoa = quem.falando(tempo)
        lugar = quem.lugar(pessoa, tempo) if pessoa and not coberto(no_corte) else None
        if lugar is not None:
            visto = onde_aparece(lugar, janelas(plano, tempo, fonte, topo))
            alturas.append((visto.caixa[3] - visto.caixa[1]) / fonte.tela.altura if visto is not None else 0.0)
    return sum(alturas) / len(alturas) if alturas else None


def velocidade(plano: Plano, de: float, ate: float, fonte: Fonte, topo: int) -> tuple[float, float]:
    """(o ponto mais rápido do recorte entre `de` e `ate`, em telas por segundo; quando)."""
    if not plano.trajeto and not any(p.get("trajeto") for p in plano.divisao or [] if isinstance(p, dict)):
        return 0.0, de
    pior, quando = 0.0, de
    passos = int((ate - de) / PASSO_DA_VELOCIDADE)
    antes = janelas(plano, de, fonte, topo)
    for k in range(1, passos + 1):
        tempo = de + k * PASSO_DA_VELOCIDADE
        agora = janelas(plano, tempo, fonte, topo)
        for a, b in zip(antes, agora):
            largura, altura = b.fonte[2] - b.fonte[0], b.fonte[3] - b.fonte[1]
            andou = max(abs(b.fonte[0] - a.fonte[0]) / largura, abs(b.fonte[1] - a.fonte[1]) / altura) / PASSO_DA_VELOCIDADE
            if andou > pior:
                pior, quando = andou, tempo
        antes = agora
    return pior, quando


def recortes_rapidos(segmentos: list[Segmento], fonte: Fonte, topo: int) -> tuple[float, list[Defeito]]:
    pior, comeco, defeitos = 0.0, 0.0, []
    for de, ate, plano in segmentos:
        rapidez, quando = velocidade(plano, de, ate, fonte, topo)
        pior = max(pior, rapidez)
        if rapidez > CORRERIA:
            pessoa = next((r.pessoa for r in rostos_do_plano(plano)), "")
            defeitos.append(Defeito(RAPIDO, plano.inicio, pessoa, comeco + quando - de))
        comeco += ate - de
    return pior, defeitos


def medir_bordas(video: Path, rostos: dict[float, list[Caixa]], segmentos: list[Segmento]) -> list[tuple[float, Plano, float]]:
    """(tempo do corte, plano, largura das bordas em pixels da tela) do maior rosto de um quadro por plano."""
    import numpy as np
    from PIL import Image

    por_plano: dict[float, list[tuple[float, Plano]]] = {}
    for no_corte, _, plano in momentos(segmentos):
        perto = round(no_corte * 2) / 2
        if rostos.get(perto) and abs(perto - no_corte) <= PASSO / 2 + 0.01:
            por_plano.setdefault(plano.inicio, []).append((perto, plano))
    escolhidos = [lista[len(lista) // 2] for lista in por_plano.values()]
    if len(escolhidos) > ROSTOS_MEDIDOS:
        escolhidos = [escolhidos[k * len(escolhidos) // ROSTOS_MEDIDOS] for k in range(ROSTOS_MEDIDOS)]
    medidas = []
    with tempfile.TemporaryDirectory(prefix="nitidez-") as pasta:
        for k, (tempo, plano) in enumerate(escolhidos):
            arquivo = Path(pasta) / f"{k}.png"
            try:
                executar_ffmpeg(["-ss", f"{tempo:.3f}", "-i", str(video), "-frames:v", "1", str(arquivo)])
                with Image.open(arquivo) as aberta:
                    cinza = np.asarray(aberta.convert("L"))
            except (ErroMidia, OSError):
                continue
            x0, y0, x1, y1 = max(rostos[tempo], key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
            borda = largura_das_bordas(cinza[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)])
            if borda is not None:
                medidas.append((tempo, plano, borda))
    return medidas


# --- conserto ---------------------------------------------------------------------------------------------------


def serve(plano: Plano, pessoa: str, quem: QuemOnde, fonte: Fonte, topo: int) -> bool:
    """`pessoa` aparece inteira e acima da legenda no plano."""
    bons = olhados = 0
    for tempo, *lugar in quem.lugares.get(pessoa, []):
        if plano.inicio <= tempo < plano.fim:
            visto = onde_aparece(tuple(lugar), janelas(plano, tempo, fonte, topo))
            olhados += 1
            bons += visto is not None and visto.fracao >= INTEIRO_DE_VERDADE and visto.caixa[3] <= topo - FOLGA_DA_LEGENDA / 2
    return olhados > 0 and bons >= ROSTO_INTEIRO * olhados


def _aberto_na_tela(
    plano: Plano, pessoa: str, onde: tuple[float, float], todos: list[Rosto], quem: QuemOnde, fonte: Fonte, topo: int,
) -> Plano:
    """Nas telas que não são em pé não há faixa: o recorte mais aberto que enche a tela, parado em cima de `pessoa`; se nem
    nele ela cabe direito, a imagem inteira."""
    janela = tamanho_do_recorte(1.0, fonte, *fonte.tela.tamanho)
    aberto = Plano(plano.inicio, plano.fim, round(preso(onde[0], janela.largura), 4), round(preso(onde[1], janela.altura), 4), 1.0,
                   None, [{"quadro": CHEIO, "pessoa": pessoa}])
    if serve(aberto, pessoa, quem, fonte, topo):
        return aberto
    return plano_inteiro(plano.inicio, plano.fim, encher_a_tela(INTEIRA if fonte.enche() else area_do_grupo(todos), fonte))


def de_volta_a_faixa(plano: Plano, pessoa: str, quem: QuemOnde, fonte: Fonte, topo: int) -> Plano:
    """O mesmo trecho na faixa, em cima de `pessoa`; se nem na faixa ela cabe direito, a imagem inteira. O plano que já
    mostra todos continua mostrando todos, com a imagem mais aberta."""
    todos = [Rosto(p, *lugar) for p, lista in quem.lugares.items() for t, *lugar in lista if plano.inicio <= t < plano.fim]
    if disposicao(plano) == INTEIRO:
        if not todos:
            return plano
        antes, grupo = area_do_plano(plano), area_do_grupo(todos)
        area = (*map(min, antes[:2], grupo[:2]), *map(max, antes[2:], grupo[2:]))
        return plano_inteiro(plano.inicio, plano.fim, area, plano.divisao[0].get("fundo") == FUNDO_LIMPO)
    vistos = [p for p in quem.lugares.get(pessoa, []) if plano.inicio <= p[0] < plano.fim]
    if not vistos or fonte.em_pe:
        return plano
    x, y, largura, altura = (sum(v) / len(vistos) for v in list(zip(*vistos))[1:])
    if not fonte.tela.em_pe:
        return _aberto_na_tela(plano, pessoa, (x, y), todos, quem, fonte, topo)
    rosto = Rosto(pessoa, x, y, largura, altura)
    parado = replace(enquadrar_rosto(rosto), inicio=plano.inicio, fim=plano.fim)
    amostras = {pessoa: [Amostra(t, px, py, a) for t, px, py, _, a in vistos]}
    faixa = seguir_na_faixa([parado], [Cena(plano.inicio, plano.fim, [rosto])], amostras, fonte)[0]
    if serve(faixa, pessoa, quem, fonte, topo) and velocidade(faixa, plano.inicio, plano.fim, fonte, topo)[0] <= CORRERIA:
        return faixa
    return plano_inteiro(plano.inicio, plano.fim, area_do_grupo(todos))
