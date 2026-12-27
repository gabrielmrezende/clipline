import json
from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path

from esteira import autoria, caminhos, config, fala, foto_em_cima, legenda_animada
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
from esteira.creditos import atualizar as atualizar_creditos
from esteira.enquadrar import TrechoVoz
from esteira.imagens_no_video import imagens_do_corte
from esteira.legenda import lembrar_originais
from esteira.midia import ErroMidia
from esteira.modelos import Corte, Cue
from esteira.planos import Plano, ler_planos, zoom_maximo
from esteira.publicar.post import ErroPost, tirar_credito
from esteira.receita import (
    NOME_ARQUIVO,
    ImagemNoVideo,
    Musica,
    Receita,
    duracao_principal,
    gravar_receita,
    ler_receita,
    validar_receita,
)
from esteira.render import renderizar_final
from esteira.tela import VERTICAL, Tela
from esteira.transcrever import ler_palavras
from esteira.vozes import ErroVozes, ler_vozes

ERROS_DA_RECEITA = (ErroMidia, OSError, ValueError, KeyError, TypeError)
ZOOM_MINIMO = 1.0


def _planos_do_corte(destino: Path, receita: Receita) -> list[Plano]:
    """O enquadramento.json manda quando existe: editá-lo depois do preparar vale no montar."""
    planos = ler_planos(destino / TRABALHO) if (destino / TRABALHO / "enquadramento.json").exists() else receita.planos
    for numero, plano in enumerate(planos, 1):
        if not ZOOM_MINIMO <= plano.zoom <= zoom_maximo(plano):
            raise ErroMidia(f"enquadramento.json: zoom fora de 1,0 a {zoom_maximo(plano):.0f},0 no plano {numero}")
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


def _sobreposicao(tela: Tela = VERTICAL) -> Path | None:
    """A imagem por cima do encerramento. A da esteira (em assets/) é gerada da logo e da arroba na primeira montagem, uma
    para cada tamanho de vídeo;
    a apontada em [identidade] sobreposicao, se faltar, é erro: a esteira não grava na pasta de identidade."""
    caminho = caminhos.sobreposicao_do_canal(config.atual().arroba, config.atual().cor)
    if caminho is None:
        return None
    if caminho.parent == caminhos.AUTOMACAO / "assets" and not tela.em_pe:
        caminho = caminho.with_name(f"{caminho.stem}-{tela.largura}x{tela.altura}{caminho.suffix}")
    logo = caminhos.LOGO
    velha = caminho.parent == caminhos.AUTOMACAO / "assets" and logo.is_file() and caminho.exists() and (
        logo.stat().st_mtime > caminho.stat().st_mtime)
    if caminho.exists() and not velha:  # a logo trocada depois refaz a imagem
        return caminho
    if caminho.parent != caminhos.AUTOMACAO / "assets":
        raise ErroMidia(f"sobreposição não encontrada: {caminho}; confira [identidade] sobreposicao no clipline.toml")
    return gerar_sobreposicao(caminho) if tela.em_pe else gerar_sobreposicao(caminho, tela)


def _renderizar(
    receita: Receita,
    destino: Path,
    video: Path,
    numero: int,
    cartao: Path | None,
    imagens: Sequence[ImagemNoVideo],
    vozes: Sequence[TrechoVoz] = (),
    saida: Path | None = None,
) -> list[str]:
    problemas = validar_receita(receita, destino)
    if problemas:
        raise ErroMidia("; ".join(problemas))
    fim = cartao or escolher_encerramento(numero)
    if fim is None:  # [identidade] encerramentos = []: o corte termina na última fala
        receita = replace(receita, encerramento=False)
    tela = resolver(config.atual(), receita.visual).tela
    sobreposicao = _sobreposicao(tela) if receita.encerramento else None
    return renderizar_final(receita, video, fim, destino, saida or destino / CORTE_MP4, sobreposicao, imagens=imagens, vozes=vozes)


