import json
import re
import urllib.parse
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from esteira import fala
from esteira.caminhos import MUSICAS, gravar_atomico
from esteira.midia import duracao_audio, executar_ffmpeg
from esteira.modelos import Corte
from esteira.rede import abrir, baixar_url
from esteira.receita import VOLUME_PADRAO, Musica, duracao_principal, gravar_receita, ler_receita

CATALOGO_URL = "https://incompetech.com/music/royalty-free/pieces.json"
ARQUIVOS_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"

CLIMAS = {
    "leve": {"bright", "bouncy", "humorous"},
    "tenso": {"suspenseful", "driving", "intense"},
    "inspirador": {"uplifting", "epic"},
    "reflexivo": {"calming", "relaxed", "somber"},
}
CLIMAS_VALIDOS = tuple(CLIMAS)

MARCACOES_EXCLUIDAS = {"eerie", "unnerving", "dark", "aggressive", "action"}
INSTRUMENTOS_EXCLUIDOS = ("voice", "vocal", "choir")
DURACAO_MINIMA = 90
DURACAO_MAXIMA = 360
RECENTES = 10
MUSICAS_DO_EPISODIO = "musicas-do-episodio.json"
TERMOS_LEVES = ("piano", "strings", "guitar", "synth", "pad")
TERMOS_PESADOS = ("drums", "brass", "percussion")


def baixar_catalogo() -> list[dict]:
    with abrir(CATALOGO_URL) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


def _segundos(duracao: str) -> int:
    horas, minutos, segundos = (int(parte) for parte in duracao.split(":"))
    return horas * 3600 + minutos * 60 + segundos


def _marcacoes(peca: dict) -> set[str]:
    return {m.strip().lower() for m in (peca.get("feel") or "").split(",") if m.strip()}


def clima_da_faixa(peca: dict) -> str | None:
    if not DURACAO_MINIMA <= _segundos(peca["length"]) <= DURACAO_MAXIMA:
        return None
    marcacoes = _marcacoes(peca)
    if marcacoes & MARCACOES_EXCLUIDAS:
        return None
    instrumentos = (peca.get("instruments") or "").lower()
    if any(termo in instrumentos for termo in INSTRUMENTOS_EXCLUIDOS):
        return None
    return next((clima for clima, aceitas in CLIMAS.items() if marcacoes & aceitas), None)


def _pontos(peca: dict) -> int:
    instrumentos = (peca.get("instruments") or "").lower()
    return sum(t in instrumentos for t in TERMOS_LEVES) - sum(t in instrumentos for t in TERMOS_PESADOS)


def propor(pecas: list[dict], por_clima: int = 10) -> dict[str, list[dict]]:
    grupos: dict[str, list[dict]] = {clima: [] for clima in CLIMAS_VALIDOS}
    for peca in pecas:
        clima = clima_da_faixa(peca)
        if clima:
            grupos[clima].append(peca)
    return {
        clima: sorted(grupo, key=lambda p: (-_pontos(p), p["title"]))[:por_clima]
        for clima, grupo in grupos.items()
    }


