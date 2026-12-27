import copy
import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

from PIL import Image, ImageOps

from esteira import caminhos, config, fala, foto_em_cima, rede, servicos as modulo_servicos, tela as telas, wikimedia
from esteira.cartao import gerar_cartao, linha_fonte
from esteira.cortar import IMAGENS_SUGERIDAS, TRABALHO, ler_aprovados, pasta_de_trabalho, pasta_do_corte
from esteira.episodio import slug
from esteira.escolha import SEM_IMAGEM
from esteira.folhas import montar_folha, montar_quadros
from esteira.imagens import MAIOR_DOWNLOAD, Caixa, prefixo_tempo, preparar_foto, recorte_do_assunto
from esteira.modelos import Corte
from esteira.pedidos import (
    ARQUIVO, Momento, ajustar_tempos, gravar_pedidos, ler_pedidos, rotulo_momento, tempo_texto, validar_escolhas,
    validar_pedidos,
)
from esteira.procura import Achado, ProcuraConferida, detector_de_rostos, em_rodadas, procurar_pelo_texto
from esteira.receita import NOME_ARQUIVO, duracao_principal, ler_receita
from esteira.servicos import PRAZO_CONFERIDA, Servicos
from esteira.wikimedia import Consulta

SUGERIDAS = "sugeridas.json"
CREDITOS = "creditos.json"
FOTOS_BAIXADAS = "fotos"  # em trabalho/: as fotos como vieram, para a tela dividida e os formatos que não são 9:16
IA_ORIGINAIS = "ia"  # em trabalho/: as imagens de IA como vieram, nos cortes que não são 9:16
CAMPOS_CREDITO = ("autor", "licenca", "pagina", "titulo")
GUIA = "guia.md"
IA = "ia.json"
LARGURA_DO_RECORTE = 1000  # com menos pixels que isto no recorte, baixa a versão maior da foto
EXTENSOES_GERADAS = {".jpg", ".png"}
TIPOS_GUIA = {"foto": "foto", "noticia": "notícia", "ia": "IA"}
ERRO_SEM_MONTAGEM = f"erro: {NOME_ARQUIVO} não encontrado, rode preparar"
ERRO_SEM_RESUMO = "erro: rode imagens resumo"
LEMBRETES = """# Imagens sugeridas

A esteira já põe no corte.mp4 a imagem marcada de cada momento. Este guia serve para quem for editar no CapCut.

- Cada imagem fica de 2 a 5 s na tela.
- Entrada e saída em corte seco, sem transição.
- Zoom lento de cerca de 8% enquanto a imagem está na tela.
- A imagem cobre a legenda enquanto aparece.
- Se usar imagem de IA, avise na publicação.
"""


class ErroBusca(Exception):
    pass


def cortes_com_pedidos(pasta: Path, numeros: set[int] | None) -> list[tuple[Corte, Path]]:
    cortes = []
    for corte in ler_aprovados(pasta):
        if numeros is not None and corte.numero not in numeros:
            continue
        destino = pasta_do_corte(pasta, corte)
        if (destino / TRABALHO / ARQUIVO).exists():
            cortes.append((corte, destino))
    return cortes


def _carregar(destino: Path, pessoas: list[str], painel: bool = False) -> tuple[list[Momento], float] | str:
    """`painel`: as mensagens nomeiam o momento como o cartão do painel (tempo e nome)."""
    trabalho = destino / TRABALHO
    if not (trabalho / NOME_ARQUIVO).exists():
        return ERRO_SEM_MONTAGEM
    try:
        duracao = duracao_principal(ler_receita(trabalho))
        momentos = ler_pedidos(trabalho)
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return f"erro: {erro}"
    erros = validar_pedidos(momentos, duracao, pessoas, painel)
    if erros:
        return f"erro: {'; '.join(erros)}"
    return momentos, duracao


def _resultado(alertas: list[str]) -> str:
    return f"ok com alertas: {'; '.join(alertas)}" if alertas else "ok"


def falta_buscar(m: Momento) -> bool:
    return m.tipo == "foto" and not m.descartar and not m.candidatas


