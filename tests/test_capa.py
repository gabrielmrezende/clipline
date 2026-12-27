"""A capa: quais quadros são escolhidos, o que é guardado e o que chega a cada rede.

O vídeo de teste tem um rosto de mentira (um retângulo rosa); o detector falso acha o rosa. O resultado é medido nos
pixels do JPG que saiu, não no comando do ffmpeg."""

import json
import math
import os
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from esteira import capa, cli
from esteira.midia import binario
from esteira.publicar import envio, fila
from esteira.publicar.agendar import confirmar, preparar_pedido, resumo
from esteira.publicar.fila import Item, ler_fila
from esteira.publicar.http import Resultado
from esteira.publicar.rodar import rodar_episodio
from tests.test_publicar_agendar import AGORA, MODOS, TODAS, episodio  # noqa: F401 (fixture)

LARGURA, ALTURA, FPS = 180, 320, 30
ROSA = (255, 0, 255)


def _rosto(quadro, x, y, lado):
    quadro[y - lado // 2:y + lado // 2, x - lado // 2:x + lado // 2] = ROSA
    quadro[y - lado // 2:y + lado // 2:8, x - lado // 2:x + lado // 2] = (190, 0, 190)  # riscos: rosto liso mede zero de nitidez
    return quadro


def _xadrez(casa):
    linhas, colunas = np.indices((ALTURA, LARGURA)) // casa
    return np.repeat((((linhas + colunas) % 2) * 160 + 40)[..., None], 3, 2).astype(np.uint8)


def _quadro(t):
    """0 a 2 s preto; 2 a 4 sem rosto; 4 a 6 rosto pequeno no canto; 6 a 8 rosto grande no meio; 8 a 10 o fundo anda."""
    if t < 2:
        return np.zeros((ALTURA, LARGURA, 3), np.uint8)
    if t < 4:
        return _xadrez(8)
    if t < 6:
        return _rosto(_xadrez(8), 20, 25, 24)
    if t < 8:
        return _rosto(_xadrez(8), 90, 150, 70)
    return _rosto(np.roll(_xadrez(8), 3 * round(t * FPS), axis=1), 90, 150, 70)  # o mesmo fundo, com a câmera andando


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    destino = tmp_path_factory.mktemp("capa") / "corte.mp4"
    quadros = b"".join(_quadro(i / FPS).tobytes() for i in range(10 * FPS))
    subprocess.run([binario("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LARGURA}x{ALTURA}",
                    "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(destino)],
                   input=quadros, check=True)
    return destino


def _achar_rosa(quadro):
    rosa = (quadro[..., 0] > 180) & (quadro[..., 1] < 80) & (quadro[..., 2] > 180)
    if rosa.sum() < 100:
        return None
    ys, xs = np.nonzero(rosa)
    x, y, w, h = (float(v) for v in (xs.min(), ys.min(), np.ptp(xs) + 1, np.ptp(ys) + 1))
    return x, y, w, h, np.array([[x, y], [x + 1, y], [x, y], [x, y], [x, y]])  # olhos juntos demais para medir


@pytest.fixture
def corte(tmp_path, video, monkeypatch):
    monkeypatch.setattr(capa, "_detector", lambda: _achar_rosa)
    pasta = tmp_path / "01-corte"
    (pasta / "trabalho").mkdir(parents=True)
    (pasta / "corte.mp4").write_bytes(video.read_bytes())
    return pasta


def _pixels(arquivo):
    from PIL import Image

    with Image.open(arquivo) as imagem:
        return np.asarray(imagem.convert("RGB")).astype(int)


def test_a_melhor_capa_tem_o_rosto_grande_no_meio_e_nenhuma_e_preta(corte):
    dados = capa.gerar(corte, base=corte.parent)
    melhor = dados["capas"][0]
    assert 6000 <= melhor["tempo_ms"] < 8000 and melhor["rosto"] and dados["escolhida"] is None
    meio = _pixels(corte / "trabalho" / "capas" / melhor["arquivo"])[ALTURA // 2 - 20:ALTURA // 2, LARGURA // 2 - 10:LARGURA // 2 + 10]
    assert abs(meio.mean(axis=(0, 1)) - ROSA).max() < 40  # o rosa está no meio do JPG
    for c in dados["capas"]:
        assert c["tempo_ms"] >= 2000 and _pixels(corte / "trabalho" / "capas" / c["arquivo"]).std() > 20
    tempos = sorted(c["tempo_ms"] for c in dados["capas"])
    assert len(tempos) == 3 and min(b - a for a, b in zip(tempos, tempos[1:])) >= 1000


def test_quadro_em_movimento_perde_para_o_parado(corte):
    quadros = capa.medir(corte / "corte.mp4")
    notas = dict(zip((q.tempo for q in quadros), capa.dar_notas(quadros)))
    parados, mexendo = ([n for t, n in notas.items() if de < t < ate] for de, ate in ((6.3, 7.7), (8.3, 9.7)))
    assert min(parados) > max(mexendo)
    assert all(n == 0 for t, n in notas.items() if t < 1.8)


def test_foto_sobre_a_fala_e_encerramento_ficam_de_fora(corte):
    trabalho = corte / "trabalho"
    trabalho.joinpath("registro.json").write_text(json.dumps({"resultado": "ok", "imagens": [{"inicio": 6.0, "fim": 8.0}]}), "utf-8")
    trabalho.joinpath("montagem.json").write_text(json.dumps({"faixas": [[0, 8.5]], "planos": [], "legenda": []}), "utf-8")
    tempos = [c["tempo_ms"] for c in capa.gerar(corte, base=corte.parent)["capas"]]
    assert tempos and all(t < 5700 for t in tempos)


def test_sem_o_modelo_do_rosto_ainda_escolhe(corte, monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setattr(capa, "MODELOS", tmp_path / "vazia")
    dados = capa.gerar(corte, base=corte.parent)
    assert len(dados["capas"]) == 3 and not any(c["rosto"] for c in dados["capas"])


def test_a_escolha_vale_so_para_o_mesmo_video(corte):
    capa.gerar(corte, base=corte.parent)
    with pytest.raises(ValueError, match="não existe"):
        capa.escolher(corte, 9, base=corte.parent)
    capa.escolher(corte, 2, base=corte.parent)
    aprovado = corte / "video-final" / "corte-aprovado.mp4"
    aprovado.parent.mkdir()
    aprovado.write_bytes((corte / "corte.mp4").read_bytes())
    escolhida, aviso = capa.para_publicar(corte, aprovado)
    assert escolhida.numero == 2 and escolhida.arquivo.name == "capa-2.jpg" and aviso == ""
    aprovado.write_bytes(b"outra montagem")
    assert capa.para_publicar(corte, aprovado) == (None, "a capa escolhida era de outra versão do vídeo; escolha de novo")
    assert capa.ler(corte) is None
    with pytest.raises(ValueError, match="outra versão"):
        capa.escolher(corte, 1, base=corte.parent)


def _quadro_no_instante(video, tempo_ms):
    saida = subprocess.run([binario("ffmpeg"), "-v", "error", "-ss", f"{tempo_ms / 1000:.3f}", "-i", str(video), "-frames:v", "1",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(saida, np.uint8).reshape(ALTURA, LARGURA, 3).astype(int)


def test_o_instante_enviado_mostra_a_capa_no_video_aprovado(corte, tmp_path):
    """O que sai no TikTok e no Instagram é o quadro desse instante no vídeo publicado: tem de ser a imagem escolhida."""
    capa.gerar(corte, base=corte.parent)
    capa.escolher(corte, 1, base=corte.parent)
    aprovado = corte / "video-final" / "corte-aprovado.mp4"
    aprovado.parent.mkdir()
    aprovado.write_bytes((corte / "corte.mp4").read_bytes())
    escolhida, _ = capa.para_publicar(corte, aprovado)
    diferenca = abs(_quadro_no_instante(aprovado, escolhida.tempo_ms) - _pixels(escolhida.arquivo)).mean()
    assert diferenca < 6, diferenca
    # feito no CapCut: outra duração, e o mesmo instante mostraria outra coisa (ou nada); a escolha não vai junto
    editado = tmp_path / "editado.mp4"
    subprocess.run([binario("ffmpeg"), "-v", "error", "-y", "-ss", "5", "-i", str(aprovado), str(editado)], check=True)
    aprovado.write_bytes(editado.read_bytes())
    assert capa.para_publicar(corte, aprovado)[0] is None
    do_editado = capa.garantir(corte, base=corte.parent)["capas"]
    capa.escolher(corte, 1, base=corte.parent)
    escolhida, _ = capa.para_publicar(corte, aprovado)
    assert escolhida.tempo_ms == do_editado[0]["tempo_ms"] < 5000
    assert abs(_quadro_no_instante(aprovado, escolhida.tempo_ms) - _pixels(escolhida.arquivo)).mean() < 6


def test_corte_montado_de_novo_depois_de_aprovado_ganha_capas_do_video_novo(corte):
    aprovado = corte / "video-final" / "corte-aprovado.mp4"
    aprovado.parent.mkdir()
    aprovado.write_bytes(b"a versao de antes")
    os.utime(aprovado, (1, 1))
    assert capa.video_do_corte(corte) == corte / "corte.mp4"
    os.utime(aprovado)
    os.utime(corte / "corte.mp4", (1, 1))
    assert capa.video_do_corte(corte) == aprovado


# --- os olhos ---------------------------------------------------------------------------------------------------


def _olhos_desenhados(abertos):
    import cv2

    face = np.full((200, 300), 190, np.uint8)
    for x in (100, 200):
        if abertos:
            cv2.ellipse(face, (x, 100), (20, 9), 0, 0, 360, 240, -1)
            cv2.circle(face, (x, 100), 9, 40, -1)
        else:
            cv2.ellipse(face, (x, 100), (20, 3), 0, 0, 180, 60, 2)
    return cv2.GaussianBlur(face, (0, 0), 1)


def test_olho_fechado_mede_menos_que_aberto():
    pontos = np.array([[100, 100], [200, 100], [150, 140], [120, 170], [180, 170]], float)
    assert capa._olhos(_olhos_desenhados(True), pontos) > 1.5 * capa._olhos(_olhos_desenhados(False), pontos)


def test_rosto_de_lado_ou_pequeno_nao_e_medido():
    face = _olhos_desenhados(True)
    de_lado = np.array([[100, 100], [200, 100], [195, 140], [0, 0], [0, 0]], float)
    pequeno = np.array([[100, 100], [120, 100], [110, 110], [0, 0], [0, 0]], float)
    assert capa._olhos(face, de_lado) is None and capa._olhos(face, pequeno) is None


def _quadros(olhos):
    return [capa.Quadro(i * 2.0, 100, 0.01, 0.2, 0, 0, (0.5, 0.5, 0.3, 0.2), o) for i, o in enumerate(olhos)]


def test_piscada_nao_vira_capa_se_ha_outro_quadro_igual():
    olhos = [0.3, 0.8, 0.7, 0.3, 0.9, 0.8, 0.35, 0.85, 0.75, 0.3]
    escolhidos = capa.escolher_quadros(_quadros(olhos), [])
    assert len(escolhidos) == 3 and all(q.olhos >= 0.7 for q, _ in escolhidos)
    assert capa.posicao_dos_olhos(_quadros(olhos[:5])) == [None] * 5  # poucos rostos: não há com o que comparar


# --- até as redes -----------------------------------------------------------------------------------------------


class Rede:
    def __init__(self, estado="publicado"):
        self.estado, self.extras = estado, []

    def publicar(self, video, textos, data, modo, **extras):
        self.extras.append(extras)
        return Resultado(self.estado, "", "id")


@pytest.fixture
def pronto(episodio, monkeypatch):  # noqa: F811
    """Um corte aprovado com três capas separadas, sem ffmpeg."""
    monkeypatch.setattr(fila, "garantir_escrita", lambda caminho, base_extra=None: caminho)
    pasta, corte, _ = episodio
    capas = corte / "trabalho" / "capas"
    capas.mkdir()
    for k in (1, 2, 3):
        (capas / f"capa-{k}.jpg").write_bytes(b"JPG%d" % k)
    dados = {"versao": 1, "video": capa._marca(corte / "video-final" / "Corte 1.mp4"), "escolhida": None, "capas": [
        {"numero": k, "tempo_ms": k * 1100, "arquivo": f"capa-{k}.jpg", "nota": 0.9, "rosto": True, "olhos": "conferir"} for k in (1, 2, 3)]}
    (capas / "capas.json").write_text(json.dumps(dados), "utf-8")
    return SimpleNamespace(pasta=pasta, corte=corte, escolher=lambda k: capa.escolher(corte, k, base=pasta))


def _capa_no_resumo(pasta, modos, redes=TODAS):
    pedido = preparar_pedido(pasta, 1, "2026-11-08 18:00", redes, AGORA)
    return pedido, next(linha for linha in resumo(pedido, modos).splitlines() if linha.startswith("Capa: "))


def test_o_resumo_diz_a_capa_e_o_que_cada_rede_recebe(pronto):
    direto = {**MODOS, "tiktok": "direto"}
    assert _capa_no_resumo(pronto.pasta, direto)[1] == (
        "Capa: nenhuma escolhida; Instagram e TikTok: o primeiro quadro do vídeo; YouTube: a que ele escolher.")
    pronto.escolher(2)
    pedido, linha = _capa_no_resumo(pronto.pasta, direto)
    assert linha == ("Capa: a 2, quadro em 2,2 s (capa-2.jpg); vai para Instagram e TikTok; vai como miniatura para o YouTube.")
    assert "Miniatura: capa-2.jpg" in resumo(pedido, direto)
    assert _capa_no_resumo(pronto.pasta, MODOS)[1].endswith("vai como miniatura para o YouTube; TikTok: escolha no app, o rascunho não leva capa.")


def test_cada_rede_recebe_a_capa_aprovada_mesmo_se_a_escolha_muda_depois(pronto):
    modos = {**MODOS, "tiktok": "direto"}
    pronto.escolher(2)
    pedido, _ = _capa_no_resumo(pronto.pasta, modos)
    redes = {r: Rede() for r in TODAS}
    confirmar(pedido, modos, redes, base=pronto.pasta)
    assert redes["youtube"].extras[0]["extras"].miniatura.read_bytes() == b"JPG2"
    assert {i.rede: i.capa_ms for i in ler_fila(pronto.pasta)} == {"youtube": None, "instagram": 2200, "tiktok": 2200}
    pronto.escolher(3)
    rodar_episodio(pronto.pasta, pedido.data, modos, redes)
    assert redes["instagram"].extras == [{"capa_ms": 2200}] and redes["tiktok"].extras == [{"capa_ms": 2200}]


def test_sem_escolha_nada_muda_no_envio(pronto):
    pedido, _ = _capa_no_resumo(pronto.pasta, MODOS)
    redes = {r: Rede() for r in TODAS}
    itens = confirmar(pedido, MODOS, redes, base=pronto.pasta)
    rodar_episodio(pronto.pasta, pedido.data, MODOS, redes)
    assert all(e == {} for r in redes.values() for e in r.extras) and all(i.capa_ms is None for i in itens)
    assert itens[0].assinatura == envio.assinatura(pedido.video, pedido.textos, "youtube")


def test_fila_gravada_antes_da_capa_continua_valendo(tmp_path):
    antigo = {"numero": 1, "rede": "instagram", "data": "2026-11-08T18:00:00-03:00", "estado": "agendado", "assinatura": "x"}
    (tmp_path / "postagens.json").write_text(json.dumps({"itens": [antigo]}), "utf-8")
    assert ler_fila(tmp_path) == [Item(1, "instagram", antigo["data"], assinatura="x")]


def test_o_comando_lista_e_escolhe(pronto, monkeypatch, capsys):
    monkeypatch.setattr(cli, "garantir_escrita", lambda p, **_: p)
    monkeypatch.setattr(capa, "garantir_escrita", lambda p, base_extra=None: p)
    assert cli.principal(["capa", str(pronto.pasta), "--numero", "1", "--escolher", "3", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["cortes"][0]["escolhida"] == 3
    assert cli.principal(["capa", str(pronto.pasta), "--escolher", "3"]) == 1
    assert cli.principal(["capa", str(pronto.pasta), "--numero", "1", "--escolher", "0"]) == 0
    assert capa.para_publicar(pronto.corte, pronto.corte / "video-final" / "Corte 1.mp4") == (None, "")


def test_o_fim_do_corte_nunca_e_menor_que_o_comeco():
    assert capa.escolher_quadros([], []) == [] and capa.escolher_quadros(_quadros([None]), [(-1, math.inf)]) == []
