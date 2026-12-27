"""`preparar` sem pasta: o que lista, quando pergunta, a ordem do que faz e o que diz quando algo falha.
Nada aqui instala nem baixa de verdade: os programas e a rede são falsos."""

import dataclasses
import json
import sys
from pathlib import Path

import pytest

from esteira import cli, diagnostico, fazer, midia, pesos, preparar, transcrever
from esteira.downloads import Arquivo, ErroDownload
from esteira.musica import Faixa, credito, gravar_catalogo, ler_catalogo
from esteira.vozes import ErroVozes

ONNX = b"\x08" + b"m" * 499


class Maquina:
    """Um computador de mentira, sem nada instalado. `feito` guarda o que rodou, na ordem."""

    def __init__(self, tmp_path, sistema="Windows", programas=("winget",), placa=False):
        self.feito, self.dito, self.modulos = [], [], set()
        self.ffmpeg = self.cuda = self.vozes = self.ruido = False
        self.falha = ""
        musicas = tmp_path / "musicas"
        gravar_catalogo(musicas, [Faixa(n, "leve", 200.0, f"leve/{n}.mp3", credito(n)) for n in ("A", "B")])
        (musicas / "aprovadas.json").write_text(json.dumps({"leve": ["A.mp3", "B.mp3"]}), "utf-8")
        self.rosto = Arquivo("https://zoo/rosto.onnx", tmp_path / "modelos" / "rosto.onnx", "", len(ONNX))
        self.texto_na_imagem = Arquivo("https://zoo/letras.onnx", tmp_path / "modelos" / "letras.onnx", "", len(ONNX))
        self.c = preparar.Computador(
            sistema=sistema, rodar=self.rodar, achar=lambda nome: nome if nome in programas else None,
            ffmpeg_serve=lambda: self.ffmpeg, tem_modulo=lambda nome: nome in self.modulos, tem_placa=lambda: placa,
            tem_cuda=lambda: self.cuda, baixar=self.baixar, livre=lambda pasta: 10**12, musicas=musicas,
            rostos=((self.rosto, "MIT"),), texto=(self.texto_na_imagem, "Apache 2.0"), vozes_faltando=lambda: [] if self.vozes else ["voz.onnx"],
            baixar_vozes=self.baixar_vozes, ruido_falta=lambda: not self.ruido, baixar_ruido=self.baixar_ruido, raiz=False, terminal=True, dizer=self.dito.append)

    def rodar(self, argumentos):
        self.feito.append(" ".join(argumentos))
        if self.falha and self.falha in self.feito[-1]:
            return 1
        linha = self.feito[-1]
        self.ffmpeg |= "ffmpeg" in linha.lower()
        self.modulos |= {"yt_dlp"} if "yt-dlp" in linha else {"sherpa_onnx"} if "sherpa-onnx" in linha else set()
        self.cuda |= "nvidia-cublas" in linha
        return 0

    def baixar_vozes(self, avisar):
        self.feito.append("voz.onnx")
        if self.falha and self.falha in "voz.onnx":
            raise ErroVozes("a internet caiu")
        self.vozes = True

    def baixar_ruido(self):
        self.feito.append("ruido.onnx")
        self.ruido = True

    def baixar(self, arquivo, avisar=lambda veio, total: None):
        self.feito.append(arquivo.destino.name)
        if self.falha and self.falha in arquivo.destino.name:
            raise ErroDownload("a internet caiu")
        arquivo.destino.parent.mkdir(parents=True, exist_ok=True)
        arquivo.destino.write_bytes(ONNX)
        avisar(arquivo.bytes, arquivo.bytes)
        return True

    @property
    def texto(self):
        return "\n".join(self.dito)


@pytest.fixture(autouse=True)
def pesos_falsos(tmp_path, monkeypatch):
    """Os modelos do Whisper com o tamanho do arquivo falso, numa pasta só deste teste."""
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setattr(pesos, "MODELOS", {n: (f"Systran/{n}", "abc", (("model.bin", len(ONNX), ""),))
                                           for n in ("large-v3", "medium", "small")})
    monkeypatch.setattr(pesos, "_no_cache_do_hugging_face", lambda nome: None)


