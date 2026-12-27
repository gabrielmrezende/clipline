"""Ações do subcomando `esteira publicar`."""
import argparse
import json
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

from esteira import config
from esteira.caminhos import AUTOMACAO, CORTES
from esteira.publicar import agendador, credenciais, lote, programar, registro
from esteira.publicar.agendador import ErroTarefa
from esteira.publicar.agendar import (
    NOMES,
    REDES,
    ErroAgendar,
    confirmar,
    data_por_extenso,
    no_horario_do_canal,
    preparar_pedido,
    resumo,
)
from esteira.publicar.config import ler_modos
from esteira.publicar.fila import Ocupado, achar, gravar_fila, ler_fila, renovar, trava
from esteira.publicar.rodar import TRAVA, _redes_reais, _relato, rodar_tudo

ENVIADOS = ("publicado", "privado", "rascunho")
LUGAR = {"youtube": "no Studio", "instagram": "no app", "tiktok": "no app"}
# Trocados nos testes: quem roda os comandos do agendador e onde ficam os arquivos do usuário.
EXECUTAR = agendador.executar_no_sistema
CASA: Path | None = None


def _seguro(funcao):
    """Erros de arquivo ou de ambiente viram 'Erro: ...' no CLI, sem traceback."""
    def envolvida(args) -> int:
        try:
            return funcao(args)
        except Ocupado:
            raise ErroAgendar("outra execução em andamento (publicar rodar ou agendar); tente em alguns minutos") from None
        except subprocess.CalledProcessError as erro:
            raise ErroAgendar(f"schtasks falhou (código {erro.returncode})") from None
        except ErroTarefa as erro:
            raise ErroAgendar(str(erro)) from None
        except ImportError as erro:
            raise ErroAgendar(f"falta instalar um pacote: {erro.name or erro}") from None
        except json.JSONDecodeError as erro:
            raise ErroAgendar(f"arquivo JSON inválido (linha {erro.lineno}): {erro.msg}") from None
        except ValueError as erro:
            raise ErroAgendar(str(erro)) from None
        except (KeyError, TypeError) as erro:
            raise ErroAgendar(f"arquivo inválido: {type(erro).__name__}: {erro}") from None
    return envolvida


def _redes(texto: str | None) -> list[str]:
    return [r.strip() for r in texto.split(",") if r.strip()] if texto else list(REDES)


def conectar(args) -> int:
    from esteira.publicar import instagram, tiktok, youtube

    if args.rede == "youtube" and getattr(args, "playlist", False):
        youtube.conectar(playlist=True)
    else:
        {"youtube": youtube, "instagram": instagram, "tiktok": tiktok}[args.rede].conectar()
    print(f"{args.rede}: conectado")
    return 0


def agendar(args) -> int:
    pedido = preparar_pedido(Path(args.pasta), args.numero, args.data, _redes(args.redes), config.agora_do_canal())
    modos = ler_modos()
    if not args.confirmar:
        print(resumo(pedido, modos))
        print("\nNada foi enviado. Para confirmar, rode de novo com --confirmar.")
        return 0
    with trava(TRAVA):
        itens = confirmar(pedido, modos, _redes_reais())
    for item in itens:
        print(_relato(item))
    falhou = any(i.estado == "erro" or (i.rede == "youtube" and i.estado == "agendado") for i in itens)
    return 1 if falhou else 0


def programar_episodio(args) -> int:
    """A data, as redes e o resumo de cada corte aprovado que ainda não está na fila. Só agenda com --confirmar."""
    pasta, zona, agora = Path(args.pasta), config.zona_do_canal(), config.agora_do_canal()
    contas = [r for r in credenciais.conectadas() if r in _redes(args.redes)]
    if not contas:
        raise ErroAgendar("nenhuma destas redes tem conta conectada neste computador (publicar conectar)")
    ritmo = lote.Ritmo(args.inicio or agora.date() + timedelta(days=1), args.hora, args.intervalo, not args.sem_calendario)
    if problema := lote.conferir_ritmo(ritmo, agora, zona):
        raise ErroAgendar(problema)
    fora = {c.numero for c, _ in programar.por_programar(pasta) if args.numeros and c.numero not in args.numeros}
    linhas = [l for l in programar.propor(pasta, pasta.resolve().parent, contas, ritmo, agora, zona, fora)
              if l.numero not in fora]
    if not linhas:
        print("Nenhum corte aprovado esperando uma data.")
        return 0
    modos = ler_modos()
    conferidos = [programar.conferir(pasta, programar.Escolha(l.numero, programar.para_escrever(l.data), tuple(l.redes)),
                                     contas, modos, agora) for l in linhas]
    prontos = [c for c in conferidos if c.pedido is not None]
    for c in conferidos:
        print(f"{c.escolha.numero:02d}  {c.titulo}")
        if c.pedido is None:
            print("    fica de fora: " + "; ".join(c.problemas))
        else:
            print(f"    {data_por_extenso(c.pedido.data)}, {', '.join(NOMES[r] for r in c.pedido.redes)}")
    if not args.confirmar:
        for c in prontos:
            print(f"\n{'-' * 60}\n{c.texto}")
        if prontos:
            print(f"\nNada foi enviado. Para programar {_quantos_cortes(prontos)}, rode de novo com "
                  f"--inicio {ritmo.inicio} --confirmar.")
        return 0
    if not prontos:
        return 1
    return _confirmar_o_lote(pasta, prontos, contas, modos)


