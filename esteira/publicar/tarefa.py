"""O que cada tarefa agendada instala em cada sistema. Só monta textos e listas: nada roda aqui.

Dois trabalhos usam isto: publicar os cortes agendados (`PUBLICAR`) e procurar episódio novo (`VIGIAR`).

Windows: tarefas no Agendador (de tempos em tempos e, para publicar, ao entrar). Linux: um timer de usuário do systemd
ou, sem ele, duas linhas no crontab. macOS: um LaunchAgent. Os nomes vêm do nome do canal (`clipline.toml`).
"""
import plistlib
import re
import shlex
import unicodedata
from dataclasses import dataclass
from pathlib import Path

CANAL_PADRAO = "Meu canal"
MINUTOS = 15


@dataclass(frozen=True)
class Trabalho:
    nome: str  # entra no nome da tarefa: "Meu Canal - publicar", "meu-canal-publicar"
    comando: tuple[str, ...]  # os argumentos do clipline
    descricao: str
    minutos: int
    ao_entrar: bool = True  # Windows: mais uma tarefa, ao entrar na conta (criar uma dessas pode pedir administrador)
    sem_janela: bool = False  # Windows: um trabalho de horas não pode deixar uma janela preta aberta na tela
    ambiente: tuple[tuple[str, str], ...] = ()  # Linux e macOS: o agendador de lá não conhece o PATH do terminal


PUBLICAR = Trabalho("publicar", ("publicar", "rodar"), "publicar os cortes agendados", MINUTOS)
VIGIAR = Trabalho("vigiar", ("vigiar",), "procurar episódio novo e fazer os cortes", 60, ao_entrar=False, sem_janela=True)


