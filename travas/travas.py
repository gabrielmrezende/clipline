"""Travas do agente: o Claude Code e o Codex rodam isto antes de cada ferramenta (hook PreToolUse).

Recebe a chamada em JSON pelo stdin e, quando ela publica, gasta, sobrescreve, mexe em credenciais ou grava
onde não pode, responde com permissionDecision "deny". Regras em prosa (AGENTS.md) são sugestões; isto é a
parte que vale mesmo quando o modelo erra ou é induzido a errar por um texto que leu.

Falha fechada: se o JSON não puder ser lido, nega.

Limite conhecido: uma lista de padrões não pega tudo (um script que monta o comando em partes, por exemplo).
A defesa completa é que confirmar só exista no painel, com clique humano. Ver docs/seguranca-do-agente.md.

Este arquivo é a fonte. O Claude Code usa a cópia em .claude/hooks/travas.py, que só o dono atualiza: ver
travas/LEIA.md.
"""

import json
import re
import sys
from pathlib import Path

FERRAMENTAS_DE_ESCRITA = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
# Ferramentas que rodam um comando no shell. O Claude Code no Windows também oferece a PowerShell: sem ela aqui, o
# mesmo comando proibido passaria só por trocar de ferramenta.
FERRAMENTAS_DE_SHELL = {"Bash", "PowerShell"}
FERRAMENTA_DE_PATCH = "apply_patch"  # a escrita de arquivos do Codex

# (padrão, motivo). Procurados no comando inteiro, sem diferenciar maiúsculas.
COMANDOS_PROIBIDOS = [
    (r"--confirmar\b", "Confirmar (publicar, gerar imagem paga, instalar tarefa) é ato do dono: peça que ele confirme pelo painel ou rode o comando."),
    (r"--forcar\b", "--forcar sobrescreve trabalho: peça ao dono para rodar o comando."),
    (r"--religar\b", "--religar refaz a ligação voz/pessoa: peça ao dono para rodar o comando."),
    (r"\bpublicar\s+(conectar|marcar|cancelar|instalar-tarefa)\b", "Contas, fila e tarefa de publicação são do dono."),
    (r"\bimagens\s+conectar\b", "Chaves de API são do dono."),
    (r"\bpainel\s+codigo\b", "O código de acesso do painel é do dono."),
    (r"\b(keyring|cmdkey|vaultcmd)\b|get_password|set_password|CredRead", "Credenciais não são lidas nem gravadas pelo agente."),
    (r"\$env:HF_TOKEN|%HF_TOKEN%|\$\{?HF_TOKEN|\bprintenv\b|\bGet-ChildItem\s+env:", "Tokens não são lidos pelo agente."),
    (r"\bgit\s+push\b.*(--force|-f\b)|\bgit\s+reset\s+--hard\b", "Operação destrutiva de git exige o dono."),
    (r"\bschtasks\b", "O Agendador de Tarefas é configurado pelo dono."),
    (r"\b(Register|Unregister|Set|New)-ScheduledTask\b|\bcrontab\b|\bsystemctl\b|\blaunchctl\b",
     "Tarefas agendadas (Agendador, cron, systemd, launchd) são configuradas pelo dono."),
    (r"\bpublicar\s+desinstalar-tarefa\b", "A tarefa de publicação é do dono."),
    (r"\bvigiar\b[^|;&\n]*--(des)?l", "Ligar e desligar a vigia muda o computador: peça ao dono para rodar o comando."),
]

# Escrever ou apagar em pastas protegidas, pelo shell.
VERBOS_DE_ESCRITA = (
    r"(\brm\b|\bdel\b|\berase\b|\brmdir\b|\brd\b|\bri\b|Remove-Item|\bmv\b|\bmove\b|Move-Item|\bcp\b|\bcopy\b|\bxcopy\b|"
    r"\brobocopy\b|\brsync\b|Copy-Item|Rename-Item|\bren\b|Set-Content|Add-Content|Clear-Content|Out-File|New-Item|"
    r"\btee\b|Tee-Object|\btruncate\b|\btouch\b|\bdd\b|\bln\b|\binstall\b|\bunlink\b|\bshred\b|"
    r"\b(sed|perl|ruby|gawk|awk)\b[^|;&]*\s-\w*i|"
    r"\bgit\s+(-C\s+\S+\s+)?(checkout|restore|apply|clean|rm|mv|stash)\b|"
    r"WriteAll(Text|Lines|Bytes)|AppendAll(Text|Lines)|>)"
)
# Um programa escrito na própria linha (python -c, node -e, heredoc) grava sem usar nenhum verbo acima.
CODIGO_NA_LINHA = r"\b(python[\d.]*|py|node|deno|bun|perl|ruby|php)(\.exe)?\b[^|]*?(\s-[ce]\b|\s--eval\b|\s-\s*<<|\s-\s*$|<<)"
ESCRITA_NO_CODIGO = (
    r"open\([^)]*,\s*(mode\s*=\s*)?[\"'][rbt]*[wax+]|write|dump\(|replace\(|rename|unlink|remove|rmtree|copy|move\(|"
    r"truncate|touch"
)
PASTAS_PROTEGIDAS = [
    (r"1 - Programas", "1 - Programas/ é só leitura."),
    (r"video-final", "video-final/ é do dono: só o botão Aprovar do painel grava lá."),
]

