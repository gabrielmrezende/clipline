"""Quem fala: a boca nos quadros, a voz e a continuidade entre as câmeras."""

import numpy as np
import pytest

from esteira import quem_fala, rostos
from esteira.enquadrar import TrechoVoz
from esteira.quem_fala import NAO_SEI, Fala, Movimento, como_vozes, decidir, escolher_ligacao, juntar_trocas_rapidas, ligar_pela_boca, movimento_da_boca
from esteira.rostos import Deteccao

FALANDO, OUVINDO = 0.14, 0.04


def mexer(pessoa, inicio, fim, valor):
    return [Movimento(inicio + i / 15, pessoa, valor) for i in range(int((fim - inicio) * 15))]


def pessoas_de(falas, inicio, fim):
    """Quem fala em cada segundo."""
    return [next(f.pessoa for f in falas if f.inicio <= t + 0.5 < f.fim) for t in np.arange(inicio, fim)]


def test_no_plano_aberto_fala_quem_mexe_a_boca():
    vistos = [*mexer("P1", 0, 10, FALANDO), *mexer("P2", 0, 10, OUVINDO), *mexer("P3", 0, 10, OUVINDO)]
    falas = decidir(vistos, [], [], {}, 0, 10)
    assert [f.pessoa for f in falas] == ["P1"] and falas[0].certeza > 0.9


def test_troca_de_quem_fala_no_mesmo_plano():
    vistos = [*mexer("P1", 0, 8, FALANDO), *mexer("P2", 0, 8, OUVINDO), *mexer("P1", 8, 16, OUVINDO), *mexer("P2", 8, 16, FALANDO)]
    quem = pessoas_de(decidir(vistos, [], [], {}, 0, 16), 0, 16)
    assert quem[:7] == ["P1"] * 7 and quem[9:] == ["P2"] * 7


def test_quem_falava_no_plano_fechado_continua_no_aberto():
    """No aberto, as bocas não decidem (rostos pequenos, de lado): vale a pessoa dos planos fechados vizinhos."""
    duvida = quem_fala.MEIO
    vistos = [*mexer("P1", 0, 8, FALANDO), *mexer("P1", 8, 13, duvida), *mexer("P2", 8, 13, duvida), *mexer("P1", 13, 20, FALANDO)]
    assert set(pessoas_de(decidir(vistos, [], [], {}, 0, 20), 0, 20)) == {"P1"}


def test_duas_bocas_iguais_e_nenhuma_pista_e_ninguem():
    vistos = [*mexer("P1", 0, 10, FALANDO), *mexer("P2", 0, 10, FALANDO)]
    assert set(pessoas_de(decidir(vistos, [], [], {}, 0, 10), 0, 10)) == {None}


def test_narracao_em_off_nao_e_de_quem_aparece():
    vistos = [*mexer("P1", 0, 12, 0.0), *mexer("P2", 0, 12, 0.0)]
    assert set(pessoas_de(decidir(vistos, [], [], {}, 0, 12), 0, 12)) == {None}


def test_silencio_nao_troca_quem_fala():
    vistos = [*mexer("P1", 0, 6, FALANDO), *mexer("P2", 0, 6, OUVINDO), *mexer("P1", 6, 9, 0.0), *mexer("P2", 6, 9, FALANDO),
              *mexer("P1", 9, 15, FALANDO), *mexer("P2", 9, 15, OUVINDO)]
    assert set(pessoas_de(decidir(vistos, [(6.0, 9.0)], [], {}, 0, 15), 0, 15)) == {"P1"}


def test_voz_ligada_decide_quando_a_boca_nao_aparece():
    vozes = [TrechoVoz(0, 10, "V1"), TrechoVoz(10, 20, "V2")]
    vistos = [*mexer("P1", 0, 20, quem_fala.MEIO), *mexer("P2", 0, 20, quem_fala.MEIO)]
    quem = pessoas_de(decidir(vistos, [], vozes, {"V1": "P1", "V2": "P2"}, 0, 20), 0, 20)
    assert quem[:9] == ["P1"] * 9 and quem[11:] == ["P2"] * 9


