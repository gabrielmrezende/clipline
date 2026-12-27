import json
import re
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from esteira import config, correcoes, enfase, fala, tela, tempos_da_voz, tiradas, voz_no_som
from esteira.aparencia import do_episodio, resolver
from esteira.caminhos import CONTEXTO, ENCERRAMENTOS, MUSICAS, gravar_atomico
from esteira.enquadrar import _mmss
from esteira.episodio import slug
from esteira.legenda import cues_do_canal, escrever_srt
from esteira.limpeza import TemSom, planejar_limpeza, remapear, tem_som_pelos_silencios
from esteira.midia import ErroMidia, silencios, versao_ffmpeg
from esteira.modelos import Corte, Edicao, Palavra
from esteira.musica import atualizar_musica, motivo_sem_musica
from esteira.planos import ler_planos
from esteira.receita import NOME_ARQUIVO, Receita, gravar_receita, ler_receita, visual_guardado
from esteira.transcrever import carregar_glossario, ler_palavras
from esteira.validar import validar_trecho


TRABALHO = "trabalho"
IMAGENS_SUGERIDAS = "imagens-sugeridas"
VIDEO_FINAL = "video-final"
EM_VOLTA = 1.5  # segundos ouvidos antes e depois do corte, para a primeira e a última palavra
CORTE_MP4 = "corte.mp4"


def pasta_de_trabalho(destino: Path) -> Path:
    pasta = Path(destino) / TRABALHO
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def ler_aprovados(pasta: Path) -> list[Corte]:
    """Os cortes do aprovados.json. Formato errado vira ErroContrato (um ValueError) com arquivo, campo e correção."""
    from esteira.contrato import ErroContrato, conferir_aprovados

    texto = (Path(pasta) / "aprovados.json").read_text("utf-8")  # ausente: FileNotFoundError, como antes
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError as erro:
        raise ErroContrato(f"aprovados.json: linha {erro.lineno}, coluna {erro.colno}: JSON inválido: {erro.msg}") from None
    problemas = conferir_aprovados(dados)
    if problemas:
        raise ErroContrato("; ".join(str(p) for p in problemas[:5]))
    return [Corte(**c) for c in dados["cortes"]]


def escolher_encerramento(numero: int) -> Path | None:
    """Um vídeo de encerramento por corte, em rodízio. None quando não há nenhum ([identidade] encerramentos = [])."""
    if not ENCERRAMENTOS:
        return None
    return ENCERRAMENTOS[(numero - 1) % len(ENCERRAMENTOS)]


def pasta_do_corte(pasta: Path, corte: Corte) -> Path:
    return Path(pasta) / f"{corte.numero:02d}-{slug(corte.titulo)}"


def _escrever_edicoes(edicoes: list[Edicao], caminho: Path) -> None:
    linhas = ["# Edições automáticas", "", "Confira se nenhuma remoção mudou o sentido da fala.", ""]
    linhas += [f"- {e.inicio:.2f}s a {e.fim:.2f}s: {e.motivo} {e.texto}".rstrip() for e in edicoes]
    if not edicoes:
        linhas.append("- Nenhuma remoção.")
    caminho.write_text("\n".join(linhas) + "\n", "utf-8")


def registrar(
    destino: Path,
    video: Path,
    corte: Corte,
    faixas: list,
    resultado: str,
    alertas: list[str] | None = None,
    alertas_preparar: list[str] | None = None,
    imagens: list[dict] | None = None,
) -> None:
    """`imagens`: as que entraram no corte.mp4 (só na montagem que deu certo)."""
    dados = {
        "video": str(video),
        "corte": asdict(corte),
        "faixas": faixas,
        "ffmpeg": versao_ffmpeg(),
        "data": datetime.now().isoformat(timespec="seconds"),
        "resultado": resultado,
        "alertas": alertas or [],
    }
    if alertas_preparar is not None:
        dados["alertas_preparar"] = alertas_preparar
    if imagens is not None:
        dados["imagens"] = imagens
    gravar_atomico(pasta_de_trabalho(destino) / "registro.json", json.dumps(dados, ensure_ascii=False, indent=2))


def _com_enfase(cues: list, trecho: list[Palavra], faixas: list, video: Path, visual: dict) -> list:
    """A palavra dita com mais força, marcada quando o estilo do corte pede. Sem conseguir ouvir, nada muda."""
    if not resolver(config.atual(), visual).enfase:
        return cues
    try:
        return enfase.marcar(cues, trecho, faixas, video, fala.idioma())
    except (ErroMidia, OSError, ValueError):
        return cues