@pytest.fixture(autouse=True)
def sem_incompetech(monkeypatch):
    def biblioteca(pasta, avisar):
        for faixa in ler_catalogo(pasta):
            (pasta / faixa.arquivo).parent.mkdir(exist_ok=True)
            (pasta / faixa.arquivo).write_bytes(b"mp3")
        return []

    monkeypatch.setattr(preparar, "baixar_biblioteca", biblioteca)


def _nomes(tarefas):
    return [t.nome for t in tarefas]


def test_uma_lista_uma_pergunta_e_a_segunda_vez_nao_faz_nada(tmp_path):
    m = Maquina(tmp_path, placa=True)
    perguntas = []
    assert preparar.executar(c=m.c, perguntar=lambda p: perguntas.append(p) or "") == 0
    assert len(perguntas) == 1
    for trecho in ("ffmpeg", "modelos de rosto", "modelo de texto na imagem (opcional)", "yt-dlp", "separação de vozes", "limpeza de barulho (opcional)",
                   "NVIDIA (opcional)", "modelo de transcrição large-v3", "2 músicas de fundo (opcional)", "licença MIT", "CC BY 4.0", "1,3 GB", "Total: cerca de"):
        assert trecho in m.texto, trecho
    assert [f.split()[0] if "winget" in f else f for f in m.feito][:3] == ["winget", "rosto.onnx", "letras.onnx"]
    assert "pip install" in m.feito[3] and "yt-dlp" in m.feito[3] and "sherpa-onnx" in m.feito[4] and m.feito[5:7] == ["voz.onnx", "ruido.onnx"]
    assert "nvidia-cublas" in m.feito[6] and m.feito[7] == "model.bin" and (tmp_path / "hf/clipline/whisper-large-v3/model.bin").is_file()
    m.feito.clear()
    m.dito.clear()
    assert preparar.executar(c=m.c, perguntar=lambda p: pytest.fail("perguntou à toa")) == 0
    assert m.feito == [] and "Nada para baixar" in m.texto


@pytest.mark.parametrize("resposta", ["n", "não", "talvez"])
def test_sem_o_sim_nada_e_baixado(tmp_path, resposta):
    m = Maquina(tmp_path)
    assert preparar.executar(c=m.c, perguntar=lambda p: resposta) == 1
    assert m.feito == [] and "Nada foi baixado" in m.texto and "--essencial" in m.texto


def test_sem_terminal_mostra_a_lista_e_o_comando_mas_nao_baixa(tmp_path):
    m = Maquina(tmp_path)
    m.c.terminal = False
    assert preparar.executar(c=m.c, perguntar=lambda p: pytest.fail("não há quem responda")) == 1
    assert m.feito == [] and "preparar --sim" in m.texto and "modelos de rosto" in m.texto
    assert preparar.executar(sim=True, c=m.c, perguntar=lambda p: pytest.fail("--sim não pergunta")) == 0


def test_essencial_deixa_musica_e_placa_de_fora(tmp_path):
    m = Maquina(tmp_path, placa=True)
    assert _nomes(preparar.planejar(m.c, so_essencial=True)) == [
        "ffmpeg", "modelos de rosto", "yt-dlp", "separação de vozes", "modelo de transcrição medium"]


def test_sem_placa_nada_da_nvidia_e_o_modelo_menor(tmp_path):
    nomes = _nomes(preparar.planejar(Maquina(tmp_path).c))
    assert "bibliotecas da placa NVIDIA" not in nomes and "modelo de transcrição medium" in nomes


def test_placa_que_nao_funciona_depois_de_instalar_cai_no_modelo_da_cpu(tmp_path):
    m = Maquina(tmp_path, placa=True)
    m.c.tem_cuda = lambda: False
    assert preparar.executar(sim=True, c=m.c) == 0
    assert "Baixo o modelo medium" in m.texto and (tmp_path / "hf/clipline/whisper-medium/model.bin").is_file()


