"""Quanto cada corte publicado rendeu, e o que isso ensina para a próxima escolha.

As visualizações vêm da lista pública do canal (yt-dlp, sem conta e sem baixar vídeo) e são ligadas ao corte pelo envio que
a esteira fez ou, se a pessoa postou à mão, pelo título. Cada corte vira um número fácil de ler: quantas vezes a mediana do
canal. Só entra na conta quem já teve tempo de ser visto.

O que se aprende vai para a pergunta que escolhe os trechos como dado, nunca como regra: são poucos vídeos, e um vídeo pode
ir bem por motivo que não está nele. As regras do canal continuam em `Contexto/`, que só a pessoa muda.
"""

import json
import re
import statistics
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path

from esteira import caminhos
from esteira.cortar import CORTE_MP4, ler_aprovados, pasta_do_corte
from esteira.entrada import ErroEntrada
from esteira.estilo import Publicado, listar
from esteira.modelos import Corte
from esteira.motor import PASTA as PASTA_DO_AGENTE
from esteira.publicar.fila import ler_fila
from esteira.publicar.post import ErroPost, ler_post

ARQUIVO = "resultados.json"
FOTOGRAFIA = "resultados.md"  # o que entrou na pergunta deste episódio: a pergunta não pode mudar no meio
DIAS_PARA_VALER = 7
VALIDADE_EM_DIAS = 3
MINIMO = 8  # cortes com tempo de tela para dizer qualquer coisa
PARA_COMPARAR = 12  # para comparar o terço mais visto com o menos visto
MOSTRAR = 4
NOTAS = {"gancho": "nota de gancho", "autonomia": "nota de autonomia", "clareza": "nota de clareza", "interesse": "nota de interesse"}


@dataclass
class Resultado:
    episodio: str
    numero: int
    titulo: str
    link: str
    visualizacoes: int
    dias: int  # desde que foi ao ar
    duracao: float
    clima: str = ""
    abertura: str = ""
    imagens: int = 0
    notas: dict[str, float] = field(default_factory=dict)
    vezes: float | None = None  # quantas vezes a mediana; None: ainda é cedo


# --- ligar cada vídeo do canal ao corte ----------------------------------------------------------------------------


