"""Programar de uma vez os cortes aprovados de um episódio.

A garantia é a mesma do bloco Publicar: a confirmação leva a marca do resumo que a pessoa leu, e o painel recusa se
qualquer corte, texto, data ou vídeo mudou desde então. O envio roda na fila do painel, um corte de cada vez.
"""

from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from esteira import config
from esteira.cortar import CORTE_MP4, ler_aprovados, pasta_do_corte
from esteira.painel.fila import PedidoAtivo
from esteira.painel.leitura import resolver_episodio
from esteira.painel.rotas_publicar import RESUMO_MUDOU, Sim, _agora, _itens, _modos, _redes_api
from esteira.painel.troca_musica import Resultado
from esteira.publicar import credenciais, lote, programar
from esteira.publicar.agendar import REDES
from esteira.publicar.fila import INATIVOS, Ocupado, renovar, trava
from esteira.publicar.rodar import TRAVA
from esteira.tela import do_corte

roteador = APIRouter(prefix="/api")

TIPO = "programar"
MAX_CORTES = 60


class ItemDoLote(BaseModel):
    numero: int
    data: str = Field(max_length=30)
    redes: list[Literal["youtube", "instagram", "tiktok"]] = Field(max_length=3)


class PedidoLote(BaseModel):
    itens: list[ItemDoLote] = Field(min_length=1, max_length=MAX_CORTES)


class ConfirmarLote(PedidoLote):
    marca: str
    confirmado: Sim


def _contas(requisicao: Request) -> list[str]:
    ler = getattr(requisicao.app.state, "contas_publicar", None)
    return list(ler() if ler else credenciais.conectadas())


def _ler(funcao, *argumentos):
    """Arquivo do episódio ilegível é um recado para a pessoa, não uma falha do painel."""
    try:
        return funcao(*argumentos)
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise HTTPException(422, f"Não consegui ler o episódio: {erro}") from erro


def _na_tela(data: datetime) -> str:
    return f"{data:%Y-%m-%dT%H:%M}"


def _numeros(texto: str) -> set[int]:
    return {int(n) for n in texto.split(",") if n.strip().isdecimal()}


def _videos(pasta: Path) -> dict[int, str]:
    """A versão do corte.mp4 de cada corte: a capa muda quando ele é refeito."""
    videos = {c.numero: pasta_do_corte(pasta, c) / CORTE_MP4 for c in ler_aprovados(pasta)}
    return {numero: str(v.stat().st_mtime_ns) for numero, v in videos.items() if v.is_file()}


def _medidas(pasta: Path) -> dict[int, dict]:
    """O formato, a largura e a altura de cada corte."""
    return {c.numero: do_corte(pasta_do_corte(pasta, c)).medidas for c in ler_aprovados(pasta)}


def _programados(pasta: Path, videos: dict[int, str], medidas: dict[int, dict]) -> list[dict]:
    """Os cortes que têm algo valendo na fila, com o estado de cada rede."""
    achados = []
    for corte in sorted(ler_aprovados(pasta), key=lambda c: c.numero):
        itens = _itens(pasta, corte.numero)
        if any(i["estado"] not in INATIVOS for i in itens):
            achados.append({"numero": corte.numero, "titulo": corte.titulo, "video": videos.get(corte.numero),
                           **medidas.get(corte.numero, {}), "itens": itens})
    return achados


@roteador.get("/episodios/{ep}/programar")
def proposta(ep: str, requisicao: Request, inicio: date | None = None, hora: time = lote.HORA_PADRAO,
             intervalo: int = 1, calendario: bool = True, fora: str = "") -> dict:
    estado = requisicao.app.state
    pasta = resolver_episodio(estado.cortes, ep)
    zona, agora, contas = config.zona_do_canal(), _agora(requisicao), _contas(requisicao)
    hoje = agora.astimezone(zona).date()
    ritmo = lote.Ritmo(inicio or hoje + timedelta(days=1), hora.replace(tzinfo=None), intervalo, calendario)
    if problema := lote.conferir_ritmo(ritmo, agora, zona):
        raise HTTPException(422, f"{problema[0].upper()}{problema[1:]}.")
    linhas = _ler(programar.propor, pasta, Path(estado.cortes), contas, ritmo, agora, zona, _numeros(fora))
    videos, medidas = _ler(_videos, pasta), _ler(_medidas, pasta)
    return {
        "fuso": config.cidade_do_canal(), "fuso_id": config.atual().fuso, "hoje": hoje.isoformat(), "inicio": ritmo.inicio.isoformat(),
        "hora": f"{ritmo.hora:%H:%M}", "intervalo": ritmo.intervalo, "contas": contas, "modos": _modos(requisicao),
        "itens": [{
            "numero": l.numero, "titulo": l.titulo, "video": videos.get(l.numero),
            **medidas.get(l.numero, {}), "data": _na_tela(l.data), "do_calendario": l.do_calendario, "redes": l.redes, "livres": l.livres, "sem_conta": l.sem_conta,
            "problemas": l.problemas,
            "falhas": [{"rede": i.rede, "erro": i.erro} for i in l.falhas],
        } for l in linhas],
        "programados": _ler(_programados, pasta, videos, medidas),
    }


