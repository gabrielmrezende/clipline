"""A tela dividida e a sincronia pelo som: cada um no seu lugar, no mesmo instante, com quem fala na frente."""

import json
import wave
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest

from esteira import caminhos
from esteira.estudio import analise, conferir_linha, projeto as projetos, proposta, registro, renderizar, sincronia
from esteira.estudio.montagens import dividida, pecas
from esteira.midia import executar_ffmpeg

TAXA = 16000


def _conversa(segundos: float, semente: int) -> np.ndarray:
    """Som que parece fala para a sincronia: sílabas de tons, forças e tamanhos sorteados, com pausas."""
    sorteio, partes, total = np.random.default_rng(semente), [], 0
    while total < segundos * TAXA:
        n = int(sorteio.uniform(0.06, 0.24) * TAXA)
        t = np.arange(n) / TAXA
        silaba = sum(np.sin(2 * np.pi * sorteio.uniform(150, 3200) * t) for _ in range(3)) * np.hanning(n) * sorteio.uniform(0.05, 0.25)
        partes += [silaba, np.zeros(int(sorteio.uniform(0.01, 0.25) * TAXA))]
        total += n + len(partes[-1])
    return np.concatenate(partes)[:int(segundos * TAXA)]


def _wav(arquivo: Path, som: np.ndarray) -> Path:
    with wave.open(str(arquivo), "wb") as w:
        w.setparams((1, 2, TAXA, 0, "NONE", ""))
        w.writeframes((np.clip(som, -1, 1) * 32000).astype(np.int16).tobytes())
    return arquivo


# --- a sincronia --------------------------------------------------------------------------------------------------------


def test_acha_o_mesmo_momento_com_outro_microfone_e_diz_quando_nao_sabe(tmp_path):
    conversa, ruido = _conversa(40, 1), np.random.default_rng(5).normal(0, 0.01, 40 * TAXA)
    a = _wav(tmp_path / "a.wav", conversa)
    longe = np.convolve(conversa, np.r_[1, np.zeros(500), 0.5, np.zeros(700), 0.3])[:len(conversa)] * 0.3 + ruido  # eco e chiado
    b = _wav(tmp_path / "b.wav", longe[int(6.35 * TAXA):])
    achado = sincronia.achar(a, b)
    assert achado.vale and achado.deslocamento == pytest.approx(-6.35, abs=0.02)
    assert sincronia.achar(b, a).deslocamento == pytest.approx(6.35, abs=0.02)
    assert not sincronia.achar(a, _wav(tmp_path / "c.wav", _conversa(40, 2))).vale  # outra conversa
    assert not sincronia.achar(a, _wav(tmp_path / "d.wav", np.zeros(20 * TAXA))).vale  # mudo
    assert not sincronia.achar(a, _wav(tmp_path / "e.wav", conversa[:2 * TAXA])).vale  # curto demais para ter certeza


def test_o_mesmo_som_nos_dois_e_reconhecido_para_nao_tocar_duas_vezes(tmp_path):
    conversa = _conversa(30, 3)
    a, b = _wav(tmp_path / "a.wav", conversa), _wav(tmp_path / "b.wav", conversa[3 * TAXA:] * 0.5)
    assert sincronia.achar(a, b).mesmo_som


def test_a_voz_que_vaza_no_microfone_do_outro_continua_sendo_de_quem_falou(videos):
    achado = sincronia.achar(videos["fala"], videos["outra"])
    assert achado.vale and not achado.mesmo_som and achado.deslocamento == pytest.approx(-2, abs=0.03)
    assert achado.vantagem(0.6, 2.4) > 8 and achado.vantagem(3.5, 4.1) < -8


# --- a montagem ---------------------------------------------------------------------------------------------------------


def _video(arquivo: Path, segundos: float, tamanho="640x360", som: np.ndarray | None = None) -> Path:
    entradas, saida = [], []
    if som is not None:
        entradas, saida = ["-i", str(_wav(arquivo.with_suffix(".wav"), som))], ["-c:a", "aac", "-shortest"]
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", f"testsrc2=s={tamanho}:r=30:d={segundos}", *entradas,
                     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", *saida, str(arquivo)])
    return arquivo


