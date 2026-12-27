"""O que se vê e se ouve em cada corte: cortes de câmera, rostos, bocas e silêncios. E, disso, quem fala em cada momento.

Usado pelo `planos` (para enquadrar quem fala) e pela conferência (para cobrar que quem fala esteja na tela). As medidas
caras ficam em `trabalho/rostos.json`; o resultado, em `trabalho/falas.json`:

    {"inicio": 2183.08, "fim": 2250.4,
     "falas": [{"inicio": 2183.08, "fim": 2250.4, "pessoa": "P1", "certeza": 0.99}],
     "limites": [2183.08, 2194.79, ...], "lugares": {"P1": [[tempo, x, y, largura, altura], ...]}}
"""

import json
from bisect import bisect
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from math import ceil
from pathlib import Path

from esteira import quem_fala, rostos
from esteira.caminhos import gravar_atomico
from esteira.cortar import TRABALHO, pasta_de_trabalho, pasta_do_corte
from esteira.enquadrar import TrechoVoz
from esteira.fonte import so_audio
from esteira.midia import ErroMidia, imagem_parada, silencios, sondar
from esteira.modelos import Corte
from esteira.nitidez import com_transicoes, transicoes
from esteira.pessoas import ler_pessoas
from esteira.planos import limites_de_cena
from esteira.quem_fala import Fala, Movimento
from esteira.vozes import ErroVozes, ler_vozes

ROSTOS = "rostos.json"
FALAS = "falas.json"
TAMANHO_PADRAO = (1920, 1080)
FIGURANTES = ((0.45, 0.3), (0.7, 0.08))  # (rosto menor que isso em relação ao maior do quadro, visto em menos que isso do corte)
PERTO = 1.0  # s; a pessoa vista há mais tempo que isso não vale como lugar dela agora


@dataclass
class Leitura:
    corte: Corte
    limites: list[float]
    deteccoes: list[rostos.Deteccao]
    caminhos: list[list[int]] = field(default_factory=list)  # `rostos.trilhas`, sem quem foi colado por cima do vídeo
    bocas: list[list[float]] = field(default_factory=list)  # [tempo, número da trilha, movimento]
    silencios: list[tuple[float, float]] = field(default_factory=list)
    parado: bool = False  # só som, ou a mesma imagem do começo ao fim

    def pessoas_por_trilha(self, pessoas: list[str]) -> list[str]:
        return [pessoas[c[0]] for c in self.caminhos]

    def movimentos(self, pessoas: list[str]) -> list[Movimento]:
        donos, fora = self.pessoas_por_trilha(pessoas), self.de_passagem(pessoas)
        return [Movimento(t, donos[int(n)], v) for t, n, v in self.bocas if donos[int(n)] not in fora]

    def de_passagem(self, pessoas: list[str]) -> set[str]:
        """Quem só passa pequeno no fundo enquanto outra pessoa está perto da câmera. A boca de um rosto pequeno treme
        com a compressão, e a esteira daria a fala a quem atravessou a cena."""
        maiores: dict[float, float] = {}
        for d, p in zip(self.deteccoes, pessoas):
            if p:
                maiores[d.tempo] = max(maiores.get(d.tempo, 0.0), d.altura)
        tamanhos: dict[str, list[float]] = {}
        for d, p in zip(self.deteccoes, pessoas):
            if p:
                tamanhos.setdefault(p, []).append(d.altura / maiores[d.tempo])
        return {p for p, vistos in tamanhos.items()
                if any(max(vistos) < pequeno and len(vistos) < parte * len(maiores) for pequeno, parte in FIGURANTES)}


def tamanho_do_video(video: Path) -> tuple[int, int]:
    try:
        midia = sondar(video)
        return (midia.largura, midia.altura) if midia.largura and midia.altura else TAMANHO_PADRAO
    except (ErroMidia, OSError, ValueError):
        return TAMANHO_PADRAO


def _guardado(arquivo: Path, corte: Corte) -> dict | None:
    """O `rostos.json` deste corte com estes tempos; None se é de outro trecho ou de uma busca em quadro menor."""
    try:
        dados = json.loads(arquivo.read_text("utf-8"))
        if (dados["inicio"], dados["fim"]) != (corte.inicio, corte.fim) or dados.get("largura") != rostos.LARGURA_FINA:
            return None
        dados["deteccoes"] = [rostos.Deteccao(**d) for d in dados["deteccoes"]]
        return dados
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _da_imagem_parada(video: Path, corte: Corte) -> list[rostos.Deteccao]:
    """Os rostos do primeiro quadro, repetidos até o fim do corte."""
    achados = [d for d in rostos.detectar(video, corte.inicio, min(corte.fim, corte.inicio + rostos.PASSO), fina=True)
               if d.tempo == corte.inicio]
    quantos = max(1, ceil((corte.fim - corte.inicio) / rostos.PASSO))
    return [replace(d, tempo=corte.inicio + k * rostos.PASSO) for k in range(quantos) for d in achados]


