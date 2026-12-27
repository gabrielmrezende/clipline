"""As rotas das telas principais: colar o link, acompanhar, ver a capa de cada corte e pedir para refazer.

Colar o link e clicar é o pedido do dono. Mesmo assim, um vídeo de canal que não está em `[automatico] canais` só é
baixado depois que ele confirma, na tela, que tem direito de usar (`direito`).
"""

import json
import re
import threading
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from esteira import ajustes, assunto, capa as capas, caminhos, conferencia, config, entrada, motor, mudar_visual, tela as telas, tirar
from esteira.agente import ErroAgente
from esteira.aparencia import ESTILOS
from esteira.aprovacao import DO_DONO, esta_aprovado, estado_aprovacao
from esteira.cortar import CORTE_MP4, TRABALHO, ler_aprovados, pasta_do_corte
from esteira.fazer import ARQUIVO as ANDAMENTO
from esteira.fazer import FAZENDO, IDADE_DA_TRAVA, PASSOS, PRONTO, TRAVA, Dependencias, e_link, fotos_esperando, ler_andamento
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.modelos import Corte
from esteira.painel.fila import PedidoAtivo
from esteira.painel.leitura import NaoEncontrado, motivo_curto, resolver_episodio
from esteira.painel.producao import ATIVOS, INTERROMPIDO, JaPedido, Producao
from esteira.painel.rotas import _pasta_do_corte
from esteira.painel.troca_musica import Resultado
from esteira.pedidos_visuais import BOTOES
from esteira.publicar.fila import ler_fila, travada
from esteira.publicar.lote import falta_agendar, redes_ativas
from esteira.receita import NOME_ARQUIVO, VOLUME_MINIMO, ler_receita

roteador = APIRouter(prefix="/api")

TIPO = "refazer"
TIPO_CAPAS = "capas"
REVISAR = "revisar"  # há vídeo, mas a conferência achou um problema grave nele e diz qual
CAPA = "capa.jpg"
LARGURA_DA_CAPA = 360
MENOS_VOLUME = 4.0  # dB
OUTRA_PASTA = "Este painel mostra outra pasta de cortes. Para fazer cortes novos, abra o painel sem --cortes."
SEM_AGENTE = (
    "Para pedir com as suas palavras, instale o Claude Code ou o Codex neste computador e entre na sua conta. "
    "Os botões prontos funcionam sem isso."
)
_TRAVA_DA_CAPA = threading.Lock()


# --- a tela inicial ---------------------------------------------------------------------------------------------


def _estado_do_corte(pasta: Path, corte: Corte, andamento: dict, montando: bool, vivo: bool) -> tuple[str, str]:
    """Uma palavra para a pessoa ("para ver", "revisar", "aprovado", "fazendo" ou "erro") e o motivo do "revisar"."""
    destino = pasta_do_corte(pasta, corte)
    contado = (andamento.get("cortes") or {}).get(str(corte.numero)) or {}
    if montando:
        return "fazendo", ""
    if not (destino / CORTE_MP4).is_file():
        return "erro" if contado.get("estado") == "erro" or not vivo else "fazendo", ""
    if esta_aprovado(destino):
        return "aprovado", ""
    motivo = _revisao(pasta, corte)
    return (REVISAR, motivo) if motivo else ("para ver", "")


def _revisao(pasta: Path, corte: Corte) -> str:
    """Por que o corte precisa de revisão, numa frase; "" se passou ou se a pessoa já aprovou."""
    destino = pasta_do_corte(pasta, corte)
    relatorio = conferencia.ler_relatorio(destino)
    return relatorio.revisao if relatorio and not esta_aprovado(destino) else ""


def _andamento(pasta: Path) -> tuple[dict, bool]:
    dados = ler_andamento(pasta) or {}
    vivo = travada(pasta / TRAVA, IDADE_DA_TRAVA)
    if dados and dados.get("estado") == FAZENDO and not vivo:
        dados = {**dados, "estado": INTERROMPIDO, "mensagem": ""}
    return dados, vivo