@pytest.fixture(scope="module")
def videos(tmp_path_factory) -> dict[str, Path]:
    """Uma chamada: cada microfone ouve o dono e, baixinho, o outro. O segundo começou a gravar 2 s depois."""
    pasta, sorteio = tmp_path_factory.mktemp("v"), np.random.default_rng(1)

    def voz(semente: int, vezes: list[tuple[float, float]]) -> np.ndarray:
        fala = np.zeros(22 * TAXA)
        for a, b in vezes:
            som = _conversa(b - a, semente + int(a * 10))
            fala[int(a * TAXA):int(a * TAXA) + len(som)] = som
        return fala

    um, dois = voz(100, [(0.4, 2.7), (5.9, 8.2), (12.9, 14.8)]), voz(500, [(3.3, 4.2), (9.3, 10.2)])
    chiado = sorteio.normal(0, 0.001, (2, 22 * TAXA))
    return {
        "fala": _video(pasta / "fala.mp4", 20, som=(um + 0.15 * dois + chiado[0])[:20 * TAXA]),
        "outra": _video(pasta / "outra.mp4", 20, "360x640", som=(dois + 0.15 * um + chiado[1])[2 * TAXA:]),
        "jogo": _video(pasta / "jogo.mp4", 6),
    }


def _ditas(frases: list[tuple[float, str]]) -> list[dict]:
    return [{"texto": p, "inicio": round(t + k * 0.35, 2), "fim": round(t + k * 0.35 + 0.3, 2)} for t, f in frases for k, p in enumerate(f.split())]


FALA = _ditas([(0.5, "Você já viu esse jogo antes?"), (6.0, "Eu passei a semana inteira tentando."), (13.0, "E no fim deu certo.")])
RESPOSTA = _ditas([(1.4, "Nunca vi."), (7.4, "Mentira sua.")])  # no tempo do outro arquivo, que começou 2 s depois
SILENCIOS = [[2.7, 6.0], [8.2, 13.0], [14.9, 20.0]]


def _rostos(x: float, y: float, altura: float = 0.3) -> list[dict]:
    return [{"tempo": t / 4, "x": x, "y": y, "largura": altura * 0.45, "altura": altura} for t in range(80)]


@pytest.fixture
def montar(videos, tmp_path, monkeypatch):
    """montar("jogo" ou "outra", ajustes...) -> (contexto, linha)."""
    monkeypatch.setattr(caminhos, "MUSICAS", tmp_path / "musicas")
    medidas = {
        "fala": {"fala": {"idioma": "pt", "palavras": FALA}, "silencios": {"silencios": SILENCIOS}, "rostos": {"rostos": _rostos(0.6, 0.4)}, "volume": {"lufs": -22.0}},
        "outra": {"fala": {"idioma": "pt", "palavras": RESPOSTA}, "silencios": {"silencios": [[0, 1.4], [2.1, 7.4], [8.1, 20.0]]},
                  "rostos": {"rostos": _rostos(0.5, 0.3, 0.12)}, "volume": {"lufs": -28.0}},
        "jogo": {},
    }
    monkeypatch.setattr(proposta, "analisar", lambda pasta, arquivo, *a, **k: analise.como_analise(medidas[Path(arquivo).stem]))

    prontos = {}

    def feito(outro="jogo", plano=None, preset="reacao", formato="9:16", troca=False, **ajustes):
        if (outro, troca) not in prontos:
            p = projetos.criar("tela-dividida", "t", onde=tmp_path / "estudio")
            for papel, nome in zip(("principal", "segundo"), ("fala", outro) if not troca else (outro, "fala")):
                p = projetos.adicionar(p, videos[nome], papel)
            prontos[outro, troca] = p
        c = proposta.contexto(replace(prontos[outro, troca], preset=preset, formato=formato, ajustes=ajustes))
        return c, dividida.montar(c, plano or dividida.sem_agente(c))
    return feito


def _itens(linha, papel):
    return sorted((i for t, i in linha.itens("visual") if i.id.startswith(papel)), key=lambda i: i.inicio)


