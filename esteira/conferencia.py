"""Conferência do corte pronto: o que dá para medir no corte.mp4 antes de a pessoa abrir.

Formato, som, tela preta ou parada, rosto, enquadramento, legenda, pontas da fala, palavras perdidas, começo, ritmo e
créditos. Cada item sai com o que foi medido, o que fazer e, quando a esteira sabe consertar, a ação (ver
`consertos.py`). O contraste, a hora, a falta de legenda e o cartão do gancho são medidos em `conferencia_visual.py`.

Os limites de som, tela preta, legenda sobre o rosto e fala ouvida de volta partem do quality-check do contentskills
(MIT, Copyright (c) Blotato; ver THIRD_PARTY_NOTICES.md), ajustados ao formato daqui: faixa do vídeo no meio, legenda
embaixo e fundo desfocado.

Nada aqui muda o corte. Quem mede coisas caras (rostos e a transcrição de volta) entra por parâmetro.
"""

import difflib
import json
import re
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from esteira import (
    caminhos, certeza, conferir_quadro, config, correcoes, fala, foto_em_cima, idiomas, lugar_da_legenda, som, texto_na_imagem,
)
from esteira import tela as telas
from esteira.aparencia import resolver
from esteira.caminhos import FONTES
from esteira.cortar import CORTE_MP4, TRABALHO, ler_aprovados, pasta_do_corte
from esteira.conferir_quadro import Defeito
from esteira.dividida import intervalos_na_saida
from esteira.fonte import so_audio
from esteira.legenda import _chave
from esteira.leitura import QuemOnde, falas_do_corte, tamanho_do_video
from esteira.midia import ErroMidia, executar_ffmpeg, saida_ffmpeg, sondar
from esteira.modelos import Corte, Cue, Palavra
from esteira.musica import creditada
from esteira.na_tela import janelas, onde_aparece
from esteira.planos import Plano, dividir_em_segmentos
from esteira.quadro import FAIXA, Fonte, disposicao
from esteira.receita import VOLUME_MINIMO, ImagemNoVideo, Receita, duracao_principal, ler_receita
from esteira.segunda_escuta import SemEscuta, mesma_fala, modos_da_escuta, muda_o_sentido, ouvir_ondas, whisper
from esteira.tela import VERTICAL, Tela
from esteira.transcrever import ler_palavras

ARQUIVO = "conferencia.json"
FOLHA = "conferencia.jpg"
VERSAO = 4
OK, AVISO, FALHA, PULADO = "ok", "aviso", "falha", "pulado"
OLHAR = "olhar"  # a chave do que o agente viu; as outras são medidas
ROTULOS = {OLHAR: "precisa de revisão", FALHA: "não passou na conferência", AVISO: "vale olhar", PULADO: "não conferido"}

FPS = 30
ALVO_LUFS = -14.0
ABAIXO_FALHA, ABAIXO_AVISO, ACIMA_AVISO, ACIMA_FALHA = 7.0, 4.0, 2.0, 4.0  # LU em relação ao alvo
PICO_AVISO, PICO_FALHA = -0.5, 0.5  # dBTP
MARGEM_NIVELADO, PICO_NIVELADO = 1.0, -1.0  # LU e dBTP; o corte em que a esteira nivela a voz tem de sair no alvo
FAIXA_DINAMICA = 10.0  # LU
PRETO_MINIMO = 0.4
PARADO_AVISO, PARADO_FALHA = 3.0, 10.0
PRESENCA_DO_ROSTO = 0.5
QUASE_SEM_ROSTO = 0.1  # fração do corte; abaixo disso, o episódio não é de gente na tela
SEM_ROSTO = "o episódio não mostra rosto neste trecho"
SO_FOTO = "os rostos do episódio são de uma foto: ninguém fala na imagem"
SO_AUDIO = "o episódio é só áudio: não há rosto para conferir"
QUEM_FALA_NA_TELA = 0.9  # fração do tempo de fala com a pessoa que fala na tela
CALADO_MAXIMO = 1.5  # s seguidos mostrando só quem ouve, com quem fala disponível na imagem do episódio
ROSTO_VISIVEL = 0.8  # fração do rosto que precisa aparecer para contar
PASSO_DE_QUEM_FALA = 0.25
ROSTO_NA_BORDA = 0.2  # fração dos quadros com rosto em que ele encosta na borda
COBERTURA_DO_ROSTO = 0.03
BORDA_BORRADA = 14.0  # px da tela; ver `nitidez.largura_das_bordas`
MARGEM_LATERAL = 40
FOLGA_DA_BASE = 10  # px: fora do vídeo em pé, a segunda linha pode passar isto do fim da área da legenda
BASE_DOS_APPS = 1500  # y em que o Shorts e os Reels começam a cobrir o vídeo (o TikTok começa em 1440)
PERDIDAS_SEGUIDAS = 3
DIFERENCA_AVISO, DIFERENCA_FALHA = 0.08, 0.15
OUVIU = 0.7  # parte das palavras do ponto que a escuta precisa trazer para valer como ouvido
PONTOS_OUVIDOS = 6  # pontos ouvidos de novo num corte: cada um custa cerca de 1 segundo na placa
TROCAS_MOSTRADAS = 5
FOLGA_DO_PONTO = 2.0  # s ouvidos antes e depois do ponto: sozinha, uma palavra solta quase nunca é entendida
COMECO_MAXIMO = 0.6
PALAVRAS_NO_GANCHO = 5
JANELA_DO_GANCHO = 3.0
PAUSA_AVISO, PAUSA_FALHA = 1.5, 2.5
VOZ_SOLTA = 0.7  # s; voz mais curta que isso, cercada de silêncio, é um "hã"
SEM_MUDANCA = 25.0
TAMANHO_DA_FONTE = 90  # Fontsize do .ass: a altura de cada linha
CORPO_DA_FONTE = 57.4  # o corpo da Montserrat que o libass desenha com esse Fontsize (medido num quadro de verdade)
QUADROS_DA_FOLHA = 8

# (de, até) em segundos do corte -> as palavras ouvidas no corte pronto e no vídeo original, uma lista por escuta
Reescuta = Callable[[float, float], tuple[list[list[str]], list[list[str]]]]


@dataclass
class Item:
    chave: str
    estado: str
    mensagem: str
    conserto: str = ""  # o que a pessoa pode fazer
    em: float | None = None  # segundo do corte
    acao: str = ""  # o que a esteira faz sozinha: "remontar", "voz", "volume" ou "trecho"


@dataclass
class Relatorio:
    numero: int
    itens: list[Item] = field(default_factory=list)
    medidas: dict = field(default_factory=dict)
    video: str = ""  # tamanho:data do corte.mp4 conferido
    data: str = ""
    versao: int = VERSAO
    fala: list[dict] = field(default_factory=list)  # o que a segunda escuta corrigiu (`correcoes.no_corte`)

    @property
    def aprovado(self) -> bool:
        return not self.de(FALHA)

    def de(self, estado: str) -> list[Item]:
        return [i for i in self.itens if i.estado == estado]

    @property
    def avisos(self) -> list[str]:
        """Para a lista de avisos do corte: as falhas primeiro. O que não foi medido também aparece."""
        return [f"{ROTULOS[OLHAR if i.chave == OLHAR else estado]}: {i.mensagem}"
                for estado in (FALHA, AVISO, PULADO) for i in self.de(estado)]

    @property
    def revisao(self) -> str:
        """Por que a pessoa precisa rever este corte, numa frase; "" se ele passou. O que o agente viu na tela diz mais do
        que uma medida, e vem na frente."""
        falhas = sorted(self.de(FALHA), key=lambda i: i.chave != OLHAR)
        return falhas[0].mensagem if falhas else ""


def como_dict(relatorio: Relatorio) -> dict:
    return {**asdict(relatorio), "aprovado": relatorio.aprovado}


def marca_do_video(video: Path) -> str:
    dados = Path(video).stat()
    return f"{dados.st_size}:{dados.st_mtime_ns}"


def ler_relatorio(destino: Path) -> Relatorio | None:
    """A última conferência, só se for deste corte.mp4 e desta versão das regras."""
    try:
        dados = json.loads((Path(destino) / TRABALHO / ARQUIVO).read_text("utf-8"))
        dados.pop("aprovado", None)
        dados["itens"] = [Item(**i) for i in dados["itens"]]
        relatorio = Relatorio(**dados)
        atual = marca_do_video(Path(destino) / CORTE_MP4)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return relatorio if (relatorio.versao, relatorio.video) == (VERSAO, atual) else None