@fala.no_idioma_do_episodio
def buscar_episodio(
    pasta: Path,
    numeros: set[int] | None,
    pessoas: list[str],
    consultar: Consulta | None = None,
    baixar: Callable[[str, Path], None] | None = None,
    so_faltam: bool = False,
    servicos: Servicos | None = None,
) -> dict[int, str]:
    """Procura as fotos de cada momento e monta as folhas. Um serviço ocupado só deixa `pendente` o momento que
    dependia dele. `so_faltam`: não mexe nos momentos que já têm candidatas (nem nas escolhas deles)."""
    resultados: dict[int, str] = {}
    for corte, destino in cortes_com_pedidos(Path(pasta), numeros):
        carregado = _carregar(destino, pessoas)
        if isinstance(carregado, str):
            resultados[corte.numero] = carregado
            continue
        momentos = carregado[0]
        posicoes = [i for i, m in _fotos_ativas(momentos) if not so_faltam or falta_buscar(m)]
        with tempfile.TemporaryDirectory() as temporaria:
            if consultar is None and config.atual().imagens_busca == "conferida":
                do_corte = servicos or modulo_servicos.do_corte(PRAZO_CONFERIDA)
                conferida = ProcuraConferida(do_corte, config.atual().imagens_licencas, detector_de_rostos(),
                                             not telas.do_corte(destino).deitada)
                conferida.preparar([momentos[p - 1] for p in posicoes])

                def procurar(p: int) -> Achado:
                    return conferida(_com_o_que_procurar(momentos[p - 1]), str(p), Path(temporaria))
            else:
                do_corte = servicos or (modulo_servicos.do_corte() if consultar is None else None)
                perguntar, trazer = consultar or do_corte.commons, baixar or do_corte.baixar

                def procurar(p: int) -> Achado:
                    return procurar_pelo_texto(momentos[p - 1], str(p), perguntar, trazer, Path(temporaria))

            achados = em_rodadas(posicoes, procurar, do_corte)
            resultados[corte.numero] = _guardar_achados(corte, destino, momentos, achados)
    return resultados


def _com_o_que_procurar(m: Momento) -> Momento:
    """Um pedido escrito para a busca simples só tem `busca`: vale como o único termo."""
    return m if m.quem or m.o_que or m.buscas else replace(m, buscas=[m.busca])


def _guardar_achados(corte: Corte, destino: Path, momentos: list[Momento], achados: dict[int, Achado]) -> str:
    alertas = []
    for posicao, achado in achados.items():
        m = momentos[posicao - 1]
        recusa = m.motivo if m.rodada else ""  # por que nenhuma da primeira procura serviu
        folha = pasta_de_trabalho(destino) / "candidatas" / f"{corte.numero:02d}-{posicao}.jpg"
        montar_folha(f"Corte {corte.numero:02d} · momento {posicao} · {m.nome}", achado.candidatas, achado.miniaturas, folha)
        m.candidatas = [asdict(replace(c, descricao_inteira="")) for c in achado.candidatas]
        m.escolhas, m.url, m.bytes, m.resumidas, m.motivo = [], [], [], [], ""
        m.pendente, m.vejo, m.combina, m.olhada = achado.pendente, "", "", False
        m.faltou = achado.incompleta if achado.candidatas and config.atual().imagens_busca == "conferida" else ""
        if quem := achado.identidade:
            m.identidade, m.aviso = f"{quem.nome}{f' ({quem.descricao})' if quem.descricao else ''}", quem.aviso
            m.quem = m.quem or (quem.nome if quem.pessoa else "")
            if quem.aviso:
                alertas.append(quem.aviso)
        if config.atual().imagens_busca == "conferida":
            _guardar_miniaturas(folha.parent, folha.stem, achado.miniaturas)
        if recusa and not achado.candidatas:  # quem escolhe já deu a resposta: não há o que esperar do serviço ocupado
            m.pendente, m.motivo = "", recusa
            alertas.append(f"momento {posicao} sem candidata ({recusa.removeprefix(SEM_IMAGEM)})")
        elif m.pendente:
            alertas.append(f"momento {posicao} ficou para depois ({m.pendente})")
        elif not achado.candidatas:
            m.motivo = f"{SEM_IMAGEM}{achado.motivo}" if achado.identidade or m.quem or m.o_que or m.buscas else ""
            alertas.append(f"momento {posicao} sem candidata" + (f" ({achado.motivo})" if m.motivo else ""))
    gravar_pedidos(pasta_de_trabalho(destino), momentos)
    return _resultado(alertas)


