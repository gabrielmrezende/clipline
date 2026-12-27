import argparse
import functools
import getpass
import json
import os
import sys
import time
from pathlib import Path

from esteira.argumentos import SemAbreviar
from esteira import agente, canal, caminhos, certeza, config, contrato, diagnostico, entrada, estudio_comandos, falantes, preparar
from esteira import vigia_comandos

from esteira.aparencia import ESTILOS
from esteira.caminhos import CONTEXTO, CORTES, MUSICAS, EscritaProibida, garantir_escrita
from esteira.cartao import gerar_cartao
from esteira.cortar import CORTE_MP4, TRABALHO, ler_aprovados, pasta_de_trabalho, pasta_do_corte, preparar_episodio
from esteira.episodio import criar_episodio, video_do_episodio
from esteira.fluxo_imagens import ErroBusca, buscar_episodio, cortes_com_pedidos, resumir_episodio, sugerir_episodio
from esteira.fluxo_planos import planejar_episodio
from esteira.imagens_ia.chaves import gravar_chave
from esteira.imagens_ia.config import PROVEDORES, ler_config, provedor_atual
from esteira.imagens_ia.gerar import gerar_cortes, orcamento
from esteira.imagens_ia.provedor import ErroImagem
from esteira.midia import ErroMidia
from esteira.montar import montar_episodio
from esteira.musica import (
    atualizar_musica, baixar_catalogo, baixar_musicas, baixar_url, escrever_proposta, ler_catalogo, motivo_sem_musica,
    propor,
)
from esteira.painel.acesso import CofreKeyring, gerar_codigo
from esteira.pedidos import pessoas_do_glossario
from esteira.publicar import comandos as publicar
from esteira.publicar.agendar import ErroAgendar
from esteira.publicar.credenciais import ErroConexao
from esteira.publicar.fila import Ocupado
from esteira.publicar.http import ErroRede
from esteira.publicar.post import ErroPost
from esteira.receita import NOME_ARQUIVO, ler_receita
from esteira.revisao import escrever_revisao
from esteira.textos import conferir_post_do_corte
from esteira.transcrever import aviso_de_dispositivo, carregar_glossario, de_dez_em_dez, escolher_modos, ler_palavras, transcrever
from esteira.validar import validar_trecho
from esteira import vozes as modulo_vozes


def _transcrever(args) -> int:
    pasta = criar_episodio(Path(args.video), args.quadro, args.numero, args.convidado)
    nomes = carregar_glossario(CONTEXTO / "glossario.md")
    modos = escolher_modos(args.dispositivo)
    if aviso := aviso_de_dispositivo(modos):
        print(aviso)
    palavras = transcrever(video_do_episodio(pasta), pasta, nomes, forcar=args.forcar, modos=modos,
                           idioma=config.atual().transcricao_idioma,
                           progresso=de_dez_em_dez(lambda n: print(f"Transcrever a fala: {n}%", flush=True)))
    print(f"{len(palavras)} palavras em {pasta / 'transcricao'}")
    if aviso := certeza.aviso(palavras):
        print(f"Aviso: {aviso}.")
    return 0