def _do_olhar(destino: Path) -> list[Item]:
    """O que o agente achou grave ao olhar este mesmo corte.mp4 (`olhar.py`)."""
    try:
        dados = json.loads((Path(destino) / TRABALHO / "olhar.json").read_text("utf-8"))
        if dados["video"] != marca_do_video(Path(destino) / CORTE_MP4):
            return []
        return [Item(OLHAR, FALHA, g["mensagem"], g["conserto"], g["em"]) for g in dados.get("graves") or []]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def juntar_o_olhar(destino: Path) -> Relatorio | None:
    """A conferência deste vídeo com o que o agente achou, gravada de novo. None: ele ainda não foi conferido."""
    relatorio = ler_relatorio(destino)
    if relatorio is not None:
        relatorio.itens = [i for i in relatorio.itens if i.chave != OLHAR] + _do_olhar(destino)
        _gravar(destino, relatorio)
    return relatorio


def _gravar(destino: Path, relatorio: Relatorio) -> None:
    caminhos.gravar_atomico(Path(destino) / TRABALHO / ARQUIVO, json.dumps(como_dict(relatorio), ensure_ascii=False, indent=2) + "\n",
                            newline="\n")


def _tempo(segundos: float) -> str:
    return f"{int(segundos) // 60}:{segundos % 60:04.1f}"


def _trechos(intervalos: list[tuple[float, float]], maximo: int = 4) -> str:
    texto = ", ".join(f"{_tempo(a)} a {_tempo(b)}" for a, b in intervalos[:maximo])
    return texto + (f" e mais {len(intervalos) - maximo}" if len(intervalos) > maximo else "")


# --- formato e som ----------------------------------------------------------------------------------------------


def conferir_formato(video: Path, receita: Receita) -> list[Item]:
    midia, tela = sondar(video), telas.do_visual(receita.visual)
    itens = []
    if (midia.largura, midia.altura) != tela.tamanho or abs(midia.fps - FPS) > 0.1:
        itens.append(Item("formato", FALHA, f"o vídeo saiu em {midia.largura}x{midia.altura} a {midia.fps:g} quadros por "
                          f"segundo; o certo é {tela.largura}x{tela.altura} a {FPS}", "monte o corte de novo", acao="remontar"))
    if not midia.tem_audio:
        itens.append(Item("formato", FALHA, "o vídeo saiu sem som", "monte o corte de novo", acao="remontar"))
    if midia.duracao < duracao_principal(receita) - 0.5:
        itens.append(Item("formato", FALHA, f"o vídeo tem {midia.duracao:.1f} s e a fala, {duracao_principal(receita):.1f} s: "
                          "o fim foi cortado", "monte o corte de novo", acao="remontar"))
    limite = config.atual().limite_shorts
    if midia.duracao > limite and not tela.deitada:  # o vídeo deitado entra no YouTube como um vídeo comum
        itens.append(Item("formato", AVISO, f"com {midia.duracao:.0f} s, passa do limite de {limite:g} s dos Shorts",
                          "encurte o corte"))
    return itens or [Item("formato", OK, f"{tela.largura}x{tela.altura}, {FPS} quadros por segundo, {midia.duracao:.0f} s")]


def medir_som(video: Path, duracao: float) -> dict[str, float]:
    log = saida_ffmpeg(["-t", f"{duracao:.3f}", "-i", str(video), "-vn", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    padroes = {"lufs": r"I:\s+(-?[\d.]+|-inf) LUFS", "variacao": r"LRA:\s+(-?[\d.]+) LU", "pico": r"Peak:\s+(-?[\d.]+|-inf) dBFS"}
    achados = {nome: re.findall(padrao, log) for nome, padrao in padroes.items()}
    if not achados["lufs"] or not achados["pico"]:
        raise ErroMidia("não consegui medir o volume do corte")
    return {nome: float(valores[-1]) for nome, valores in achados.items() if valores}


def julgar_som(medidas: dict[str, float], alvo: float = ALVO_LUFS, nivelado: bool = False) -> list[Item]:
    """`nivelado`: a esteira acerta a voz deste corte (`[voz] normalizar`, ou um conserto). Sem isso, o volume é o da
    gravação, e só o que atrapalha quem ouve é problema."""
    volume, pico = medidas["lufs"], medidas["pico"]
    itens = []
    if volume < -50:
        return [Item("som", FALHA, "o corte está mudo", "confira o áudio do episódio; se ele tem som, monte de novo", acao="remontar")]
    diferenca = volume - alvo
    texto = f"a voz está {'baixa' if diferenca < 0 else 'alta'} demais ({volume:.1f} LUFS; o alvo é {alvo:g})"
    conserto = "nivele a voz: [voz] normalizar = true no clipline.toml vale para todos os cortes"
    abaixo, acima = (MARGEM_NIVELADO, MARGEM_NIVELADO) if nivelado else (ABAIXO_FALHA, ACIMA_FALHA)
    if nivelado:
        texto, conserto = texto.replace(" demais", ""), "monte o corte de novo: a montagem acerta o volume"
    if diferenca < -abaixo or diferenca > acima:
        itens.append(Item("som", FALHA, texto, conserto, acao="voz"))
    elif not nivelado and (diferenca < -ABAIXO_AVISO or diferenca > ACIMA_AVISO):
        itens.append(Item("som", AVISO, texto, conserto, acao="voz"))
    if pico > PICO_FALHA:
        itens.append(Item("som", FALHA, f"o som estoura (pico de {pico:.1f} dBTP)", conserto, acao="voz"))
    elif pico > (PICO_NIVELADO if nivelado else PICO_AVISO):
        itens.append(Item("som", AVISO, f"o som está perto de estourar (pico de {pico:.1f} dBTP)", conserto, acao="voz"))
    if medidas.get("variacao", 0.0) > FAIXA_DINAMICA:
        itens.append(Item("som", AVISO, f"a voz varia muito de volume ({medidas['variacao']:.0f} LU): partes baixas somem no celular", conserto))
    return itens or [Item("som", OK, f"volume {volume:.1f} LUFS, pico {pico:.1f} dBTP")]


# --- imagem -----------------------------------------------------------------------------------------------------


def medir_imagem(video: Path, duracao: float) -> dict[str, list[tuple[float, float]]]:
    """Trechos de tela preta e de imagem parada. Em 270 px de largura: basta para isto e é várias vezes mais rápido."""
    log = saida_ffmpeg([
        "-t", f"{duracao:.3f}", "-i", str(video), "-an", "-vf",
        f"scale=270:-2,blackdetect=d={PRETO_MINIMO}:pix_th=0.06:pic_th=0.98,freezedetect=n=0.001:d={PARADO_AVISO}",
        "-f", "null", "-",
    ])
    preto = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)]
    comecos = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", log)]
    finais = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", log)]
    return {"preto": preto, "parado": list(zip(comecos, finais + [duracao] * (len(comecos) - len(finais))))}


def julgar_imagem(medidas: dict[str, list[tuple[float, float]]]) -> list[Item]:
    itens = []
    preto = medidas["preto"]
    if preto:
        itens.append(Item("imagem", FALHA, f"tela preta em {_trechos(preto)}", "monte de novo; se continuar, veja se o episódio "
                          "tem esse trecho preto", preto[0][0], "remontar"))
    parado = [(a, b) for a, b in medidas["parado"] if not any(c <= a and b <= d + 0.1 for c, d in preto)]
    longos = [(a, b) for a, b in parado if b - a >= PARADO_FALHA]
    if longos:
        itens.append(Item("imagem", FALHA, f"imagem parada em {_trechos(longos)}", "veja se o episódio travou nesse ponto",
                          longos[0][0], "remontar"))
    elif parado:
        itens.append(Item("imagem", AVISO, f"nada se mexe em {_trechos(parado)}", "ponha uma imagem ou troque o plano", parado[0][0]))
    return itens or [Item("imagem", OK, "sem tela preta nem imagem parada")]


# --- rosto e legenda --------------------------------------------------------------------------------------------


Caixa = tuple[float, float, float, float]  # x0, y0, x1, y1 em pixels da tela do corte


