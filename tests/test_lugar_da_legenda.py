"""A legenda e o texto que já vem na imagem: ela desvia, cobre ou cede, e nunca se mistura com ele."""

import shutil

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from esteira import legenda_animada, lugar_da_legenda as lugar
from esteira.aparencia import Visual
from esteira.caminhos import FONTES
from esteira.dividida import Emenda
from esteira.lugar_da_legenda import COBRIR, DESVIAR, ORIGINAL, NaTela, alturas, arranjar, caixa_da_tela, coberturas, encosta
from esteira.midia import executar_ffmpeg
from esteira.modelos import Cue
from esteira.planos import Plano
from esteira.quadro import Fonte
from esteira.texto_na_imagem import LEGENDA, MARCA, TARJA, Area

VISUAL = Visual(legenda="caixa", altura=1240)


def _telas(quantas, linhas=("de cómo iba", "a ser")):
    return [Cue(float(k), k + 1.0, list(linhas)) for k in range(quantas)]


def _caixas(arranjo, visual=VISUAL):
    from dataclasses import replace

    return [caixa_da_tela(c, replace(visual, altura=y)) for c, y in zip(arranjo.telas, arranjo.alturas)]


# --- da imagem do episódio para a tela ---------------------------------------------------------------------------


def test_a_area_vai_para_a_tela_com_o_enquadramento_de_cada_plano():
    """O mesmo texto da fonte aparece em lugares diferentes, e some quando o recorte o deixa de fora."""
    marca = Area(0.0, 20.0, 0.9, 0.05, 0.98, 0.1, MARCA)
    inteiro = Plano(0, 10, divisao=[{"quadro": "inteiro", "area": [0.0, 0.0, 1.0, 1.0]}])
    fechado = Plano(10, 20, x=0.3, zoom=1.0, divisao=[{"quadro": "cheio"}])
    achados = lugar.no_corte([marca], [(4.0, 10.0, inteiro), (10.0, 20.0, fechado)], Fonte(1920, 1080), 1240)
    assert [(a.inicio, a.fim, a.tipo) for a in achados] == [(0.0, 6.0, MARCA)]  # no tempo do corte
    x0, y0, x1, y1 = achados[0].caixa
    assert x0 == pytest.approx(972, abs=2) and x1 == pytest.approx(1058, abs=2) and 0 < y0 < y1 < 1240


def test_o_texto_debaixo_de_uma_foto_que_cobre_a_tela_nao_conta():
    texto = NaTela(0.0, 10.0, (0, 1200, 1080, 1300), TARJA)
    assert [(t.inicio, t.fim) for t in lugar.sem_os_cobertos([texto], [(2.0, 5.0)])] == [(0.0, 2.0), (5.0, 10.0)]
    assert lugar.sem_os_cobertos([texto], [(0.0, 10.0)]) == []


# --- desviar ------------------------------------------------------------------------------------------------------


def test_sem_texto_na_imagem_nada_muda():
    telas = _telas(3)
    feito = arranjar(telas, VISUAL, [], [])
    assert feito.telas == telas and feito.alturas == [1240] * 3 and not feito.coberturas and not feito.alertas


def test_a_legenda_se_afasta_da_tarja_e_volta():
    """Vídeo 04: a tarja de nome acaba em 1229, e a legenda, em 1240, ficava encostada nela."""
    tarja = NaTela(3.0, 6.0, (37, 1100, 480, 1229), TARJA)
    feito = arranjar(_telas(10), VISUAL, [tarja], [])
    for cue, caixa in zip(feito.telas, _caixas(feito)):
        if cue.inicio < 6.0 and cue.fim > 3.0:
            assert not encosta(caixa, tarja.caixa, 19)
        assert caixa[3] <= lugar.BASE_LIVRE + 2
    assert feito.alturas[0] == feito.alturas[-1] == 1240
    assert not feito.coberturas and not feito.alertas