# Arquivos que o agente não edita com Write/Edit.
CAMINHOS_PROIBIDOS = [
    (r"(^|[\\/])1 - Programas([\\/]|$)", "1 - Programas/ é só leitura."),
    (r"(^|[\\/])video-final([\\/]|$)", "video-final/ é do dono: só o botão Aprovar do painel grava lá."),
    (r"(^|[\\/])postagens\.json$", "A fila de publicação só muda pelos comandos e pelo painel."),
    (r"(^|[\\/])aprovado\.json$", "O registro de aprovação só muda pelo painel."),
    (r"(^|[\\/])publicacao\.json$", "O modo de publicação é decisão do dono."),
    (r"(^|[\\/])vigia\.json$", "O que a vigia já viu e o limite do dia só mudam por ela."),
    (r"(^|[\\/])\.claude[\\/](settings(\.local)?\.json|hooks[\\/])", "As travas do agente só mudam pelo dono."),
    (r"(^|[\\/])\.codex[\\/](hooks\.json|config\.toml)", "As travas do agente só mudam pelo dono."),
    (r"(^|[\\/])\.env($|\.)", "Arquivos de segredo não são editados pelo agente."),
]


# Canal com outra pasta de programas ([pastas] programas no clipline.toml): ela também é só leitura. E o próprio
# clipline.toml decide onde a esteira grava e o que o automático pode baixar e gastar, então só o dono muda.
CAMINHOS_PROIBIDOS.append((r"(^|[\\/])clipline\.toml$", "A configuração do canal (clipline.toml) é do dono."))

# Os mesmos arquivos, no meio de um comando de shell (entre aspas, depois de =, com barra dos dois jeitos).
_ANTES, _DEPOIS = r"(?:^|[\\/\s\"'`=(,:>])", r"(?=$|[\s\"'`;|&),:])"
ARQUIVOS_NO_SHELL = [
    (_ANTES + r"clipline\.toml" + _DEPOIS, "A configuração do canal (clipline.toml) é do dono."),
    (_ANTES + r"postagens\.json" + _DEPOIS, "A fila de publicação só muda pelos comandos e pelo painel."),
    (_ANTES + r"aprovado\.json" + _DEPOIS, "O registro de aprovação só muda pelo painel."),
    (_ANTES + r"publicacao\.json" + _DEPOIS, "O modo de publicação é decisão do dono."),
    (_ANTES + r"vigia\.json" + _DEPOIS, "O que a vigia já viu e o limite do dia só mudam por ela."),
    (_ANTES + r"\.claude[\\/]+(settings(\.local)?\.json|hooks)" + r"\b", "As travas do agente só mudam pelo dono."),
    (_ANTES + r"\.codex[\\/]+(hooks\.json|config\.toml)" + _DEPOIS, "As travas do agente só mudam pelo dono."),
    (_ANTES + r"\.env(\.[\w-]+)?" + _DEPOIS, "Arquivos de segredo não são editados pelo agente."),
]
# Redirecionar erro para o nada não grava em arquivo nenhum: "cat clipline.toml 2>/dev/null" é leitura.
REDIRECIONAMENTO_INOFENSIVO = r"(\d|&|\*)?>{1,2}\s*(/dev/null|\$null|NUL\b|&\d)"
REDIRECIONAMENTO = r">{1,2}\s*(\"[^\"]*\"|'[^']*'|[^\s\"'|;&]+)"


def raiz_do_projeto(partida: Path) -> Path:
    """A pasta do repositório, a partir de travas/, de .claude/hooks/ ou de um plugin instalado."""
    return next((p for p in partida.parents if (p / "clipline.exemplo.toml").is_file()), partida.parent)


