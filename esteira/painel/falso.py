"""O `fazer` de mentira dos testes de ponta a ponta: diz os passos e termina, sem baixar nem montar nada."""

import json
import threading
from pathlib import Path

from esteira import entrada
from esteira.fazer import PASSOS, PRONTO, Dependencias
from esteira.painel.producao import Dizer, Producao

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


def opcoes(cortes: Path, montar) -> dict:
    return {
        "producao": Producao(cortes, _executar), "pode_fazer": True, "consultar_video": _consultar,
        "deps_refazer": lambda: Dependencias(refazer_video=montar, remontar=montar, conferir=None, capas=None),
    }
