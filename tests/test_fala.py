"""O idioma de cada episódio: descoberto uma vez, guardado com a transcrição e sem misturar um episódio com outro."""

import dataclasses
import json
import threading

import pytest

from esteira import config, fala, julgamento
from esteira.limpeza import idiomas
from esteira.midia import executar_ffmpeg


class Ouvido:
    """No lugar do Whisper: responde uma tabela de chances por trecho ouvido."""

    def __init__(self, *respostas):
        self.respostas, self.ouvidos = list(respostas), 0

    def detect_language(self, audio):
        r = self.respostas[self.ouvidos % len(self.respostas)]
        self.ouvidos += 1
        return max(r, key=r.get), max(r.values()), list(r.items())


@pytest.fixture
def audio(tmp_path):
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "sine=frequency=200:duration=200", str(tmp_path / "a.mp3")])
    return tmp_path / "a.mp3"


def _escrever(monkeypatch, idioma):
    ajustes = dataclasses.replace(config.Config(), transcricao_idioma=idioma)
    monkeypatch.setattr(config, "atual", lambda: ajustes)


def test_uma_vinheta_em_outra_lingua_nao_decide(audio):
    ouvido = Ouvido({"en": 0.99, "es": 0.01}, {"es": 0.9, "pt": 0.1}, {"es": 0.95}, {"es": 0.8, "pt": 0.2}, {"es": 0.97})
    codigo, certeza = fala.descobrir(ouvido, audio)
    assert codigo == "es" and 0.7 < certeza < 0.8 and ouvido.ouvidos == len(fala.PONTOS)


def test_audio_mudo_ou_modelo_sem_descoberta_fica_no_padrao(tmp_path):
    executar_ffmpeg(["-y", "-f", "lavfi", "-t", "40", "-i", "anullsrc=r=16000:cl=mono", str(tmp_path / "mudo.wav")])
    ouvido = Ouvido({"nn": 0.9})
    assert fala.descobrir(ouvido, tmp_path / "mudo.wav") == ("pt", 0.0) and ouvido.ouvidos == 0
    assert fala.descobrir(object(), tmp_path / "mudo.wav") == ("pt", 0.0)


def test_o_que_o_dono_escreveu_vale_mais(tmp_path, monkeypatch):
    fala.guardar(tmp_path, "fr", 0.9)
    _escrever(monkeypatch, "auto")
    assert fala.do_episodio(tmp_path) == "fr" and fala.do_episodio(tmp_path / "01-corte") == "fr"
    _escrever(monkeypatch, "es")
    assert fala.do_episodio(tmp_path) == "es" and fala.idioma() == "es"


def test_sem_descoberta_ou_com_arquivo_estranho_vale_o_padrao(tmp_path, monkeypatch):
    _escrever(monkeypatch, "auto")
    assert fala.do_episodio(tmp_path) == "pt" and fala.idioma() == "pt"
    (tmp_path / "transcricao").mkdir()
    for ruim in ("{", "[]", '{"idioma": "../x"}', '{"idioma": 3}'):
        (tmp_path / "transcricao" / fala.ARQUIVO).write_text(ruim, "utf-8")
        assert fala.do_episodio(tmp_path) == "pt"


def test_dois_episodios_ao_mesmo_tempo_nao_se_misturam(tmp_path, monkeypatch):
    _escrever(monkeypatch, "auto")
    fala.guardar(tmp_path / "a", "en", 1)
    fala.guardar(tmp_path / "b", "es", 1)
    juntos, visto = threading.Barrier(2), {}

    @fala.no_idioma_do_episodio
    def etapa(pasta):
        juntos.wait(5)
        visto[pasta.name] = fala.idioma()

    linhas = [threading.Thread(target=etapa, args=(tmp_path / n,)) for n in ("a", "b")]
    for linha in linhas:
        linha.start()
    for linha in linhas:
        linha.join(10)
    assert visto == {"a": "en", "b": "es"} and fala.idioma() == "pt"


def test_a_pergunta_pede_titulos_no_idioma_do_episodio(tmp_path, monkeypatch):
    _escrever(monkeypatch, "auto")
    (tmp_path / "episodio.json").write_text(json.dumps({"video": "v"}), "utf-8")
    fala.guardar(tmp_path, "es", 1)
    assert f"O canal fala {idiomas.nome('es')}" in julgamento.pergunta_cortes(tmp_path, 30, 60, contexto=tmp_path).texto


def test_transcrever_descobre_antes_de_ouvir(tmp_path, audio):
    from types import SimpleNamespace

    from esteira.transcrever import transcrever

    pedidos = []

    class Modelo(Ouvido):
        def transcribe(self, video, language, **_):
            pedidos.append(language)
            palavra = SimpleNamespace(word=" hola", start=1.0, end=1.4)
            return [SimpleNamespace(words=[palavra], start=1.0, end=1.4)], SimpleNamespace(duration=200)

    transcrever(audio, tmp_path / "ep", [], criar_modelo=lambda modo: Modelo({"es": 0.9, "pt": 0.1}))
    assert pedidos == ["es"] and json.loads((tmp_path / "ep/transcricao/idioma.json").read_text("utf-8")) == {"idioma": "es", "certeza": 0.9}


def test_so_quem_transcreve_le_o_idioma_escrito():
    """O clipline.toml pode dizer "auto": quem ler a chave direto trata "auto" como idioma. As etapas usam fala.idioma()."""
    from pathlib import Path

    podem = {"config.py", "fala.py", "cli.py", "fazer.py"}
    raiz = Path(fala.__file__).parent
    leem = {a.relative_to(raiz).as_posix() for a in raiz.rglob("*.py") if "transcricao_idioma" in a.read_text("utf-8")}
    assert leem <= podem, f"troque por fala.idioma(): {sorted(leem - podem)}"


def test_ninguem_usa_o_nome_do_modulo_para_outra_coisa():
    """`fala` como variável, na mesma função que chama fala.idioma(), quebra só na hora de rodar: o ruff não acusa."""
    import ast
    from pathlib import Path

    erradas = []
    for arquivo in Path(fala.__file__).parent.rglob("*.py"):
        for funcao in ast.walk(ast.parse(arquivo.read_text("utf-8"))):
            if not isinstance(funcao, (ast.FunctionDef, ast.Lambda)):
                continue
            dentro = list(ast.walk(funcao))
            nomes = {a.arg for a in funcao.args.args + funcao.args.kwonlyargs}
            nomes |= {n.id for n in dentro if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            chama = any(isinstance(n, ast.Attribute) and n.attr == "idioma" and isinstance(n.value, ast.Name) and n.value.id == "fala"
                        for n in dentro)
            if "fala" in nomes and chama:
                erradas.append(f"{arquivo.name}:{funcao.lineno}")
    assert not erradas