def _opinioes(pasta: Path) -> dict[int, dict]:
    """A nota (média das notas do agente, de 0 a 10) e o motivo de cada corte, lidos do candidatos.md."""
    try:
        texto = (pasta / "candidatos.md").read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    opinioes = {}
    for bloco in re.split(r"^## ", texto, flags=re.M)[1:]:
        if not (numero := re.match(r"(\d+)\. ", bloco)):
            continue
        linhas = dict(linha.split(": ", 1) for linha in bloco.splitlines()[1:] if ": " in linha)
        notas = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", linhas.get("Nota", ""))]
        porque = linhas.get("Por que funciona", "").strip()
        opinioes[int(numero[1])] = {
            "nota": round(sum(notas) / len(notas), 1) if notas and max(notas) <= 10 else None,
            "porque": "" if porque == "não informado" else porque[:300],
        }
    return opinioes


def _duracao(pasta: Path) -> float:
    try:
        return float(json.loads((pasta / "episodio.json").read_text("utf-8"))["duracao"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0.0


def _fotos_esperando(pasta: Path) -> int:
    try:
        return fotos_esperando(pasta)
    except (OSError, ValueError, KeyError, TypeError):
        return 0  # um pedidos.json ilegível aparece na edição avançada, com o motivo


def _programacao(pasta: Path, itens: list[dict]) -> dict:
    """Quantos cortes aprovados esperam uma data e quantos já têm algo na fila de publicação."""
    try:
        fila = ler_fila(pasta)
    except (OSError, ValueError, KeyError, TypeError):
        fila = []  # um postagens.json ilegível aparece na tela de programar, com o motivo
    do_corte = {i["numero"]: [f for f in fila if f.numero == i["numero"]] for i in itens}
    return {
        "para_programar": sum(1 for i in itens if i["estado"] == "aprovado" and falta_agendar(do_corte[i["numero"]])),
        "programados": sum(1 for na_fila in do_corte.values() if redes_ativas(na_fila)),
    }


def _assunto_pedido(andamento: dict) -> dict:
    opcoes = andamento.get("opcoes") or {}
    return {"sobre": str(opcoes.get("sobre") or ""), "sem_assunto": [str(a) for a in opcoes.get("sem_assunto") or []]}


def resumo_da_tela(pasta: Path, montando: Callable[[str, int], bool]) -> dict:
    andamento, vivo = _andamento(pasta)
    try:
        cortes = ler_aprovados(pasta) if (pasta / "aprovados.json").is_file() else []
        aviso = None
    except (OSError, ValueError, KeyError, TypeError) as erro:
        cortes, aviso = [], f"episódio ilegível: {erro}"
    itens, opinioes = [], _opinioes(pasta)
    for c in cortes:
        video = pasta_do_corte(pasta, c) / CORTE_MP4
        estado, motivo = _estado_do_corte(pasta, c, andamento, montando(pasta.name, c.numero), vivo)
        itens.append({
            "numero": c.numero, "titulo": c.titulo, "inicio": c.inicio, "fim": c.fim, "data": c.data or "",
            "estado": estado, "motivo": motivo, **telas.do_corte(pasta_do_corte(pasta, c)).medidas,
            "video": str(video.stat().st_mtime_ns) if video.is_file() else None,  # muda quando o corte é refeito
            "nota": None, "porque": "", **opinioes.get(c.numero, {}),
        })
    return {
        "nome": pasta.name, "duracao": _duracao(pasta), "formato": telas.do_episodio(pasta).nome, "cortes": itens, "aviso": aviso, **_programacao(pasta, itens),
        **_assunto_pedido(andamento), "fotos_esperando": 0 if vivo or aviso or not cortes else _fotos_esperando(pasta),
        "modificado": max((a.stat().st_mtime for a in (pasta / ANDAMENTO, pasta / "aprovados.json", pasta / "episodio.json")
                           if a.is_file()), default=0.0),
        "andamento": {
            "estado": andamento.get("estado"), "passo": andamento.get("passo") or "", "mensagem": andamento.get("mensagem") or "",
            "avisos": [str(a) for a in andamento.get("avisos") or []], "pedido": andamento.get("pedido") or "", "vivo": vivo,
        } if andamento else None,
    }


@roteador.get("/inicio")
def inicio(requisicao: Request) -> dict:
    estado = requisicao.app.state
    base = Path(estado.cortes)
    pastas = [p for p in base.iterdir() if p.is_dir() and any((p / n).is_file() for n in ("aprovados.json", "episodio.json"))] \
        if base.is_dir() else []
    episodios = [resumo_da_tela(p, estado.fila.montando_corte) for p in pastas]
    return {
        "passos": list(PASSOS), "pedidos": [asdict(i) for i in estado.producao.itens()],
        "episodios": sorted(episodios, key=lambda e: e["modificado"], reverse=True),
        "formatos": [{**t.medidas, "descricao": telas.DESCRICOES[t.nome]} for t in telas.FORMATOS.values()],
        "formato_do_canal": telas.por_nome(config.atual().video_formato).nome,
        "pode_fazer": estado.pode_fazer, "videos": _videos_no_computador() if estado.pode_fazer else [],
    }


# --- fazer os cortes --------------------------------------------------------------------------------------------


def _videos_no_computador() -> list[str]:
    """Os vídeos das pastas de programas e de entrada, do mais novo para o mais antigo. A tela só escolhe desta lista."""
    achados: dict[str, float] = {}
    for pasta in (caminhos.PROGRAMAS, caminhos.ENTRADA):
        if pasta.is_dir():
            for a in pasta.iterdir():
                if a.is_file() and a.suffix.lower() in entrada.EXTENSOES:
                    achados[str(a)] = a.stat().st_mtime
    return sorted(achados, key=lambda a: -achados[a])[:50]


class Alvo(BaseModel):
    alvo: str = Field(min_length=1, max_length=2000)


class PedidoFazer(Alvo):
    quantos: int | None = Field(None, ge=1, le=20)
    direito: bool = False  # "este vídeo é meu ou posso usar", marcado na tela
    fotos: bool = False  # "baixar as fotos livres que combinam", marcado na tela
    sobre: str | None = Field(None, max_length=assunto.LIMITE)  # só trechos sobre isto; vazio: os melhores
    estilo: Literal["", *ESTILOS] = ""  # a aparência dos cortes deste episódio; vazio: a do canal
    formato: Literal["", *telas.FORMATOS] = ""  # o tamanho do vídeo dos cortes deste episódio; vazio: o do canal


def _exigir_pasta(requisicao: Request) -> None:
    if not requisicao.app.state.pode_fazer:
        raise HTTPException(409, OUTRA_PASTA)


def _sem_espacos(alvo: str) -> str:
    alvo = alvo.strip()
    if not e_link(alvo) and alvo not in _videos_no_computador():
        raise HTTPException(422, "Cole o link do vídeo, começando com https://, ou escolha um vídeo da lista.")
    if e_link(alvo) and any(c.isspace() for c in alvo):
        raise HTTPException(422, "Cole um link só, sem espaços.")
    return alvo


def _conferir_link(estado, link: str) -> dict:
    if entrada.ja_baixado(link) is not None:
        return {"titulo": entrada.ler_origem(entrada.ja_baixado(link)).get("titulo") or link, "canal": "", "canal_id": "",
                "duracao": None, "autorizado": True}
    try:
        origem, _ = estado.consultar_video(link)
    except entrada.ErroEntrada as erro:
        raise HTTPException(422, str(erro)) from erro
    return {"titulo": origem.titulo or link, "canal": origem.canal, "duracao": origem.duracao,
            "canal_id": origem.canal_id if origem.site.casefold() == "youtube" else "",
            "autorizado": entrada.canal_autorizado(origem, config.atual().auto_canais)}


@roteador.post("/fazer/consultar")
def consultar(corpo: Alvo, requisicao: Request) -> dict:
    """Título, canal e duração, sem baixar nada, e se o canal já está liberado no clipline.toml."""
    _exigir_pasta(requisicao)
    alvo = _sem_espacos(corpo.alvo)
    if not e_link(alvo):
        return {"titulo": Path(alvo).stem, "canal": "", "canal_id": "", "duracao": None, "autorizado": True}
    return _conferir_link(requisicao.app.state, alvo)


@roteador.post("/fazer", status_code=202)
def fazer(corpo: PedidoFazer, requisicao: Request) -> dict:
    _exigir_pasta(requisicao)
    alvo = _sem_espacos(corpo.alvo)
    titulo = Path(alvo).stem
    if e_link(alvo):
        dados = _conferir_link(requisicao.app.state, alvo)
        if not dados["autorizado"] and not corpo.direito:
            raise HTTPException(403, "Confirme que o vídeo é seu ou que você pode usá-lo.")
        titulo = dados["titulo"]
    return _pedir(requisicao.app.state.producao, alvo, titulo, corpo.quantos, e_link(alvo) and corpo.direito,
                  fotos=corpo.fotos, sobre=None if corpo.sobre is None else assunto.limpar(corpo.sobre), estilo=corpo.estilo, formato=corpo.formato)


def _pedir(producao: Producao, *pedido, **extra) -> dict:
    try:
        return asdict(producao.pedir(*pedido, **extra))
    except JaPedido as erro:
        raise HTTPException(409, str(erro)) from erro


class Clique(BaseModel):
    """Corpo JSON obrigatório: outra página não dispara nada sem passar pelo preflight."""

    confirmado: Literal[True]


@roteador.post("/fazer/{id}/parar")
def parar(id: str, corpo: Clique, requisicao: Request) -> dict:
    try:
        return asdict(requisicao.app.state.producao.parar_item(id))
    except KeyError:
        raise NaoEncontrado("pedido não encontrado") from None


class Continuar(Clique):
    fotos: bool = False  # o clique em "colocar as fotos"


@roteador.post("/episodios/{ep}/continuar", status_code=202)
def continuar(ep: str, corpo: Continuar, requisicao: Request) -> dict:
    _exigir_pasta(requisicao)
    pasta = resolver_episodio(requisicao.app.state.cortes, ep)
    if travada(pasta / TRAVA, IDADE_DA_TRAVA):
        raise HTTPException(409, "Este episódio já está sendo feito.")
    producao = requisicao.app.state.producao
    antes = [i for i in producao.itens() if i.episodio == pasta.name]
    # Quem marcou as fotos no pedido que parou não precisa marcar de novo para continuar.
    fotos = corpo.fotos or any(i.fotos for i in antes)
    # Um pedido de mais cortes que parou continua sendo o mesmo pedido: o `fazer` sabe o que dele já entrou.
    mais = next((i.mais for i in antes if i.mais and i.estado not in (PRONTO, *ATIVOS)), None)
    estilo = next((i.estilo for i in antes if i.estilo), "")
    formato = next((i.formato for i in antes if i.formato), "")
    return _pedir(producao, str(pasta), pasta.name, episodio=pasta.name, fotos=fotos, mais=mais, estilo=estilo, formato=formato)


class MaisCortes(Clique):
    quantos: int = Field(ge=1, le=10)
    fotos: bool = False  # "baixar as fotos livres que combinam", marcado na tela


@roteador.post("/episodios/{ep}/mais", status_code=202)
def mais_cortes(ep: str, corpo: MaisCortes, requisicao: Request) -> dict:
    """Mais cortes de um episódio que já tem os dele. Os que existem não mudam."""
    _exigir_pasta(requisicao)
    estado = requisicao.app.state
    pasta = resolver_episodio(estado.cortes, ep)
    if travada(pasta / TRAVA, IDADE_DA_TRAVA):
        raise HTTPException(409, "Este episódio já está sendo feito.")
    try:
        cortes = ler_aprovados(pasta) if (pasta / "aprovados.json").is_file() else []
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise HTTPException(422, f"Não consegui ler o episódio: {erro}") from erro
    if not cortes:
        raise HTTPException(409, "Este episódio ainda não tem cortes.")
    if any(estado.fila.montando_corte(pasta.name, c.numero) for c in cortes):
        raise HTTPException(409, "Um corte deste episódio está sendo montado. Espere terminar.")
    return _pedir(estado.producao, str(pasta), pasta.name, episodio=pasta.name, fotos=corpo.fotos, mais=corpo.quantos)


# --- um corte ---------------------------------------------------------------------------------------------------


@roteador.get("/episodios/{ep}/cortes/{n}/capa")
def capa(ep: str, n: int, requisicao: Request) -> FileResponse:
    """A capa do corte, pequena, guardada em trabalho/ e refeita quando o corte.mp4 ou a escolha muda: a que o dono
    escolheu, a de maior nota ou, se ninguém separou capas ainda, um quadro do começo."""
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    video = pasta / bloco.pasta / CORTE_MP4
    if not video.is_file():
        raise NaoEncontrado("corte não montado")
    destino = caminhos.garantir_escrita(pasta / bloco.pasta / TRABALHO / CAPA, base_extra=requisicao.app.state.cortes)
    with _TRAVA_DA_CAPA:
        melhor = capas.melhor_imagem(pasta / bloco.pasta)
        marcas = [video, *([melhor, melhor.with_name(capas.ARQUIVO)] if melhor else [])]
        if not destino.is_file() or destino.stat().st_mtime < max(m.stat().st_mtime for m in marcas):
            try:
                if melhor:
                    _diminuir(melhor, destino)
                else:
                    requisicao.app.state.gerar_capa(video, destino)
            except (ErroMidia, OSError) as erro:
                raise NaoEncontrado("não consegui tirar um quadro deste vídeo") from erro
    return FileResponse(destino, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


def _diminuir(imagem: Path, destino: Path) -> None:
    from PIL import Image

    provisorio = destino.with_name("capa.tmp.jpg")
    with Image.open(imagem) as aberta:
        aberta.thumbnail((LARGURA_DA_CAPA, LARGURA_DA_CAPA * 4))
        aberta.convert("RGB").save(provisorio, quality=88)
    provisorio.replace(destino)


def gerar_capa(video: Path, destino: Path) -> None:
    provisorio = destino.with_name("capa.tmp.jpg")
    executar_ffmpeg(["-y", "-ss", "1.5", "-i", str(video), "-frames:v", "1", "-vf", f"scale={LARGURA_DA_CAPA}:-2",
                     "-q:v", "4", str(provisorio)], timeout=60)
    provisorio.replace(destino)


def _capas_do_corte(ep: str, n: int, dados: dict | None, mudou: bool = False) -> dict:
    if dados is None:
        return {"prontas": False, "mudou": mudou, "escolhida": None, "capas": []}
    endereco = f"/api/episodios/{quote(ep)}/cortes/{n}/capas"
    return {"prontas": True, "mudou": False, "escolhida": dados["escolhida"], "capas": [
        {"numero": c["numero"], "tempo": c["tempo_ms"] / 1000, "nota": c["nota"], "rosto": c["rosto"], "olhos": c["olhos"],
         "imagem": f"{endereco}/{c['numero']}.jpg?v={dados['video'][:12]}"} for c in dados["capas"]]}


@roteador.get("/episodios/{ep}/cortes/{n}/capas")
def listar_capas(ep: str, n: int, requisicao: Request) -> dict:
    """Os três quadros para escolher. `prontas` falso: ninguém separou ainda ou, com `mudou`, o vídeo não é mais o
    dos quadros guardados (peça com POST)."""
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    destino = pasta / bloco.pasta
    return _capas_do_corte(ep, n, capas.ler(destino), capas.de_outra_versao(destino))


@roteador.post("/episodios/{ep}/cortes/{n}/capas", status_code=202)
def separar_capas(ep: str, n: int, corpo: Clique, requisicao: Request):
    """Mede o vídeo e separa os quadros, na fila do painel (uns 10 segundos por corte)."""
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    estado = requisicao.app.state

    def executar(progresso: Callable[[str], None]) -> Resultado:
        progresso("Procurando os melhores quadros…")
        try:
            quantas = len(capas.garantir(pasta / bloco.pasta, base=estado.cortes)["capas"])
        except (ErroMidia, OSError, ValueError, ImportError) as erro:
            return Resultado("erro", f"não separei quadros para a capa: {motivo_curto(erro)}", [], None)
        return Resultado("pronto", f"{quantas} {'quadro separado' if quantas == 1 else 'quadros separados'} para a capa", [], None)

    try:
        return estado.fila.pedir_tarefa(TIPO_CAPAS, pasta, [n], executar).como_dict()
    except PedidoAtivo:
        return JSONResponse({"detail": "Os quadros deste corte já estão sendo separados."}, status_code=409)


@roteador.get("/episodios/{ep}/cortes/{n}/capas/{numero}.jpg")
def imagem_da_capa(ep: str, n: int, numero: int, requisicao: Request) -> FileResponse:
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    arquivo = pasta / bloco.pasta / TRABALHO / capas.PASTA / f"capa-{numero}.jpg"
    if not arquivo.is_file():
        raise NaoEncontrado("capa não encontrada")
    return FileResponse(arquivo, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


class EscolhaDeCapa(BaseModel):
    numero: int | None  # null: nenhuma, e cada rede volta a usar a dela


@roteador.put("/episodios/{ep}/cortes/{n}/capas")
def escolher_capa(ep: str, n: int, corpo: EscolhaDeCapa, requisicao: Request) -> dict:
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    try:
        dados = capas.escolher(pasta / bloco.pasta, corpo.numero, base=requisicao.app.state.cortes)
    except ValueError as erro:
        raise HTTPException(409, f"Não deu para escolher: {erro}.") from erro
    return _capas_do_corte(ep, n, dados)


@roteador.get("/episodios/{ep}/cortes/{n}/conferencia")
def conferido(ep: str, n: int, requisicao: Request) -> dict:
    """O que a conferência automática achou neste corte.mp4; `feita` falso se ela ainda não olhou este vídeo."""
    pasta, bloco = _pasta_do_corte(requisicao, ep, n)
    relatorio = conferencia.ler_relatorio(pasta / bloco.pasta)
    itens = [i for estado in (conferencia.FALHA, conferencia.AVISO) for i in relatorio.de(estado)] if relatorio else []
    return {"feita": relatorio is not None, "itens": [
        {"grave": i.estado == conferencia.FALHA, "mensagem": i.mensagem, "conserto": i.conserto, "em": i.em} for i in itens]}


class PedidoRefazer(BaseModel):
    """Um só: o botão pronto, vários botões da aparência (montados de uma vez) ou o pedido com as palavras da pessoa."""

    botao: Literal["outra-musica", "musica-mais-baixa", "sem-imagens", *BOTOES] | None = None
    botoes: list[Literal[*BOTOES]] = Field(default_factory=list, max_length=40)
    texto: str = Field("", max_length=2000)


def _da_aparencia(botoes: list[str], pasta: Path, corte: Corte) -> ajustes.Ajuste:
    receita = ler_receita(pasta_do_corte(pasta, corte) / TRABALHO)
    if "com-gancho" in botoes and not (receita.gancho or receita.visual.get("gancho_texto")):
        raise HTTPException(422, "Este corte ainda não tem um gancho. Escreva: muda o gancho para \"a sua frase\".")
    return ajustes.Ajuste(visual=mudar_visual.dos_botoes(botoes, receita.visual))


def _do_botao(botao: str, pasta: Path, corte: Corte) -> ajustes.Ajuste:
    if botao == "sem-imagens":
        return ajustes.Ajuste(sem_imagens=True)
    if botao == "outra-musica":
        return ajustes.Ajuste(clima=corte.clima)
    if botao in BOTOES:
        return _da_aparencia([botao], pasta, corte)
    musica = ler_receita(pasta_do_corte(pasta, corte) / TRABALHO).musica
    if musica is None:
        raise HTTPException(422, "Este corte está sem música.")
    if musica.volume_db <= VOLUME_MINIMO:
        raise HTTPException(422, "A música já está no volume mais baixo.")
    return ajustes.Ajuste(volume_db=max(VOLUME_MINIMO, musica.volume_db - MENOS_VOLUME))


def escolher_motor() -> motor.Motor:
    atual = config.atual()
    return motor.Motor(motor.sem_conversa(atual.auto_motor), atual.auto_modelo)


@roteador.post("/episodios/{ep}/cortes/{n}/refazer", status_code=202)
def refazer(ep: str, n: int, corpo: PedidoRefazer, requisicao: Request):
    pasta, _ = _pasta_do_corte(requisicao, ep, n)
    estado = requisicao.app.state
    texto = " ".join(corpo.texto.split())
    if [bool(corpo.botao), bool(corpo.botoes), bool(texto)].count(True) != 1:
        raise HTTPException(422, "Escreva o que mudar ou escolha um dos botões.")
    corte = next(c for c in ler_aprovados(pasta) if c.numero == n)
    entendido = ajustes.sem_agente(pasta, n, texto) if texto else None
    try:
        escolhido = estado.escolher_motor() if texto and entendido is None else motor.Motor("sessao")
    except ErroAgente as erro:
        raise HTTPException(422, SEM_AGENTE) from erro
    if texto:
        pedido = entendido or texto
    else:
        pedido = _da_aparencia(corpo.botoes, pasta, corte) if corpo.botoes else _do_botao(corpo.botao, pasta, corte)
    return _refazer_na_fila(estado, pasta, n, pedido, escolhido)


def _refazer_na_fila(estado, pasta: Path, n: int, pedido: ajustes.Ajuste | str, escolhido: motor.Motor):
    def executar(progresso: Callable[[str], None]) -> Resultado:
        feito = ajustes.aplicar(pasta, n, pedido, escolhido, estado.deps_refazer(), dono=True,
                                pasta_musicas=estado.pasta_musicas, avisar=progresso)
        return Resultado("pronto" if feito.estado == "pronto" else "erro", feito.mensagem, feito.avisos, None)

    try:
        return estado.fila.pedir_tarefa(TIPO, pasta, [n], executar).como_dict()
    except PedidoAtivo:
        return JSONResponse({"detail": "Este corte já está sendo montado. Espere terminar."}, status_code=409)


# --- tirar uma frase --------------------------------------------------------------------------------------------


@roteador.get("/episodios/{ep}/cortes/{n}/frases")
def frases_do_corte(ep: str, n: int, requisicao: Request) -> dict:
    """O que é dito no corte, frase por frase, e quais podem sair. Vazio num corte ainda não preparado."""
    pasta, _ = _pasta_do_corte(requisicao, ep, n)
    corte = next(c for c in ler_aprovados(pasta) if c.numero == n)
    if not (pasta_do_corte(pasta, corte) / TRABALHO / NOME_ARQUIVO).is_file():
        return {"frases": []}
    try:
        return {"frases": tirar.para_a_tela(pasta, corte, ajustes._nomes())}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise HTTPException(422, f"Não consegui ler as frases deste corte: {erro}") from erro


class PedidoFrases(Clique):
    """As frases tocadas, pelo começo e pelo fim no episódio."""

    tirar: list[tuple[float, float]] = Field(default_factory=list, max_length=20)
    devolver: list[tuple[float, float]] = Field(default_factory=list, max_length=20)


@roteador.post("/episodios/{ep}/cortes/{n}/frases", status_code=202)
def mudar_frases(ep: str, n: int, corpo: PedidoFrases, requisicao: Request):
    pasta, _ = _pasta_do_corte(requisicao, ep, n)
    if not corpo.tirar and not corpo.devolver:
        raise HTTPException(422, "Toque numa frase primeiro.")
    ajuste = ajustes.Ajuste(tirar_frases=tuple(corpo.tirar), devolver_frases=tuple(corpo.devolver))
    return _refazer_na_fila(requisicao.app.state, pasta, n, ajuste, motor.Motor("sessao"))


def preparar_estado(
    app, cortes: Path, producao: Producao | None = None, consultar_video: Callable = entrada.consultar,
    deps_refazer: Callable[[], Dependencias] = Dependencias, pode_fazer: bool | None = None,
) -> None:
    app.state.producao = producao or Producao(cortes)
    app.state.pode_fazer = Path(cortes).resolve() == caminhos.CORTES.resolve() if pode_fazer is None else pode_fazer
    app.state.consultar_video = consultar_video
    app.state.deps_refazer = deps_refazer
    app.state.gerar_capa = gerar_capa
    app.state.escolher_motor = escolher_motor
