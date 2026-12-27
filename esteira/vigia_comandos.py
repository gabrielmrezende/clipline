"""O subcomando `clipline vigiar`: uma rodada agora, ou ligar e desligar a tarefa que roda sozinha de hora em hora."""

import dataclasses
import os
import sys
from pathlib import Path

from esteira import caminhos, config, vigia
from esteira.publicar import agendador, registro
from esteira.publicar.agendador import ErroTarefa
from esteira.publicar.fila import Ocupado
from esteira.publicar.tarefa import VIGIAR, Trabalho

LOG = caminhos.AUTOMACAO / "logs" / "vigiar.log"
# Trocados nos testes: quem roda os comandos do agendador e onde ficam os arquivos do usuário.
EXECUTAR = agendador.executar_no_sistema
CASA: Path | None = None
DEPENDENCIAS = vigia.Dependencias
SEM_YTDLP = "Falta o yt-dlp, que lê a lista do canal. Instale: {python} -m pip install -e \".[entrada]\""


def _casa() -> Path:
    return Path(CASA) if CASA is not None else Path.home()


def comando(argumentos: str) -> str:
    """O comando pronto para colar na pasta do clipline: o Python do .venv, sem precisar ativar nada."""
    python = Path(sys.executable)
    if python.is_relative_to(caminhos.AUTOMACAO):
        python = python.relative_to(caminhos.AUTOMACAO)
    texto = str(python)
    return f'{texto if " " not in texto else chr(34) + texto + chr(34)} -m esteira {argumentos}'


def onde_esta() -> str | None:
    """Em que agendador a vigia está ligada, ou None. Pergunta ao sistema: vale mais que o que o clipline lembra."""
    return agendador.onde_esta(agendador.sistema_atual(), config.atual().canal, _casa(), EXECUTAR, VIGIAR)


def _trabalho(sistema: str) -> Trabalho:
    """O agendador do Linux e o do macOS não leem o PATH do terminal: sem ele, o ffmpeg e o agente somem."""
    if sistema == "windows":
        return VIGIAR
    levar = [(nome, os.environ[nome]) for nome in ("PATH", caminhos.VARIAVEL_RAIZ) if os.environ.get(nome, "").strip()]
    return dataclasses.replace(VIGIAR, ambiente=tuple(levar))


def _explicacao() -> list[str]:
    ajustes = config.atual()
    canais = "\n".join(f"    {c}" for c in ajustes.auto_canais)
    motor = vigia.escolher_motor().nome
    quem = ("  Não achei o Claude Code nem o Codex: a vigia vai baixar e transcrever, e deixar a escolha para você."
            if motor == "sessao" else f"  Quem escolhe os trechos é o {motor}, com a sua conta: cada episódio gasta do limite dela.")
    dias = "1 episódio" if ajustes.vigia_por_dia == 1 else f"{ajustes.vigia_por_dia} episódios"
    return ["Com a vigia ligada, de hora em hora este computador olha estes canais:", canais,
            f"  Só entra vídeo publicado depois de ligar, com {ajustes.vigia_minimo_minutos} minutos ou mais. Até {dias} por dia.",
            quem, "  Nada é publicado: os cortes esperam você no painel.", ""]


def ligar(confirmado: bool) -> int:
    if not config.atual().auto_canais:
        print(f"Erro: {vigia.SEM_CANAL}", file=sys.stderr)
        return 1
    if not vigia.novidades.versao_do_ytdlp():
        print(f"Erro: {SEM_YTDLP.format(python=comando('').removesuffix(' -m esteira '))}", file=sys.stderr)
        return 1
    sistema = agendador.sistema_atual()
    plano = agendador.plano_instalar(sistema, Path(sys.executable), caminhos.AUTOMACAO, config.atual().canal, _casa(),
                                     EXECUTAR, trabalho=_trabalho(sistema))
    if not confirmado:
        print("\n".join(_explicacao()))
        print(f"Vou criar a tarefa {plano.onde}:")
        print("\n".join(agendador.descrever(plano)))
        print(f"\nNada foi criado. Para ligar: {comando('vigiar --ligar --confirmar')}")
        return 0
    if sistema == "windows" and os.environ.get(caminhos.VARIAVEL_RAIZ, "").strip():
        print(f"Aviso: a tarefa do Windows não vê a {caminhos.VARIAVEL_RAIZ} deste terminal. Se ela não estiver nas variáveis "
              "do seu usuário, ponha a pasta em [pastas] raiz, no clipline.toml.")
    if onde_esta() is None:
        vigia.esquecer()  # quem ligou de novo só para atualizar a tarefa não perde a fila
    vigia.rodar(DEPENDENCIAS(), print, so_olhar=True)  # antes da tarefa: marca de quando vale e o que já estava no canal
    for aviso in agendador.aplicar(plano, EXECUTAR):
        print(aviso)
    print(f"Vigia ligada {plano.onde}. Para desligar: {comando('vigiar --desligar --confirmar')}")
    return 0


def desligar(confirmado: bool) -> int:
    plano = agendador.plano_desinstalar(agendador.sistema_atual(), config.atual().canal, _casa(), EXECUTAR, trabalho=VIGIAR)
    if not confirmado:
        print(f"Vou tirar a tarefa {plano.onde}:")
        print("\n".join(agendador.descrever(plano)))
        print(f"\nNada foi mudado. Para desligar: {comando('vigiar --desligar --confirmar')}")
        return 0
    for aviso in agendador.aplicar(plano, EXECUTAR):
        print(aviso)
    try:
        vigia.esquecer()
    except Ocupado:
        print("Vigia desligada. O episódio que ela está fazendo agora vai até o fim. Rode este comando de novo depois, para "
              "ela esquecer a fila.")
        return 0
    print("Vigia desligada. Os cortes que ela fez continuam no painel.")
    return 0


def vigiar(args) -> int:
    try:
        if args.ligar or args.desligar:
            return (ligar if args.ligar else desligar)(args.confirmar)
    except (ErroTarefa, Ocupado, OSError, caminhos.EscritaProibida) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    return _uma_rodada()


def _uma_rodada() -> int:
    with registro.registro(LOG) as (log, _):
        def dizer(texto: str) -> None:
            log.info(" ".join(texto.split()))
            print(texto, flush=True)

        try:
            deps = DEPENDENCIAS()
            deps.passos = lambda texto: print(f"  {texto}", flush=True)
            estado = vigia.rodar(deps, dizer)
        except Ocupado as erro:
            print(f"{str(erro)[0].upper()}{str(erro)[1:]}.")
            return 0
        except (OSError, caminhos.EscritaProibida) as erro:  # disco cheio, pasta sem permissão: a tarefa não tem terminal, o motivo fica no log
            dizer(f"A vigia não conseguiu gravar o que fez: {erro}")
            return 1
        dizer(estado.mensagem)
    return 0


def registrar(comandos) -> None:
    c = comandos.add_parser("vigiar", allow_abbrev=False,  # "--lig" passaria pelas travas do agente
                            help="acha o episódio novo dos canais liberados e faz os cortes; --ligar deixa de hora em hora")
    qual = c.add_mutually_exclusive_group()
    qual.add_argument("--ligar", action="store_true", help="só o dono: cria a tarefa que vigia sozinha (mostra antes)")
    qual.add_argument("--desligar", action="store_true", help="só o dono: tira a tarefa")
    c.add_argument("--confirmar", action="store_true", help="só o dono: liga ou desliga de verdade")
    c.set_defaults(funcao=vigiar)
