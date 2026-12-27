"""Quem está falando em cada momento do corte, para o enquadramento mostrar essa pessoa e não quem ouve.

Três pistas, somadas num modelo só ao longo do corte inteiro:

1. a boca: nos quadros do vídeo, quanto os lábios mudam de um quadro para o outro, sem o balanço da cabeça;
2. a voz: com `vozes.json`, cada voz fica com a pessoa cuja boca mais mexe enquanto ela soa (`ligar_pela_boca`);
3. a continuidade: quem falava no plano fechado continua falando quando a câmera abre, até algo dizer o contrário.

Sem certeza, o trecho fica sem ninguém (`pessoa=None`) e o enquadramento mostra todos: nunca a pessoa errada sozinha.
Os rostos só são comparados entre si, dentro do episódio: nada aqui diz o nome de ninguém.
"""

import math
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from esteira.enquadrar import TrechoVoz
from esteira.midia import ErroMidia, binario
from esteira.rostos import MODELO_DETECTOR, MODELOS, Deteccao

QUADROS_POR_SEGUNDO = 15
LARGURA_MAXIMA = 1280
LADO = 256  # o recorte de cada rosto, em pixels
MARGEM = 2.2  # o recorte tem esta quantidade de alturas do rosto
CANONICO = 128  # o rosto alinhado, com os olhos e os cantos da boca sempre no mesmo lugar
PONTOS = ((44, 44), (84, 44), (64, 68), (48, 92), (80, 92))  # olhos, nariz e cantos da boca no rosto alinhado
LABIOS = (82, 104, 46, 82)  # y0, y1, x0, x1 no rosto alinhado
OLHOS = (34, 62, 34, 94)
FOLGA_DO_CASAMENTO = 3
PESO_DOS_OLHOS = 0.5
TRILHA_MINIMA = 1.0  # s

PASSO = 0.5
# Medido em 11 trechos de dois programas, rotulados à mão, em planos com duas pessoas ou mais e janelas de 0,5 s: a boca
# de quem fala muda 0,12 em média (desvio 0,05); a de quem ouve, 0,05 (desvio 0,05).
MEIO = 0.08
INCLINACAO = 22.0
EVIDENCIA_MAXIMA = 1.6
FORA_DA_IMAGEM = -0.35  # a pessoa falar sem aparecer
NINGUEM = -0.45  # a voz ser de alguém que nunca aparece (narração)
ROSTO_SOZINHO = 0.7  # num plano fechado, quem aparece costuma ser quem fala
TROCA = 3.5  # o custo de passar a palavra
TROCA_COM_PAUSA = 2.2
VOZ_LIGADA = 2.5  # quanto vale a voz já ligada a uma pessoa
CERTEZA = 0.75
LIGACAO_MINIMA = 3.0
BOCA_DECIDIDA = 0.3
CONCORDANCIA_MINIMA = 0.7  # medido: 0,75 a 1,0 com as vozes certas; 0,5 a 0,6, no comum, com elas embaralhadas
GANHO_MINIMO = 0.5  # quem fala quase o tempo todo "combina" com qualquer voz; 0 é o acaso e 1, o acordo perfeito
QUASE_SO_ELA = 0.95
CONTRARIO_LONGO = 3.0  # s seguidos com a boca de outra pessoa mexendo e a desta parada: a voz não é só dela
CONCORDANCIA_DE_QUEM_FALA_SOZINHO = 0.8
TEMPO_PARA_LIGAR = 8.0  # s de fala com certeza, na ligação pela maioria das vezes
MAIORIA = 0.8
MESMA_VOZ = 10.0  # s sem certeza entre duas falas da mesma pessoa, com a mesma voz soando o tempo todo
SEM_VOZES = 3.0  # o mesmo, quando não há vozes separadas para confirmar
PALPITE_SOLTO = 0.5  # fração da fala de uma voz: menos que isso com a mesma pessoa, a boca só mexeu ali por acaso
VOZ_OUVIDA = 10  # passos com a boca decidida; voz que soou menos que isso não diz se a separação é boa
VEZ_CURTA = 2.5  # s; vezes de falar mais curtas que isso, coladas, são troca rápida, risada ou fala por cima


@dataclass
class Movimento:
    """Quanto a boca de uma pessoa mudou em `tempo` (segundos do episódio)."""

    tempo: float
    pessoa: str
    valor: float


@dataclass
class Fala:
    inicio: float
    fim: float
    pessoa: str | None  # None: ninguém com certeza
    certeza: float