def _chave(titulo: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", titulo) if not unicodedata.combining(c))
    return " ".join(re.sub(r"#\w+|[^\w\s]", " ", sem_acento.casefold()).split())


def _curto(texto: object, limite: int = 110) -> str:
    limpo = " ".join(str(texto or "").replace("<", " ").replace(">", " ").split())
    return limpo if len(limpo) <= limite else limpo[: limite - 1].rstrip() + "…"


def _respostas(pasta: Path) -> dict[str, dict]:
    """O que o agente disse de cada trecho quando escolheu: notas e abertura, pelo título."""
    try:
        cortes = json.loads((pasta / PASTA_DO_AGENTE / "cortes.resposta.json").read_text("utf-8"))["cortes"]
        return {_chave(c["titulo"]): c for c in cortes if isinstance(c, dict) and isinstance(c.get("titulo"), str)}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _notas(dados: dict) -> dict[str, float]:
    notas = dados.get("notas")
    if not isinstance(notas, dict):
        return {}
    return {c: float(notas[c]) for c in NOTAS if isinstance(notas.get(c), (int, float)) and not isinstance(notas[c], bool)}


def _quantas_imagens(destino: Path) -> int:
    from esteira.imagens_no_video import no_corte

    return len(no_corte(destino))


def _titulos(destino: Path, corte: Corte) -> set[str]:
    try:
        return {_chave(ler_post(destino / "post.md").youtube_titulo), _chave(corte.titulo)} - {""}
    except (OSError, ErroPost, ValueError):
        return {_chave(corte.titulo)} - {""}


def _data(texto: str) -> datetime | None:
    try:
        return datetime.fromisoformat(texto).replace(tzinfo=None)
    except (ValueError, TypeError):
        return None


def _episodios(base: Path) -> Iterator[Path]:
    yield from sorted(p.parent for p in Path(base).glob("*/aprovados.json"))


def ligar(base: Path, videos: list[Publicado], agora: datetime) -> list[Resultado]:
    """Os cortes da esteira que estão no canal. Título repetido no canal não é ligado a ninguém: seria um palpite."""
    por_id = {v.id: v for v in videos}
    por_titulo: dict[str, list[Publicado]] = {}
    for v in videos:
        por_titulo.setdefault(_chave(v.titulo), []).append(v)
    achados = []
    for pasta in _episodios(base):
        try:
            cortes, fila, respostas = ler_aprovados(pasta), ler_fila(pasta), _respostas(pasta)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        for corte in cortes:
            destino = pasta_do_corte(pasta, corte)
            enviado = next((i for i in fila if i.numero == corte.numero and i.rede == "youtube" and i.id_rede in por_id), None)
            iguais = [v for t in _titulos(destino, corte) for v in por_titulo.get(t, [])]
            video = por_id[enviado.id_rede] if enviado else iguais[0] if len({v.id for v in iguais}) == 1 else None
            if video is None or video.visualizacoes is None:
                continue
            no_ar = _data(enviado.data if enviado else corte.data)
            if no_ar is None or no_ar > agora:  # postado à mão, sem data: não pode ter ido ao ar antes de ser montado
                try:
                    no_ar = datetime.fromtimestamp((destino / CORTE_MP4).stat().st_mtime)
                except OSError:
                    continue
            dito = respostas.get(_chave(corte.titulo), {})
            achados.append(Resultado(
                pasta.name, corte.numero, _curto(corte.titulo), video.url, video.visualizacoes, max(0, (agora - no_ar).days),
                round(corte.fim - corte.inicio, 1), corte.clima, _curto(dito.get("abertura")), _quantas_imagens(destino), _notas(dito)))
    return comparar(achados)


def comparar(resultados: list[Resultado]) -> list[Resultado]:
    """Preenche `vezes` e põe os que mais renderam na frente. Os novos demais ficam no fim, sem número."""
    maduros = [r for r in resultados if r.dias >= DIAS_PARA_VALER]
    mediana = statistics.median(r.visualizacoes for r in maduros) if maduros else 0
    for r in resultados:
        r.vezes = round(r.visualizacoes / mediana, 2) if mediana and r.dias >= DIAS_PARA_VALER else None
    return sorted(resultados, key=lambda r: (r.vezes is None, -(r.vezes or 0), -r.visualizacoes))


# --- guardar e ler ---------------------------------------------------------------------------------------------------


def atualizar(
    base: Path, canal: str, agora: datetime | None = None, listar_canal: Callable[[str], tuple] = listar,
) -> list[Resultado]:
    """Lê as visualizações do canal e grava `resultados.json`. `canal`: o link ou o ID (UC...)."""
    agora = agora or datetime.now()
    endereco = f"https://www.youtube.com/channel/{canal}" if re.fullmatch(r"UC[\w-]{22}", canal) else canal
    resultados = ligar(base, listar_canal(endereco)[0], agora)
    dados = {"versao": 1, "atualizado": agora.isoformat(timespec="minutes"), "cortes": [asdict(r) for r in resultados]}
    caminhos.gravar_atomico(caminhos.garantir_escrita(Path(base) / ARQUIVO, base_extra=base),
                            json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    return resultados


def ler(base: Path) -> tuple[list[Resultado], datetime | None]:
    nomes = {f.name for f in fields(Resultado)}
    try:
        dados = json.loads((Path(base) / ARQUIVO).read_text("utf-8"))
        cortes = [Resultado(**{k: v for k, v in c.items() if k in nomes}) for c in dados["cortes"]]
        return cortes, datetime.fromisoformat(dados["atualizado"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [], None


def vencido(base: Path, agora: datetime) -> bool:
    _, quando = ler(base)
    return quando is None or (agora - quando).days >= VALIDADE_EM_DIAS


# --- o que dizer -----------------------------------------------------------------------------------------------------


def _vezes(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",") + " vezes a mediana"


def _linha(r: Resultado) -> str:
    partes = [f'"{r.titulo}"', f"{r.duracao:.0f} s", f"clima {r.clima}" if r.clima else "", "com imagens" if r.imagens else "sem imagens",
              f'abre com "{r.abertura}"' if r.abertura else ""]
    return f"- {_vezes(r.vezes or 0)}: " + " | ".join(p for p in partes if p)


def para_a_escolha(resultados: list[Resultado]) -> str:
    """O trecho que entra na pergunta dos cortes. Vazio enquanto forem poucos vídeos."""
    maduros = [r for r in resultados if r.vezes is not None]
    if len(maduros) < MINIMO:
        return ""
    return "\n".join([f"{len(maduros)} cortes deste canal, publicados há {DIAS_PARA_VALER} dias ou mais.", "Os que mais renderam:",
                      *map(_linha, maduros[:MOSTRAR]), "Os que menos renderam:", *map(_linha, maduros[-MOSTRAR:])])


def do_episodio(pasta: Path) -> str:
    """O mesmo texto durante todo o episódio: a pergunta feita e a pergunta respondida têm de ser iguais."""
    guardada = Path(pasta) / PASTA_DO_AGENTE / FOTOGRAFIA
    if guardada.is_file():
        return guardada.read_text("utf-8").strip()
    texto = para_a_escolha(ler(Path(pasta).parent)[0])
    if texto:
        guardada.parent.mkdir(parents=True, exist_ok=True)
        caminhos.gravar_atomico(caminhos.garantir_escrita(guardada, base_extra=pasta), texto + "\n", newline="\n")
    return texto


def pistas(resultados: list[Resultado]) -> list[str]:
    """O que separa o terço mais visto do menos visto. Diferença pequena não aparece."""
    maduros = [r for r in resultados if r.vezes is not None]
    if len(maduros) < PARA_COMPARAR:
        return []
    terco = len(maduros) // 3
    mais, menos = maduros[:terco], maduros[-terco:]
    linhas = []

    def comparado(rotulo: str, valor: Callable[[Resultado], float | None], tolerancia: float, unidade: str = "") -> None:
        a, b = ([v for r in grupo if (v := valor(r)) is not None] for grupo in (mais, menos))
        if min(len(a), len(b)) < max(2, terco // 2):
            return
        x, y = statistics.median(a), statistics.median(b)
        if abs(x - y) >= tolerancia:
            linhas.append(f"{rotulo}: {x:g}{unidade} nos {terco} mais vistos, {y:g}{unidade} nos {terco} menos vistos.")

    comparado("Duração", lambda r: r.duracao, 10, " s")
    comparado("Imagens por corte", lambda r: float(r.imagens), 1)
    for chave, rotulo in NOTAS.items():
        comparado(rotulo.capitalize(), lambda r, c=chave: r.notas.get(c), 1.5)
    return linhas


def texto(resultados: list[Resultado]) -> str:
    """O relatório do terminal."""
    if not resultados:
        return ("Nenhum corte da esteira foi achado no canal. A ligação é pelo envio da esteira ou pelo título: se você mudou o "
                "título ao postar, ponha o mesmo no post.md.")
    maduros = [r for r in resultados if r.vezes is not None]
    linhas = [f"{len(resultados)} cortes achados no canal, {len(maduros)} no ar há {DIAS_PARA_VALER} dias ou mais."]
    if maduros:
        linhas.append(f"Mediana: {statistics.median(r.visualizacoes for r in maduros):,.0f} visualizações.".replace(",", "."))
    linhas += ["", *(f"  {r.visualizacoes:>9,}  ".replace(",", ".") + (_vezes(r.vezes) if r.vezes is not None else f"no ar há {r.dias} dias, cedo para comparar")
                     + f"  {r.titulo}" for r in resultados)]
    achadas = pistas(resultados)
    if achadas:
        linhas += ["", "O que separa os mais vistos (indício, não prova):", *(f"  {p}" for p in achadas)]
    linhas += ["", "A próxima escolha de trechos já leva isto em conta." if len(maduros) >= MINIMO
               else f"Faltam {MINIMO - len(maduros)} cortes com {DIAS_PARA_VALER} dias no ar para a escolha dos trechos levar isto em conta."]
    return "\n".join(linhas)


def atualizar_se_preciso(base: Path, canais: tuple[str, ...], agora: datetime) -> None:
    """Para o `fazer`: uma vez a cada poucos dias, em silêncio. Sem rede ou sem canal, a escolha segue sem isto."""
    if not canais or not vencido(base, agora) or not any(True for _ in _episodios(base)):
        return
    try:
        atualizar(base, canais[0], agora)
    except (ErroEntrada, OSError, ValueError, KeyError, TypeError, caminhos.EscritaProibida):
        return