MINIATURAS = "miniaturas"


def _guardar_miniaturas(pasta: Path, prefixo: str, miniaturas: list[Path | None]) -> None:
    """Ficam para o último olhar: com elas o quadro pronto aparece antes de qualquer download grande."""
    guardadas = pasta / MINIATURAS
    guardadas.mkdir(parents=True, exist_ok=True)
    for velha in guardadas.glob(f"{prefixo}-*.jpg"):
        velha.unlink(missing_ok=True)
    for k, mini in enumerate(miniaturas, 1):
        if mini is not None:
            shutil.copyfile(mini, guardadas / f"{prefixo}-{k}.jpg")


def recorte_da_foto(m: Momento, candidata: dict) -> Caixa | None:
    """A parte da foto que vai para a tela, com `[imagens] recorte = "assunto"`; None: como sempre."""
    if config.atual().imagens_recorte != "assunto":
        return None
    rostos = [tuple(r) for r in candidata.get("rostos") or []]
    onde = tuple(candidata.get("onde") or ()) or None
    return recorte_do_assunto(candidata.get("largura") or 0, candidata.get("altura") or 0, rostos, onde, bool(m.quem))


def montar_ultimo_olhar(destino: Path, numero: int, momentos: dict[int, Momento]) -> dict[int, Path]:
    """Uma folha por momento com as fotos escolhidas do jeito que vão aparecer, feitas das miniaturas."""
    candidatas, folhas, tela = pasta_de_trabalho(destino) / "candidatas", {}, telas.do_corte(destino)
    with tempfile.TemporaryDirectory() as temporaria:
        for p, m in momentos.items():
            quadros = []
            for escolha in m.escolhas:
                mini = candidatas / MINIATURAS / f"{numero:02d}-{p}-{escolha}.jpg"
                quadro, candidata = Path(temporaria) / f"{p}-{escolha}.jpg", m.candidatas[escolha - 1]
                if _dividida():
                    quadros.append(foto_em_cima.previa(mini, quadro, candidata.get("onde"), tela))
                elif tela.em_pe:
                    quadros.append(preparar_foto(mini, quadro, recorte_da_foto(m, candidata)))
                else:
                    quadros.append(foto_em_cima.encher(mini, "foto", quadro, tela, tela.altura_da_legenda, candidata.get("onde"),
                                                       baixada=True))
            folhas[p] = candidatas / f"{numero:02d}-{p}-quadros.jpg"
            montar_quadros(f"Corte {numero:02d} · momento {p} · {m.nome}", quadros, folhas[p])
    return folhas


def _link_final(m: Momento, candidata: dict, consultar: Consulta) -> str:
    if candidata.get("grande"):
        return str(candidata["grande"])
    largura = wikimedia.LARGURA_FINAL
    if (recorte := recorte_da_foto(m, candidata)) and (recorte[2] - recorte[0]) * largura < LARGURA_DO_RECORTE:
        largura = min(MAIOR_DOWNLOAD, max(largura, int(candidata.get("largura") or 0)))
    return wikimedia.url_final(candidata["titulo"], consultar, largura) or ""


def _gravar_texto(caminho: Path, texto: str) -> None:
    caminho.write_text(texto, "utf-8", newline="\n")


def _carregar_escolhas(destino: Path, pessoas: list[str], painel: bool = False) -> tuple[list[Momento], float] | str:
    carregado = _carregar(destino, pessoas, painel)
    if isinstance(carregado, str):
        return carregado
    erros = validar_escolhas(carregado[0], painel)
    return f"erro: {'; '.join(erros)}" if erros else carregado


def _ajustados(momentos: list[Momento], duracao: float, painel: bool = False) -> tuple[list[Momento], list[str]]:
    """Cópia com os tempos ajustados a 2-5 s; o pedidos.json não muda."""
    copia = copy.deepcopy(momentos)
    return copia, ajustar_tempos(copia, duracao, painel)


def _rotulos(momentos: list[Momento], painel: bool) -> list[str]:
    """Um rótulo por posição, tirado dos tempos originais (os do cartão), antes de qualquer ajuste."""
    return [rotulo_momento(i, m, painel, com_nome=True) for i, m in enumerate(momentos, 1)]


