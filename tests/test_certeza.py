"""A transcrição diz onde ficou na dúvida, e isso chega a quem escolhe os cortes e a quem confere a legenda."""

import json
from types import SimpleNamespace

from esteira import certeza, conferencia, julgamento
from esteira.modelos import Cue, Palavra
from esteira.receita import Receita
from esteira.transcrever import MODOS, MODOS_CPU, escolher_modos, ler_palavras, memoria_livre, transcrever


def _palavras(*notas, passo=1.0):
    return [Palavra(f"dito{i}", i * passo, i * passo + 0.5, certeza=n) for i, n in enumerate(notas)]


def test_so_a_palavra_duvidosa_e_gravada_com_a_nota(tmp_path):
    ditas = [SimpleNamespace(word=" diseño", start=0.0, end=0.5, probability=0.98),
             SimpleNamespace(word=" Bicenio", start=0.5, end=1.0, probability=0.314)]
    modelo = SimpleNamespace(transcribe=lambda *a, **o: ([SimpleNamespace(words=ditas)], SimpleNamespace(duration=1.0)))
    transcrever(tmp_path / "v.mp4", tmp_path, [], lambda modo: modelo, idioma="es")
    gravadas = json.loads((tmp_path / "transcricao" / "palavras.json").read_text("utf-8"))
    assert gravadas == [{"texto": "diseño", "inicio": 0.0, "fim": 0.5},
                        {"texto": "Bicenio", "inicio": 0.5, "fim": 1.0, "certeza": 0.31}]
    assert [p.certeza for p in ler_palavras(tmp_path)] == [1.0, 0.31]


def test_som_bom_nao_gera_aviso_e_som_ruim_gera():
    assert certeza.aviso(_palavras(*[0.9] * 97, 0.1, 0.1, 0.1)) == ""
    assert certeza.aviso([]) == ""
    assert "12% das palavras" in certeza.aviso(_palavras(*[0.9] * 88, *[0.2] * 12))


def test_janelas_ruins_vizinhas_saem_juntas():
    notas = [0.9] * 20 + [0.2] * 40 + [0.9] * 20 + [0.2] * 3  # a última tem poucas palavras: não dá para julgar
    assert certeza.trechos_ruins(_palavras(*notas)) == [(20.0, 60.0)]


def test_o_agente_sabe_onde_a_transcricao_e_ruim(tmp_path):
    (tmp_path / "transcricao").mkdir()
    (tmp_path / "episodio.json").write_text("{}", "utf-8")
    palavras = [{"texto": "a", "inicio": t, "fim": t + 0.5, "certeza": 0.2 if t < 20 else 0.9} for t in range(60)]
    (tmp_path / "transcricao" / "palavras.json").write_text(json.dumps(palavras), "utf-8")
    assert "00:00:00 a 00:00:20" in julgamento.pergunta_cortes(tmp_path, 30, 60).texto
    (tmp_path / "transcricao" / "palavras.json").unlink()
    assert "tem muita palavra errada" not in julgamento.pergunta_cortes(tmp_path, 30, 60).texto


def test_a_conferencia_lista_as_duvidas_que_estao_na_legenda():
    palavras = [Palavra("estudiar", 10.0, 10.4), Palavra("Bicenio,", 10.4, 10.9, certeza=0.1),
                Palavra("en", 11.0, 11.2, certeza=0.1), Palavra("Canguís", 40.0, 40.5, certeza=0.3)]
    receita = Receita([(10.0, 12.0), (39.0, 41.0)], [], [Cue(0.0, 2.0, ["estudiar Bicenio,", "en"]), Cue(2.0, 4.0, ["canvas"])])
    itens = conferencia.julgar_duvidas(palavras, receita)
    assert len(itens) == 1 and "“Bicenio” (0:00)" in itens[0].mensagem
    assert "Canguís" not in itens[0].mensagem  # a pessoa já corrigiu
    assert conferencia.julgar_duvidas(palavras[:1], receita) == []


def test_o_modo_cabe_na_memoria_livre_da_placa():
    def primeiro(livre):
        return escolher_modos("auto", lambda: True, lambda: livre)[0]

    assert primeiro(None) == primeiro(12000) == MODOS[0]
    assert primeiro(5000) == MODOS[1] and primeiro(3000) == MODOS[2]
    assert escolher_modos("auto", lambda: True, lambda: 500) == [MODOS[2], *MODOS_CPU]
    assert escolher_modos("cuda", lambda: True, lambda: 500) == MODOS  # quem escolheu a placa continua mandando


def test_sem_nvidia_smi_nao_se_sabe_a_memoria(monkeypatch):
    def falta(*_a, **_o):
        raise FileNotFoundError

    monkeypatch.setattr("esteira.transcrever.subprocess.run", falta)
    assert memoria_livre() is None