# --- o vídeo ----------------------------------------------------------------------------------------------------------


def _quadros(video: Path, inicio: float, fim: float, largura: int, altura: int) -> Iterator:
    """Os quadros BGR entre `inicio` e `fim`, um de cada vez: o corte inteiro não cabe na memória."""
    import numpy as np

    comando = [
        binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}",
        "-i", str(video), "-an", "-vf", f"fps={QUADROS_POR_SEGUNDO}:round=up,scale={largura}:{altura}",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    tamanho = largura * altura * 3
    with subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as processo:
        while len(dados := processo.stdout.read(tamanho)) == tamanho:
            yield np.frombuffer(dados, np.uint8).reshape(altura, largura, 3)
    if processo.returncode != 0:
        raise ErroMidia("não consegui ler os quadros do vídeo para ver quem fala")


def _pontos_do_rosto():
    """`achar(recorte)` devolve os 5 pontos do rosto do meio do recorte, ou None."""
    import cv2
    import numpy as np

    modelo = np.fromfile(str(MODELOS / MODELO_DETECTOR), dtype=np.uint8)
    yunet = cv2.FaceDetectorYN.create("onnx", modelo, np.empty(0, dtype=np.uint8), (LADO, LADO), 0.5)

    def achar(recorte):
        _, rostos = yunet.detect(recorte)
        if rostos is None:
            return None
        meio = min(rostos, key=lambda r: abs(r[0] + r[2] / 2 - LADO / 2) + abs(r[1] + r[3] / 2 - LADO / 2))
        return meio[4:14].reshape(5, 2)

    return achar


def _posicao(trilha: list[Deteccao], tempo: float) -> Deteccao:
    return min(trilha, key=lambda d: abs(d.tempo - tempo))


def _recortar(quadro, onde: Deteccao):
    import cv2
    import numpy as np

    altura, largura = quadro.shape[:2]
    lado = max(8.0, onde.altura * altura * MARGEM)
    x, y = onde.x * largura - lado / 2, onde.y * altura - lado / 2
    escala = LADO / lado
    matriz = np.float32([[escala, 0, -x * escala], [0, escala, -y * escala]])
    return cv2.warpAffine(quadro, matriz, (LADO, LADO), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), (x, y, escala)


def _alinhar(recortes: list, pontos: list, lugares: list) -> list:
    """Cada rosto na mesma posição, em cinza. Os pontos são a mediana de 7 quadros: sem isso, o tremor do detector
    pareceria a boca mexendo."""
    import cv2
    import numpy as np

    na_tela = np.stack([np.float32([(px / e + x, py / e + y) for px, py in p]) for p, (x, y, e) in zip(pontos, lugares)])
    prontos = []
    for i, (recorte, (x, y, escala)) in enumerate(zip(recortes, lugares)):
        firmes = np.median(na_tela[max(0, i - 3):i + 4], axis=0)
        matriz, _ = cv2.estimateAffinePartial2D(
            np.float32((firmes - np.float32([x, y])) * escala), np.float32(PONTOS), method=cv2.LMEDS)
        if matriz is None:
            matriz = np.float32([[CANONICO / LADO, 0, 0], [0, CANONICO / LADO, 0]])
        rosto = cv2.warpAffine(recorte, matriz, (CANONICO, CANONICO), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        prontos.append(cv2.cvtColor(rosto, cv2.COLOR_BGR2GRAY))
    return prontos


def _mudanca(antes, depois, regiao: tuple[int, int, int, int]) -> float:
    """Quanto uma parte do rosto mudou, já descontado o deslocamento dela, em relação ao contraste que ela tem."""
    import cv2
    import numpy as np

    y0, y1, x0, x1 = regiao
    f = FOLGA_DO_CASAMENTO
    molde, busca = antes[y0:y1, x0:x1], depois[y0 - f:y1 + f, x0 - f:x1 + f]
    _, _, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(busca, molde, cv2.TM_CCOEFF_NORMED))
    a = molde.astype(np.float32)
    b = busca[dy:dy + y1 - y0, dx:dx + x1 - x0].astype(np.float32)
    return float(np.abs((a - a.mean()) - (b - b.mean())).mean() / (a.std() + 8))


