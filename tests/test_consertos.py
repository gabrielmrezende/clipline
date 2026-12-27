"""O laço de conferir e consertar dentro do `fazer`: no máximo duas rodadas, e o que sobra é dito."""

import json

import pytest

from esteira import autoria, consertos
from esteira.conferencia import AVISO, FALHA, OK, PULADO, ARQUIVO, Item, Relatorio, como_dict, marca_do_video
from esteira.conferir_quadro import donos_do_plano
from esteira.leitura import QuemOnde
from esteira.modelos import Corte, Palavra
from esteira.planos import Plano
from esteira.quadro import INTEIRO, Fonte, disposicao
from esteira.quem_fala import Fala
from esteira.receita import Receita, ler_receita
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


FORA_DA_FRASE = [Item("pontas", FALHA, "começa no meio", acao="trecho")]


def _inicio(pasta):
    return json.loads((pasta / "aprovados.json").read_text("utf-8"))["cortes"][0]["inicio"]


def _comecar_no_meio(m, respostas):
    """Um corte já montado que começa no meio de uma frase, como se a escolha tivesse errado; daí, a conferência."""
    pasta = m.rodar(quantos=1).pasta
    dados = json.loads((pasta / "aprovados.json").read_text("utf-8"))
    dados["cortes"][0]["inicio"] = 2.5
    (pasta / "aprovados.json").write_text(json.dumps(dados), "utf-8")
    m.chamadas.clear()
    _conferente(m, {1: respostas})
    return m.rodar(pasta)


def test_ponta_fora_da_frase_e_encaixada(mundo):  # noqa: F811
    r = _comecar_no_meio(mundo, [FORA_DA_FRASE, BOA])
    assert _fazer_json(r)["1"]["conferencia"] == "passou" and _inicio(r.pasta) == 2.0
    assert mundo.chamadas.count("montar 1") == 1


def test_trecho_que_piorou_volta_com_o_aprovados(mundo):  # noqa: F811
    r = _comecar_no_meio(mundo, [FORA_DA_FRASE, FORA_DA_FRASE + PRETA])
    assert _fazer_json(r)["1"]["conferencia"] == "não passou" and _inicio(r.pasta) == 2.5
    assert mundo.chamadas.count("montar 1") == 1
    assert not any("tela preta" in a for a in _fazer_json(r)["1"]["avisos"])


def test_conserto_que_nao_muda_nada_nao_confere_de_novo(mundo):  # noqa: F811
    _conferente(mundo, {1: [FORA_DA_FRASE, BOA]})  # o trecho já está na frase: não há o que encaixar
    r = mundo.rodar(quantos=1)
    assert mundo.chamadas.count("conferir 1") == 1 and _fazer_json(r)["1"]["conferencia"] == "não passou"


# --- a regra que compara duas versões do mesmo corte --------------------------------------------------------------

LEGENDA_NO_ROSTO = Item("legenda", FALHA, "a legenda passa por cima do rosto", acao="quadro")
PESSOA_FORA = Item("quem-fala", FALHA, "quem fala está na tela em só 61% da fala")
SEM_TROCAR = Item("ritmo", AVISO, "55 s sem trocar de plano")


def _rel(*itens, **medidas):
    return Relatorio(1, list(itens) or [Item("som", OK, "bom")], medidas)


