"""`publicar programar` no terminal: a mesma proposta e o mesmo resumo do painel; só --confirmar agenda."""

import importlib.util
from datetime import datetime
from pathlib import Path

import pytest

from esteira import cli
from esteira.aprovacao import aprovar
from esteira.config import Config
from esteira.cortar import pasta_do_corte
from esteira.modelos import Corte
from esteira.painel import falso
from esteira.publicar import comandos, credenciais, fila
from esteira.publicar.fila import ler_fila
from esteira.receita import Musica
from tests.auxiliares import gerar_video_teste
from tests.auxiliares_painel import criar_episodio
from tests.auxiliares_publicar import FUSO
from tests.test_painel_programar import CREDITO

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(fila, "garantir_escrita", lambda caminho: caminho)
    monkeypatch.setattr(comandos, "TRAVA", tmp_path / "publicar.trava")
    monkeypatch.setattr(comandos, "ler_modos", lambda: {"youtube": "privado", "tiktok": "rascunho"})
    monkeypatch.setattr(comandos.config, "atual", Config)
    monkeypatch.setattr(comandos.config, "agora_do_canal", lambda: datetime(2026, 11, 1, 10, 0, tzinfo=FUSO))
    monkeypatch.setattr(credenciais, "conectadas", lambda: ["youtube", "tiktok"])
    monkeypatch.setattr(comandos, "_redes_reais", falso.publicacao(tmp_path)["redes_publicar"])
    monkeypatch.setattr(falso, "PAUSA", 0)
    lista = [Corte(1, "Um", 1.0, 20.0, "leve"), Corte(2, "Dois", 1.0, 20.0, "leve", instagram=True)]
    pasta = criar_episodio(tmp_path / "cortes", "Ep 01", lista, {1, 2}, musica=Musica("m.mp3", credito=CREDITO))
    for corte in lista:
        destino = pasta_do_corte(pasta, corte)
        gerar_video_teste(destino / "corte.mp4", 1, 1080, 1920)
        aprovar(destino, base=tmp_path)
    return pasta


def _rodar(pasta, *extra):
    return cli.principal(["publicar", "programar", str(pasta), *extra])


def test_sem_confirmar_so_mostra(pasta, capsys):
    assert _rodar(pasta) == 0
    saida = capsys.readouterr().out
    assert "segunda-feira, 02/11/2026 às 18:00 (Brasília), YouTube, TikTok" in saida
    assert "terça-feira, 03/11/2026 às 18:00 (Brasília), YouTube, TikTok" in saida  # o Instagram não tem conta
    assert "Corte 1: Um\nVídeo: corte-aprovado.mp4" in saida and "== TikTok (rascunho" in saida
    assert saida.strip().endswith("Para programar 2 cortes, rode de novo com --inicio 2026-11-02 --confirmar.")
    assert ler_fila(pasta) == [] and not (pasta / "postagens.json").exists()


def test_com_confirmar_agenda_e_relata(pasta, capsys):
    assert _rodar(pasta, "--inicio", "2026-11-10", "--hora", "09:30", "--intervalo", "7", "--confirmar") == 0
    saida = capsys.readouterr().out
    assert "Programando 2 de 2: Dois" in saida and "01 youtube: privado" in saida and "02 tiktok: agendado" in saida
    assert [(i.numero, i.rede, i.data) for i in ler_fila(pasta)] == [
        (1, "youtube", "2026-11-10T09:30:00-03:00"), (1, "tiktok", "2026-11-10T09:30:00-03:00"),
        (2, "youtube", "2026-11-17T09:30:00-03:00"), (2, "tiktok", "2026-11-17T09:30:00-03:00")]
    assert _rodar(pasta) == 0 and "Nenhum corte aprovado esperando uma data." in capsys.readouterr().out


def test_corte_com_problema_fica_de_fora_e_diz_por_que(pasta, capsys):
    (pasta / "01-um" / "post.md").unlink()
    assert _rodar(pasta, "--redes", "tiktok") == 0
    saida = capsys.readouterr().out
    assert "01  Um\n    fica de fora: post.md não encontrado" in saida and "Para programar 1 corte," in saida


def test_escolher_os_numeros(pasta, capsys):
    assert _rodar(pasta, "--numeros", "2") == 0
    saida = capsys.readouterr().out
    assert "01  Um" not in saida and "02  Dois\n    segunda-feira, 02/11/2026" in saida


def test_sem_conta(pasta, monkeypatch, capsys):
    monkeypatch.setattr(credenciais, "conectadas", list)
    assert _rodar(pasta) == 1
    assert "nenhuma destas redes tem conta conectada" in capsys.readouterr().err


@pytest.mark.parametrize("extra", [["--inicio", "10/11"], ["--hora", "9h"], ["--numeros", "um"], ["--intervalo", "x"]])
def test_opcao_mal_escrita(pasta, extra):
    with pytest.raises(SystemExit):
        _rodar(pasta, *extra)


# --- a trava do agente -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("caminho", ["travas/travas.py", ".claude/hooks/travas.py"])
def test_a_trava_nega_o_confirmar_e_deixa_ver_a_proposta(caminho):
    spec = importlib.util.spec_from_file_location("travas_programar", RAIZ / caminho)
    travas = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(travas)

    def decidir(comando):
        return travas.decidir({"tool_name": "Bash", "tool_input": {"command": comando}})

    assert decidir('python -m esteira publicar programar "x" --confirmar')
    assert decidir('python -m esteira publicar programar "x" --inicio 2026-11-10') is None


@pytest.mark.parametrize("comando", [
    ["programar", "x", "--conf"], ["programar", "x", "--confirma"], ["instalar-tarefa", "--confirma"],
    ["agendar", "x", "--numero", "1", "--data", "y", "--confirma"],
])
def test_confirmar_abreviado_nao_vale(comando):
    """A trava procura a palavra inteira: "--conf" passaria por ela."""
    with pytest.raises(SystemExit):
        cli.criar_parser().parse_args(["publicar", *comando])


# --- contas ----------------------------------------------------------------------------------------------------------


def test_conectadas_pede_tudo_o_que_a_rede_usa(monkeypatch):
    guardado = {("youtube", c): "x" for c in ("client_id", "client_secret", "refresh_token")}
    guardado |= {("tiktok", "client_key"): "x", ("instagram", "token"): "x", ("instagram", "user_id"): ""}
    monkeypatch.setattr(credenciais, "ler", lambda rede, campo: guardado.get((rede, campo)))
    assert credenciais.conectadas() == ["youtube"]


def test_sem_cofre_nenhuma_conta(monkeypatch):
    def quebrado(rede, campo):
        raise RuntimeError("No recommended backend was available")

    monkeypatch.setattr(credenciais, "ler", quebrado)
    assert credenciais.conectadas() == []