def movimento_da_boca(rostos_alinhados: list) -> list[float]:
    """Um valor por quadro (o primeiro repete o segundo): a mudança dos lábios menos parte da mudança dos olhos."""
    valores = [
        _mudanca(a, b, LABIOS) - PESO_DOS_OLHOS * _mudanca(a, b, OLHOS)
        for a, b in zip(rostos_alinhados, rostos_alinhados[1:])
    ]
    return valores[:1] + valores


def observar(
    video: Path, inicio: float, fim: float, trilhas: list[list[Deteccao]], pessoas: list[str],
    tamanho: tuple[int, int],
) -> list[Movimento]:
    """O movimento da boca de cada trilha de rosto (`rostos.trilhas`) entre `inicio` e `fim`."""
    longas = [(t, p) for t, p in zip(trilhas, pessoas) if t[-1].tempo - t[0].tempo >= TRILHA_MINIMA]
    if not longas:
        return []
    largura = min(LARGURA_MAXIMA, tamanho[0]) // 2 * 2
    altura = round(largura * tamanho[1] / tamanho[0] / 2) * 2
    achar = _pontos_do_rosto()
    lidos: list[tuple[list, list, list, list]] = [([], [], [], []) for _ in longas]
    movimentos: list[Movimento] = []

    def fechar(i: int) -> None:
        tempos, recortes, pontos, lugares = lidos[i]
        if len(tempos) > 2:
            valores = movimento_da_boca(_alinhar(recortes, pontos, lugares))
            movimentos.extend(Movimento(t, longas[i][1], v) for t, v in zip(tempos, valores))
        lidos[i] = ([], [], [], [])

    for n, quadro in enumerate(_quadros(video, inicio, fim, largura, altura)):
        tempo = inicio + n / QUADROS_POR_SEGUNDO
        for i, (trilha, _) in enumerate(longas):
            if not trilha[0].tempo <= tempo <= trilha[-1].tempo:
                if lidos[i][0]:
                    fechar(i)
                continue
            recorte, lugar = _recortar(quadro, _posicao(trilha, tempo))
            pontos = achar(recorte)
            if pontos is not None:
                for lista, valor in zip(lidos[i], (tempo, recorte, pontos, lugar)):
                    lista.append(valor)
    for i in range(len(longas)):
        fechar(i)
    return sorted(movimentos, key=lambda m: m.tempo)


# --- a decisão --------------------------------------------------------------------------------------------------------


def evidencia(valor: float) -> float:
    """Positiva: a boca mexe como a de quem fala; negativa: como a de quem ouve."""
    return max(-EVIDENCIA_MAXIMA, min(EVIDENCIA_MAXIMA, INCLINACAO * (valor - MEIO)))


def _passos(inicio: float, fim: float) -> list[tuple[float, float]]:
    n = max(1, math.ceil((fim - inicio) / PASSO - 1e-6))
    return [(inicio + i * PASSO, min(fim, inicio + (i + 1) * PASSO)) for i in range(n)]


def _bocas_por_passo(movimentos: list[Movimento], passos: list[tuple[float, float]]) -> list[dict[str, float]]:
    juntos: list[dict[str, list[float]]] = [{} for _ in passos]
    for m in movimentos:
        i = int((m.tempo - passos[0][0]) / PASSO)
        if 0 <= i < len(passos):
            juntos[i].setdefault(m.pessoa, []).append(m.valor)
    return [{p: evidencia(sum(v) / len(v)) for p, v in passo.items() if len(v) >= 3} for passo in juntos]


def _calado(silencios: list[tuple[float, float]], inicio: float, fim: float) -> bool:
    quieto = sum(max(0.0, min(fim, b) - max(inicio, a)) for a, b in silencios)
    return quieto > 0.6 * (fim - inicio)


def _voz_do_passo(vozes: list[TrechoVoz], inicio: float, fim: float) -> str | None:
    """A voz do passo, só quando é uma: com duas ao mesmo tempo, ela não diz de quem é a vez."""
    tempos: dict[str, float] = {}
    for v in vozes:
        dentro = min(fim, v.fim) - max(inicio, v.inicio)
        if dentro > 0:
            tempos[v.voz] = tempos.get(v.voz, 0.0) + dentro
    maior = max(tempos, key=tempos.get, default=None)
    return maior if maior and tempos[maior] >= 0.7 * sum(tempos.values()) and tempos[maior] >= 0.4 * PASSO else None


