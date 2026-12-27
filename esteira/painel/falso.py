"""O `fazer` de mentira dos testes de ponta a ponta: diz os passos e termina, sem baixar nem montar nada."""

import json
import threading
import time
from pathlib import Path

from esteira import entrada
from esteira.fazer import PASSOS, PRONTO, Dependencias
from esteira.painel.producao import Dizer, Producao
from esteira.publicar.config import PADRAO
from esteira.publicar.http import Resultado

PAUSA = 0.4  # segundos em cada passo: o bastante para a tela mostrar o andamento


def _executar(argumentos: list[str], dizer: Dizer, parar: threading.Event, ambiente: dict[str, str]) -> int:
    for texto in PASSOS.values():
        dizer(texto)
        if parar.wait(PAUSA):
            return 1
    if argumentos[0] == "fazer":
        dados = {"estado": PRONTO, "mensagem": "1 corte pronto", "pasta": None, "cortes": {}}
        for linha in json.dumps(dados, indent=2).splitlines():
            dizer(linha)
    return 0


def _consultar(link: str) -> tuple[entrada.Origem, Path]:
    origem = entrada.Origem(link, "Conversa de teste", "Canal de Teste", "2026-01-01", "", "Youtube", "teste", 3600.0,
                            canal_id="UCteste")
    return origem, Path("teste.mp4")


class RedeFalsa:
    """Diz que recebeu o vídeo, sem falar com rede nenhuma."""

    def __init__(self, estado: str) -> None:
        self.estado = estado

    def publicar(self, video, textos, data, modo, **extras) -> Resultado:
        time.sleep(PAUSA)
        return Resultado(self.estado, "", "teste")


def publicacao(cortes: Path) -> dict:
    """Contas, redes e trava de mentira. Sem isto, um clique no painel de teste chegaria às contas de verdade."""
    return {
        "contas_publicar": lambda: ["youtube", "instagram", "tiktok"],
        "redes_publicar": lambda: {"youtube": RedeFalsa("privado"), "instagram": RedeFalsa("publicado"),
                                   "tiktok": RedeFalsa("rascunho")},
        "modos_publicar": lambda: dict(PADRAO),
        "trava_publicar": Path(cortes) / "publicar.trava",
    }


def opcoes(cortes: Path, montar) -> dict:
    return {
        "producao": Producao(cortes, _executar), "pode_fazer": True, "consultar_video": _consultar,
        "deps_refazer": lambda: Dependencias(refazer_video=montar, remontar=montar, conferir=None, capas=None),
    }