def _vozes(args) -> int:
    pasta = garantir_escrita(Path(args.pasta))
    try:
        video = video_do_episodio(pasta)  # a cópia de trabalho, quando há
    except (OSError, ValueError, KeyError):
        video = Path(args.video)
    try:
        criar = functools.partial(modulo_vozes.criar_pipeline, args.dispositivo)
        trechos = modulo_vozes.separar_vozes(video, pasta, args.pessoas, criar=criar, forcar=args.forcar)
    except (modulo_vozes.ErroVozes, FileExistsError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    print(f"{len({t.voz for t in trechos})} vozes, {len(trechos)} trechos")
    arquivo = _gravar_texto_com_falantes(pasta)
    if arquivo:
        print(f"Transcrição com falantes em {arquivo}")
    return 0


def _ligacao_e_nomes(pasta: Path) -> tuple[dict, dict]:
    try:
        dados = json.loads((pasta / "transcricao" / "pessoas.json").read_text("utf-8"))
        return dict(dados.get("ligacao") or {}), dict(dados.get("nomes") or {})
    except (OSError, ValueError, AttributeError, TypeError):
        return {}, {}


def _gravar_texto_com_falantes(pasta: Path) -> Path | None:
    """transcricao/texto-falantes.md: a transcrição com quem fala e as pausas longas (para o agente)."""
    try:
        palavras = ler_palavras(pasta)
        trechos = modulo_vozes.ler_vozes(pasta)
    except (OSError, ValueError, KeyError, TypeError, modulo_vozes.ErroVozes):
        return None
    ligacao, nomes = _ligacao_e_nomes(pasta)
    destino = garantir_escrita(pasta / "transcricao" / "texto-falantes.md")
    temporario = destino.with_name(destino.name + ".tmp")
    temporario.write_text(falantes.texto_com_falantes(palavras, trechos, ligacao, nomes), "utf-8")
    temporario.replace(destino)
    return destino


def _positivo(texto: str) -> int:
    valor = int(texto)
    if valor <= 0:
        raise argparse.ArgumentTypeError(f"precisa ser maior que zero: {texto}")
    return valor


def _formato(texto: str) -> str:
    from esteira.tela import por_nome

    try:
        return por_nome(texto).nome
    except ValueError as erro:
        raise argparse.ArgumentTypeError(str(erro)) from erro


def _textos_para_conferir(pasta: Path, numeros: set[int]) -> list[dict]:
    """Cada post.md contra a fala do corte. Não muda o resultado do `validar`: quem decide o texto é o dono."""
    achados = []
    for corte in (c for c in ler_aprovados(pasta) if c.numero in numeros) if numeros else ():
        destino = pasta_do_corte(pasta, corte)
        try:
            musica = ler_receita(destino / TRABALHO).musica
        except (OSError, ValueError, KeyError, TypeError):
            musica = None
        problemas, avisos = conferir_post_do_corte(destino, musica.credito if musica else "")
        if problemas or avisos:
            achados.append({"numero": corte.numero, "conferir": problemas + avisos})
    return achados


def _validar(args) -> int:
    pasta = Path(args.pasta)
    catalogo = {f.arquivo for f in ler_catalogo(MUSICAS)} if (MUSICAS / "catalogo.json").exists() else None
    problemas = [p.como_dict() for p in contrato.conferir_episodio(pasta, None, catalogo)]
    trechos: list[dict] = []
    if not any(p["arquivo"] == contrato.APROVADOS for p in problemas):
        try:
            duracao = json.loads((pasta / "episodio.json").read_text("utf-8"))["duracao"]
            palavras = ler_palavras(pasta)
        except (OSError, ValueError, KeyError) as erro:
            problemas.append({"arquivo": "episodio.json ou transcricao/palavras.json", "campo": "", "mensagem": f"ilegível: {erro}"})
        else:
            for corte in ler_aprovados(pasta):
                achados = validar_trecho(palavras, corte, duracao)
                trechos.append({"numero": corte.numero, "titulo": corte.titulo, "problemas": achados})
    textos = _textos_para_conferir(pasta, {t["numero"] for t in trechos})
    if args.json:
        print(json.dumps({"ok": not problemas and not any(t["problemas"] for t in trechos),
                          "arquivos": problemas, "cortes": trechos, "textos": textos}, ensure_ascii=False, indent=2))
    else:
        for p in problemas:
            print(f"{p['arquivo']}: {p['campo'] + ': ' if p['campo'] else ''}{p['mensagem']}")
        for t in trechos:
            print(f"{t['numero']:02d} {t['titulo']}: {'; '.join(t['problemas']) or 'ok'}")
        for t in textos:
            print(f"{t['numero']:02d} post.md, para conferir: {'; '.join(t['conferir'])}")
    return 1 if problemas or any(t["problemas"] for t in trechos) else 0


def _trecho(args) -> int:
    pasta = Path(args.pasta)
    palavras = ler_palavras(pasta)
    try:
        trechos = modulo_vozes.ler_vozes(pasta)
    except modulo_vozes.ErroVozes:
        trechos = []
    ligacao, nomes = _ligacao_e_nomes(pasta)
    intervalo = falantes.palavras_do_intervalo(palavras, args.de - args.margem, args.ate + args.margem)
    rotulos = falantes.rotular([p for _, p in intervalo], trechos) if trechos else [None] * len(intervalo)
    linhas = [
        {"indice": i, "texto": p.texto, "inicio": round(p.inicio, 3), "fim": round(p.fim, 3),
         "falante": falantes.nome_da_voz(v, ligacao, nomes) if trechos else None,
         "dentro": args.de <= p.inicio and p.fim <= args.ate}
        for (i, p), v in zip(intervalo, rotulos)
    ]
    if args.json:
        print(json.dumps(linhas, ensure_ascii=False))
        return 0
    for linha in linhas:
        marca = " " if linha["dentro"] else "~"
        quem = f" {linha['falante']}" if linha["falante"] else ""
        print(f"{marca}{linha['inicio']:9.3f} {linha['fim']:9.3f}{quem}  {linha['texto']}")
    return 0


def _status(args) -> int:
    if args.regras:
        print(diagnostico.hash_das_regras())
        return 0
    pastas = [Path(args.pasta)] if args.pasta else sorted(p for p in CORTES.iterdir() if p.is_dir()) if CORTES.is_dir() else []
    todos = [diagnostico.status_episodio(p) for p in pastas]
    if args.json:
        print(json.dumps(todos if not args.pasta else todos[0], ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(diagnostico.texto_do_status(s) for s in todos) or f"Nenhum episódio em {CORTES.name}.")
    return 0


def _sugerir_cortes(args) -> int:
    arquivo = agente.sugerir_cortes(Path(args.pasta), modelo=args.modelo)
    print(f"Proposta em {arquivo}. Revise e copie para aprovados.json; depois rode validar.")
    return 0


def _aprendizado(args) -> int:
    print(f"Comparação em {agente.aprendizado(Path(args.pasta))}")
    return 0


def _doctor(args) -> int:
    itens = diagnostico.doctor()
    if args.so_faltas:
        itens = [i for i in itens if i.estado == "falta"]
        if not itens and not args.json:
            print("Nada falta para fazer cortes.")
    if args.json:
        print(json.dumps([i.como_dict() for i in itens], ensure_ascii=False, indent=2))
    else:
        simbolo = {"ok": "ok   ", "aviso": "aviso", "falta": "FALTA"}
        for i in itens:
            print(f"{simbolo[i.estado]}  {i.nome}: {i.detalhe}")
        if any(diagnostico.COM_O_PREPARAR in i.detalhe for i in itens):
            print(f"\nPara baixar o que falta de uma vez, rode: {preparar.comando('preparar')}")
    return 1 if any(i.estado == "falta" for i in itens) else 0


def _imprimir(resultados: dict[int, str]) -> int:
    for numero, resultado in resultados.items():
        print(f"{numero:02d}: {resultado}")
    return 0 if all(r.startswith("ok") for r in resultados.values()) else 1


def _preparar(args) -> int:
    """Com uma pasta de episódio, prepara os cortes; sem ela, prepara o computador."""
    if args.pasta is None and args.faltas:
        falta = preparar.o_que_falta()
        print(falta or "Nada falta baixar.")
        return 1 if falta else 0
    if args.pasta is None:
        return preparar.executar(args.sim, args.essencial)
    pasta = garantir_escrita(Path(args.pasta))
    numeros = set(args.numero) if args.numero else None
    return _imprimir(preparar_episodio(pasta, numeros, args.forcar))


def _montar(args) -> int:
    pasta = garantir_escrita(Path(args.pasta))
    numeros = set(args.numero) if args.numero else None
    return _imprimir(montar_episodio(pasta, numeros, args.forcar, sem_imagens=args.sem_imagens, aceita_sem_musica=True))


def _imagens_conectar(provedor: str) -> int:
    if provedor not in PROVEDORES and provedor not in (agente.PROVEDOR_ANTHROPIC, "pexels"):  # anthropic: revisão visual e classificador; pexels: vídeos livres
        print(f"Provedor desconhecido: {provedor}. Use um destes: {', '.join(PROVEDORES)}.", file=sys.stderr)
        return 2
    chave = getpass.getpass(f"Chave da API ({provedor}): ").strip()
    if not chave:
        raise ErroImagem("Chave da API vazia; nada foi guardado.")
    gravar_chave(provedor, chave)
    print(f"Chave da {provedor} guardada no Windows.")
    return 0


def _imagens_gerar(args, pasta: Path, numeros: set[int] | None, pessoas: list[str]) -> int:
    config = ler_config()
    cortes = [destino for _, destino in cortes_com_pedidos(pasta, numeros)]
    previsto = orcamento(cortes, config)
    if not args.confirmar:
        custo = f"{previsto['custo_usd']:.2f}"
        print(f"{previsto['imagens']} imagens, provedor {previsto['provedor']}, modelo {previsto['modelo']}, "
              f"custo estimado ~US$ {custo}")
        return 0
    arquivos, avisos = gerar_cortes(cortes, provedor_atual(config), config, pessoas, progresso=print)
    for arquivo in arquivos:
        print(f"Gerada: {arquivo}")
    for aviso in avisos:
        print(f"Aviso: {aviso}")
    return 1 if avisos else 0


def _imagens(args) -> int:
    if args.acao == "conectar":
        return _imagens_conectar(args.pasta)
    pasta = garantir_escrita(Path(args.pasta))
    numeros = set(args.numero) if args.numero else None
    pessoas = pessoas_do_glossario(CONTEXTO / "glossario.md")
    if args.acao == "gerar":
        return _imagens_gerar(args, pasta, numeros, pessoas)
    if args.acao == "resumo":
        fotos, total, resultados = resumir_episodio(pasta, numeros, pessoas=pessoas)
        codigo = _imprimir(resultados)
        megas = f"{total / 1_048_576:.1f}".replace(".", ",")
        print(f"{fotos} fotos, {megas} MB, origem Wikimedia Commons")
        return codigo
    fluxo = buscar_episodio if args.acao == "buscar" else sugerir_episodio
    return _imprimir(fluxo(pasta, numeros, pessoas))


def _musica(args) -> int:
    pasta = garantir_escrita(Path(args.pasta))
    falhas = 0
    for corte in ler_aprovados(pasta):
        if args.numero and corte.numero not in args.numero:
            continue
        destino = pasta_do_corte(pasta, corte)
        if not (destino / TRABALHO / NOME_ARQUIVO).exists():
            falhas += 1
            print(f"{corte.numero:02d}: erro: {NOME_ARQUIVO} não encontrado, rode preparar")
            continue
        try:
            titulo = atualizar_musica(pasta_de_trabalho(destino), corte, f"{pasta.name}/{destino.name}", MUSICAS)
        except (OSError, ValueError, KeyError, TypeError) as erro:
            falhas += 1
            print(f"{corte.numero:02d}: erro: {erro}")
            continue
        print(f"{corte.numero:02d}: {titulo or motivo_sem_musica(corte.clima, MUSICAS)}")
    return 1 if falhas else 0


def _planos(args) -> int:
    pasta = garantir_escrita(Path(args.pasta))
    numeros = set(args.numero) if args.numero else None
    resultados = planejar_episodio(pasta, numeros, args.forcar or args.religar, religar=args.religar)
    for numero, resultado in resultados.items():
        print(f"{numero:02d}: {resultado}")
    return 1 if any(r.startswith("erro") for r in resultados.values()) else 0


def _revisao(args) -> int:
    pasta = garantir_escrita(Path(args.pasta))
    print(escrever_revisao(pasta))
    return 0


def _cartao(args) -> int:
    saida = garantir_escrita(Path(args.saida))
    print(gerar_cartao(args.manchete, args.veiculo, args.data, saida))
    return 0


def _musicas(args) -> int:
    if args.acao == "baixar":
        erros = baixar_musicas(MUSICAS, baixar_catalogo(), baixar_url)
        print(f"{len(ler_catalogo(MUSICAS))} faixas no catálogo")
        for erro in erros:
            print(erro)
        return 1 if erros else 0
    selecao = propor(baixar_catalogo())
    escrever_proposta(selecao, MUSICAS, args.forcar)
    for clima, pecas in selecao.items():
        print(f"{clima}: {len(pecas)} faixas")
    print(f"Proposta em {MUSICAS / 'proposta.md'}")
    return 0


ESTATICO = Path(__file__).parent / "painel" / "estatico"


def _ip_local() -> str:
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soquete:
            soquete.connect(("8.8.8.8", 80))  # UDP: não envia nada, só descobre a interface de saída
            return soquete.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def _tem_dependencias_do_painel() -> bool:
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError:
        return False
    return True


def _montagem_falsa(pasta: Path, numero: int) -> str:
    """Montagem de mentira, só para os testes de ponta a ponta: não roda o ffmpeg.

    Regrava o corte.mp4 com os mesmos bytes ou, se ele não existir, grava um vazio. Na troca de música
    o corte.mp4 antigo já foi para trabalho/corte-anterior.mp4, então ali o corte.mp4 novo sai sempre vazio.
    """
    corte = next(c for c in ler_aprovados(pasta) if c.numero == numero)
    video = pasta_do_corte(pasta, corte) / CORTE_MP4
    video.write_bytes(video.read_bytes() if video.exists() else b"")
    return "ok"


def _painel(args, servir=None, cofre=None) -> int:
    if args.acao == "codigo":
        codigo = gerar_codigo(cofre or CofreKeyring())
        print(f"Código de acesso: {codigo} (anote; ele não será mostrado de novo)")
        return 0
    if not _tem_dependencias_do_painel():
        print(
            'O painel precisa de fastapi e uvicorn: rode ".venv\\Scripts\\python.exe -m pip install fastapi uvicorn"',
            file=sys.stderr,
        )
        return 1
    if not (ESTATICO / "index.html").is_file():
        print('Painel sem build: rode "npm install" e "npm run build" em painel-web/', file=sys.stderr)
        return 1
    cofre = cofre or CofreKeyring()
    if args.rede and not (cofre.ler("codigo") and cofre.ler("chave_sessao")):
        print('Sem código de acesso: rode "python -m esteira painel codigo"', file=sys.stderr)
        return 1
    from esteira.painel.app import criar_app

    hosts = ["127.0.0.1", "localhost"]
    if args.rede:
        ip = _ip_local()
        hosts.append(ip)
    cortes = Path(args.cortes).resolve() if args.cortes else CORTES
    extra, publicacao = {}, {}
    if os.environ.get("ESTEIRA_PAINEL_MONTAGEM_FALSA") == "1":  # só para os testes de ponta a ponta
        from esteira.painel import falso as fazer_falso

        extra["montar"] = _montagem_falsa
        extra["fazer"] = fazer_falso.opcoes(cortes, _montagem_falsa)
        publicacao = fazer_falso.publicacao(cortes)
    if os.environ.get("ESTEIRA_PAINEL_PASTA_MUSICAS"):  # só para os testes de ponta a ponta
        extra["pasta_musicas"] = Path(os.environ["ESTEIRA_PAINEL_PASTA_MUSICAS"]).resolve()
    if os.environ.get("ESTEIRA_PAINEL_IMAGEM_FALSA") == "1":  # só para os testes de ponta a ponta
        from esteira.imagens_ia import falso

        extra["provedores"] = falso.fabricas()
        extra["tem_chave"] = falso.tem_chave
    app = criar_app(
        cortes, rede=args.rede, cofre=cofre if args.rede else None, estatico=ESTATICO, hosts=hosts, **extra
    )
    for nome, valor in publicacao.items():
        setattr(app.state, nome, valor)
    if args.rede:
        print(f"Painel na rede: http://{ip}:{args.porta}")
        print("Use só na Wi-Fi de casa. Não use em rede pública.")
    else:
        print(f"Painel em http://127.0.0.1:{args.porta}")
    if servir is None:
        import uvicorn

        servir = uvicorn.run
    servir(app, host="0.0.0.0" if args.rede else "127.0.0.1", port=args.porta)
    return 0


def _baixar(args) -> int:
    """Sem --confirmar, só mostra o que seria baixado e o aviso de direitos; nada é gravado."""
    try:
        if not args.confirmar:
            origem, destino = entrada.consultar(args.url)
            for linha in entrada.resumo(origem, destino):
                print(linha)
            print(entrada.AVISO_DIREITOS)
            print("Nada foi baixado. Se você tem os direitos sobre este vídeo, rode de novo com --confirmar.")
            return 0
        print(entrada.AVISO_DIREITOS)
        video, _ = entrada.baixar(args.url, forcar=args.forcar)
    except (entrada.ErroEntrada, Ocupado) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    print(f"Baixado: {video}")
    print(f"Origem: {entrada.arquivo_de_origem(video)}")
    print(f'Próximo passo: esteira transcrever "{video}" --quadro <quadro> --numero <n> --convidado <nome>')
    return 0


CODIGOS_DO_FAZER = {"pronto": 0, "esperando": 3}


def _fazer(args) -> int:
    """Do link ao corte pronto. Não publica, não aprova e só baixa ou gasta o que o clipline.toml autorizou."""
    from esteira import aviso, fazer, motor

    if args.fotos_livres and not args.confirmar:
        print("Baixar as fotos é decisão do dono do canal: use o botão do painel, ou rode você mesmo com --confirmar.", file=sys.stderr)
        return 2
    ajustes = config.atual()
    escolhido = motor.Motor(motor.escolher(args.motor or "", ajustes.auto_motor), args.modelo or ajustes.auto_modelo)
    opcoes = fazer.Opcoes(args.quadro or "", args.numero, args.convidado or "", args.quantos, args.pessoas, args.fotos_livres,
                          sobre=args.sobre, mais=args.mais, estilo=args.estilo or "", formato=args.formato or "")
    avisar = (lambda texto: print(texto, file=sys.stderr, flush=True)) if args.json else (lambda texto: print(texto, flush=True))
    comecou = time.monotonic()
    resultado = fazer.fazer(args.alvo, escolhido, opcoes, avisar=avisar)
    aviso.do_fazer(resultado, comecou)
    if args.json:
        print(json.dumps({
            "estado": resultado.estado, "mensagem": resultado.mensagem,
            "pasta": str(resultado.pasta) if resultado.pasta else None, "cortes": resultado.cortes,
            "perguntas": [_como_dado(p) for p in resultado.pedidos],
        }, ensure_ascii=False, indent=2))
        return CODIGOS_DO_FAZER.get(resultado.estado, 1)
    _mostrar_resultado(resultado)
    return CODIGOS_DO_FAZER.get(resultado.estado, 1)


def _traduzir(args) -> int:
    """A legenda dos cortes prontos em outro idioma. O corte.mp4 não muda."""
    from esteira import motor, traduzir

    pasta = garantir_escrita(Path(args.pasta))
    padrao = config.atual()
    escolhido = motor.Motor(motor.escolher(args.motor or "", padrao.auto_motor), args.modelo or padrao.auto_modelo)
    avisar = (lambda texto: print(texto, file=sys.stderr, flush=True)) if args.json else (lambda texto: print(texto, flush=True))
    try:
        r = traduzir.traduzir(pasta, args.para, escolhido, {args.numero} if args.numero else None, args.video, avisar)
    except traduzir.ErroTraducao as erro:
        r = traduzir.Resultado("erro", str(erro))
    if args.json:
        print(json.dumps({
            "estado": r.estado, "mensagem": r.mensagem, "pasta": str(pasta), "arquivos": [str(a) for a in r.arquivos], "avisos": r.avisos,
            "perguntas": [{"pedido": str(p.pedido), "resposta": str(p.resposta)} for p in r.pedidos],
        }, ensure_ascii=False, indent=2))
        return CODIGOS_DO_FAZER.get(r.estado, 1)
    if r.estado == "erro":
        print(f"Erro: {r.mensagem}", file=sys.stderr)
        return 1
    print(r.mensagem)
    for linha in [*(f"  {a}" for a in r.arquivos), *(f"  {a}" for a in r.avisos)]:
        print(linha)
    for p in r.pedidos:
        print(f"  {p.pedido}\n    -> {p.resposta.name}")
    if r.pedidos:
        print("Depois rode de novo o mesmo comando.")
    return CODIGOS_DO_FAZER.get(r.estado, 1)


def _pacote(args) -> int:
    from esteira import pacote

    return pacote.do_terminal(args)


def _procurar(args) -> int:
    from esteira import procurar

    return procurar.do_terminal(args)


def _separar(args) -> int:
    from esteira import separar

    return separar.do_terminal(args)


def _exemplo(args) -> int:
    from esteira import exemplo

    return exemplo.do_terminal(args)


def _limpar(args) -> int:
    from esteira import espaco

    return espaco.do_terminal(args)


def _sons(args) -> int:
    from esteira import eventos

    return eventos.do_terminal(args)


def _parecidas(args) -> int:
    from esteira import parecidas

    return parecidas.do_terminal(args)


def _kit(args) -> int:
    from esteira import kit

    return kit.do_terminal(args)


def _refazer(args) -> int:
    """Muda um corte que o `fazer` deixou pronto. O que a pessoa já mudou, aprovou ou agendou fica como está."""
    from esteira import ajustes, motor, mudar_visual
    from esteira.cortar import pasta_do_corte
    from esteira.fluxo_imagens import chave_momento

    pasta = garantir_escrita(Path(args.pasta))
    padrao = config.atual()
    pedido = args.pedido
    if pedido is None:
        fotos = dict(par.split("=", 1) for par in args.foto or [] if "=" in par)
        corte = next((c for c in ler_aprovados(pasta) if c.numero == args.numero), None)
        momentos = ajustes._momentos(pasta_do_corte(pasta, corte)) if corte else []
        visual = {"estilo": args.estilo, "tamanho": args.legenda_tamanho, "altura": args.legenda_altura,
                  "gancho": False if args.sem_gancho else True if args.gancho else None, "gancho_texto": args.gancho,
                  "formato": args.formato}
        try:
            pedido = ajustes.ler_ajuste(
                {"inicio": args.inicio, "fim": args.fim, "clima": args.clima, "volume_db": args.volume,
                 "sem_imagens": args.sem_imagens, "tirar_imagens": args.tirar_imagem, "trocar_fotos": fotos,
                 "visual": {c: v for c, v in visual.items() if v is not None},
                 "tirar_frases": args.tirar, "devolver_frases": args.devolver},
                {chave_momento(m) for m in momentos})
            if problemas := mudar_visual.problemas_no_corte(pasta, args.numero, pedido.visual):
                raise ajustes.ErroAjuste("; ".join(problemas))
        except ajustes.ErroAjuste as erro:
            print(f"Erro: {erro}", file=sys.stderr)
            return 1
        escolhido = motor.Motor("sessao")  # sem texto livre, só a escolha de uma foto nova pergunta algo
    elif entendido := ajustes.sem_agente(pasta, args.numero, pedido):
        pedido, escolhido = entendido, motor.Motor("sessao")
    if isinstance(pedido, str) or pedido.trocar_fotos:
        escolhido = motor.Motor(motor.escolher(args.motor or "", padrao.auto_motor), args.modelo or padrao.auto_modelo)
    avisar = (lambda texto: print(texto, file=sys.stderr, flush=True)) if args.json else (lambda texto: print(texto, flush=True))
    resultado = ajustes.aplicar(pasta, args.numero, pedido, escolhido, avisar=avisar)
    if args.json:
        print(json.dumps({
            "estado": resultado.estado, "mensagem": resultado.mensagem, "pasta": str(pasta), "avisos": resultado.avisos,
            "perguntas": [_como_dado(p) for p in resultado.pedidos],
        }, ensure_ascii=False, indent=2))
        return CODIGOS_DO_FAZER.get(resultado.estado, 1)
    for aviso in resultado.avisos:
        print(f"  {aviso}")
    if resultado.estado == "erro":
        print(f"Erro: {resultado.mensagem}", file=sys.stderr)
        return 1
    print(resultado.mensagem)
    for p in resultado.pedidos:
        print(f"  {p.pedido}\n    -> {p.resposta.name}\nDepois rode de novo o mesmo comando.")
    return CODIGOS_DO_FAZER[resultado.estado]


def _estilos(args) -> int:
    """Os estilos prontos: a lista ou, com --amostra, como cada um fica num corte de verdade."""
    from esteira import amostra

    if args.amostra is None:
        estilos, avisos = amostra.listar(), amostra.presas()
        if args.json:
            print(json.dumps({"estilos": estilos, "avisos": avisos}, ensure_ascii=False, indent=2))
            return 0
        for e in estilos:
            print(f"{'*' if e['ativo'] else ' '} {e['nome']:<9} {e['descricao']}")
        print("\nPara todos os cortes, escreva no clipline.toml:\n  [visual]\n  estilo = \"podcast\"", *avisos, sep="\n")
        return 0
    pasta = garantir_escrita(Path(args.amostra))
    try:
        feita = amostra.gerar(pasta, args.numero, [args.estilo] if args.estilo else tuple(ESTILOS),
                              avisar=lambda texto: print(texto, file=sys.stderr))
    except (ErroMidia, OSError, ValueError, KeyError, TypeError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"folha": str(feita.folha) if feita.folha else None,
                          "videos": {n: str(v) for n, v in feita.videos.items()}}, ensure_ascii=False, indent=2))
    else:
        print(*([feita.folha] if feita.folha else []), *feita.videos.values(), sep="\n")
    return 0


