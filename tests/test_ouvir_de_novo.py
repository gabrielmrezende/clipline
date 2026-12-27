from types import SimpleNamespace as N

import pytest

from esteira import ouvir_de_novo, voz_no_som
from esteira.modelos import Palavra
from esteira.ouvir_de_novo import completar, copiar_pontos, pontuar, sem_pontos
from esteira.transcrever import ler_palavras, sem_etiquetas, transcrever
from tests.auxiliares_voz import escuta


def _fala(texto, inicio=0.0, passo=0.3, certeza=1.0):
    return [Palavra(t, round(inicio + k * passo, 3), round(inicio + (k + 1) * passo, 3), certeza=certeza) for k, t in enumerate(texto.split())]


def _texto(palavras):
    return " ".join(p.texto for p in palavras)


class Ouvido:
    """Responde a cada volta com o próximo da lista, a mesma resposta para todas as janelas."""

    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []

    def __call__(self, janelas, exemplo=""):
        self.pedidos.append((janelas, exemplo))
        resposta = self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]
        return [list(resposta) for _ in janelas]


# --- a fala que sumiu ------------------------------------------------------------------------------------------

ANTES, DEPOIS = _fala("você tem uma noção de número?", 1.0), _fala("Não sei dizer agora", 5.0)
SOM = escuta(8, [(1.0, 2.8), (3.6, 4.3), (5.0, 6.2)])


def test_a_palavra_que_faltava_entra_na_pausa():
    ouvidas = [*_fala("você tem uma noção de número?", 1.0), *_fala("Olha,", 3.7), *_fala("não sei dizer agora", 5.0)]
    ouvir = Ouvido(ouvidas)
    (bloco,), vazias = completar([[*ANTES, *DEPOIS]], SOM, ouvir)
    assert _texto(bloco) == "você tem uma noção de número? Olha, não sei dizer agora"  # e o "Não" perde a maiúscula
    assert (bloco[6].inicio, bloco[6].fim) == (3.7, 4.0)
    assert vazias == [] and len(ouvir.pedidos) == 3


def test_o_que_so_uma_das_escutas_ouviu_nao_entra():
    uma = [*ANTES, *_fala("você sabe", 3.6), *DEPOIS]
    outra = [*ANTES, *_fala("obrigado", 3.6), *DEPOIS]
    (bloco,), vazias = completar([[*ANTES, *DEPOIS]], SOM, Ouvido(uma, outra))
    assert bloco == [*ANTES, *DEPOIS] and vazias == []


def test_uma_janela_que_pulou_a_fala_nao_desmente_a_outra():
    com = [*ANTES, *_fala("você sabe", 3.6), *DEPOIS]
    (bloco,), _ = completar([[*ANTES, *DEPOIS]], SOM, Ouvido(com, com, [*ANTES, *DEPOIS]))
    assert _texto(bloco[6:8]) == "você sabe"


def test_a_palavra_de_que_uma_das_escutas_duvidou_nao_entra():
    # O endereço "una.im" virou "you know that I am": quase toda janela concordava, e uma delas com 0,41 de certeza.
    com = [*ANTES, *_fala("você sabe", 3.6), *DEPOIS]
    duvida = [*ANTES, *_fala("você", 3.6, certeza=0.41), *_fala("sabe", 3.9), *DEPOIS]
    (bloco,), _ = completar([[*ANTES, *DEPOIS]], SOM, Ouvido(com, com, duvida))
    assert bloco == [*ANTES, *DEPOIS]


def test_uma_palavra_na_duvida_nao_barra_a_frase_inteira():
    antes, depois = _fala("a gente falou disso antes", 1.0), _fala("e foi embora dali", 9.0)
    frase = _fala("os projetos que a gente viu nos últimos anos", 4.0)
    frase[4] = Palavra("gente", frase[4].inicio, frase[4].fim, certeza=0.4)
    (bloco,), _ = completar([[*antes, *depois]], escuta(12, [(1, 2.5), (4, 7), (9, 11)]), Ouvido([*antes, *frase, *depois]))
    assert _texto(bloco) == "a gente falou disso antes os projetos que a gente viu nos últimos anos e foi embora dali"


def test_a_pausa_sem_palavra_nenhuma_fica_anotada():
    (bloco,), vazias = completar([[*ANTES, *DEPOIS]], SOM, Ouvido([*ANTES, *DEPOIS]))
    assert bloco == [*ANTES, *DEPOIS] and vazias == [(2.8, 5.0)]


