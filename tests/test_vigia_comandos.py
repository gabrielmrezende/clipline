"""`clipline vigiar` no terminal: a rodada, e ligar e desligar com um agendador falso. Nenhuma tarefa é criada de verdade."""

import sys
from datetime import datetime
from types import SimpleNamespace

import pytest

from esteira import caminhos, cli, config, vigia, vigia_comandos
from esteira.config import Config
from esteira.novidades import Ficha, NaLista
from esteira.publicar.agendador import Execucao
from esteira.publicar.fila import Ocupado
from tests.test_publicar_tarefa import SEM_SYSTEMD

CANAL = "UC" + "a" * 22


class Agendador:
    """O schtasks: guarda as tarefas criadas."""

    def __init__(self, respostas=None):
        self.respostas, self.comandos, self.tarefas = dict(respostas or {}), [], set()

    def __call__(self, comando, entrada=None):
        self.comandos.append((comando, entrada))
        if comando[0] != "schtasks":
            return self.respostas.get(" ".join(comando[:2]), Execucao(0))
        nome = comando[comando.index("/TN") + 1]
        if "/Create" in comando:
            self.tarefas.add(nome)
        if "/Delete" in comando:
            self.tarefas.discard(nome)
        return Execucao(0 if nome in self.tarefas or "/Delete" in comando else 1)

    def mudou(self):
        return [c for c, _ in self.comandos if "/Query" not in c and c[:2] != ["systemctl", "--user"]]


@pytest.fixture
def pc(monkeypatch, tmp_path):
    base = tmp_path / "2 - Cortes"
    canal = {"abas": [[NaLista("velho______", "Velho", 3600.0, False)], []], "fazer": []}
    monkeypatch.setattr(caminhos, "CORTES", base)
    monkeypatch.setattr(vigia_comandos, "LOG", tmp_path / "logs" / "vigiar.log")
    monkeypatch.setattr(vigia_comandos, "CASA", tmp_path / "casa")
    agendador = Agendador()
    monkeypatch.setattr(vigia_comandos, "EXECUTAR", agendador)
    monkeypatch.setattr(vigia_comandos.agendador, "sistema_atual", lambda: "windows")
    monkeypatch.setattr(config, "atual", lambda: Config(auto_canais=(CANAL,), canal="Meu Canal"))
    monkeypatch.setattr(vigia, "escolher_motor", lambda: vigia.Motor("claude"))
    monkeypatch.setattr(vigia_comandos, "DEPENDENCIAS", lambda: vigia.Dependencias(
        listar=lambda _: canal["abas"], livre=lambda _: 500 * vigia.GB, fazer=lambda *a: canal["fazer"].append(a),
        consultar=lambda _: Ficha(CANAL, 3600.0, datetime.now().astimezone(), False, False),
        pasta_entrada=tmp_path / "entrada"))
    return SimpleNamespace(base=base, agendador=agendador, canal=canal, log=tmp_path / "logs" / "vigiar.log")


def test_ligar_sem_confirmar_so_mostra(pc, capsys):
    assert cli.principal(["vigiar", "--ligar"]) == 0
    saida = capsys.readouterr().out
    assert pc.agendador.mudou() == [] and not pc.base.exists()
    assert CANAL in saida and "Até 1 episódio por dia" in saida and "gasta do limite" in saida and "Nada é publicado" in saida
    assert "schtasks /Create" in saida and "Nada foi criado." in saida and "-m esteira vigiar --ligar --confirmar" in saida


def test_ligar_marca_o_acervo_antes_de_criar_a_tarefa(pc, capsys):
    assert cli.principal(["vigiar", "--ligar", "--confirmar"]) == 0
    assert pc.agendador.tarefas == {"Meu Canal - vigiar"} and vigia_comandos.onde_esta() == "windows"
    estado = vigia.ler(pc.base)
    assert estado.canais[CANAL].vistos == ["velho______"] and pc.canal["fazer"] == []
    assert "Vigia ligada" in capsys.readouterr().out


def test_ligar_de_novo_nao_perde_a_fila_e_desligar_perde(pc, capsys):
    cli.principal(["vigiar", "--ligar", "--confirmar"])
    pc.canal["abas"][0].insert(0, NaLista("novo_______", "Novo", 3600.0, False))
    cli.principal(["vigiar", "--ligar", "--confirmar"])
    assert list(vigia.ler(pc.base).videos) == ["novo_______"] and pc.canal["fazer"] == []
    assert cli.principal(["vigiar", "--desligar"]) == 0 and pc.agendador.tarefas
    assert "Nada foi mudado." in capsys.readouterr().out
    assert cli.principal(["vigiar", "--desligar", "--confirmar"]) == 0
    assert not pc.agendador.tarefas and vigia_comandos.onde_esta() is None
    assert vigia.ler(pc.base).videos == {} and vigia.ler(pc.base).canais == {}


