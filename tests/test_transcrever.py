import json
import sys
import weakref
from types import SimpleNamespace as N

import pytest

from esteira.modelos import Palavra
from esteira.transcrever import carregar_glossario, ler_palavras, transcrever

SEG = N(words=[N(word=" Olá", start=1.0, end=1.4), N(word=" Brasil.", start=1.4, end=2.0)])


class Modelo:
    def __init__(self, segmentos):
        self.segmentos = segmentos

    def transcribe(self, video, **opcoes):
        self.opcoes = opcoes

        def gerar():
            for s in self.segmentos:
                if isinstance(s, Exception):
                    raise s
                yield s

        return gerar(), None


def fabrica(*modelos):
    fila = list(modelos)
    return lambda modo: fila.pop(0)


def test_grava_palavras_e_texto(tmp_path):
    palavras = transcrever(tmp_path / "v.mp4", tmp_path, ["Gripen"], fabrica(Modelo([SEG])))
    assert palavras == [Palavra("Olá", 1.0, 1.4), Palavra("Brasil.", 1.4, 2.0)]
    assert ler_palavras(tmp_path) == palavras
    assert "[00:00:01] Olá Brasil." in (tmp_path / "transcricao" / "texto.md").read_text("utf-8")


def _fala(texto, inicio=0.0, passo=0.3):
    """Palavras em sequência; as marcadas com * saem todas no mesmo instante, como as que o Whisper inventa."""
    palavras, agora = [], inicio
    for p in texto.split():
        dura = 0.0 if p.startswith("*") else passo
        palavras.append(N(word=f" {p.lstrip('*')}", start=round(agora, 2), end=round(agora + dura, 2)))
        agora += dura
    return N(words=palavras)


class PorNomes(Modelo):
    """Responde uma coisa sem os nomes e outra com eles, como o Whisper de verdade."""

    def __init__(self, sem, com):
        super().__init__([sem])
        self.com, self.pedidos = com, []

    def transcribe(self, video, **opcoes):
        self.pedidos.append(opcoes.get("hotwords"))
        if "hotwords" not in opcoes:
            return super().transcribe(video, **opcoes)
        if isinstance(self.com, Exception):
            raise self.com
        return iter([self.com]), None


def _textos(palavras):
    return " ".join(p.texto for p in palavras)


def test_a_escuta_principal_vai_em_lotes_e_sem_a_lista_de_nomes(tmp_path):
    modelo = PorNomes(SEG, SEG)
    transcrever(tmp_path / "v.mp4", tmp_path, ["Gripen", "Embraer"], fabrica(modelo))
    assert modelo.pedidos == [None, "Gripen, Embraer"]
    assert modelo.opcoes == {"language": "pt", "word_timestamps": True, "vad_filter": True, "batch_size": 8}


def test_os_nomes_acertam_a_grafia_e_nao_apagam_nem_acrescentam_fala(tmp_path):
    sem = _fala("Anne Romer chefia a seleção e lê dezoito mil currículos com Caila Baron.")
    com = _fala("Anne Roemer chefia a seleção com Kayla Barron, Reid Wiseman.")
    com.words[0:1] = [N(word=" Anne", start=0.0, end=0.3)]
    com.words[6:] = [N(word=" Kayla", start=3.3, end=3.6), N(word=" Barron.", start=3.6, end=3.9)]
    nomes = ["Anne Roemer", "Kayla Barron", "Reid Wiseman"]
    palavras = transcrever(tmp_path / "v.mp4", tmp_path, nomes, fabrica(PorNomes(sem, com)))
    assert _textos(palavras) == "Anne Roemer chefia a seleção e lê dezoito mil currículos com Kayla Barron."
    assert [p.inicio for p in palavras] == [p.start for p in sem.words]  # os tempos são os da primeira escuta


def test_nome_do_glossario_nao_entra_no_lugar_de_outra_palavra(tmp_path):
    sem, com = _fala("a gente viu a massa crescer"), _fala("a gente viu a Dilma crescer")
    assert _textos(transcrever(tmp_path / "v.mp4", tmp_path, ["Dilma Rousseff"], fabrica(PorNomes(sem, com)))) == "a gente viu a massa crescer"


def test_se_a_escuta_dos_nomes_falha_vale_a_primeira(tmp_path):
    palavras = transcrever(tmp_path / "v.mp4", tmp_path, ["Gripen"], fabrica(PorNomes(SEG, RuntimeError("out of memory"))))
    assert _textos(palavras) == "Olá Brasil."


def test_na_cpu_nao_escuta_duas_vezes(tmp_path):
    from esteira.transcrever import MODOS_CPU

    modelo = PorNomes(SEG, SEG)
    transcrever(tmp_path / "v.mp4", tmp_path, ["Gripen"], fabrica(modelo), modos=MODOS_CPU)
    assert modelo.pedidos == [None]