@pytest.mark.parametrize("antes, depois, melhor", [
    (_rel(LEGENDA_NO_ROSTO), _rel(), True),
    (_rel(LEGENDA_NO_ROSTO), _rel(LEGENDA_NO_ROSTO), False),  # empate: fica a que já existia
    (_rel(LEGENDA_NO_ROSTO), _rel(PESSOA_FORA), False),  # a pessoa errada na tela é pior que a legenda no rosto
    (_rel(LEGENDA_NO_ROSTO, Item("quadro", FALHA, "cortado")), _rel(PESSOA_FORA), False),  # e que duas menores
    (_rel(PESSOA_FORA), _rel(LEGENDA_NO_ROSTO, SEM_TROCAR), True),
    (_rel(LEGENDA_NO_ROSTO), _rel(SEM_TROCAR), True),  # um aviso a mais não segura a falha que saiu
    (_rel(LEGENDA_NO_ROSTO, SEM_TROCAR), _rel(LEGENDA_NO_ROSTO), True),
    (_rel(LEGENDA_NO_ROSTO), _rel(Item("legenda", PULADO, "não deu para medir")), False),  # não medir não é melhorar
    (_rel(rosto_de_quem_fala=0.30), _rel(rosto_de_quem_fala=0.12), False),
    (_rel(rosto_de_quem_fala=0.12), _rel(rosto_de_quem_fala=0.30), True),
    (_rel(rosto_de_quem_fala=0.30), _rel(rosto_de_quem_fala=0.301), False),  # do mesmo tamanho: empate
])
def test_qual_das_duas_versoes_fica(antes, depois, melhor):
    assert consertos.comparar(antes, depois)[0] is melhor


def test_falha_igual_mas_menor_ganha():
    """As duas reprovam por não mostrar quem fala; numa são 16 s, na outra 3 s."""
    def fora(segundos):
        return _rel(PESSOA_FORA, quem_fala=[[t * 0.25, 0.0, "P1", False] for t in range(int(segundos * 4))])

    assert consertos.comparar(fora(16), fora(3))[0] is True
    assert consertos.comparar(fora(3), fora(16))[0] is False


def test_mudar_so_a_imagem_nao_e_julgado_pelo_som():
    """O Whisper ouve um pouco diferente a cada vez: isso não pode derrubar um conserto que só mexeu no enquadramento."""
    ouvido = Item("palavras", FALHA, "não se ouve \"its all part of\"")
    assert consertos.comparar(_rel(LEGENDA_NO_ROSTO), _rel(ouvido), consertos.SOM)[0] is True


# --- o que o agente viu ao olhar o corte pronto -----------------------------------------------------------------------


def _mesa(*falas):
    lugares = {"P1": (0.25, 0.4, 0.08, 0.16), "P2": (0.75, 0.4, 0.08, 0.16)}
    return QuemOnde([Fala(a, b, p, 0.9) for a, b, p in falas], {p: [[t * 0.5, *lugar] for t in range(20)] for p, lugar in lugares.items()})


def _no(pessoa, x):
    return Plano(0.0, 10.0, x, 0.4, 1.0, None, [{"quadro": "cheio", "pessoa": pessoa, "rosto": [x, 0.4, 0.08, 0.16]}])


def test_pessoa_errada_leva_o_plano_para_quem_fala_ou_abre_a_imagem():
    fonte = Fonte(1920, 1080)
    quem = _mesa((0.0, 9.0, "P1"), (9.0, 10.0, "P2"))
    errado = consertos.plano_para_quem_olhou(_no("P2", 0.75), quem, fonte, 1240)
    assert donos_do_plano(quem, errado, fonte, 1240) in ({"P1"}, None)
    # pela medida, a pessoa já era a certa: alguém está enganado, e a imagem inteira serve aos dois
    aberto = consertos.plano_para_quem_olhou(_no("P1", 0.25), quem, fonte, 1240)
    assert disposicao(aberto) == INTEIRO and (aberto.inicio, aberto.fim) == (0.0, 10.0)
    assert consertos.plano_para_quem_olhou(aberto, quem, fonte, 1240) == aberto  # já mostra todos: não há o que fazer
    assert consertos.plano_para_quem_olhou(_no("P1", 0.25), quem, Fonte(1080, 1920), 1240) == _no("P1", 0.25)