def test_uma_falha_nao_para_as_outras_e_diz_o_que_faltou(tmp_path):
    m = Maquina(tmp_path)
    m.falha = "rosto"
    assert preparar.executar(sim=True, c=m.c) == 1
    assert "Ficou faltando: modelos de rosto." in m.texto and "a internet caiu" in m.texto
    assert "model.bin" in m.feito and _nomes(preparar.planejar(m.c)) == ["modelos de rosto"]


def test_so_o_opcional_falhou_o_computador_serve(tmp_path, monkeypatch):
    m = Maquina(tmp_path)
    monkeypatch.setattr(preparar, "baixar_biblioteca", lambda pasta, avisar: ["falha em A.mp3: 404"])
    assert preparar.executar(sim=True, c=m.c) == 0
    assert "1 de 2 músicas não vieram" in m.texto


def test_ctrl_c_ensina_a_continuar(tmp_path):
    m = Maquina(tmp_path)

    def interrompido(arquivo, avisar=None):
        raise KeyboardInterrupt

    m.c.baixar = interrompido
    assert preparar.executar(sim=True, c=m.c) == 130
    assert "O que já veio fica guardado" in m.texto


def test_sem_espaco_nem_pergunta(tmp_path):
    m = Maquina(tmp_path)
    m.c.livre = lambda pasta: 1_000_000
    assert preparar.executar(c=m.c, perguntar=lambda p: pytest.fail("não cabe")) == 1
    assert "Falta espaço" in m.texto and m.feito == []


@pytest.mark.parametrize("sistema, programas, raiz, terminal, esperado", [
    ("Windows", ("winget",), False, True, "winget install --id Gyan.FFmpeg"),
    ("Windows", (), False, True, None),
    ("Darwin", ("brew",), False, True, "brew install ffmpeg-full"),
    ("Darwin", (), False, True, None),
    ("Linux", ("apt-get", "sudo"), False, True, "sudo apt-get install -y ffmpeg"),
    ("Linux", ("apt-get", "sudo"), False, False, None),  # o sudo pede a senha: sem terminal, ninguém digita
    ("Linux", ("apt-get",), True, False, "apt-get install -y ffmpeg"),
    ("Linux", ("dnf", "sudo"), False, True, None),
])
def test_ffmpeg_de_cada_sistema(tmp_path, sistema, programas, raiz, terminal, esperado):
    m = Maquina(tmp_path, sistema, programas)
    m.c.raiz, m.c.terminal = raiz, terminal
    comando = preparar.comando_do_ffmpeg(m.c)
    assert (comando is None) if esperado is None else " ".join(comando).startswith(esperado)


def test_ffmpeg_que_instalou_mas_veio_sem_legenda_e_falha(tmp_path):
    m = Maquina(tmp_path)
    m.c.ffmpeg_serve = lambda: False
    assert preparar.executar(sim=True, c=m.c) == 1
    assert "sem legenda (libass)" in m.texto


def test_ffmpeg_sem_como_instalar_ensina_a_pessoa(tmp_path):
    m = Maquina(tmp_path, "Darwin", ())
    assert preparar.executar(sim=True, c=m.c) == 1
    assert "https://brew.sh" in m.texto


def test_o_comando_para_copiar_aguenta_espaco_na_pasta(monkeypatch):
    monkeypatch.setattr(sys, "executable", r"C:\Meu Canal\.venv\Scripts\python.exe")
    monkeypatch.setattr(preparar.os, "name", "nt")
    monkeypatch.delenv("MSYSTEM", raising=False)
    assert preparar.comando("preparar") == r'& "C:\Meu Canal\.venv\Scripts\python.exe" -m esteira preparar'
    monkeypatch.setenv("MSYSTEM", "MINGW64")
    assert preparar.comando("preparar") == r'"C:\Meu Canal\.venv\Scripts\python.exe" -m esteira preparar'
    monkeypatch.setattr(preparar.os, "name", "posix")
    monkeypatch.setattr(sys, "executable", "/opt/clipline/.venv/bin/python")
    assert preparar.comando("preparar") == "/opt/clipline/.venv/bin/python -m esteira preparar"


