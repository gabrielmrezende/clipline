"""Aprender o estilo do canal pelos vídeos publicados: mede, em vez de descrever de cabeça.

Em cada Short publicado: duração, trocas de plano, volume, onde a legenda fica, rosto na tela e quão cedo a fala começa.
Do conjunto sai a faixa em que o canal costuma ficar, a comparação com os cortes que a esteira faz hoje e uma proposta de
`clipline.toml`, que só o dono aplica.

"O canal costuma fazer" não é "funciona melhor". A diferença entre os mais e os menos vistos sai como pista, com os
números, e só com vídeos suficientes.

A ideia de medir o estilo com o ffmpeg (limiar das trocas de cena, cada valor ao lado da medida) vem da skill `steal` do
video-agent-skills (MIT, Copyright (c) Melvyn Malherbe; ver THIRD_PARTY_NOTICES.md).
"""

import json
import math
import re
import statistics
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path

from esteira import caminhos, config, idiomas
from esteira.conferencia import JANELA_DO_GANCHO, _ouvir, _rostos, medir_som
from esteira.entrada import AVISO_DIREITOS, ErroEntrada, _criar_ydl, _texto, baixar, canal_autorizado, ja_baixado, ler_origem
from esteira.aparencia import resolver
from esteira.legenda import _chave
from esteira.midia import ErroMidia, executar_ffmpeg, saida_ffmpeg, sondar

PASTA = caminhos.ENTRADA / "estilo"
MARKDOWN, DADOS = "estilo-medido.md", "estilo-medido.json"
VIDEOS = "videos-medidos.md"  # fica com os vídeos: os títulos são dados, e o que está em Contexto/ vale como regra
MEDIDAS = ".medidas.json"
VERSAO = 1
LIMIAR_DE_CENA = 12  # scdet: 0 a 100
JUNTOS = 4
POUCOS = 8  # abaixo disso não há faixa confiável para propor duração
PARA_COMPARAR = 12  # vídeos com visualizações para comparar os mais e os menos vistos
PARA_ANALISAR = 12  # vídeos da análise completa, com o rea-video
LARGURA_DO_QUADRO = 540
TOPO_DA_LETRA = 19  # a letra maiúscula começa 19 px abaixo do ponto em que o .ass põe a linha (medido)
ALTURA_NO_VIDEO = 1920


@dataclass
class Publicado:
    id: str
    titulo: str = ""
    visualizacoes: int | None = None
    url: str = ""


@dataclass
class Medidas:
    nome: str
    duracao: float
    trocas_por_minuto: float
    maior_plano: float
    lufs: float
    pico: float
    titulo: str = ""
    visualizacoes: int | None = None
    url: str = ""
    legenda_topo: float | None = None  # em pixels de 1920; None: sem legenda reconhecida
    legenda_altura: float | None = None
    legenda_presenca: float = 0.0
    legenda_colorida: float = 0.0  # fração das telas de legenda com uma palavra em cor
    rosto_altura: float | None = None  # fração da altura da tela
    rosto_presenca: float | None = None
    tela_dividida: float | None = None  # fração dos quadros com um rosto em cada metade
    primeira_fala: float | None = None
    palavras_no_comeco: int | None = None
    palavras_por_minuto: float | None = None
    abre_com_muleta: bool | None = None
    versao: int = VERSAO


# --- medir um vídeo ---------------------------------------------------------------------------------------------


def trocas_de_plano(video: Path, duracao: float) -> list[float]:
    log = saida_ffmpeg(["-t", f"{duracao:.3f}", "-i", str(video), "-an", "-vf",
                        f"scale=270:-2,scdet=threshold={LIMIAR_DE_CENA}", "-f", "null", "-"])
    return [float(t) for t in re.findall(r"lavfi\.scd\.time: ([\d.]+)", log)]