def test_vozes_erradas_nao_se_ligam_a_ninguem():
    """Rótulos que não acompanham as bocas não ganham pessoa, e a boca decide sozinha."""
    vistos = [*mexer("P1", 0, 20, FALANDO), *mexer("P2", 0, 20, OUVINDO), *mexer("P1", 20, 40, OUVINDO), *mexer("P2", 20, 40, FALANDO)]
    vozes = [TrechoVoz(i, i + 1, f"V{1 + i % 2}") for i in range(40)]
    ligacao = escolher_ligacao(ligar_pela_boca(vistos, vozes, 0, 40), {})
    assert ligacao == {}
    quem = pessoas_de(decidir(vistos, [], vozes, ligacao, 0, 40), 0, 40)
    assert quem[:19] == ["P1"] * 19 and quem[21:] == ["P2"] * 19


def test_uma_voz_so_para_todos_nao_vira_quem_fala_mais():
    """O separador juntou as duas pessoas na V1: ela não pode ser ligada a quem fala 75% do tempo."""
    vistos = [*mexer("P1", 0, 30, FALANDO), *mexer("P2", 0, 30, OUVINDO), *mexer("P1", 30, 40, OUVINDO), *mexer("P2", 30, 40, FALANDO)]
    assert escolher_ligacao(ligar_pela_boca(vistos, [TrechoVoz(0, 40, "V1")], 0, 40), {}) == {}
    sozinha = mexer("P1", 0, 30, FALANDO)
    assert escolher_ligacao(ligar_pela_boca(sozinha, [TrechoVoz(0, 30, "V1")], 0, 30), {}) == {"V1": "P1"}


def test_ligacao_por_sorte_cai_com_o_resto_das_vozes():
    """V1 combinou com P1, mas V2 e V3, que soam muito mais, não combinam com ninguém: a separação não presta."""
    def acordo(vitorias):
        return quem_fala.Acordo(vitorias * 1.0, vitorias)

    sorte = {("V1", "P1"): acordo(20), ("V2", "P1"): acordo(20), ("V2", "P2"): acordo(20), ("V3", "P1"): acordo(15),
             ("V3", "P2"): acordo(25)}
    assert escolher_ligacao(sorte, {}) == {} and escolher_ligacao(sorte, {"V9": "P9"}) == {"V9": "P9"}
    boa = {("V1", "P1"): acordo(40), ("V2", "P2"): acordo(40), ("V3", "P1"): acordo(3), ("V3", "P3"): acordo(3)}
    assert escolher_ligacao(boa, {}) == {"V1": "P1", "V2": "P2"}


def test_troca_rapida_mostra_todos_e_a_vez_longa_nao():
    def montar(*vezes):
        falas, t = [], 0.0
        for pessoa, duracao in vezes:
            falas.append(Fala(t, t + duracao, pessoa, 0.9))
            t += duracao
        return [(f.pessoa, f.fim - f.inicio) for f in juntar_trocas_rapidas(falas)]

    assert montar(("P1", 20), (None, 0.5), ("P2", 2), (None, 0.5), ("P1", 20)) == [("P1", 20), (None, 3), ("P1", 20)]
    assert montar(("P1", 20), (None, 0.5), ("P2", 4), ("P1", 20)) == [("P1", 20), (None, 0.5), ("P2", 4), ("P1", 20)]
    assert montar(("P2", 2), ("P1", 20), ("P2", 1)) == [("P2", 2), ("P1", 20), ("P2", 1)]  # as pontas do corte


