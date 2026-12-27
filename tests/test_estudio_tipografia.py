"""A tipografia animada: o texto é o da pessoa, a composição cabe na tela e o tempo vem da fala, da batida ou da leitura."""

import json
import wave
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest

from esteira import caminhos
from esteira.estudio import analise, projeto as projetos, proposta, registro, renderizar
from esteira.estudio.montagens import tipografia
from esteira.modelos import Palavra

ROTEIRO = """Todo mundo quer começar.
Quase ninguém quer repetir.

Mas é na *repetição* que a mão aprende.
Sem plateia, sem pressa, sem desculpa."""
LIMPO = ROTEIRO.replace("*", "").split()
PLANO = {"telas": [
    {"texto": "Todo mundo quer", "forte": "mundo", "vira": False}, {"texto": "começar.", "forte": "começar", "vira": False},
    {"texto": "Quase ninguém quer", "forte": "", "vira": False}, {"texto": "repetir.", "forte": "repetir.", "vira": False},
    {"texto": "Mas é na repetição", "forte": "repetição", "vira": True}, {"texto": "que a mão aprende.", "forte": "mão", "vira": False},
    {"texto": "Sem plateia, sem pressa, sem desculpa.", "forte": "sem desculpa.", "vira": False}], "motivo": "o mas"}


@pytest.fixture(autouse=True)
def sem_catalogo(tmp_path, monkeypatch):
    monkeypatch.setattr(caminhos, "MUSICAS", tmp_path / "musicas")


