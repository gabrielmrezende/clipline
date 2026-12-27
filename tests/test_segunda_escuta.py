"""Onde as escutas não combinam. As falas são de vídeos de teste; as escutas, o que o modelo ouviu mesmo."""

import types

import pytest

from esteira import segunda_escuta
from esteira.modelos import Palavra
from esteira.segunda_escuta import Jeito, comparar, duvidosas, mesma_fala, muda_o_sentido


def falar(texto, inicio=0.0, certezas=None):
    return [Palavra(p, inicio + i * 0.4, inicio + i * 0.4 + 0.3, certeza=(certezas or {}).get(p, 1.0)) for i, p in enumerate(texto.split())]


def achar(base, *escutas, idioma="pt", **extra):
    return comparar(falar(base), [falar(e) for e in escutas], idioma, **extra)


def test_aponta_a_palavra_que_as_outras_escutas_ouviram_diferente():
    lugar, = achar("ele joga na lata política.", "ele joga na lata do lixo.", "ele joga na lata do lixo", "ele joga na lata política")
    assert (lugar.escrito, lugar.iguais) == ("política.", 1)
    assert [(v.texto, v.votos) for v in lugar.versoes] == [("do lixo.", 2)]


def test_aponta_a_fala_que_a_transcricao_perdeu():
    lugar, = achar("eu sento para escrever e pronto", *["eu sento para a fazer alguma coisa escrever e pronto"] * 2)
    assert (lugar.de, lugar.ate, lugar.escrito, lugar.versoes[0].texto) == (3, 3, "", "a fazer alguma coisa")


def test_aponta_a_fala_que_so_a_transcricao_ouviu():
    lugar, = achar("MARTIN SPLITT - isso nem existe aqui", *["isso nem existe aqui"] * 3)
    assert lugar.escrito == "MARTIN SPLITT -" and lugar.versoes[0].texto == ""


def test_uma_escuta_so_nao_basta_a_nao_ser_que_mude_o_sentido():
    assert achar("a gente gosta disso", "a gente gosta disso", "a gente gosta disto", "a gente gosta disso") == []
    lugar, = achar("si no estás haciendo bien", "si no estás haciendo bien", "si uno estás haciendo bien", "si no estás haciendo bien", idioma="es")
    assert lugar.muda_sentido and lugar.escrito == "no"
    lugar, = achar("with 200 dollars", "with 100 dollars", "with 200 dollars", "with 200 dollars", idioma="en")
    assert lugar.muda_sentido


def test_o_que_soa_igual_nao_e_diferenca():
    base = "Passa -se três anos, eu fui à feira"
    assert achar(base, "passa-se 3 anos eu fui a feira", "Passa-se três anos. Eu, hum, fui à feira") == []


def test_mudancas_vizinhas_viram_um_lugar_so():
    lugar, = achar("pues No dudo tanto", *["pues que no dude tanto"] * 2, idioma="es")
    assert (lugar.escrito, lugar.versoes[0].texto) == ("No dudo", "que no dude")


def test_o_lugar_nao_parte_a_mudanca_de_outra_escuta():
    lugar, = achar("a b c d e", "a X d e", "a b Y d e")
    assert lugar.escrito == "b c" and {v.texto for v in lugar.versoes} == {"X", "b Y"}


def test_a_escuta_que_pulou_um_pedaco_grande_nao_conta():
    base = "um dois livros quatro cadernos seis lápis oito canetas"
    assert achar(base, "um dois livros quatro cadernos seis lápis oito canetas", "um canetas", parte=0.5) == []


def test_a_escuta_que_se_perdeu_nao_junta_a_frase_inteira_num_ponto_so():
    """Do vídeo 01: uma das cinco escutas ouviu outra frase do meio em diante, e o ponto virava a frase toda."""
    base = "Pero si ya en tu proyecto no estás haciendo las cosas bien, pues va a salir bien como lo que es."
    igual = "pero pues si ya en tu proyecto no estás haciendo las cosas bien, pues va a salir bien, como lo que es."
    perdidas = ["y ya en tu proyecto estás pues para salir bien como de tres arroba", "o no"]
    lugar, = achar(base, igual, igual, igual, *perdidas, idioma="es")
    assert (lugar.escrito, lugar.versoes[0].texto, lugar.versoes[0].votos) == ("Pero si", "pero pues si", 3)


def test_a_maioria_que_ouviu_outra_frase_continua_sendo_ouvida():
    base = "a gente tratando suas profissões aqui hoje mesmo assim gosta"
    outra = "a gente sabe o que está fazendo gosta"
    lugar, = achar(base, outra, outra, base)
    assert lugar.escrito.startswith("tratando") and lugar.versoes[0].votos == 2