def _fotos_ativas(momentos: list[Momento]) -> list[tuple[int, Momento]]:
    return [(i, m) for i, m in enumerate(momentos, 1) if m.tipo == "foto" and not m.descartar]


@fala.no_idioma_do_episodio
def resumir_episodio(
    pasta: Path,
    numeros: set[int] | None,
    consultar: Consulta = wikimedia.consultar,
    medir: Callable[[str], int | None] = wikimedia.tamanho,
    pessoas: list[str] | None = None,
    gravar: bool = True,
    painel: bool = False,
) -> tuple[int, int, dict[int, str]]:
    """Resolve o link de cada foto escolhida e soma os tamanhos. Não baixa nada.

    Com `gravar=False` o pedidos.json não muda (o painel só mostra o resumo). Com `painel`, as mensagens
    nomeiam o momento como o cartão do painel.
    """
    fotos, total = 0, 0
    resultados: dict[int, str] = {}
    for corte, destino in cortes_com_pedidos(Path(pasta), numeros):
        carregado = _carregar_escolhas(destino, pessoas or [], painel)
        if isinstance(carregado, str):
            resultados[corte.numero] = carregado
            continue
        momentos, duracao = carregado
        rotulos = _rotulos(momentos, painel)
        copia, alertas = _ajustados(momentos, duracao, painel)
        resolvidos: dict[int, tuple[list[str], list[int | None]]] = {}
        falhas: list[Exception] = []
        for posicao, m in _fotos_ativas(copia):
            urls, tamanhos = [], []
            for k, escolha in enumerate(m.escolhas, 1):
                try:
                    url = _link_final(m, m.candidatas[escolha - 1], consultar)
                except (OSError, ValueError) as erro:  # uma foto sem resposta não tira as outras
                    falhas.append(erro)
                    url = ""
                tamanho = medir(url) if url else None
                if not url:
                    alertas.append(f"{rotulos[posicao - 1]}: opção {k} sem link de download")
                elif tamanho is None:
                    alertas.append(f"{rotulos[posicao - 1]}: opção {k} com tamanho desconhecido")
                urls.append(url)
                tamanhos.append(tamanho)
            resolvidos[posicao] = (urls, tamanhos)
        if falhas and not any(url for urls, _ in resolvidos.values() for url in urls):
            resultados[corte.numero] = f"erro: Wikimedia indisponível: {falhas[0]}"
            continue
        for posicao, (urls, tamanhos) in resolvidos.items():
            original = momentos[posicao - 1]
            original.url, original.bytes, original.resumidas = urls, tamanhos, list(original.escolhas)
            fotos += sum(1 for u in urls if u)
            total += sum(t or 0 for t in tamanhos)
        if gravar:
            gravar_pedidos(pasta_de_trabalho(destino), momentos)
        resultados[corte.numero] = _resultado(alertas)
    return fotos, total, resultados


def chave_momento(m: Momento) -> str:
    return f"{prefixo_tempo(m.inicio)}-{slug(m.nome)}"


_base = chave_momento


def ler_ia(trabalho: Path) -> list[dict]:
    """Imagens de IA geradas (ia.json); ausente, ilegível ou fora do formato vira []."""
    try:
        dados = json.loads((Path(trabalho) / IA).read_text("utf-8"))
    except (OSError, ValueError):
        return []
    return [item for item in dados if isinstance(item, dict)] if isinstance(dados, list) else []


def registrar_ia(trabalho: Path, item: dict, base: Path | None = None) -> None:
    caminho = caminhos.garantir_escrita(Path(trabalho) / IA, base_extra=base)
    texto = json.dumps(ler_ia(trabalho) + [item], ensure_ascii=False, indent=2) + "\n"
    temporario = caminho.with_name(caminho.name + ".tmp")
    temporario.write_text(texto, "utf-8", newline="\n")
    os.replace(temporario, caminho)


def _linha_ia(pasta: Path, chave: str, ia: list[dict]) -> str:
    itens = [i for i in ia if i.get("momento") == chave and isinstance(i.get("arquivo"), str)
             and Path(i["arquivo"]).name == i["arquivo"] and (pasta / i["arquivo"]).exists()]
    if not itens:
        return ""
    itens.sort(key=lambda i: i.get("versao") if isinstance(i.get("versao"), int) else 0)
    ultimo = itens[-1]
    data = str(ultimo.get("data", ""))[:10]
    return f"Imagem de IA: {', '.join(i['arquivo'] for i in itens)} ({ultimo.get('provedor', '')}, {data})"


