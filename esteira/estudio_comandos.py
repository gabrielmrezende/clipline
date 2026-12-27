"""`clipline skills` e `clipline criar`: o Clipline Estúdio pelo terminal. O roteiro está em docs/estudio.md.

Nada é publicado. Com `--motor sessao`, a pergunta vira um arquivo no projeto, o comando sai com o código 3 e, com a
resposta gravada, `clipline criar --projeto <nome>` continua."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from esteira import config

ESPERANDO = 3
ETAPAS = {
    "fala": "ouvindo", "silencios": "achando as pausas", "cenas": "achando as trocas de cena", "rostos": "procurando rostos",
    "textos": "procurando textos na imagem", "copia": "fazendo a cópia menor",
    "ritmo": "medindo a batida", "volume": "medindo o volume", "proposta": "montando a proposta", "imagem": "desenhando",
    "som": "misturando o som", "juntar": "juntando", "conferir": "conferindo o vídeo pronto",
}


def _andamento(para, partes: int = 4) -> callable:
    """Uma linha por etapa e outra a cada quarto do caminho: não enche a tela. O painel pede mais partes."""
    visto: dict = {}

    def avisar(etapa: str, *resto) -> None:
        quanto = float(resto[-1])
        arquivo = resto[0] if len(resto) == 2 else ""
        passo = int(quanto * partes)
        if visto.get((etapa, arquivo)) == passo:
            return
        novo = (etapa, arquivo) not in visto
        visto[(etapa, arquivo)] = passo
        nome = ETAPAS.get(etapa, etapa)
        if novo:
            print(f"  {nome}{f' ({arquivo})' if arquivo else ''}...", file=para, flush=True)
        elif 0 < passo < partes:
            print(f"  {nome}: {passo * 100 // partes}%", file=para, flush=True)

    return avisar


def _valor(texto: str):
    """O valor de um --ajuste: número, sim ou não, lista em JSON ou o próprio texto."""
    if texto.lower() in ("sim", "true"):
        return True
    if texto.lower() in ("nao", "não", "false"):
        return False
    try:
        return json.loads(texto)
    except ValueError:
        return texto


def _em_pares(textos: list[str] | None, opcao: str) -> list[tuple[str, str]]:
    saida = []
    for texto in textos or []:
        nome, igual, valor = texto.partition("=")
        if not igual or not nome.strip():
            raise argparse.ArgumentTypeError(f"{opcao}: use nome=valor, e não {texto!r}")
        saida.append((nome.strip(), valor.strip()))
    return saida


def _pares(textos: list[str] | None, opcao: str) -> dict[str, str]:
    return dict(_em_pares(textos, opcao))


def como_dict(skill) -> dict:
    """A Skill inteira, para quem lê JSON: o agente, o MCP e o painel."""
    return {
        "id": skill.id, "versao": skill.versao, "categoria": skill.categoria, "nome": dict(skill.nome),
        "descricao": dict(skill.descricao), "resultado": dict(skill.resultado), "formatos": list(skill.formatos),
        "entradas": [{"papel": e.papel, "tipos": list(e.tipos), "minimo": e.minimo, "maximo": e.maximo, "nome": dict(e.nome),
                      "ajuda": dict(e.ajuda)} for e in skill.entradas],
        "ajustes": [{campo: valor for campo, valor in (
            ("id", p.id), ("tipo", p.tipo), ("padrao", p.padrao), ("minimo", p.minimo), ("maximo", p.maximo), ("passo", p.passo),
            ("unidade", p.unidade), ("grupo", p.grupo), ("nome", dict(p.nome)), ("ajuda", dict(p.ajuda)),
            ("opcoes", [{"id": i, "nome": dict(n)} for i, n in p.opcoes])) if valor not in (None, "", [])} for p in skill.parametros],
        "presets": [{"id": p.id, "nome": dict(p.nome), "descricao": dict(p.descricao), "valores": dict(p.valores)} for p in skill.presets],
        "combina_com": list(skill.combina_com), "porta": skill.porta,
    }


def skills(args) -> int:
    from esteira.estudio import meus, preferencias, registro

    if args.aprender:
        if args.aprender == "apagar":
            preferencias.esquecer(args.skill or "")
            print("Apaguei o que tinha sido aprendido" + (f" sobre {args.skill}." if args.skill else "."))
        else:
            preferencias.ligar(args.aprender == "sim")
            print("Os próximos vídeos " + ("voltam a ensinar o seu gosto." if args.aprender == "sim" else "não ensinam mais nada."))
        return 0
    try:
        if args.nova:
            arquivo = meus.nova_skill(args.nova, registro.achar(args.de or "fala-com-legenda"))
            print(f"Skill criada: {arquivo}\nEdite o arquivo e confira com: clipline skills {arquivo.parent.name}")
            return 0
        if args.tirar_preset:
            if not args.skill:
                raise meus.ErroMeu("diga de que Skill: clipline skills <nome> --tirar-preset <estilo>")
            meus.tirar_estilo(args.skill, args.tirar_preset)
            print(f"O estilo {args.tirar_preset} saiu de {args.skill}.")
            return 0
        if args.skill:
            registro.achar(args.skill)
    except (meus.ErroMeu, registro.ErroSkill) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    if args.skill:
        escolhida = registro.achar(args.skill)
        if args.json:
            print(json.dumps(como_dict(escolhida), ensure_ascii=False, indent=2))
            return 0
        print(f"{escolhida.nome['pt']}\n{escolhida.descricao['pt']}\n\nPrecisa receber:")
        for e in escolhida.entradas:
            quantos = f"até {e.maximo}" if e.minimo == 0 else str(e.minimo) if e.minimo == e.maximo else f"{e.minimo} a {e.maximo}"
            print(f"  {e.papel:12} {quantos:8} {' ou '.join(e.tipos):18} {e.nome['pt']}")
        print("\nPresets:")
        for p in escolhida.presets:
            print(f"  {p.id:16} {p.descricao['pt']}")
        print("\nAjustes (--ajuste nome=valor):")
        for a in escolhida.parametros:
            limites = " | ".join(i for i, _ in a.opcoes) if a.opcoes else f"{a.minimo:g} a {a.maximo:g} {a.unidade}".strip() if a.tipo == "numero" else a.tipo
            print(f"  {a.id:18} {a.nome['pt']} [{limites}]")
        return 0
    todas = registro.todas()
    if args.json:
        print(json.dumps([como_dict(s) for s in todas], ensure_ascii=False, indent=2))
        return 0
    for s in todas:
        print(f"{s.id:22} {s.nome['pt']}: {s.descricao['pt']}")
    for nome, erro in registro.ERROS.items():
        print(f"{nome:22} não abriu: {erro}", file=sys.stderr)
    print("\nPara ver uma por dentro: clipline skills <nome>. Para usar: clipline criar <nome> <arquivos>")
    return 0


def _projeto(args):
    from esteira.estudio import projeto as projetos

    ajustes = {nome: _valor(valor) for nome, valor in _pares(args.ajuste, "--ajuste").items()}
    textos, papeis = _pares(args.texto, "--texto"), _em_pares(args.papel, "--papel")
    if args.projeto:
        caminho = Path(args.projeto)
        p = projetos.ler(caminho) if (caminho / projetos.ARQUIVO).is_file() else projetos.achar(args.projeto)
        campos = {nome: valor for nome, valor in (("preset", args.preset), ("formato", args.formato), ("pedido", args.pedido),
                                                  ("idioma", args.idioma)) if valor is not None}
        if args.em:  # preset, formato e ajustes são os da Skill nova
            p, sobraram = projetos.aproveitar(p, args.em, args.usar, args.nome or "", **campos, ajustes=ajustes)
            if sobraram:
                print(f"  sem lugar nesta Skill: {', '.join(sobraram)}", file=sys.stderr)
            campos = {}
        elif ajustes:
            campos["ajustes"] = {**p.ajustes, **ajustes}
        if args.outra and not args.em:
            campos["tentativa"] = p.tentativa + 1
        p = projetos.mudar(p, **campos) if campos else p
        for arquivo in ([args.skill] if args.skill else []) + args.arquivos:
            p = projetos.adicionar(p, Path(arquivo))
    else:
        if not args.skill:
            raise projetos.ErroProjeto("diga a Skill (clipline skills mostra todas) ou --projeto para continuar um vídeo")
        p = projetos.criar(args.skill, args.nome or "", [Path(a) for a in args.arquivos], args.preset or "", args.formato or "",
                           args.idioma or "", args.pedido or "", ajustes)
    for papel, arquivo in papeis:  # o mesmo papel pode vir várias vezes: dez imagens de apoio são dez --papel
        p = projetos.adicionar(p, Path(arquivo), papel)
    for papel, texto in textos.items():
        p = projetos.escrever_texto(p, papel, texto)
    return p


def _motor(args):
    from esteira import agente, motor
    from esteira.fazer import PEDIDO_DO_PAINEL

    ajustes = config.atual()
    if args.motor == "nenhum":
        return None
    try:
        # Pedido no painel, não há conversa aberta para responder a uma pergunta.
        do_painel = bool(os.environ.get(PEDIDO_DO_PAINEL)) and not args.motor
        nome = motor.sem_conversa(ajustes.auto_motor) if do_painel else motor.escolher(args.motor or "", ajustes.auto_motor)
        return motor.Motor(nome, args.modelo or ajustes.auto_modelo)
    except agente.ErroAgente:
        if args.motor:
            raise
        return None  # sem agente instalado, valem as regras simples, e a proposta diz isso


def _mudancas(args) -> list:
    from esteira.estudio import operacoes

    saida = []
    for texto in args.mudar or []:
        bruto = Path(texto).read_text("utf-8") if texto.lower().endswith(".json") else texto
        try:
            dados = json.loads(bruto)
        except ValueError as erro:
            raise operacoes.ErroMudanca(f"--mudar não é um JSON válido: {erro}") from None
        saida += [operacoes.de_pedido(d) for d in (dados if isinstance(dados, list) else [dados])]
    return saida


def _pelos_cortes(args, skill) -> int:
    """A Skill do vídeo longo não abre um projeto: os ajustes dela viram as opções do `fazer`, que já faz esse trabalho."""
    from esteira import cli

    valores = skill.ajustes(args.preset or "", {nome: _valor(valor) for nome, valor in _pares(args.ajuste, "--ajuste").items()})
    papeis = _pares(args.papel, "--papel")
    videos = [*args.arquivos, *papeis.values()]
    if len(videos) != 1:
        print(f"Erro: {skill.nome['pt']} precisa de um vídeo só, o episódio inteiro.", file=sys.stderr)
        return 1
    if args.motor == "nenhum":
        print("Erro: escolher os trechos precisa de um agente (claude, codex ou sessao).", file=sys.stderr)
        return 1
    pedido = ["fazer", videos[0], f"--quantos={valores['quantos']}", f"--estilo={valores['estilo']}"]
    pedido += [f"--{nome}={valores[nome]}" for nome in ("sobre", "convidado") if valores[nome]]
    pedido += [f"--{nome}={valor}" for nome, valor in (("motor", args.motor), ("modelo", args.modelo)) if valor]
    return cli.principal([*pedido, *(["--json"] if args.json else [])])


def criar(args) -> int:
    from esteira.estudio import entrega, meus, operacoes, projeto as projetos, proposta, registro
    from esteira.motor import Pendente

    if args.skill and not args.projeto:
        try:
            if (pedida := registro.achar(args.skill)).porta == "cortes":
                return _pelos_cortes(args, pedida)
        except (registro.ErroSkill, argparse.ArgumentTypeError) as erro:
            print(f"Erro: {erro}", file=sys.stderr)
            return 1
    para = sys.stderr if args.json else sys.stdout
    avisar, comecou = _andamento(para, 25 if args.json else 4), time.monotonic()

    def responder(estado: str, codigo: int, **campos) -> int:
        if args.json:
            print(json.dumps({"estado": estado, **campos}, ensure_ascii=False, indent=2, default=str))
        return codigo

    p = None
    try:
        mudancas = _mudancas(args)
        p = _projeto(args)
        print(f"Projeto: {p.pasta}", file=para)
        if not proposta.em_dia(p):
            feita = proposta.propor(p, _motor(args), avisar, mesmo_plano=args.mesmo_plano)
            print(f"  proposta: {feita.linha.segundos:.1f} s, decidida por {feita.origem}", file=para)
            for perdida in feita.perdidas:
                print(f"  uma mudança sua não coube na proposta nova: {perdida}", file=para)
        for _ in range(args.desfazer or 0):
            proposta.voltar(p)
        if mudancas:
            proposta.mudar(p, *mudancas)
        linha, _ = proposta.atual(p)
        plano = proposta.ler_plano(p)
        comum = {"projeto": p.id, "pasta": str(p.pasta), "segundos": round(linha.segundos, 2), "origem": plano.get("origem", ""),
                 "avisos": plano.get("avisos", []), "creditos": plano.get("creditos", [])}
        for aviso in comum["avisos"]:
            print(f"  aviso: {aviso}", file=para)
        if args.guardar_preset:
            identificador = projetos.guardar_estilo(p, args.guardar_preset)
            print(f"Estilo guardado. Para usar: clipline criar {p.skill} <arquivos> --preset {identificador}", file=para)
            return responder("preset", 0, **comum, preset=identificador)
        if args.versoes:
            feitas = entrega.versoes(p, tuple(args.versao or ()), args.versoes, avisar)
            for v in feitas:
                print(f"  {v.preset}: {v.arquivo} ({v.muda})", file=para)
            return responder("versoes", 0, **comum, versoes=[{"preset": v.preset, "arquivo": str(v.arquivo), "muda": v.muda} for v in feitas])
        if args.so_proposta:
            decisoes = proposta.explicar(linha)
            for d in decisoes if not args.json else ():
                print(f"  {d['de']:6.1f} s  {d['motivo']}")
            return responder("proposta", 0, **comum, decisoes=decisoes)
        if args.otio:
            from esteira.estudio import intercambio

            arquivos = intercambio.exportar(p)
            for a in arquivos:
                print(f"  {a}", file=para)
            print("Letreiros, cor, movimento e transições não vão nesse formato.", file=para)
            if args.ate_mb or args.qualidade != "normal":
                print("O vídeo não foi feito: --qualidade e --ate-mb valem para o comando sem --otio.", file=para)
            return responder("otio", 0, **comum, arquivos=[str(a) for a in arquivos])
        e = entrega.previa(p, avisar) if args.previa else entrega.exportar(p, avisar, qualidade=args.qualidade, ate_mb=args.ate_mb or 0)
    except Pendente as pendente:
        print(f"Há uma pergunta para você:\n  {pendente.pedido}\nGrave só o JSON pedido em {pendente.resposta} e rode:\n"
              f'  clipline criar --projeto "{p.id}" --motor sessao', file=para)
        return responder("esperando", ESPERANDO, projeto=p.id, pasta=str(p.pasta),
                         perguntas=[{"pedido": str(pendente.pedido), "resposta": str(pendente.resposta)}])
    except (projetos.ErroProjeto, registro.ErroSkill, operacoes.ErroMudanca, meus.ErroMeu, argparse.ArgumentTypeError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return responder("erro", 1, projeto=p.id if p else None, mensagem=str(erro))
    for a in e.achados:
        print(f"  {a.nivel}: {a.mensagem}", file=para)
    if e.copia:
        print(f"  cópia de {e.copia.stat().st_size / 1e6:.1f} MB: {e.copia}", file=para)
    o_que = "Prévia pronta" if args.previa else "Vídeo pronto" if e.certo else "O vídeo saiu com erro"
    print(f"{o_que}: {e.arquivo} ({e.segundos:.1f} s, em {time.monotonic() - comecou:.0f} s)", file=para)
    if not args.previa and e.certo:
        print("Nada foi publicado.", file=para)
    return responder("previa" if args.previa else "pronto" if e.certo else "erro", 0 if e.certo else 1, **comum, arquivo=str(e.arquivo),
                     copia=str(e.copia) if e.copia else None, achados=[{"nivel": a.nivel, "mensagem": a.mensagem, "segundo": a.segundo} for a in e.achados])


def registrar(comandos) -> None:
    c = comandos.add_parser("skills", help="os tipos de vídeo que o Clipline Estúdio faz")
    c.add_argument("skill", nargs="?", help="mostra o que ela recebe, os presets e os ajustes")
    c.add_argument("--nova", metavar="NOME", help="cria uma Skill sua, num arquivo de texto que você edita")
    c.add_argument("--de", metavar="SKILL", help="com --nova: a Skill que serve de base (padrão: fala-com-legenda)")
    c.add_argument("--tirar-preset", metavar="ESTILO", help="tira um estilo que você guardou nesta Skill")
    c.add_argument("--aprender", choices=["sim", "nao", "apagar"], help="se o Estúdio aprende o seu gosto com os vídeos exportados")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=skills)

    c = comandos.add_parser("criar", help="faz um vídeo com os seus arquivos, usando uma Skill do Estúdio")
    c.add_argument("skill", nargs="?", help="o tipo de vídeo (clipline skills mostra todos)")
    c.add_argument("arquivos", nargs="*", help="vídeos, fotos, sons ou textos")
    c.add_argument("--projeto", help="continua um vídeo já começado: o nome dele ou a pasta")
    c.add_argument("--em", metavar="SKILL", help="com --projeto: faz outro vídeo, nesta Skill, a partir daquele")
    c.add_argument("--usar", choices=["material", "video"], default="material",
                   help="com --em: os mesmos arquivos (padrão) ou o vídeo pronto como arquivo")
    c.add_argument("--nome", help="nome do vídeo (padrão: o do primeiro arquivo)")
    c.add_argument("--papel", action="append", metavar="PAPEL=ARQUIVO", help="diz para que serve um arquivo: --papel produto=foto.png")
    c.add_argument("--texto", action="append", metavar="PAPEL=TEXTO", help='um texto digitado: --texto roteiro="..."')
    c.add_argument("--preset")
    c.add_argument("--formato", help="9:16, 1:1, 16:9 ou 4:5")
    c.add_argument("--idioma", help="idioma da fala e dos textos (padrão: o da fala)")
    c.add_argument("--ajuste", action="append", metavar="NOME=VALOR", help="muda um ajuste do preset")
    c.add_argument("--pedido", help='nas suas palavras: "deixe só a parte do preço"')
    c.add_argument("--mudar", action="append", metavar="JSON", help="mudança na linha do tempo, em JSON ou num arquivo .json")
    c.add_argument("--desfazer", type=int, metavar="N", help="desfaz as últimas N mudanças")
    c.add_argument("--outra", action="store_true", help="com --projeto: pede outra proposta; as suas mudanças continuam")
    c.add_argument("--mesmo-plano", action="store_true", help="com --preset: muda o estilo sem perguntar de novo ao agente")
    qual = c.add_mutually_exclusive_group()
    qual.add_argument("--so-proposta", action="store_true", help="mostra as decisões e para, sem montar o vídeo")
    qual.add_argument("--previa", action="store_true", help="monta só a prévia leve")
    qual.add_argument("--versoes", type=int, choices=[2, 3], help="prévias em presets diferentes, para comparar")
    qual.add_argument("--guardar-preset", metavar="NOME", help="guarda o estilo e os ajustes deste projeto para usar nos próximos vídeos")
    qual.add_argument("--otio", action="store_true", help="grava a edição para abrir em outro editor (OpenTimelineIO) e a legenda em .srt")
    c.add_argument("--qualidade", choices=["leve", "normal", "maxima"], default="normal", help="do vídeo final: leve ocupa menos, maxima guarda mais")
    c.add_argument("--ate-mb", type=float, metavar="MB", help="faz também uma cópia que cabe neste tamanho: 16 para o WhatsApp, 10 para o Discord")
    c.add_argument("--versao", action="append", metavar="PRESET", help="com --versoes: quais presets")
    c.add_argument("--motor", choices=["claude", "codex", "sessao", "nenhum"], help="quem decide o que é de gosto (padrão: o que houver)")
    c.add_argument("--modelo", help="modelo do motor")
    c.add_argument("--json", action="store_true", help="resposta em JSON; o andamento vai para o stderr")
    c.set_defaults(funcao=criar)