def ler_corte(
    video: Path, destino: Path, corte: Corte, tamanho: tuple[int, int], forcar: bool = False,
    detectar: Callable | None = None, observar: Callable = quem_fala.observar,
) -> Leitura:
    """Mede o que ainda não foi medido neste corte e guarda em `trabalho/rostos.json`. Só som não tem rosto a procurar, e
    numa imagem parada (a capa, uma foto) basta um quadro: a busca inteira levava minutos para achar nada."""
    arquivo = Path(destino) / TRABALHO / ROSTOS
    dados = None if forcar else _guardado(arquivo, corte)
    novo = dados is None
    if dados is None:
        dados = {"inicio": corte.inicio, "fim": corte.fim, "largura": rostos.LARGURA_FINA}
        if so_audio(Path(destino).parent):
            dados |= {"limites": [corte.inicio, corte.fim], "deteccoes": [], "parado": True}
        elif detectar is None and imagem_parada(video, corte.inicio, corte.fim):
            dados |= {"limites": [corte.inicio, corte.fim], "deteccoes": _da_imagem_parada(video, corte), "parado": True}
        else:
            achar = detectar or (lambda v, a, b: rostos.detectar(v, a, b, fina=True))
            dados |= {"limites": com_transicoes(limites_de_cena(video, corte.inicio, corte.fim),
                                                transicoes(video, corte.inicio, corte.fim)),
                      "deteccoes": achar(video, corte.inicio, corte.fim)}
    deteccoes, limites = dados["deteccoes"], dados["limites"]
    caminhos = rostos.trilhas(deteccoes, limites)
    colados = rostos.colados_na_tela(deteccoes, caminhos, limites)
    caminhos = [c for n, c in enumerate(caminhos) if n not in colados]
    if "bocas" not in dados:
        novo = True
        numeradas = [str(n) for n in range(len(caminhos))]
        trilhas = [[deteccoes[i] for i in c] for c in caminhos]
        vistos = [] if dados.get("parado") else observar(video, corte.inicio, corte.fim, trilhas, numeradas, tamanho)
        dados["bocas"] = [[round(m.tempo, 3), int(m.pessoa), round(m.valor, 4)] for m in vistos]
        dados["silencios"] = [[round(a, 3), round(b, 3)] for a, b in silencios(video, corte.inicio, corte.fim)]
    if novo:
        guardar = {**dados, "deteccoes": [asdict(d) for d in deteccoes]}
        gravar_atomico(pasta_de_trabalho(destino) / ROSTOS, json.dumps(guardar))
    return Leitura(corte, limites, deteccoes, caminhos, dados["bocas"], [tuple(s) for s in dados["silencios"]], dados.get("parado", False))


def identificar(leituras: list[Leitura], conhecidas: dict[str, list[float]]) -> tuple[list[list[str]], dict[str, list[float]]]:
    """Quem é quem em todos os cortes: a pessoa de cada detecção ("" para quem foi colado por cima) e as assinaturas."""
    deteccoes, caminhos, comecos = [], [], []
    for leitura in leituras:
        comecos.append(len(deteccoes))
        caminhos += [[i + len(deteccoes) for i in c] for c in leitura.caminhos]
        deteccoes += leitura.deteccoes
    pessoas, assinaturas = rostos.agrupar_trilhas(deteccoes, caminhos, conhecidas)
    return [pessoas[a:a + len(leitura.deteccoes)] for a, leitura in zip(comecos, leituras)], assinaturas