def test_as_versoes_guardam_o_tempo_que_a_escuta_mediu():
    escuta = falar("na lata do lixo", 10.0)
    lugar, = comparar(falar("na lata política", 10.0), [escuta], "pt")
    assert lugar.versoes[0].palavras == tuple(escuta[2:])


def test_certeza_baixa_e_nao_sem_firmeza_tambem_viram_pergunta():
    base = falar("por máximo que sea no estás bien", certezas={"máximo": 0.3})
    escutas = [falar("por máximo que sea no estás bien", certezas={"no": 0.92})] * 3
    lugares = duvidosas(base, escutas, comparar(base, escutas, "es"), "es")
    assert [(x.escrito, x.muda_sentido, x.negacao_incerta) for x in lugares] == [("máximo", False, False), ("no", True, True)]
    firmes = [falar("por máximo que sea no estás bien")] * 3
    assert [x.escrito for x in duvidosas(base, firmes, [], "es")] == ["máximo"]


@pytest.mark.parametrize("a, b, idioma, muda", [
    ("no estás", "uno estás", "es", True), ("eu não vou", "eu vou", "pt", True), ("can", "can't", "en", True),
    ("possível", "impossível", "pt", True), ("two hundred", "300", "en", True), ("três", "3", "pt", False),
    ("um carro", "o carro", "pt", False), ("like", "lack", "en", False), ("je sais pas", "je ne sais pas", "fr", False),
    ("je sais", "je sais pas", "fr", True),
])
def test_o_que_muda_o_sentido(a, b, idioma, muda):
    assert muda_o_sentido(a, b, idioma) is muda


def test_mesma_fala_ignora_o_que_nao_se_ouve():
    assert mesma_fala("Passa -se", "passa-se", "pt") and mesma_fala("vinte reais", "20 reais", "pt")
    assert not mesma_fala("seção", "sessão", "pt")


# --- ouvir ------------------------------------------------------------------------------------------------------


class Modelo:
    """Um Whisper de mentira: devolve os mesmos pedaços e anota como foi chamado."""

    def __init__(self, pedacos):
        self.pedacos, self.chamadas = pedacos, []

    def transcribe(self, ondas, **opcoes):
        self.chamadas.append((ondas, opcoes))
        palavras = [types.SimpleNamespace(word=w, start=a, end=b, probability=0.9) for w, a, b in self.pedacos]
        return [types.SimpleNamespace(words=palavras)], None


@pytest.fixture
def ouvindo(monkeypatch):
    def instalar(modelo, modo=("large-v3", "cuda", "float16")):
        monkeypatch.setattr("importlib.util.find_spec", lambda nome: object())
        monkeypatch.setattr(segunda_escuta, "modos_da_escuta", lambda: (modo,))
        criar = lambda _: types.SimpleNamespace(model=modelo)  # noqa: E731
        criar.cache_clear = lambda: None
        monkeypatch.setattr(segunda_escuta, "whisper", criar)
        lidos = []

        def ler(video, inicio, duracao):
            import numpy as np

            lidos.append((round(inicio, 2), round(duracao, 2)))
            return np.zeros(16000, np.float32)

        monkeypatch.setattr(segunda_escuta.som, "ler", ler)
        return lidos
    return instalar


def test_ouve_so_o_trecho_com_folga_e_devolve_no_tempo_do_episodio(ouvindo, tmp_path):
    modelo = Modelo([(" Il", 2.0, 2.2), (" s", 2.2, 2.3), ("'en", 2.3, 2.5), (" va.", 2.5, 2.9)])
    lidos = ouvindo(modelo)
    escutas = segunda_escuta.ouvir(tmp_path / "v.mp4", 100.0, 130.0, "fr")
    assert len(escutas) == len(segunda_escuta.NA_PLACA) and (98.0, 34.0) in lidos
    assert [(p.texto, p.inicio, p.fim) for p in escutas[0]] == [("Il", 100.0, 100.2), ("s'en", 100.2, 100.5), ("va.", 100.5, 100.9)]
    assert all(o["condition_on_previous_text"] is False and o["language"] == "fr" for _, o in modelo.chamadas)


def test_no_processador_ouve_uma_vez_so(ouvindo, tmp_path):
    ouvindo(Modelo([(" oi", 1.0, 1.5)]), ("medium", "cpu", "int8"))
    assert len(segunda_escuta.ouvir(tmp_path / "v.mp4", 0.0, 10.0, "pt")) == 1


