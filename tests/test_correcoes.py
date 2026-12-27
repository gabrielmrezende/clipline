"""A fala corrigida: onde entra, com que tempo, e o que a pessoa lê sobre ela."""

import json

import pytest

from esteira import correcoes
from esteira.correcoes import Correcao, aplicar, nova
from esteira.modelos import Cue, Palavra
from esteira.transcrever import como_ouvidas, ler_palavras


def falar(texto, inicio=0.0, passo=0.4):
    return [Palavra(p, round(inicio + i * passo, 2), round(inicio + i * passo + 0.3, 2)) for i, p in enumerate(texto.split())]


def textos(palavras):
    return " ".join(p.texto for p in palavras)


@pytest.fixture
def episodio(tmp_path):
    (tmp_path / "transcricao").mkdir()
    palavras = [{"texto": p.texto, "inicio": p.inicio, "fim": p.fim} for p in falar("Ele joga na lata política. E pronto.", 10.0)]
    (tmp_path / "transcricao" / "palavras.json").write_text(json.dumps(palavras), "utf-8")
    return tmp_path


def test_corrige_quem_le_as_palavras_e_nao_a_transcricao(episodio):
    antes = (episodio / "transcricao" / "palavras.json").read_bytes()
    correcoes.guardar(episodio, [nova(como_ouvidas(episodio), 4, 5, ["do", "lixo"], corte=2)])
    assert textos(ler_palavras(episodio)) == "Ele joga na lata do lixo. E pronto."
    assert textos(como_ouvidas(episodio)) == "Ele joga na lata política. E pronto."
    assert (episodio / "transcricao" / "palavras.json").read_bytes() == antes


def test_as_palavras_novas_ficam_no_lugar_das_antigas_sem_encavalar():
    base = falar("na lata política. E pronto.")
    novas = aplicar(base, [nova(base, 2, 3, ["do", "lixo"])])
    assert all(a.fim <= b.inicio + 0.001 for a, b in zip(novas, novas[1:]))
    assert novas[2].inicio == base[2].inicio and novas[3].fim == base[2].fim


def test_usa_o_tempo_que_a_escuta_mediu():
    base = falar("na lata política. E pronto.")
    ouvidas = [Palavra("do", 0.8, 0.9), Palavra("lixo", 0.95, 1.1)]
    c = nova(base, 2, 3, ["do", "lixo"], ouvidas)
    assert [(p.texto, p.inicio, p.fim) for p in c.palavras] == [("do", 0.8, 0.9), ("lixo.", 0.95, 1.1)]
    encavaladas = [Palavra("do", 0.8, 1.1), Palavra("lixo", 0.8, 1.1)]
    c = nova(base, 2, 3, ["do", "lixo"], encavaladas)
    assert c.palavras[0].fim <= c.palavras[1].inicio


def test_fala_que_faltava_entra_na_pausa():
    base = [*falar("eu sento", 0.0), *falar("e pronto", 3.0)]
    sem_tempo = aplicar(base, [nova(base, 2, 2, ["para", "escrever"])])
    assert textos(sem_tempo) == "eu sento para escrever e pronto"
    assert base[1].fim <= sem_tempo[2].inicio and sem_tempo[3].fim <= base[2].inicio
    com_tempo = nova(base, 2, 2, ["para", "escrever"], [Palavra("para", 1.0, 1.2), Palavra("escrever", 1.3, 1.8)])
    assert (com_tempo.inicio, com_tempo.palavras[1].fim) == (1.0, 1.8) and textos(aplicar(base, [com_tempo])).endswith("escrever e pronto")


@pytest.mark.parametrize("de, ate, base", [(0, 0, "e pronto"), (2, 2, "e pronto")])
def test_fala_que_faltava_na_ponta(de, ate, base):
    palavras = falar(base, 5.0)
    novas = aplicar(palavras, [nova(palavras, de, ate, ["foi", "isso"])])
    assert len(novas) == 4 and all(p.fim > p.inicio for p in novas)


def test_o_que_ninguem_disse_sai():
    base = falar("MARTIN SPLITT - isso existe")
    c = nova(base, 0, 3, [])
    assert textos(aplicar(base, [c])) == "isso existe" and "ninguém disse isso" in c.texto


def test_maiuscula_e_ponto_seguem_a_frase():
    base = falar("Acabou. No dudo tanto. Sigue")
    assert nova(base, 1, 3, ["que", "no", "dude"]).ficou == "Que no dude"
    base = falar("foi a fecha. Depois")
    assert nova(base, 2, 3, ["jefa"]).ficou == "jefa."
    base = falar("foi a fecha y ya")
    assert nova(base, 2, 3, ["jefa."]).ficou == "jefa"