def achar_falas(
    leituras: list[Leitura], pessoas: list[list[str]], vozes: list[TrechoVoz], conhecidas: dict[str, str]
) -> tuple[dict[str, str], dict[int, list[Fala]]]:
    """A ligação {voz: pessoa}, aprendida em todos os cortes, e quem fala em cada um deles."""
    movimentos = [leitura.movimentos(donos) for leitura, donos in zip(leituras, pessoas)]
    acordos: dict[tuple[str, str], quem_fala.Acordo] = {}
    for leitura, mexidas in zip(leituras, movimentos):
        for par, acordo in quem_fala.ligar_pela_boca(mexidas, vozes, leitura.corte.inicio, leitura.corte.fim).items():
            acordos[par] = acordos.get(par, quem_fala.Acordo()) + acordo
    ligacao = quem_fala.escolher_ligacao(acordos, conhecidas)

    def decidir() -> list[list[Fala]]:
        return [quem_fala.decidir(mexidas, leitura.silencios, vozes, ligacao, leitura.corte.inicio, leitura.corte.fim)
                for leitura, mexidas in zip(leituras, movimentos)]

    decididas = decidir()
    completa = quem_fala.ligar_pela_maioria(decididas, vozes, ligacao)
    if completa != ligacao:
        ligacao = completa
        decididas = decidir()
    prontas = {}
    for leitura, falas in zip(leituras, decididas):
        falas = quem_fala.sem_palpite_solto(falas, vozes, ligacao, leitura.corte.inicio, leitura.corte.fim)
        prontas[leitura.corte.numero] = quem_fala.continuar_com_a_mesma_voz(falas, vozes)
    return ligacao, prontas


def gravar_falas(destino: Path, leitura: Leitura, pessoas: list[str], falas: list[Fala]) -> None:
    lugares: dict[str, list[list[float]]] = {}
    for d, pessoa in zip(leitura.deteccoes, pessoas):
        if pessoa:
            lugares.setdefault(pessoa, []).append([round(v, 4) for v in (d.tempo, d.x, d.y, d.largura, d.altura)])
    dados = {"inicio": leitura.corte.inicio, "fim": leitura.corte.fim, "falas": [asdict(f) for f in falas],
             "limites": leitura.limites, "lugares": lugares}
    gravar_atomico(pasta_de_trabalho(destino) / FALAS, json.dumps(dados))


@dataclass
class QuemOnde:
    """Quem fala e onde cada pessoa está na imagem do episódio, para conferir o corte pronto."""

    falas: list[Fala]
    lugares: dict[str, list[list[float]]]
    limites: list[float] = field(default_factory=list)  # os cortes de câmera

    def falando(self, tempo: float) -> str | None:
        return next((f.pessoa for f in self.falas if f.inicio <= tempo < f.fim), None)

    def lugar(self, pessoa: str, tempo: float) -> tuple[float, float, float, float] | None:
        """O rosto (x, y, largura, altura em frações do quadro) perto de `tempo`; None se a pessoa não aparece. Só vale
        o que foi visto na mesma cena: um instante depois do corte de câmera, a pessoa está em outro lugar."""
        cena = bisect(self.limites, tempo)
        vistos = [p for p in self.lugares.get(pessoa, []) if bisect(self.limites, p[0]) == cena]
        perto = min(vistos, key=lambda p: abs(p[0] - tempo), default=None)
        return tuple(perto[1:]) if perto is not None and abs(perto[0] - tempo) <= PERTO else None


def ler_falas(destino: Path, corte: Corte) -> QuemOnde | None:
    """O `falas.json` do corte; None se não existe, se é de outro trecho ou se está ilegível."""
    try:
        dados = json.loads((Path(destino) / TRABALHO / FALAS).read_text("utf-8"))
        if (dados["inicio"], dados["fim"]) != (corte.inicio, corte.fim):
            return None
        return QuemOnde([Fala(**f) for f in dados["falas"]], dados["lugares"], dados["limites"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def falas_do_corte(pasta: Path, corte: Corte) -> QuemOnde | None:
    """Quem fala neste corte: o que o `planos` gravou ou, num corte feito sem isso, medido agora (só neste corte).
    None: os modelos de rosto não estão no computador."""
    destino = pasta_do_corte(pasta, corte)
    prontas = ler_falas(destino, corte)
    if prontas is not None:
        return prontas
    if not all((rostos.MODELOS / m).is_file() for m in (rostos.MODELO_DETECTOR, rostos.MODELO_RECONHECEDOR)):
        return None
    video = Path(json.loads((Path(pasta) / "episodio.json").read_text("utf-8"))["video"])
    try:
        vozes = ler_vozes(pasta)
    except ErroVozes:
        vozes = []
    existente = ler_pessoas(pasta) or ({}, {}, {})
    leituras = [ler_corte(video, destino, corte, tamanho_do_video(video))]
    pessoas, _ = identificar(leituras, existente[1])
    _, falas = achar_falas(leituras, pessoas, vozes, existente[0])
    gravar_falas(destino, leituras[0], pessoas[0], falas[corte.numero])
    return ler_falas(destino, corte)