def _conferir_corte(args) -> int:
    """Confere os cortes prontos. Só lê o corte: grava o relatório e a folha de quadros em trabalho/."""
    from esteira import conferencia

    pasta = garantir_escrita(Path(args.pasta))
    cortes = [c for c in ler_aprovados(pasta) if args.numero in (None, c.numero)]
    if not cortes:
        print("Erro: nenhum corte para conferir", file=sys.stderr)
        return 1
    ouvir = None if args.sem_ouvir else conferencia._ouvir
    relatorios, erros = [], []
    for c in cortes:
        try:
            relatorios.append((c, conferencia.conferir_corte(pasta, c.numero, ouvir=ouvir)))
        except (OSError, ValueError, KeyError, TypeError) as erro:
            erros.append(f"Corte {c.numero}: {erro}")
    if args.json:
        print(json.dumps({"cortes": [conferencia.como_dict(r) for _, r in relatorios], "erros": erros}, ensure_ascii=False, indent=2))
    else:
        print("\n\n".join([conferencia.texto_do_relatorio(r, c.titulo) for c, r in relatorios] + erros))
    return 0 if relatorios and not erros and all(r.aprovado for _, r in relatorios) else 1


def _capa(args) -> int:
    """Separa os melhores quadros de cada corte. A escolha só vai para as redes depois que o dono aprova o resumo."""
    from esteira import capa

    pasta = garantir_escrita(Path(args.pasta))
    cortes = [c for c in ler_aprovados(pasta) if args.numero in (None, c.numero)]
    if not cortes or (args.escolher is not None and args.numero is None):
        print("Erro: diga o corte com --numero" if cortes else "Erro: nenhum corte com esse número", file=sys.stderr)
        return 1
    saida, erros = [], []
    for c in cortes:
        destino = pasta_do_corte(pasta, c)
        try:
            dados = capa.garantir(destino)
            if args.escolher is not None:
                dados = capa.escolher(destino, args.escolher or None)
        except (ErroMidia, OSError, ValueError) as erro:
            erros.append(f"Corte {c.numero}: {erro}")
            continue
        saida.append({"numero": c.numero, "pasta": str(destino / TRABALHO / capa.PASTA), "escolhida": dados["escolhida"], "capas": dados["capas"]})
    if args.json:
        print(json.dumps({"cortes": saida, "erros": erros}, ensure_ascii=False, indent=2))
        return 1 if erros else 0
    for corte in saida:
        print(f"Corte {corte['numero']}: {corte['pasta']}")
        for k in corte["capas"]:
            marca = "  escolhida" if k["numero"] == corte["escolhida"] else ""
            print(f"  {k['numero']}. {k['arquivo']}  {k['tempo_ms'] / 1000:.1f} s  nota {k['nota']:.2f}  olhos: {k['olhos']}{marca}")
    if erros:
        print("\n".join(erros), file=sys.stderr)
    return 1 if erros else 0