def test_uma_frase_diz_o_que_falta_e_o_comando(tmp_path, monkeypatch, capsys):
    """É a última coisa que o instalador escreve: quem chega agora não pode ter de juntar as peças."""
    m = Maquina(tmp_path)
    frase = preparar.o_que_falta(m.c)
    assert "\n" not in frase and frase.startswith("Ainda falta baixar: ffmpeg")
    assert "modelos de rosto" in frase and "2 músicas de fundo (opcional). Para baixar, rode: " in frase
    assert frase.endswith("-m esteira preparar")
    monkeypatch.setattr(preparar, "Computador", lambda: m.c)
    assert cli.principal(["preparar", "--faltas"]) == 1 and capsys.readouterr().out.strip() == frase
    assert m.feito == []
    assert preparar.executar(sim=True, c=m.c) == 0
    assert preparar.o_que_falta(m.c) is None and cli.principal(["preparar", "--faltas"]) == 0


def test_cli_sem_pasta_prepara_o_computador_mesmo_com_o_toml_quebrado(monkeypatch):
    chamadas = []
    monkeypatch.setattr(preparar, "executar", lambda sim, essencial: chamadas.append((sim, essencial)) or 0)
    monkeypatch.setattr("esteira.caminhos.ERRO_CONFIG", "clipline.toml ilegível")
    assert cli.principal(["preparar", "--sim"]) == 0 and chamadas == [(True, False)]
    assert cli.principal(["preparar", "episodio"]) == 1  # com pasta, continua sendo a etapa dos cortes


# --- os extras, os endereços e as músicas ------------------------------------------------------------------------


def test_nvidia_saiu_do_pacote_base_e_virou_extra():
    import tomllib

    projeto = tomllib.loads((preparar.AUTOMACAO / "pyproject.toml").read_text("utf-8"))["project"]
    assert not any("nvidia" in d for d in projeto["dependencies"])
    assert [r.split(";")[0].strip() for r in preparar.requisitos("gpu")] == ["nvidia-cublas-cu12", "nvidia-cudnn-cu12"]
    assert preparar.requisitos("entrada")[0].startswith("yt-dlp")


def test_modelos_de_rosto_tem_endereco_fixo_e_sha256():
    for arquivo, licenca in (*preparar.ROSTOS, preparar.TEXTO):
        assert "/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/" in arquivo.url
        assert len(arquivo.sha256) == 64 and arquivo.bytes > 200_000 and licenca


def test_biblioteca_de_musicas_nao_suja_o_catalogo_do_git(tmp_path, monkeypatch):
    monkeypatch.undo()
    m = Maquina(tmp_path)
    monkeypatch.setattr("esteira.musica.executar_ffmpeg", lambda args: Path(args[-1]).write_bytes(b"mp3"))
    monkeypatch.setattr("esteira.musica.duracao_audio", lambda arquivo: 123.4)  # outro ffmpeg mede outra duração
    catalogo = m.c.musicas / "catalogo.json"
    antes, vistos = catalogo.read_bytes(), []
    pecas = [{"filename": f"{n}.mp3", "title": n} for n in ("A", "B")]
    erros = preparar.baixar_biblioteca(m.c.musicas, lambda *v: vistos.append(v), lambda: pecas,
                                       lambda url, destino: destino.write_bytes(b"bruto"))
    assert erros == [] and vistos == [(1, 2), (2, 2)] and catalogo.read_bytes() == antes
    assert preparar.musicas_que_faltam(m.c.musicas) == (0, 2)