def test_ligacao_aprende_em_plano_com_varios_rostos():
    vistos = [*mexer("P1", 0, 10, FALANDO), *mexer("P2", 0, 10, OUVINDO)]
    somas = ligar_pela_boca(vistos, [TrechoVoz(0, 10, "V1")], 0, 10)
    assert escolher_ligacao(somas, {}) == {"V1": "P1"}
    assert escolher_ligacao(somas, {"V1": "P2"}) == {"V1": "P2"}  # a correção do dono manda


def test_sem_certeza_vira_voz_sem_pessoa():
    trechos, donos = como_vozes([Fala(0, 5, "P1", 0.9), Fala(5, 8, None, 0.4)])
    assert [t.voz for t in trechos] == ["P1", NAO_SEI] and donos == {"P1": "P1"}


def _rosto(abertura, dx=0, dy=0):
    """Um rosto alinhado de brinquedo: textura fixa, olhos e uma boca que abre `abertura` pixels."""
    rng = np.random.default_rng(3)
    imagem = np.kron(rng.integers(120, 160, (32, 32)), np.ones((4, 4))).astype(np.uint8)
    imagem[40:50, 36:52] = imagem[40:50, 76:92] = 40
    imagem[93 - abertura:93 + abertura + 2, 50:78] = 30
    return np.roll(imagem, (dy, dx), axis=(0, 1))