@dataclass
class Acordo:
    """O quanto uma voz combina com a boca de uma pessoa."""

    evidencia: float = 0.0  # a soma, só nos passos em que a pessoa aparece
    vitorias: int = 0  # passos em que a boca dela foi a que mais mexeu, entre as visíveis
    contrario: float = 0.0  # s: o trecho mais longo em que a voz soa, outra boca mexe e a dela não

    def __add__(self, outro: "Acordo") -> "Acordo":
        return Acordo(
            self.evidencia + outro.evidencia, self.vitorias + outro.vitorias, max(self.contrario, outro.contrario))


def ligar_pela_boca(
    movimentos: list[Movimento], vozes: list[TrechoVoz], inicio: float, fim: float
) -> dict[tuple[str, str], Acordo]:
    """{(voz, pessoa): acordo}. Vale em qualquer plano, com um rosto ou com vários."""
    passos = _passos(inicio, fim)
    acordos: dict[tuple[str, str], Acordo] = {}
    contra: dict[tuple[str, str], int] = {}
    for bocas, (a, b) in zip(_bocas_por_passo(movimentos, passos), passos):
        voz = _voz_do_passo(vozes, a, b)
        if voz is None or not bocas:
            continue
        maior = max(bocas, key=bocas.get)
        for pessoa, valor in bocas.items():
            venceu = pessoa == maior and valor >= BOCA_DECIDIDA
            perdeu = valor < 0 and bocas[maior] >= BOCA_DECIDIDA
            contra[voz, pessoa] = contra.get((voz, pessoa), 0) + 1 if perdeu else 0
            acordos[voz, pessoa] = acordos.get((voz, pessoa), Acordo()) + Acordo(
                valor, int(venceu), contra[voz, pessoa] * PASSO)
    return acordos


def escolher_ligacao(acordos: dict[tuple[str, str], Acordo], conhecidas: dict[str, str]) -> dict[str, str]:
    """{voz: pessoa}. `conhecidas` (correções do dono em pessoas.json) não mudam; cada pessoa fica com uma voz só.

    Uma voz só é ligada com evidência bastante e se a boca que mais mexe enquanto ela soa é quase sempre a da mesma
    pessoa, bem mais do que essa pessoa já fala no total. Quem fala quase o episódio inteiro nunca passa nessa última
    conta: para ela, vale não haver nenhum trecho seguido em que outra boca mexe e a dela não. Vozes separadas errado não
    passam em nada disso, e aí vale só a boca."""
    ligacao = dict(conhecidas)
    todas = max(1, sum(a.vitorias for a in acordos.values()))
    for (voz, pessoa), acordo in sorted(acordos.items(), key=lambda i: -i[1].evidencia):
        decididos = sum(a.vitorias for (v, _), a in acordos.items() if v == voz)
        if voz in ligacao or pessoa in ligacao.values() or acordo.evidencia < LIGACAO_MINIMA:
            continue
        parte = acordo.vitorias / max(1, decididos)
        no_total = sum(a.vitorias for (_, p), a in acordos.items() if p == pessoa) / todas
        sem_contrario = parte >= CONCORDANCIA_DE_QUEM_FALA_SOZINHO and acordo.contrario < CONTRARIO_LONGO
        acima_do_acaso = no_total >= QUASE_SO_ELA or (parte - no_total) / (1 - no_total) >= GANHO_MINIMO or sem_contrario
        if parte >= CONCORDANCIA_MINIMA and acima_do_acaso:
            ligacao[voz] = pessoa
    return ligacao if _vozes_confiaveis(acordos, ligacao) else dict(conhecidas)


def _vozes_confiaveis(acordos: dict[tuple[str, str], Acordo], ligacao: dict[str, str]) -> bool:
    """Numa separação boa, quase toda voz que se ouviu bastante combina com uma boca. Se a maior parte não combina com
    nenhuma, a que combinou foi por sorte."""
    ouvidas: dict[str, int] = {}
    for (voz, _), acordo in acordos.items():
        ouvidas[voz] = ouvidas.get(voz, 0) + acordo.vitorias
    muito = {voz: n for voz, n in ouvidas.items() if n >= VOZ_OUVIDA}
    return sum(n for voz, n in muito.items() if voz in ligacao) >= sum(muito.values()) / 2


def _soma_log(valores: list[float]) -> float:
    maior = max(valores)
    return maior + math.log(sum(math.exp(v - maior) for v in valores))


