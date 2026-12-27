"""A vigia contra o que acontece de verdade: computador desligado, vídeo apagado, disco cheio, relógio errado. A rede, o
agente e o relógio são falsos; a fila, o arquivo e a trava são os de verdade."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from esteira import caminhos, config, fazer, vigia
from esteira.config import Config
from esteira.entrada import ErroEntrada
from esteira.fazer import Resultado
from esteira.motor import Motor
from esteira.novidades import Ficha, NaLista
from esteira.publicar.fila import Ocupado

CANAL, OUTRO = "UC" + "a" * 22, "UC" + "b" * 22
BRASILIA = timezone(timedelta(hours=-3))
LIGOU = datetime(2026, 12, 1, 12, 0, tzinfo=BRASILIA)
HORA, DIA = timedelta(hours=1), timedelta(days=1)
RAIZ = Path(__file__).resolve().parent.parent


def ident(nome):
    return nome.ljust(11, "_")


class Mundo:
    """O YouTube, o computador e o relógio."""

    def __init__(self, base: Path):
        self.base, self.agora = base, LIGOU
        self.abas = {CANAL: ([], []), OUTRO: ([], [])}
        self.fichas, self.consultas, self.feitos, self.ditos, self.motores = {}, [], [], [], []
        self.erro_da_lista, self.recados = None, []
        self.livre = 500 * vigia.GB
        self.resultado = lambda id: self.pronto(id)

    def publicar(self, nome, quando=None, canal=CANAL, aba=0, minutos=60.0, esperar=False, em_pe=False, dono=None):
        segundos = None if minutos is None else minutos * 60
        self.abas[canal][aba].insert(0, NaLista(ident(nome), f"Título {nome}", segundos, esperar))
        self.fichas[ident(nome)] = Ficha(dono or canal, segundos, quando or self.agora, em_pe, esperar)

    def pasta(self, id):
        pasta = self.base / f"Ep {id}"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "episodio.json").write_text(json.dumps({"video": "x", "baixado_de": {"id": id}}), "utf-8")
        return pasta

    def pronto(self, id):
        cortes = {1: {"estado": "pronto", "conferencia": "passou"}, 2: {"estado": "pronto", "conferencia": "não passou"}}
        return Resultado(fazer.PRONTO, "2 cortes prontos", self.pasta(id), cortes)

    def _listar(self, canal):
        if self.erro_da_lista:
            raise ErroEntrada(self.erro_da_lista)
        return [list(aba) for aba in self.abas[canal]]

    def _consultar(self, id):
        self.consultas.append(id)
        ficha = self.fichas[id]
        if isinstance(ficha, str):
            raise ErroEntrada(f"o yt-dlp falhou: {ficha}")
        return ficha

    def _fazer(self, alvo, motor, _dizer):
        id = alvo.rsplit("=", 1)[1]
        self.feitos.append(id.rstrip("_"))
        self.motores.append(motor.nome)
        return self.resultado(id)

    def deps(self):
        return vigia.Dependencias(self._listar, self._consultar, self._fazer, lambda: Motor("claude"), lambda _: self.livre,
                                  lambda mensagem, nome: self.recados.append((mensagem, nome)), base=self.base, pasta_entrada=self.base / "entrada", agora=lambda: self.agora)

    def rodar(self, passou=timedelta(0), **opcoes):
        self.agora += passou
        return vigia.rodar(self.deps(), self.ditos.append, **opcoes)

    def video(self, nome):
        return vigia.ler(self.base).videos[ident(nome)]


@pytest.fixture
def ajustes(monkeypatch):
    def usar(**campos):
        monkeypatch.setattr(config, "atual", lambda: Config(**{"auto_canais": (CANAL,), **campos}))

    usar()
    return usar


@pytest.fixture
def mundo(tmp_path, ajustes):
    m = Mundo(tmp_path / "2 - Cortes")
    m.publicar("velho1", LIGOU - 400 * DIA)
    m.publicar("velho2", LIGOU - 2 * HORA)
    return m


def ligado(mundo):
    mundo.rodar()
    assert mundo.feitos == [] and mundo.consultas == []
    return mundo


# --- o que é novo ---------------------------------------------------------------------------------------------------


def test_na_primeira_vez_nada_do_acervo_e_feito(mundo):
    estado = mundo.rodar()
    assert mundo.feitos == [] and estado.videos == {}
    assert mundo.rodar(HORA).mensagem == "Nada novo." and mundo.feitos == [] and mundo.consultas == []


def test_episodio_novo_vira_cortes_uma_vez_so(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.rodar(2 * HORA)
    for _ in range(3):
        mundo.rodar(DIA)
    assert mundo.feitos == ["novo"]
    video = mundo.video("novo")
    assert (video.estado, video.pasta, video.prontos, video.precisam) == (vigia.PRONTO, "Ep novo_______", 1, 1)
    assert mundo.recados == [("1 corte pronto para ver. Um corte precisa de você", "Título novo")]


def test_ligou_sem_internet_e_o_acervo_continua_de_fora(mundo):
    mundo.erro_da_lista = "o yt-dlp falhou: getaddrinfo failed"
    estado = mundo.rodar()
    assert estado.mensagem == vigia.SEM_REDE and estado.olhou == "" and estado.avisados == []
    mundo.erro_da_lista = None
    mundo.publicar("novo", LIGOU + HORA)
    mundo.rodar(3 * HORA)
    assert mundo.feitos == ["novo"]
    assert mundo.consultas == [ident("novo"), ident("velho2")]  # o primeiro antigo encerra: o resto é acervo
    mundo.rodar(DIA)
    assert mundo.feitos == ["novo"] and len(mundo.consultas) == 2


def test_shorts_curto_em_pe_e_de_outro_canal_ficam_de_fora(mundo):
    ligado(mundo)
    mundo.publicar("curto", LIGOU + HORA, minutos=3)
    mundo.publicar("empe", LIGOU + HORA, em_pe=True)
    mundo.publicar("parceria", LIGOU + HORA, dono=OUTRO)
    mundo.rodar(2 * HORA)
    mundo.rodar(HORA)
    assert mundo.feitos == [] and sorted(mundo.consultas) == [ident("empe"), ident("parceria")]


def test_ao_vivo_e_estreia_esperam_ir_ao_ar(mundo):
    mundo.publicar("estreia", LIGOU - 3 * DIA, minutos=None, esperar=True)  # já marcada quando a vigia chegou
    ligado(mundo).publicar("live", LIGOU + HORA, aba=1, minutos=None, esperar=True)
    mundo.rodar(2 * HORA)
    assert mundo.feitos == [] and mundo.consultas == []
    mundo.abas[CANAL][0].pop(0)
    mundo.abas[CANAL][1].pop(0)
    mundo.publicar("estreia", LIGOU + 5 * HORA)
    mundo.publicar("live", LIGOU + 6 * HORA, aba=1)
    mundo.rodar(6 * HORA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["estreia", "live"]


def test_video_velho_que_volta_para_a_lista_nao_e_novidade(mundo):
    ligado(mundo)
    mundo.publicar("antigo", LIGOU - 90 * DIA)  # estava privado, ou subiu porque apagaram outro
    mundo.rodar(DIA)
    assert mundo.feitos == [] and vigia.ler(mundo.base).videos == {}


def test_canal_que_entra_depois_comeca_do_dia_em_que_entrou(mundo, ajustes):
    mundo.publicar("acervo", LIGOU + DIA, canal=OUTRO)
    ligado(mundo)
    ajustes(auto_canais=(CANAL, OUTRO))
    mundo.rodar(3 * DIA)
    assert mundo.feitos == []
    mundo.publicar("dooutro", LIGOU + 4 * DIA, canal=OUTRO)
    mundo.rodar(2 * DIA)
    assert mundo.feitos == ["dooutro"]


def test_canal_tirado_do_toml_nao_e_mais_olhado(mundo, ajustes):
    ligado(mundo).publicar("a", LIGOU + HORA)
    mundo.publicar("b", LIGOU + 2 * HORA)
    mundo.rodar(3 * HORA)
    ajustes(auto_canais=(OUTRO,))
    mundo.rodar(DIA)
    assert mundo.feitos == ["a"] and list(vigia.ler(mundo.base).canais) == [OUTRO]
    ajustes(auto_canais=())
    assert mundo.rodar(DIA).mensagem == vigia.SEM_CANAL


# --- a vida real ----------------------------------------------------------------------------------------------------


def test_computador_desligado_tres_dias(mundo):
    ligado(mundo)
    for dia in (1, 2, 3):
        mundo.publicar(f"dia{dia}", LIGOU + dia * DIA)
    mundo.rodar(3 * DIA + HORA)
    assert mundo.feitos == ["dia1"]  # do mais antigo para o mais novo, um por dia
    mundo.rodar(HORA)
    assert mundo.feitos == ["dia1"]
    mundo.rodar(DIA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["dia1", "dia2", "dia3"]


def test_dois_no_mesmo_dia_respeitam_o_limite(mundo, ajustes):
    ligado(mundo).publicar("cedo", LIGOU + HORA)
    mundo.publicar("tarde", LIGOU + 4 * HORA)
    mundo.rodar(5 * HORA)
    assert mundo.feitos == ["cedo"] and mundo.video("tarde").estado == vigia.FILA
    ajustes(vigia_por_dia=2)
    mundo.rodar(HORA)
    assert mundo.feitos == ["cedo", "tarde"]


def test_apagado_entre_a_lista_e_o_download_nao_gasta_a_vaga(mundo):
    ligado(mundo).publicar("sumiu", LIGOU + HORA)
    mundo.publicar("fica", LIGOU + 2 * HORA)
    mundo.resultado = lambda id: (mundo.pronto(id) if id.startswith("fica") else Resultado(
        fazer.ERRO, "o yt-dlp falhou: ERROR: [youtube] x: Video unavailable. This video has been removed by the uploader", None))
    mundo.rodar(3 * HORA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["sumiu", "fica"] and mundo.video("sumiu").estado == vigia.SUMIU
    assert len(mundo.recados) == 1  # só o do que ficou pronto


def test_falha_tenta_tres_vezes_com_intervalo_e_para(mundo):
    ligado(mundo).publicar("ruim", LIGOU + HORA)
    mundo.resultado = lambda id: Resultado(fazer.ERRO, "o Claude não respondeu", mundo.pasta(id))
    mundo.rodar(2 * HORA)
    mundo.rodar(HORA / 2)
    assert len(mundo.feitos) == 1 and mundo.video("ruim").motivo == "o Claude não respondeu"
    mundo.rodar(HORA)
    mundo.rodar(HORA)
    assert len(mundo.feitos) == 2
    mundo.rodar(6 * HORA)
    assert len(mundo.feitos) == 3 and mundo.video("ruim").estado == vigia.PAROU
    for _ in range(5):
        mundo.rodar(DIA)
    assert len(mundo.feitos) == 3 and mundo.recados == [("Um episódio precisa de você", "Título ruim")]


def test_canal_nao_liberado_pelo_fazer_para_na_hora(mundo):
    ligado(mundo).publicar("x", LIGOU + HORA)
    mundo.resultado = lambda id: Resultado(fazer.PARADO, "Este canal não está liberado.", None)
    mundo.rodar(2 * HORA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["x"] and mundo.video("x").estado == vigia.PAROU


def test_ytdlp_velho_diz_como_atualizar_e_chama_a_pessoa_uma_vez(mundo, monkeypatch):
    monkeypatch.setattr(vigia.novidades, "versao_do_ytdlp", lambda: "2026.01.10")
    ligado(mundo)
    mundo.erro_da_lista = "o yt-dlp falhou: ERROR: Unable to extract initial data"
    for n in range(1, vigia.TROPECOS + 3):
        estado = mundo.rodar(HORA)
        assert estado.avisados == ([f"canal {CANAL}"] if n >= vigia.TROPECOS else [])
    assert mundo.recados == [("A vigia precisa de você", "")]
    assert "10/01/2026" in estado.mensagem and "pip install -U yt-dlp" in estado.mensagem
    mundo.erro_da_lista = None
    assert mundo.rodar(HORA).avisados == []


def test_ytdlp_quebrado_no_video_nao_abre_o_canal_inteiro_nem_perde_o_episodio(mundo):
    ligado(mundo)
    for n in range(6):
        mundo.publicar(f"v{n}", LIGOU + HORA)
        mundo.fichas[ident(f"v{n}")] = "ERROR: Sign in to confirm you're not a bot"
    mundo.rodar(2 * HORA)
    assert len(mundo.consultas) == vigia.FALHAS_POR_RODADA and mundo.feitos == []
    for n in range(6):
        mundo.fichas[ident(f"v{n}")] = Ficha(CANAL, 3600.0, LIGOU + HORA, False, False)
    mundo.rodar(HORA)
    assert len(vigia.ler(mundo.base).videos) == 6


def test_disco_cheio_espera_sem_gastar_nada(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.livre = 3 * vigia.GB
    estado = mundo.rodar(2 * HORA)
    assert mundo.feitos == [] and "Pouco espaço no disco: há 3 GB livres e este episódio pede 6 GB" in estado.mensagem
    assert mundo.rodar(HORA).avisados == [vigia.SEM_ESPACO] and mundo.video("novo").tentativas == 0
    mundo.livre = 100 * vigia.GB
    assert mundo.rodar(HORA).avisados == [] and mundo.feitos == ["novo"]
    assert [m for m, _ in mundo.recados] == ["A vigia precisa de você", "1 corte pronto para ver. Um corte precisa de você"]


def test_disco_que_enche_no_meio_nao_conta_como_falha_do_video(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)

    def enche(id):
        mundo.livre = 0
        return Resultado(fazer.ERRO, "OSError: [Errno 28] No space left on device", mundo.pasta(id))

    mundo.resultado = enche
    assert mundo.rodar(2 * HORA).avisados == [vigia.SEM_ESPACO]
    assert (mundo.video("novo").estado, mundo.video("novo").tentativas) == (vigia.FILA, 0)
    mundo.livre, mundo.resultado = 100 * vigia.GB, mundo.pronto
    mundo.rodar(HORA)
    assert mundo.video("novo").estado == vigia.PRONTO  # a pasta existe, mas foi a vigia que começou


def test_sem_conseguir_gravar_nao_comeca(mundo, monkeypatch):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    monkeypatch.setattr(vigia.caminhos, "gravar_atomico", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "sem espaço")))
    with pytest.raises(OSError):
        mundo.rodar(2 * HORA)
    assert mundo.feitos == []


@pytest.mark.parametrize("fuso", [timezone.utc, timezone(timedelta(hours=9)), timezone(timedelta(hours=-10))])
def test_fuso_diferente_no_meio_do_caminho(mundo, fuso):
    ligado(mundo).publicar("novo", (LIGOU + HORA).astimezone(timezone.utc))
    mundo.agora = mundo.agora.astimezone(fuso)
    mundo.rodar(2 * HORA)
    mundo.rodar(HORA)
    assert mundo.feitos == ["novo"]


def test_relogio_adiantado_na_hora_de_ligar_nao_perde_o_episodio_do_dia(mundo):
    mundo.agora = LIGOU + 5 * HORA  # o relógio daqui está 5 h na frente
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.agora = LIGOU
    mundo.rodar(2 * HORA)
    assert mundo.feitos == ["novo"]


def test_relogio_acertado_para_tras_nao_prende_a_nova_tentativa(mundo):
    ligado(mundo).publicar("ruim", LIGOU + HORA)
    mundo.resultado = lambda id: Resultado(fazer.ERRO, "caiu", mundo.pasta(id))
    mundo.rodar(400 * HORA / 4)
    mundo.agora = LIGOU + 2 * HORA
    mundo.rodar()
    assert len(mundo.feitos) == 2


def test_longe_demais_nao_e_novidade(mundo):
    ligado(mundo).publicar("mes", LIGOU + DIA)
    mundo.publicar("ontem", LIGOU + 29 * DIA)
    mundo.rodar(30 * DIA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["ontem"]


# --- dois ao mesmo tempo, e quem caiu -------------------------------------------------------------------------------


def test_processo_morto_no_meio_continua_o_mesmo_video(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)

    def cai(id):
        mundo.pasta(id)
        raise KeyboardInterrupt

    mundo.resultado = cai
    with pytest.raises(KeyboardInterrupt):
        mundo.rodar(2 * HORA)
    assert mundo.video("novo").estado == vigia.FAZENDO
    mundo.resultado = mundo.pronto
    mundo.rodar(HORA)
    assert mundo.feitos == ["novo", "novo"] and (mundo.video("novo").estado, mundo.video("novo").quedas) == (vigia.PRONTO, 1)


def test_video_que_sempre_derruba_o_programa_para(mundo):
    ligado(mundo).publicar("bomba", LIGOU + HORA)

    def cai(id):
        raise KeyboardInterrupt

    mundo.resultado = cai
    for _ in range(vigia.QUEDAS):
        with pytest.raises(KeyboardInterrupt):
            mundo.rodar(2 * HORA)
    mundo.rodar(HORA)
    mundo.rodar(DIA)
    assert len(mundo.feitos) == vigia.QUEDAS and mundo.video("bomba").estado == vigia.PAROU


def test_dois_processos_nao_vigiam_juntos(mundo):
    mundo.base.mkdir(parents=True)
    codigo = ("import sys; from pathlib import Path; from esteira import vigia\n"
              "with vigia.so_uma(Path(sys.argv[1])):\n print('peguei', flush=True); sys.stdin.read()")
    ambiente = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    outro = subprocess.Popen([sys.executable, "-c", codigo, str(mundo.base)], cwd=RAIZ, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, env={**ambiente, caminhos.VARIAVEL_RAIZ: str(mundo.base.parent)})
    try:
        assert outro.stdout.readline().strip() == b"peguei"
        with pytest.raises(Ocupado, match="já está trabalhando"):
            mundo.rodar()
    finally:
        outro.kill()  # morto sem soltar: o sistema solta por ele
        outro.wait(20)
    prazo = time.monotonic() + 20  # o python do .venv é um lançador: o processo de verdade morre um instante depois dele
    while time.monotonic() < prazo:
        try:
            mundo.rodar()
            break
        except Ocupado:
            time.sleep(0.1)
    else:
        pytest.fail("a trava ficou presa depois que o processo morreu")


def test_outro_fazer_em_andamento_faz_a_vigia_esperar(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    trava = mundo.pasta("daPessoa___") / fazer.TRAVA
    trava.write_text(json.dumps({"pid": os.getpid(), "inicio": datetime.now().astimezone().isoformat()}), "utf-8")
    assert "Outro vídeo" in mundo.rodar(2 * HORA).mensagem and mundo.feitos == []
    trava.unlink()
    mundo.rodar(HORA)
    assert mundo.feitos == ["novo"]


def test_o_que_a_pessoa_ja_pediu_e_dela(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.pasta(ident("novo"))
    mundo.rodar(2 * HORA)
    assert mundo.feitos == [] and mundo.video("novo").estado == vigia.SEU


def test_baixando_em_outra_janela_volta_para_a_fila(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.resultado = lambda id: Resultado(fazer.PARADO, fazer.OUTRA_JANELA, None)
    mundo.rodar(2 * HORA)
    assert (mundo.video("novo").estado, mundo.video("novo").tentativas) == (vigia.FILA, 0)


# --- sem motor, sem preparo -----------------------------------------------------------------------------------------


def test_sem_claude_nem_codex_deixa_pronto_para_escolher(mundo, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path / "vazio"))
    monkeypatch.setattr("esteira.motor._fora_do_path", lambda nome: None)
    monkeypatch.setenv("CLAUDECODE", "1")  # nem dentro de uma conversa: ninguém responderia
    assert vigia.escolher_motor().nome == "sessao"
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.resultado = lambda id: Resultado(fazer.ESPERANDO, "1 pergunta espera a resposta do agente", mundo.pasta(id))
    mundo.rodar(2 * HORA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["novo"] and mundo.video("novo").estado == vigia.ESCOLHER
    assert mundo.recados == [("Um episódio precisa de você", "Título novo")]


def test_computador_sem_preparo_nao_gasta_tentativa(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.resultado = lambda id: Resultado(fazer.PARADO, f"{fazer.FALTA_PREPARAR}:\n- ffmpeg", None)
    for _ in range(5):
        estado = mundo.rodar(2 * HORA)
    assert estado.avisados == [vigia.SEM_PREPARO] and mundo.video("novo").estado == vigia.FILA
    mundo.resultado = mundo.pronto
    assert mundo.rodar(HORA).avisados == [] and mundo.video("novo").estado == vigia.PRONTO


# --- o arquivo ------------------------------------------------------------------------------------------------------


def test_arquivo_estragado_recomeca_de_agora_sem_refazer_nada(mundo):
    ligado(mundo).publicar("novo", LIGOU + HORA)
    mundo.rodar(2 * HORA)
    (mundo.base / vigia.ARQUIVO).write_text("{pela metade", "utf-8")
    mundo.rodar(HORA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["novo"] and (mundo.base / "vigia.ilegivel.json").read_text("utf-8") == "{pela metade"


def test_arquivo_preso_por_outro_programa_nao_vira_vazio(mundo, monkeypatch):
    ligado(mundo)
    antes = (mundo.base / vigia.ARQUIVO).read_text("utf-8")
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text",
                        lambda p, *a, **k: (_ for _ in ()).throw(PermissionError(13, "preso")) if p.name == vigia.ARQUIVO
                        else real(p, *a, **k))
    with pytest.raises(PermissionError):
        mundo.rodar(HORA)
    monkeypatch.undo()
    assert (mundo.base / vigia.ARQUIVO).read_text("utf-8") == antes


def test_desligar_esquece_a_fila_e_a_data_mas_nao_o_que_ja_fez(mundo):
    ligado(mundo).publicar("a", LIGOU + HORA)
    mundo.publicar("b", LIGOU + 2 * HORA)
    mundo.rodar(3 * HORA)
    vigia.esquecer(mundo.base)
    estado = vigia.ler(mundo.base)
    assert estado.canais == {} and [v.id for v in estado.videos.values()] == [ident("a")]
    mundo.publicar("c", LIGOU + 5 * DIA)
    mundo.rodar(10 * DIA)
    mundo.rodar(DIA)
    assert mundo.feitos == ["a"]


def test_memoria_nao_cresce_para_sempre(mundo, monkeypatch, ajustes):
    monkeypatch.setattr(vigia, "GUARDAR", 3)
    ajustes(vigia_por_dia=24)
    ligado(mundo)
    for n in range(8):
        mundo.publicar(f"e{n}", LIGOU + DIA)
        mundo.rodar(DIA)
        mundo.abas[CANAL][0].pop(0)
    mundo.rodar(HORA)
    estado = vigia.ler(mundo.base)
    assert len(mundo.feitos) == 8 and len(estado.videos) == 3 and len(estado.dias) <= 7