def test_o_canto_de_uma_tarja_nao_joga_a_legenda_para_o_alto():
    """Vídeo 04, corte 2: a última linha da tarja ia até 1234 num canto. A folga inteira não cabia com duas linhas, e três
    telas subiam para cima das cabeças; uma delas ficava atrás do cartão do gancho."""
    canto = NaTela(0.0, 9.0, (40, 1192, 173, 1234), MARCA)
    telas = [Cue(0.0, 1.5, ["Yo creo que", "sobre todo la parte"]), Cue(1.5, 2.5, ["O al menos"]),
             Cue(2.5, 4.0, ["nos han hablado", "de la trascendencia"])]
    feito = arranjar(telas, VISUAL, [canto], [])
    assert all(1240 <= y <= 1260 for y in feito.alturas) and not feito.coberturas
    assert all(not encosta(c, canto.caixa, lugar.FOLGA_MINIMA) for c in _caixas(feito))


def test_o_cartao_sabe_da_legenda_que_subiu():
    feito = lugar.Arranjo(_telas(4), [700, 1240, 800, 700], [], [], [])
    assert lugar.fora_do_lugar(feito, VISUAL, 2.8) == [
        caixa_da_tela(feito.telas[k], Visual(legenda="caixa", altura=y)) for k, y in ((0, 700), (2, 800))]


def test_sem_espaco_embaixo_ela_sobe_e_nao_fica_pulando():
    linhas = [NaTela(0.0, 20.0, (100, 1200, 980, 1420), MARCA)]
    feito = arranjar(_telas(12), VISUAL, linhas, [])
    assert len(set(feito.alturas)) == 1 and all(c[3] <= 1200 - 20 for c in _caixas(feito))


def test_ela_nao_foge_da_tarja_para_cima_de_um_rosto():
    tarja = NaTela(0.0, 5.0, (100, 1200, 980, 1420), TARJA)
    rosto = (300.0, 760.0, 800.0, 1180.0)
    subiu = alturas(_telas(5), VISUAL, [tarja], lambda t: [rosto])
    for y in subiu:
        x0, y0, x1, y1 = caixa_da_tela(_telas(1)[0], Visual(legenda="caixa", altura=y))
        assert y1 <= 760 and not encosta((x0, y0, x1, y1), tarja.caixa, 20)


def test_sem_lugar_nenhum_o_que_fica_atras_sai_desfocado():
    pagina = NaTela(0.0, 3.0, (0, 200, 1080, 1700), MARCA)
    feito = arranjar(_telas(3), VISUAL, [pagina], [])
    assert feito.alturas == [1240] * 3 and len(feito.coberturas) == 3
    for caixa, tampa in zip(_caixas(feito), feito.coberturas):
        assert tampa.caixa[0] <= caixa[0] and tampa.caixa[1] <= caixa[1] and tampa.caixa[2] >= caixa[2] and tampa.caixa[3] >= caixa[3]


def test_na_emenda_da_tela_dividida_ela_fica_onde_esta():
    logo = NaTela(0.0, 4.0, (0, 1230, 1080, 1300), MARCA)
    feito = arranjar(_telas(4), VISUAL, [logo], [], divididos=[Emenda(0.0, 2.0, 884)])
    assert feito.alturas[:2] == [1240, 1240] and all(y != 1240 for y in feito.alturas[2:])


# --- a legenda queimada --------------------------------------------------------------------------------------------


def _queimada():
    larguras = (400, 700, 500, 620)
    return [NaTela(float(k), k + 1.0, (540 - larguras[k % 4] / 2, 1210, 540 + larguras[k % 4] / 2, 1290), LEGENDA) for k in range(8)]


def test_cobrir_esconde_a_de_antes_e_centra_a_nova_na_faixa():
    feito = arranjar(_telas(8), VISUAL, _queimada(), [4.0])
    assert [(f.inicio, f.fim) for f in feito.coberturas] == [(0.0, 4.0), (4.0, 8.0)]  # uma por plano, sem piscar
    for f in feito.coberturas:
        assert f.caixa[0] <= 540 - 350 and f.caixa[2] >= 540 + 350  # a maior frase do plano cabe
    for caixa in _caixas(feito):
        assert (caixa[1] + caixa[3]) / 2 == pytest.approx(1250, abs=6)
    assert len(feito.alertas) == 1 and "desfocada" in feito.alertas[0] and "queimada" in feito.alertas[0]


def test_a_faixa_no_pe_do_video_nao_leva_a_legenda_para_baixo_dos_botoes():
    baixa = [NaTela(t.inicio, t.fim, (t.caixa[0], 1436, t.caixa[2], 1546), LEGENDA) for t in _queimada()]
    feito = arranjar(_telas(8), VISUAL, baixa, [])
    assert all(caixa[3] <= lugar.BASE_LIVRE + 2 for caixa in _caixas(feito))