def _dentro(t: float, intervalos: list[tuple[float, float]]) -> bool:
    return any(a - 0.05 <= t < b + 0.05 for a, b in intervalos)


def caixas_dos_rostos(deteccoes, tela: Tela = VERTICAL) -> dict[float, list[Caixa]]:
    """As detecções do `rostos.detectar` (frações do quadro) por instante, em pixels."""
    por_tempo: dict[float, list[Caixa]] = {}
    for d in deteccoes:
        x, y, w, h = d.x * tela.largura, d.y * tela.altura, d.largura * tela.largura, d.altura * tela.altura
        por_tempo.setdefault(round(d.tempo, 2), []).append((x - w / 2, y - h / 2, x + w / 2, y + h / 2))
    return por_tempo


def julgar_rostos(
    rostos: dict[float, list[Caixa]], tempos: list[float], cobertos: list[tuple[float, float]],
    da_camera: dict[float, bool] | None = None, tela: Tela = VERTICAL,
) -> list[Item]:
    """`tempos`: todos os instantes olhados; `cobertos`: quando uma imagem tapa o vídeo. `da_camera`: ver
    `conferir_quadro.presenca`; com ela, só conta o tempo em que o episódio mostra alguém."""
    livres = [t for t in tempos if not _dentro(t, cobertos)]
    if not livres:
        return [Item("rosto", PULADO, "as imagens cobrem o corte inteiro: não há rosto para conferir")]
    na_conta = da_camera or {}
    olhados = livres if da_camera is None else [t for t in livres if t in na_conta or rostos.get(t)]
    if len(olhados) < QUASE_SEM_ROSTO * len(livres):
        return [Item("rosto", OK, SEM_ROSTO)]
    sem = [t for t in olhados if not (rostos.get(t) or na_conta.get(t))]
    presenca = 1 - len(sem) / len(olhados)
    if presenca < PRESENCA_DO_ROSTO:
        parte = "do vídeo" if da_camera is None else "do tempo em que o episódio mostra alguém"
        return [Item("rosto", AVISO, f"há rosto em só {presenca:.0%} {parte}", "ajuste o enquadramento no painel, em edição avançada", sem[0])]
    maiores = {t: max(rostos[t], key=lambda c: (c[2] - c[0]) * (c[3] - c[1])) for t in olhados if rostos.get(t)}
    cortados = [t for t, (x0, _, x1, _) in maiores.items() if x0 <= 0.005 * tela.largura or x1 >= 0.995 * tela.largura]
    if cortados and len(cortados) / len(maiores) > ROSTO_NA_BORDA:
        return [Item("rosto", FALHA, f"o rosto sai pela borda em {len(cortados) / len(maiores):.0%} do vídeo",
                     "ajuste o enquadramento no painel, em edição avançada", cortados[0])]
    return [Item("rosto", OK, f"há rosto na tela em {presenca:.0%} {'do vídeo' if len(olhados) == len(livres) else 'do tempo em que o episódio mostra alguém'}")]


@dataclass
class Instante:
    """Um momento do corte: quem fala e se essa pessoa aparece na tela."""

    tempo: float  # do corte
    plano: Plano
    pessoa: str | None  # None: ninguém com certeza
    na_fonte: bool = False  # a câmera do episódio mostra a pessoa nesse momento
    na_tela: bool = False


def acompanhar_quem_fala(quem: QuemOnde, segmentos: list[tuple[float, float, Plano]], fonte: Fonte, topo: int) -> list[Instante]:
    """Um `Instante` a cada PASSO_DE_QUEM_FALA do corte pronto."""
    instantes, inicio_na_saida = [], 0.0
    for de, ate, plano in segmentos:
        for i in range(max(1, int((ate - de) / PASSO_DE_QUEM_FALA))):
            tempo = de + (i + 0.5) * PASSO_DE_QUEM_FALA
            if tempo >= ate:
                break
            instante = Instante(inicio_na_saida + tempo - de, plano, quem.falando(tempo))
            lugar = quem.lugar(instante.pessoa, tempo) if instante.pessoa else None
            if lugar is not None:
                visto = onde_aparece(lugar, janelas(plano, tempo, fonte, topo))
                instante.na_fonte, instante.na_tela = True, visto is not None and visto.fracao >= ROSTO_VISIVEL
            instantes.append(instante)
        inicio_na_saida += ate - de
    return instantes


def _seguidos(instantes: list[Instante], maximo: float) -> list[tuple[float, float]]:
    """Os trechos em que quem fala ficou fora da tela por mais de `maximo` segundos."""
    trechos: list[list[float]] = []
    aberto = False
    for i in instantes:
        fora = i.na_fonte and not i.na_tela
        if fora and aberto:
            trechos[-1][1] = i.tempo + PASSO_DE_QUEM_FALA / 2
        elif fora:
            trechos.append([i.tempo - PASSO_DE_QUEM_FALA / 2, i.tempo + PASSO_DE_QUEM_FALA / 2])
        aberto = fora
    return [(max(0.0, a), b) for a, b in trechos if b - a > maximo]


def julgar_quem_fala(
    instantes: list[Instante], cobertos: list[tuple[float, float]], consertavel: bool, sem_dono: str = "",
) -> list[Item]:
    """`consertavel`: a esteira pode trocar o enquadramento sozinha (`achar_quem_fala` ligado). `sem_dono`: por que é
    normal, neste episódio, não saber quem fala."""
    conserto = ("ajuste o enquadramento no painel, em edição avançada" if consertavel else
                "ligue [enquadramento] achar_quem_fala = true no clipline.toml e refaça os planos deste corte")
    olhados = [i for i in instantes if not _dentro(i.tempo, cobertos)]
    sabidos = [i for i in olhados if i.pessoa]
    if not sabidos and sem_dono:
        return [Item("quem-fala", OK, sem_dono)]
    if not sabidos:
        return [Item("quem-fala", AVISO, "não dá para saber quem fala neste corte", "veja se a pessoa certa aparece")]
    possiveis = [i for i in sabidos if i.na_fonte]
    if not possiveis:
        return [Item("quem-fala", OK, "quem fala não aparece na imagem do episódio")]
    parte = sum(i.na_tela for i in possiveis) / len(possiveis)
    longos = _seguidos(olhados, CALADO_MAXIMO)
    if parte < QUEM_FALA_NA_TELA or longos:
        onde = f": {_trechos(longos)}" if longos else ""
        return [Item("quem-fala", FALHA, f"quem fala está na tela em só {parte:.0%} da fala{onde}", conserto,
                     longos[0][0] if longos else None, "quadro" if consertavel else "")]
    return [Item("quem-fala", OK, f"quem fala está na tela em {parte:.0%} da fala")]


@lru_cache(maxsize=1)
def _fonte():
    from PIL import ImageFont

    return ImageFont.truetype(str(FONTES / "Montserrat-Bold.ttf"), CORPO_DA_FONTE)


def julgar_quadro(
    parte: float, cortados: list[Defeito], rapidos: list[Defeito], bordas: list[tuple[float, Plano, float]], consertavel: bool,
) -> list[Item]:
    """`parte`: dos momentos com rosto, em quantos quem o plano mostra aparece inteiro. `bordas`: ver
    `conferir_quadro.medir_bordas`."""
    conserto, acao = "ajuste o enquadramento no painel, em edição avançada", "quadro" if consertavel else ""
    itens = []
    tempos = [d.tempo for d in cortados if d.motivo != conferir_quadro.VIZINHO]
    do_lado = _juntar_tempos([d.tempo for d in cortados if d.motivo == conferir_quadro.VIZINHO], conferir_quadro.PASSO)
    do_lado = [(a, b) for a, b in do_lado if b - a > conferir_quadro.CORTADO_SEGUIDO]
    seguidos = [(a, b) for a, b in _juntar_tempos(tempos, conferir_quadro.PASSO) if b - a > conferir_quadro.CORTADO_SEGUIDO]
    if parte < conferir_quadro.ROSTO_INTEIRO or seguidos:
        onde = _trechos(seguidos) if seguidos else _tempo(tempos[0])
        itens.append(Item("quadro", FALHA, f"há rosto cortado pela borda em {1 - parte:.0%} do vídeo: {onde}", conserto, tempos[0], acao))
    if do_lado:
        itens.append(Item("quadro", AVISO, f"o rosto de quem está ao lado aparece pela metade na borda: {_trechos(do_lado)}", conserto,
                          do_lado[0][0]))
    if rapidos:
        itens.append(Item("quadro", FALHA, f"a imagem corre atrás da pessoa rápido demais em {_tempo(rapidos[0].tempo)}", conserto,
                          rapidos[0].tempo, acao))
    borrados = [(t, plano) for t, plano, borda in bordas if borda > BORDA_BORRADA]
    if borrados:
        ampliados = [t for t, plano in borrados if disposicao(plano) != FAIXA]
        itens.append(Item("quadro", FALHA if ampliados and consertavel else AVISO, f"o rosto está borrado em {_tempo(borrados[0][0])}: o "
                          "episódio tem pouca definição para esse tamanho", "use uma versão do episódio em mais qualidade, se houver",
                          borrados[0][0], acao if ampliados else ""))
    return itens or [Item("quadro", OK, f"rostos inteiros em {parte:.0%} do tempo em que aparecem, sem movimento brusco")]