def test_boca_que_abre_mede_mais_que_cabeca_que_anda():
    falando = np.mean(movimento_da_boca([_rosto(a) for a in (0, 5, 1, 6, 2, 5)]))
    andando = np.mean(movimento_da_boca([_rosto(2, dx=d, dy=d // 2) for d in (0, 1, 2, 3, 2, 1)]))
    parado = np.mean(movimento_da_boca([_rosto(2)] * 6))
    assert falando > quem_fala.MEIO and parado == pytest.approx(0, abs=1e-6) and andando < falando / 3


# --- trilhas e identidade ---

A, B, L = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]


def det(tempo, x, assinatura, y=0.3, altura=0.2):
    return Deteccao(tempo, x, y, altura / 2, altura, assinatura)


def test_um_quadro_ruim_nao_cria_outra_pessoa():
    ruim = [0.1, 0.3, 0.95]
    dets = [det(i * 0.5, 0.3, ruim if i == 4 else A) for i in range(10)]
    assert set(rostos.agrupar(dets, {})[0]) == {"P1", "P2"}
    caminhos = rostos.trilhas(dets, [0, 5])
    assert len(caminhos) == 1 and set(rostos.agrupar_trilhas(dets, caminhos, {})[0]) == {"P1"}


def test_mesma_pessoa_no_plano_fechado_e_no_aberto():
    dets = [det(i * 0.5, 0.5, A, altura=0.3) for i in range(10)]
    dets += [d for i in range(10, 20) for d in (det(i * 0.5, 0.2, A, altura=0.12), det(i * 0.5, 0.8, B, altura=0.12))]
    pessoas, _ = rostos.agrupar_trilhas(dets, rostos.trilhas(dets, [0, 5, 10]), {})
    assert pessoas[0] == pessoas[10] != pessoas[11]


def test_quem_aparece_junto_nunca_e_a_mesma_pessoa():
    parecido = [0.95, 0.3, 0.0]
    dets = [d for i in range(6) for d in (det(i * 0.5, 0.2, A), det(i * 0.5, 0.8, parecido))]
    pessoas, _ = rostos.agrupar_trilhas(dets, rostos.trilhas(dets, [0, 3]), {})
    assert len(set(pessoas)) == 2


def test_quadro_misturado_na_troca_de_camera_nao_divide_a_pessoa():
    """Aos 5,0 s, a troca de câmera pega a imagem no meio: a mesma pessoa no lugar antigo e no novo."""
    dets = [det(i * 0.5, 0.17, A, altura=0.12) for i in range(11)] + [det(5 + i * 0.5, 0.6, A, altura=0.3) for i in range(8)]
    caminhos = rostos.trilhas(dets, [0, 10])
    assert len(caminhos) == 2
    assert set(rostos.agrupar_trilhas(dets, caminhos, {})[0]) == {"P1"}


def test_interprete_colada_na_tela_nao_conta():
    """Fica no mesmo lugar enquanto as outras câmeras trocam; a mesa com câmera fixa e cortes de fala não é isso."""
    dets, limites = [], [0, 5, 10, 15]
    for i in range(30):
        cena = i // 10
        dets.append(det(i * 0.5, 0.3 + 0.2 * cena, [A, B, A][cena], altura=0.3))
        dets.append(det(i * 0.5, 0.14, L, y=0.8, altura=0.07))
    caminhos = rostos.trilhas(dets, limites)
    colados = rostos.colados_na_tela(dets, caminhos, limites)
    assert {dets[caminhos[n][0]].altura for n in colados} == {0.07} and len(colados) == 3

    fixa = [d for i in range(30) for d in (det(i * 0.5, 0.3, A), det(i * 0.5, 0.7, B))]
    assert rostos.colados_na_tela(fixa, rostos.trilhas(fixa, limites), limites) == set()


def test_mosaico_que_encolhe_e_cresce_nao_e_gente_colada():
    """Medido numa chamada de quatro janelas: encolhidas, meio segundo grandes, encolhidas de novo, grandes."""
    limites = [0.0, 20.7, 21.2, 24.6, 40.0]
    pequenas, grandes = [(0.31, 0.17, 0.2), (0.73, 0.21, 0.2)], [(0.28, 0.22, 0.27), (0.76, 0.26, 0.25)]
    dets = [Deteccao(t / 2, x, y, altura * 0.6, altura, [1.0 - i, float(i)]) for t in range(80)
            for i, (x, y, altura) in enumerate(grandes if 20.7 <= t / 2 < 21.2 or t / 2 >= 24.6 else pequenas)]
    assert rostos.colados_na_tela(dets, rostos.trilhas(dets, limites), limites) == set()


def test_boca_que_mexe_uns_segundos_na_fala_longa_de_outra_voz_nao_ganha_a_tela():
    """Medido no mosaico de quatro: P1 leva a mão ao rosto por 3 s enquanto V2, ainda sem pessoa, fala por 22 s."""
    vozes = [TrechoVoz(0, 10, "V1"), TrechoVoz(10, 32, "V2")]
    falas = [Fala(0, 10, "P3", 1), Fala(10, 20, None, 0.5), Fala(20, 23, "P1", 0.9), Fala(23, 32, None, 0.5)]
    soltas = quem_fala.sem_palpite_solto(falas, vozes, {"V1": "P3"}, 0, 32)
    assert [f.pessoa for f in soltas] == ["P3", None, None, None]
    assert quem_fala.sem_palpite_solto(falas, vozes, {}, 0, 32) == falas  # sem ligação nenhuma, vale a boca

    curta = [TrechoVoz(0, 10, "V1"), TrechoVoz(10, 14, "V2")]  # quem falou pouco, mas com a boca certa o tempo todo
    falas = [Fala(0, 10, "P3", 1), Fala(10, 14, "P1", 0.9)]
    assert quem_fala.sem_palpite_solto(falas, curta, {"V1": "P3"}, 0, 14) == falas


# --- quando quase só uma pessoa fala, ou a boca quase não aparece ---


def test_quem_fala_quase_o_tempo_todo_se_liga_se_ninguem_a_contradiz():
    """Uma pessoa responde por um minuto e a outra só pergunta: a primeira "combina" com qualquer voz, e a folga sobre o
    acaso é pequena. O que decide é nunca haver outra boca mexendo enquanto a dela está parada."""
    vistos = [*mexer("P1", 0, 40, FALANDO), *mexer("P2", 0, 40, OUVINDO), *mexer("P2", 40, 46, FALANDO), *mexer("P1", 40, 46, OUVINDO)]
    vozes = [TrechoVoz(0, 40, "V1"), TrechoVoz(40, 46, "V2")]
    assert escolher_ligacao(ligar_pela_boca(vistos, vozes, 0, 46), {}) == {"V1": "P1", "V2": "P2"}


def test_outra_boca_mexendo_por_segundos_desfaz_a_ligacao():
    vistos = [*mexer("P1", 0, 40, FALANDO), *mexer("P2", 0, 40, OUVINDO), *mexer("P2", 40, 46, FALANDO), *mexer("P1", 40, 46, OUVINDO)]
    uma_voz_para_os_dois = [TrechoVoz(0, 46, "V1")]
    acordos = ligar_pela_boca(vistos, uma_voz_para_os_dois, 0, 46)
    assert acordos["V1", "P1"].contrario >= 5 and escolher_ligacao(acordos, {}) == {}


def test_ligacao_pela_maioria_do_que_se_decidiu():
    vozes = [TrechoVoz(0, 30, "V1")]
    poucas = [[Fala(0, 6, "P1", 0.8), Fala(6, 12, None, 0.4), Fala(12, 20, "P1", 0.8)]]
    assert quem_fala.ligar_pela_maioria(poucas, vozes, {}) == {"V1": "P1"}
    assert quem_fala.ligar_pela_maioria([[Fala(0, 5, "P1", 0.8)]], vozes, {}) == {}  # pouco tempo
    dividida = [[Fala(0, 20, "P1", 0.8), Fala(20, 24, "P2", 0.8)]]
    assert quem_fala.ligar_pela_maioria(dividida, vozes, {}) == {}  # a mesma voz teve uma fala longa de outra pessoa
    assert quem_fala.ligar_pela_maioria(poucas, vozes, {"V2": "P1"}) == {"V2": "P1"}  # a pessoa já tem voz


def test_a_boca_que_some_no_meio_da_fala_nao_muda_a_tela():
    falas = [Fala(0, 6, "P1", 0.9), Fala(6, 12, None, 0.4), Fala(12, 20, "P1", 0.9)]
    uma = [TrechoVoz(0, 20, "V1")]
    assert [(f.inicio, f.fim, f.pessoa) for f in quem_fala.continuar_com_a_mesma_voz(falas, uma)] == [(0, 20, "P1")]
    outra = [TrechoVoz(0, 7, "V1"), TrechoVoz(7, 11, "V2"), TrechoVoz(11, 20, "V1")]
    assert len(quem_fala.continuar_com_a_mesma_voz(falas, outra)) == 3
    assert len(quem_fala.continuar_com_a_mesma_voz(falas, [])) == 3  # sem as vozes, só um instante passa
    curta = [Fala(0, 6, "P1", 0.9), Fala(6, 8, None, 0.4), Fala(8, 20, "P1", 0.9)]
    assert len(quem_fala.continuar_com_a_mesma_voz(curta, [])) == 1


def test_quem_passa_no_fundo_nao_ganha_a_fala():
    from esteira.leitura import Leitura
    from esteira.modelos import Corte

    perto = [Deteccao(t, 0.4, 0.4, 0.15, 0.3, [1.0, 0.0]) for t in range(20)]
    fundo = [Deteccao(t, 0.8, 0.4, 0.04, 0.08, [0.0, 1.0]) for t in range(3)]
    lido = Leitura(Corte(1, "x", 0, 20, "leve"), [], [*perto, *fundo], [list(range(20)), list(range(20, 23))],
                   [[t, n, 0.1] for t in range(3) for n in (0, 1)])
    donos = ["P1"] * 20 + ["P2"] * 3
    assert lido.de_passagem(donos) == {"P2"} and {m.pessoa for m in lido.movimentos(donos)} == {"P1"}
    lado_a_lado = Leitura(lido.corte, [], [*perto, *[Deteccao(t, 0.8, 0.4, 0.12, 0.25, [0.0, 1.0]) for t in range(3)]])
    assert lado_a_lado.de_passagem(donos) == set()  # grande: é da conversa, mesmo que apareça pouco