@pytest.mark.parametrize("ouvidas", [
    [*ANTES, *_fala("Olha,", 3.7, certeza=0.4), *DEPOIS],  # na dúvida
    [*_fala("outra conversa que não é esta", 1.0), *_fala("Olha,", 3.7), *DEPOIS],  # a fala conhecida não voltou
    [*ANTES, *_fala("uma frase comprida demais para tão pouca voz assim", 3.6, 0.1), *DEPOIS],
    [*ANTES, Palavra("Olha,", 3.7, 3.7), *DEPOIS],  # sem tempo nenhum: ninguém disse
    [],
])
def test_na_duvida_nada_entra(ouvidas):
    (bloco,), _ = completar([[*ANTES, *DEPOIS]], SOM, Ouvido(ouvidas))
    assert bloco == [*ANTES, *DEPOIS]


def test_pausa_sem_voz_nem_e_ouvida():
    ouvir = Ouvido([])
    completar([[*ANTES, *DEPOIS]], escuta(8, [(1.0, 2.8), (5.0, 6.2)]), ouvir)
    assert ouvir.pedidos == []


def test_a_palavra_partida_na_emenda_de_dois_blocos():
    # Do episódio real: "so before you can p" / "parts of the wiki boost".
    um, dois = _fala("so before you can p", 1.0), _fala("parts of the wiki boost", 3.0)
    certa = [*_fala("so before you can", 1.0), *_fala("be part", 2.3), *_fala("of the wiki boost", 3.3)]
    som = escuta(6, [(1.0, 5.0)])
    blocos, _ = completar([um, dois], som, Ouvido(certa))
    assert _texto(p for b in blocos for p in b) == "so before you can be part of the wiki boost"


def test_fora_da_emenda_uma_escuta_nao_corrige_a_outra():
    antes = [*_fala("Siempre y cuando...", 1.0)]
    depois = [Palavra("Habremos", 3.0, 3.5, certeza=0.4), *_fala("de espacios conectados", 3.5)]
    outra = [*antes, Palavra("hablemos", 3.0, 3.5), *_fala("de espacios conectados", 3.5)]
    (bloco,), _ = completar([[*antes, *depois]], escuta(6, [(1, 1.9), (2.3, 2.8), (3, 5)]), Ouvido(outra))
    assert bloco == [*antes, *depois]


# --- os pontos --------------------------------------------------------------------------------------------------


def test_mede_a_falta_de_pontos_no_bloco_e_nao_no_episodio():
    assert sem_pontos(_fala("palavra " * 45))
    assert not sem_pontos(_fala("palavra " * 20))  # curto demais para saber
    assert not sem_pontos(_fala(("a gente fala bastante aqui hoje. " * 8)))


def test_so_os_pontos_e_as_maiusculas_vem_da_outra_escuta():
    bloco = _fala("so i think that is right what do you think")
    outra = _fala("So, I think that's correct. That is right. What do you think?")
    assert _texto(copiar_pontos(bloco, 0, len(bloco), outra)) == "So, I think that is right. What do you think?"


def test_o_ponto_na_frente_do_que_foi_pulado_nao_vale():
    bloco = _fala("we have the numbers and that is an advantage for us right now but quality matters")
    outra = _fala("We have the numbers. But quality matters.")
    assert _texto(copiar_pontos(bloco, 0, len(bloco), outra)) == "We have the numbers and that is an advantage for us right now but quality matters."


def test_o_ponto_do_fim_da_janela_so_vale_com_uma_pausa():
    bloco = _fala("go on the streets of lagos")
    outra = _fala("Go on the streets.")
    assert _texto(copiar_pontos(bloco, 0, 4, outra)) == "Go on the streets of lagos"
    for p in bloco[4:]:
        p.inicio, p.fim = p.inicio + 0.5, p.fim + 0.5
    assert _texto(copiar_pontos(bloco, 0, 4, outra)) == "Go on the streets. of lagos"


def test_nome_proprio_continua_com_maiuscula():
    bloco = _fala("they were from nigeria and i saw them")
    assert _texto(copiar_pontos(bloco, 0, len(bloco), _fala("They were from Nigeria and I saw them"))) == "They were from Nigeria and I saw them"


def test_pontuar_ouve_so_o_bloco_ruim_e_nao_muda_nenhuma_palavra():
    bom, ruim = _fala("Isto aqui tem ponto. " * 12), _fala("isto aqui não tem ponto " * 12, 20)
    ouvir = Ouvido(_fala("Isto aqui não tem ponto. " * 12))
    blocos = pontuar([bom, bom, bom, ruim], "pt", ouvir)
    assert blocos[:3] == [bom, bom, bom]
    assert _texto(blocos[3]) == ("Isto aqui não tem ponto. " * 12).strip()
    assert [(p.inicio, p.fim) for p in blocos[3]] == [(p.inicio, p.fim) for p in ruim]
    assert len(ouvir.pedidos) == 1 and ouvir.pedidos[0][1] == ""  # um bloco só: ouvir de novo já resolve