def _juntar_tempos(tempos: list[float], passo: float) -> list[tuple[float, float]]:
    """Os momentos seguidos, a cada `passo`, como trechos."""
    trechos: list[list[float]] = []
    for t in tempos:
        if trechos and t - trechos[-1][1] <= passo:
            trechos[-1][1] = t + passo / 2
        else:
            trechos.append([max(0.0, t - passo / 2), t + passo / 2])
    return [(a, b) for a, b in trechos]


def caixa_da_legenda(cue: Cue, emenda: float | None, topo: int, tela: Tela = VERTICAL) -> Caixa:
    """`emenda`: a altura do meio da legenda num trecho de duas metades; None: ela começa em `topo`."""
    largura = max(_fonte().getlength(linha) for linha in cue.linhas) * tela.letra
    altura = TAMANHO_DA_FONTE * tela.letra * len(cue.linhas)
    y = topo if emenda is None else emenda - altura / 2
    return tela.largura / 2 - largura / 2, y, tela.largura / 2 + largura / 2, y + altura


def _cobertura(rosto: Caixa, outra: Caixa) -> float:
    largura = min(rosto[2], outra[2]) - max(rosto[0], outra[0])
    altura = min(rosto[3], outra[3]) - max(rosto[1], outra[1])
    area = (rosto[2] - rosto[0]) * (rosto[3] - rosto[1])
    return max(0.0, largura) * max(0.0, altura) / area if area > 0 else 0.0


def julgar_legenda(
    cues: list[Cue], divididos: list[tuple[float, float]], rostos: dict[float, list[Caixa]], topo: int,
    caixas: list[Caixa] | None = None, *, consertavel: bool = False, tela: Tela = VERTICAL,
) -> list[Item]:
    """`cues`: as telas que aparecem (sem as que uma imagem esconde). `caixas`: onde cada uma está, quando já se sabe."""
    if not cues:
        return [Item("legenda", FALHA, "o corte está sem legenda", "prepare o corte de novo")]
    itens = []
    largas = []
    por_cima: list[float] = []
    for k, cue in enumerate(cues):
        meio = (cue.inicio + cue.fim) / 2
        caixa = caixas[k] if caixas else caixa_da_legenda(
            cue, next((getattr(d, "y", tela.altura / 2) for d in divididos if _dentro(meio, [d])), None), topo, tela)
        if caixa[0] < MARGEM_LATERAL:
            largas.append(cue)
        for t, faces in rostos.items():
            if cue.inicio <= t < cue.fim and any(_cobertura(face, caixa) > COBERTURA_DO_ROSTO for face in faces):
                por_cima.append(t)
    if largas:
        itens.append(Item("legenda", FALHA, f"a legenda encosta na borda em {_tempo(largas[0].inicio)}: \"{' '.join(largas[0].linhas)}\"",
                          "quebre a tela em duas no painel, em edição avançada", largas[0].inicio))
    if por_cima:
        itens.append(Item("legenda", FALHA, f"a legenda passa por cima do rosto em {len(por_cima)} momentos, o primeiro em "
                          f"{_tempo(min(por_cima))}", "ajuste o enquadramento no painel, em edição avançada", min(por_cima),
                          "quadro" if consertavel else ""))
    base = round(topo + 2 * TAMANHO_DA_FONTE * tela.letra)
    if not tela.em_pe and base > tela.fim_da_legenda + FOLGA_DA_BASE:
        itens.append(Item("legenda-apps", AVISO, f"a legenda vai até a altura {base}, perto demais da borda de baixo "
                          f"({tela.altura})", "peça \"legenda mais para cima\" em Refazer"))
    elif tela.em_pe and base > BASE_DOS_APPS:
        itens.append(Item("legenda-apps", AVISO, f"a legenda vai até a altura {base}, e o Shorts e os Reels cobrem o vídeo a "
                          f"partir de {BASE_DOS_APPS} com o nome e o texto do post", "suba a legenda de todos os cortes: "
                          "[legenda] altura no clipline.toml"))
    return itens or [Item("legenda", OK, f"{len(cues)} telas de legenda, fora do rosto e dentro da tela")]


# --- fala -------------------------------------------------------------------------------------------------------


def julgar_pontas(palavras: list[Palavra], corte: Corte) -> list[Item]:
    """O corte começa e termina em frase inteira, sem palavra partida."""
    from esteira.painel.troca_trecho import pode_iniciar, pode_terminar

    itens = []
    conserto = "peça \"começar na frase inteira\" em Refazer"
    dentro = [i for i, p in enumerate(palavras) if p.inicio >= corte.inicio - 0.05 and p.fim <= corte.fim + 0.05]
    if not dentro:
        return [Item("pontas", FALHA, "não há fala no trecho escolhido", "escolha outro trecho")]
    for ponta, nome in ((corte.inicio, "começo"), (corte.fim, "fim")):
        partida = next((p for p in palavras if p.inicio + 0.05 < ponta < p.fim - 0.05), None)
        if partida:
            itens.append(Item("pontas", FALHA, f"o {nome} parte a palavra \"{partida.texto}\"", conserto, acao="trecho"))
    if not itens and not pode_iniciar(palavras, dentro[0]):
        itens.append(Item("pontas", FALHA, f"começa no meio de uma frase: \"{' '.join(p.texto for p in palavras[dentro[0]:dentro[0] + 6])}\"",
                          conserto, 0.0, "trecho"))
    if not itens and not pode_terminar(palavras, dentro[-1]):
        itens.append(Item("pontas", FALHA, f"termina no meio de uma frase: \"{' '.join(p.texto for p in palavras[max(0, dentro[-1] - 5):dentro[-1] + 1])}\"",
                          conserto, acao="trecho"))
    return itens or [Item("pontas", OK, "começa e termina em frase inteira")]


def _escritas(cues: list[Cue]) -> list[str]:
    """As mesmas palavras de `_da_legenda`, como estão na tela."""
    return [p for cue in cues for p in " ".join(cue.linhas).split() if _chave(p)]


def _da_legenda(cues: list[Cue]) -> list[tuple[str, float]]:
    """(palavra normalizada, segundo) de cada palavra da legenda."""
    saida = []
    for cue in cues:
        textos = " ".join(cue.linhas).split()
        tempos = [t[0] for t in cue.palavras or []]
        passo = (cue.fim - cue.inicio) / max(1, len(textos))
        for k, texto in enumerate(textos):
            if _chave(texto):
                saida.append((_chave(texto), tempos[k] if len(tempos) == len(textos) else cue.inicio + k * passo))
    return saida


def _ouviu(palavras: list[str], escutas: list[list[str]]) -> bool:
    """Alguma das escutas tem quase todas as palavras, na ordem?"""
    procuradas = list(map(_chave, palavras))
    for ouvidas in escutas:
        blocos = difflib.SequenceMatcher(None, procuradas, ouvidas, autojunk=False).get_matching_blocks()
        if sum(b.size for b in blocos) >= OUVIU * len(procuradas):
            return True
    return False


def _seguidas(palavras: list[str], escutas: list[list[str]]) -> bool:
    """Todas, sem nada no meio: "porque tem" não está em "porque não tem"."""
    procuradas, n = list(map(_chave, palavras)), len(palavras)
    return any(ouvidas[i:i + n] == procuradas for ouvidas in escutas for i in range(len(ouvidas) - n + 1))


