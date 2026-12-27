"""O laço de conferir e consertar dentro do `fazer`: no máximo duas rodadas, e o que sobra é dito."""

import json

from esteira import autoria
from esteira.conferencia import AVISO, FALHA, OK, ARQUIVO, Item, Relatorio, como_dict, marca_do_video
from esteira.receita import ler_receita
from tests.test_fazer import mundo, videos  # noqa: F401


def _conferente(m, respostas):
    """Devolve, por corte, uma resposta de cada vez; grava o relatório como a conferência de verdade."""
    vistos = {}

    def conferir(pasta, numero):
        m.chamadas.append(f"conferir {numero}")
        fila = respostas.get(numero, [])
        k = vistos[numero] = vistos.get(numero, -1) + 1
        itens = fila[min(k, len(fila) - 1)] if fila else [Item("som", OK, "bom")]
        destino = next(p for p in pasta.iterdir() if p.name.startswith(f"{numero:02d}-"))
        r = Relatorio(numero, itens, video=marca_do_video(destino / "corte.mp4"))
        (destino / "trabalho" / ARQUIVO).write_text(json.dumps(como_dict(r)), "utf-8")
        return r

    m.deps.conferir = conferir


BAIXA = [Item("som", FALHA, "a voz está baixa demais", "nivele", acao="voz")]
PRETA = [Item("imagem", FALHA, "tela preta em 0:04", "monte", acao="remontar")]
BOA = [Item("som", OK, "bom")]


def _fazer_json(r):
    return json.loads((r.pasta / "fazer.json").read_text("utf-8"))["cortes"]


def test_corte_bom_so_e_conferido_uma_vez(mundo):  # noqa: F811
    _conferente(mundo, {})
    r = mundo.rodar()
    assert r.estado == "pronto" and mundo.chamadas.count("conferir 1") == 1
    assert _fazer_json(r)["1"]["conferencia"] == "passou"
    mundo.rodar(r.pasta)
    assert mundo.chamadas.count("conferir 1") == 1  # o mesmo vídeo já foi conferido


def test_voz_baixa_e_nivelada_sozinha(mundo):  # noqa: F811
    _conferente(mundo, {1: [BAIXA, BOA]})
    r = mundo.rodar()
    trabalho = r.pasta / "01-o-primeiro" / "trabalho"
    assert ler_receita(trabalho).lufs == -14.0
    assert mundo.chamadas.count("montar 1") == 2 and mundo.chamadas.count("conferir 1") == 2
    assert _fazer_json(r)["1"]["conferencia"] == "passou" and not any("voz está baixa" in a for a in _fazer_json(r)["1"]["avisos"])
    assert autoria.por_que_nao_refazer(trabalho.parent, 1) is None  # o conserto é da esteira: ainda dá para refazer


def test_para_na_segunda_rodada_e_diz_o_que_ficou(mundo):  # noqa: F811
    _conferente(mundo, {1: [PRETA + BAIXA]})
    r = mundo.rodar()
    assert mundo.chamadas.count("montar 1") == 3 and mundo.chamadas.count("conferir 1") == 3
    corte = _fazer_json(r)["1"]
    assert corte["estado"] == "pronto" and corte["conferencia"] == "não passou"
    assert any("não passou na conferência: tela preta" in a for a in corte["avisos"])
    assert _fazer_json(r)["2"]["conferencia"] == "passou"


def test_aviso_nao_monta_de_novo(mundo):  # noqa: F811
    _conferente(mundo, {1: [[Item("som", AVISO, "um pouco baixa", acao="voz")]]})
    mundo.rodar()
    assert mundo.chamadas.count("montar 1") == 1


def test_conserto_que_falha_nao_perde_o_corte(mundo):  # noqa: F811
    _conferente(mundo, {1: [PRETA]})
    mundo.deps.remontar = lambda p, n: "erro: sem espaço"
    r = mundo.rodar()
    corte = _fazer_json(r)["1"]
    assert corte["estado"] == "pronto" and any("não deu para consertar sozinho: sem espaço" in a for a in corte["avisos"])
    assert (r.pasta / "01-o-primeiro" / "corte.mp4").is_file()


def test_ponta_fora_da_frase_e_encaixada(mundo):  # noqa: F811
    _conferente(mundo, {1: [[Item("pontas", FALHA, "começa no meio", acao="trecho")], BOA]})
    r = mundo.rodar()
    assert r.estado == "pronto" and _fazer_json(r)["1"]["conferencia"] == "passou"