def test_a_reclamacao_so_mexe_no_plano_daquele_segundo(tmp_path):
    planos = [Plano(100.0, 105.0, 0.2, 0.5, 1.0), Plano(105.0, 110.0, 0.8, 0.5, 1.0)]
    receita = Receita(faixas=[(100.0, 103.0), (104.0, 110.0)], planos=planos, legenda=[], musica=None)
    assert consertos.planos_nos_instantes(tmp_path, receita, [], [1.0]) == {100.0}
    assert consertos.planos_nos_instantes(tmp_path, receita, [], [4.5]) == {105.0}  # um segundo saiu do meio
    assert consertos.planos_nos_instantes(tmp_path, receita, [], [3.5, 8.0]) == {100.0, 105.0}


def test_frase_pela_metade_vai_ate_o_proximo_ponto():
    palavras = [Palavra(t, i, i + 0.4) for i, t in enumerate("Um dois três. Quatro cinco. Seis sete oito nove. Dez.".split())]
    corte = Corte(1, "x", 3.0, 4.4, "leve", "", [])
    assert consertos.frase_inteira(palavras, corte, True, 1.0, 20.0) == (3.0, 8.4)
    assert consertos.frase_inteira(palavras, corte, False, 1.0, 20.0) == (0.0, 4.4)
    assert consertos.frase_inteira(palavras, corte, True, 1.0, 5.0) is None  # não cabe
    no_meio = Corte(1, "x", 3.4, 7.4, "leve", "", [])
    assert consertos.frase_inteira(palavras, no_meio, True, 1.0, 20.0) == (3.0, 8.4)  # primeiro, as fronteiras que já se sabem


# --- voltar atrás ---------------------------------------------------------------------------------------------------


def _tudo(destino):
    return {a.relative_to(destino).as_posix(): a.read_bytes() for a in sorted(destino.rglob("*")) if a.is_file()}


def test_conserto_que_piora_e_desfeito_inteiro(mundo):  # noqa: F811
    """O defeito real: a legenda parecia tapar o rosto, o conserto trocou a pessoa da tela, e a versão pior ficou."""
    vistas = []

    def olhar_antes(pasta, numero):
        vistas.append(_tudo(pasta / "01-o-primeiro"))

    _conferente(mundo, {1: [BAIXA, BAIXA + [PESSOA_FORA, SEM_TROCAR]]})
    conferir = mundo.deps.conferir

    def conferir_e_guardar(pasta, numero):
        r = conferir(pasta, numero)
        if numero == 1:
            olhar_antes(pasta, numero)
        return r

    mundo.deps.conferir = conferir_e_guardar
    r = mundo.rodar(quantos=1)
    destino = r.pasta / "01-o-primeiro"
    avisos = _fazer_json(r)["1"]["avisos"]
    assert any("voz está baixa" in a for a in avisos) and not any("61%" in a or "55 s" in a for a in avisos)
    assert ler_receita(destino / "trabalho").lufs is None  # a receita também voltou
    assert _tudo(destino) == vistas[0]  # nada da versão descartada ficou, nem o relatório dela
    assert autoria.por_que_nao_refazer(destino, 1) is None
    assert any("voltei" in f for f in mundo.falas)
    antes = list(mundo.chamadas)
    mundo.rodar(r.pasta)
    assert mundo.chamadas == antes  # rodar de novo não repete o conserto que não serviu


def test_tenta_a_outra_acao_a_partir_da_versao_que_ficou(mundo):  # noqa: F811
    _conferente(mundo, {1: [PRETA + BAIXA, PRETA + BAIXA + [PESSOA_FORA], PRETA]})
    r = mundo.rodar(quantos=1)
    assert ler_receita(r.pasta / "01-o-primeiro" / "trabalho").lufs == -14.0
    avisos = _fazer_json(r)["1"]["avisos"]
    assert any("tela preta" in a for a in avisos) and not any("voz está baixa" in a or "61%" in a for a in avisos)