def _quantos_cortes(lista: list) -> str:
    return "1 corte" if len(lista) == 1 else f"{len(lista)} cortes"


def _confirmar_o_lote(pasta: Path, prontos: list, contas: list[str], modos: dict) -> int:
    def avancar(posicao: int, total: int, titulo: str) -> None:
        print(f"Programando {posicao} de {total}: {titulo}")
        renovar(TRAVA)

    with trava(TRAVA):
        feitos = programar.confirmar_lote(pasta, prontos, contas, modos, _redes_reais(), config.agora_do_canal, avancar)
    for feito in feitos:
        for item in feito.itens:
            print(_relato(item))
        if feito.erro and not feito.itens:
            print(f"{feito.numero:02d}: não programado: {feito.erro}")
    return 1 if any(f.erro or any(i.erro and i.estado == "agendado" for i in f.itens) for f in feitos) else 0


def mostrar_fila(args) -> int:
    pastas = [Path(args.pasta)] if args.pasta else sorted(p.parent for p in Path(CORTES).glob("*/postagens.json"))
    for pasta in pastas:
        itens = [i for i in ler_fila(pasta) if i.estado != "cancelado"]
        if not itens:
            continue
        print(pasta.name)
        for i in sorted(itens, key=lambda i: (datetime.fromisoformat(i.data), i.numero, i.rede)):
            quando = no_horario_do_canal(i.data).strftime("%d/%m %H:%M")
            partes = [f"  {i.numero:02d} {i.rede:<9}", quando, i.estado]
            partes += [x for x in (i.link, i.erro) if x]
            print("  ".join(partes))
    return 0


def rodar(args) -> int:
    """Roda a fila e grava cada linha em logs/publicar.log (com data e hora e rotação por tamanho)."""
    with registro.registro() as (log, tarefa_antiga):
        try:
            linhas = rodar_tudo()
        except Exception as erro:  # a tarefa agendada não tem terminal: o erro precisa ficar no log
            log.exception("erro: %s", erro)
            raise
        if linhas and tarefa_antiga:
            linhas.append(registro.TAREFA_ANTIGA)
        for linha in linhas:
            log.info(linha)
            if not tarefa_antiga:  # com a tarefa antiga, a saída já é o próprio log
                print(linha)
    return 0


def cancelar(args) -> int:
    with trava(TRAVA):
        return _cancelar(args)


def _cancelar(args) -> int:
    pasta = Path(args.pasta)
    itens = ler_fila(pasta)
    for rede in _redes(args.redes):
        item = achar(itens, args.numero, rede)
        if item is None:
            continue
        if item.estado == "agendado":
            item.estado = "cancelado"
            print(f"{rede}: cancelado")
        elif item.estado in ENVIADOS:
            print(f"{rede} já enviado: apague {LUGAR[rede]} se quiser")
        else:
            print(f"{rede}: está em {item.estado}; confira {LUGAR[rede]} e use publicar marcar")
    gravar_fila(pasta, itens)
    return 0


def marcar(args) -> int:
    with trava(TRAVA):
        return _marcar(args)


def _marcar(args) -> int:
    pasta = Path(args.pasta)
    itens = ler_fila(pasta)
    item = achar(itens, args.numero, args.rede)
    if item is None or item.estado != "conferir":
        raise ErroAgendar(f"{args.rede}: corte {args.numero} não está em conferir")
    if args.acao_marcar == "feito":
        item.estado, item.erro = "publicado", ""
    else:
        item.estado, item.tentativas, item.erro = "agendado", 0, ""
    gravar_fila(pasta, itens)
    print(_relato(item))
    return 0


def _casa() -> Path:
    return Path(CASA) if CASA is not None else Path.home()