def _erros(c, linha):
    return [p for p in conferir_linha.conferir(linha, c.projeto.pasta) if p.nivel == conferir_linha.ERRO]


@pytest.mark.parametrize("formato", ["9:16", "1:1", "4:5", "16:9"])
@pytest.mark.parametrize("preset", ["reacao", "jogo", "entrevista", "comparacao"])
@pytest.mark.parametrize("outro", ["jogo", "outra"])
def test_os_dois_ficam_na_tela_o_tempo_todo_sem_erro(montar, preset, formato, outro):
    c, linha = montar(outro, preset=preset, formato=formato, titulo="Um título de teste")
    assert not conferir_linha.conferir(linha, c.projeto.pasta), [str(p) for p in conferir_linha.conferir(linha, c.projeto.pasta)]
    for quadro in range(0, linha.duracao, 5):
        assert any(i.inicio <= quadro < i.fim for i in [*_itens(linha, "principal"), *_itens(linha, "segundo")])
    assert _itens(linha, "principal") and _itens(linha, "segundo")


def test_quem_gravou_o_mesmo_momento_anda_junto_ate_nas_emendas(montar):
    c, linha = montar("outra", preset="entrevista")
    principal, segundo = _itens(linha, "principal"), _itens(linha, "segundo")
    assert len(principal) > 1  # as pausas saíram
    for item in segundo:
        meio = (item.inicio + item.fim) // 2
        dono = next(i for i in principal if i.inicio <= meio < i.fim)
        no_principal = dono.entrada_us / 1e6 + (meio - dono.inicio) / linha.fps
        assert item.entrada_us / 1e6 + (meio - item.inicio) / linha.fps == pytest.approx(no_principal - 2, abs=0.06)
    assert not any("mesmo som" in a for a in c.avisos)


def test_a_resposta_do_outro_nao_e_cortada_como_se_fosse_pausa(montar):
    _, linha = montar("outra", preset="entrevista")
    ditas = " ".join(i.texto for t, i in linha.itens("texto") if t.papel == "legenda")
    assert "Nunca vi." in ditas and "Mentira sua." in ditas
    cores = {t.id: {i.cor_de_destaque for i in t.itens} for t in linha.trilhas if t.papel == "legenda"}
    assert cores["legenda-principal"] != cores["legenda-segundo"]
    legendas = sorted((i.inicio, i.fim) for t, i in linha.itens("texto") if t.papel == "legenda")
    assert all(a[1] <= b[0] for a, b in zip(legendas, legendas[1:]))


def test_a_palavra_ouvida_nos_dois_microfones_aparece_uma_vez_so(montar, monkeypatch):
    vazou = _ditas([(4.0, "Eu passei a semana inteira tentando.")])  # a frase do primeiro, no tempo do segundo
    monkeypatch.setitem(globals(), "RESPOSTA", sorted(RESPOSTA + vazou, key=lambda p: p["inicio"]))
    _, linha = montar("outra", preset="entrevista")
    ditas = " ".join(i.texto for t, i in linha.itens("texto") if t.papel == "legenda")
    assert ditas.count("semana") == 1 and "Nunca vi." in ditas


def test_quem_esta_calado_baixa_e_volta_quando_fala(montar):
    _, linha = montar("outra", preset="entrevista", abaixa_o_outro=12)
    sons = [i for t, i in linha.itens("som") if t.id == "som-segundo"]
    volumes = sorted({round(i.volume_db, 1) for i in sons})
    assert volumes[-1] == pytest.approx(12, abs=0.2) and volumes[0] == pytest.approx(0, abs=0.2)  # de -28 para -16, e 12 a menos
    legenda = next(i for t, i in linha.itens("texto") if t.id == "legenda-segundo")
    dono = next(i for i in sons if i.inicio <= legenda.inicio + 2 < i.fim)
    assert dono.volume_db == pytest.approx(12, abs=0.2)


def test_o_mesmo_som_nos_dois_toca_uma_vez_so(montar, monkeypatch):
    monkeypatch.setattr(sincronia, "achar", lambda a, b: sincronia.Encontro(-2.0, 0.9, True))
    _, linha = montar("outra")
    assert {t.id for t in linha.trilhas if t.tipo == "som"} & {"som-principal", "som-segundo"} == {"som-principal"}