def test_transcricao_feita_de_novo_larga_a_correcao_que_nao_bate():
    base = falar("na lata política. E pronto.")
    c = nova(base, 2, 3, ["do", "lixo"])
    assert aplicar(falar("na lata do lixo. E pronto."), [c]) == falar("na lata do lixo. E pronto.")
    deslocada = falar("na lata política. E pronto.", 5.0)
    assert aplicar(deslocada, [c]) == deslocada


def test_guardar_junta_e_a_mais_nova_vence_no_mesmo_ponto(tmp_path):
    base = falar("um dois três quatro")
    correcoes.guardar(tmp_path, [nova(base, 0, 1, ["hum"], corte=1), nova(base, 2, 3, ["treze"], corte=1)])
    correcoes.guardar(tmp_path, [nova(base, 2, 3, ["trinta"], corte=2)])
    assert [(c.era, c.ficou, c.corte) for c in correcoes.ler(tmp_path)] == [("um", "hum", 1), ("três", "trinta", 2)]
    correcoes.guardar(tmp_path, [nova(base, 2, 3, ["três"], corte=3)])  # outro corte, que divide a fala, deixou como estava
    assert [c.ficou for c in correcoes.ler(tmp_path)] == ["hum", "trinta"]


@pytest.mark.parametrize("conteudo", ["", "{", "[]", '{"correcoes": [{"era": "x"}]}', '{"correcoes": 3}'])
def test_arquivo_estragado_nao_para_nada(tmp_path, conteudo):
    (tmp_path / "transcricao").mkdir()
    (tmp_path / "transcricao" / "correcoes.json").write_text(conteudo, "utf-8")
    assert correcoes.ler(tmp_path) == []


def test_a_pessoa_ve_o_que_mudou_no_tempo_do_corte(tmp_path):
    base = falar("Pero no estás haciendo las cosas bien", 100.0)
    correcoes.guardar(tmp_path, [nova(base, 1, 2, ["uno"], como="ouvido em 1 de 6 escutas", muda_sentido=True),
                                 nova(base, 5, 6, ["cosas"])])
    mudanca, = correcoes.no_corte(tmp_path, [(99.0, 99.5), (100.2, 104.0)])
    assert (mudanca["em"], mudanca["ouvido"], mudanca["ficou"]) == (0.7, "no", "uno")
    assert correcoes.linhas([mudanca]) == ["0:00 ouvi “no”, corrigi para “uno” (ouvido em 1 de 6 escutas) [muda o sentido]"]
    assert len(correcoes.no_corte(tmp_path, [(100.0, 104.0)], todas=True)) == 2
    assert correcoes.no_corte(tmp_path, [(300.0, 304.0)]) == []


def test_so_conta_o_que_a_legenda_mostra():
    mudanca = {"em": 1.0, "ate": 1.5, "ouvido": "la fecha", "ficou": "la jefa"}
    tirada = {"em": 1.0, "ate": 1.0, "ouvido": "MARTIN SPLITT", "ficou": ""}
    assert correcoes.na_legenda([mudanca], [Cue(0.5, 2.0, ["esta fue la Jefa,"])]) == [mudanca]
    assert correcoes.na_legenda([mudanca], [Cue(0.5, 2.0, ["esta fue la fecha"])]) == []  # montado antes da correção
    assert correcoes.na_legenda([tirada], [Cue(0.5, 2.0, ["it doesn't"])]) == [tirada]


def test_anotar_refaz_a_lista_sem_repetir(tmp_path):
    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    (trabalho / "edicoes.md").write_text("# Edições automáticas\n\n- pausa\n", "utf-8")
    correcoes.guardar(tmp_path, [nova(falar("la fecha"), 1, 2, ["jefa"])])
    for _ in range(2):
        correcoes.anotar(tmp_path, trabalho, [(0.0, 5.0)])
    texto = (trabalho / "edicoes.md").read_text("utf-8")
    assert texto.startswith("# Edições automáticas\n\n- pausa\n") and texto.count("ouvi “fecha”, corrigi para “jefa”") == 1


# --- título e gancho --------------------------------------------------------------------------------------------


def _troca(era, ficou):
    return Correcao(0.0, 1.0, era, ficou, ())


def test_o_gancho_que_cita_a_fala_errada_e_corrigido():
    assert correcoes.no_texto("Ele joga na lata política!", [_troca("lata política.", "lata do lixo.")]) == ("Ele joga na lata do lixo!", [])
    assert correcoes.no_texto("e no dudo tanto", [_troca("No dudo", "Que no dude")])[0] == "e que no dude tanto"


def test_palavra_solta_no_titulo_so_avisa():
    numero = _troca("300", "the other")
    assert correcoes.no_texto("300 grants: numbers or quality?", [numero]) == ("300 grants: numbers or quality?", [numero])
    assert correcoes.no_texto("Outra coisa", [numero, _troca("no", "uno"), _troca("igual", "igual")]) == ("Outra coisa", [])
