"""O comando `estilos`: a lista e a amostra de cada um num corte de verdade."""

import json

from PIL import Image

from esteira import amostra, cli, config
from esteira.aparencia import ESTILOS
from esteira.midia import sondar
from esteira.modelos import Cue
from esteira.receita import Receita, gravar_receita
from tests.auxiliares import gerar_video_teste


def _episodio(tmp_path):
    pasta = tmp_path / "Meu Podcast 1"
    trabalho = pasta / "01-o-gasto" / "trabalho"
    trabalho.mkdir(parents=True)
    (pasta / "transcricao").mkdir()
    video = gerar_video_teste(tmp_path / "ep.mp4", 8)
    (pasta / "episodio.json").write_text(json.dumps({"video": str(video), "duracao": 8}), "utf-8")
    (pasta / "aprovados.json").write_text(json.dumps({"cortes": [
        {"numero": 1, "titulo": "O gasto", "inicio": 0.0, "fim": 7.0, "clima": "leve"}]}), "utf-8")
    palavras = [{"texto": t, "inicio": k * 0.5, "fim": k * 0.5 + 0.4} for k, t in enumerate("O governo gastou mais do que podia neste ano.".split())]
    (pasta / "transcricao" / "palavras.json").write_text(json.dumps(palavras), "utf-8")
    gravar_receita(trabalho, Receita([(0.0, 7.0)], [], [Cue(0.0, 2.0, ["o governo gastou mais"])], encerramento=False))
    return pasta


def test_lista_diz_qual_vale_e_o_que_segura(monkeypatch, capsys):
    ajustes = config.Config(visual_estilo="impacto", escritas=frozenset({"visual_estilo", "legenda_estilo"}))
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    assert cli.principal(["estilos", "--json"]) == 0
    dados = json.loads(capsys.readouterr().out)
    assert [e["nome"] for e in dados["estilos"]] == list(ESTILOS) and [e["nome"] for e in dados["estilos"] if e["ativo"]] == ["impacto"]
    assert "[legenda] estilo" in dados["avisos"][0]


def test_folha_com_o_mesmo_quadro_em_cada_estilo_sem_mexer_no_corte(tmp_path):
    pasta = _episodio(tmp_path)
    antes = (pasta / "01-o-gasto" / "trabalho" / "montagem.json").read_bytes()
    feita = amostra.gerar(pasta, estilos=("classico", "podcast"))
    assert set(feita.videos) == {"classico", "podcast"} and all(abs(sondar(v).duracao - 4) < 0.2 for v in feita.videos.values())
    with Image.open(feita.folha) as folha:
        assert folha.width == 24 + 2 * (amostra.LARGURA + 24)
    assert (pasta / "01-o-gasto" / "trabalho" / "montagem.json").read_bytes() == antes
    assert not (pasta / "01-o-gasto" / "corte.mp4").exists()
    so_um = amostra.gerar(pasta / "01-o-gasto", estilos=("sobrio",))
    assert so_um.folha is None and list(so_um.videos) == ["sobrio"]


def test_pasta_sem_corte_preparado(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "garantir_escrita", lambda p, **k: p)
    assert cli.principal(["estilos", "--amostra", str(tmp_path)]) == 1
    assert "não há cortes" in capsys.readouterr().err


def test_o_quadro_da_folha_cai_no_meio_de_uma_palavra():
    cue = Cue(1.0, 2.2, ["um crescente"], palavras=[[1.0, 1.62], [1.62, 2.2]])
    assert amostra._quadro_da_folha([cue]) == 1.31  # em 1,6 o destaque estaria trocando de palavra
    assert amostra._quadro_da_folha([Cue(0.0, 2.0, ["sem tempos"])]) == amostra.QUADRO
