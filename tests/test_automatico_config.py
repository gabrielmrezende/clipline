"""[automatico]: a autorização permanente do dono, e a conferência do canal pelo ID."""

import json

import pytest

from esteira import entrada
from esteira.config import Config, ErroConfig, ler
from esteira.entrada import ErroEntrada, Origem, canal_autorizado, ja_baixado
from tests.test_entrada import INFO, _fabrica

CANAL = "UC" + "a" * 22


def _toml(tmp_path, texto):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text(texto, "utf-8")
    return arquivo


def test_sem_a_secao_nada_esta_autorizado():
    c = Config()
    assert c.auto_canais == () and not c.auto_fotos_livres and not c.auto_imagens_ia and c.auto_teto_ia_usd == 0


def test_le_a_secao_automatico(tmp_path):
    c = ler(_toml(tmp_path, f'''[automatico]
canais = ["{CANAL}"]
fotos_livres = true
imagens_ia = true
teto_ia_usd = 0.5
quadro = "Entre Assuntos"
motor = "codex"
modelo = "x"
[ia]
classificador = true
'''))
    assert c.auto_canais == (CANAL,)
    assert c.auto_fotos_livres and c.auto_imagens_ia and c.auto_teto_ia_usd == 0.5
    assert (c.auto_quadro, c.auto_motor, c.auto_modelo) == ("Entre Assuntos", "codex", "x")


@pytest.mark.parametrize("texto, trecho", [
    ('canais = ["Tudo é Política"]', "ID de canal"),
    ('canais = ["@tudoepoliticabr"]', "ID de canal"),
    ("imagens_ia = true", "teto_ia_usd"),
    ("imagens_ia = true\nteto_ia_usd = 1", "classificador"),
    ("teto_ia_usd = -1", "negativo"),
    ('motor = "gpt"', "motor"),
    ('quadro = " "', "quadro"),
    ("foto_livre = true", "chave desconhecida"),
    ('fotos_livres = "sim"', "tipo errado"),
])
def test_autorizacao_mal_escrita_e_recusada(tmp_path, texto, trecho):
    with pytest.raises(ErroConfig, match=trecho):
        ler(_toml(tmp_path, f"[automatico]\n{texto}\n"))


def _origem(**campos):
    base = dict(url="u", titulo="t", canal="Tudo é Política", data="", licenca="", site="Youtube", id="abc")
    return Origem(**{**base, **campos})


def test_vale_o_id_do_canal_e_nunca_o_nome():
    assert canal_autorizado(_origem(canal_id=CANAL), (CANAL,))
    assert not canal_autorizado(_origem(canal_id="UC" + "b" * 22), (CANAL,))  # mesmo nome, outro canal
    assert not canal_autorizado(_origem(), (CANAL,))  # o site não informou o ID
    assert not canal_autorizado(_origem(canal_id=CANAL, site="Outro"), (CANAL,))
    assert not canal_autorizado(_origem(canal_id=CANAL), ())


def test_origem_guarda_o_id_do_canal(tmp_path):
    origem, _ = entrada.consultar("u", tmp_path, _fabrica({**INFO, "channel_id": CANAL}))
    assert origem.canal_id == CANAL


def test_conferir_impede_o_download(tmp_path):
    def recusar(_origem):
        raise ErroEntrada("canal não autorizado")

    chamadas = []
    with pytest.raises(ErroEntrada, match="não autorizado"):
        entrada.baixar("u", tmp_path, _fabrica(chamadas=chamadas), conferir=recusar)
    assert [c.download for c in chamadas] == [False]
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("link", [
    "https://www.youtube.com/watch?v=abcdefghijk",
    "https://youtu.be/abcdefghijk?si=x",
    "https://www.youtube.com/watch?app=desktop&v=abcdefghijk&t=10s",
    "https://www.youtube.com/live/abcdefghijk",
])
def test_acha_o_video_ja_baixado_sem_rede(tmp_path, link):
    (tmp_path / "ep-1.mp4").write_bytes(b"v")
    dados = {"url": "https://www.youtube.com/watch?v=abcdefghijk", "id": "abcdefghijk", "site": "Youtube"}
    (tmp_path / "ep-1.origem.json").write_text(json.dumps(dados), "utf-8")
    assert ja_baixado(link, tmp_path) == tmp_path / "ep-1.mp4"


def test_ja_baixado_ignora_outro_video_e_registro_sem_video(tmp_path):
    (tmp_path / "x.origem.json").write_text(json.dumps({"url": "u", "id": "zzzzzzzzzzz", "site": "Youtube"}), "utf-8")
    (tmp_path / "ruim.origem.json").write_text("[", "utf-8")
    assert ja_baixado("u", tmp_path) is None
    assert ja_baixado("https://youtu.be/abcdefghijk", tmp_path) is None
    assert ja_baixado("u", tmp_path / "nao-existe") is None
