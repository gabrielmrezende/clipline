"""Comando `planos`: vozes + rostos -> ligação voz/pessoa -> enquadramento de cada corte.

Grava `transcricao/pessoas.json`, `transcricao/pessoas.jpg` e, por corte,
`trabalho/enquadramento.json`, `trabalho/alertas-planos.json` e `trabalho/planos.jpg`.
Os tempos dos alertas são relativos ao início do corte (linha do episódio, antes da
limpeza de pausas); o `preparar` os passa para o tempo do `corte.mp4`.

Com `[enquadramento]` no clipline.toml, os planos ganham tela dividida (`tela_dividida`) e
acompanhamento suave do rosto (`suave`); com `quadro = "cheio"`, a pessoa ocupa a tela inteira. Ver docs/enquadramento.md.
"""

import json
import re
from dataclasses import asdict, replace
from functools import partial
from pathlib import Path

from esteira import config, quem_fala, rostos, texto_na_imagem
from esteira import tela as telas
from esteira.aparencia import resolver
from esteira.acompanhar import Amostra, acompanhar_planos, rosto_do_plano
from esteira.conferir_quadro import so_foto
from esteira.cortar import TRABALHO, ler_aprovados, pasta_de_trabalho, pasta_do_corte
from esteira.enquadrar import Cena, Rosto, TrechoVoz, _mmss, enquadrar_cena, falante_em
from esteira.dividida import dividir_planos
from esteira.fonte import LUGAR_DA_CAPA, fundo_liso, sem_capa, so_audio
from esteira.leitura import ROSTOS, Leitura, achar_falas, gravar_falas, identificar, ler_corte, ler_falas, tamanho_do_video
from esteira.midia import ErroMidia
from esteira.modelos import Corte, Palavra
from esteira.nitidez import corte_parado, olhar_cena
from esteira.pessoas import folha_pessoas, gravar_pessoas, ler_pessoas, ligar
from esteira.planos import Plano, gerar_folha, gravar_planos, ler_planos, limites_de_cena
from esteira.quadro import (
    CARTAO, CONTEUDO, DIVIDIDA, FAIXA, INTEIRO, UM_QUADRO, Fonte, caixa_na_folha, disposicao, montar_quadros, mostrar_todos,
    manter_a_tarja, plano_com_titulo, plano_de_cartao, plano_em_pe, seguir_na_faixa,
)
from esteira.quem_fala import NAO_SEI, Fala, como_vozes, juntar_trocas_rapidas
from esteira.ritmo import APROXIMAR, APROXIMAR_FORTE, alternar_zoom, fins_de_frase, pausas, planos_em_pe
from esteira.transcrever import ler_palavras
from esteira.vozes import ErroVozes, ler_vozes

ALERTAS = "alertas-planos.json"
TROCA_MINIMA = 1.5  # s; com quem fala achado pela boca, uma vez de falar mais curta que isso não troca o quadro
MANTIDO = "mantido (já existe)"
PALAVRAS_NO_ROTULO = 6
ERROS = (ErroMidia, OSError, ValueError)
UM_QUADRO_NA_FOLHA = (*UM_QUADRO, INTEIRO, CARTAO, CONTEUDO)
SEM_PESSOA_NO_ROTULO = (INTEIRO, CARTAO)


def _tempo_de_fala(vozes: list[TrechoVoz], cortes: list[Corte]) -> dict[str, float]:
    tempos: dict[str, float] = {}
    for corte in cortes:
        for trecho in vozes:
            dentro = min(corte.fim, trecho.fim) - max(corte.inicio, trecho.inicio)
            if dentro > 0:
                tempos[trecho.voz] = tempos.get(trecho.voz, 0.0) + dentro
    return tempos


def convidado_do_episodio(vozes: list[TrechoVoz], ligacao: dict[str, str]) -> str | None:
    """Pessoa ligada à voz que mais fala no episódio (o convidado)."""
    total: dict[str, float] = {}
    for trecho in vozes:
        if trecho.voz in ligacao:
            total[trecho.voz] = total.get(trecho.voz, 0.0) + trecho.fim - trecho.inicio
    if not total:
        return None
    return ligacao[max(sorted(total), key=lambda voz: total[voz])]