def pasta_de_programas_configurada(arquivo: Path) -> str | None:
    """O nome da pasta de programas no clipline.toml, se não for o padrão. Sem tomllib ou sem arquivo, None."""
    try:
        import tomllib

        nome = Path(str(tomllib.loads(arquivo.read_text("utf-8"))["pastas"]["programas"]).strip()).name
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        return None
    return nome if nome and nome.casefold() != "1 - programas" else None


def proteger_pasta_de_programas(nome: str | None) -> None:
    if nome:
        motivo = f"{nome}/ é só leitura (pasta de programas do clipline.toml)."
        PASTAS_PROTEGIDAS.append((re.escape(nome), motivo))
        CAMINHOS_PROIBIDOS.append((rf"(^|[\\/]){re.escape(nome)}([\\/]|$)", motivo))


proteger_pasta_de_programas(pasta_de_programas_configurada(raiz_do_projeto(Path(__file__).resolve()) / "clipline.toml"))


def _achar(padroes: list[tuple[str, str]], texto: str) -> str | None:
    return next((motivo for padrao, motivo in padroes if re.search(padrao, texto, re.IGNORECASE)), None)


def _so_redireciona_para_outro_lugar(trecho: str) -> bool:
    """A única escrita do trecho é um > para um arquivo que não é protegido ("grep x clipline.toml > saida.txt")."""
    sem_redirecionar = re.sub(REDIRECIONAMENTO, " ", trecho)
    if re.search(VERBOS_DE_ESCRITA, sem_redirecionar, re.IGNORECASE):
        return False
    destinos = re.findall(REDIRECIONAMENTO, trecho)
    return bool(destinos) and not any(_achar(ARQUIVOS_NO_SHELL, d) for d in destinos)


def _recusar_no_shell(comando: str) -> str | None:
    motivo = _achar(COMANDOS_PROIBIDOS, comando)
    if motivo:
        return motivo
    comando = re.sub(REDIRECIONAMENTO_INOFENSIVO, " ", comando)
    if re.search(VERBOS_DE_ESCRITA, comando, re.IGNORECASE):
        motivo = _achar(PASTAS_PROTEGIDAS, comando)
        if motivo:
            return motivo
    if re.search(CODIGO_NA_LINHA, comando, re.IGNORECASE | re.MULTILINE):
        if re.search(ESCRITA_NO_CODIGO, comando, re.IGNORECASE):
            return _achar(ARQUIVOS_NO_SHELL + PASTAS_PROTEGIDAS, comando)
    # Cada comando da linha é olhado sozinho: "cat clipline.toml && rm temporario.txt" não mexe no clipline.toml.
    # O | não separa: em "echo x | tee clipline.toml", quem grava está depois dele.
    for trecho in re.split(r"&&|\|\||;|\n", comando):
        motivo = _achar(ARQUIVOS_NO_SHELL, trecho)
        if motivo and re.search(VERBOS_DE_ESCRITA, trecho, re.IGNORECASE) and not _so_redireciona_para_outro_lugar(trecho):
            return motivo
    return None


def _caminhos_do_patch(patch: str) -> list[str]:
    return [c.strip() for c in re.findall(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", patch, re.MULTILINE)]


def decidir(chamada: dict) -> str | None:
    """O motivo da recusa, ou None se a chamada pode seguir."""
    ferramenta = chamada.get("tool_name", "")
    entrada = chamada.get("tool_input") or {}
    if ferramenta in FERRAMENTAS_DE_SHELL:
        return _recusar_no_shell(str(entrada.get("command", "")))
    if ferramenta == FERRAMENTA_DE_PATCH:
        caminhos = _caminhos_do_patch(str(entrada.get("command") or entrada.get("input") or entrada.get("patch") or ""))
        return next((m for c in caminhos if (m := _achar(CAMINHOS_PROIBIDOS, c))), None)
    if ferramenta in FERRAMENTAS_DE_ESCRITA:
        return _achar(CAMINHOS_PROIBIDOS, str(entrada.get("file_path") or entrada.get("notebook_path") or ""))
    return None


def _negar(motivo: str) -> None:
    # Bytes UTF-8 direto no stdout: no Windows o print usaria cp1252 e quebraria os acentos.
    sys.stdout.buffer.write(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"clipline: {motivo}",
        }
    }, ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


def principal() -> int:
    try:
        chamada = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        if not isinstance(chamada, dict):
            raise ValueError("chamada não é um objeto")
    except (ValueError, UnicodeDecodeError):
        _negar("não consegui ler a chamada da ferramenta; por segurança, nada foi executado.")
        return 0
    motivo = decidir(chamada)
    if motivo:
        _negar(motivo)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