def test_em_japones_cada_pedaco_e_uma_palavra(ouvindo, tmp_path):
    ouvindo(Modelo([("東", 1.0, 1.2), ("京", 1.2, 1.5)]))
    assert [p.texto for p in segunda_escuta.ouvir(tmp_path / "v.mp4", 0.0, 10.0, "ja")[0]] == ["東", "京"]


def test_tira_o_nome_de_quem_fala_que_o_modelo_inventa(ouvindo, tmp_path):
    ouvindo(Modelo([(" LESLIE", 1.0, 1.1), (" KENDRICK-", 1.1, 1.3), (" The", 1.3, 1.5), (" NASA", 1.5, 1.9)]))
    assert [p.texto for p in segunda_escuta.ouvir(tmp_path / "v.mp4", 0.0, 10.0, "en")[0]] == ["The", "NASA"]


def test_sem_o_programa_que_transcreve_diz_isso(monkeypatch, tmp_path):
    monkeypatch.setattr("importlib.util.find_spec", lambda nome: None)
    with pytest.raises(segunda_escuta.SemEscuta, match="não está instalado"):
        segunda_escuta.ouvir(tmp_path / "v.mp4", 0.0, 10.0, "pt")


def test_sem_memoria_tenta_o_modo_mais_leve(ouvindo, monkeypatch, tmp_path):
    leve = Modelo([(" oi", 1.0, 1.5)])
    ouvindo(leve)

    def criar(modo):
        if modo[1] == "cuda":
            raise RuntimeError("CUDA failed with error out of memory")
        return types.SimpleNamespace(model=leve)

    criar.cache_clear = lambda: None
    monkeypatch.setattr(segunda_escuta, "whisper", criar)
    monkeypatch.setattr(segunda_escuta, "modos_da_escuta", lambda: (("large-v3", "cuda", "float16"), ("medium", "cpu", "int8")))
    assert len(segunda_escuta.ouvir(tmp_path / "v.mp4", 0.0, 10.0, "pt")) == 1


def test_nivelar_aproxima_o_baixo_do_alto_sem_estourar():
    import numpy as np

    t = np.arange(16000 * 4) / 16000
    ondas = (np.sin(2 * np.pi * 200 * t) * np.where(t < 2, 0.6, 0.06)).astype(np.float32)
    novo = segunda_escuta.nivelar(ondas)
    volume = lambda x: float(np.sqrt((x ** 2).mean()))  # noqa: E731
    assert volume(ondas[:32000]) / volume(ondas[32000:]) == pytest.approx(10, rel=0.05)
    assert volume(novo[:28000]) / volume(novo[36000:]) < 4 and np.abs(novo).max() <= 1 and len(novo) == len(ondas)


def test_os_jeitos_variam_o_que_faz_o_modelo_errar_diferente():
    assert len(set(segunda_escuta.NA_PLACA)) >= 3 and all(isinstance(j, Jeito) for j in segunda_escuta.NA_PLACA)


@pytest.mark.parametrize("baixados, com_placa, livre, modos", [
    (("large-v3", "medium"), True, 8000, [("large-v3", "cuda", "float16"), ("large-v3", "cuda", "int8_float16"), ("large-v3", "cpu", "int8")]),
    (("large-v3", "medium"), True, 3500, [("large-v3", "cuda", "int8_float16"), ("large-v3", "cpu", "int8")]),  # placa dividida
    (("large-v3", "medium"), True, 900, [("large-v3", "cpu", "int8")]),
    (("medium",), True, 3500, [("medium", "cuda", "int8_float16"), ("medium", "cpu", "int8")]),
    (("medium",), False, None, [("medium", "cpu", "int8")]),
    ((), False, None, [("medium", "cpu", "int8")]),  # nada baixado ainda: o mesmo que a transcrição usaria
])
def test_nunca_ouve_de_novo_com_um_modelo_mais_fraco(monkeypatch, baixados, com_placa, livre, modos):
    """Com a placa ocupada, o modelo menor ouvia "diciendo, no sé" nas cinco vezes, e ganhava de "siendo mujer"."""
    from esteira import pesos, transcrever

    monkeypatch.setattr(pesos, "prontos", lambda nome: nome if nome in baixados else None)
    monkeypatch.setattr(transcrever, "cuda_disponivel", lambda: com_placa)
    monkeypatch.setattr(transcrever, "memoria_livre", lambda: livre)
    segunda_escuta.modos_da_escuta.cache_clear()
    try:
        assert list(segunda_escuta.modos_da_escuta()) == modos
    finally:
        segunda_escuta.modos_da_escuta.cache_clear()