def _aprender_estilo(args) -> int:
    """Mede os vídeos publicados do canal e grava Contexto/estilo-medido.md, com a proposta de clipline.toml."""
    from esteira import estilo
    from esteira.cortar import CORTE_MP4, TRABALHO, pasta_do_corte
    from esteira.receita import duracao_principal, ler_receita
    from esteira.tela import do_corte

    cortes = []
    for pasta in args.cortes or []:
        for c in ler_aprovados(Path(pasta)):
            destino = pasta_do_corte(Path(pasta), c)
            if not do_corte(destino).em_pe:  # as medidas são as de um Short: num vídeo deitado elas não se comparam
                print(f"Corte {c.numero} fica fora da comparação: não é 9:16")
            elif (destino / CORTE_MP4).is_file():
                cortes.append((destino / CORTE_MP4, duracao_principal(ler_receita(destino / TRABALHO))))
    try:
        medido, arquivo = estilo.aprender(args.alvo, cortes, args.quantos or 0)
    except entrada.ErroEntrada as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    print(f"\n{len(medido.medidas)} vídeos medidos. Resultado: {arquivo}")
    for secao, chave, valor, porque in estilo.proposta(medido, config.atual()):
        print(f"  proposta: [{secao}] {chave} = {valor}  ({porque})")
    print("O clipline.toml é seu: as mudanças só valem quando você as escrever lá.")
    return 0