def test_tira_as_palavras_que_ninguem_falou(tmp_path):
    # Do episódio real: "I *would *go *to *the *party and all of that", com cinco palavras no mesmo instante.
    seg = _fala("coordinate the official program. I *would *go *to *the *party and all of that")
    assert _textos(transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(Modelo([seg])))) == (
        "coordinate the official program. I and all of that")


def test_palavra_curta_de_verdade_fica(tmp_path):
    seg = _fala("ele *é *a favor da lei")  # duas seguidas acontecem na fala rápida
    assert _textos(transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(Modelo([seg])))) == "ele é a favor da lei"


def test_progresso_vai_ate_o_fim(tmp_path):
    class ComDuracao(Modelo):
        def transcribe(self, video, **opcoes):
            return super().transcribe(video, **opcoes)[0], N(duration=4.0)

    visto = []
    transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(ComDuracao([SEG, _fala("fim", 3.7)])), progresso=visto.append)
    assert visto == [0.5, 1.0]


def test_sem_memoria_tenta_menos_pedacos_antes_de_trocar_de_modelo(tmp_path):
    class Apertado(Modelo):
        lotes = []

        def transcribe(self, video, **opcoes):
            self.lotes.append(opcoes["batch_size"])
            if opcoes["batch_size"] > 2:
                raise RuntimeError("CUDA failed: out of memory")
            return super().transcribe(video, **opcoes)

    assert transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(Apertado([SEG])))
    assert Apertado.lotes == [8, 2]


def test_oom_na_iteracao_repete_mais_leve_desde_o_inicio(tmp_path):
    outro = N(words=[N(word=" Certo.", start=0.0, end=0.5)])
    falha = Modelo([SEG, RuntimeError("CUDA failed: out of memory")])
    palavras = transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(falha, Modelo([outro])))
    assert [p.texto for p in palavras] == ["Certo."]


def test_libera_modelo_antes_de_carregar_o_proximo(tmp_path):
    vivo = []

    def criar(modo):
        if not vivo:
            modelo = Modelo([RuntimeError("out of memory")])
            vivo.append(weakref.ref(modelo))
            return modelo
        assert vivo[0]() is None
        return Modelo([SEG])

    assert transcrever(tmp_path / "v.mp4", tmp_path, [], criar)


def test_erro_de_alocacao_cublas_tenta_modo_leve(tmp_path):
    falha = Modelo([RuntimeError("cuDNN failed: CUDNN_STATUS_ALLOC_FAILED")])
    assert transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(falha, Modelo([SEG])))


def test_falha_total_nao_deixa_saida(tmp_path):
    oom = lambda: Modelo([RuntimeError("out of memory")])
    with pytest.raises(RuntimeError):
        transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(oom(), oom(), oom()))
    assert not (tmp_path / "transcricao" / "palavras.json").exists()


def test_outro_erro_nao_tenta_modo_leve(tmp_path):
    with pytest.raises(ValueError):
        transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(Modelo([ValueError("x")])))


def test_nao_sobrescreve_sem_forcar(tmp_path):
    transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(Modelo([SEG])))
    with pytest.raises(FileExistsError):
        transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(Modelo([SEG])))


def test_palavras_json_guarda_tempos(tmp_path):
    transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(Modelo([SEG])))
    dados = json.loads((tmp_path / "transcricao" / "palavras.json").read_text("utf-8"))
    assert dados[0] == {"texto": "Olá", "inicio": 1.0, "fim": 1.4}


def test_glossario_extrai_nomes(tmp_path):
    g = tmp_path / "g.md"
    g.write_text(
        "# Glossário\n\nGrafias corretas de nomes.\n\n## Convidados\nPio Pacelli, Juliano Viegas\n\n"
        "Os apresentadores também foram convidados do Outro Quadro.\n\n## Defesa\nGripen, Embraer,\nA-29\n",
        "utf-8",
    )
    assert carregar_glossario(g) == ["Pio Pacelli", "Juliano Viegas", "Gripen", "Embraer", "A-29"]


def test_nomes_do_glossario_de_exemplo_nao_sao_de_ninguem():
    from pathlib import Path

    raiz = Path(__file__).parent.parent
    for pasta in ("Contexto.exemplo", "Contexto.exemplo.en"):
        assert carregar_glossario(raiz / pasta / "glossario.md") == []


def _sem_chamar():
    raise AssertionError("não devia perguntar pela GPU")


@pytest.mark.parametrize("dispositivo,tem_gpu,primeiro", [
    ("auto", True, ("large-v3", "cuda", "float16")),
    ("auto", False, ("medium", "cpu", "int8")),
    ("cpu", True, ("medium", "cpu", "int8")),
    ("cuda", False, ("large-v3", "cuda", "float16")),  # como sempre: o erro, se houver, vem do CTranslate2
])
def test_escolher_modos(dispositivo, tem_gpu, primeiro):
    from esteira.transcrever import escolher_modos

    assert escolher_modos(dispositivo, lambda: tem_gpu, lambda: None)[0] == primeiro


