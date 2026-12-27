"""O que os cortes publicados renderam: ligar ao corte certo, comparar com a mediana e levar para a próxima escolha."""

import json
import os
from datetime import datetime, timedelta

import pytest

from esteira import cli, julgamento, resultados
from esteira.entrada import ErroEntrada
from esteira.estilo import Publicado
from esteira.resultados import Resultado, atualizar, comparar, do_episodio, ler, ligar, para_a_escolha, pistas, vencido

AGORA = datetime(2026, 12, 27, 12)
POST = "# Corte\n\n## YouTube\nTítulo: {t}\nDescrição:\nx\n\n## Instagram\nx\n\n## TikTok\nx\n"


def _video(id, titulo, vistas):
    return Publicado(id, titulo, vistas, f"https://www.youtube.com/shorts/{id}")


@pytest.fixture
def base(tmp_path):
    """Um episódio com três cortes: um enviado pela esteira, um postado à mão com outro título e um não publicado."""
    raiz = tmp_path / "2 - Cortes"
    pasta = raiz / "Podcast 01 - Ana"
    cortes = [{"numero": n, "titulo": t, "inicio": 10.0 * n, "fim": 10.0 * n + 40, "clima": "leve"}
              for n, t in ((1, "Quem paga a conta?"), (2, "O segredo do pão"), (3, "Não saiu"))]
    (pasta / "agente").mkdir(parents=True)
    (pasta / "transcricao").mkdir()
    (pasta / "transcricao" / "texto.md").write_text("[00:00:01] fala\n", "utf-8")
    (pasta / "episodio.json").write_text(json.dumps({"video": "v.mp4", "convidado": "Ana"}), "utf-8")
    (pasta / "aprovados.json").write_text(json.dumps({"cortes": cortes}), "utf-8")
    (pasta / "agente" / "cortes.resposta.json").write_text(json.dumps({"cortes": [
        {"titulo": "Quem paga a conta?", "abertura": "Ninguém <b>te conta</b> isso", "notas": {"gancho": 9, "clareza": True, "contexto": 8}}]}), "utf-8")
    (pasta / "postagens.json").write_text(json.dumps({"itens": [
        {"numero": 1, "rede": "youtube", "data": "2026-12-01T18:00:00-03:00", "estado": "publicado", "id_rede": "aaa"}]}), "utf-8")
    for n, nome, titulo in ((1, "01-quem-paga-a-conta", "Outro título"), (2, "02-o-segredo-do-pao", "O SEGREDO do pão! #shorts")):
        destino = pasta / nome
        destino.mkdir()
        (destino / "post.md").write_text(POST.format(t=titulo), "utf-8")
        (destino / "corte.mp4").write_bytes(b"x")
        antes = (AGORA - timedelta(days=20)).timestamp()
        os.utime(destino / "corte.mp4", (antes, antes))
    return raiz


def test_liga_pelo_envio_e_pelo_titulo(base):
    achados = ligar(base, [_video("aaa", "Mudei o título", 900), _video("bbb", "O segredo do pão", 100), _video("ccc", "Alheio", 5)], AGORA)
    assert [(r.numero, r.visualizacoes, r.dias) for r in achados] == [(1, 900, 25), (2, 100, 20)]
    assert achados[0].vezes == 1.8 and achados[1].vezes == 0.2  # mediana 500
    assert achados[0].notas == {"gancho": 9.0} and achados[0].abertura == "Ninguém b te conta /b isso"


def test_titulo_repetido_no_canal_nao_e_palpite(base):
    videos = [_video("b1", "O segredo do pão", 10), _video("b2", "O segredo do pao", 99999)]
    assert ligar(base, videos, AGORA) == []


def test_video_sem_contagem_e_episodio_quebrado_ficam_de_fora(base):
    quebrado = base / "Podcast 02 - Bia"
    quebrado.mkdir()
    (quebrado / "aprovados.json").write_text("{", "utf-8")
    assert ligar(base, [_video("aaa", "x", None)], AGORA) == []


def _r(n, vistas, dias=30, **extra):
    return Resultado("ep", n, f"Corte {n}", "l", vistas, dias, extra.pop("duracao", 40.0), **extra)