@pytest.mark.parametrize(("ajuste", "jeito"), [("repete", 0), ("congela", 1), ("some", 2), ("encerra", 3)])
def test_o_video_curto_faz_o_que_a_pessoa_pediu(montar, ajuste, jeito):
    c, linha = montar("jogo", quando_acaba=ajuste, corta_pausas=False, preset="jogo", legenda="nenhuma")
    segundo, principal = _itens(linha, "segundo"), _itens(linha, "principal")
    if jeito == 0:
        assert segundo[-1].fim == linha.duracao and sum(i.entrada_us < 50_000 for i in segundo) >= 3 and all(i.duracao > 5 for i in segundo)
    elif jeito == 1:
        assert segundo[-1].fim == linha.duracao and segundo[-1].arquivo.endswith(".png") and (c.projeto.pasta / segundo[-1].arquivo).is_file()
    elif jeito == 2:
        assert segundo[-1].fim < linha.duracao and principal[-1].caixa.h > 0.9 and principal[0].caixa.h < 0.6
    else:
        assert linha.segundos == pytest.approx(6, abs=0.2)


def test_o_jogo_corre_sem_pular_quando_a_fala_e_cortada(montar):
    _, linha = montar("jogo", preset="jogo")
    voltas = [i for i in _itens(linha, "segundo")]
    for a, b in zip(voltas, voltas[1:]):
        assert b.entrada_us in (0, a.entrada_us + round(a.duracao / linha.fps * 1e6)) or b.entrada_us < 20_000
    assert len(_itens(linha, "principal")) > 1


def test_quem_tem_a_fala_conduz_mesmo_no_segundo_lugar(montar):
    c, linha = montar("jogo", troca=True, preset="jogo")
    assert dividida._par(c).guia.material.papel == "segundo"
    assert next(t for t in linha.trilhas if t.papel == "principal").id == "segundo"
    assert "".join(i.texto for t, i in linha.itens("texto") if t.papel == "legenda")


def test_o_rosto_pequeno_enche_o_circulo_e_a_legenda_nao_tampa_ninguem(montar):
    c, linha = montar("outra", preset="reacao", em_cima="principal")
    circulo = _itens(linha, "segundo")[0]
    largura, altura = c.tamanho
    assert circulo.caixa.w * largura == pytest.approx(circulo.caixa.h * altura, abs=1) and circulo.zoom > 1.3
    par = dividida._par(c)
    rostos = [r for v in (par.guia, par.outro) for _, r in dividida._rostos_na_tela(c, v, [*_itens(linha, "principal"), *_itens(linha, "segundo")])]
    legenda = next(i.caixa for t, i in linha.itens("texto") if t.papel == "legenda")
    assert max(dividida._sobre(legenda, r) for r in rostos) < 0.35
    assert dividida._sobre(circulo.caixa, max(rostos, key=lambda r: r.h)) < 0.6


def test_tela_cheia_cresce_do_lugar_dele_e_volta(montar):
    plano = {"partes": [[0.3, 15.2]], "titulo": "", "tela_cheia": [{"quem": "segundo", "de": 6.2, "ate": 8.0}], "motivo": "x"}
    c, linha = montar("outra", plano, preset="entrevista", divisoria="linha")
    assert dividida.conferir(plano, c) == []
    cheia = next(i for i in _itens(linha, "segundo") if i.caixa.h > 0.9 and i.vem_de)
    assert cheia.vem_de.h < 0.6
    volta = next(i for i in _itens(linha, "segundo") if i.inicio >= cheia.fim and i.vem_de)
    assert volta.vem_de.h > 0.9 and volta.caixa.h < 0.6
    assert not _erros(c, linha)