def montar_outra_versao(pasta: Path, corte: Corte, receita: Receita, saida: Path) -> list[str]:
    """O mesmo corte com outra receita (a legenda traduzida), em `saida`. O corte.mp4 e o registro dele não mudam."""
    destino = pasta_do_corte(pasta, corte)
    video = Path(json.loads((Path(pasta) / "episodio.json").read_text("utf-8"))["video"])
    receita = replace(receita, planos=_planos_do_corte(destino, receita))
    return _renderizar(receita, destino, video, corte.numero, None, imagens_do_corte(destino)[0], _vozes_para_nivelar(pasta), saida)


def _vozes_para_nivelar(pasta: Path) -> list[TrechoVoz]:
    """Vazia com a chave desligada ou sem vozes.json (separar as vozes é opcional): o volume fica como na gravação."""
    if not config.atual().voz_por_pessoa:
        return []
    try:
        return ler_vozes(pasta)
    except ErroVozes:
        return []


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


def _musica_que_falta(receita: Receita) -> Musica | None:
    """A música da receita, quando o arquivo dela não está mais no disco."""
    return receita.musica if receita.musica and not Path(receita.musica.arquivo).is_file() else None


def _assumir_sem_musica(destino: Path, musica: Musica) -> list[str]:
    """O vídeo saiu sem a música: a receita e o texto das redes passam a dizer o mesmo. Devolve os alertas."""
    titulo = musica.titulo or Path(musica.arquivo).name
    alertas = [f"sem música: o arquivo de {titulo} não está neste computador (rode clipline preparar e escolha a música "
               "no painel)"]
    post = destino / "post.md"
    nossos = [nome for nome in (f"{TRABALHO}/{NOME_ARQUIVO}", "post.md") if autoria.e_nosso(destino, nome)]
    gravar_receita(destino / TRABALHO, replace(ler_receita(destino / TRABALHO), musica=None))
    if post.is_file():
        try:
            tirar_credito(post, musica, base=destino)
        except (ErroPost, OSError, ValueError) as erro:
            alertas.append(f"tire do post.md o crédito de {titulo}, que não toca no vídeo ({erro})")
    if nossos:  # continua sendo trabalho da esteira, e o próximo `fazer` pode refazer
        autoria.registrar(destino, *nossos, base=destino)
    return alertas


@fala.no_idioma_do_episodio
def montar_episodio(
    pasta: Path,
    numeros: set[int] | None = None,
    forcar: bool = False,
    cartao: Path | None = None,
    sem_imagens: bool = False,
    aceita_sem_musica: bool = False,
) -> dict[int, str]:
    """Monta o corte.mp4 de cada corte, com as imagens prontas de cada momento (nenhuma com `sem_imagens`).
    `aceita_sem_musica`: se o arquivo da música sumiu, monta sem ela e avisa. Sem isso é erro, que é o que a troca de
    música do painel precisa para voltar atrás."""
    pasta = Path(pasta)
    video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
    vozes = _vozes_para_nivelar(pasta)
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
            perdida = _musica_que_falta(receita) if aceita_sem_musica else None
            if perdida:
                receita.musica = None
            receita.legenda = _legenda_com_a_fala(pasta, receita)
            escolhidas, das_imagens = ([], []) if sem_imagens else imagens_do_corte(destino)
            telas = legenda_animada.telas(receita.legenda, resolver(config.atual(), receita.visual), fala.idioma())
            escolhidas = foto_em_cima.com_a_legenda(escolhidas, telas, duracao_principal(receita))
            do_render = _renderizar(receita, destino, video, corte.numero, cartao, escolhidas, vozes)
            if perdida:
                do_render = _assumir_sem_musica(destino, perdida) + [a for a in do_render if a != "sem música"]
            elif any(a.startswith("sem música") for a in anteriores):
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
        if resultado.startswith("ok"):  # fora do registro.json: o aviso some quando a pessoa põe o crédito
            alertas = alertas + atualizar_creditos(destino, corte.numero, [asdict(i) for i in imagens or []], pasta)
            resultado = f"ok com alertas: {'; '.join(alertas)}" if alertas else "ok"
        resultados[corte.numero] = resultado
    return resultados