def test_novo_demais_nao_entra_na_conta():
    r = comparar([_r(1, 10), _r(2, 30), _r(3, 5000, dias=2)])
    assert [(x.numero, x.vezes) for x in r] == [(2, 1.5), (1, 0.5), (3, None)]
    assert "cedo para comparar" in resultados.texto(r) and "Faltam 6 cortes" in resultados.texto(r)


def test_poucos_cortes_nao_ensinam_nada():
    assert para_a_escolha(comparar([_r(n, n * 100) for n in range(1, 8)])) == ""
    texto = para_a_escolha(comparar([_r(n, n * 100, abertura="Oi", clima="leve") for n in range(1, 10)]))
    linhas = texto.splitlines()
    assert linhas[0].startswith("9 cortes") and linhas[2] == '- 1,8 vezes a mediana: "Corte 9" | 40 s | clima leve | sem imagens | abre com "Oi"'
    assert len(linhas) == 3 + 2 * resultados.MOSTRAR


def test_pistas_so_com_diferenca_grande_e_amostra():
    bons = [_r(n, 1000 + n, duracao=35.0, notas={"gancho": 9.0}, imagens=2) for n in range(6)]
    ruins = [_r(n, 10 + n, duracao=75.0, notas={"gancho": 6.0}, imagens=2) for n in range(6, 12)]
    achadas = pistas(comparar(bons + ruins))
    assert achadas == ["Duração: 35 s nos 4 mais vistos, 75 s nos 4 menos vistos.",
                       "Nota de gancho: 9 nos 4 mais vistos, 6 nos 4 menos vistos."]
    assert pistas(comparar(bons)) == []


def test_atualizar_grava_e_vence_em_tres_dias(base):
    pedidos = []

    def listar(url):
        pedidos.append(url)
        return [_video("aaa", "x", 900)], "UC", "Canal"

    atualizar(base, "UC" + "a" * 22, AGORA, listar)
    assert pedidos == ["https://www.youtube.com/channel/UC" + "a" * 22]
    lidos, quando = ler(base)
    assert lidos[0].visualizacoes == 900 and quando == AGORA
    assert not vencido(base, AGORA + timedelta(days=2)) and vencido(base, AGORA + timedelta(days=3))


def test_no_fazer_sem_canal_ou_sem_rede_segue_calado(base, monkeypatch):
    def cai(*_):
        raise ErroEntrada("sem rede")

    monkeypatch.setattr(resultados, "atualizar", cai)
    resultados.atualizar_se_preciso(base, (), AGORA)
    resultados.atualizar_se_preciso(base, ("UC" + "a" * 22,), AGORA)
    assert not (base / resultados.ARQUIVO).exists()


def _guardar(base, muitos):
    from dataclasses import asdict

    (base / resultados.ARQUIVO).write_text(json.dumps({"atualizado": AGORA.isoformat(), "cortes": [asdict(r) for r in comparar(muitos)]}), "utf-8")


def test_a_pergunta_leva_como_dado_e_nao_muda_no_meio(base):
    pasta = base / "Podcast 01 - Ana"
    sem = julgamento.pergunta_cortes(pasta, 30, 90, contexto=pasta).texto
    assert "<resultados>" not in sem  # canal novo: a pergunta é a de sempre
    _guardar(base, [_r(n, n * 100) for n in range(1, 10)])
    com = julgamento.pergunta_cortes(pasta, 30, 90, contexto=pasta).texto
    assert com.index("<dados>") < com.index("<resultados>\n9 cortes") and "pouca amostra" in com
    _guardar(base, [_r(n, n * 7) for n in range(1, 13)])
    assert julgamento.pergunta_cortes(pasta, 30, 90, contexto=pasta).texto == com
    assert do_episodio(pasta).startswith("9 cortes")


def test_comando_sem_canal_diz_o_que_fazer(capsys, monkeypatch, base):
    from esteira import config

    monkeypatch.setattr(config, "atual", lambda: config.Config())
    assert cli.principal(["resultados"]) == 1 and "diga o canal" in capsys.readouterr().err
    monkeypatch.setattr(resultados, "atualizar", lambda b, c: ligar(b, [_video("aaa", "x", 900)], AGORA))
    assert cli.principal(["resultados", "https://www.youtube.com/@canal", "--cortes", str(base)]) == 0
    assert "Quem paga a conta?" in capsys.readouterr().out