@pytest.mark.parametrize(("muda", "aviso"), [
    ({"partes": []}, "partes"), ({"partes": [[0, 900]]}, "fora do vídeo"), ({"partes": [[3, 8], [6, 12]]}, "antes do fim"),
    ({"titulo": "x" * 80}, "letras"), ({"tela_cheia": [{"quem": "terceiro", "de": 1, "ate": 4}]}, "quem"),
    ({"tela_cheia": [{"quem": "segundo", "de": 1, "ate": 1.5}]}, "curto"), ({"tela_cheia": [{"quem": "segundo", "de": 15.5, "ate": 18}]}, "partes"),
])
def test_o_conferir_ensina_o_que_consertar(montar, muda, aviso):
    c, _ = montar("outra")
    base = {"partes": [[0, 15.2]], "titulo": "", "tela_cheia": []}
    assert dividida.conferir(base, c) == []
    assert any(aviso in p for p in dividida.conferir(base | muda, c))


def test_dois_videos_mudos_ainda_viram_uma_comparacao(montar, videos, monkeypatch):
    c, linha = montar("jogo", preset="comparacao", troca=True)
    p = projetos.criar("tela-dividida", "mudos", onde=c.projeto.pasta.parent, preset="comparacao")
    p = projetos.adicionar(projetos.adicionar(p, videos["jogo"], "principal"), videos["jogo"], "segundo")
    monkeypatch.setattr(proposta, "analisar", lambda *a, **k: analise.como_analise({}))
    c = proposta.contexto(p)
    linha = dividida.montar(c, dividida.sem_agente(c))
    assert dividida.perguntar(c) == "" and not _erros(c, linha)
    assert any("mudo" in a for a in c.avisos)


def test_os_quatro_presets_sao_quatro_edicoes(montar):
    vistas = {}
    for preset in registro.achar("tela-dividida").presets:
        _, linha = montar("outra", preset=preset.id)
        vistas[preset.id] = (
            json.dumps([asdict(i.caixa) for i in (_itens(linha, "principal")[0], _itens(linha, "segundo")[0])]),
            {(i.estilo, i.modo, i.cor_de_destaque) for t, i in linha.itens("texto") if t.papel == "legenda"},
            (_itens(linha, "principal")[0].cor, linha.fundo), len(_itens(linha, "principal")), sorted({i.volume_db for _, i in linha.itens("som")}))
    assert len(vistas) == 4
    for parte, iguais in enumerate((3, 4, 4, 2, 3)):
        assert len({str(v[parte]) for v in vistas.values()}) >= iguais, parte


def test_todo_ajuste_da_skill_muda_a_edicao(montar):
    fonte = Path(dividida.__file__).read_text("utf-8") + Path(pecas.__file__).read_text("utf-8")
    for parametro in registro.achar("tela-dividida").parametros:
        assert f'c["{parametro.id}"]' in fonte or parametro.id.startswith(("nome_do_", "volume_do_")), parametro.id

    def vista(**ajustes):
        return json.dumps([asdict(i) for _, i in montar("outra", **({"arranjo": "metades"} | ajustes))[1].itens()], sort_keys=True)

    comum = vista()
    for ajuste in ({"arranjo": "maior"}, {"em_cima": "principal"}, {"divisao": "lado_a_lado"}, {"divisoria": "respiro"},
                   {"deslocamento": 1.0}, {"corta_pausas": True}, {"titulo": "Oi"}, {"nome_do_segundo": "Ana"}, {"legenda_de": "quem_conduz"},
                   {"cor_do_segundo": "#FF0000"}, {"volume_do_segundo": -6}, {"volume_do_principal": 3}, {"abaixa_o_outro": 20}, {"barra": True},
                   {"arranjo": "circulo", "canto": "cima_direita"}, {"arranjo": "circulo", "canto": "auto"}, {"arranjo": "retangulo", "tamanho_do_canto": 0.5}):
        assert vista(**ajuste) != comum, ajuste
    no_circulo = {"arranjo": "circulo", "em_cima": "principal"}
    assert vista(**no_circulo) != vista(**no_circulo, aproxima_rosto=False)


def test_monta_de_verdade(montar, tmp_path):
    c, linha = montar("outra", preset="entrevista", nome_do_principal="Ana", nome_do_segundo="Beto")
    imagem = renderizar.desenhar(linha, c.projeto.pasta, 30, 270, 480)
    assert imagem.shape[:2] == (480, 270) and imagem.std() > 20
