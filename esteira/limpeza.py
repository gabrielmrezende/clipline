import re
from collections.abc import Callable, Sequence

from esteira import config, idiomas
from esteira.modelos import Edicao, Palavra
from esteira.tiradas import Tirada

PAUSA_LONGA = 0.5
PAUSA_MANTIDA = 0.15
MARGEM = 0.05
PROTEGIDAS = idiomas.PROTEGIDAS[idiomas.PADRAO]  # o padrão; a limpeza usa a lista do idioma do canal
SILENCIO_SUFICIENTE = 0.7  # fração da pausa que precisa estar em silêncio no áudio para ser cortada
PAUSA_COM_SOM = "pausa com som mantida"

TemSom = Callable[[float, float], bool]


def cobertura(de: float, ate: float, intervalos: list[tuple[float, float]]) -> float:
    """Fração de [de, ate] coberta pelos intervalos."""
    if ate <= de:
        return 1.0
    coberto = sum(max(0.0, min(ate, b) - max(de, a)) for a, b in intervalos)
    return min(1.0, coberto / (ate - de))


def tem_som_pelos_silencios(silencios: list[tuple[float, float]], vozes: list[tuple[float, float]] = ()) -> TemSom:
    """Uma pausa tem som se o áudio não está em silêncio na maior parte dela, ou se alguém fala nela (diarização).

    É o que impede a limpeza de cortar fala que a transcrição perdeu: riso, "uhum", fala sobreposta."""
    def tem_som(de: float, ate: float) -> bool:
        if cobertura(de, ate, silencios) < SILENCIO_SUFICIENTE:
            return True
        return any(min(ate, b) - max(de, a) > 0.3 for a, b in vozes)
    return tem_som
HESITACOES = idiomas.HESITACOES[idiomas.PADRAO]


def _normalizar(texto: str) -> str:
    return re.sub(r"[^\w-]", "", texto).lower()


def _motivo_remocao(
    palavras: list[Palavra], indice: int,
    hesitacoes: frozenset[str] = HESITACOES, protegidas: frozenset[str] = PROTEGIDAS,
) -> str | None:
    atual = _normalizar(palavras[indice].texto)
    if atual in hesitacoes:
        return "hesitação"
    texto = palavras[indice].texto
    fecha_frase = texto.endswith((".", "?", "!")) and not texto.endswith("...")
    enfase = texto.endswith((",", ";", "!", "…"))  # "muito, muito grave": repetição de propósito
    if indice + 1 < len(palavras) and atual not in protegidas and not fecha_frase and not enfase:
        seguinte = palavras[indice + 1]
        if atual == _normalizar(seguinte.texto) and seguinte.inicio - palavras[indice].fim < PAUSA_LONGA:
            return "repetição"
    return None


def _sem_as_tiradas(trecho: list[Palavra], tiradas: Sequence[Tirada]) -> tuple[list[Palavra], list[Tirada]]:
    """As palavras que ficam e as frases tiradas que estão neste trecho. Um trecho que ficaria vazio não perde nada."""
    saltos = sorted((t for t in tiradas if any(t.tem(p) for p in trecho)), key=lambda t: t.inicio)
    ficam = [p for p in trecho if not any(t.tem(p) for t in saltos)]
    return (ficam, saltos) if ficam else (trecho, [])


def _salto(
    saltos: list[Tirada], entre: list[Palavra], anterior: Palavra | None, seguinte: Palavra | None,
) -> tuple[float, float] | None:
    """O corte das frases tiradas entre duas palavras que ficam, junto com as hesitações encostadas nelas."""
    aqui = [t for t in saltos if (anterior is None or t.inicio > anterior.inicio) and (seguinte is None or t.fim < seguinte.fim)]
    if not aqui:
        return None
    de, ate = min(t.de for t in aqui), max(t.ate for t in aqui)
    if entre and anterior is not None and entre[0].inicio < min(de, aqui[0].inicio):
        de = anterior.fim + MARGEM
    if entre and seguinte is not None and entre[-1].fim > max(ate, aqui[-1].fim):
        ate = seguinte.inicio - MARGEM
    return de, ate


def planejar_limpeza(
    palavras: list[Palavra], inicio: float, fim: float, tem_som: TemSom | None = None, idioma: str | None = None,
    tiradas: Sequence[Tirada] = (),
) -> tuple[list[tuple[float, float]], list[Edicao]]:
    """Faixas mantidas e edições. Com `tem_som`, uma pausa só é cortada se o áudio confirmar o silêncio.

    `idioma` escolhe as hesitações e as repetições protegidas (sem ele, o `[transcricao] idioma` do clipline.toml).
    `tiradas`: as frases que a pessoa tirou do meio, cortadas nas emendas que cada uma já traz."""
    idioma = idioma or config.atual().transcricao_idioma
    hesitacoes, protegidas = idiomas.hesitacoes(idioma), idiomas.protegidas(idioma)
    trecho = [p for p in palavras if p.inicio >= inicio - 0.01 and p.fim <= fim + 0.01]
    trecho, saltos = _sem_as_tiradas(trecho, tiradas)
    edicoes: list[Edicao] = [Edicao(t.inicio, t.fim, t.motivo, t.texto) for t in saltos]
    mantidas: list[Palavra] = []
    entre: list[Palavra] = []
    cortes: list[tuple[float, float]] = []
    for indice, palavra in enumerate(trecho):
        motivo = _motivo_remocao(trecho, indice, hesitacoes, protegidas)
        if motivo:
            edicoes.append(Edicao(palavra.inicio, palavra.fim, motivo, palavra.texto))
            entre.append(palavra)
            continue
        if mantidas:
            anterior = mantidas[-1]
            pausa = palavra.inicio - anterior.fim
            if salto := _salto(saltos, entre, anterior, palavra):
                cortes.append(salto)
            elif entre:
                cortes.append((anterior.fim + MARGEM, palavra.inicio - MARGEM))
            elif pausa > PAUSA_LONGA:
                folga = PAUSA_MANTIDA / 2
                if tem_som is not None and tem_som(anterior.fim + folga, palavra.inicio - folga):
                    edicoes.append(Edicao(anterior.fim, palavra.inicio, PAUSA_COM_SOM, ""))
                else:
                    cortes.append((anterior.fim + folga, palavra.inicio - folga))
                    edicoes.append(Edicao(anterior.fim, palavra.inicio, "pausa", ""))
        elif salto := _salto(saltos, entre, None, palavra):
            inicio = salto[1]
        elif entre:
            inicio = palavra.inicio - MARGEM
        mantidas.append(palavra)
        entre = []
    if mantidas and (salto := _salto(saltos, entre, mantidas[-1], None)):
        fim = salto[0]
    if saltos:
        edicoes.sort(key=lambda e: e.inicio)

    faixas: list[tuple[float, float]] = []
    cursor = inicio
    for de, ate in cortes:
        if ate > de:
            faixas.append((cursor, de))
            cursor = ate
    faixas.append((cursor, fim))
    return faixas, edicoes


def remapear(t: float, faixas: list[tuple[float, float]]) -> float | None:
    acumulado = 0.0
    for de, ate in faixas:
        if de <= t <= ate:
            return acumulado + t - de
        acumulado += ate - de
    return None