def escrever_proposta(selecao: dict[str, list[dict]], pasta: Path, forcar: bool = False) -> None:
    if (pasta / "aprovadas.json").exists() and not forcar:
        raise FileExistsError("musicas/aprovadas.json já existe e pode ter sido aprovado, use --forcar")
    pasta.mkdir(parents=True, exist_ok=True)
    linhas = ["# Proposta de músicas", ""]
    for clima, pecas in selecao.items():
        linhas += [f"## {clima}", ""]
        for peca in pecas:
            link = ARQUIVOS_URL + urllib.parse.quote(peca["filename"])
            linhas += [
                f"- **{peca['title']}** ({peca['length']})",
                f"  - Instrumentos: {peca.get('instruments') or ''}",
                f"  - Ouvir: {link}",
                f"  - {peca.get('description') or ''}",
            ]
        linhas.append("")
    (pasta / "proposta.md").write_text("\n".join(linhas), "utf-8", newline="\n")
    aprovadas = {clima: [p["filename"] for p in pecas] for clima, pecas in selecao.items()}
    (pasta / "aprovadas.json").write_text(
        json.dumps(aprovadas, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n"
    )


@dataclass
class Faixa:
    titulo: str
    clima: str
    duracao: float
    arquivo: str
    credito: str


def credito(titulo: str, idioma: str = "pt") -> str:
    if idioma == "pt":
        return f"Música: {titulo} — Kevin MacLeod (incompetech.com), licença CC BY 4.0"
    if idioma == "es":
        return f"Música: {titulo} — Kevin MacLeod (incompetech.com), licencia CC BY 4.0"
    return f"Music: {titulo} — Kevin MacLeod (incompetech.com), licensed under CC BY 4.0"


_DA_ESTEIRA = re.compile(r"(?:Música|Music): (?P<titulo>.+) — Kevin MacLeod \(incompetech\.com\), (?:licença|licencia|licensed under) "
                         r"CC BY 4\.0\.?")


def _titulo(texto: str) -> str:
    """O título da faixa num crédito escrito pela esteira, em qualquer idioma; vazio num crédito escrito à mão."""
    achado = _DA_ESTEIRA.fullmatch(texto.strip())
    return achado["titulo"] if achado else ""


def no_idioma(texto: str, idioma: str) -> str:
    """O mesmo crédito em outro idioma. Um escrito à mão fica como está."""
    titulo = _titulo(texto)
    return credito(titulo, idioma) if titulo else texto


def versoes(texto: str) -> list[str]:
    """O crédito como está na receita e nos outros idiomas em que a esteira o escreve, sem o ponto final."""
    titulo, como_esta = _titulo(texto), texto.strip().rstrip(".")
    outras = [credito(titulo, i) for i in ("pt", "es", "en")] if titulo else []
    return list(dict.fromkeys(v for v in (como_esta, *outras) if v))


def _solto(texto: str) -> str:
    return " ".join(re.sub(r"[—–-]", " ", texto).casefold().split())


def creditada(texto: str, credito_da_faixa: str) -> bool:
    """O texto credita a faixa? Vale em qualquer idioma: numa mesma linha, o título, o autor e a licença. Um crédito
    escrito à mão precisa estar como foi escrito."""
    titulo = _titulo(credito_da_faixa)
    if not titulo:
        return _solto(credito_da_faixa.strip().rstrip(".")) in _solto(texto)
    partes = [_solto(p) for p in (titulo, "Kevin MacLeod", "CC BY 4.0")]
    return any(all(p in linha for p in partes) for linha in map(_solto, texto.splitlines()))


def sem_credito(texto: str, credito_da_faixa: str) -> str:
    for versao in versoes(credito_da_faixa):
        texto = texto.replace(versao, "")
    return texto


def ler_catalogo(pasta: Path, idioma: str | None = None) -> list[Faixa]:
    """O crédito sai no idioma do canal; um crédito escrito à mão no catálogo fica como está."""
    arquivo = pasta / "catalogo.json"
    if not arquivo.exists():
        return []
    faixas = [Faixa(**item) for item in json.loads(arquivo.read_text("utf-8"))]
    idioma = idioma or fala.idioma()
    return [replace(f, credito=credito(f.titulo, idioma)) if f.credito == credito(f.titulo) else f for f in faixas]


def gravar_catalogo(pasta: Path, faixas: list[Faixa]) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    texto = json.dumps([asdict(f) for f in faixas], ensure_ascii=False, indent=2) + "\n"
    gravar_atomico(pasta / "catalogo.json", texto, newline="\n")


def _processar(pasta: Path, clima: str, peca: dict, baixar: Callable[[str, Path], None]) -> Faixa:
    nome = peca["filename"]
    destino = pasta / clima / nome
    destino.parent.mkdir(parents=True, exist_ok=True)
    bruto = destino.with_name(nome + ".tmp")
    normalizado = destino.with_name(nome + ".norm.tmp")
    try:
        baixar(ARQUIVOS_URL + urllib.parse.quote(nome), bruto)
        executar_ffmpeg([
            "-y", "-i", str(bruto), "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:a", "libmp3lame", "-b:a", "192k", "-f", "mp3", str(normalizado),
        ])
        duracao = round(duracao_audio(normalizado), 1)
        normalizado.replace(destino)
    finally:
        bruto.unlink(missing_ok=True)
        normalizado.unlink(missing_ok=True)
    return Faixa(peca["title"], clima, duracao, f"{clima}/{nome}", credito(peca["title"]))


def baixar_musicas(
    pasta: Path, pecas: list[dict], baixar: Callable[[str, Path], None] = baixar_url
) -> list[str]:
    aprovadas = json.loads((pasta / "aprovadas.json").read_text("utf-8"))
    por_arquivo = {p["filename"]: p for p in pecas}
    catalogo = {f.arquivo: f for f in ler_catalogo(pasta)}
    erros = []
    for clima in CLIMAS_VALIDOS:
        for nome in aprovadas.get(clima, []):
            # Catalogada e no disco: nada a fazer. Num clone novo, o catálogo vem do git e os .mp3 não: baixa de novo.
            if f"{clima}/{nome}" in catalogo and (pasta / clima / nome).is_file():
                continue
            try:
                if nome not in por_arquivo:
                    raise KeyError("não está no catálogo do Incompetech")
                faixa = _processar(pasta, clima, por_arquivo[nome], baixar)
            except Exception as erro:
                erros.append(f"falha em {nome}: {erro}")
                continue
            catalogo[faixa.arquivo] = faixa
    ordem = [f"{clima}/{nome}" for clima in CLIMAS_VALIDOS for nome in aprovadas.get(clima, [])]
    ordenadas = [catalogo[a] for a in ordem if a in catalogo]
    ordenadas += [f for a, f in catalogo.items() if a not in ordem]
    gravar_catalogo(pasta, ordenadas)
    return erros


def ler_uso(pasta: Path) -> dict[str, dict]:
    arquivo = pasta / "uso.json"
    return json.loads(arquivo.read_text("utf-8")) if arquivo.exists() else {}


def gravar_uso(pasta: Path, uso: dict[str, dict]) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(uso, ensure_ascii=False, indent=2) + "\n"
    gravar_atomico(pasta / "uso.json", texto, newline="\n")


def registrar_uso(
    chave: str, faixa: Faixa, pasta_musicas: Path = MUSICAS, agora: Callable[[], datetime] = datetime.now
) -> None:
    uso = ler_uso(pasta_musicas)
    uso.pop(chave, None)
    uso[chave] = {"arquivo": faixa.arquivo, "data": agora().isoformat(timespec="seconds")}
    gravar_uso(pasta_musicas, uso)


def ler_musicas_do_episodio(pasta: Path, catalogo: list[Faixa]) -> tuple[list[tuple[Faixa, str]], list[str]]:
    arquivo = pasta / MUSICAS_DO_EPISODIO
    if not arquivo.exists():
        return [], []
    ilegivel = f"{MUSICAS_DO_EPISODIO} ilegível"
    try:
        itens = json.loads(arquivo.read_text("utf-8"))["faixas"]
        if not isinstance(itens, list):
            return [], [ilegivel]
        pedidas = [(str(item["arquivo"]), str(item.get("motivo") or "")) for item in itens]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [], [ilegivel]
    por_arquivo = {f.arquivo: f for f in catalogo}
    faixas, avisos = [], []
    for nome, motivo in pedidas:
        if nome in por_arquivo:
            faixas.append((por_arquivo[nome], motivo))
        else:
            avisos.append(f"faixa fora do catálogo: {nome}")
    return faixas, avisos


def escolher_musica(
    clima: str, catalogo: list[Faixa], uso: dict[str, dict], duracao: float, chave: str
) -> Faixa | None:
    candidatas = [f for f in catalogo if f.clima == clima]
    outros = [u for c, u in uso.items() if c != chave]
    ordem = [u for _, u in sorted(enumerate(outros), key=lambda par: (par[1]["data"], par[0]))]
    recentes = {u["arquivo"] for u in ordem[-RECENTES:]}
    livres = [f for f in candidatas if f.arquivo not in recentes] or candidatas
    ultimo_uso = {u["arquivo"]: posicao for posicao, u in enumerate(ordem)}
    return min(livres, key=lambda f: (f.duracao < duracao, ultimo_uso.get(f.arquivo, -1)), default=None)


def motivo_sem_musica(clima: str, pasta_musicas: Path = MUSICAS) -> str:
    """O alerta do corte que ficou sem faixa: o catálogo não tem o clima, ou tem e os .mp3 não foram baixados."""
    if any(f.clima == clima for f in ler_catalogo(pasta_musicas)):
        return f"sem música: as faixas do clima {clima} não estão neste computador (rode clipline preparar)"
    return f"sem música para o clima {clima}"


def atualizar_musica(pasta_corte: Path, corte: Corte, chave: str, pasta_musicas: Path = MUSICAS) -> str | None:
    receita = ler_receita(pasta_corte)
    uso = ler_uso(pasta_musicas)
    no_disco = [f for f in ler_catalogo(pasta_musicas) if (pasta_musicas / f.arquivo).is_file()]
    faixa = escolher_musica(corte.clima, no_disco, uso, duracao_principal(receita), chave)
    receita.musica = Musica(str(pasta_musicas / faixa.arquivo), VOLUME_PADRAO, faixa.titulo, faixa.credito) if faixa else None
    gravar_receita(pasta_corte, receita)
    if faixa:
        registrar_uso(chave, faixa, pasta_musicas)
    elif uso.pop(chave, None) is None:
        return None
    else:
        gravar_uso(pasta_musicas, uso)
    return faixa.titulo if faixa else None