def test_desviar_deixa_as_duas_e_original_deixa_so_a_de_antes():
    longe = arranjar(_telas(8), Visual(legenda="caixa", altura=1240, queimada=DESVIAR), _queimada(), [])
    assert not longe.coberturas and all(not encosta(c, t.caixa, 20) for c, t in zip(_caixas(longe), _queimada()))
    so_ela = arranjar(_telas(12), Visual(legenda="caixa", altura=1240, queimada=ORIGINAL), _queimada(), [])
    assert [c.inicio for c in so_ela.telas] == [8.0, 9.0, 10.0, 11.0] and not so_ela.coberturas
    assert VISUAL.queimada == COBRIR and longe.alertas != so_ela.alertas


def test_a_cobertura_nao_abre_na_troca_de_frase():
    com_falha = [t for t in _queimada() if t.inicio != 3.0]  # o modelo não viu uma frase
    faixas = coberturas(com_falha, [])
    assert [(f.inicio, f.fim) for f in faixas] == [(0.0, 8.0)]


# --- no vídeo -----------------------------------------------------------------------------------------------------


def test_a_faixa_coberta_nao_se_le_e_o_resto_da_imagem_nao_muda(tmp_path):
    fonte = ImageFont.truetype(str(FONTES / legenda_animada.INTER.arquivo), 80)
    imagem = Image.new("RGB", (1080, 1920), (70, 110, 90))
    desenho = ImageDraw.Draw(imagem)
    desenho.text((540, 1300), "Es más difícil siendo", font=fonte, fill="white", anchor="mm")
    desenho.text((540, 700), "logo", font=fonte, fill="white", anchor="mm")
    imagem.save(tmp_path / "fundo.png")
    x0, y0, x1, y1 = 100, 1230, 980, 1370
    lugar.escrever_mascara([NaTela(0.0, 0.5, (x0, y0, x1, y1), LEGENDA)], tmp_path / "cobertura.ass")
    filtros = ["[0:v]fps=30,format=yuv420p[e]", *lugar.filtro_da_cobertura("e", "s", "cobertura.ass", 1.0)]
    executar_ffmpeg(["-y", "-loop", "1", "-t", "1", "-i", "fundo.png", "-filter_complex", ";".join(filtros), "-map", "[s]", "q%02d.png"], tmp_path)
    quadros = sorted(tmp_path.glob("q*.png"))
    assert len(quadros) == 30
    coberto, livre = (np.asarray(Image.open(quadros[k]).convert("L")).astype(int) for k in (5, 25))
    faixa = np.s_[y0 + 12:y1 - 12, x0 + 12:x1 - 12]
    assert livre[faixa].max() > 240 and coberto[faixa].max() < 125  # nem sombra das letras brancas
    assert np.abs(np.diff(coberto[faixa], axis=1)).max() <= 6  # nem o desenho delas
    assert np.abs(coberto[600:800] - livre[600:800]).max() <= 4


@pytest.mark.parametrize("legenda", ["caixa", "fixa"])
def test_cada_tela_e_desenhada_na_altura_dela(tmp_path, legenda):
    from esteira.legenda import escrever_ass

    visual, telas = Visual(legenda=legenda, altura=1240), _telas(2, ("bom dia",))
    if visual.nova:
        legenda_animada.escrever(telas, tmp_path / "l.ass", visual, alturas=[1240, 900])
    else:
        escrever_ass(telas, tmp_path / "l.ass", "fixa", altura=[1240, 900])
    for fonte in legenda_animada.arquivos_de_fonte(visual):
        shutil.copy(fonte, tmp_path)
    topos = []
    for k, t in enumerate((0.5, 1.5)):
        executar_ffmpeg(["-y", "-f", "lavfi", "-i", "color=0x404040:s=1080x1920:r=30:d=2,format=yuv420p", "-vf", "ass=l.ass:fontsdir=.",
                         "-ss", str(t), "-frames:v", "1", f"{k}.png"], tmp_path)
        topos.append(np.nonzero(np.asarray(Image.open(tmp_path / f"{k}.png").convert("L")) > 200)[0].min())
    assert topos[0] - topos[1] == pytest.approx(340, abs=2)