def _faltando(
    ditas: list[str], em: float, fim: float, tem_musica: bool, de_novo: Reescuta | None,
) -> Item | None:
    """O que a legenda diz e a escuta do corte não trouxe. None: ouvindo só esse ponto, está lá."""
    texto = " ".join(ditas[:8])
    conserto = "ouça esse ponto; se a música cobre a voz, peça \"música mais baixa\" em Refazer"
    if de_novo is None:
        return Item("palavras", FALHA, f"não se ouve \"{texto}\" em {_tempo(em)}", conserto, em,
                    "volume" if tem_musica else "")
    no_corte, na_fonte = de_novo(em, fim)
    if _ouviu(ditas, no_corte):
        return None
    if tem_musica and _ouviu(ditas, na_fonte):
        return Item("palavras", FALHA, f"a música cobre \"{texto}\" em {_tempo(em)}", conserto, em, "volume")
    if _ouviu(ditas, na_fonte):
        return Item("palavras", AVISO, f"\"{texto}\" quase não se ouve em {_tempo(em)}", "ouça esse ponto no corte", em)
    return Item("palavras", FALHA, f"a legenda diz \"{texto}\" em {_tempo(em)}, e não ouvi isso nem no vídeo original",
                "ouça esse ponto e corrija a legenda no painel", em)


def _sobrando(
    legenda: list[str], ouvidas: list[str], em: float, fim: float, muda: bool, de_novo: Reescuta | None,
) -> Item | None:
    """O que se ouve e a legenda não tem (ou tem ao contrário). None: ouvindo só esse ponto, ela está certa."""
    na_fonte = de_novo(em, fim)[1] if de_novo is not None else []
    if de_novo is not None and not (_seguidas if muda else _ouviu)(ouvidas, na_fonte):
        return None
    dito, conserto = " ".join(ouvidas[:8]), "ouça esse ponto e corrija a legenda no painel"
    if muda:
        certeza_da_troca = de_novo is not None and not _seguidas(legenda, na_fonte)
        return Item("palavras", FALHA if certeza_da_troca else AVISO,
                    f"a legenda pode dizer o contrário em {_tempo(em)}: ela tem \"{' '.join(legenda)}\", e ouvi "
                    f"\"{dito}\"", conserto, em)
    return Item("palavras", FALHA if de_novo else AVISO, f"falta na legenda \"{dito}\" em {_tempo(em)}", conserto, em)


def julgar_palavras(
    cues: list[Cue], ouvidas: list[str], tem_musica: bool = False, idioma: str = idiomas.PADRAO,
    de_novo: Reescuta | None = None, decididos: Sequence[tuple[float, float]] = (),
) -> list[Item]:
    """O corte pronto, ouvido de novo, contra a legenda, nos dois sentidos: o que ela diz e não se ouve, e o que se ouve
    e ela não diz. Uma escuta só também erra: antes de acusar, `de_novo` ouve só aquele ponto, no corte e no vídeo
    original (sem música). `decididos`: os pontos do corte em que alguém já ouviu e decidiu a legenda."""
    esperadas = _da_legenda(cues)
    if not esperadas:
        return []
    textos = [p for p in ouvidas if _chave(p)]
    chaves, ouvido, escritas = [c for c, _ in esperadas], list(map(_chave, textos)), _escritas(cues)
    iguais, achados, trocas = 0, [], []
    for operacao, a, b, c, d in difflib.SequenceMatcher(None, chaves, ouvido, autojunk=False).get_opcodes():
        if operacao == "equal":
            iguais += b - a
            continue
        em, fim = esperadas[min(a, len(esperadas) - 1)][1], esperadas[min(b, len(esperadas) - 1)][1]
        na_legenda, no_som = " ".join(escritas[a:b]), " ".join(textos[c:d])
        if mesma_fala(na_legenda, no_som, idioma):
            iguais += b - a
            continue
        diferente = f"\"{na_legenda or 'nada'}\" por \"{no_som or 'nada'}\" em {_tempo(em)}"
        if (b - a) - (d - c) >= PERDIDAS_SEGUIDAS:
            achados.append((False, diferente, b - a, lambda ditas=escritas[a:b], em=em, fim=fim: _faltando(
                ditas, em, fim, tem_musica, de_novo)))
        elif any(de - 0.3 <= em <= ate + 0.3 for de, ate in decididos):
            continue
        elif (muda := muda_o_sentido(na_legenda, no_som, idioma)) or (d - c) - (b - a) >= PERDIDAS_SEGUIDAS:
            vizinha = 1 if muda else 0  # um "não" solto se ouve em qualquer lugar: vai com a palavra de cada lado
            x, y = escritas[max(0, a - vizinha):b + vizinha], textos[max(0, c - vizinha):d + vizinha]
            achados.append((muda, diferente, b - a, lambda x=x, y=y, em=em, fim=fim, m=muda: _sobrando(
                x, y, em, fim, m, de_novo)))
        elif a < b and c < d:
            trocas.append(diferente)
    achados.sort(key=lambda achado: not achado[0])  # o que muda o sentido vem antes do limite
    itens = []
    for _, _, quantas, julgar in achados[:PONTOS_OUVIDOS]:
        if (item := julgar()) is not None:
            itens.append(item)
        else:  # quem errou foi a primeira escuta do corte
            iguais += quantas
    trocas = [diferente for _, diferente, _, _ in achados[PONTOS_OUVIDOS:]] + trocas
    itens = [i for i in itens if i.estado == FALHA] or itens
    if itens:
        return itens[:3]
    diferenca = 1 - iguais / len(chaves)
    lista = f". Ouvi diferente: {'; '.join(trocas[:TROCAS_MOSTRADAS])}" if trocas else ""
    if diferenca > DIFERENCA_FALHA:
        return [Item("palavras", FALHA, f"{diferenca:.0%} do que se ouve não bate com a legenda{lista}",
                     "ouça o corte; se a música cobre a voz, peça \"música mais baixa\" em Refazer",
                     acao="volume" if tem_musica else "")]
    if diferenca > DIFERENCA_AVISO:
        return [Item("palavras", AVISO, f"{diferenca:.0%} do que se ouve não bate com a legenda{lista}",
                     "confira os nomes e números da legenda")]
    return [Item("palavras", OK, f"a fala bate com a legenda ({1 - diferenca:.0%}){lista}")]


def julgar_gancho(cues: list[Cue], idioma: str) -> list[Item]:
    """Só o que dá para medir: fala cedo, sem enrolar. Se a frase é forte, quem julga é a nota de gancho da escolha."""
    palavras = _da_legenda(cues)
    if not palavras:
        return []
    itens = []
    if palavras[0][1] > COMECO_MAXIMO:
        itens.append(Item("gancho", AVISO, f"a fala só começa em {palavras[0][1]:.1f} s", "peça \"começar direto na fala\" em Refazer", 0.0))
    no_comeco = [c for c, t in palavras if t < JANELA_DO_GANCHO]
    if len(no_comeco) < PALAVRAS_NO_GANCHO:
        itens.append(Item("gancho", AVISO, f"só {len(no_comeco)} palavras nos {JANELA_DO_GANCHO:g} primeiros segundos", "comece por uma frase mais direta", 0.0))
    muletas = {_chave(m) for m in idiomas.muletas(idioma)}
    if palavras[0][0] in muletas:
        itens.append(Item("gancho", AVISO, f"começa com \"{cues[0].linhas[0].split()[0]}\", que não prende ninguém",
                          "peça \"começar uma frase depois\" em Refazer", 0.0))
    return itens or [Item("gancho", OK, f"{len(no_comeco)} palavras nos {JANELA_DO_GANCHO:g} primeiros segundos")]


def _maior_silencio(a: float, b: float, vozes: list[tuple[float, float]]) -> tuple[float, float]:
    """O maior pedaço sem voz entre duas palavras da legenda. Um "hã" solto no meio não acaba com a pausa."""
    cortes = [(max(a, de), min(b, ate)) for de, ate in vozes
              if de < b and ate > a and (de <= a or ate >= b or ate - de >= VOZ_SOLTA)]
    pontos = [a, *(t for par in sorted(cortes) for t in par), b]
    return max(zip(pontos[::2], pontos[1::2]), key=lambda s: s[1] - s[0])