def _como_dado(pendente) -> dict:
    motivo = {"motivo": pendente.motivo} if pendente.motivo else {}
    return {"pedido": str(pendente.pedido), "resposta": str(pendente.resposta), **motivo}


def _mostrar_resultado(resultado) -> None:
    print()
    for numero, corte in sorted(resultado.cortes.items()):
        estado = "precisa de revisão" if corte.get("revisao") and corte["estado"] == "pronto" else corte["estado"]
        print(f"{numero:02d} {corte['titulo']}: {estado}")
        for aviso in corte["avisos"]:
            print(f"     {aviso}")
    if resultado.estado not in CODIGOS_DO_FAZER:
        print(resultado.mensagem, file=sys.stderr)
        return
    print(resultado.mensagem)
    if resultado.pedidos:
        print("Para cada pergunta, leia o pedido e grave só o JSON pedido no arquivo de resposta:")
        for p in resultado.pedidos:
            print(f"  {p.pedido}\n    -> {p.resposta.name}")
        print(f'Depois rode de novo: esteira fazer "{resultado.pasta}"')
        return
    print(f"Pasta: {resultado.pasta}")
    print("Nada foi publicado. Veja os cortes no painel: esteira painel")


def _erro_de_configuracao() -> str | None:
    """clipline.toml quebrado: melhor parar do que rodar com as pastas ou a identidade erradas."""
    if caminhos.ERRO_CONFIG:
        return caminhos.ERRO_CONFIG
    try:
        config.atual()
    except config.ErroConfig as erro:
        return str(erro)
    return None