def nomes(canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> tuple[str, ...]:
    """Nomes das tarefas no Agendador do Windows. A barra invertida criaria uma pasta: sai."""
    base = re.sub(r'[\\/:*?"<>|]', "-", canal).strip() or "clipline"
    nome = f"{base} - {trabalho.nome}"
    return (nome, f"{nome} ao entrar") if trabalho.ao_entrar else (nome,)


NOMES = nomes()


def apelido(canal: str = CANAL_PADRAO) -> str:
    """O canal em minúsculas, sem acento e com hífens ("meu-canal"): nome de arquivo e de unidade."""
    sem_acento = unicodedata.normalize("NFKD", canal).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-") or "clipline"


# --- Windows ----------------------------------------------------------------------------------------------


def linha_windows(python: Path, automacao: Path, trabalho: Trabalho = PUBLICAR) -> str:
    """Sem `>> logs\\publicar.log`: o próprio comando grava o log, com rotação."""
    comando = " ".join(trabalho.comando)
    if trabalho.sem_janela:  # o pythonw não abre console, e o script põe a pasta certa
        pythonw, script = Path(python).with_name("pythonw.exe"), Path(automacao) / "scripts" / "sem_janela.pyw"
        return f'"{pythonw}" "{script}" {comando}'
    return f'cmd /c cd /d "{automacao}" && "{python}" -m esteira {comando}'


def comandos_schtasks(python: Path, automacao: Path, canal: str = CANAL_PADRAO,
                      trabalho: Trabalho = PUBLICAR) -> list[list[str]]:
    linha = linha_windows(python, automacao, trabalho)
    a_cada, *ao_entrar = nomes(canal, trabalho)
    return [
        ["schtasks", "/Create", "/F", "/TN", a_cada, "/SC", "MINUTE", "/MO", str(trabalho.minutos), "/TR", linha],
        *(["schtasks", "/Create", "/F", "/TN", nome, "/SC", "ONLOGON", "/TR", linha] for nome in ao_entrar),
    ]


def comandos_remover_schtasks(canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> list[list[str]]:
    return [["schtasks", "/Delete", "/F", "/TN", nome] for nome in nomes(canal, trabalho)]


def comandos_consultar_schtasks(canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> list[list[str]]:
    return [["schtasks", "/Query", "/TN", nome, "/V", "/FO", "LIST"] for nome in nomes(canal, trabalho)]


def redireciona_log(descricao_da_tarefa: str) -> bool:
    """A tarefa instalada antes da rotação manda a saída para o log pelo cmd (`>> logs\\publicar.log`)."""
    return "publicar.log" in descricao_da_tarefa


# --- Linux: systemd do usuário ----------------------------------------------------------------------------


def unidade_systemd(canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> str:
    return f"{apelido(canal)}-{trabalho.nome}"


def _sem_especificador(texto: str) -> str:
    """No systemd, % abre um especificador (%h, %u...): um % de verdade é %%."""
    return texto.replace("%", "%%")


def _argumento_systemd(texto: str) -> str:
    escapado = texto.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + _sem_especificador(escapado) + '"'


def arquivos_systemd(python: Path, automacao: Path, canal: str = CANAL_PADRAO,
                     trabalho: Trabalho = PUBLICAR) -> dict[str, str]:
    """{nome do arquivo: conteúdo} do serviço e do timer, para ~/.config/systemd/user/."""
    nome = unidade_systemd(canal, trabalho)
    descricao = _sem_especificador(f"{canal}: {trabalho.descricao}")
    ambiente = "".join(f"Environment={_argumento_systemd(f'{chave}={valor}')}\n" for chave, valor in trabalho.ambiente)
    servico = (
        "[Unit]\n"
        f"Description={descricao}\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"WorkingDirectory={_sem_especificador(str(automacao))}\n"
        f"{ambiente}"
        f"ExecStart={_argumento_systemd(str(python))} -m esteira {' '.join(trabalho.comando)}\n"
    )
    # OnActiveSec conta da ativação do timer (ao entrar, ou logo depois de instalar); OnUnitActiveSec repete a
    # cada tantos minutos contados da última rodada. Um OnStartupSec sozinho nunca dispararia num timer ligado no meio
    # da sessão, porque o instante dele já passou.
    timer = (
        "[Unit]\n"
        f"Description={descricao} (a cada {trabalho.minutos} min e ao entrar)\n"
        "\n"
        "[Timer]\n"
        "OnActiveSec=1min\n"
        f"OnUnitActiveSec={trabalho.minutos}min\n"
        f"Unit={nome}.service\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )
    return {f"{nome}.service": servico, f"{nome}.timer": timer}


# --- Linux: cron (reserva) --------------------------------------------------------------------------------


def marca_cron(canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> str:
    return f"# clipline: {unidade_systemd(canal, trabalho)}"


def linhas_cron(python: Path, automacao: Path, canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> list[str]:
    """De tempos em tempos e no boot (o cron não sabe quando o usuário entra). No crontab, % vira quebra de linha."""
    ambiente = "".join(f"{chave}={shlex.quote(valor)} " for chave, valor in trabalho.ambiente)
    comando = (f"cd {shlex.quote(str(automacao))} && {ambiente}{shlex.quote(str(python))} -m esteira "
               f"{' '.join(trabalho.comando)} >/dev/null")
    comando = comando.replace("%", "\\%")
    marca = marca_cron(canal, trabalho)
    # */60 não existe no cron: de hora em hora é um minuto fixo
    quando = f"*/{trabalho.minutos} * * * *" if trabalho.minutos < 60 else "17 * * * *"
    return [f"{quando} {comando} {marca}", f"@reboot {comando} {marca}"]


def crontab_sem(atual: str, canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> str:
    """O crontab sem as linhas desta tarefa; o resto fica como estava."""
    marca = marca_cron(canal, trabalho)
    linhas = [linha for linha in atual.splitlines() if not linha.rstrip().endswith(marca)]
    return "".join(linha + "\n" for linha in linhas)


def crontab_com(atual: str, python: Path, automacao: Path, canal: str = CANAL_PADRAO,
                trabalho: Trabalho = PUBLICAR) -> str:
    """O crontab com as linhas desta tarefa no fim (trocando as de uma instalação anterior)."""
    novas = "".join(linha + "\n" for linha in linhas_cron(python, automacao, canal, trabalho))
    return crontab_sem(atual, canal, trabalho) + novas


# --- macOS: launchd ---------------------------------------------------------------------------------------


def rotulo_launchd(canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> str:
    return f"clipline.{apelido(canal)}.{trabalho.nome}"


def plist_launchd(python: Path, automacao: Path, canal: str = CANAL_PADRAO, trabalho: Trabalho = PUBLICAR) -> str:
    """LaunchAgent: roda ao carregar (ao entrar na sessão) e de tempos em tempos."""
    dados = {
        "Label": rotulo_launchd(canal, trabalho),
        "ProgramArguments": [str(python), "-m", "esteira", *trabalho.comando],
        "WorkingDirectory": str(automacao),
        "StartInterval": trabalho.minutos * 60,
        "RunAtLoad": True,
        "ProcessType": "Background",
    }
    if trabalho.ambiente:
        dados["EnvironmentVariables"] = dict(trabalho.ambiente)
    return plistlib.dumps(dados, sort_keys=False).decode("utf-8")