def test_musicas_vem_varias_de_uma_vez_e_uma_que_falha_nao_para_as_outras(tmp_path, monkeypatch):
    import threading

    monkeypatch.undo()
    pasta = tmp_path / "musicas"
    nomes = [f"M{n}" for n in range(6)]
    gravar_catalogo(pasta, [Faixa(n, "leve", 200.0, f"leve/{n}.mp3", credito(n)) for n in nomes])
    (pasta / "aprovadas.json").write_text(json.dumps({"leve": [f"{n}.mp3" for n in nomes]}), "utf-8")
    monkeypatch.setattr("esteira.musica.executar_ffmpeg",
                        lambda args: Path(args[-1]).write_bytes(Path(args[args.index("-i") + 1]).read_bytes()))
    monkeypatch.setattr("esteira.musica.duracao_audio", lambda arquivo: 200.0)
    juntas = threading.Barrier(preparar.MUSICAS_JUNTAS, timeout=10)  # só abre com todas as conexões ao mesmo tempo

    def baixar(url, destino):
        if int(url[-5]) < preparar.MUSICAS_JUNTAS:
            juntas.wait()
        if url.endswith("M2.mp3"):
            raise OSError("caiu")
        destino.write_text(url, "utf-8")

    erros = preparar.baixar_biblioteca(pasta, lambda *v: None, lambda: [{"filename": f"{n}.mp3", "title": n} for n in nomes], baixar)
    assert erros == ["falha em M2.mp3: caiu"]
    for n in set(nomes) - {"M2"}:
        assert (pasta / "leve" / f"{n}.mp3").read_text("utf-8").endswith(f"/{n}.mp3")  # cada nome com o seu conteúdo
    assert preparar.musicas_que_faltam(pasta) == (1, 6)


# --- os pesos do Whisper ------------------------------------------------------------------------------------------


def test_transcrever_mostra_o_progresso_do_modelo(tmp_path, monkeypatch, capsys):
    import types

    criados = []
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(
        WhisperModel=lambda nome, **opcoes: criados.append(nome),
        BatchedInferencePipeline=lambda modelo: types.SimpleNamespace(model=modelo)))
    monkeypatch.setattr(transcrever, "_registrar_dlls_nvidia", lambda: None)

    def baixar(arquivo, avisar):
        arquivo.destino.parent.mkdir(parents=True)
        arquivo.destino.write_bytes(ONNX)
        for veio in range(0, arquivo.bytes + 1, 5):
            avisar(veio, arquivo.bytes)

    garantir = pesos.garantir
    monkeypatch.setattr(pesos, "garantir", lambda nome, avisar: garantir(nome, avisar, baixar))
    transcrever.criar_whisper(("medium", "cpu", "int8"))
    linhas = capsys.readouterr().err.splitlines()
    assert Path(criados[0]) == tmp_path / "hf" / "clipline" / "whisper-medium"
    assert len(linhas) == 21 and linhas[-1].endswith(": 100%")
    assert all(linha.startswith(fazer.PASSOS["transcricao"]) for linha in linhas)  # é o que faz o painel mostrar
    transcrever.criar_whisper(("medium", "cpu", "int8"))
    assert criados[1] == criados[0] and capsys.readouterr().err == ""


def test_quem_ja_tem_o_modelo_no_cache_do_hugging_face_nao_baixa_de_novo(tmp_path, monkeypatch):
    monkeypatch.setattr(pesos, "_no_cache_do_hugging_face", lambda nome: tmp_path / "snapshot")
    assert pesos.faltam("large-v3") == 0
    assert pesos.garantir("large-v3", baixar=lambda *a: pytest.fail("baixou")) == str(tmp_path / "snapshot")
    assert pesos.garantir("tiny") == "tiny"


# --- doctor e a conferência antes do fazer -------------------------------------------------------------------------


FILTROS = " T.. overlay           VV->V      Overlay\n .. ass               V->V       Render ASS subtitles\n"


def _ffmpeg_falso(monkeypatch, filtros=FILTROS, encoders="libx264 h264_nvenc"):
    def perguntar(*argumentos, nome="ffmpeg"):
        return {"-version": f"{nome} version 9", "-filters": filtros, "-encoders": encoders}[argumentos[-1]]

    monkeypatch.setattr(diagnostico, "_perguntar_ao_ffmpeg", perguntar)
    return {i.nome: i for i in diagnostico._ffmpeg()}