def _quadros(video: Path, duracao: float, pasta: Path) -> list:
    """Um quadro por segundo, em RGB."""
    import numpy as np
    from PIL import Image

    executar_ffmpeg(["-t", f"{duracao:.3f}", "-i", str(video), "-an", "-vf", f"fps=1,scale={LARGURA_DO_QUADRO}:-2",
                     str(pasta / "q%04d.png")])
    quadros = []
    for arquivo in sorted(pasta.glob("q*.png")):
        with Image.open(arquivo) as imagem:
            quadros.append(np.asarray(imagem.convert("RGB")))
    return quadros


def _faixa_de_texto(quadro) -> tuple[int, int, bool] | None:
    """(topo, base, tem palavra colorida) da legenda num quadro: letra clara, grande e com contorno escuro, centralizada."""
    import cv2
    import numpy as np

    altura, largura = quadro.shape[:2]
    maior, menor = quadro.max(axis=2).astype(int), quadro.min(axis=2).astype(int)
    contorno = cv2.dilate((maior < 60).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    branca = menor > 215
    viva = (maior > 200) & (maior - menor > 110)
    meio = np.zeros_like(contorno)
    meio[:, int(largura * 0.06):int(largura * 0.94)] = True
    # A letra inteira conta, não só a borda dela: componentes claros que tocam um contorno escuro.
    quantos, rotulos, dados, _ = cv2.connectedComponentsWithStats(((branca | viva) & meio).astype(np.uint8), connectivity=4)
    letras = np.zeros((altura, largura), bool)
    alturas = []
    for k in range(1, quantos):
        _, _, w, h, area = dados[k]
        if not (0.010 <= h / altura <= 0.07 and w / largura <= 0.16 and area >= 0.18 * w * h):
            continue
        x0, y0 = dados[k][0], dados[k][1]
        recorte = rotulos[y0:y0 + h, x0:x0 + w] == k
        borda = recorte & ~(cv2.erode(np.pad(recorte.astype(np.uint8), 1), np.ones((3, 3), np.uint8))[1:-1, 1:-1] > 0)
        if contorno[y0:y0 + h, x0:x0 + w][borda].mean() < 0.6:
            continue
        letras[y0:y0 + h, x0:x0 + w] |= recorte
        alturas.append(h)
    if len(alturas) < 5:
        return None
    linhas = letras.sum(axis=1)
    com_texto = np.where(linhas > 0.02 * largura)[0]
    if not len(com_texto):
        return None
    folga = max(alturas) * 1.2  # a segunda linha da mesma tela fica a menos que isso da primeira
    grupos, atual = [], [com_texto[0], com_texto[0]]
    for y in com_texto[1:]:
        if y - atual[1] <= folga:
            atual[1] = y
        else:
            grupos.append(atual)
            atual = [y, y]
    grupos.append(atual)
    topo, base = max(grupos, key=lambda g: linhas[g[0]:g[1] + 1].sum())
    colunas = np.where(letras[topo:base + 1].any(axis=0))[0]
    centro = (colunas[0] + colunas[-1]) / 2 / largura
    if colunas[-1] - colunas[0] < 0.15 * largura or not 0.38 <= centro <= 0.62:
        return None
    dentro = letras[topo:base + 1]
    return int(topo), int(base) + 1, bool((viva[topo:base + 1] & dentro).sum() > 0.08 * dentro.sum())


def medir_legenda(quadros: list) -> dict:
    """Posição e tamanho em pixels de 1920. O texto parado o vídeo todo (arroba, logo) não conta: legenda muda."""
    import numpy as np

    achadas = [(f, q) for q in quadros if (f := _faixa_de_texto(q)) is not None]
    if not quadros or len(achadas) < max(2, 0.2 * len(quadros)):
        return {"legenda_presenca": round(len(achadas) / max(1, len(quadros)), 2)}
    topos, bases = [f[0] for f, _ in achadas], [f[1] for f, _ in achadas]
    escala = ALTURA_NO_VIDEO / quadros[0].shape[0]
    topo, base = statistics.median(topos), statistics.median(bases)
    recortes = [q[int(topo):int(base)].astype(int) for _, q in achadas]
    mudou = [np.abs(a - b).mean() > 6 for a, b in zip(recortes, recortes[1:])]
    if sum(mudou) < 0.2 * len(mudou):
        return {"legenda_presenca": 0.0}
    return {
        # Um quarto mais alto, não a mediana: uma tela só com letras baixas ("ou nós") começa mais embaixo que a linha.
        "legenda_topo": round(_quantil(topos, 0.25) * escala), "legenda_altura": round(statistics.median(b - t for t, b in zip(topos, bases)) * escala),
        "legenda_presenca": round(len(achadas) / len(quadros), 2),
        "legenda_colorida": round(sum(f[2] for f, _ in achadas) / len(achadas), 2),
    }


def medir_rostos(deteccoes: list | None, duracao: float) -> dict:
    if deteccoes is None:
        return {}
    por_tempo: dict[float, list] = {}
    for d in deteccoes:
        por_tempo.setdefault(d.tempo, []).append(d)
    if not por_tempo:
        return {"rosto_presenca": 0.0, "tela_dividida": 0.0}
    total = max(1, math.ceil(duracao * 2))
    maiores = [max(d.altura for d in ds) for ds in por_tempo.values()]
    dois = sum(any(d.y < 0.45 for d in ds) and any(d.y > 0.55 for d in ds) for ds in por_tempo.values())
    return {"rosto_altura": round(statistics.median(maiores), 3), "rosto_presenca": round(min(1.0, len(por_tempo) / total), 2),
            "tela_dividida": round(dois / total, 2)}


def medir_fala(palavras: list | None, duracao: float, idioma: str) -> dict:
    """`palavras`: com início e fim (o que o Whisper ouviu)."""
    if not palavras:
        return {}
    return {
        "primeira_fala": round(palavras[0].inicio, 2),
        "palavras_no_comeco": sum(p.inicio < JANELA_DO_GANCHO for p in palavras),
        "palavras_por_minuto": round(len(palavras) / duracao * 60),
        "abre_com_muleta": _chave(palavras[0].texto) in {_chave(m) for m in idiomas.muletas(idioma)},
    }


def medir(video: Path, publicado: Publicado | None = None, rostos=_rostos, ouvir=None, duracao: float | None = None) -> Medidas:
    """`duracao`: só o começo do vídeo (um corte da esteira sem o encerramento)."""
    video = Path(video)
    total = duracao or sondar(video).duracao
    trocas = [t for t in trocas_de_plano(video, total) if 0.2 < t < total - 0.2]
    pontos = [0.0, *trocas, total]
    som = medir_som(video, total)
    with tempfile.TemporaryDirectory(prefix="estilo-") as pasta:
        legenda = medir_legenda(_quadros(video, total, Path(pasta)))
    extra = {**legenda, **medir_rostos(rostos(video, total) if rostos else None, total)}
    if ouvir:
        extra |= medir_fala(ouvir(video, total), total, config.atual().transcricao_idioma)
    p = publicado or Publicado(video.stem)
    return Medidas(
        nome=p.id or video.stem, titulo=p.titulo, visualizacoes=p.visualizacoes, url=p.url, duracao=round(total, 1),
        trocas_por_minuto=round(len(trocas) / total * 60, 1), maior_plano=round(max(b - a for a, b in zip(pontos, pontos[1:])), 1),
        lufs=som["lufs"], pico=som["pico"], **extra)


# --- achar os vídeos --------------------------------------------------------------------------------------------


def listar(url: str, criar=None, quantos: int = 0) -> tuple[list[Publicado], str, str]:
    """(vídeos, ID do canal, nome do canal) de um link de canal, de Shorts ou de lista, sem baixar nada."""
    endereco = url.strip().rstrip("/")
    if re.fullmatch(r"https?://(www\.|m\.)?youtube\.com/(@[^/?]+|channel/[^/?]+|c/[^/?]+)", endereco):
        endereco += "/shorts"
    opcoes = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": "in_playlist"}
    if quantos:
        opcoes["playlistend"] = quantos
    try:
        with (criar or _criar_ydl)(opcoes) as ydl:
            info = ydl.extract_info(endereco, download=False)
    except ErroEntrada:
        raise
    except Exception as erro:  # DownloadError e afins
        raise ErroEntrada(f"o yt-dlp falhou: {_texto(erro, 300)}") from None
    if not isinstance(info, dict) or "entries" not in info:
        raise ErroEntrada("passe o link do canal ou da aba Shorts, por exemplo https://www.youtube.com/@canal/shorts")
    videos = []
    for e in info["entries"] or []:
        if not isinstance(e, dict) or not e.get("id"):
            continue
        vistos = e.get("view_count")
        ident = _texto(e["id"], 60)
        videos.append(Publicado(ident, _texto(e.get("title")), int(vistos) if isinstance(vistos, (int, float)) else None,
                                f"https://www.youtube.com/shorts/{ident}"))
    return videos, _texto(info.get("channel_id") or info.get("uploader_id"), 60), _texto(info.get("channel") or info.get("uploader"))


def trazer(videos: list[Publicado], pasta: Path, canais: tuple[str, ...], baixador=baixar, avisar=print) -> list[tuple[Path, Publicado]]:
    """Baixa o que falta, só de canal liberado. Um vídeo que falha não para os outros."""
    def conferir(origem) -> None:
        if not canal_autorizado(origem, canais):
            raise ErroEntrada(f"o vídeo é de outro canal ({origem.canal or 'desconhecido'}): só meço o que é seu")

    prontos = []
    for k, v in enumerate(videos, 1):
        try:
            arquivo = ja_baixado(v.url, pasta)
            if arquivo is None:
                avisar(f"Baixando {k} de {len(videos)}: {v.titulo or v.id}")
                arquivo = baixador(v.url, pasta, conferir=conferir)[0]
            vistos = (ler_origem(arquivo) or {}).get("visualizacoes")  # a lista do canal nem sempre traz
            prontos.append((arquivo, v if v.visualizacoes is not None else replace(v, visualizacoes=vistos)))
        except (ErroEntrada, OSError) as erro:
            avisar(f"Aviso: {v.titulo or v.id} ficou de fora ({erro})")
    return prontos


def escolher_para_analise(medidas: list[Medidas], quantos: int = PARA_ANALISAR) -> list[Medidas]:
    """Um terço dos mais vistos, um terço do meio e um terço dos menos vistos."""
    ordem = sorted((m for m in medidas if m.visualizacoes is not None), key=lambda m: -m.visualizacoes)
    if len(ordem) <= quantos:
        return ordem or medidas[:quantos]
    parte = quantos // 3
    meio = (len(ordem) - parte) // 2
    return ordem[:parte] + ordem[meio:meio + parte] + ordem[-(quantos - 2 * parte):]


# --- do conjunto para o estilo ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Campo:
    nome: str
    rotulo: str
    unidade: str = ""
    casas: int = 0
    tolerancia: float = 0.0  # diferença que ainda conta como igual


CAMPOS = (
    Campo("duracao", "Duração", " s", 0, 10), Campo("trocas_por_minuto", "Trocas de plano por minuto", "", 1, 2),
    Campo("maior_plano", "Maior tempo sem trocar de plano", " s", 0, 5), Campo("lufs", "Volume", " LUFS", 1, 1.5),
    Campo("legenda_topo", "Altura da legenda (do topo, em 1920)", " px", 0, 60),
    Campo("legenda_altura", "Tamanho da legenda na tela", " px", 0, 25),
    Campo("legenda_colorida", "Telas com palavra em cor", "", 2, 0.25), Campo("rosto_altura", "Altura do rosto na tela", "", 2, 0.05),
    Campo("tela_dividida", "Tempo em tela dividida", "", 2, 0.1), Campo("primeira_fala", "Segundos até a primeira fala", " s", 1, 0.4),
    Campo("palavras_no_comeco", "Palavras nos 3 primeiros segundos", "", 0, 3),
    Campo("palavras_por_minuto", "Palavras por minuto", "", 0, 20),
)


def _quantil(valores: list[float], q: float) -> float:
    ordenados = sorted(valores)
    posicao = (len(ordenados) - 1) * q
    baixo = int(posicao)
    alto = min(baixo + 1, len(ordenados) - 1)
    return ordenados[baixo] + (ordenados[alto] - ordenados[baixo]) * (posicao - baixo)


def faixas(medidas: list[Medidas]) -> dict[str, dict]:
    """Por campo: mediana, metade central (25% a 75%), quase todos (10% a 90%) e quantos vídeos sustentam o número."""
    saida = {}
    for campo in CAMPOS:
        valores = [float(v) for m in medidas if (v := getattr(m, campo.nome)) is not None and math.isfinite(v)]
        if valores:
            saida[campo.nome] = {
                "mediana": round(statistics.median(valores), 3), "de": round(_quantil(valores, 0.25), 3),
                "ate": round(_quantil(valores, 0.75), 3), "p10": round(_quantil(valores, 0.1), 3),
                "p90": round(_quantil(valores, 0.9), 3), "videos": len(valores),
            }
    return saida


@dataclass
class Estilo:
    canal: str
    medidas: list[Medidas]
    cortes: list[Medidas] = field(default_factory=list)  # os que a esteira faz hoje
    data: str = ""


def proposta(estilo: Estilo, atual: config.Config) -> list[tuple[str, str, str, str]]:
    """(seção, chave, valor TOML, por quê), só do que a medida sustenta e que difere do que já vale."""
    f, linhas = faixas(estilo.medidas), []
    total = len(estilo.medidas)
    duracao = f.get("duracao")
    if duracao and duracao["videos"] >= POUCOS:
        minimo, maximo = math.floor(duracao["p10"] / 5) * 5, math.ceil(duracao["p90"] / 5) * 5
        if maximo - minimo >= 10 and minimo >= 10 and (minimo, maximo) != (atual.duracao_minima, atual.duracao_maxima):
            porque = f"8 em cada 10 vídeos têm de {duracao['p10']:.0f} a {duracao['p90']:.0f} s"
            linhas += [("duracao", "minima", str(minimo), porque), ("duracao", "maxima", str(maximo), porque)]
    topo = f.get("legenda_topo")
    if topo and topo["videos"] >= max(3, total / 2):
        altura = round((topo["mediana"] - TOPO_DA_LETRA) / 10) * 10
        visual = resolver(atual)
        if 200 <= altura <= 1700 and abs(altura - visual.altura) > 40:
            linhas.append(("legenda", "altura", str(altura), f"a legenda fica a {topo['mediana']:.0f} px do topo em {topo['videos']} de {total} vídeos"))
        cor = f["legenda_colorida"]["mediana"]
        if cor >= 0.6 and visual.legenda == "fixa":
            linhas.append(("legenda", "estilo", '"palavra"', f"{cor:.0%} das telas têm uma palavra em cor"))
        elif cor <= 0.1 and visual.legenda == "palavra":
            linhas.append(("legenda", "estilo", '"fixa"', "a legenda publicada é de uma cor só"))
    volume = f.get("lufs")
    if volume and not atual.normalizar_voz and -20 <= volume["mediana"] <= -10:
        alvo = min(-13.0, max(-16.0, round(volume["mediana"])))
        linhas += [("voz", "normalizar", "true", f"os publicados ficam em {volume['mediana']:.1f} LUFS; assim todos os cortes saem iguais"),
                   ("voz", "lufs", f"{alvo:.1f}", "o volume deles, dentro do que as redes não abaixam")]
    dividida = f.get("tela_dividida")
    if dividida and dividida["p90"] >= 0.1 and not atual.enquadramento_tela_dividida:
        com = sum((m.tela_dividida or 0) >= 0.1 for m in estilo.medidas)
        if com >= 3:
            linhas.append(("enquadramento", "tela_dividida", "true", f"{com} de {total} vídeos usam tela dividida"))
    return linhas


def pistas(medidas: list[Medidas]) -> list[str]:
    """O que separa o terço mais visto do menos visto. Diferença pequena perto da variação do canal não aparece."""
    ordem = sorted((m for m in medidas if m.visualizacoes is not None), key=lambda m: -m.visualizacoes)
    if len(ordem) < PARA_COMPARAR:
        return []
    terco = len(ordem) // 3
    mais, menos, todos = faixas(ordem[:terco]), faixas(ordem[-terco:]), faixas(ordem)
    linhas = []
    for campo in CAMPOS:
        if campo.nome not in mais or campo.nome not in menos:
            continue
        a, b = mais[campo.nome]["mediana"], menos[campo.nome]["mediana"]
        variacao = todos[campo.nome]["ate"] - todos[campo.nome]["de"]
        if abs(a - b) > max(campo.tolerancia, 0.75 * variacao):
            linhas.append(f"{campo.rotulo}: {_numero(a, campo)} nos {terco} mais vistos, {_numero(b, campo)} nos {terco} menos vistos.")
    return linhas


def _numero(valor: float, campo: Campo) -> str:
    return f"{valor:.{campo.casas}f}{campo.unidade}"


def comparar(estilo: Estilo) -> list[tuple[str, str, str, str]]:
    """(medida, publicados, esteira hoje, veredito)."""
    publicados, hoje, linhas = faixas(estilo.medidas), faixas(estilo.cortes), []
    for campo in CAMPOS:
        if campo.nome in publicados and campo.nome in hoje:
            a, b = publicados[campo.nome], hoje[campo.nome]["mediana"]
            dentro = a["de"] - campo.tolerancia <= b <= a["ate"] + campo.tolerancia
            veredito = "igual" if dentro else "abaixo do canal" if b < a["de"] else "acima do canal"
            linhas.append((campo.rotulo, f"{_numero(a['de'], campo)} a {_numero(a['ate'], campo)}", _numero(b, campo), veredito))
    return linhas


def tabela_dos_videos(estilo: Estilo) -> str:
    """Os números de cada vídeo, que sustentam o estilo-medido.md."""
    analisar = {m.nome for m in escolher_para_analise(estilo.medidas)}
    linhas = [f"# Vídeos medidos em {estilo.data[:10]}", "", "Com * os escolhidos para a análise completa: mais vistos, do meio e menos vistos.", "",
              "| | Vídeo | Visualizações | " + " | ".join(c.rotulo for c in CAMPOS) + " |", "|---|---|---|" + "---|" * len(CAMPOS)]
    for m in sorted(estilo.medidas, key=lambda m: -(m.visualizacoes or 0)):
        nome = (m.titulo or m.nome).replace("|", "/").replace("[", "(").replace("]", ")")
        vistas = "?" if m.visualizacoes is None else f"{m.visualizacoes:,}".replace(",", ".")
        valores = ["" if (v := getattr(m, c.nome)) is None else _numero(v, c) for c in CAMPOS]
        linhas.append(f"| {'*' if m.nome in analisar else ''} | {f'[{nome}]({m.url})' if m.url else nome} | {vistas} | " + " | ".join(valores) + " |")
    return "\n".join(linhas) + "\n"


def texto(estilo: Estilo, atual: config.Config) -> str:
    f, total = faixas(estilo.medidas), len(estilo.medidas)
    linhas = [
        "# Estilo medido do canal", "",
        f"Medido em {total} vídeos publicados em {estilo.data[:10]} pelo `clipline aprender-estilo`; os números de cada um estão em "
        f"`{PASTA.parent.name}/{PASTA.name}/{VIDEOS}`. Use como ponto de partida: vale menos que `estilo-dos-cortes.md` e que o pedido do dono.", "",
        "## O que o canal costuma fazer", "",
        "| Medida | Metade dos vídeos fica entre | Mediana | Vídeos |", "|---|---|---|---|",
    ]
    linhas += [f"| {c.rotulo} | {_numero(f[c.nome]['de'], c)} a {_numero(f[c.nome]['ate'], c)} | {_numero(f[c.nome]['mediana'], c)} | {f[c.nome]['videos']} |"
               for c in CAMPOS if c.nome in f]
    muletas = [m for m in estilo.medidas if m.abre_com_muleta is not None]
    if muletas:
        linhas += ["", f"Abrem com muleta (\"então\", \"bom\"...): {sum(bool(m.abre_com_muleta) for m in muletas)} de {len(muletas)}."]
    faltou = [c.rotulo.lower() for c in CAMPOS if c.nome not in f]
    if faltou:
        linhas += ["", f"Não medido: {', '.join(faltou)}."]
    linhas += ["", "## O que pode funcionar melhor", ""]
    achadas = pistas(estilo.medidas)
    com_vistas = sum(m.visualizacoes is not None for m in estilo.medidas)
    if achadas:
        linhas += ["Pista, não prova: assunto e dia pesam mais do que edição, e os grupos são pequenos.", ""] + [f"- {p}" for p in achadas]
    elif com_vistas < PARA_COMPARAR:
        linhas.append(f"Só {com_vistas} vídeos com visualizações. São precisos {PARA_COMPARAR} para comparar os mais e os menos vistos.")
    else:
        linhas.append("Nenhuma medida separa com clareza os mais vistos dos menos vistos.")
    if estilo.cortes:
        linhas += ["", "## O que a esteira faz hoje", "", f"{len(estilo.cortes)} cortes medidos do mesmo jeito.", "",
                   "| Medida | Publicados | Esteira | |", "|---|---|---|---|"]
        linhas += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in comparar(estilo)]
    sugestoes = proposta(estilo, atual)
    linhas += ["", "## Proposta para o clipline.toml", ""]
    if sugestoes:
        linhas += ["Só o dono aplica: abra o `clipline.toml` e ponha estas linhas nas seções de mesmo nome.", "", "```toml"]
        secao = ""
        for nome, chave, valor, porque in sugestoes:
            if nome != secao:
                linhas += ([""] if secao else []) + [f"[{nome}]"]
                secao = nome
            linhas.append(f"{chave} = {valor}  # {porque}")
        linhas.append("```")
    else:
        linhas.append("Nada a mudar: a configuração de hoje já está dentro do que foi medido.")
    return "\n".join(linhas) + "\n"


