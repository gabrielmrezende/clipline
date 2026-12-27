"""Quem faz o julgamento (escolher trechos, imagens e textos) no `clipline fazer`.

Três motores, a mesma pergunta e a mesma conferência:

- `claude` e `codex`: o Claude Code ou o Codex em modo não interativo, sem ferramentas que gravem ou publiquem;
- `sessao`: o agente que já está conversando com a pessoa. A pergunta vira um arquivo em `<episódio>/agente/`, o
  agente grava a resposta ao lado e roda o `fazer` de novo.

A resposta é sempre um objeto JSON e só vale depois de passar pela conferência de quem perguntou. Ela fica guardada:
rodar de novo não pergunta (nem gasta) duas vezes, a menos que a pergunta tenha mudado. Quando a pergunta tem itens (uma
foto por momento) e só alguns mudam, a resposta dos outros continua valendo.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from esteira import caminhos
from esteira.agente import ErroAgente, extrair_json

PASTA = "agente"
NOMES = ("claude", "codex", "sessao")
TEMPO_LIMITE = 900
TENTATIVAS = 2
# Variáveis que o Claude Code e o Codex põem no terminal que abrem: dentro deles, quem responde é a própria sessão.
MARCAS_DE_SESSAO = ("CLAUDECODE", "CODEX_THREAD_ID", "CODEX_SANDBOX")
# Só da conversa que está aberta: o Claude chamado daqui é outro, e não filho dela.
SO_DA_CONVERSA = ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION")
SEM_MOTOR = (
    "Não achei o Claude Code nem o Codex neste computador. Abra esta pasta no aplicativo de um deles e peça os cortes na "
    "conversa. Para o painel escolher sozinho, instale o Claude Code ou o Codex de terminal e entre na sua conta."
)
Conferir = Callable[[dict], list[str]]
Executar = Callable[[list[str], str, Path], str]


class Pendente(Exception):
    """O motor `sessao` escreveu a pergunta e espera a resposta do agente da conversa."""

    def __init__(self, chave: str, pedido: Path, resposta: Path, motivo: str = "") -> None:
        """`motivo`: por que a resposta que já existia não serviu, numa frase; "" quando não havia nenhuma."""
        super().__init__(f"responda {pedido.name} em {resposta.name}")
        self.chave, self.pedido, self.resposta, self.motivo = chave, pedido, resposta, motivo


def quantas_esperam(pendentes: Sequence[Pendente]) -> str:
    """O que dizer a quem espera: quantas perguntas faltam e, se uma resposta foi recusada, por quê."""
    texto = "1 pergunta espera" if len(pendentes) == 1 else f"{len(pendentes)} perguntas esperam"
    recusas = [f"{p.chave}: {p.motivo}" for p in pendentes if p.motivo]
    return f"{texto} a resposta do agente" + (f" ({'; '.join(recusas)})" if recusas else "")


@dataclass(frozen=True)
class Pergunta:
    chave: str  # nome dos arquivos: "cortes", "03-momentos"...
    texto: str  # precisa ser igual para a mesma situação: é o que diz se a resposta guardada ainda vale
    imagens: tuple[Path, ...] = ()
    campo: str = ""  # onde a resposta tem uma entrada por item: {"fotos": {"1": ..., "2": ...}}
    itens: Mapping[str, str] = field(default_factory=dict)  # item -> o que ele mostra: se não muda, a resposta dele vale


def lugares_conhecidos(nome: str, casa: Path | None = None, ambiente: Mapping[str, str] | None = None) -> list[Path]:
    """Onde cada instalador põe o programa, do que a pessoa instalou para o terminal ao que veio dentro de um editor ou
    aplicativo. Nem todos entram no PATH, e um painel aberto pelo atalho não vê o PATH do terminal."""
    ambiente = os.environ if ambiente is None else ambiente
    casa = casa or Path.home()
    exe = f"{nome}.exe" if os.name == "nt" else nome
    local, roaming = (Path(ambiente.get(v) or casa / "AppData" / p) for v, p in (("LOCALAPPDATA", "Local"), ("APPDATA", "Roaming")))
    dentro = {
        "claude": ("anthropic.claude-code-*", f"resources/native-binary/{exe}"),
        "codex": ("openai.chatgpt-*", f"bin/*/{exe}"),
    }[nome]
    lugares = [casa / ".local" / "bin" / exe]
    if os.name == "nt":
        lugares += [local / "Programs" / "OpenAI" / "Codex" / "bin" / exe] if nome == "codex" else []
        lugares += [local / "Microsoft" / "WinGet" / "Links" / exe, roaming / "npm" / f"{nome}.cmd"]
    else:
        lugares += [Path("/opt/homebrew/bin") / nome, Path("/usr/local/bin") / nome]
    for editor in (".vscode", ".vscode-insiders", ".cursor"):
        lugares += _do_mais_novo((casa / editor / "extensions").glob("/".join(dentro)))
    if nome == "codex":  # o aplicativo do Codex usa a mesma conta do Codex de terminal (~/.codex)
        lugares += _do_mais_novo((local / "OpenAI" / "Codex" / "bin").glob(f"*/{exe}")) if os.name == "nt" \
            else [Path("/Applications/Codex.app/Contents/Resources/codex")]
    return lugares


def _do_mais_novo(achados: Iterable[Path]) -> list[Path]:
    """Cada atualização deixa uma pasta nova ao lado da antiga."""
    return sorted(achados, key=lambda p: p.stat().st_mtime, reverse=True)


def _fora_do_path(nome: str) -> str | None:
    try:
        return next((str(p) for p in lugares_conhecidos(nome) if p.is_file()), None)
    except OSError:  # a extensão pode estar sendo atualizada agora
        return None


def achar_programa(nome: str) -> str | None:
    """O caminho completo do `claude` ou do `codex`: o do PATH ou, sem ele, o de um lugar conhecido."""
    return shutil.which(nome) or _fora_do_path(nome)


def escolher(
    pedido: str = "", configurado: str = "", ambiente: Mapping[str, str] | None = None,
    achar: Callable[[str], str | None] | None = None,
) -> str:
    """O motor pedido no comando, o do clipline.toml, o da sessão aberta ou o que estiver instalado, nesta ordem. O que está
    no PATH vem antes do que só se acha num lugar conhecido."""
    ambiente = os.environ if ambiente is None else ambiente
    buscas = (achar,) if achar else (shutil.which, _fora_do_path)
    nome = pedido or configurado
    if nome and nome not in NOMES:
        raise ErroAgente(f"motor desconhecido: {nome}. Use um destes: {', '.join(NOMES)}")
    if nome == "sessao":
        return nome
    if nome:
        if not any(busca(nome) for busca in buscas):
            raise ErroAgente(nao_achei(nome))
        return nome
    if any(ambiente.get(marca) for marca in MARCAS_DE_SESSAO):
        return "sessao"
    achado = next((n for busca in buscas for n in ("claude", "codex") if busca(n)), None)
    if achado is None:
        raise ErroAgente(SEM_MOTOR)
    return achado


def nao_achei(nome: str) -> str:
    return (f"o {nome} não está instalado, ou está num lugar que o Clipline não conhece. Se o comando {nome} funciona no seu "
            "terminal, rode o Clipline por ele")


def sem_conversa(configurado: str = "") -> str:
    """O motor de um trabalho que roda sem ninguém conversando (painel, vigia): só o Claude Code ou o Codex instalado.
    A `sessao` não serve: ninguém responderia à pergunta."""
    return escolher("", "" if configurado == "sessao" else configurado, ambiente={})


# --- os comandos ------------------------------------------------------------------------------------------------


def comando_claude(modelo: str, com_imagens: bool) -> list[str]:
    """Sem nenhuma ferramenta e sem servidores MCP: a transcrição é texto de terceiros e a resposta é só JSON."""
    formato = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"] if com_imagens \
        else ["--output-format", "json"]
    comando = ["claude", "-p", *formato, "--tools", "", "--strict-mcp-config", "--no-session-persistence"]
    return comando + (["--model", modelo] if modelo else [])


def comando_codex(modelo: str, imagens: Sequence[Path], saida: Path) -> list[str]:
    """Só leitura, sem gravar a sessão e sem a configuração do usuário (que pode ter servidores MCP ligados)."""
    anexos = [parte for imagem in imagens for parte in ("-i", str(imagem))]
    comando = ["codex", "exec", *anexos, "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
               "--ignore-user-config", "-o", str(saida)]
    return comando + (["-m", modelo] if modelo else []) + ["-"]


def entrada_com_imagens(texto: str, imagens: Sequence[Path]) -> str:
    """A mensagem do `--input-format stream-json`: o texto e as imagens em base64, numa linha."""
    conteudo: list[dict] = [{"type": "text", "text": texto}]
    for imagem in imagens:
        tipo = "image/png" if Path(imagem).suffix.lower() == ".png" else "image/jpeg"
        dados = base64.b64encode(Path(imagem).read_bytes()).decode("ascii")
        conteudo.append({"type": "image", "source": {"type": "base64", "media_type": tipo, "data": dados}})
    return json.dumps({"type": "user", "message": {"role": "user", "content": conteudo}}, ensure_ascii=False) + "\n"


def resposta_do_claude(saida: str) -> str:
    """O texto final, do envelope `json` ou da última linha `result` do `stream-json`."""
    for linha in reversed(saida.strip().splitlines()):
        try:
            evento = json.loads(linha)
        except ValueError:
            continue
        if isinstance(evento, dict) and evento.get("type") == "result":
            if evento.get("is_error"):
                raise ErroAgente(f"o Claude terminou com erro: {str(evento.get('result') or evento.get('subtype'))[:300]}")
            return str(evento.get("result") or "")
    return saida


def executar(comando: list[str], entrada: str, pasta: Path) -> str:
    """Roda o agente com `pasta` (vazia) como diretório de trabalho. O caminho completo importa no Windows, onde o
    programa instalado pelo npm é um .cmd que o Python não acha só pelo nome."""
    programa = achar_programa(comando[0])
    if programa is None:
        raise ErroAgente(nao_achei(comando[0]))
    ambiente = {k: v for k, v in os.environ.items() if k not in SO_DA_CONVERSA}
    try:
        r = subprocess.run([programa, *comando[1:]], input=entrada, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=TEMPO_LIMITE, cwd=pasta, env=ambiente)
    except OSError as erro:
        raise ErroAgente(f"o {comando[0]} não abriu ({programa}): {erro.strerror or erro}") from None
    except subprocess.TimeoutExpired:
        raise ErroAgente(f"o {comando[0]} não respondeu em {TEMPO_LIMITE // 60} min") from None
    if r.returncode != 0:
        # O Claude escreve "Not logged in" no stdout; o Codex, no stderr.
        motivo = " ".join((r.stderr.strip() or r.stdout.strip()).split())[-300:]
        if re.search(r"not logged in|/login|codex login|401 unauthorized", motivo, re.IGNORECASE):
            motivo += f". Entre na sua conta uma vez: abra um terminal e rode {_para_colar(programa)}" + (
                " login" if comando[0] == "codex" else "")
        raise ErroAgente(f"o {comando[0]} terminou com erro: {motivo or f'código {r.returncode}'}")
    return r.stdout


def _para_colar(programa: str) -> str:
    """O comando como a pessoa digita: só o nome quando o terminal o conhece, senão o caminho entre aspas."""
    nome = Path(programa).stem
    if shutil.which(nome):
        return nome
    return f'& "{programa}"' if os.name == "nt" else f'"{programa}"'


# --- perguntar --------------------------------------------------------------------------------------------------


@dataclass
class Motor:
    nome: str
    modelo: str = ""
    executar: Executar = executar

    @property
    def rotulo(self) -> str:
        """Como o motor aparece no campo `origem` dos arquivos."""
        base = {"claude": "Claude Code", "codex": "Codex", "sessao": "agente da sessão"}[self.nome]
        return f"{base} ({self.modelo})" if self.modelo else base

    def perguntar(self, episodio: Path, pergunta: Pergunta, conferir: Conferir) -> dict:
        """A resposta conferida. Levanta Pendente (sessão) ou ErroAgente (o motor não deu uma resposta que sirva)."""
        pasta = caminhos.garantir_escrita(Path(episodio) / PASTA, base_extra=episodio)
        pedido, resposta = pasta / f"{pergunta.chave}.pedido.md", pasta / f"{pergunta.chave}.resposta.json"
        texto = pergunta.texto.strip() + "\n"
        aviso, anterior = _separar(pedido.read_text("utf-8") if pedido.is_file() else "")
        mesma, respondida = anterior == texto, resposta.is_file()
        valem = _que_ainda_valem(pergunta, pedido, resposta, mesma)

        def guardar(dados: dict) -> dict:
            pasta.mkdir(parents=True, exist_ok=True)
            caminhos.gravar_atomico(pedido, texto, newline="\n")
            caminhos.gravar_atomico(resposta, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
            _guardar_itens(pedido, pergunta, {})
            return dados

        problemas: list[str] = []
        if respondida and mesma:
            dados, problemas = _ler_resposta(resposta, lambda d: conferir(_juntar(pergunta, valem, d)))
            if not problemas:
                return guardar(_juntar(pergunta, valem, dados)) if valem else dados
        elif valem and set(valem) == set(pergunta.itens):  # só saíram itens: não falta responder nada
            problemas = conferir({pergunta.campo: valem})
            if not problemas:
                return guardar({pergunta.campo: valem})
            valem = {}
        if respondida or not mesma:  # rodar de novo sem responder não apaga o motivo que já estava no pedido
            aviso = _aviso(problemas, pergunta, valem, f"{pergunta.chave}.recusada.json" if self.nome == "sessao" else "")
        pasta.mkdir(parents=True, exist_ok=True)
        if respondida:  # respondia outra pergunta, ou foi recusada: sai da frente, mas não some
            os.replace(resposta, pasta / f"{pergunta.chave}.recusada.json")
        if self.nome == "sessao":
            caminhos.gravar_atomico(pedido, aviso + texto, newline="\n")
            _guardar_itens(pedido, pergunta, valem)
            _guardar_imagens(pedido, pergunta.imagens, Path(episodio))
            raise Pendente(pergunta.chave, pedido, resposta, _motivo(aviso) or (O_PEDIDO_MUDOU if respondida else ""))
        for _ in range(TENTATIVAS):
            dados = extrair_json(self._rodar(aviso + texto, pergunta.imagens))
            dados = _juntar(pergunta, valem, dados)
            problemas = conferir(dados)
            if not problemas:
                return guardar(dados)
            aviso = _aviso(problemas, pergunta, valem)
        raise ErroAgente(f"o {self.nome} não deu uma resposta que passe na conferência: {'; '.join(problemas[:3])}")

    def _rodar(self, texto: str, imagens: Sequence[Path]) -> str:
        with tempfile.TemporaryDirectory(prefix="clipline-", ignore_cleanup_errors=True) as temporaria:
            pasta = Path(temporaria)
            if self.nome == "claude":
                entrada = entrada_com_imagens(texto, imagens) if imagens else texto
                return resposta_do_claude(self.executar(comando_claude(self.modelo, bool(imagens)), entrada, pasta))
            arquivo = pasta / "resposta.txt"
            saida = self.executar(comando_codex(self.modelo, imagens, arquivo), texto, pasta)
            return arquivo.read_text("utf-8") if arquivo.is_file() else saida


def _lista_de_imagens(pedido: Path) -> Path:
    return pedido.with_name(pedido.name.removesuffix(".pedido.md") + ".imagens.json")


def _guardar_imagens(pedido: Path, imagens: Sequence[Path], episodio: Path) -> None:
    """Quais folhas a pergunta manda olhar, para quem não abre arquivos (o servidor MCP) mandar junto."""
    nomes = [Path(i).resolve().relative_to(episodio.resolve()).as_posix() for i in imagens
             if Path(i).resolve().is_relative_to(episodio.resolve())]
    lista = _lista_de_imagens(pedido)
    if nomes:
        caminhos.gravar_atomico(lista, json.dumps(nomes, ensure_ascii=False) + "\n", newline="\n")
    else:
        lista.unlink(missing_ok=True)


def imagens_do_pedido(pedido: Path) -> list[Path]:
    """As folhas de uma pergunta que espera resposta. Só arquivos de dentro do episódio."""
    episodio = Path(pedido).resolve().parent.parent
    try:
        nomes = json.loads(_lista_de_imagens(Path(pedido)).read_text("utf-8"))
        achadas = [(episodio / nome).resolve() for nome in nomes]
    except (OSError, ValueError, TypeError):
        return []
    return [a for a in achadas if a.is_relative_to(episodio) and a.is_file()]


# --- a mesma pergunta de novo: por que voltou e o que já vale -----------------------------------------------------


COMECO_DO_AVISO, FIM_DO_AVISO = "<!-- por que esta pergunta voltou -->\n", "<!-- a pergunta -->\n\n"
RECUSADA = "A resposta anterior não passou na conferência. Corrija e responda de novo:"
O_PEDIDO_MUDOU = "o pedido mudou depois da resposta, e ela não serve mais"


def _aviso(problemas: list[str], pergunta: Pergunta, valem: Mapping, guardada: str = "") -> str:
    """Vai no começo do pedido: no fim de um texto longo, ninguém lê."""
    partes = []
    if problemas:
        partes.append("\n".join([RECUSADA, *(f"- {' '.join(p.split())}" for p in problemas[:10])]))
        if guardada:
            partes.append(f"Ela ficou guardada em {guardada}: aproveite o que estava certo.")
    if valem:
        partes.append(f"O pedido mudou. Estes itens já têm resposta, que continua valendo: {', '.join(valem)}.\n"
                      f"Responda só estes: {', '.join(i for i in pergunta.itens if i not in valem)}.")
    return COMECO_DO_AVISO + "\n\n".join(partes) + "\n" + FIM_DO_AVISO if partes else ""


def _separar(pedido: str) -> tuple[str, str]:
    """(o aviso, a pergunta) de um pedido gravado."""
    if not pedido.startswith(COMECO_DO_AVISO):
        return "", pedido
    aviso, meio, pergunta = pedido.partition(FIM_DO_AVISO)
    return aviso + meio, pergunta


def _motivo(aviso: str) -> str:
    """O mesmo aviso em uma frase, para o terminal e o painel."""
    linhas = aviso.splitlines()
    if RECUSADA in linhas:
        problemas = [linha[2:] for linha in linhas if linha.startswith("- ")]
        return f"a resposta não passou na conferência: {problemas[0]}" + (f" (e mais {len(problemas) - 1})" if problemas[1:] else "")
    so = next((linha for linha in linhas if linha.startswith("Responda só estes: ")), "")
    return f"o pedido mudou; o que já foi respondido vale, falta só {so.split(': ', 1)[1].rstrip('.')}" if so else ""


def _marca(texto: str) -> str:
    return hashlib.sha256(" ".join(texto.split()).encode("utf-8")).hexdigest()[:16]


def _marcas(pergunta: Pergunta) -> dict:
    """O que cada item mostra e, à parte, o resto do pedido: com outra regra, nenhuma resposta antiga serve."""
    resto = pergunta.texto
    for item in pergunta.itens.values():
        resto = resto.replace(item, " ")
    return {"resto": _marca(resto), "itens": {i: _marca(t) for i, t in pergunta.itens.items()}}


def _lista_de_itens(pedido: Path) -> Path:
    return pedido.with_name(pedido.name.removesuffix(".pedido.md") + ".itens.json")


def _guardar_itens(pedido: Path, pergunta: Pergunta, valem: Mapping) -> None:
    if pergunta.itens:
        dados = {**_marcas(pergunta), "valem": dict(valem)}
        caminhos.gravar_atomico(_lista_de_itens(pedido), json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")


def _que_ainda_valem(pergunta: Pergunta, pedido: Path, resposta: Path, mesma: bool) -> dict:
    """{item: resposta} do que já foi respondido e não mudou desde então."""
    if not pergunta.itens:
        return {}
    try:
        antes = json.loads(_lista_de_itens(pedido).read_text("utf-8"))
        respondidos = dict(antes["valem"])
        if not mesma and resposta.is_file():
            respondidos |= _ler_resposta(resposta, lambda _: [])[0].get(pergunta.campo) or {}
        agora = _marcas(pergunta)
        if antes["resto"] != agora["resto"]:
            return {}
        return {i: respondidos[i] for i, marca in agora["itens"].items() if i in respondidos and antes["itens"].get(i) == marca}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _juntar(pergunta: Pergunta, valem: Mapping, dados: dict) -> dict:
    novas = dados.get(pergunta.campo) if valem else None
    return {**dados, pergunta.campo: {**valem, **novas}} if isinstance(novas, dict) else dados


def _ler_resposta(arquivo: Path, conferir: Conferir) -> tuple[dict, list[str]]:
    try:
        dados = json.loads(re.sub(r"^\ufeff", "", arquivo.read_text("utf-8")))
    except (OSError, ValueError) as erro:
        return {}, [f"{arquivo.name} não é um JSON válido em UTF-8: {erro}"]
    if not isinstance(dados, dict):
        return {}, [f"{arquivo.name} precisa ser um objeto JSON"]
    return dados, conferir(dados)