# --- agente: servidor MCP e revisão visual por IA ---------------------------------------------------------


def _resultados(args) -> int:
    """Quanto cada corte publicado rendeu. Só lê a lista pública do canal; não baixa vídeo nem entra em conta."""
    from esteira import resultados

    canal = args.canal or next(iter(config.atual().auto_canais), "")
    if not canal:
        print("Erro: diga o canal: clipline resultados https://www.youtube.com/@seucanal (ou ponha o ID dele em [automatico] "
              "canais, no clipline.toml)", file=sys.stderr)
        return 1
    try:
        achados = resultados.atualizar(Path(args.cortes).resolve() if args.cortes else CORTES, canal)
    except entrada.ErroEntrada as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    print(resultados.texto(achados))
    return 0


def _mcp(args) -> int:
    try:
        from esteira import mcp_servidor
        import mcp  # noqa: F401
    except ImportError:
        print('O servidor MCP precisa do pacote mcp: rode ".venv\\Scripts\\python.exe -m pip install -e .[mcp]"',
              file=sys.stderr)
        return 1
    if args.configuracao:
        from esteira.mcp_producao import configuracao, configuracao_do_codex

        print(configuracao_do_codex(sys.executable) if args.configuracao == "codex"
              else json.dumps(configuracao(sys.executable), ensure_ascii=False, indent=2))
        return 0
    sys.stderr.reconfigure(encoding="utf-8")  # o log do servidor (stderr) vai para o cliente MCP, que lê UTF-8
    mcp_servidor.rodar(Path(args.cortes).resolve() if args.cortes else CORTES)
    return 0


def _revisao_visual(args) -> int:
    from esteira import config, revisao_visual

    pasta = garantir_escrita(Path(args.pasta))
    numeros = set(args.numero) if args.numero else None
    plano = revisao_visual.planejar(pasta, numeros, config.atual().ia_modelo_revisao, args.quadros)
    print(revisao_visual.texto_do_resumo(plano))
    if not args.confirmar:
        print("\nNada foi enviado. Para pedir a revisão, rode de novo com --confirmar.")
        return 0
    if not plano.pendentes:
        print(f"Nada a revisar. Relatório em {revisao_visual.escrever_relatorio(pasta)}")
        return 0
    resultados = revisao_visual.revisar(pasta, plano, agente.cliente_anthropic(), progresso=print)
    codigo = _imprimir(resultados)
    print(f"Relatório em {pasta / revisao_visual.ARQUIVO}")
    return codigo


def _registrar_agente(comandos) -> None:
    c = comandos.add_parser("resultados", help="quanto cada corte publicado rendeu, e o que isso ensina para a próxima escolha")
    c.add_argument("canal", nargs="?", help="link do canal; sem ele, o primeiro de [automatico] canais")
    c.add_argument("--cortes", help="pasta dos episódios (padrão: ../2 - Cortes)")
    c.set_defaults(funcao=_resultados)

    c = comandos.add_parser("mcp", help="servidor MCP (stdio): a esteira como ferramentas para o agente, sem shell")
    c.add_argument("--cortes", help="pasta dos episódios (padrão: ../2 - Cortes)")
    c.add_argument("--configuracao", nargs="?", const="claude", choices=("claude", "codex"),
                   help="mostra o bloco para colar na configuração do Claude (padrão) ou do Codex, e sai")
    c.set_defaults(funcao=_mcp)

    c = comandos.add_parser("revisao-visual", help="quadros de cada corte.mp4 revisados por IA (revisao-visual.md)")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, action="append")
    c.add_argument("--quadros", type=int, choices=[4, 5, 6], default=5, help="quadros por corte")
    c.add_argument("--confirmar", action="store_true", help="manda os quadros ao modelo (gasta; ato do dono)")
    c.set_defaults(funcao=_revisao_visual)