def instalar_tarefa(args) -> int:
    plano = agendador.plano_instalar(
        agendador.sistema_atual(), Path(sys.executable), AUTOMACAO, config.ler().canal, _casa(), EXECUTAR,
    )
    if not args.confirmar:
        if plano.sistema == "windows":
            print("Vou criar estas tarefas no Agendador do Windows:")
        else:
            print(f"Vou criar a tarefa de publicação {plano.onde}:")
        for linha in agendador.descrever(plano):
            print(linha)
        print("\nNada foi criado. Para confirmar, rode de novo com --confirmar.")
        return 0
    (Path(AUTOMACAO) / "logs").mkdir(exist_ok=True)
    for aviso in agendador.aplicar(plano, EXECUTAR):
        print(aviso)
    print("Tarefas criadas." if plano.sistema == "windows" else f"Tarefa criada {plano.onde}.")
    return 0


def desinstalar_tarefa(args) -> int:
    plano = agendador.plano_desinstalar(agendador.sistema_atual(), config.ler().canal, _casa(), EXECUTAR)
    if not args.confirmar:
        print(f"Vou remover a tarefa de publicação {plano.onde}:")
        for linha in agendador.descrever(plano):
            print(linha)
        print("\nNada foi removido. Para confirmar, rode de novo com --confirmar.")
        return 0
    for aviso in agendador.aplicar(plano, EXECUTAR):
        print(aviso)
    print(f"Tarefa removida {plano.onde}.")
    return 0


class _SemAbreviar(argparse.ArgumentParser):
    """O argparse aceita "--conf" no lugar de "--confirmar", e a trava do agente só conhece a palavra inteira."""

    def __init__(self, *args, **opcoes) -> None:
        super().__init__(*args, **{**opcoes, "allow_abbrev": False})


def _dia(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise argparse.ArgumentTypeError("use AAAA-MM-DD") from None


def _hora(texto: str) -> time:
    try:
        return datetime.strptime(texto, "%H:%M").time()
    except ValueError:
        raise argparse.ArgumentTypeError("use HH:MM") from None


def _lista_de_numeros(texto: str) -> set[int]:
    try:
        return {int(n) for n in texto.split(",")}
    except ValueError:
        raise argparse.ArgumentTypeError("use números separados por vírgula, como 1,3,4") from None


def registrar(comandos_cli) -> None:
    p = comandos_cli.add_parser("publicar")
    acoes = p.add_subparsers(required=True, parser_class=_SemAbreviar)

    c = acoes.add_parser("conectar")
    c.add_argument("rede", choices=REDES)
    c.add_argument("--playlist", action="store_true",
                   help="youtube: pede também a permissão de pôr o vídeo na playlist do post.md")
    c.set_defaults(funcao=_seguro(conectar))

    c = acoes.add_parser("agendar")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, required=True)
    c.add_argument("--data", required=True, help="AAAA-MM-DD HH:MM, no fuso do canal ([canal] fuso; sem ele, Brasília)")
    c.add_argument("--redes", help="ex.: youtube,instagram (padrão: as três)")
    c.add_argument("--confirmar", action="store_true")
    c.set_defaults(funcao=_seguro(agendar))

    c = acoes.add_parser("programar", help="propõe uma data para cada corte aprovado do episódio")
    c.add_argument("pasta")
    c.add_argument("--inicio", type=_dia, help="AAAA-MM-DD do primeiro corte (padrão: amanhã)")
    c.add_argument("--hora", type=_hora, default=lote.HORA_PADRAO, help="HH:MM, no fuso do canal (padrão: 18:00)")
    c.add_argument("--intervalo", type=int, default=1, help="dias entre um corte e o seguinte (padrão: 1)")
    c.add_argument("--numeros", type=_lista_de_numeros, help="só estes cortes, ex.: 1,3,4 (padrão: todos os aprovados)")
    c.add_argument("--redes", help="ex.: youtube,tiktok (padrão: as do corte que têm conta conectada)")
    c.add_argument("--sem-calendario", action="store_true", help="ignora as datas que os cortes já têm")
    c.add_argument("--confirmar", action="store_true")
    c.set_defaults(funcao=_seguro(programar_episodio))

    c = acoes.add_parser("fila")
    c.add_argument("pasta", nargs="?")
    c.set_defaults(funcao=_seguro(mostrar_fila))

    c = acoes.add_parser("rodar")
    c.set_defaults(funcao=_seguro(rodar))

    c = acoes.add_parser("cancelar")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, required=True)
    c.add_argument("--redes")
    c.set_defaults(funcao=_seguro(cancelar))

    c = acoes.add_parser("marcar")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, required=True)
    c.add_argument("--rede", choices=REDES, required=True)
    c.add_argument("acao_marcar", choices=["feito", "reenviar"])
    c.set_defaults(funcao=_seguro(marcar))

    c = acoes.add_parser("instalar-tarefa")
    c.add_argument("--confirmar", action="store_true")
    c.set_defaults(funcao=_seguro(instalar_tarefa))

    c = acoes.add_parser("desinstalar-tarefa")
    c.add_argument("--confirmar", action="store_true")
    c.set_defaults(funcao=_seguro(desinstalar_tarefa))
