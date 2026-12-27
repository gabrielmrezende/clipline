"""O que a lista do canal diz e o que as mensagens do yt-dlp querem dizer. O yt-dlp é falso; os campos são os de verdade."""

from datetime import datetime, timezone

import pytest

from esteira import novidades
from esteira.entrada import ErroEntrada

CANAL = "UC" + "a" * 22
AGORA = datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc)


def ytdlp(respostas, pedidos=None):
    """`respostas`: endereço -> dicionário, ou a frase do erro."""

    class Falso:
        def __init__(self, opcoes):
            self.opcoes = opcoes

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def extract_info(self, url, download=True):
            assert download is False
            if pedidos is not None:
                pedidos.append((url, self.opcoes))
            resposta = respostas[url]
            if isinstance(resposta, str):
                raise Exception(resposta)
            return resposta

    return Falso


def aba(nome):
    return f"https://www.youtube.com/channel/{CANAL}/{nome}"


def entrada_da_lista(id, **campos):
    return {"id": id, "title": f"Título {id}", "duration": 3600, "live_status": None, "availability": None, **campos}


def test_le_as_duas_abas_e_marca_o_que_ainda_nao_da_para_baixar():
    pedidos = []
    videos, transmissoes = novidades.listar(CANAL, ytdlp({
        aba("videos"): {"entries": [entrada_da_lista("a" * 11), entrada_da_lista("b" * 11, duration=None, live_status="is_upcoming"),
                                    entrada_da_lista("c" * 11, availability="subscriber_only"), {"id": "UCxxx"}, None]},
        aba("streams"): {"entries": [entrada_da_lista("d" * 11, duration=None, live_status="is_live"),
                                     entrada_da_lista("e" * 11, live_status="was_live")]}}, pedidos))
    assert [(v.id[0], v.duracao, v.esperar) for v in videos] == [("a", 3600.0, False), ("b", None, True), ("c", 3600.0, True)]
    assert [(v.id[0], v.esperar) for v in transmissoes] == [("d", True), ("e", False)]
    assert not any("shorts" in url for url, _ in pedidos)
    assert pedidos[0][1]["playlistend"] == 30 and pedidos[0][1]["extract_flat"] == "in_playlist"


def test_canal_sem_a_aba_de_transmissoes_nao_e_erro():
    abas = novidades.listar(CANAL, ytdlp({aba("videos"): {"entries": [entrada_da_lista("a" * 11)]},
                                          aba("streams"): f"ERROR: [youtube:tab] {CANAL}: This channel does not have a streams tab"}))
    assert [len(a) for a in abas] == [1, 0]
    with pytest.raises(ErroEntrada, match="does not exist"):
        novidades.listar(CANAL, ytdlp({aba("videos"): "ERROR: YouTube said: This channel does not exist."}))


@pytest.mark.parametrize("info, esperado", [
    ({"timestamp": 1798196402}, datetime(2026, 12, 25, 11, 0, 2, tzinfo=timezone.utc)),
    # estreia: enviada num dia, no ar em outro. Transmissão: a gravação é registrada depois do começo
    ({"timestamp": 1772657294, "release_timestamp": 1772900000}, datetime.fromtimestamp(1772900000, timezone.utc)),
    ({"timestamp": 1772657294, "release_timestamp": 1772654484}, datetime.fromtimestamp(1772657294, timezone.utc)),
    ({"upload_date": "20261225"}, datetime(2026, 12, 25, tzinfo=timezone.utc)),
    ({"upload_date": "x"}, None), ({}, None)])
def test_quando_foi_ao_ar(info, esperado):
    assert novidades.publicado_em(info) == esperado


def test_ficha_do_video():
    info = {"channel_id": CANAL, "duration": 1456, "timestamp": 1798196402, "live_status": "not_live", "width": 1080, "height": 1920}
    ficha = novidades.consultar("a" * 11, ytdlp({novidades.link("a" * 11): info}))
    assert (ficha.canal_id, ficha.duracao, ficha.em_pe, ficha.esperar) == (CANAL, 1456.0, True, False)


@pytest.mark.parametrize("frase, sumiu, ainda_nao, sem_rede", [
    ("ERROR: [youtube] x: Video unavailable. This video has been removed by the uploader", True, False, False),
    ("ERROR: [youtube] x: Private video. Sign in if you've been granted access to this video", True, False, False),
    ("ERROR: [youtube] x: Video unavailable. This content isn't available, try again later. The current session has been "
     "rate-limited by YouTube for up to an hour.", False, False, False),
    ("ERROR: [youtube] x: Premieres in 3 hours", False, True, False),
    ("ERROR: [youtube] x: This live event will begin in 2 days.", False, True, False),
    ("ERROR: [youtube] x: Join this channel to get access to members-only content like this video", False, True, False),
    ("ERROR: [youtube] x: Sign in to confirm you're not a bot", False, False, False),
    ("ERROR: Unable to download API page: [Errno 11001] getaddrinfo failed", False, False, True),
    ("ERROR: Unable to download webpage: The read operation timed out", False, False, True)])
def test_o_que_a_frase_do_ytdlp_quer_dizer(frase, sumiu, ainda_nao, sem_rede):
    assert (novidades.sumiu(frase), novidades.ainda_nao(frase), novidades.sem_rede(frase)) == (sumiu, ainda_nao, sem_rede)


def test_dica_so_quando_o_ytdlp_e_velho_e_o_erro_e_dele():
    erro = "o yt-dlp falhou: ERROR: Unable to extract nsig"
    velha = novidades.dica(erro, AGORA, "nt", lambda: "2026.9.1")
    assert velha == r"O yt-dlp daqui é de 01/09/2026. Atualize: .venv\Scripts\python.exe -m pip install -U yt-dlp"
    assert novidades.dica(erro, AGORA, "posix", lambda: "2026.09.01").endswith(".venv/bin/python -m pip install -U yt-dlp")
    assert novidades.dica(erro, AGORA, "nt", lambda: "2026.12.20") == "" == novidades.dica(erro, AGORA, "nt", lambda: "")
    assert novidades.dica("o Claude não respondeu", AGORA, "nt", lambda: "2025.1.1") == ""
    assert novidades.dica("o yt-dlp falhou: getaddrinfo failed", AGORA, "nt", lambda: "2025.1.1") == ""