def _conferir(requisicao: Request, pasta: Path, corpo: PedidoLote, modos: dict) -> list[programar.Conferido]:
    numeros = [i.numero for i in corpo.itens]
    if len(set(numeros)) != len(numeros):
        raise HTTPException(422, "O mesmo corte aparece duas vezes.")
    contas, agora = _contas(requisicao), _agora(requisicao)
    escolhas = [programar.Escolha(i.numero, i.data.replace("T", " "), tuple(r for r in REDES if r in i.redes))
                for i in corpo.itens]
    return [_ler(programar.conferir, pasta, e, contas, modos, agora) for e in escolhas]


def _recusados(conferidos: list[programar.Conferido]) -> JSONResponse | None:
    com_problema = [{"numero": c.escolha.numero, "problemas": c.problemas} for c in conferidos if c.pedido is None]
    if not com_problema:
        return None
    return JSONResponse({"detail": "Há cortes que ainda não dá para programar.", "recusados": com_problema}, status_code=422)


@roteador.post("/episodios/{ep}/programar/resumo")
def resumo_do_lote(ep: str, corpo: PedidoLote, requisicao: Request):
    """O resumo de cada corte da proposta já editada, e a marca do conjunto."""
    pasta = resolver_episodio(requisicao.app.state.cortes, ep)
    modos = _modos(requisicao)
    conferidos = _conferir(requisicao, pasta, corpo, modos)
    if recusa := _recusados(conferidos):
        return recusa
    return {
        "marca": programar.marca_do_lote(conferidos), "modos": modos,
        "itens": [{"numero": c.escolha.numero, "titulo": c.titulo, "data": _na_tela(c.pedido.data),
                   "redes": c.pedido.redes, "resumo": c.texto} for c in conferidos],
    }


def _resultado(feitos: list[programar.Feito]) -> Resultado:
    falhas = [f"Corte {f.numero}: {f.erro}" for f in feitos if f.erro]
    certos = len(feitos) - len(falhas)
    mensagem = f"{certos} de {len(feitos)} programados"
    return Resultado("pronto" if certos else "erro", mensagem, falhas, None)


@roteador.post("/episodios/{ep}/programar", status_code=202)
def confirmar_o_lote(ep: str, corpo: ConfirmarLote, requisicao: Request):
    estado = requisicao.app.state
    pasta = resolver_episodio(estado.cortes, ep)
    modos = _modos(requisicao)
    conferidos = _conferir(requisicao, pasta, corpo, modos)
    if any(c.pedido is None for c in conferidos) or programar.marca_do_lote(conferidos) != corpo.marca:
        return JSONResponse({"detail": RESUMO_MUDOU}, status_code=409)

    def executar(progresso):
        arquivo_da_trava = getattr(estado, "trava_publicar", TRAVA)

        def avancar(posicao: int, total: int, titulo: str) -> None:
            progresso(f"Programando {posicao} de {total}: {titulo}")
            renovar(arquivo_da_trava)

        try:
            with trava(arquivo_da_trava):
                feitos = programar.confirmar_lote(
                    pasta, conferidos, _contas(requisicao), modos, _redes_api(requisicao),
                    agora=lambda: _agora(requisicao), avancar=avancar, base=estado.cortes)
        except Ocupado:
            return Resultado("erro", "Outra publicação em andamento. Tente em alguns minutos.", [], None)
        return _resultado(feitos)

    try:
        tarefa = estado.fila.pedir_tarefa(TIPO, pasta, [c.escolha.numero for c in conferidos], executar)
    except PedidoAtivo:
        return JSONResponse({"detail": "Já há um agendamento destes cortes em andamento."}, status_code=409)
    return tarefa.como_dict()