def _arquivos(m: Momento, chave: str | None = None) -> list[str]:
    """Os arquivos do momento em imagens-sugeridas/, pela chave do tempo proposto (sem `chave`, a do próprio `m`)."""
    base = chave if chave is not None else _base(m)
    if m.tipo == "foto":
        return [f"{base}-{k}.jpg" for k in range(1, len(m.escolhas) + 1)]
    return [f"{base}.png"] if m.tipo == "noticia" else []


def _bloco_guia(
    pasta: Path, m: Momento, chave: str, geradas: set[str], ia: list[dict], creditos: dict[str, dict]
) -> str:
    """`m` traz os tempos de tela (ajustados); `chave`, o tempo proposto, dá os nomes dos arquivos."""
    linhas = [f"## {tempo_texto(m.inicio)} a {tempo_texto(m.fim)} · {m.nome} ({TIPOS_GUIA[m.tipo]})", f'Fala: "{m.fala}"']
    if m.tipo == "ia":
        linha = _linha_ia(pasta, chave, ia)
        if linha:
            linhas.append(linha)
        linhas.append(f'Prompt ({telas.do_corte(pasta.parent).nome}): "{m.prompt}"')
        return "\n".join(linhas)
    presentes = [(k, nome) for k, nome in enumerate(_arquivos(m, chave), 1) if nome in geradas and (pasta / nome).exists()]
    if presentes:
        linhas.append("Opções: " + ", ".join(nome for _, nome in presentes))
    if m.motivo or not presentes:
        linhas.append(f"Sem imagem: {m.motivo or 'arquivo não encontrado'}")
    if m.tipo == "noticia":
        linhas.append(linha_fonte(m.veiculo, m.data))
    elif presentes:
        linhas.append("Créditos:")
        usados = []
        for k, nome in presentes:
            # A procedência gravada no download; sem ela (corte antigo), a candidata escolhida agora.
            c = creditos.get(nome) or m.candidatas[m.escolhas[k - 1] - 1]
            usados.append(c)
            linhas.append(f"{k}. {c.get('autor', '')}, {c.get('licenca', '')}, {c.get('pagina', '')}")
        if aviso := wikimedia.aviso_compartilha_igual(usados):
            linhas.append(aviso)
    return "\n".join(linhas)


def escrever_guia(destino: Path, momentos: list[Momento], ajustados: list[Momento] | None = None) -> Path:
    """Grava imagens-sugeridas/guia.md com um bloco por momento, em ordem de tempo.

    `momentos` são os do pedidos.json (a chave e os nomes saem do tempo proposto); `ajustados`, a lista
    paralela com os tempos de tela e os descartes do ajuste de 2 a 5 s (sem ela, os próprios `momentos`)."""
    pasta = Path(destino) / IMAGENS_SUGERIDAS
    pasta.mkdir(parents=True, exist_ok=True)
    telas = ajustados if ajustados is not None else momentos
    pares = sorted(
        ((chave_momento(original), m) for original, m in zip(momentos, telas) if not m.descartar),
        key=lambda par: par[1].inicio,
    )
    geradas = set(_ler_sugeridas(Path(destino) / TRABALHO))
    ia = ler_ia(Path(destino) / TRABALHO)
    creditos = ler_creditos(Path(destino) / TRABALHO)
    blocos = [_bloco_guia(pasta, m, chave, geradas, ia, creditos) for chave, m in pares] or [
        "Nenhuma imagem sugerida neste corte."]
    caminho = pasta / GUIA
    _gravar_texto(caminho, LEMBRETES + "\n" + "\n\n".join(blocos) + "\n")
    return caminho


