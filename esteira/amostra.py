"""Uma amostra de cada aparência no vídeo do próprio canal: os 4 primeiros segundos de um corte e uma folha com o
mesmo quadro em todos os estilos. É o que o comando `estilos` e quem escolhe pelo painel mostram antes de decidir."""

import json
import textwrap
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from esteira import caminhos, config, fala
from esteira.aparencia import DESCRICOES, ESTILOS, chaves_no_caminho, resolver
from esteira.cartao import GANCHO_MAXIMO
from esteira.cortar import TRABALHO, _com_enfase, ler_aprovados, pasta_do_corte
from esteira.midia import executar_ffmpeg
from esteira.modelos import Corte, Cue
from esteira.montar import _planos_do_corte
from esteira.receita import NOME_ARQUIVO, Receita, ler_receita
from esteira.render import renderizar_final
from esteira.tela import VERTICAL, Tela, do_visual
from esteira.transcrever import carregar_glossario, ler_palavras

DURACAO = 4.0
QUADRO = 1.6  # s; o gancho e a legenda estão na tela
PALAVRA_PARADA = 0.25  # s; numa palavra mais curta o destaque mal chega e já sai
PASTA, FOLHA = "estilos", "estilos.jpg"
LARGURA = 405  # de cada quadro da folha, num corte em pé; os outros ocupam a mesma área


class ErroAmostra(ValueError):
    pass


@dataclass(frozen=True)
class Amostra:
    folha: Path | None
    videos: dict[str, Path]


def listar() -> list[dict]:
    """Os estilos, para a tela de escolha: nome, o que é e o que cada um liga."""
    ajustes = config.atual()
    ativo = ajustes.visual_estilo or "classico"
    return [{"nome": nome, "descricao": DESCRICOES[nome], "ativo": nome == ativo, "legenda": v.legenda, "gancho": v.gancho,
             "altura": v.altura, "cor": v.cor}
            for nome in ESTILOS for v in [resolver(replace(ajustes, visual_estilo=nome) if nome == ativo else ajustes,
                                                   None if nome == ativo else {"estilo": nome})]]


def presas() -> list[str]:
    """Aviso quando uma chave antiga do clipline.toml não deixa o estilo escolhido aparecer inteiro."""
    return [f"{chave} está escrita no clipline.toml com o valor de sempre e vale mais que [visual] estilo. Apague essa linha "
            "para ver o estilo inteiro." for chave in chaves_no_caminho(config.atual())]


def _achar(pasta: Path, numero: int | None) -> tuple[Path, Corte]:
    """`pasta`: a do episódio (o primeiro corte preparado, ou o `numero`) ou a de um corte."""
    pasta = Path(pasta).resolve()
    do_corte = (pasta / TRABALHO / NOME_ARQUIVO).is_file()
    episodio = pasta.parent if do_corte else pasta
    if not (episodio / "aprovados.json").is_file():
        raise ErroAmostra(f"não há cortes em {pasta}")
    for corte in ler_aprovados(episodio):
        destino = pasta_do_corte(episodio, corte)
        if (destino == pasta if do_corte else numero in (None, corte.numero)) and (destino / TRABALHO / NOME_ARQUIVO).is_file():
            return episodio, corte
    raise ErroAmostra("nenhum corte preparado: rode preparar primeiro")


def _comeco(faixas: list[tuple[float, float]], duracao: float) -> list[tuple[float, float]]:
    saida, falta = [], duracao
    for de, ate in faixas:
        if falta <= 0.05:
            break
        saida.append((de, min(ate, de + falta)))
        falta -= saida[-1][1] - de
    return saida