def test_doctor_confere_o_filtro_de_legenda(monkeypatch):
    assert _ffmpeg_falso(monkeypatch)["ffmpeg com legenda"].estado == "ok" and diagnostico.ffmpeg_serve()
    itens = _ffmpeg_falso(monkeypatch, filtros=" .. bass  A->A  Boost\n .. subtitles_ass V->V  outro\n")
    assert itens["ffmpeg com legenda"].estado == "falta" and "libass" in itens["ffmpeg com legenda"].detalhe
    assert not diagnostico.ffmpeg_serve()
    assert _ffmpeg_falso(monkeypatch, encoders="mpeg4")["ffmpeg com H.264"].estado == "falta"


def test_doctor_ensina_a_ligar_a_placa(monkeypatch):
    monkeypatch.setattr(diagnostico, "_tem_modulo", lambda nome: nome == "faster_whisper")
    com = {i.nome: i for i in diagnostico._gpu(lambda: False, lambda: True)}["GPU da transcrição"]
    sem = {i.nome: i for i in diagnostico._gpu(lambda: False, lambda: False)}["GPU da transcrição"]
    assert com.estado == sem.estado == "aviso"
    assert '".[gpu]"' in com.detalhe and "[gpu]" not in sem.detalhe


@pytest.mark.parametrize("conteudo, inteiro", [
    (ONNX, True), (ONNX[:100], False), (b"<!doctype html>" + b"x" * 900, False),
    (b"version https://git-lfs.github.com/spec/v1\n", False), (None, False),
])
def test_modelo_pela_metade_ou_pagina_salva_nao_passa(tmp_path, conteudo, inteiro):
    arquivo = tmp_path / "rosto.onnx"
    if conteudo is not None:
        arquivo.write_bytes(conteudo)
    assert diagnostico.modelo_inteiro(arquivo, len(ONNX)) is inteiro


def test_doctor_lembra_do_glossario_vazio(tmp_path):
    arquivo = tmp_path / "glossario.md"
    assert diagnostico._glossario(arquivo).estado == "falta"
    arquivo.write_bytes((preparar.AUTOMACAO / "Contexto.exemplo" / "glossario.md").read_bytes())
    assert diagnostico._glossario(arquivo).estado == "aviso" and "ainda sem nomes" in diagnostico._glossario(arquivo).detalhe
    arquivo.write_text("## Apresentadores\nAna Prado\n", "utf-8")
    assert diagnostico._glossario(arquivo).estado == "ok"


def test_doctor_so_faltas(monkeypatch, capsys):
    itens = [diagnostico.Item("ffmpeg", "ok"), diagnostico.Item("logo", "aviso", "sem logo")]
    monkeypatch.setattr(diagnostico, "doctor", lambda: itens)
    assert cli.principal(["doctor", "--so-faltas"]) == 0
    assert capsys.readouterr().out == "Nada falta para fazer cortes.\n"
    itens.append(diagnostico.Item("modelos/a.onnx", "falta", f"não está: {diagnostico.COM_O_PREPARAR}"))
    assert cli.principal(["doctor", "--so-faltas"]) == 1
    saida = capsys.readouterr().out
    assert "FALTA  modelos/a.onnx" in saida and "logo" not in saida and "-m esteira preparar" in saida


def test_fazer_num_terminal_oferece_baixar_e_segue(monkeypatch):
    falta = diagnostico.Item("modelos/a.onnx", "falta", f"não está: {diagnostico.COM_O_PREPARAR}")
    estados = [[falta], []]
    monkeypatch.setattr(diagnostico, "doctor", lambda: estados.pop(0))
    monkeypatch.setattr(preparar, "oferecer", lambda: True)
    assert fazer._faltas() == [] and estados == []