def _ler_sugeridas(trabalho: Path) -> list[str]:
    try:
        dados = json.loads((trabalho / SUGERIDAS).read_text("utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(dados, list):
        return []
    return [n for n in dados if isinstance(n, str) and Path(n).name == n and Path(n).suffix in EXTENSOES_GERADAS]


def _gravar_sugeridas(trabalho: Path, geradas: list[str]) -> None:
    _gravar_texto(trabalho / SUGERIDAS, json.dumps(sorted(geradas), ensure_ascii=False, indent=2) + "\n")


def ler_creditos(trabalho: Path) -> dict[str, dict]:
    """De qual candidata veio cada foto baixada (creditos.json); ausente ou ilegível vira {}."""
    try:
        dados = json.loads((Path(trabalho) / CREDITOS).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    return {nome: c for nome, c in dados.items() if isinstance(c, dict)}


def _gravar_creditos(trabalho: Path, creditos: dict[str, dict]) -> None:
    caminho = trabalho / CREDITOS
    temporario = caminho.with_name(caminho.name + ".tmp")
    _gravar_texto(temporario, json.dumps(creditos, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporario, caminho)


def _credito(m: Momento, k: int, guardada: bool) -> dict:
    """A procedência da opção k: a candidata escolhida na hora do download. `guardada`: a foto como veio está no disco."""
    c = m.candidatas[m.escolhas[k - 1] - 1]
    credito = {campo: c.get(campo, "") for campo in CAMPOS_CREDITO}
    return {**credito, "original": _nome_da_baixada(c), "onde": c.get("onde") or []} if guardada else credito


def _dividida() -> bool:
    return config.atual().imagens_disposicao == foto_em_cima.DIVIDIDA


def _nome_da_baixada(candidata: dict) -> str:
    """Um nome da própria foto: o arquivo sugerido muda de nome quando o trecho do corte muda."""
    return hashlib.sha1(str(candidata.get("pagina") or candidata.get("titulo")).encode("utf-8")).hexdigest()[:16] + ".jpg"


def _guardar_baixada(baixada: Path, trabalho: Path, candidata: dict) -> None:
    guardada = trabalho / FOTOS_BAIXADAS / _nome_da_baixada(candidata)
    guardada.parent.mkdir(exist_ok=True)
    with Image.open(baixada) as aberta:
        ImageOps.exif_transpose(aberta).convert("RGB").save(guardada, "JPEG", quality=92)


def _limpar_baixadas(trabalho: Path, creditos: dict[str, dict]) -> None:
    usadas = {c.get("original") for c in creditos.values()}
    for foto in (trabalho / FOTOS_BAIXADAS).glob("*.jpg"):
        if foto.name not in usadas:
            foto.unlink(missing_ok=True)


def _produzir(caminho: Path, produzir: Callable[[Path], object], falha: str) -> str:
    """Gera um arquivo; devolve o motivo da falha, ou "" quando deu certo."""
    if caminho.exists():
        return f"arquivo do dono mantido ({caminho.name})"
    try:
        produzir(caminho)
        return ""
    except Exception:  # fronteira de isolamento de um item: qualquer falha vira alerta
        caminho.unlink(missing_ok=True)
        return falha


RESERVA = ".sugeridas-anteriores"


def _sugerir_um(
    destino: Path,
    originais: list[Momento],
    momentos: list[Momento],
    alertas: list[str],
    baixar: Callable[[str, Path], None],
    rotulos: list[str],
) -> str:
    """`momentos` é a cópia com os tempos ajustados; os nomes dos arquivos saem da chave dos `originais`."""
    chaves = [chave_momento(m) for m in originais]
    trabalho = pasta_de_trabalho(destino)
    pasta = destino / IMAGENS_SUGERIDAS
    pasta.mkdir(exist_ok=True)
    # Só o que a própria esteira gerou sai da frente, e vai para uma reserva (não para o lixo): se o download de
    # uma foto falhar (sem rede, por exemplo), a versão anterior com o mesmo nome volta, com o crédito dela.
    # A imagem sugerida é sempre 9:16: na tela dividida e nos outros formatos, o vídeo é montado com a foto como veio.
    guardar = _dividida() or not telas.do_corte(destino).em_pe
    reserva = trabalho / RESERVA
    shutil.rmtree(reserva, ignore_errors=True)
    reserva.mkdir()
    creditos_anteriores = ler_creditos(trabalho)
    for nome in _ler_sugeridas(trabalho):
        if (pasta / nome).is_file():
            os.replace(pasta / nome, reserva / nome)
    geradas: list[str] = []
    creditos: dict[str, dict] = {}
    _gravar_sugeridas(trabalho, geradas)
    _gravar_creditos(trabalho, creditos)
    for m in momentos:
        if not m.descartar:
            m.motivo = ""  # não herda "Sem imagem" de rodadas antigas
    with tempfile.TemporaryDirectory() as temporaria:
        for posicao, m in enumerate(momentos, 1):
            if m.descartar or m.tipo == "ia":
                continue
            falhas: list[tuple[int, str]] = []
            arquivos = _arquivos(m, chaves[posicao - 1])
            for k, nome in enumerate(arquivos, 1):
                if m.tipo == "noticia":
                    def produzir(c: Path, m: Momento = m) -> None:
                        gerar_cartao(m.titulo, m.veiculo, m.data, c)
                    motivo = _produzir(pasta / nome, produzir, "cartão falhou")
                elif not m.url[k - 1]:
                    motivo = "sem link de download"
                else:
                    recorte = recorte_da_foto(m, m.candidatas[m.escolhas[k - 1] - 1])

                    def produzir(
                        c: Path, url: str = m.url[k - 1], baixada: Path = Path(temporaria) / f"{posicao}-{k}",
                        recorte: Caixa | None = recorte, candidata: dict = m.candidatas[m.escolhas[k - 1] - 1],
                    ) -> None:
                        baixar(url, baixada)
                        preparar_foto(baixada, c, recorte)
                        if guardar:  # depois da sugerida: mais nova que ela, enquanto ninguém a troca
                            _guardar_baixada(baixada, trabalho, candidata)
                    motivo = _produzir(pasta / nome, produzir, "download falhou")
                if motivo and (reserva / nome).is_file() and not (pasta / nome).exists():
                    os.replace(reserva / nome, pasta / nome)
                    if nome in creditos_anteriores:
                        creditos[nome] = creditos_anteriores[nome]
                        _gravar_creditos(trabalho, creditos)
                    geradas.append(nome)
                    _gravar_sugeridas(trabalho, geradas)
                    motivo = f"{motivo}; a foto anterior foi mantida"
                if motivo:
                    falhas.append((k, motivo))
                else:
                    if m.tipo == "foto":  # antes da lista: foto listada sempre tem a procedência
                        creditos[nome] = _credito(m, k, guardar)
                        _gravar_creditos(trabalho, creditos)
                    geradas.append(nome)
                    _gravar_sugeridas(trabalho, geradas)  # lista sempre em dia, mesmo se interromper
            if not falhas:
                continue
            if len(falhas) == len(arquivos) and len({motivo for _, motivo in falhas}) == 1:
                m.motivo = falhas[0][1]
            else:
                m.motivo = "; ".join(f"opção {k}: {motivo}" for k, motivo in falhas)
            alertas.append(f"{rotulos[posicao - 1]}: {m.motivo}")
    shutil.rmtree(reserva, ignore_errors=True)
    _limpar_baixadas(trabalho, creditos)
    escrever_guia(destino, originais, momentos)
    return _resultado(alertas)


def _resumido(m: Momento) -> bool:
    """O resumo foi feito com estas mesmas escolhas (o download que o dono confirmou)."""
    return m.resumidas == m.escolhas and len(m.url) == len(m.bytes) == len(m.escolhas)


@fala.no_idioma_do_episodio
def sugerir_episodio(
    pasta: Path,
    numeros: set[int] | None,
    pessoas: list[str],
    consultar: Consulta = wikimedia.consultar,
    baixar: Callable[[str, Path], None] = rede.baixar_url,
    painel: bool = False,
) -> dict[int, str]:
    """Baixa e prepara as fotos escolhidas, gera os cartões e o guia em imagens-sugeridas/.

    Os links vêm do `imagens resumo`; `consultar` fica na assinatura do contrato, sem uso aqui.
    Com `painel`, as mensagens nomeiam o momento como o cartão do painel.
    """
    resultados: dict[int, str] = {}
    for corte, destino in cortes_com_pedidos(Path(pasta), numeros):
        carregado = _carregar_escolhas(destino, pessoas, painel)
        if isinstance(carregado, str):
            resultados[corte.numero] = carregado
            continue
        momentos, duracao = carregado
        copia, alertas = _ajustados(momentos, duracao, painel)
        if any(not _resumido(m) for _, m in _fotos_ativas(copia)):
            resultados[corte.numero] = ERRO_SEM_RESUMO
            continue
        resultados[corte.numero] = _sugerir_um(destino, momentos, copia, alertas, baixar, _rotulos(momentos, painel))
    return resultados