def _na_voz(palavras: list[Palavra], corte: Corte, escuta: voz_no_som.Escuta | None) -> list[Palavra]:
    """As mesmas palavras; em volta do corte, com o tempo conferido na voz, o que uma transcrição antiga não fez."""
    perto = _perto(palavras, corte)
    if escuta is None or escuta.da_transcricao or not perto:
        return palavras
    a, b = perto[0], perto[-1] + 1
    return [*palavras[:a], *tempos_da_voz.acertar(palavras[a:b], escuta), *palavras[b:]]


def _perto(palavras: list[Palavra], corte: Corte) -> list[int]:
    return [i for i, p in enumerate(palavras) if p.fim > corte.inicio - EM_VOLTA and p.inicio < corte.fim + EM_VOLTA]


def palavras_na_voz(pasta: Path, corte: Corte, palavras: list[Palavra]) -> list[Palavra]:
    """As palavras com os tempos que o `preparar` usa hoje neste corte."""
    try:
        video = Path(json.loads((Path(pasta) / "episodio.json").read_text("utf-8"))["video"])
    except (OSError, ValueError, KeyError, TypeError):
        return palavras
    return _na_voz(palavras, corte, _escutar(pasta, video, corte))


def _pela_voz(
    palavras: list[Palavra], corte: Corte, escuta: voz_no_som.Escuta,
) -> tuple[list[Palavra], float, tuple[float, float] | None]:
    """As palavras com o tempo conferido na voz, onde acaba a última, e onde o corte começa e acaba para nenhuma sair pela
    metade."""
    perto = _perto(palavras, corte)
    # Transcrito de novo, o vídeo devolve a última palavra acabando um pouco depois: ela continua sendo do corte.
    dentro = [i for i in perto if (palavras[i].inicio + palavras[i].fim) / 2 >= corte.inicio
              and palavras[i].inicio < corte.fim - 0.05 and palavras[i].fim <= corte.fim + tempos_da_voz.CAUDA]
    if not dentro:
        return palavras, corte.fim, None
    palavras = _na_voz(palavras, corte, escuta)
    pontas = (tempos_da_voz.comeco_do_corte(palavras, dentro[0], escuta),
              max(corte.fim, tempos_da_voz.fim_do_corte(palavras, dentro[-1], escuta)))
    return palavras, max(corte.fim, palavras[dentro[-1]].fim), pontas


def _preparar_um(
    destino: Path, corte: Corte, palavras: list[Palavra], nomes: list[str], tem_som: TemSom | None = None,
    video: Path | None = None, escuta: voz_no_som.Escuta | None = None,
) -> list:
    fim, pontas = corte.fim, None
    if escuta is not None:
        palavras, fim, pontas = _pela_voz(palavras, corte, escuta)
    faixas, edicoes = planejar_limpeza(
        palavras, corte.inicio, fim, tem_som, tiradas=tiradas.valendo(Path(destino) / TRABALHO),
        vazios=escuta.vazios if escuta is not None else None, pontas=pontas)
    trecho = [p for p in palavras if p.fim > corte.inicio and p.inicio < corte.fim]
    trabalho = pasta_de_trabalho(destino)
    visual = visual_guardado(trabalho) or do_episodio(destino)
    visual = {c: v for c, v in visual.items() if c != "formato"} | tela.do_corte(destino).no_visual
    cues = cues_do_canal(trecho, faixas, nomes, visual)
    if video is not None:
        cues = _com_enfase(cues, trecho, faixas, video, visual)
    escrever_srt(cues, trabalho / "legenda.srt")
    _escrever_edicoes(edicoes, trabalho / "edicoes.md")
    gravar_receita(trabalho, Receita(
        faixas, ler_planos(trabalho), cues, visual=visual, gancho=getattr(corte, "gancho", None) or ""))
    return faixas


def _alertas_de_planos(destino: Path) -> list[str]:
    arquivo = Path(destino) / TRABALHO / "alertas-planos.json"
    if not arquivo.exists():
        return []
    try:
        dados = json.loads(arquivo.read_text("utf-8"))
    except (OSError, ValueError) as erro:
        return [f"alertas-planos.json ilegível: {erro}"]
    if not isinstance(dados, list):
        return ["alertas-planos.json ilegível: não é uma lista"]
    return [str(a) for a in dados]


SEM_ENQUADRAMENTO = "sem enquadramento.json: rode planos"


def _no_tempo_do_corte(alerta: str, corte: Corte, faixas: list[tuple[float, float]]) -> str:
    """'MM:SS texto' relativo ao início do corte na linha do episódio -> tempo no corte.mp4.
    Um instante dentro de uma pausa removida vai para o próximo instante mantido."""
    achado = re.match(r"(\d+):(\d{2}) (.*)", alerta)
    if achado is None or not faixas:
        return alerta
    minutos, segundos, texto = achado.groups()
    t = corte.inicio + int(minutos) * 60 + int(segundos)
    novo = remapear(t, faixas)
    if novo is None:
        seguinte = next((de for de, _ in faixas if de >= t), None)
        novo = remapear(seguinte, faixas) if seguinte is not None else sum(b - a for a, b in faixas)
    return f"{_mmss(novo)} {texto}"