def _amostras(deteccoes: list[rostos.Deteccao], pessoas: list[str]) -> dict[str, tuple[float, Rosto]]:
    """Por pessoa, a detecção de maior altura (rosto mais nítido)."""
    melhores: dict[str, rostos.Deteccao] = {}
    for det, pessoa in zip(deteccoes, pessoas):
        if pessoa not in melhores or det.altura > melhores[pessoa].altura:
            melhores[pessoa] = det
    return {
        p: (d.tempo, Rosto(p, d.x, d.y, d.largura, d.altura)) for p, d in melhores.items()
    }


def _relativo_ao_corte(alerta: str, deslocamento: float) -> str:
    """'MM:SS texto' relativo à cena -> relativo ao corte."""
    achado = re.match(r"(\d+):(\d{2}) (.*)", alerta)
    if achado is None:
        return alerta
    minutos, segundos, texto = achado.groups()
    return f"{_mmss(int(minutos) * 60 + int(segundos) + deslocamento)} {texto}"


def _caixa(plano: Plano, cenas: list[Cena]) -> tuple[float, float, float, float] | None:
    meio = (plano.inicio + plano.fim) / 2
    cena = next((c for c in cenas if c.inicio <= meio < c.fim), None)
    rosto = rosto_do_plano(plano, cena) if cena is not None else None
    if rosto is None:
        return None
    return rosto.x, rosto.y, rosto.largura, rosto.altura


def _rotulo(
    numero: int, plano: Plano, vozes: list[TrechoVoz], ligacao: dict[str, str],
    nomes: dict[str, str], palavras: list[Palavra],
) -> str:
    voz = falante_em(vozes, plano.inicio, plano.fim)
    pessoa = ligacao.get(voz) if voz else None
    quem = nomes.get(pessoa) or pessoa or voz or "sem voz"
    quadro = disposicao(plano)
    if plano.divisao and quadro not in UM_QUADRO:
        pessoas = [p.get("pessoa") for p in plano.divisao if isinstance(p, dict) and p.get("quadro") != CONTEUDO]
        quem = " + ".join(nomes.get(p) or p or "?" for p in pessoas)
    if quadro not in (FAIXA, DIVIDIDA):
        quem = quadro.upper() if quadro in SEM_PESSOA_NO_ROTULO else f"{quadro.upper()} {quem}"
        if plano.trajeto or any(p.get("trajeto") for p in plano.divisao):
            quem += " (segue)"
    texto = [p.texto for p in palavras if plano.inicio <= p.inicio < plano.fim][:PALAVRAS_NO_ROTULO]
    return f"{numero} {quem} · {' '.join(texto)}".rstrip(" ·")


def _ligacao(
    vozes: list[TrechoVoz], cenas: list[Cena], existente, assinaturas: dict[str, list[float]],
    forcar: bool, religar: bool = False,
) -> tuple[dict[str, str], dict[str, list[float]], dict[str, str]]:
    """Um pessoas.json existente manda: ligação, nomes e assinaturas dele ficam como
    estão (inclusive correções manuais) e só entram as assinaturas de pessoas novas.
    Com `forcar`, também entram as vozes ainda sem pessoa que o cálculo ligar a uma
    pessoa livre. Só `religar` recalcula a ligação do zero; os nomes continuam (as
    pessoas guardam o mesmo código)."""
    if existente is None:
        return ligar(vozes, cenas), assinaturas, {}
    ligacao_antiga, assinaturas_antigas, nomes = existente
    if religar:
        return ligar(vozes, cenas), assinaturas, nomes
    novas = {p: s for p, s in assinaturas.items() if p not in assinaturas_antigas}
    ligacao = dict(ligacao_antiga)
    if forcar:
        usadas = set(ligacao.values())
        for voz, pessoa in ligar(vozes, cenas).items():
            if voz not in ligacao and pessoa not in usadas:
                ligacao[voz] = pessoa
                usadas.add(pessoa)
    return ligacao, {**assinaturas_antigas, **novas}, nomes


def _alertas_de_ligacao(vozes: list[TrechoVoz], corte: Corte, ligacao: dict[str, str]) -> list[str]:
    if not vozes:
        return []  # `sem_vozes`: não há o que ligar
    if not ligacao:
        return ["nenhuma voz ligada a uma pessoa, confira pessoas.jpg"]
    faltando = sorted(v for v in _tempo_de_fala(vozes, [corte]) if v not in ligacao)
    return [f"vozes sem pessoa: {', '.join(faltando)}, confira pessoas.jpg"] if faltando else []