def test_aviso_da_montagem_descartada_sai_da_lista(mundo):  # noqa: F811
    montar, vezes = mundo.montador, []

    def com_alerta(pasta, numero, forcar=False):
        vezes.append(1)
        montar(pasta, numero, forcar)
        return "ok com alertas: o gancho escrito não apareceu" if len(vezes) == 1 else "ok com alertas: 0:12 sem rosto"

    mundo.montador = com_alerta
    _conferente(mundo, {1: [BAIXA, BOA]})
    avisos = _fazer_json(mundo.rodar(quantos=1))["1"]["avisos"]
    assert "0:12 sem rosto" in avisos and not any("não apareceu" in a for a in avisos)


def test_conferencia_que_quebra_depois_do_conserto_tambem_volta(mundo):  # noqa: F811
    _conferente(mundo, {1: [BAIXA]})
    conferir, vezes = mundo.deps.conferir, []

    def quebrar(pasta, numero):
        vezes.append(1)
        if len(vezes) == 2:
            raise ValueError("a placa caiu")
        return conferir(pasta, numero)

    mundo.deps.conferir = quebrar
    r = mundo.rodar(quantos=1)
    assert ler_receita(r.pasta / "01-o-primeiro" / "trabalho").lufs is None
    assert any("não deu para consertar sozinho: a placa caiu" in a for a in _fazer_json(r)["1"]["avisos"])


def test_queda_no_meio_do_conserto_nao_vira_trabalho_da_pessoa(mundo):  # noqa: F811
    """Sem desfazer antes, os arquivos pela metade pareceriam uma mudança da pessoa, e o corte ficaria assim para sempre."""
    _conferente(mundo, {1: [BAIXA, BAIXA, BOA]})
    remontar = mundo.deps.remontar

    def cair(pasta, numero):
        raise KeyboardInterrupt

    mundo.deps.remontar = cair
    with pytest.raises(KeyboardInterrupt):
        mundo.rodar(quantos=1)
    mundo.deps.remontar = remontar
    pasta = next(mundo.cortes.iterdir())
    (pasta / ".fazer.trava").unlink(missing_ok=True)
    r = mundo.rodar(pasta)
    assert r.estado == "pronto" and _fazer_json(r)["1"]["conferencia"] == "passou"
    assert not any("você já mexeu" in a for a in _fazer_json(r)["1"]["avisos"])


def test_video_aberto_quando_ia_voltar(mundo, monkeypatch):  # noqa: F811
    """A versão de antes continua guardada, nenhum outro conserto passa por cima dela, e a próxima rodada a devolve."""
    from esteira import versao_anterior

    def preso(origem, destino):
        raise PermissionError(32, "em uso")

    _conferente(mundo, {1: [BAIXA + PRETA, BAIXA + PRETA + [PESSOA_FORA], BAIXA]})
    monkeypatch.setattr(versao_anterior, "_trocar_video", preso)
    r = mundo.rodar(quantos=1)
    destino = r.pasta / "01-o-primeiro"
    assert versao_anterior.guardada(destino) and mundo.chamadas.count("montar 1") == 2
    assert any("Feche o vídeo e rode de novo" in a for a in _fazer_json(r)["1"]["avisos"])
    monkeypatch.undo()
    assert versao_anterior.recuperar(r.pasta) == ["01-o-primeiro"] and ler_receita(destino / "trabalho").lufs is None


def test_o_que_a_pessoa_mudou_durante_a_conferencia_nao_se_perde(mundo):  # noqa: F811
    _conferente(mundo, {1: [BAIXA, BAIXA + [PESSOA_FORA]]})
    conferir, vezes = mundo.deps.conferir, []

    def editar_junto(pasta, numero):
        vezes.append(1)
        if len(vezes) == 2:
            (pasta / "01-o-primeiro" / "post.md").write_text("mudei agora", "utf-8")
        return conferir(pasta, numero)

    mundo.deps.conferir = editar_junto
    r = mundo.rodar(quantos=1)
    assert (r.pasta / "01-o-primeiro" / "post.md").read_text("utf-8") == "mudei agora"