def criar_parser() -> argparse.ArgumentParser:
    parser = SemAbreviar(prog="esteira")
    comandos = parser.add_subparsers(required=True)

    c = comandos.add_parser("transcrever")
    c.add_argument("video")
    c.add_argument("--quadro", required=True)
    c.add_argument("--numero", type=int, required=True)
    c.add_argument("--convidado", required=True)
    c.add_argument("--forcar", action="store_true")
    c.add_argument("--dispositivo", choices=["auto", "cuda", "cpu"], default="auto",
                   help="auto: GPU NVIDIA se houver, senão CPU (mais lenta)")
    c.set_defaults(funcao=_transcrever)

    c = comandos.add_parser("vozes")
    c.add_argument("video")
    c.add_argument("pasta")
    c.add_argument("--pessoas", type=_positivo, help="quantas falam no vídeo (sem isso, a esteira conta; com o "
                   "pyannote, 3)")
    c.add_argument("--forcar", action="store_true")
    c.add_argument("--dispositivo", choices=["auto", "cuda", "cpu"], default="auto",
                   help="auto: GPU NVIDIA se houver, senão CPU (mais lenta)")
    c.set_defaults(funcao=_vozes)

    c = comandos.add_parser("validar", help="confere os arquivos do agente e os tempos dos cortes")
    c.add_argument("pasta")
    c.add_argument("--json", action="store_true", help="resposta em JSON")
    c.set_defaults(funcao=_validar)

    c = comandos.add_parser("trecho", help="palavras, tempos e quem fala de um intervalo do episódio")
    c.add_argument("pasta")
    c.add_argument("--de", type=float, required=True, help="segundos do episódio")
    c.add_argument("--ate", type=float, required=True)
    c.add_argument("--margem", type=float, default=5.0, help="segundos antes e depois (marcados com ~)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_trecho)

    c = comandos.add_parser("status", help="em que etapa está cada corte e qual o próximo passo")
    c.add_argument("pasta", nargs="?")
    c.add_argument("--json", action="store_true")
    c.add_argument("--regras", action="store_true", help="só a marca das regras de Contexto/ (vai na origem)")
    c.set_defaults(funcao=_status)

    c = comandos.add_parser("sugerir-cortes", help="o Claude propõe os cortes sem sessão interativa (aprovados.proposta.json)")
    c.add_argument("pasta")
    c.add_argument("--modelo", help="modelo do Claude Code (padrão: o configurado nele)")
    c.set_defaults(funcao=_sugerir_cortes)

    c = comandos.add_parser("aprendizado", help="compara a proposta do Claude com o aprovados.json final")
    c.add_argument("pasta")
    c.set_defaults(funcao=_aprendizado)

    c = comandos.add_parser("doctor", help="confere ffmpeg, GPU, modelos, chaves, pastas e build do painel")
    c.add_argument("--json", action="store_true")
    c.add_argument("--so-faltas", action="store_true", help="só o que impede de fazer cortes, sem avisos nem opcionais")
    c.set_defaults(funcao=_doctor)

    c = comandos.add_parser("preparar", help="sem pasta: baixa o que falta no computador; com a pasta de um episódio: "
                            "enquadra, tira as pausas e legenda os cortes")
    c.add_argument("pasta", nargs="?", help="pasta do episódio (sem ela, prepara o computador)")
    c.add_argument("--numero", type=int, action="append")
    c.add_argument("--forcar", action="store_true")
    c.add_argument("--sim", action="store_true", help="computador: baixa sem perguntar")
    c.add_argument("--essencial", action="store_true", help="computador: sem os opcionais (músicas, bibliotecas da placa e modelo de texto)")
    c.add_argument("--faltas", action="store_true", help="computador: só diz, numa frase, o que ainda falta baixar")
    c.set_defaults(funcao=_preparar)

    c = comandos.add_parser("imagens")
    c.add_argument("acao", choices=["buscar", "resumo", "sugerir", "conectar", "gerar"])
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, action="append")
    c.add_argument("--confirmar", action="store_true")
    c.set_defaults(funcao=_imagens)

    c = comandos.add_parser("montar")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, action="append")
    c.add_argument("--forcar", action="store_true")
    c.add_argument("--sem-imagens", action="store_true")
    c.set_defaults(funcao=_montar)

    c = comandos.add_parser("musica")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, action="append")
    c.set_defaults(funcao=_musica)

    c = comandos.add_parser("planos")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, action="append")
    c.add_argument("--forcar", action="store_true")
    c.add_argument("--religar", action="store_true", help="recalcula a ligação voz/pessoa (implica --forcar)")
    c.set_defaults(funcao=_planos)

    c = comandos.add_parser("revisao")
    c.add_argument("pasta")
    c.set_defaults(funcao=_revisao)

    c = comandos.add_parser("cartao")
    c.add_argument("--manchete", required=True)
    c.add_argument("--veiculo", required=True)
    c.add_argument("--data", required=True)
    c.add_argument("--saida", required=True)
    c.set_defaults(funcao=_cartao)

    c = comandos.add_parser("musicas")
    c.add_argument("acao", choices=["propor", "baixar"])
    c.add_argument("--forcar", action="store_true")
    c.set_defaults(funcao=_musicas)

    c = comandos.add_parser("painel")
    c.add_argument("acao", nargs="?", choices=["codigo"])
    c.add_argument("--rede", action="store_true")
    c.add_argument("--porta", type=_positivo, default=8765)
    c.add_argument("--cortes")
    c.set_defaults(funcao=_painel)

    c = comandos.add_parser("baixar", help="baixa um vídeo por link (yt-dlp) para a pasta 0 - Entrada")
    c.add_argument("url")
    c.add_argument("--confirmar", action="store_true", help="baixa de fato (sem ele, só mostra o resumo)")
    c.add_argument("--forcar", action="store_true", help="baixa de novo um vídeo que já está na pasta")
    c.set_defaults(funcao=_baixar)

    c = comandos.add_parser("fazer", help="do link (ou arquivo) aos cortes prontos, sem perguntar nada no caminho")
    c.add_argument("alvo", help="link, arquivo de vídeo ou pasta de um episódio (continua de onde parou)")
    c.add_argument("--quadro", help="nome do quadro (padrão: o de [automatico] quadro)")
    c.add_argument("--numero", type=_positivo, help="número do episódio (padrão: o próximo do quadro)")
    c.add_argument("--convidado", help="quem ou o que dá nome à pasta (padrão: o título do vídeo)")
    conta = c.add_mutually_exclusive_group()
    conta.add_argument("--quantos", type=_positivo, help="quantos cortes (padrão: 8 a 10)")
    conta.add_argument("--mais", type=_positivo, metavar="N",
                       help="mais N cortes num episódio que já tem os dele; os que existem não mudam")
    c.add_argument("--estilo", choices=list(ESTILOS), help="a aparência dos cortes deste episódio (padrão: a do canal)")
    c.add_argument("--formato", type=_formato, metavar="L:A",
                   help="o tamanho dos cortes deste episódio: 9:16, 16:9, 1:1 ou 4:5 (padrão: o de [video] formato)")
    c.add_argument("--sobre", metavar="ASSUNTO", help='só trechos sobre isto: "impostos e pão" ("" volta aos melhores trechos)')
    c.add_argument("--pessoas", type=_positivo, help="quantas falam no vídeo (sem isso, a esteira conta; com o "
                   "pyannote, 3)")
    c.add_argument("--motor", choices=["claude", "codex", "sessao"],
                   help="quem escolhe os trechos, as imagens e os textos (padrão: o que houver)")
    c.add_argument("--modelo", help="modelo do motor")
    c.add_argument("--fotos-livres", action="store_true",
                   help="só o dono: baixa nesta rodada as fotos escolhidas, com licença livre e crédito (exige --confirmar)")
    c.add_argument("--confirmar", action="store_true", help="só o dono: confirma o --fotos-livres")
    c.add_argument("--json", action="store_true", help="resposta em JSON; o andamento vai para o stderr")
    c.set_defaults(funcao=_fazer)

    c = comandos.add_parser("refazer", help="muda um corte que o fazer deixou pronto (trecho, música, imagens, aparência, textos)")
    c.add_argument("pasta")
    c.add_argument("pedido", nargs="?", help='em texto livre: "mais curto e sem a foto do porto"')
    c.add_argument("--numero", type=_positivo, required=True)
    c.add_argument("--inicio", type=float, help="novo começo, em segundos do episódio (vai para a frase mais próxima)")
    c.add_argument("--fim", type=float)
    c.add_argument("--clima", help="outra música, deste clima")
    c.add_argument("--volume", type=float, help="volume da música em dB (-30 a -18)")
    c.add_argument("--tirar", action="append", metavar="FRASE",
                   help='tira do meio uma frase inteira, como foi dita (repita para mais de uma): "a frase"')
    c.add_argument("--devolver", action="append", metavar="FRASE", help='traz de volta uma frase tirada, ou "tudo"')
    c.add_argument("--tirar-imagem", action="append", metavar="CHAVE", help="ex.: 0012-porto (ver imagens-sugeridas/)")
    c.add_argument("--sem-imagens", action="store_true")
    c.add_argument("--foto", action="append", metavar="CHAVE=BUSCA", help="procura outra foto para esse momento")
    c.add_argument("--json", action="store_true")
    c.add_argument("--estilo", choices=list(ESTILOS), help="a aparência deste corte (veja com o comando estilos)")
    c.add_argument("--formato", type=_formato, metavar="L:A",
                   help="refaz o corte em 9:16, 16:9, 1:1 ou 4:5, com o enquadramento e a legenda desse tamanho")
    c.add_argument("--legenda-tamanho", type=int, metavar="POR_CENTO", help="70 a 140; 100 é o tamanho do estilo")
    c.add_argument("--legenda-altura", type=int, metavar="PIXELS", help="onde a legenda começa, do topo (de 1920 no 9:16)")
    c.add_argument("--gancho", metavar="FRASE", help="a frase escrita na tela nos primeiros segundos (até 60 letras)")
    c.add_argument("--sem-gancho", action="store_true")
    c.add_argument("--motor", choices=["claude", "codex", "sessao"])
    c.add_argument("--modelo")
    c.set_defaults(funcao=_refazer)

    c = comandos.add_parser("traduzir", help="a legenda dos cortes prontos em outro idioma: um .srt para subir na rede ou, com --video, na tela")
    c.add_argument("pasta")
    c.add_argument("--para", required=True, metavar="IDIOMA", help="o código do idioma: en, es, fr, it, de...")
    c.add_argument("--numero", type=_positivo, help="só este corte")
    c.add_argument("--video", action="store_true", help="monta também o corte.IDIOMA.mp4; o corte.mp4 não muda")
    c.add_argument("--json", action="store_true", help="resposta em JSON; o andamento vai para o stderr")
    c.add_argument("--motor", choices=["claude", "codex", "sessao"])
    c.add_argument("--modelo")
    c.set_defaults(funcao=_traduzir)

    c = comandos.add_parser("pacote", help="os cortes prontos para postar à mão: uma pasta por corte, com vídeo, capa e o texto de cada rede")
    c.add_argument("pasta")
    c.add_argument("--numero", type=_positivo, help="só este corte")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_pacote)

    c = comandos.add_parser("procurar", help="em que episódio e segundo alguém disse isso, e se já virou corte")
    c.add_argument("texto", nargs="+", help='as palavras, na ordem; "impost*" vale para as variações')
    c.add_argument("--episodio", help="só nos episódios com isto no nome")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_procurar)

    c = comandos.add_parser("separar", help="a voz de um lado e a música do outro, de um vídeo ou som já misturado")
    c.add_argument("arquivo")
    c.add_argument("--para", help="em que pasta gravar; sem isto, em sons-separados, dentro da pasta do Estúdio")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_separar)

    c = comandos.add_parser("exemplo", help="faz um vídeo curto sem precisar de arquivo nenhum: é o jeito de ver o Clipline funcionando")
    c.add_argument("--idioma", choices=["pt", "en"], default="pt")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_exemplo)

    c = comandos.add_parser("limpar", help="quanto espaço os arquivos que nascem de novo ocupam, e como liberar")
    c.add_argument("--confirmar", action="store_true", help="apaga; sem isto, só mostra")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_limpar)

    c = comandos.add_parser("sons", help="onde há risada, aplauso, grito e música num vídeo ou som")
    c.add_argument("arquivo")
    c.add_argument("--tipo", choices=["risada", "aplauso", "grito", "musica"], help="só este som")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_sons)

    c = comandos.add_parser("parecidas", help="as fotos e os vídeos de uma pasta, ou os momentos de um vídeo, mais parecidos com o que você descrever")
    c.add_argument("alvo", help='o caminho de uma imagem, ou palavras: "rua cheia à noite"')
    c.add_argument("pasta", help="a pasta onde procurar, ou um vídeo: aí vêm os momentos dele")
    c.add_argument("--quantas", type=_positivo, default=10)
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_parecidas)

    c = comandos.add_parser("kit", help="títulos, descrição, capítulos, frases e carrossel do episódio inteiro, a partir da fala")
    c.add_argument("pasta")
    c.add_argument("--json", action="store_true")
    c.add_argument("--motor", choices=["claude", "codex", "sessao"])
    c.add_argument("--modelo")
    c.set_defaults(funcao=_kit)

    c = comandos.add_parser("estilos", help="os estilos prontos de legenda e gancho, e uma amostra de cada um no seu vídeo")
    c.add_argument("--amostra", metavar="PASTA", help="a pasta de um episódio ou de um corte já preparado")
    c.add_argument("--numero", type=_positivo, help="qual corte do episódio (sem isto, o primeiro preparado)")
    c.add_argument("--estilo", choices=list(ESTILOS), help="só este, num vídeo de 4 segundos")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_estilos)

    c = comandos.add_parser("conferir-corte", help="confere os cortes prontos: formato, som, rosto, legenda, fala e créditos")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, help="só este corte")
    c.add_argument("--sem-ouvir", action="store_true", help="não transcreve o corte de novo (mais rápido)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_conferir_corte)

    c = comandos.add_parser("capa", help="separa os três melhores quadros de cada corte para a capa")
    c.add_argument("pasta")
    c.add_argument("--numero", type=int, help="só este corte")
    c.add_argument("--escolher", type=int, metavar="N", help="a capa que o dono quer (1 a 3); 0 desfaz a escolha")
    c.add_argument("--json", action="store_true")
    c.set_defaults(funcao=_capa)

    c = comandos.add_parser("aprender-estilo", help="mede os Shorts publicados do canal e compara com os cortes da esteira")
    c.add_argument("alvo", help="link do canal (ou da aba Shorts), ou uma pasta com os vídeos")
    c.add_argument("--quantos", type=int, help="só os N mais recentes")
    c.add_argument("--cortes", action="append", metavar="EPISODIO", help="pasta de um episódio com cortes prontos, para comparar; pode repetir")
    c.set_defaults(funcao=_aprender_estilo)

    publicar.registrar(comandos)
    canal.registrar(comandos)
    vigia_comandos.registrar(comandos)
    estudio_comandos.registrar(comandos)
    _registrar_agente(comandos)
    return parser


def principal(argv: list[str] | None = None) -> int:
    for saida in (sys.stdout, sys.stderr):  # os erros também: quem lê é um agente, o painel ou o instalador
        saida.reconfigure(encoding="utf-8")
    args = criar_parser().parse_args(argv)
    do_computador = args.funcao in (_doctor, canal.executar) or (args.funcao is _preparar and args.pasta is None)
    erro_config = None if do_computador else _erro_de_configuracao()
    if erro_config:  # doctor mostra o erro; init cria as pastas mesmo assim
        print(f"Erro: {erro_config}. Corrija o clipline.toml (clipline doctor mostra o que está em uso).",
              file=sys.stderr)
        return 1
    try:
        return args.funcao(args)
    except (ErroMidia, ErroBusca, FileExistsError, EscritaProibida, ErroAgendar, ErroPost, ErroConexao, ErroRede, ErroImagem,
            contrato.ErroContrato, agente.ErroAgente) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    except FileNotFoundError as erro:
        print(f"Erro: arquivo não encontrado: {erro.filename or erro}. Rode esteira status para ver a etapa que falta.",
              file=sys.stderr)
        return 1
    except json.JSONDecodeError as erro:
        print(f"Erro: JSON inválido (linha {erro.lineno}, coluna {erro.colno}): {erro.msg}. Rode esteira validar.",
              file=sys.stderr)
        return 1
    except (KeyError, TypeError) as erro:
        print(f"Erro: arquivo fora do formato ({type(erro).__name__}: {erro}). Rode esteira validar para ver o campo.",
              file=sys.stderr)
        return 1