def _probabilidades(notas: list[list[float]], trocas: list[float]) -> list[list[float]]:
    """A probabilidade de cada estado em cada passo, vendo o corte inteiro (antes e depois)."""
    n = len(notas[0])
    ida = [list(notas[0])]
    for linha, troca in zip(notas[1:], trocas[1:]):
        outros = _soma_log(ida[-1]) - troca
        ida.append([nota + _soma_log([ida[-1][s], outros]) for s, nota in enumerate(linha)])
    volta = [[0.0] * n]
    for linha, troca in zip(reversed(notas[1:]), reversed(trocas[1:])):
        adiante = [nota + v for nota, v in zip(linha, volta[-1])]
        outros = _soma_log(adiante) - troca
        volta.append([_soma_log([adiante[s], outros]) for s in range(n)])
    volta.reverse()
    resultado = []
    for a, b in zip(ida, volta):
        juntos = [x + y for x, y in zip(a, b)]
        total = _soma_log(juntos)
        resultado.append([math.exp(j - total) for j in juntos])
    return resultado


def decidir(
    movimentos: list[Movimento], silencios: list[tuple[float, float]], vozes: list[TrechoVoz],
    ligacao: dict[str, str], inicio: float, fim: float,
) -> list[Fala]:
    """Quem fala do `inicio` ao `fim`, em trechos seguidos. Ver as três pistas no alto do arquivo."""
    passos = _passos(inicio, fim)
    bocas = _bocas_por_passo(movimentos, passos)
    estados: list[str | None] = [*sorted({m.pessoa for m in movimentos} | set(ligacao.values())), None]
    notas, trocas = [], []
    voz_antes = None
    for (a, b), boca in zip(passos, bocas):
        quieto = _calado(silencios, a, b)
        voz = _voz_do_passo(vozes, a, b)
        dono = ligacao.get(voz) if voz else None
        linha = [0.0 if quieto else NINGUEM if p is None else boca.get(p, FORA_DA_IMAGEM) for p in estados]
        if len(boca) == 1 and not quieto:
            linha[estados.index(next(iter(boca)))] += ROSTO_SOZINHO
        if dono is not None and not quieto:
            linha[estados.index(dono)] += VOZ_LIGADA
        notas.append(linha)
        trocas.append(TROCA_COM_PAUSA if quieto or (voz and voz_antes and voz != voz_antes) else TROCA)
        voz_antes = voz or voz_antes
    falas: list[Fala] = []
    for (a, b), chances in zip(passos, _probabilidades(notas, trocas)):
        certeza = max(chances)
        pessoa = estados[chances.index(certeza)] if certeza >= CERTEZA else None
        if falas and falas[-1].pessoa == pessoa:
            ultima = falas[-1]
            peso = (b - a) / (b - ultima.inicio)
            falas[-1] = Fala(ultima.inicio, b, pessoa, ultima.certeza * (1 - peso) + certeza * peso)
        else:
            falas.append(Fala(a, b, pessoa, certeza))
    return falas


def ligar_pela_maioria(cortes: list[list[Fala]], vozes: list[TrechoVoz], ligacao: dict[str, str]) -> dict[str, str]:
    """As ligações que faltam, pelo que se decidiu passo a passo. De máscara ou de longe, a boca não junta evidência para
    ligar a voz, mas o pouco que ela diz aponta quase sempre para a mesma pessoa. Só vale se ninguém mais teve uma fala
    longa com essa voz: aí a separação juntou duas pessoas numa voz só."""
    tempos: dict[str, dict[str, float]] = {}
    maiores: dict[tuple[str, str], float] = {}
    for falas in cortes:
        for fala in falas:
            for v in vozes:
                dentro = min(fala.fim, v.fim) - max(fala.inicio, v.inicio)
                if fala.pessoa is None or dentro <= 0 or v.voz in ligacao:
                    continue
                dela = tempos.setdefault(v.voz, {})
                dela[fala.pessoa] = dela.get(fala.pessoa, 0.0) + dentro
                par = v.voz, fala.pessoa
                maiores[par] = max(maiores.get(par, 0.0), dentro)
    novas = dict(ligacao)
    for voz, dela in sorted(tempos.items(), key=lambda i: -max(i[1].values())):
        pessoa = max(dela, key=dela.get)
        outras = max((t for (v, p), t in maiores.items() if v == voz and p != pessoa), default=0.0)
        certo = dela[pessoa] >= max(TEMPO_PARA_LIGAR, MAIORIA * sum(dela.values()))
        if certo and outras < CONTRARIO_LONGO and pessoa not in novas.values():
            novas[voz] = pessoa
    return novas


