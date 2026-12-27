import json
from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path

from esteira import caminhos, config
from esteira.aparencia import resolver
from esteira.cartao import gerar_sobreposicao
from esteira.cortar import (
    CORTE_MP4,
    IMAGENS_SUGERIDAS,
    TRABALHO,
    VIDEO_FINAL,
    escolher_encerramento,
    ler_aprovados,
    pasta_do_corte,
    registrar,
)
from esteira.imagens_no_video import imagens_do_corte
from esteira.legenda import lembrar_originais
from esteira.midia import ErroMidia
from esteira.modelos import Cue
from esteira.planos import Plano, ler_planos
from esteira.receita import NOME_ARQUIVO, ImagemNoVideo, Receita, ler_receita, validar_receita
from esteira.render import renderizar_final
from esteira.transcrever import ler_palavras

ERROS_DA_RECEITA = (ErroMidia, OSError, ValueError, KeyError, TypeError)
ZOOM_MINIMO = 1.0
ZOOM_MAXIMO = 2.0


def _planos_do_corte(destino: Path, receita: Receita) -> list[Plano]:
    """O enquadramento.json manda quando existe: editá-lo depois do preparar vale no montar."""
    planos = ler_planos(destino / TRABALHO) if (destino / TRABALHO / "enquadramento.json").exists() else receita.planos
    for numero, plano in enumerate(planos, 1):
        if not ZOOM_MINIMO <= plano.zoom <= ZOOM_MAXIMO:
            raise ErroMidia(f"enquadramento.json: zoom fora de 1,0 a 2,0 no plano {numero}")
    return planos


def _legenda_com_a_fala(pasta: Path, receita: Receita) -> list[Cue]:
    """Um corte preparado antes de o montagem.json guardar a caixa e a pontuação da fala as busca na transcrição, para
    um estilo novo escrever "Reid Wiseman." e não "reid wiseman". A receita gravada não muda."""
    if not resolver(config.atual(), receita.visual).nova:
        return receita.legenda
    try:
        return lembrar_originais(receita.legenda, ler_palavras(pasta), receita.faixas)
    except (OSError, ValueError, KeyError, TypeError):
        return receita.legenda


def _sobreposicao() -> Path | None:
    """A imagem por cima do encerramento. A da esteira (em assets/) é gerada da logo e da arroba na primeira montagem;
    a apontada em [identidade] sobreposicao, se faltar, é erro: a esteira não grava na pasta de identidade."""
    caminho = caminhos.sobreposicao_do_canal(config.atual().arroba, config.atual().cor)
    if caminho is None:
        return None
    logo = caminhos.LOGO
    velha = caminho.parent == caminhos.AUTOMACAO / "assets" and logo.is_file() and caminho.exists() and (
        logo.stat().st_mtime > caminho.stat().st_mtime)
    if caminho.exists() and not velha:  # a logo trocada depois refaz a imagem
        return caminho
    if caminho.parent != caminhos.AUTOMACAO / "assets":
        raise ErroMidia(f"sobreposição não encontrada: {caminho}; confira [identidade] sobreposicao no clipline.toml")
    return gerar_sobreposicao(caminho)


def _renderizar(
    receita: Receita, destino: Path, video: Path, numero: int, cartao: Path | None, imagens: Sequence[ImagemNoVideo]
) -> list[str]:
    problemas = validar_receita(receita, destino)
    if problemas:
        raise ErroMidia("; ".join(problemas))
    fim = cartao or escolher_encerramento(numero)
    if fim is None:  # [identidade] encerramentos = []: o corte termina na última fala
        receita = replace(receita, encerramento=False)
    sobreposicao = _sobreposicao() if receita.encerramento else None
    return renderizar_final(receita, video, fim, destino, destino / CORTE_MP4, sobreposicao, imagens=imagens)


def _alertas_gravados(destino: Path) -> tuple[list[str], list[str] | None]:
    """Alertas do preparar (ou todos, em registro antigo) e a lista própria do preparar, se houver."""
    try:
        registro = json.loads((destino / TRABALHO / "registro.json").read_text("utf-8"))
        proprios = registro.get("alertas_preparar")
        if isinstance(proprios, list):
            proprios = [a for a in proprios if isinstance(a, str)]
            return proprios, proprios
        return [a for a in registro.get("alertas", []) if isinstance(a, str)], None
    except (OSError, ValueError, AttributeError):
        return [], None


def montar_episodio(
    pasta: Path,
    numeros: set[int] | None = None,
    forcar: bool = False,
    cartao: Path | None = None,
    sem_imagens: bool = False,
) -> dict[int, str]:
    """Monta o corte.mp4 de cada corte, com as imagens prontas de cada momento (nenhuma com `sem_imagens`)."""
    pasta = Path(pasta)
    video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
    resultados: dict[int, str] = {}
    for corte in ler_aprovados(pasta):
        if numeros is not None and corte.numero not in numeros:
            continue
        destino = pasta_do_corte(pasta, corte)
        if not (destino / TRABALHO / NOME_ARQUIVO).exists():
            resultados[corte.numero] = f"erro: {NOME_ARQUIVO} não encontrado, rode preparar"
            continue
        corte_mp4 = destino / CORTE_MP4
        if corte_mp4.exists() and not forcar:
            resultados[corte.numero] = f"erro: {CORTE_MP4} já existe, use --forcar"
            continue
        faixas: list = []
        anteriores, do_preparar = _alertas_gravados(destino)
        alertas: list[str] = anteriores
        imagens: list[ImagemNoVideo] | None = None
        try:
            corte_mp4.unlink(missing_ok=True)
            receita = ler_receita(destino / TRABALHO)
            faixas = receita.faixas
            receita.planos = _planos_do_corte(destino, receita)
            receita.legenda = _legenda_com_a_fala(pasta, receita)
            escolhidas, das_imagens = ([], []) if sem_imagens else imagens_do_corte(destino)
            do_render = _renderizar(receita, destino, video, corte.numero, cartao, escolhidas)
            if any(a.startswith("sem música") for a in anteriores):
                do_render = [a for a in do_render if not a.startswith("sem música")]
            alertas = anteriores + [a for a in do_render + das_imagens if a not in anteriores]
            imagens = escolhidas
            (destino / IMAGENS_SUGERIDAS).mkdir(exist_ok=True)
            (destino / VIDEO_FINAL).mkdir(exist_ok=True)
            resultado = f"ok com alertas: {'; '.join(alertas)}" if alertas else "ok"
        except ERROS_DA_RECEITA as erro:
            resultado = f"erro: {erro}"
        registrar(
            destino, video, corte, faixas, resultado, alertas, alertas_preparar=do_preparar,
            imagens=[asdict(i) for i in imagens] if imagens is not None and resultado.startswith("ok") else None,
        )
        resultados[corte.numero] = resultado
    return resultados