def _som(arquivo: Path, segundos: float) -> Path:
    onda = (np.sin(np.arange(int(16000 * segundos)) * 0.08) * 8000).astype(np.int16)
    with wave.open(str(arquivo), "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(onda.tobytes())
    return arquivo


def _projeto(tmp_path, texto=ROTEIRO, arquivos=(), papel="", **campos) -> projetos.Projeto:
    p = projetos.criar("tipografia-animada", "teste", onde=tmp_path / "estudio", **campos)
    if texto:
        p = projetos.escrever_texto(p, "roteiro", texto)
    for a in arquivos:
        p = projetos.adicionar(p, a, papel)
    return p


def _ditas(texto: str, comeca: float = 0.4) -> list[dict]:
    saida, t = [], comeca
    for palavra in texto.split():
        saida.append({"texto": palavra, "inicio": round(t, 2), "fim": round(t + 0.3, 2)})
        t += 0.35 if palavra[-1] not in ".," else 1.4
    return saida


def _titulos(linha):
    return sorted((i for t, i in linha.itens("texto") if t.papel == "titulo"), key=lambda i: (i.inicio, i.caixa.y))


def _escritas(linha) -> list[str]:
    """As palavras na ordem em que entram na tela."""
    todas = [(i.inicio + p.quadro, i.id, k, p.texto) for i in _titulos(linha) for k, p in enumerate(i.palavras)]
    return [t for *_, t in sorted(todas)]


@pytest.mark.parametrize("formato", ["9:16", "1:1", "4:5", "16:9"])
@pytest.mark.parametrize("preset", ["cartaz", "revista", "pulso", "silencio"])
def test_so_texto_todas_as_palavras_entram_e_cabem_na_tela(tmp_path, preset, formato):
    p = _projeto(tmp_path, preset=preset, formato=formato)
    c = proposta.contexto(p)
    linha = tipografia.montar(c, tipografia.sem_agente(c))
    assert sorted(_escritas(linha)) == sorted(LIMPO)
    assert proposta.problemas(linha, p.pasta) == []  # nem aviso de área coberta
    assert any("só os efeitos" in a for a in c.avisos)
    for item in _titulos(linha):  # a letra que se mede é a que se desenha: nada encolheu para caber
        assert tipografia.letreiro.dispor(item, linha.largura, linha.altura).corpo >= item.tamanho * min(linha.largura, linha.altura) * 0.97


def test_a_palavra_forte_domina_a_tela_e_o_primeiro_quadro_ja_tem_letra(tmp_path):
    p = _projeto(tmp_path)
    c = proposta.contexto(p)
    assert tipografia.conferir(PLANO, c) == []
    linha = tipografia.montar(c, PLANO)
    for item in _titulos(linha):
        if item.palavras[0].destaque:
            juntas = [i for i in _titulos(linha) if i.id[:8] == item.id[:8] and not i.palavras[0].destaque]
            assert all(item.caixa.h > 1.4 * i.caixa.h for i in juntas)
    capa = renderizar.desenhar(linha, p.pasta, 0, 270, 480)
    assert (np.abs(capa.astype(int) - capa[0, 0]).max(axis=2) > 90).sum() > 300


def test_a_cor_e_o_lado_mudam_so_na_virada(tmp_path):
    p = _projeto(tmp_path)
    linha = tipografia.montar(proposta.contexto(p), PLANO)
    cores = [i for t, i in linha.itens("visual")]
    virada = next(i for i in _titulos(linha) if "Mas" in i.texto)
    assert [i.inicio for i in cores] == [0, virada.inicio]
    assert cores[0].cor_lisa != cores[1].cor_lisa
    grandes = [i for i in _titulos(linha) if i.palavras[0].destaque and not i.giro]
    assert {i.alinhar for i in grandes if i.inicio < virada.inicio} == {"esquerda"}
    assert {i.alinhar for i in grandes if i.inicio >= virada.inicio} == {"direita"}


@pytest.mark.parametrize(("muda", "aviso"), [
    (lambda t: t[1].update(texto="recomeçar."), "segue com \"começar.\""),
    (lambda t: t.pop(3), "segue com \"repetir."),
    (lambda t: t.pop(), "falta o fim do texto"),
    (lambda t: t[0].update(forte="ninguém"), "não são palavras seguidas"),
    (lambda t: t[0].update(vira=True), "primeira tela"),
    (lambda t: t[5].update(vira=True), "duas viradas seguidas"),
    (lambda t: t[2:4] == t.__setitem__(slice(0, 4), [{"texto": "Todo mundo quer começar. Quase ninguém quer repetir.", "forte": "quer"}]), "o máximo é 7"),
])
def test_o_conferir_ensina_o_que_consertar(tmp_path, muda, aviso):
    plano = json.loads(json.dumps(PLANO))
    muda(plano["telas"])
    problemas = tipografia.conferir(plano, proposta.contexto(_projeto(tmp_path)))
    assert any(aviso in p for p in problemas), problemas


def test_plano_sem_telas_nao_derruba(tmp_path):
    c = proposta.contexto(_projeto(tmp_path))
    for torto in ({}, {"telas": []}, {"telas": "x"}, {"telas": [{"texto": 3}]}, []):
        assert tipografia.conferir(torto, c)


def test_com_fala_cada_palavra_entra_quando_e_dita_e_a_pausa_sai(tmp_path, monkeypatch):
    fala = {"fala": {"idioma": "pt", "palavras": _ditas(" ".join(LIMPO))}, "volume": {"lufs": -24.0}, "silencios": {"silencios": [
        [round(d["fim"] + 0.05, 2), round(d["fim"] + 1.05, 2)] for d in _ditas(" ".join(LIMPO)) if d["texto"][-1] in ".,"]}}
    monkeypatch.setattr(proposta, "analisar", lambda *a, **k: analise.como_analise(fala))
    p = _projeto(tmp_path, "", [_som(tmp_path / "fala.wav", 16)], "principal")
    c = proposta.contexto(p)
    linha = tipografia.montar(c, PLANO)
    vozes = [i for t, i in linha.itens("som") if t.papel == "voz"]
    assert linha.segundos < 13 and len(vozes) > 1
    assert vozes[0].volume_db == pytest.approx(8, abs=0.6)
    for item in _titulos(linha):
        for q in item.palavras:
            quadro = item.inicio + q.quadro + tipografia.ANTECIPA
            voz = next(v for v in vozes if v.inicio <= quadro < v.fim)
            dita = voz.entrada_us / 1e6 + (quadro - voz.inicio) / linha.fps
            assert min(abs(dita - d["inicio"]) for d in fala["fala"]["palavras"] if d["texto"] == q.texto) < 0.12 or item.inicio == 0
        assert item.prova is not None


def test_o_roteiro_corrige_a_escrita_da_fala_e_outro_texto_e_recusado():
    ditas = [Palavra(**d) for d in _ditas("todo mundo quer comessar quase ninguém quer repetir")]
    certas = tipografia._na_hora_da_fala("Todo mundo quer começar. Quase ninguém quer repetir.".split(), ditas)
    assert [p.texto for p in certas][3] == "começar."
    assert certas[3].inicio == pytest.approx(ditas[3].inicio, abs=0.06) and certas[7].inicio == ditas[7].inicio
    assert tipografia._na_hora_da_fala("Uma receita de bolo de fubá".split(), ditas) is None


def test_na_musica_a_palavra_forte_cai_na_batida_mesmo_depois_da_emenda(tmp_path, monkeypatch):
    batidas = [round(0.3 + k * 0.6, 3) for k in range(16)]  # 10 s de música para um texto mais longo
    ritmo = {"ritmo": {"andamento": 100.0, "batidas": batidas, "fortes": batidas[::4]}, "volume": {"lufs": -12.0}}
    monkeypatch.setattr(proposta, "analisar", lambda *a, **k: analise.como_analise(ritmo if "ritmo" in a[2] else {}))
    p = _projeto(tmp_path, arquivos=[_som(tmp_path / "musica.wav", 10)], papel="musica", ajustes={"leitura": 1.8})
    linha = tipografia.montar(proposta.contexto(p), PLANO)
    musicas = [i for t, i in linha.itens("som") if t.papel == "musica"]
    assert len(musicas) > 1  # recomeçou
    grade = {m.inicio + round((b - m.entrada_us / 1e6) * linha.fps) for m in musicas for b in batidas
             if m.inicio <= m.inicio + round((b - m.entrada_us / 1e6) * linha.fps) < m.fim}
    fortes = [i.inicio + i.palavras[0].quadro for i in _titulos(linha) if i.palavras[0].destaque][1:]
    meias = {(a + b) // 2 for a, b in zip(sorted(grade), sorted(grade)[1:])}
    assert sum(min(abs(q - g) for g in grade | meias) <= 1 for q in fortes) >= len(fortes) - 1


def test_texto_comprido_perde_frases_inteiras_e_avisa(tmp_path):
    p = _projeto(tmp_path, "\n".join(f"A frase número {n} diz uma coisa simples." for n in range(60)), ajustes={"duracao_maxima": 15})
    c = proposta.contexto(p)
    plano = tipografia.sem_agente(c)
    assert tipografia.conferir(plano, c) == []
    linha = tipografia.montar(c, plano)
    assert linha.segundos < 19 and _escritas(linha)[-1] == "simples."
    assert any("não cabe" in a for a in c.avisos)
    assert "deixar frases\ninteiras" in tipografia.perguntar(c) or "frases inteiras de fora" in tipografia.perguntar(c)


@pytest.mark.parametrize("texto", ["Ok", "今日は、とても良い天気ですね。散歩に行きましょう。", "Supercalifragilisticexpialidocious!", "1 2 3", "¿Qué pasó? 100% real 🎉"])
def test_texto_estranho_tambem_vira_video(tmp_path, texto):
    p = _projeto(tmp_path, texto)
    c = proposta.contexto(p)
    linha = tipografia.montar(c, tipografia.sem_agente(c))
    assert [x for x in proposta.problemas(linha, p.pasta) if x.nivel == "erro"] == []
    assert "".join(_escritas(linha)).replace("🎉", "") == "".join(texto.replace("🎉", "").split())


def test_sem_texto_e_sem_fala_diz_o_que_enviar(tmp_path):
    with pytest.raises(projetos.ErroProjeto, match="falta o texto"):
        tipografia.perguntar(proposta.contexto(_projeto(tmp_path, "")))


def test_a_cor_da_pessoa_nunca_deixa_a_letra_ilegivel(tmp_path):
    p = _projeto(tmp_path, ajustes={"cor_do_fundo": "#FFE500", "cor_de_destaque": "#FFFFFF"})
    for tema in tipografia._temas(proposta.contexto(p)):
        assert tipografia.contraste(tema.letra, tema.fundo) >= 3 and tipografia.contraste(tema.destaque, tema.fundo) >= 3


def test_os_quatro_presets_sao_quatro_edicoes(tmp_path):
    p, vistas = _projeto(tmp_path), {}
    for preset in registro.achar("tipografia-animada").presets:
        linha = tipografia.montar(proposta.contexto(replace(p, preset=preset.id)), PLANO)
        vistas[preset.id] = (
            linha.duracao, {i.estilo for i in _titulos(linha)}, {i.entrada for i in _titulos(linha)}, {i.cor_lisa for _, i in linha.itens("visual")},
            [i.entrada.tipo for _, i in linha.itens("visual")][1:], json.dumps([asdict(i.caixa) for i in _titulos(linha)]))
    assert len(vistas) == 4
    for parte in range(6):
        assert len({str(v[parte]) for v in vistas.values()}) >= (4 if parte != 0 else 3), parte


def test_todo_ajuste_da_skill_muda_a_edicao(tmp_path):
    p = _projeto(tmp_path)
    fonte = Path(tipografia.__file__).read_text("utf-8")
    skill = registro.achar("tipografia-animada")
    for parametro in skill.parametros:
        assert f'c["{parametro.id}"]' in fonte, parametro.id
    comum = json.dumps([asdict(i) for _, i in tipografia.montar(proposta.contexto(p), PLANO).itens()], sort_keys=True)
    for ajuste in ({"leitura": 1.6}, {"tamanho_da_forte": 0.5}, {"assinatura": "@canal"}, {"eco": False}, {"efeitos": False}, {"alinhamento": "centro"}):
        outro = tipografia.montar(proposta.contexto(replace(p, ajustes=ajuste)), PLANO)
        assert json.dumps([asdict(i) for _, i in outro.itens()], sort_keys=True) != comum, ajuste