def sem_palpite_solto(
    falas: list[Fala], vozes: list[TrechoVoz], ligacao: dict[str, str], inicio: float, fim: float
) -> list[Fala]:
    """Se as vozes se ligaram a pessoas, menos uma, o dono dessa não é quem mexeu a boca por uns segundos no meio de uma
    fala longa dela: alguém que coça o queixo ou muda de posição. Ali não se sabe quem fala, e a tela mostra todos."""
    if not ligacao:
        return falas
    soou: dict[str, float] = {}
    for v in vozes:
        soou[v.voz] = soou.get(v.voz, 0.0) + max(0.0, min(v.fim, fim) - max(v.inicio, inicio))
    donos = [_voz_do_passo(vozes, f.inicio, f.fim) for f in falas]
    prontas = []
    for fala, voz in zip(falas, donos):
        if fala.pessoa is not None and voz is not None and voz not in ligacao:
            dela = sum(f.fim - f.inicio for f, v in zip(falas, donos) if v == voz and f.pessoa == fala.pessoa)
            if dela < PALPITE_SOLTO * soou[voz]:
                fala = Fala(fala.inicio, fala.fim, None, fala.certeza)
        prontas.append(fala)
    return prontas


def continuar_com_a_mesma_voz(falas: list[Fala], vozes: list[TrechoVoz]) -> list[Fala]:
    """O trecho sem certeza no meio da fala de alguém continua sendo dessa pessoa enquanto a voz é a mesma: a tela não
    muda de jeito porque a boca sumiu atrás da mão."""
    prontas: list[Fala] = []
    for i, fala in enumerate(falas):
        antes, depois = prontas[-1] if prontas else None, falas[i + 1] if i + 1 < len(falas) else None
        no_meio = fala.pessoa is None and antes is not None and depois is not None and antes.pessoa == depois.pessoa
        if no_meio and antes.pessoa is not None:
            soam = {v.voz for v in vozes if min(v.fim, fala.fim) - max(v.inicio, fala.inicio) >= PASSO}
            em_volta = {v.voz for v in vozes if v.inicio < depois.fim and antes.inicio < v.fim
                        and min(v.fim, depois.fim) - max(v.inicio, antes.inicio) >= PASSO}
            limite = SEM_VOZES if not vozes else MESMA_VOZ if len(soam) <= 1 and len(em_volta) == 1 else 0.0
            if fala.fim - fala.inicio <= limite:
                fala = Fala(fala.inicio, fala.fim, antes.pessoa, fala.certeza)
        if prontas and prontas[-1].pessoa == fala.pessoa and prontas[-1].fim == fala.inicio:
            ultima = prontas[-1]
            peso = (fala.fim - fala.inicio) / (fala.fim - ultima.inicio)
            prontas[-1] = Fala(ultima.inicio, fala.fim, fala.pessoa, ultima.certeza * (1 - peso) + fala.certeza * peso)
        else:
            prontas.append(fala)
    return prontas


def juntar_trocas_rapidas(falas: list[Fala]) -> list[Fala]:
    """Vezes curtas seguidas viram um trecho sem ninguém (a tela mostra todos): é onde a boca e a voz mais erram, e o
    quadro pularia de um para outro. A primeira e a última ficam como estão: podem ser o pedaço de uma vez longa."""
    prontas: list[Fala] = []
    for i, fala in enumerate(falas):
        curta = 0 < i < len(falas) - 1 and fala.fim - fala.inicio < VEZ_CURTA
        if curta and prontas and i > 1 and prontas[-1].pessoa is None and prontas[-1].fim == fala.inicio:
            prontas[-1] = Fala(prontas[-1].inicio, fala.fim, None, min(prontas[-1].certeza, fala.certeza))
        else:
            prontas.append(Fala(fala.inicio, fala.fim, None, fala.certeza) if curta else fala)
    return prontas


NAO_SEI = "?"  # a "voz" dos trechos sem certeza: sem pessoa ligada, o enquadramento mostra todos


def como_vozes(falas: list[Fala]) -> tuple[list[TrechoVoz], dict[str, str]]:
    """As falas no formato de vozes já ligadas, que o enquadramento entende: a "voz" é a própria pessoa."""
    trechos = [TrechoVoz(f.inicio, f.fim, f.pessoa or NAO_SEI) for f in falas]
    return trechos, {t.voz: t.voz for t in trechos if t.voz != NAO_SEI}