def _enquadrar_corte(
    corte: Corte, cenas: list[Cena], vozes: list[TrechoVoz], ligacao: dict[str, str]
) -> tuple[list[Plano], list[str]]:
    planos: list[Plano] = []
    alertas: list[str] = []
    convidado = convidado_do_episodio(vozes, ligacao)
    for cena in cenas:
        novos, avisos = enquadrar_cena(cena, vozes, ligacao, convidado)
        planos += novos
        alertas += [_relativo_ao_corte(a, cena.inicio - corte.inicio) for a in avisos]
    return planos, alertas + _alertas_de_ligacao(vozes, corte, ligacao)


def _amostras_por_pessoa(deteccoes: list[rostos.Deteccao], pessoas: list[str]) -> dict[str, list[Amostra]]:
    por_pessoa: dict[str, list[Amostra]] = {}
    for det, pessoa in zip(deteccoes, pessoas):
        por_pessoa.setdefault(pessoa, []).append(Amostra(det.tempo, det.x, det.y, det.altura))
    return por_pessoa


def _para_a_folha(plano: Plano) -> Plano:
    """A folha só sabe desenhar a faixa e as duas metades; o recorte das outras disposições vai em `caixas`."""
    return replace(plano, trajeto=None, divisao=None) if disposicao(plano) in UM_QUADRO_NA_FOLHA else plano


def _enquadrar_quem_fala(corte: Corte, cenas: list[Cena], falas: list[Fala]) -> tuple[list[Plano], list[str]]:
    """Como `_enquadrar_corte`, com quem fala já decidido. Sem certeza, a cena mostra todos (e sai um alerta)."""
    trechos, donos = como_vozes(juntar_trocas_rapidas(falas))
    planos = [plano for cena in cenas for plano in enquadrar_cena(cena, trechos, donos, None, TROCA_MINIMA, TROCA_MINIMA)[0]]
    alertas = [f"{_mmss(c.inicio - corte.inicio)} sem rosto" for c in cenas if not c.rostos]
    alertas += [
        f"{_mmss(t.inicio - corte.inicio)} não dá para saber quem fala: a tela mostra todos"
        for t in trechos if t.voz == NAO_SEI and t.fim - t.inicio >= TROCA_MINIMA
        and any(len(c.rostos) > 1 and c.inicio < t.fim and t.inicio < c.fim for c in cenas)
    ]
    return planos, sorted(alertas)


def _olhar_com_tarjas(video: Path, amostras: dict[str, list[Amostra]], escritos: list[texto_na_imagem.Area]):
    """O `olhar_cena` que também diz que tarjas a gravação mostra na cena."""
    def olhar(cena: Cena, rostos_da_cena: list[Rosto]):
        visto = olhar_cena(video, amostras, cena, rostos_da_cena)
        tarjas = texto_na_imagem.tarjas_em(escritos, cena.inicio, cena.fim)
        return replace(visto, escritos=tarjas) if tarjas else visto
    return olhar


def enquadramento_dinamico(
    planos: list[Plano], cenas: list[Cena], vozes: list[TrechoVoz], ligacao: dict[str, str],
    amostras: dict[str, list[Amostra]], fonte: Fonte, ajustes: config.Config, video: Path,
    escritos: list[texto_na_imagem.Area] = (),
) -> list[Plano]:
    """Os recursos de `[enquadramento]`: primeiro a tela dividida, depois o acompanhamento suave (que também vale para
    as duas metades da tela dividida). O quadro cheio usa os dois, do jeito dele."""
    if ajustes.enquadramento_quadro == "cheio" or not fonte.tela.em_pe:
        planos = dividir_planos(planos, cenas, vozes, ligacao)
        legenda = resolver(ajustes, fonte.tela.no_visual).altura
        return montar_quadros(planos, cenas, amostras, _olhar_com_tarjas(video, amostras, escritos), fonte, legenda)
    if ajustes.enquadramento_tela_dividida:
        planos = dividir_planos(planos, cenas, vozes, ligacao)
    if ajustes.enquadramento_suave:
        planos = acompanhar_planos(planos, cenas, amostras, fonte.proporcao)
    return planos