def julgar_ritmo(
    receita: Receita, imagens: list[tuple[float, float]], sem_mudanca: float = SEM_MUDANCA,
    onde_ha_voz: Callable[[], list[tuple[float, float]] | None] = lambda: None,
) -> list[Item]:
    """`sem_mudanca`: o maior plano que o canal costuma publicar, quando o estilo dele foi medido. `onde_ha_voz`: a
    transcrição marca mal a palavra esticada e deixa de fora a que não entendeu; sem isso, as duas viram pausa."""
    duracao = duracao_principal(receita)
    itens = []
    tempos = sorted((p[0], p[1]) for cue in receita.legenda for p in cue.palavras or [[cue.inicio, cue.fim]])
    pausas = [(a[1], b[0]) for a, b in zip(tempos, tempos[1:]) if b[0] - a[1] > PAUSA_AVISO]
    if pausas and (vozes := onde_ha_voz()):
        pausas = [(a, b) for a, b in (_maior_silencio(*p, vozes) for p in pausas) if b - a > PAUSA_AVISO]
    if pausas:
        maior = max(b - a for a, b in pausas)
        itens.append(Item("ritmo", FALHA if maior > PAUSA_FALHA else AVISO, f"pausa de {maior:.1f} s ({_trechos(pausas)})",
                          "peça para tirar a pausa em Refazer, ou cubra com uma imagem", pausas[0][0]))
    mudancas, tempo, anterior = {0.0, duracao}, 0.0, None
    for de, ate, plano in dividir_em_segmentos(receita.faixas, receita.planos):
        if anterior is not None and plano != anterior:
            mudancas.add(tempo)
        tempo, anterior = tempo + ate - de, plano
    mudancas |= {t for intervalo in imagens for t in intervalo}
    pontos = sorted(mudancas)
    parado, desde = max((b - a, a) for a, b in zip(pontos, pontos[1:]))
    if parado > sem_mudanca:
        itens.append(Item("ritmo", AVISO, f"{parado:.0f} s sem trocar de plano nem mostrar imagem, a partir de {_tempo(desde)}",
                          "ponha uma imagem nesse trecho", desde))
    return itens or [Item("ritmo", OK, f"no máximo {parado:.0f} s sem mudança na tela")]


# --- créditos ---------------------------------------------------------------------------------------------------


def _sem_a_musica(post: str, credito: str) -> str:
    """Em que textos falta creditar a música ("do TikTok"); vazio: todos creditam. O idioma do crédito não importa."""
    from esteira.publicar.post import ErroPost, interpretar_post

    try:
        textos = interpretar_post(post)
    except ErroPost:
        return "" if creditada(post, credito) else "do post"
    redes = (("do YouTube", textos.youtube_descricao), ("do Instagram", textos.instagram), ("do TikTok", textos.tiktok))
    return ", ".join(nome for nome, texto in redes if texto.strip() and not creditada(texto, credito))


def julgar_creditos(imagens: list[dict], post: str, credito_da_musica: str) -> list[Item]:
    itens = []
    for imagem in imagens:
        if imagem.get("tipo") != "foto":
            continue
        credito = imagem.get("credito") or {}
        if not credito.get("licenca") or not (credito.get("pagina") or credito.get("url")):
            itens.append(Item("creditos", FALHA, f"a foto {Path(str(imagem.get('arquivo', ''))).name} está sem origem ou licença",
                              "tire a foto em Refazer, ou escolha outra", imagem.get("inicio")))
    if credito_da_musica and (faltam := _sem_a_musica(post, credito_da_musica)):
        itens.append(Item("creditos", FALHA, f"o texto {faltam} está sem o crédito da música", "peça \"pôr o crédito da música\" em Refazer"))
    fotos = sum(i.get("tipo") == "foto" for i in imagens)
    return itens or [Item("creditos", OK, f"{fotos} foto(s) com origem e licença" + ("; música creditada" if credito_da_musica else ""))]


# --- o que custa caro -------------------------------------------------------------------------------------------


def _rostos(video: Path, duracao: float) -> list | None:
    """None: os modelos de rosto não estão no computador."""
    from esteira.rostos import MODELO_DETECTOR, MODELOS, _detector_opencv, detectar

    if not (MODELOS / MODELO_DETECTOR).is_file():
        return None
    # No instante exato: 0,25 s depois, a foto já saiu, o rosto subiu, e a legenda da emenda parecia estar em cima dele.
    return detectar(video, 0.0, duracao, _detector_opencv(reconhecer=False, de_perto=True), no_instante=True)


def _textos(video: Path, duracao: float) -> list | None:
    """O que se vê escrito no corte pronto, um quadro por segundo. None: o modelo não está no computador."""
    return texto_na_imagem.olhar(video, 0.0, duracao) if texto_na_imagem.ha_modelo() else None


def _ouvir(video: Path, duracao: float, com_tempos: bool = False) -> list | None:
    """O que se ouve no vídeo, pelo mesmo Whisper da esteira: os textos ou, `com_tempos`, as palavras inteiras.
    None: ele não está instalado."""
    from importlib.util import find_spec

    from esteira.transcrever import carregar_glossario, transcrever

    if find_spec("faster_whisper") is None:
        return None
    glossario = caminhos.CONTEXTO / "glossario.md"
    with tempfile.TemporaryDirectory(prefix="ouvir-") as pasta:
        audio = Path(pasta) / "corte.wav"
        som.gravar(video, audio, duracao=duracao)
        nomes = carregar_glossario(glossario) if glossario.is_file() else []
        palavras = transcrever(audio, Path(pasta), nomes, whisper, modos=list(modos_da_escuta()),
                               idioma=fala.idioma())
    return palavras if com_tempos else [p.texto for p in palavras]


def _vozes(video: Path, duracao: float) -> list[tuple[float, float]] | None:
    """Onde há voz, com ou sem palavra entendida. None: sem o faster-whisper, que traz o detector."""
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
    except ImportError:
        return None
    ondas = som.ler(video, duracao=duracao)
    return [(v["start"] / som.TAXA, v["end"] / som.TAXA)
            for v in get_speech_timestamps(ondas, VadOptions(min_silence_duration_ms=300, speech_pad_ms=0))]


def _som_da_fonte(video: Path, faixas: list[tuple[float, float]], de: float, ate: float):
    """O pedaço do corte como está no vídeo original, sem a música e com as mesmas emendas."""
    import numpy as np

    pedacos, antes = [], 0.0
    for a, b in faixas:
        x, y = max(de, antes), min(ate, antes + b - a)
        if y - x > 0.01:
            pedacos.append(som.ler(video, a + x - antes, y - x))
        antes += b - a
    if not pedacos:
        raise ErroMidia("esse ponto não está no vídeo original")
    return np.concatenate(pedacos)


def _reescuta(video: Path, fonte: Path, faixas: list[tuple[float, float]], idioma: str) -> Reescuta:
    """Ouve de novo só um ponto do corte pronto e o mesmo ponto no vídeo original."""
    duracao = sum(b - a for a, b in faixas)

    def ouvir_ponto(em: float, fim: float) -> tuple[list[list[str]], list[list[str]]]:
        de, ate = max(0.0, em - FOLGA_DO_PONTO), min(duracao, fim + FOLGA_DO_PONTO)
        return tuple([[c for c in map(_chave, texto.split()) if c] for texto in ouvir_ondas(ondas, idioma)]
                     for ondas in (som.ler(video, de, ate - de), _som_da_fonte(fonte, faixas, de, ate)))

    return ouvir_ponto


def julgar_duvidas(palavras: list[Palavra], receita: Receita) -> list[Item]:
    escrito = " ".join(linha for cue in receita.legenda for linha in cue.linhas)
    duvidas = certeza.aviso_da_legenda(palavras, receita.faixas, escrito)
    return [Item("duvidas", AVISO, duvidas, "corrija a palavra na aba da legenda, no painel")] if duvidas else []


# --- a conferência ----------------------------------------------------------------------------------------------


def _sem_emendas(telas: list[Cue]) -> list[Cue]:
    """A frase que muda de altura quando o plano muda são duas telas no arquivo e uma só para quem lê."""
    juntas: list[Cue] = []
    for cue in telas:
        if juntas and " ".join(juntas[-1].linhas) == " ".join(cue.linhas) and cue.inicio - juntas[-1].fim < 0.05:
            juntas[-1] = replace(juntas[-1], fim=cue.fim)
        else:
            juntas.append(cue)
    return juntas


