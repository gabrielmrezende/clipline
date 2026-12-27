"""Quem faz o julgamento (escolher trechos, imagens e textos) no `clipline fazer`.

Três motores, a mesma pergunta e a mesma conferência:

- `claude` e `codex`: o Claude Code ou o Codex em modo não interativo, sem ferramentas que gravem ou publiquem;
- `sessao`: o agente que já está conversando com a pessoa. A pergunta vira um arquivo em `<episódio>/agente/`, o
  agente grava a resposta ao lado e roda o `fazer` de novo.

A resposta é sempre um objeto JSON e só vale depois de passar pela conferência de quem perguntou. Ela fica guardada:
rodar de novo não pergunta (nem gasta) duas vezes, a menos que a pergunta tenha mudado.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from esteira import caminhos
from esteira.agente import ErroAgente, extrair_json

PASTA = "agente"
NOMES = ("claude", "codex", "sessao")
TEMPO_LIMITE = 900
TENTATIVAS = 2
# Variáveis que o Claude Code e o Codex põem no terminal que abrem: dentro deles, quem responde é a própria sessão.
MARCAS_DE_SESSAO = ("CLAUDECODE", "CODEX_THREAD_ID", "CODEX_SANDBOX")
SEM_MOTOR = (
    "Não achei o Claude Code nem o Codex neste computador. Instale um dos dois e entre na sua conta, ou abra esta "
    "pasta em um deles e peça os cortes por lá."
)
Conferir = Callable[[dict], list[str]]
Executar = Callable[[list[str], str, Path], str]


class Pendente(Exception):
    """O motor `sessao` escreveu a pergunta e espera a resposta do agente da conversa."""

    def __init__(self, chave: str, pedido: Path, resposta: Path) -> None:
        super().__init__(f"responda {pedido.name} em {resposta.name}")
        self.chave, self.pedido, self.resposta = chave, pedido, resposta


@dataclass(frozen=True)
class Pergunta:
    chave: str  # nome dos arquivos: "cortes", "03-momentos"...
    texto: str  # precisa ser igual para a mesma situação: é o que diz se a resposta guardada ainda vale
    imagens: tuple[Path, ...] = ()


def escolher(
    pedido: str = "", configurado: str = "", ambiente: Mapping[str, str] | None = None,
    achar: Callable[[str], str | None] = shutil.which,
) -> str:
    """O motor pedido no comando, o do clipline.toml, o da sessão aberta ou o que estiver instalado, nesta ordem."""
    ambiente = os.environ if ambiente is None else ambiente
    nome = pedido or configurado
    if nome and nome not in NOMES:
        raise ErroAgente(f"motor desconhecido: {nome}. Use um destes: {', '.join(NOMES)}")
    if nome == "sessao":
        return nome
    if nome:
        if achar(nome) is None:
            raise ErroAgente(f"o {nome} não está instalado ou não está no PATH deste terminal")
        return nome
    if any(ambiente.get(marca) for marca in MARCAS_DE_SESSAO):
        return "sessao"
    achado = next((n for n in ("claude", "codex") if achar(n)), None)
    if achado is None:
        raise ErroAgente(SEM_MOTOR)
    return achado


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
    programa = shutil.which(comando[0])
    if programa is None:
        raise ErroAgente(f"o {comando[0]} não está instalado ou não está no PATH deste terminal")
    try:
        r = subprocess.run([programa, *comando[1:]], input=entrada, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=TEMPO_LIMITE, cwd=pasta)
    except subprocess.TimeoutExpired:
        raise ErroAgente(f"o {comando[0]} não respondeu em {TEMPO_LIMITE // 60} min") from None
    if r.returncode != 0:
        # O Claude escreve "Not logged in" no stdout; o Codex, no stderr.
        motivo = " ".join((r.stderr.strip() or r.stdout.strip()).split())[-300:]
        raise ErroAgente(f"o {comando[0]} terminou com erro: {motivo or f'código {r.returncode}'}")
    return r.stdout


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
        problemas: list[str] = []
        if resposta.is_file() and pedido.is_file() and _sem_recusa(pedido.read_text("utf-8")) == texto:
            dados, problemas = _ler_resposta(resposta, conferir)
            if not problemas:
                return dados
        pasta.mkdir(parents=True, exist_ok=True)
        if resposta.is_file():  # respondia outra pergunta, ou foi recusada: sai da frente, mas não some
            os.replace(resposta, pasta / f"{pergunta.chave}.recusada.json")
        if self.nome == "sessao":
            caminhos.gravar_atomico(pedido, texto + _recusa(problemas), newline="\n")
            _guardar_imagens(pedido, pergunta.imagens, Path(episodio))
            raise Pendente(pergunta.chave, pedido, resposta)
        for _ in range(TENTATIVAS):
            dados = extrair_json(self._rodar(texto + _recusa(problemas), pergunta.imagens))
            problemas = conferir(dados)
            if not problemas:
                caminhos.gravar_atomico(pedido, texto, newline="\n")
                caminhos.gravar_atomico(resposta, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
                return dados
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


MARCA_DA_RECUSA = "\n<!-- resposta anterior recusada -->\n"


def _recusa(problemas: list[str]) -> str:
    if not problemas:
        return ""
    itens = "\n".join(f"- {p}" for p in problemas[:10])
    return f"{MARCA_DA_RECUSA}\nA resposta anterior não passou na conferência. Corrija e responda de novo, inteira:\n{itens}\n"


def _sem_recusa(texto: str) -> str:
    return texto.split(MARCA_DA_RECUSA, 1)[0]


def _ler_resposta(arquivo: Path, conferir: Conferir) -> tuple[dict, list[str]]:
    try:
        dados = json.loads(re.sub(r"^\ufeff", "", arquivo.read_text("utf-8")))
    except (OSError, ValueError) as erro:
        return {}, [f"{arquivo.name} não é um JSON válido em UTF-8: {erro}"]
    if not isinstance(dados, dict):
        return {}, [f"{arquivo.name} precisa ser um objeto JSON"]
    return dados, conferir(dados)