def test_cpu_e_cuda_explicitos_nao_consultam_a_gpu():
    from esteira.transcrever import MODOS, MODOS_CPU, escolher_modos

    assert escolher_modos("cpu", _sem_chamar) == MODOS_CPU
    assert escolher_modos("cuda", _sem_chamar) == MODOS


def test_dispositivo_desconhecido():
    from esteira.transcrever import escolher_modos

    with pytest.raises(ValueError, match="auto, cuda, cpu"):
        escolher_modos("tpu", lambda: True)


def test_aviso_so_na_cpu():
    from esteira.transcrever import MODOS, MODOS_CPU, aviso_de_dispositivo

    assert aviso_de_dispositivo(MODOS) is None
    assert "CPU" in aviso_de_dispositivo(MODOS_CPU) and "medium" in aviso_de_dispositivo(MODOS_CPU)


def test_na_cpu_carrega_int8_e_recua_para_o_small_sem_memoria(tmp_path):
    from esteira.transcrever import MODOS_CPU

    pedidos = []

    def criar(modo):
        pedidos.append(modo)
        return Modelo([MemoryError()]) if len(pedidos) == 1 else Modelo([SEG])

    assert transcrever(tmp_path / "v.mp4", tmp_path, [], criar, modos=MODOS_CPU)
    assert pedidos == [("medium", "cpu", "int8"), ("small", "cpu", "int8")]


def test_bad_alloc_da_cpu_conta_como_falta_de_memoria(tmp_path):
    from esteira.transcrever import MODOS_CPU

    falha = Modelo([RuntimeError("std::bad_alloc")])
    assert transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(falha, Modelo([SEG])), modos=MODOS_CPU)


def test_sem_modos_usa_os_de_cuda_como_sempre(tmp_path):
    from esteira.transcrever import MODOS

    pedidos = []

    def criar(modo):
        pedidos.append(modo)
        return Modelo([SEG])

    transcrever(tmp_path / "v.mp4", tmp_path, [], criar)
    assert pedidos == [MODOS[0]]


def test_idioma_vai_para_o_whisper(tmp_path):
    modelo = Modelo([SEG])
    transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(modelo), idioma="es")
    assert modelo.opcoes["language"] == "es"


def test_cli_transcrever_escolhe_dispositivo_e_idioma(tmp_path, monkeypatch, capsys):
    from esteira import cli, config

    chamada = {}
    (tmp_path / "episodio.json").write_text('{"video": "v.mp4"}', "utf-8")
    monkeypatch.setattr(cli, "criar_episodio", lambda video, quadro, numero, convidado: tmp_path)
    monkeypatch.setattr(cli, "carregar_glossario", lambda caminho: [])
    monkeypatch.setattr(config, "atual", lambda: config.Config(transcricao_idioma="en"))

    def falso(video, pasta, nomes, forcar=False, modos=None, idioma="pt", progresso=None):
        chamada.update(modos=modos, idioma=idioma)
        return []

    monkeypatch.setattr(cli, "transcrever", falso)
    argv = ["transcrever", str(tmp_path / "v.mp4"), "--quadro", "Q", "--numero", "1", "--convidado", "C"]
    assert cli.principal(argv + ["--dispositivo", "cpu"]) == 0
    assert chamada["modos"][0] == ("medium", "cpu", "int8") and chamada["idioma"] == "en"
    assert "CPU" in capsys.readouterr().out


def test_auto_com_gpu_guarda_a_cpu_de_reserva():
    from esteira.transcrever import MODOS, MODOS_CPU, escolher_modos

    assert escolher_modos("auto", lambda: True, lambda: None) == MODOS + MODOS_CPU


def test_sem_cublas_o_auto_pula_para_a_cpu(tmp_path, capsys):
    from esteira.transcrever import MODOS, MODOS_CPU

    usados = []
    modelos = [Modelo([RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")]), Modelo([SEG])]

    def criar(modo):
        usados.append(modo)
        return modelos.pop(0)

    assert transcrever(tmp_path / "v.mp4", tmp_path, [], criar, modos=MODOS + MODOS_CPU)
    assert usados == [MODOS[0], MODOS_CPU[0]]  # não tenta os outros modos de CUDA
    assert "CPU" in capsys.readouterr().err


def test_sem_cublas_e_cuda_explicito_o_erro_continua(tmp_path):
    from esteira.transcrever import MODOS

    falha = Modelo([RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")])
    with pytest.raises(RuntimeError, match="cublas"):
        transcrever(tmp_path / "v.mp4", tmp_path, [], fabrica(falha), modos=MODOS)


def test_gpu_visivel_sem_cublas_nao_conta_como_cuda(monkeypatch):
    from esteira import transcrever as modulo

    monkeypatch.setattr(modulo, "_cublas_carrega", lambda: False)
    monkeypatch.setitem(sys.modules, "ctranslate2", N(get_cuda_device_count=lambda: 1))
    assert modulo.cuda_disponivel() is False
