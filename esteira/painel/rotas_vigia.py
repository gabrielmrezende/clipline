"""A vigia vista pelo painel: está ligada, quando olhou por último e o que fez. Só leitura: ligar mexe no agendador do
computador, e isso o dono faz no terminal."""

from fastapi import APIRouter, Request

from esteira import config, vigia, vigia_comandos

roteador = APIRouter(prefix="/api")
ULTIMOS = 5


def _ligada() -> bool | None:
    try:
        return vigia_comandos.onde_esta() is not None
    except Exception:  # sem agendador, sem permissão: a tela diz que não deu para conferir
        return None


@roteador.get("/vigia")
def ver_vigia(requisicao: Request) -> dict:
    ajustes = config.atual()
    resposta = {"ligada": _ligada(), "olhou": "", "mensagem": "", "canais": len(ajustes.auto_canais),
                "por_dia": ajustes.vigia_por_dia, "na_fila": 0, "videos": [],
                "comando": vigia_comandos.comando("vigiar --ligar")}
    try:
        estado = vigia.ler(requisicao.app.state.cortes)
    except (vigia.ErroVigia, OSError):  # a próxima rodada conserta; a tela não cai por isso
        return resposta
    videos = sorted((v for v in estado.videos.values() if v.estado != vigia.FILA), key=lambda v: v.quando, reverse=True)
    campos = ("titulo", "estado", "motivo", "quando", "pasta", "prontos", "precisam")
    return {**resposta, "olhou": estado.olhou, "mensagem": estado.mensagem,
            "na_fila": sum(v.estado == vigia.FILA for v in estado.videos.values()),
            "videos": [{c: getattr(v, c) for c in campos} for v in videos[:ULTIMOS]]}
