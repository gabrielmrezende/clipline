from esteira.modelos import Corte, Palavra
from esteira.validar import acaba_frase, validar_trecho


def frase(inicio=0.0, palavras=61):
    lista = [Palavra("Fim.", inicio, inicio + 0.5)]
    t = inicio + 2
    for i in range(palavras):
        texto = "fim." if i == palavras - 1 else "palavra"
        lista.append(Palavra(texto, t, t + 0.9))
        t += 1
    return lista + [Palavra("Depois", t + 1, t + 1.5)]


def corte(inicio, fim):
    return Corte(1, "t", inicio, fim, "leve")


def test_aceita_trecho_correto():
    p = frase()
    assert validar_trecho(p, corte(p[1].inicio, p[-2].fim), 500) == []


def test_recusa_duracao_fora_de_60_a_120():
    p = frase(palavras=30)
    assert any("duração" in x for x in validar_trecho(p, corte(p[1].inicio, p[-2].fim), 500))


def test_recusa_tempo_alem_do_video():
    p = frase()
    assert any("vídeo" in x for x in validar_trecho(p, corte(p[1].inicio, p[-2].fim), 10))


def test_recusa_fim_no_meio_da_frase():
    p = frase()
    assert any("fim" in x for x in validar_trecho(p, corte(p[1].inicio, p[-3].fim), 500))


def test_recusa_inicio_no_meio_da_frase():
    p = frase()
    assert any("início" in x for x in validar_trecho(p, corte(p[5].inicio, p[-2].fim), 500))


def test_recusa_trecho_sem_palavras():
    assert any("palavras" in x for x in validar_trecho([], corte(0, 70), 500))


def test_clima_invalido_na_validacao():
    p = frase()
    for clima in ("Leve", "inspiradora", ""):
        c = Corte(1, "t", p[1].inicio, p[-2].fim, clima)
        assert validar_trecho(p, c, 500) == ["clima fora de leve, tenso, inspirador, reflexivo"]
    for clima in ("leve", "tenso", "inspirador", "reflexivo"):
        assert validar_trecho(p, Corte(1, "t", p[1].inicio, p[-2].fim, clima), 500) == []


def test_gancho_com_citacao_que_nao_foi_dita():
    p = frase()
    c = corte(p[1].inicio, p[-2].fim)
    c.gancho = "Ele disse “palavra palavra”"
    assert validar_trecho(p, c, 500) == []
    c.gancho = "Ele disse “outra coisa”"
    assert ["não está na fala" in x for x in validar_trecho(p, c, 500)] == [True]


def _conversa(texto, vozes):
    return [Palavra(t, k * 0.3, k * 0.3 + 0.3, voz=v) for k, (t, v) in enumerate(zip(texto.split(), vozes))]


def test_sem_pontuacao_a_troca_de_voz_acaba_a_frase():
    p = _conversa("a gente viu isso ontem mas eu acho que não", "AAAAABBBBB")
    assert [i for i in range(len(p) - 1) if acaba_frase(p, i)] == [4]


def test_o_aham_no_meio_nao_acaba_a_frase():
    assert not any(acaba_frase(p, i) for p in [_conversa("a gente viu isso aham ontem de manhã cedo", "AAAABAAAA")] for i in range(8))


def test_com_um_ponto_perto_a_frase_acaba_no_ponto():
    p = _conversa("eu vi o governo errou. mas eu acho que não", "AAAABBBBB")  # a diarização trocou uma palavra antes
    assert [i for i in range(len(p) - 1) if acaba_frase(p, i)] == [4]


def test_sem_saber_quem_fala_vale_o_de_sempre():
    p = _conversa("a gente viu isso ontem mas eu acho que não", [""] * 10)
    assert not any(acaba_frase(p, i) for i in range(9))