def _receita_da_amostra(episodio: Path, corte: Corte, receita: Receita, video: Path, estilo: str) -> Receita:
    from esteira.painel.troca_trecho import cues_geradas

    faixas, visual = _comeco(receita.faixas, DURACAO), {"estilo": estilo, **do_visual(receita.visual).no_visual}
    duracao = sum(b - a for a, b in faixas)
    try:
        palavras = ler_palavras(episodio)
        glossario = caminhos.CONTEXTO / "glossario.md"
        nomes = carregar_glossario(glossario) if glossario.is_file() else []
        cues = cues_geradas(palavras, corte.inicio, corte.fim, faixas, nomes, visual)
        cues = _com_enfase(cues, [p for p in palavras if p.fim > faixas[0][0] and p.inicio < faixas[-1][1]], faixas, video, visual)
    except (OSError, ValueError, KeyError, TypeError):
        cues = [c for c in receita.legenda if c.inicio < duracao]
    cues = [_ate(c, duracao) for c in cues if c.inicio < duracao - 0.1]
    gancho = receita.visual.get("gancho_texto") or receita.gancho or textwrap.shorten(corte.titulo, GANCHO_MAXIMO, placeholder="")
    planos = _planos_do_corte(pasta_do_corte(episodio, corte), receita)
    return Receita(faixas, planos, cues, encerramento=False, lufs=receita.lufs, visual=visual, gancho=gancho)


def _ate(cue: Cue, duracao: float) -> Cue:
    return cue if cue.fim <= duracao else replace(cue, fim=duracao)


@fala.no_idioma_do_episodio
def gerar(
    pasta: Path, numero: int | None = None, estilos: Sequence[str] = tuple(ESTILOS), avisar: Callable[[str], None] = lambda _: None,
) -> Amostra:
    """Grava `trabalho/estilos/<estilo>.mp4` e, com mais de um estilo, a folha lado a lado. Não muda o corte."""
    episodio, corte = _achar(pasta, numero)
    trabalho = pasta_do_corte(episodio, corte) / TRABALHO
    receita = ler_receita(trabalho)
    video = Path(json.loads((episodio / "episodio.json").read_text("utf-8"))["video"])
    destino = caminhos.garantir_escrita(trabalho / PASTA, base_extra=episodio)
    destino.mkdir(exist_ok=True)
    videos, quadro = {}, QUADRO
    for estilo in estilos:
        avisar(f"Desenhando o estilo {estilo}")
        saida = destino / f"{estilo}.mp4"
        da_amostra = _receita_da_amostra(episodio, corte, receita, video, estilo)
        renderizar_final(da_amostra, video, None, destino, saida)
        videos[estilo], quadro = saida, _quadro_da_folha(da_amostra.legenda)
    folha = None
    if len(videos) > 1:
        folha = destino / FOLHA
        desenhar_folha(videos, folha, quadro, do_visual(receita.visual))
    return Amostra(folha, videos)


def _quadro_da_folha(legenda: Sequence[Cue]) -> float:
    """Um instante no meio de uma palavra: entre duas, o destaque está andando e o quadro parado parece defeito."""
    meios = [(a + b) / 2 for c in legenda for a, b in c.palavras or () if b - a >= PALAVRA_PARADA and QUADRO - 0.8 < (a + b) / 2 < QUADRO + 0.8]
    return min(meios, key=lambda t: abs(t - QUADRO), default=QUADRO)


def desenhar_folha(videos: dict[str, Path], saida: Path, quadro: float = QUADRO, tela: Tela = VERTICAL) -> None:
    from PIL import Image, ImageDraw, ImageFont

    from esteira.caminhos import FONTES

    margem, rodape = 24, 56
    largura, altura = tela.reduzida(LARGURA)
    folha = Image.new("RGB", (margem + len(videos) * (largura + margem), altura + 2 * margem + rodape), "#16161B")
    desenho = ImageDraw.Draw(folha)
    fonte = ImageFont.truetype(str(FONTES / "Inter-SemiBold.ttf"), 28)
    for k, (nome, video) in enumerate(videos.items()):
        x = margem + k * (largura + margem)
        imagem = saida.with_name(f"quadro-{nome}.png")
        try:
            executar_ffmpeg(["-y", "-ss", f"{quadro:.2f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={largura}:{altura}:flags=lanczos",
                             str(imagem)])
            with Image.open(imagem) as aberta:
                folha.paste(aberta.convert("RGB"), (x, margem))
        finally:
            imagem.unlink(missing_ok=True)
        desenho.text((x + largura / 2, margem + altura + rodape / 2 + 4), nome, font=fonte, fill="white", anchor="mm")
    folha.save(saida, quality=92)