def test_rodadas_de_teste_antes_de_ligar_nao_valem_como_ligada(pc):
    cli.principal(["vigiar"])
    pc.canal["abas"][0].insert(0, NaLista("entre______", "Entre uma coisa e outra", 3600.0, False))
    cli.principal(["vigiar", "--ligar", "--confirmar"])
    assert vigia.ler(pc.base).videos == {} and "entre______" in vigia.ler(pc.base).canais[CANAL].vistos


@pytest.mark.parametrize("quebra, frase", [("canal", "[automatico] canais"), ("ytdlp", "Falta o yt-dlp")])
def test_ligar_sem_o_que_precisa_explica(pc, monkeypatch, capsys, quebra, frase):
    if quebra == "canal":
        monkeypatch.setattr(config, "atual", Config)
    else:
        monkeypatch.setattr(vigia.novidades, "versao_do_ytdlp", lambda: "")
    assert cli.principal(["vigiar", "--ligar", "--confirmar"]) == 1
    assert frase in capsys.readouterr().err and pc.agendador.mudou() == []


def test_agendador_que_recusa_vira_erro_claro(pc, monkeypatch, capsys):
    monkeypatch.setattr(vigia_comandos, "EXECUTAR", lambda comando, entrada=None: Execucao(1, "Acesso negado."))
    assert cli.principal(["vigiar", "--ligar", "--confirmar"]) == 1
    assert "Acesso negado." in capsys.readouterr().err


def test_linux_leva_o_path_e_nunca_uma_chave(pc, monkeypatch, capsys):
    monkeypatch.setattr(vigia_comandos.agendador, "sistema_atual", lambda: "linux")
    monkeypatch.setattr(vigia_comandos, "EXECUTAR", Agendador({**SEM_SYSTEMD, "crontab -l": Execucao(1, "no crontab")}))
    monkeypatch.setenv("PATH", "/home/ana/.local/bin:/usr/bin")
    monkeypatch.setenv("HF_TOKEN", "hf_segredo")
    assert cli.principal(["vigiar", "--ligar", "--confirmar"]) == 0
    [texto] = [entrada for comando, entrada in vigia_comandos.EXECUTAR.comandos if comando == ["crontab", "-"]]
    assert "PATH=/home/ana/.local/bin:/usr/bin" in texto and "hf_segredo" not in texto + capsys.readouterr().out


def test_desligar_com_a_vigia_trabalhando(pc, monkeypatch, capsys):
    cli.principal(["vigiar", "--ligar", "--confirmar"])
    monkeypatch.setattr(vigia, "esquecer", lambda: (_ for _ in ()).throw(Ocupado("x")))
    assert cli.principal(["vigiar", "--desligar", "--confirmar"]) == 0
    assert "vai até o fim" in capsys.readouterr().out and not pc.agendador.tarefas


def test_rodada_escreve_no_log_e_a_segunda_vigia_sai_sem_erro(pc, capsys):
    assert cli.principal(["vigiar"]) == 0
    assert "Só o que ele publicar a partir de agora" in pc.log.read_text("utf-8")
    capsys.readouterr()
    with vigia.so_uma(pc.base):
        assert cli.principal(["vigiar"]) == 0
    assert capsys.readouterr().out == "A vigia já está trabalhando em outro processo.\n"


def test_disco_cheio_na_rodada_fica_no_log(pc, monkeypatch):
    monkeypatch.setattr(caminhos, "gravar_atomico", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "sem espaço")))
    assert cli.principal(["vigiar"]) == 1 and "sem espaço" in pc.log.read_text("utf-8")


@pytest.mark.parametrize("argumentos", [["--lig"], ["--ligar", "--conf"], ["--ligar", "--desligar"]])
def test_opcao_cortada_nao_vale(pc, argumentos):
    """As travas do agente procuram a palavra inteira: "--conf" passaria por elas."""
    with pytest.raises(SystemExit):
        cli.principal(["vigiar", *argumentos])


def test_comando_para_colar_usa_o_python_do_venv(monkeypatch):
    monkeypatch.setattr(sys, "executable", str(caminhos.AUTOMACAO / ".venv" / "bin" / "python"))
    assert vigia_comandos.comando("vigiar").replace("\\", "/") == ".venv/bin/python -m esteira vigiar"