def test_quando_quase_tudo_esta_sem_ponto_vai_direto_para_o_exemplo_do_idioma():
    ruim = _fala("this one has no punctuation at all " * 8)
    ouvir = Ouvido(ruim)  # e a segunda escuta também não ajuda: fica como estava
    assert pontuar([ruim], "en", ouvir) == [ruim]
    assert {exemplo for _, exemplo in ouvir.pedidos} == {ouvir_de_novo.EXEMPLOS["en"]}


def test_idioma_sem_exemplo_ouve_de_novo_sem_ele():
    ouvir = Ouvido([])
    pontuar([_fala("slovo " * 50)], "sr", ouvir)
    assert [exemplo for _, exemplo in ouvir.pedidos] == [""]


def test_nenhuma_janela_passa_do_que_o_whisper_ouve():
    ouvir = Ouvido([])
    pontuar([_fala("palavra " * 300)], "pt", ouvir)
    assert all(0 < b - a <= 30 for janelas, _ in ouvir.pedidos for a, b in janelas)


# --- o nome de quem fala, que o Whisper inventa -------------------------------------------------------------------


def test_a_etiqueta_com_o_nome_de_quem_fala_sai():
    p = [Palavra("discussed.", 1.0, 1.4), Palavra("MELANIE", 2.0, 2.1), Palavra("WARRICK-", 2.1, 2.1), Palavra("Wait,", 2.2, 2.5)]
    assert sem_etiquetas(p) == [p[0], Palavra("Wait,", 2.0, 2.5)]


def test_duas_etiquetas_seguidas():
    p = [Palavra("GARY", 1.0, 1.3), Palavra("ILLYES-", 1.3, 1.3), Palavra("Rad.", 1.4, 1.6), Palavra("MARTIN", 1.7, 1.9),
         Palavra("SPLITT-", 1.9, 1.9), Palavra("All", 2.0, 2.2)]
    assert _texto(sem_etiquetas(p)) == "Rad. All"


@pytest.mark.parametrize("texto", [
    "a USP tem projeto", "USP. FAPESP. CNPq.", "o IC Movimento", "CSS that are keyword", "OK - vamos", "E a UNESCO- que eu saiba",
])
def test_sigla_dita_de_verdade_fica_mesmo_com_certeza_baixa(texto):
    p = _fala(texto, certeza=0.2)
    assert sem_etiquetas(p) == p


# --- dentro da transcrição ----------------------------------------------------------------------------------------


class Modelo:
    """A primeira escuta perde uma frase; as janelas, com o tempo e o texto certos, a trazem de volta."""

    def __init__(self, primeira, certa):
        self.primeira, self.certa, self.janelas = primeira, certa, []

    def amostras(self, video):
        return "som"

    def transcribe(self, video, **opcoes):
        if "clip_timestamps" not in opcoes:
            return iter([_segmento(self.primeira, 0)]), None
        self.janelas += [(j["start"], j["end"]) for j in opcoes["clip_timestamps"]]
        return iter([_segmento([p for p in self.certa if a <= p.inicio and p.fim <= b], a) for a, b in self.janelas[-len(opcoes["clip_timestamps"]):]]), None


def _segmento(palavras, comeco):
    return N(seek=int(comeco * 100), words=[N(word=f" {p.texto}", start=p.inicio, end=p.fim, probability=p.certeza) for p in palavras])


def test_a_transcricao_grava_a_fala_que_faltava_e_a_voz(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"som")
    monkeypatch.setattr(voz_no_som, "medir", lambda amostras: SOM)
    modelo = Modelo([*ANTES, *DEPOIS], [*ANTES, *_fala("Olha,", 3.7), *DEPOIS])
    palavras = transcrever(video, tmp_path, [], lambda modo: modelo, idioma="pt")
    assert _texto(palavras) == "você tem uma noção de número? Olha, Não sei dizer agora"
    assert _texto(ler_palavras(tmp_path)) == _texto(palavras)
    assert voz_no_som.ler(tmp_path, video) is not None


def test_se_ouvir_de_novo_falha_vale_a_primeira_escuta(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(voz_no_som, "medir", lambda amostras: SOM)
    monkeypatch.setattr(voz_no_som, "guardar", lambda *a: None)
    modelo = Modelo([*ANTES, *DEPOIS], [])
    original = modelo.transcribe

    def transcribe(video, **opcoes):
        if "clip_timestamps" in opcoes:
            raise RuntimeError("out of memory")
        return original(video, **opcoes)

    modelo.transcribe = transcribe
    palavras = transcrever(tmp_path / "v.mp4", tmp_path, [], lambda modo: modelo, idioma="pt")
    assert _texto(palavras) == _texto([*ANTES, *DEPOIS])
    assert "não consegui ouvir de novo" in capsys.readouterr().err