SEM_MEDIR_SILENCIO = "não consegui medir o silêncio do áudio: pausas cortadas só pela transcrição; confira edicoes.md"
MedirSilencio = Callable[[Path, float, float], list[tuple[float, float]]]


def _vozes_do_episodio(pasta: Path) -> list[tuple[float, float]]:
    try:
        dados = json.loads((Path(pasta) / "transcricao" / "vozes.json").read_text("utf-8"))
        return [(float(t["inicio"]), float(t["fim"])) for t in dados["trechos"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _tem_som(medir: MedirSilencio | None, video: Path, corte: Corte, vozes) -> tuple[TemSom | None, str | None]:
    if medir is None:
        return None, None
    try:
        intervalos = medir(video, corte.inicio, corte.fim)
    except (ErroMidia, OSError, ValueError) as erro:
        return None, f"{SEM_MEDIR_SILENCIO} ({str(erro)[:120]})"
    dentro = [(a, b) for a, b in vozes if b > corte.inicio and a < corte.fim]
    return tem_som_pelos_silencios(intervalos, dentro), None


def _escutar(pasta: Path, video: Path, corte: Corte) -> voz_no_som.Escuta | None:
    """A voz em volta do corte; None sem o detector, e aí as pausas são conferidas pelo volume."""
    try:
        return voz_no_som.do_trecho(pasta, video, max(0.0, corte.inicio - EM_VOLTA), corte.fim + EM_VOLTA)
    except (ErroMidia, OSError, ValueError):
        return None


@fala.no_idioma_do_episodio
def preparar_episodio(
    pasta: Path,
    numeros: set[int] | None = None,
    forcar: bool = False,
    nomes: list[str] | None = None,
    pasta_musicas: Path = MUSICAS,
    medir_silencio: MedirSilencio | None = silencios,
) -> dict[int, str]:
    """As pausas são conferidas pela voz (voz_no_som.py) e, sem o detector dela, pelo volume. `medir_silencio`: outra medida
    do volume, que passa a valer sozinha (None: só pela transcrição)."""
    pasta = Path(pasta)
    episodio = json.loads((pasta / "episodio.json").read_text("utf-8"))
    video = Path(episodio["video"])
    palavras = ler_palavras(pasta)
    if nomes is None:
        nomes = carregar_glossario(CONTEXTO / "glossario.md")

    resultados: dict[int, str] = {}
    vozes = _vozes_do_episodio(pasta)
    for corte in ler_aprovados(pasta):
        if numeros is not None and corte.numero not in numeros:
            continue
        destino = pasta_do_corte(pasta, corte)
        if (destino / TRABALHO / NOME_ARQUIVO).exists() and not forcar:
            resultados[corte.numero] = f"erro: {NOME_ARQUIVO} já existe, use --forcar"
            continue
        destino.mkdir(exist_ok=True)
        problemas = validar_trecho(palavras, corte, episodio["duracao"])
        faixas: list = []
        alertas = _alertas_de_planos(destino)
        try:
            if problemas:
                raise ErroMidia("; ".join(problemas))
            escuta = _escutar(pasta, video, corte) if medir_silencio is silencios else None
            tem_som, aviso_silencio = _tem_som(medir_silencio, video, corte, vozes) if escuta is None else (None, None)
            if aviso_silencio:
                alertas.append(aviso_silencio)
            faixas = _preparar_um(destino, corte, palavras, nomes, tem_som, video, escuta)
            correcoes.anotar(pasta, pasta_de_trabalho(destino), faixas)
            alertas = [_no_tempo_do_corte(a, corte, faixas) for a in alertas]
            if not (destino / TRABALHO / "enquadramento.json").exists():
                alertas.append(SEM_ENQUADRAMENTO)
            try:
                if atualizar_musica(pasta_de_trabalho(destino), corte, f"{pasta.name}/{destino.name}", pasta_musicas) is None:
                    alertas.append(motivo_sem_musica(corte.clima, pasta_musicas))
            except (OSError, ValueError, KeyError, TypeError) as erro:
                alertas.append(f"música: erro {erro}")
            resultado = f"ok com alertas: {'; '.join(alertas)}" if alertas else "ok"
        except (ErroMidia, OSError, ValueError) as erro:
            resultado = f"erro: {erro}"
        if resultado.startswith("erro") and forcar:
            (destino / TRABALHO / NOME_ARQUIVO).unlink(missing_ok=True)
        registrar(destino, video, corte, faixas, resultado, alertas, alertas_preparar=list(alertas))
        resultados[corte.numero] = resultado
    return resultados
