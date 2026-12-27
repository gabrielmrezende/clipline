"""A vigia com o `fazer` de verdade: só o download, a transcrição, a montagem e o agente são falsos."""

import json
from datetime import datetime, timedelta

import pytest

from esteira import fazer, vigia
from esteira.motor import Motor
from esteira.novidades import Ficha, NaLista
from tests.test_fazer import CANAL, Agente, _baixador, mundo, videos  # noqa: F401 (fixtures)

ID = "abcdefghijk"
LIGOU = datetime(2026, 12, 1, 12, 0).astimezone()


@pytest.fixture
def canal(mundo):  # noqa: F811
    baixados, lista, recados = [], [], []
    mundo.deps.baixar = _baixador(mundo, CANAL, baixados)
    mundo.ajustar(auto_canais=(CANAL,), auto_quadro="Meu Podcast")
    relogio = {"agora": LIGOU}

    def rodar(motor=None, passou=timedelta(hours=2)):
        relogio["agora"] += passou
        return vigia.rodar(vigia.Dependencias(
            listar=lambda _: [list(lista), []], livre=lambda _: 500 * vigia.GB, agora=lambda: relogio["agora"],
            consultar=lambda _: Ficha(CANAL, 3600.0, LIGOU + timedelta(hours=1), False, False),
            motor=lambda: motor or Motor("claude", executar=Agente()), chamar=lambda *a: recados.append(a),
            fazer=lambda alvo, m, dizer: fazer.fazer(alvo, m, deps=mundo.deps, avisar=dizer),
            base=mundo.cortes, pasta_entrada=mundo.deps.pasta_entrada))

    rodar(passou=timedelta(0))
    lista.append(NaLista(ID, "Entrevista: o Senado?", 3600.0, False))
    return rodar, baixados, recados


def test_do_canal_ao_corte_pronto(canal, mundo):  # noqa: F811
    rodar, baixados, recados = canal
    video = rodar().videos[ID]
    assert (video.estado, video.pasta) == (vigia.PRONTO, "Meu Podcast 01 - Entrevista o Senado")
    assert video.prontos + video.precisam == len(fazer.ler_andamento(mundo.cortes / video.pasta)["cortes"]) >= 1
    rodar(passou=timedelta(days=1))
    assert len(baixados) == 1 and len(recados) == 1


def test_sem_motor_baixa_transcreve_e_deixa_a_pergunta(canal, mundo):  # noqa: F811
    rodar, baixados, recados = canal
    video = rodar(Motor("sessao")).videos[ID]
    pasta = mundo.cortes / video.pasta
    assert video.estado == vigia.ESCOLHER and (pasta / "transcricao" / "palavras.json").is_file()
    assert (pasta / "agente" / "cortes.pedido.md").is_file()
    assert recados == [("Um episódio precisa de você", "Entrevista: o Senado?")]
    # depois a pessoa clica em Continuar, já com um agente instalado: a vigia não refaz nem avisa de novo
    assert mundo.rodar(pasta).estado == fazer.PRONTO
    rodar(passou=timedelta(days=1))
    assert len(baixados) == 1 and len(recados) == 1


def test_agente_que_falha_e_volta_continua_de_onde_parou(canal, mundo):  # noqa: F811
    rodar, baixados, _ = canal

    def limite(*_):
        return json.dumps({"type": "result", "is_error": True, "result": "limite da assinatura"})

    estado = rodar(Motor("claude", executar=limite))
    assert (estado.videos[ID].estado, estado.videos[ID].tentativas) == (vigia.FILA, 1) and estado.videos[ID].motivo
    assert rodar().videos[ID].estado == vigia.PRONTO
    assert len(baixados) == 1 and mundo.chamadas.count("transcrever") == 1


def test_link_que_a_pessoa_colou_antes_e_dela(canal, mundo):  # noqa: F811
    rodar, baixados, recados = canal
    assert mundo.rodar(f"https://youtu.be/{ID}").estado == fazer.PRONTO
    assert rodar().videos[ID].estado == vigia.SEU and len(baixados) == 1 and recados == []