def test_fazer_sem_terminal_so_diz_o_que_falta(monkeypatch):
    falta = diagnostico.Item("ffmpeg com legenda", "falta", f"sem libass: {diagnostico.COM_O_PREPARAR}")
    monkeypatch.setattr(diagnostico, "doctor", lambda: [falta, diagnostico.Item("músicas", "aviso", "nenhuma")])
    monkeypatch.setattr(preparar, "num_terminal", lambda: False)
    monkeypatch.setattr(preparar, "executar", lambda **k: pytest.fail("baixou sem perguntar"))
    assert fazer._faltas() == [f"{falta.nome}: {falta.detalhe}"]


GB = 10**9


@pytest.mark.parametrize("livre, link, transcrever_ainda, trecho", [
    (10 * GB, True, True, None), (4 * GB, True, False, "pede cerca de 5 GB"), (4 * GB, False, False, None),
    (1 * GB, False, False, "há 1 GB livres"),
])
def test_disco_apertado_para_no_comeco(tmp_path, livre, link, transcrever_ainda, trecho):
    motivo = preparar.falta_espaco_para(tmp_path, link, transcrever_ainda, lambda pasta: livre)
    assert (motivo is None) if trecho is None else trecho in motivo


def test_disco_conta_o_modelo_que_ainda_vem(tmp_path, monkeypatch):
    monkeypatch.setattr(preparar, "_cuda", lambda: False)
    monkeypatch.setattr(pesos, "faltam", lambda nome: 3 * GB)
    assert "pede cerca de 5 GB" in preparar.falta_espaco_para(tmp_path, False, True, lambda pasta: 4 * GB)
    assert preparar.falta_espaco_para(tmp_path, False, False, lambda pasta: 4 * GB) is None
    assert "modelo de transcrição" in preparar.falta_espaco_para(tmp_path, False, True, lambda pasta: 2 * GB)


# --- onde o ffmpeg fica depois de instalado -------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="winget")
def test_ffmpeg_do_winget_e_achado_sem_abrir_outra_janela(tmp_path, monkeypatch):
    programa = tmp_path / "Microsoft/WinGet/Packages/Gyan.FFmpeg_x/ffmpeg-9.1-full_build/bin/ffmpeg.exe"
    programa.parent.mkdir(parents=True)
    programa.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(midia, "BIN", tmp_path / "bin")
    monkeypatch.setattr(midia.shutil, "which", lambda nome: None)
    assert Path(midia.binario("ffmpeg")) == programa
    monkeypatch.setattr(midia.shutil, "which", lambda nome: "do-path")
    assert midia.binario("ffmpeg") == "do-path"  # quem já tem um no PATH continua com o dele


def test_no_mac_o_ffmpeg_full_vem_antes_do_path(monkeypatch, tmp_path):
    monkeypatch.setattr(midia, "BIN", tmp_path)
    monkeypatch.setattr(midia.sys, "platform", "darwin")
    monkeypatch.setattr(midia.shutil, "which", lambda nome: "/opt/homebrew/bin/ffmpeg")
    monkeypatch.setattr(midia, "_fora_do_path", lambda nome: "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg")
    assert midia.binario("ffmpeg").endswith("ffmpeg-full/bin/ffmpeg")
    monkeypatch.setattr(midia, "_fora_do_path", lambda nome: None)
    assert midia.binario("ffmpeg") == "/opt/homebrew/bin/ffmpeg"


def test_separar_quem_fala_vem_junto_e_a_falha_nao_impede_o_resto(tmp_path, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    m = Maquina(tmp_path)
    m.falha = "voz.onnx"
    preparar.executar(sim=True, c=m.c)
    assert "Ficou faltando: separação de vozes." in m.texto and "model.bin" in m.feito
    m.falha = ""
    m.feito.clear()
    assert preparar.executar(sim=True, c=m.c) == 0 and m.feito[0] == "voz.onnx"  # o pacote já tinha vindo
    assert _nomes(preparar.planejar(m.c)) == []


def test_quem_ja_usa_o_pyannote_nao_baixa_outro(tmp_path, monkeypatch):
    m = Maquina(tmp_path)
    m.modulos.add("pyannote.audio")
    monkeypatch.setenv("HF_TOKEN", "x")
    assert "separação de vozes" not in _nomes(preparar.planejar(m.c))