def _isolado(itens: list[Item], chave: str, medir: Callable[[], list[Item]]) -> None:
    """Um item que não pôde ser medido vira aviso: a conferência nunca diz que passou no que não olhou."""
    try:
        itens += medir()
    except (ErroMidia, OSError, ValueError, KeyError, TypeError, RuntimeError, ImportError) as erro:
        itens.append(Item(chave, PULADO, f"não deu para medir ({' '.join(str(erro).split())[:160] or type(erro).__name__})"))


def _maior_plano_do_canal() -> float:
    from esteira.estilo import ler_faixas

    medido = ler_faixas().get("maior_plano") or {}
    return max(10.0, float(medido["p90"])) if "p90" in medido else SEM_MUDANCA


def _registro(destino: Path) -> list[dict]:
    try:
        dados = json.loads((destino / TRABALHO / "registro.json").read_text("utf-8"))
    except (OSError, ValueError):
        return []
    imagens = dados.get("imagens") if isinstance(dados, dict) else None
    return [i for i in imagens or [] if isinstance(i, dict)]


def _fonte_do_episodio(pasta: Path, tela: Tela = VERTICAL) -> Fonte:
    episodio = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
    return Fonte(*tamanho_do_video(episodio), tela)


def _segmentos(pasta: Path, receita: Receita, imagens: list[dict]) -> list[tuple[float, float, Plano]]:
    """Os segmentos como foram montados: com quem fala embaixo enquanto uma imagem ocupa a parte de cima."""
    segmentos = dividir_em_segmentos(receita.faixas, receita.planos)
    divididas = [
        ImagemNoVideo(float(i["inicio"]), float(i["fim"]), str(i.get("arquivo", "")), disposicao=foto_em_cima.DIVIDIDA)
        for i in imagens if i.get("disposicao") == foto_em_cima.DIVIDIDA
    ]
    if not divididas:
        return segmentos
    return foto_em_cima.abrir_espaco(segmentos, divididas, _fonte_do_episodio(pasta, telas.do_visual(receita.visual)))


@fala.no_idioma_do_episodio
def conferir_corte(
    pasta: Path, numero: int, rostos: Callable[[Path, float], list | None] | None = _rostos,
    ouvir: Callable[[Path, float], list[str] | None] | None = _ouvir,
    quem_fala: Callable[[Path, Corte], QuemOnde | None] | None = falas_do_corte, agora: Callable[[], datetime] = datetime.now,
    folha: bool = True, textos: Callable[[Path, float], list | None] | None = _textos,
) -> Relatorio:
    """Confere o corte.mp4 e grava trabalho/conferencia.json (e a folha de quadros). `rostos`, `ouvir`, `quem_fala` ou
    `textos` None: pula."""
    from esteira import conferencia_visual as na_tela

    pasta = Path(pasta)
    corte = next((c for c in ler_aprovados(pasta) if c.numero == numero), None)
    if corte is None:
        raise ValueError(f"corte {numero} não encontrado")
    destino = pasta_do_corte(pasta, corte)
    video = destino / CORTE_MP4
    if not video.is_file():
        raise ValueError(f"o corte {numero} ainda não foi montado")
    ajustes = config.atual()
    receita = ler_receita(destino / TRABALHO)
    duracao = duracao_principal(receita)
    imagens = _registro(destino)
    com_tempo = [i for i in imagens if "inicio" in i and "fim" in i]
    das_imagens = [(float(i["inicio"]), float(i["fim"])) for i in com_tempo]
    cobertos = [t for t, i in zip(das_imagens, com_tempo) if i.get("disposicao") != foto_em_cima.DIVIDIDA]
    segmentos = _segmentos(pasta, receita, com_tempo)
    visual, idioma = resolver(ajustes, receita.visual), fala.idioma()
    tela = visual.tela
    divididos = intervalos_na_saida(segmentos, tela)
    try:
        palavras = ler_palavras(pasta)
    except (OSError, ValueError, KeyError, TypeError):
        palavras = []
    com_a_fala = na_tela.com_a_fala(receita, palavras, visual)
    arranjo = na_tela.como_foi_montado(com_a_fala, visual, idioma, cobertos, divididos, segmentos,
                                       lambda: _fonte_do_episodio(pasta, tela), destino)
    vistas = na_tela.vistas(com_a_fala, visual, idioma, cobertos, divididos, arranjo)
    escritas = [v.cue for v in vistas]
    relatorio = Relatorio(numero, video=marca_do_video(video), data=agora().isoformat(timespec="seconds"),
                          fala=correcoes.na_legenda(correcoes.no_corte(pasta, receita.faixas), receita.legenda))
    itens, caixas, vistos, lidos = relatorio.itens, {}, [], []

    def do_som() -> list[Item]:
        relatorio.medidas.update(medir_som(video, duracao))
        return julgar_som(relatorio.medidas, receita.lufs or ajustes.voz_lufs, receita.lufs is not None or ajustes.normalizar_voz)

    def dos_rostos() -> list[Item]:
        deteccoes = rostos(video, duracao) if rostos else None
        if deteccoes is None:
            return [Item("rosto", PULADO, "o rosto na tela: " + ("faltam os modelos de rosto (clipline doctor)" if rostos else "não foi pedido"))]
        caixas.update(caixas_dos_rostos(deteccoes, tela))
        tempos = [round(i * 0.5, 2) for i in range(int(duracao * 2))]
        try:
            quem = do_episodio()
            na_conta = conferir_quadro.presenca(quem, segmentos, _fonte_do_episodio(pasta, tela), visual.altura, tempos) if quem else None
        except (ErroMidia, OSError, ValueError, KeyError, TypeError, RuntimeError, ImportError):
            na_conta = None  # "quem fala", logo abaixo, diz o que faltou
        return julgar_rostos(caixas, tempos, cobertos, na_conta, tela)

    def do_episodio() -> QuemOnde | None:
        """Quem fala e onde cada rosto está na imagem do episódio. Medir custa caro: uma vez só."""
        if not vistos and quem_fala and (quem := quem_fala(pasta, corte)) is not None:
            vistos.append(quem)
        return vistos[0] if vistos else None

    def de_quem_fala() -> list[Item]:
        quem = do_episodio()
        if quem is None:
            return [Item("quem-fala", PULADO, "se quem fala está na tela: " + ("faltam os modelos de rosto (clipline doctor)" if quem_fala else "não foi pedido"))]
        instantes = acompanhar_quem_fala(quem, segmentos, _fonte_do_episodio(pasta, tela), visual.altura)
        relatorio.medidas["quem_fala"] = [
            [round(i.tempo, 2), i.plano.inicio, i.pessoa, i.na_tela] for i in instantes if i.na_fonte and not i.na_tela]
        sem_dono = SEM_ROSTO if not quem.lugares else SO_FOTO if conferir_quadro.so_foto(quem) else ""
        return julgar_quem_fala(instantes, cobertos, ajustes.acha_quem_fala, sem_dono)

    def do_quadro() -> list[Item]:
        if not vistos:
            return [Item("quadro", PULADO, "se os rostos aparecem inteiros: não deu para ver os rostos do episódio")]
        fonte, topo = _fonte_do_episodio(pasta, tela), visual.altura
        parte, cortados = conferir_quadro.rostos_cortados(vistos[0], segmentos, fonte, topo, lambda t: _dentro(t, cobertos))
        rapidez, rapidos = conferir_quadro.recortes_rapidos(segmentos, fonte, topo)
        bordas = conferir_quadro.medir_bordas(video, {t: c for t, c in caixas.items() if not _dentro(t, cobertos)}, segmentos)
        borrados = [Defeito(conferir_quadro.BORRADO, plano.inicio, "", t) for t, plano, b in bordas if b > BORDA_BORRADA]
        tamanho = conferir_quadro.tamanho_de_quem_fala(vistos[0], segmentos, fonte, topo, lambda t: _dentro(t, cobertos))
        relatorio.medidas |= {
            "rosto_de_quem_fala": tamanho if tamanho is None else round(tamanho, 3),
            "rostos_inteiros": round(parte, 3), "rapidez": round(rapidez, 2), "bordas": [round(b, 1) for _, _, b in bordas],
            "defeitos_do_quadro": [[d.motivo, d.plano, d.pessoa, round(d.tempo, 2)] for d in cortados + rapidos + borrados
                                   if d.motivo != conferir_quadro.VIZINHO]}
        return julgar_quadro(parte, cortados, rapidos, bordas, ajustes.acha_quem_fala)

    def da_legenda() -> list[Item]:
        if vistas and visual.nova:
            achados = na_tela.julgar_lugar(vistas, caixas, consertavel=ajustes.acha_quem_fala, tela=tela)
        else:
            achados = julgar_legenda(escritas, divididos, caixas, visual.altura, [v.caixa for v in vistas],
                                     consertavel=ajustes.acha_quem_fala, tela=tela)
        em = [i.em for i in achados if i.acao == "quadro"]
        planos = {plano.inicio for t, _, plano in conferir_quadro.momentos(segmentos) if em and abs(t - em[0]) <= conferir_quadro.PASSO}
        relatorio.medidas.setdefault("defeitos_do_quadro", []).extend([conferir_quadro.LEGENDA, p, "", em[0]] for p in sorted(planos))
        return achados

    def das_palavras() -> list[Item]:
        ouvidas = ouvir(video, duracao) if ouvir else None
        if ouvidas is None:
            return [Item("palavras", PULADO, "ouvir o corte de novo: " + ("o faster-whisper não está instalado" if ouvir else "não foi pedido"))]
        com_folga = receita.musica is not None and receita.musica.volume_db > VOLUME_MINIMO
        decididos = [(m["em"], m["ate"]) for m in correcoes.no_corte(pasta, receita.faixas, todas=True)]
        try:
            fonte = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
            de_novo = _reescuta(video, fonte, receita.faixas, idioma)
            return julgar_palavras(receita.legenda, ouvidas, com_folga, idioma, de_novo, decididos)
        except (SemEscuta, ErroMidia, OSError, KeyError):
            return julgar_palavras(receita.legenda, ouvidas, com_folga, idioma, decididos=decididos)

    def da_fala_escrita() -> list[Item]:
        if not palavras:
            raise ValueError("a transcrição do episódio não está na pasta")
        ditas = na_tela.faladas_do_corte(palavras, receita, idioma)
        todas = na_tela.vistas(com_a_fala, visual, idioma, [], [])
        cobertas = escritas + [Cue(de, ate, []) for de, ate in arranjo.da_imagem]
        return na_tela.julgar_cobertura(ditas, cobertas, cobertos, visual) + na_tela.julgar_hora(ditas, [v.cue for v in todas])

    def dos_textos() -> list[Item]:
        achados = textos(video, duracao) if textos else None
        if achados is None:
            motivo = "falta o modelo (clipline preparar)" if textos else "não foi pedido"
            return [Item("texto-na-imagem", PULADO, f"se a legenda cobre outro texto: {motivo}")]
        lidos.extend(achados)
        novo = texto_na_imagem.guardadas(destino / TRABALHO, segmentos[0][0], segmentos[-1][1]) is None
        return na_tela.julgar_textos(lidos, vistas, das_imagens, consertavel=novo, tela=tela)

    def do_cartao() -> list[Item]:
        return na_tela.julgar_cartao(video, receita, visual, idioma, caixas, duracao, lidos, lugar_da_legenda.trocas_de(segmentos))

    def dos_creditos() -> list[Item]:
        post = destino / "post.md"
        return julgar_creditos(imagens, post.read_text("utf-8") if post.is_file() else "", receita.musica.credito if receita.musica else "")

    _isolado(itens, "formato", lambda: conferir_formato(video, receita))
    _isolado(itens, "som", do_som)
    _isolado(itens, "imagem", lambda: julgar_imagem(medir_imagem(video, duracao)))
    if so_audio(pasta):
        itens.append(Item("rosto", OK, SO_AUDIO))
    else:
        _isolado(itens, "rosto", dos_rostos)
        _isolado(itens, "quem-fala", de_quem_fala)
        _isolado(itens, "quadro", do_quadro)
    _isolado(itens, "legenda", da_legenda)
    _isolado(itens, "contraste", lambda: na_tela.julgar_contraste(na_tela.medir_contraste(video, vistas, tela)))
    if escritas or arranjo.da_imagem:
        _isolado(itens, "sem-legenda", da_fala_escrita)
    if escritas:
        _isolado(itens, "texto-na-imagem", dos_textos)
    if visual.quebra == "equilibrada":
        _isolado(itens, "leitura", lambda: na_tela.julgar_leitura(_sem_emendas(escritas), visual.legenda))
    _isolado(itens, "gancho-na-tela", do_cartao)
    _isolado(itens, "pontas", lambda: julgar_pontas(ler_palavras(pasta), corte))
    _isolado(itens, "palavras", das_palavras)
    _isolado(itens, "duvidas", lambda: julgar_duvidas(ler_palavras(pasta), receita))
    _isolado(itens, "gancho", lambda: julgar_gancho(receita.legenda, idioma))
    _isolado(itens, "ritmo", lambda: julgar_ritmo(
        receita, das_imagens, _maior_plano_do_canal(), lambda: _vozes(video, duracao) if ouvir else None))
    _isolado(itens, "creditos", dos_creditos)
    itens.extend(_do_olhar(destino))
    trabalho = caminhos.garantir_escrita(destino / TRABALHO, base_extra=pasta)
    if folha:
        try:
            _folha(video, duracao, itens, caixas, trabalho / FOLHA, tela)
        except (ErroMidia, OSError, ValueError):
            pass  # a folha é só para olhar; o relatório vale sem ela
    _gravar(destino, relatorio)
    return relatorio