def _vozes_nos_cortes(vozes: list[TrechoVoz], cortes: list[Corte]) -> list[TrechoVoz]:
    """Trechos de voz recortados aos intervalos dos cortes (a fala fora deles não conta)."""
    recortados = []
    for corte in cortes:
        for trecho in vozes:
            inicio, fim = max(corte.inicio, trecho.inicio), min(corte.fim, trecho.fim)
            if fim > inicio:
                recortados.append(TrechoVoz(inicio, fim, trecho.voz))
    return recortados


def _textos_da_gravacao(video: Path, corte: Corte, destino: Path, cenas: list[Cena]) -> list[texto_na_imagem.Area]:
    """O que já vem escrito na gravação, para o recorte não cortar uma tarja ao meio. Vazio sem o modelo de texto."""
    if not any(cena.rostos for cena in cenas):
        return []
    return texto_na_imagem.ler(
        video, corte.inicio, corte.fim, pasta_de_trabalho(destino), arquivo=texto_na_imagem.DO_ENQUADRAMENTO) or []


def _sem_ninguem_em_cena(pasta: Path, video: Path, leitura: Leitura, fonte: Fonte, cheio: bool) -> list[Plano] | None:
    """O plano de um corte que é uma imagem parada do começo ao fim, ou só áudio. None: há o que enquadrar."""
    corte = leitura.corte
    if sem_capa(pasta):
        fundo = () if fonte.tela.em_pe else (fundo_liso(fonte.tela.proporcao),)
        return [plano_com_titulo(corte.inicio, corte.fim, corte.titulo, *fundo)]
    if so_audio(pasta) and not fonte.tela.em_pe:  # a cópia de trabalho é 9:16: daqui sai só a capa
        return [plano_de_cartao(corte.inicio, corte.fim, LUGAR_DA_CAPA)]
    area = corte_parado(video, corte.inicio, corte.fim, leitura.bocas) if cheio else None
    if area is None:
        return None
    return [plano_em_pe(corte.inicio, corte.fim, parada=True) if fonte.em_pe else plano_de_cartao(corte.inicio, corte.fim, area)]


def _ler_rostos(destino: Path, corte: Corte) -> tuple[list[float], list[rostos.Deteccao]] | None:
    """Cache de `trabalho/rostos.json`; vale só se o corte tem os mesmos tempos."""
    arquivo = Path(destino) / TRABALHO / ROSTOS
    if not arquivo.exists():
        return None
    try:
        dados = json.loads(arquivo.read_text("utf-8"))
        if (dados["inicio"], dados["fim"]) != (corte.inicio, corte.fim):
            return None
        return list(dados["limites"]), [rostos.Deteccao(**d) for d in dados["deteccoes"]]
    except (ValueError, KeyError, TypeError):
        return None


def _gravar_rostos(destino: Path, corte: Corte, limites: list[float], deteccoes: list[rostos.Deteccao]) -> None:
    dados = {"inicio": corte.inicio, "fim": corte.fim, "limites": limites,
             "deteccoes": [asdict(d) for d in deteccoes]}
    (pasta_de_trabalho(destino) / ROSTOS).write_text(json.dumps(dados), "utf-8")