# --- o comando --------------------------------------------------------------------------------------------------


def _ler_medidas(pasta: Path) -> dict[str, dict]:
    try:
        dados = json.loads((pasta / MEDIDAS).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def medir_todos(
    videos: list[tuple[Path, Publicado]], pasta: Path, medidor: Callable[..., Medidas] = medir, avisar=print, juntos: int = JUNTOS,
) -> list[Medidas]:
    """Mede em paralelo e guarda cada resultado: rodar de novo só mede o que é novo."""
    guardadas, prontas, faltam = _ler_medidas(pasta), {}, []
    for arquivo, p in videos:
        dados = arquivo.stat()
        marca = f"{arquivo.name}:{dados.st_size}:{dados.st_mtime_ns}:{VERSAO}"
        try:
            prontas[marca] = Medidas(**{**guardadas[marca], "titulo": p.titulo, "visualizacoes": p.visualizacoes, "url": p.url})
        except (KeyError, TypeError):
            faltam.append((marca, arquivo, p))

    def um(item):
        marca, arquivo, p = item
        try:
            return marca, medidor(arquivo, p), ""
        except (ErroMidia, OSError, ValueError, RuntimeError) as erro:
            return marca, None, f"Aviso: {p.titulo or arquivo.name} não foi medido ({erro})"

    with ThreadPoolExecutor(juntos) as grupo:
        for k, (marca, medida, aviso) in enumerate(grupo.map(um, faltam), 1):
            avisar(aviso or f"Medido {k} de {len(faltam)}: {medida.titulo or medida.nome}")
            if medida:
                prontas[marca] = medida
    if faltam:
        destino = caminhos.garantir_escrita(pasta / MEDIDAS, base_extra=pasta)
        caminhos.gravar_atomico(destino, json.dumps({**guardadas, **{m: asdict(v) for m, v in prontas.items()}}, ensure_ascii=False, indent=1))
    return list(prontas.values())


def _sem_canal(canal: str, canal_id: str) -> str:
    return "\n".join([
        f"O canal {canal or 'deste link'} ainda não está liberado.", AVISO_DIREITOS,
        "Se ele é seu, ponha estas linhas no clipline.toml e rode de novo:", "", "[automatico]", f'canais = ["{canal_id}"]  # {canal}', "",
        "Se você já tem os vídeos no computador, passe a pasta deles no lugar do link.",
    ])


def aprender(
    alvo: str, cortes: list[tuple[Path, float]] = (), quantos: int = 0, contexto: Path | None = None, pasta: Path = PASTA,
    criar=None, baixador=baixar, medidor: Callable[..., Medidas] | None = None, avisar=print,
    agora: Callable[[], datetime] = datetime.now,
) -> tuple[Estilo, Path]:
    """`alvo`: link do canal (ou da aba Shorts) ou pasta com os vídeos. `cortes`: (corte.mp4, duração sem o encerramento)."""
    atual = config.atual()
    if re.match(r"https?://", alvo.strip(), re.I):
        videos, canal_id, canal = listar(alvo, criar, quantos)
        if not videos:
            raise ErroEntrada("não achei nenhum vídeo nesse link")
        if canal_id not in atual.auto_canais:
            raise ErroEntrada(_sem_canal(canal, canal_id))
        achados = trazer(videos[:quantos or None], Path(pasta), atual.auto_canais, baixador, avisar)
    else:
        origem = Path(alvo)
        if not origem.is_dir():
            raise ErroEntrada(f"não achei a pasta {alvo}")
        canal, pasta = "", Path(pasta)
        arquivos = sorted(a for a in origem.iterdir() if a.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"))
        achados = [(a, Publicado(a.stem, a.stem)) for a in arquivos[:quantos or None]]
    if not achados:
        raise ErroEntrada("nenhum vídeo para medir")
    medidor = medidor or medidor_completo()
    Path(pasta).mkdir(parents=True, exist_ok=True)
    medidas = medir_todos(achados, Path(pasta), medidor, avisar)
    if not medidas:
        raise ErroEntrada("nenhum vídeo pôde ser medido")
    feitos = []
    for arquivo, duracao in cortes:
        avisar(f"Medindo o corte {arquivo.parent.name}")
        try:
            feitos.append(medidor(arquivo, Publicado(arquivo.parent.name), duracao=duracao))
        except (ErroMidia, OSError, ValueError, RuntimeError) as erro:
            avisar(f"Aviso: {arquivo.parent.name} não foi medido ({erro})")
    estilo = Estilo(canal, medidas, feitos, agora().isoformat(timespec="seconds"))
    contexto = Path(contexto or caminhos.CONTEXTO)
    destino = caminhos.garantir_escrita(contexto / MARKDOWN, base_extra=contexto)
    caminhos.gravar_atomico(destino, texto(estilo, atual), newline="\n")
    caminhos.gravar_atomico(caminhos.garantir_escrita(Path(pasta) / VIDEOS, base_extra=pasta), tabela_dos_videos(estilo), newline="\n")
    dados = {"versao": VERSAO, "canal": canal, "data": estilo.data, "faixas": faixas(medidas),
             "analisar": [m.nome for m in escolher_para_analise(medidas)]}
    caminhos.gravar_atomico(caminhos.garantir_escrita(contexto / DADOS, base_extra=contexto),
                            json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    return estilo, destino


def medidor_completo() -> Callable[..., Medidas]:
    """Com o Whisper, se ele estiver instalado: um vídeo por vez na GPU, mesmo com as outras medidas em paralelo."""
    from importlib.util import find_spec
    from threading import Lock

    if find_spec("faster_whisper") is None:
        return medir
    vez = Lock()

    def ouvir(video: Path, duracao: float) -> list | None:
        with vez:
            return _ouvir(video, duracao, com_tempos=True)

    return lambda video, publicado=None, duracao=None: medir(video, publicado, ouvir=ouvir, duracao=duracao)


def ler_faixas(contexto: Path | None = None) -> dict[str, dict]:
    """As faixas do último `aprender-estilo`, para a conferência; {} sem ele."""
    try:
        dados = json.loads((Path(contexto or caminhos.CONTEXTO) / DADOS).read_text("utf-8"))
        return dados["faixas"] if isinstance(dados["faixas"], dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}