def _folha(video: Path, duracao: float, itens: list[Item], caixas: dict[float, list[Caixa]], saida: Path, tela: Tela = VERTICAL) -> None:
    """Uma imagem com quadros do corte: primeiro os pontos com problema, depois pontos espalhados."""
    from PIL import Image, ImageDraw

    ruins = {round(min(max(i.em, 0.0), duracao - 0.1) * 2) / 2 for i in itens if i.em is not None and i.estado in (FALHA, AVISO)}
    tempos = sorted(ruins)[:QUADROS_DA_FOLHA]
    espalhados = [duracao * (k + 0.5) / QUADROS_DA_FOLHA for k in range(QUADROS_DA_FOLHA)]
    tempos = sorted(tempos + [round(t * 2) / 2 for t in espalhados if round(t * 2) / 2 not in ruins][:QUADROS_DA_FOLHA - len(tempos)])
    largura, altura = tela.reduzida(270)
    folha = Image.new("RGB", (largura * 4, altura * ((len(tempos) + 3) // 4)), "black")
    with tempfile.TemporaryDirectory(prefix="folha-") as pasta:
        for k, t in enumerate(tempos):
            quadro = Path(pasta) / f"{k}.png"
            executar_ffmpeg(["-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={largura}:{altura}", str(quadro)])
            if not quadro.is_file():
                continue
            with Image.open(quadro) as aberto:
                imagem = aberto.convert("RGB")
            desenho = ImageDraw.Draw(imagem)
            escala = largura / tela.largura
            for caixa in caixas.get(round(t, 2), []):
                desenho.rectangle([v * escala for v in caixa], outline="lime", width=2)
            desenho.rectangle((0, 0, 62, 18), fill="red" if t in ruins else "black")
            desenho.text((5, 3), _tempo(t), fill="white")
            folha.paste(imagem, (largura * (k % 4), altura * (k // 4)))
    folha.save(saida, quality=85)


def texto_do_relatorio(relatorio: Relatorio, titulo: str = "") -> str:
    sinais = {OK: "ok     ", AVISO: "aviso  ", FALHA: "FALHA  ", PULADO: "pulado "}
    linhas = [f"Corte {relatorio.numero}{f' ({titulo})' if titulo else ''}: "
              + ("passou" if relatorio.aprovado else f"{len(relatorio.de(FALHA))} problema(s)")]
    for i in relatorio.itens:
        linhas.append(f"  {sinais[i.estado]}{i.mensagem}")
        if i.estado in (FALHA, AVISO) and i.conserto:
            linhas.append(f"         o que fazer: {i.conserto}")
    if relatorio.fala:
        linhas.append("  legenda corrigida depois de ouvir de novo (confira se quiser):")
        linhas += [f"    {linha}" for linha in correcoes.linhas(relatorio.fala)]
    return "\n".join(linhas)