def planejar_episodio(
    pasta: Path, numeros: set[int] | None, forcar: bool = False, detectar=rostos.detectar,
    religar: bool = False, sem_vozes: bool = False, observar=quem_fala.observar,
) -> dict[int, str]:
    """`sem_vozes`: segue sem vozes.json, enquadrando só pelo rosto (o `fazer` usa quando falta o token do pyannote).

    Rostos, ligação, pessoas.json e pessoas.jpg usam sempre todos os cortes de
    aprovados.json; `numeros` filtra só o enquadramento e o planos.jpg. Detecções ficam
    em `trabalho/rostos.json`; `forcar` refaz as dos cortes pedidos (todos, sem `numeros`)
    e preserva a ligação de pessoas.json; `religar` (implica `forcar`) recalcula a ligação.
    Alertas do episódio (pessoas.jpg, detecção de corte não pedido) vão na chave 0."""
    forcar = forcar or religar
    pasta = Path(pasta)
    try:
        ajustes = config.atual()
    except config.ErroConfig as erro:
        return {0: f"erro: {erro}"}
    pela_boca = ajustes.acha_quem_fala
    # A faixa é só da tela em pé: nas outras, quem fala ocupa a tela toda, seja qual for o `quadro` do canal.
    formatos = {corte.numero: telas.do_corte(pasta_do_corte(pasta, corte)) for corte in ler_aprovados(pasta)}
    sempre_cheio = ajustes.enquadramento_quadro == "cheio"
    dinamico = sempre_cheio or not all(t.em_pe for t in formatos.values()) or ajustes.enquadramento_suave or ajustes.enquadramento_tela_dividida
    video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
    try:
        vozes = ler_vozes(pasta)
    except ErroVozes as erro:
        if not sem_vozes and not pela_boca:
            return {0: f"erro: {erro}"}
        vozes = []
    try:
        existente = ler_pessoas(pasta)
    except (ValueError, KeyError, TypeError, OSError) as erro:
        return {0: f"erro: pessoas.json ilegível: {erro}"}
    try:
        palavras = ler_palavras(pasta)
    except FileNotFoundError:
        palavras = []

    sem_imagem = so_audio(pasta)
    if sem_imagem:
        detectar = observar = lambda *_: []

    def pedido(corte: Corte) -> bool:
        return numeros is None or corte.numero in numeros

    resultados: dict[int, str] = {}
    globais: list[str] = []
    leituras: list[Leitura] = []
    tamanho = tamanho_do_video(video) if dinamico or pela_boca else (1920, 1080)
    for corte in ler_aprovados(pasta):
        destino = pasta_do_corte(pasta, corte)
        refazer = forcar and pedido(corte)
        try:
            if pela_boca:
                achar = None if detectar is rostos.detectar else detectar
                leituras.append(ler_corte(video, destino, corte, tamanho, refazer, achar, observar))
                continue
            guardado = None if refazer else _ler_rostos(destino, corte)
            if guardado is None:
                limites = limites_de_cena(video, corte.inicio, corte.fim)
                deteccoes = detectar(video, corte.inicio, corte.fim)
                _gravar_rostos(destino, corte, limites, deteccoes)
                guardado = (limites, deteccoes)
            leituras.append(Leitura(corte, *guardado))
        except Exception as erro:  # cv2.error, ImportError etc.: só este corte para
            if pedido(corte):
                resultados[corte.numero] = f"erro: detecção: {erro}"
            else:
                globais.append(f"corte {corte.numero:02d}: erro na detecção: {erro}")

    conhecidas = existente[1] if existente else {}
    if pela_boca:
        donos, assinaturas = identificar(leituras, conhecidas)
    else:
        todas, assinaturas = rostos.agrupar([d for leitura in leituras for d in leitura.deteccoes], conhecidas)
        donos = []
        for leitura in leituras:
            donos.append(todas[:len(leitura.deteccoes)])
            todas = todas[len(leitura.deteccoes):]
    vistas = [[(d, p) for d, p in zip(leitura.deteccoes, quem) if p] for leitura, quem in zip(leituras, donos)]
    cenas_por_corte: dict[int, list[Cena]] = {}
    amostras_por_corte: dict[int, dict[str, list[Amostra]]] = {}
    for leitura, pares in zip(leituras, vistas):
        separadas = [d for d, _ in pares], [p for _, p in pares]
        cenas_por_corte[leitura.corte.numero] = rostos.cenas_com_rostos(*separadas, leitura.limites)
        amostras_por_corte[leitura.corte.numero] = _amostras_por_pessoa(*separadas)

    cortes_lidos = [leitura.corte for leitura in leituras]
    todas_as_cenas = [c for cenas in cenas_por_corte.values() for c in cenas]
    ligacao, assinaturas, nomes = _ligacao(
        [] if pela_boca else _vozes_nos_cortes(vozes, cortes_lidos), todas_as_cenas, existente, assinaturas, forcar, religar
    )
    falas: dict[int, list[Fala]] = {}
    if pela_boca:
        ligacao, falas = achar_falas(leituras, donos, vozes, ligacao)
    try:
        gravar_pessoas(pasta, ligacao, assinaturas, nomes)
    except OSError as erro:
        return {**resultados, 0: f"erro: gravar pessoas.json: {erro}"}
    amostras = _amostras([d for pares in vistas for d, _ in pares], [p for pares in vistas for _, p in pares])
    if amostras:
        tempo_de_fala = _tempo_de_fala(vozes, cortes_lidos)
        try:
            folha_pessoas(video, amostras, ligacao, tempo_de_fala, nomes, pasta / "transcricao" / "pessoas.jpg")
        except Exception as erro:
            globais.append(f"pessoas.jpg: erro {erro}")
    if globais:
        resultados[0] = f"ok com alertas: {'; '.join(globais)}"

    frases, silencios = fins_de_frase(palavras), pausas(palavras)
    for leitura, quem in zip(leituras, donos):
        corte = leitura.corte
        if not pedido(corte):
            continue
        trechos, pessoas = como_vozes(falas[corte.numero]) if pela_boca else (vozes, ligacao)
        cenas = cenas_por_corte[corte.numero]
        destino = pasta_do_corte(pasta, corte)
        fonte = Fonte(*tamanho, formatos[corte.numero])
        cheio = sempre_cheio or not fonte.tela.em_pe
        try:
            if (destino / TRABALHO / "enquadramento.json").exists() and not forcar:
                planos = ler_planos(destino / TRABALHO)
                resultado = MANTIDO
            else:
                planos, alertas = _sem_ninguem_em_cena(pasta, video, leitura, fonte, cheio), []
                if planos is None:
                    if pela_boca:
                        planos, alertas = _enquadrar_quem_fala(corte, cenas, falas[corte.numero])
                    else:
                        planos, alertas = _enquadrar_corte(corte, cenas, vozes, ligacao)
                    vistos, legenda = amostras_por_corte[corte.numero], resolver(ajustes, fonte.tela.no_visual).altura
                    escritos = _textos_da_gravacao(video, corte, destino, cenas) if cheio else []
                    if cheio and fonte.em_pe:
                        olhar = _olhar_com_tarjas(video, vistos, escritos)
                        planos = planos_em_pe(planos, cenas, vistos, olhar, fonte, legenda, frases, silencios)
                    elif dinamico:
                        planos = enquadramento_dinamico(planos, cenas, trechos, pessoas, vistos, fonte, ajustes, video, escritos)
                    if cheio:
                        parados = planos
                        planos = alternar_zoom(
                            planos, vistos, frases, fonte, legenda, silencios,
                            APROXIMAR_FORTE if config.atual().enquadramento_aproximacao == "forte" else APROXIMAR)
                        if escritos:
                            planos = manter_a_tarja(parados, planos, partial(texto_na_imagem.tarjas_em, escritos), vistos, fonte, legenda)
                    elif pela_boca and fonte.em_pe:
                        planos = [plano_em_pe(corte.inicio, corte.fim)]
                    elif pela_boca:
                        planos = mostrar_todos(planos, cenas, vistos, fonte)
                        planos = seguir_na_faixa(planos, cenas, vistos, fonte)
                trabalho = pasta_de_trabalho(destino)
                gravar_planos(trabalho, planos, fonte.tela)
                if pela_boca:
                    gravar_falas(destino, leitura, quem, falas[corte.numero])
                    lido = ler_falas(destino, corte)
                    if leitura.parado or lido and so_foto(lido):
                        alertas = []  # numa capa ou numa foto, ninguém fala na tela
                if sem_imagem:
                    alertas = []
                (trabalho / ALERTAS).write_text(json.dumps(alertas, ensure_ascii=False, indent=1), "utf-8")
                resultado = f"ok com alertas: {'; '.join(alertas)}" if alertas else "ok"
            rotulos = [_rotulo(i + 1, p, trechos, pessoas, nomes, palavras) for i, p in enumerate(planos)]
            caixas = [caixa_na_folha(p, fonte) if disposicao(p) in UM_QUADRO_NA_FOLHA else _caixa(p, cenas) for p in planos]
            gerar_folha(video, [_para_a_folha(p) for p in planos], pasta_de_trabalho(destino) / "planos.jpg", rotulos, caixas)
        except ERROS as erro:
            resultado = f"erro: {erro}"
        resultados[corte.numero] = resultado
    return dict(sorted(resultados.items()))
