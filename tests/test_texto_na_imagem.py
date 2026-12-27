"""O texto que já vem na imagem do episódio: o que é legenda, o que é tarja, o que é logotipo e o que não é texto colado."""

import json

import pytest
from PIL import Image, ImageDraw, ImageFont

from esteira import texto_na_imagem as texto
from esteira.caminhos import FONTES
from esteira.midia import executar_ffmpeg
from esteira.texto_na_imagem import LEGENDA, MARCA, TARJA, Area, areas, areas_em


def _centrada(largura, y=0.8, altura=0.05, centro=0.5):
    return centro - largura / 2, y, centro + largura / 2, y + altura


def _tipos(achadas):
    return sorted({a.tipo for a in achadas})


FRASES = [0.30, 0.52, 0.41, 0.66, 0.35, 0.58, 0.47, 0.25]


def test_frases_que_mudam_no_mesmo_lugar_sao_legenda():
    quadros = [(100.0 + t, [_centrada(FRASES[t // 2 % len(FRASES)])]) for t in range(16)]
    achadas = areas(quadros)
    assert _tipos(achadas) == [LEGENDA] and len(achadas) == 8
    assert areas_em(achadas, 102.0)[0].caixa == pytest.approx(_centrada(0.52))  # a frase daquele instante
    assert all(areas_em(achadas, 100 + t / 4) for t in range(60))  # sem buraco entre uma frase e a outra


def test_legenda_de_duas_linhas_e_a_presa_na_margem():
    quadros = []
    for t in range(16):
        largura = FRASES[t // 2 % len(FRASES)]
        quadros.append((float(t), [(0.08, 0.72, 0.08 + largura, 0.77), (0.08, 0.79, 0.08 + FRASES[(t // 2 + 3) % 8], 0.84)]))
    achadas = areas(quadros)
    assert _tipos(achadas) == [LEGENDA]
    assert len(areas_em(achadas, 5.0)) == 2


def test_logotipo_o_tempo_todo_e_tarja_por_alguns_segundos():
    logo, nome = (0.8, 0.05, 0.95, 0.12), (0.05, 0.6, 0.35, 0.66)
    quadros = [(float(t), [logo] + ([nome] if 10 <= t < 16 else [])) for t in range(40)]
    achadas = areas(quadros)
    assert [(a.tipo, a.caixa) for a in achadas] == [(MARCA, logo), (TARJA, nome)]
    tarja = achadas[1]
    assert tarja.inicio == pytest.approx(9.5) and tarja.fim == pytest.approx(15.5)  # um passo de incerteza, metade de cada lado
    assert areas_em(achadas, 5.0) == [achadas[0]] and areas_em(achadas, 12.0) == achadas


def test_a_marca_que_o_modelo_perde_num_quadro_continua_uma_so():
    logo = (0.8, 0.05, 0.95, 0.12)
    quadros = [(float(t), [] if t in (4, 9, 10) else [logo]) for t in range(20)]
    achadas = areas(quadros)
    assert [a.tipo for a in achadas] == [MARCA] and (achadas[0].inicio, achadas[0].fim) == (-0.5, 19.5)


def test_o_que_se_mexe_com_a_pessoa_ou_passa_num_quadro_nao_e_texto_colado():
    """O chapéu estampado do vídeo 07 e o colar do 08: o modelo os toma por letras."""
    chapeu = [(float(t), [(0.4 + 0.02 * (t % 5), 0.2 + 0.015 * (t % 3), 0.5 + 0.02 * (t % 5), 0.26 + 0.015 * (t % 3))]) for t in range(30)]
    assert areas(chapeu) == []
    assert areas([(float(t), [(0.4, 0.5, 0.5, 0.55)] if t in (7, 20) else []) for t in range(30)]) == []
    assert areas([]) == []


def test_slide_com_linhas_paradas_nao_vira_legenda():
    linhas = [(0.05, 0.2 + 0.08 * k, 0.05 + w, 0.25 + 0.08 * k) for k, w in enumerate((0.3, 0.42, 0.36, 0.5))]
    assert _tipos(areas([(float(t), linhas) for t in range(20)])) == [MARCA]


def test_ler_guarda_e_nao_olha_de_novo(tmp_path, monkeypatch):
    logo, vezes = (0.8, 0.05, 0.95, 0.12), []

    def olhar(video, inicio, fim, detector=None, passo=texto.PASSO):
        vezes.append((inicio, fim))
        return [(inicio + t, [logo]) for t in range(int(fim - inicio))]

    monkeypatch.setattr(texto, "olhar", olhar)
    monkeypatch.setattr(texto, "ha_modelo", lambda: True)
    primeira = texto.ler(tmp_path / "v.mp4", 10.0, 20.0, tmp_path)
    assert texto.ler(tmp_path / "v.mp4", 10.0, 20.0, tmp_path) == primeira and len(vezes) == 1
    assert isinstance(primeira[0], Area) and json.loads((tmp_path / texto.ARQUIVO).read_text("utf-8"))["inicio"] == 10.0
    texto.ler(tmp_path / "v.mp4", 10.0, 21.0, tmp_path)  # o corte mudou de tamanho
    assert len(vezes) == 2
    (tmp_path / texto.ARQUIVO).write_text("{", "utf-8")
    assert texto.ler(tmp_path / "v.mp4", 10.0, 20.0, tmp_path) == primeira


def _entrevista_legendada(pasta, segundos=12):
    """Um vídeo deitado com um logotipo no alto e uma legenda queimada que muda a cada 2 s."""
    frases = ["Es más difícil", "siendo mujer en el diseño", "porque les cuesta", "que confíen en nosotras", "sí", "y en tu portafolio"]
    letra, miuda = (ImageFont.truetype(str(FONTES / "Inter-SemiBold.ttf"), n) for n in (62, 44))
    lista = []
    for k in range(segundos // 2):
        quadro = Image.new("RGB", (1280, 720), (70, 100, 120))
        desenho = ImageDraw.Draw(quadro)
        for n in range(9):  # alguma coisa atrás, para não ser um fundo liso
            desenho.ellipse((n * 150 - 40, 180 + 30 * (n % 3), n * 150 + 60, 330 + 30 * (n % 3)), fill=(60 + 12 * n, 90, 140 - 9 * n))
        desenho.text((1130, 60), "MUSEO", font=miuda, fill="white", anchor="mm")
        desenho.text((640, 610), frases[k % len(frases)], font=letra, fill="white", anchor="mm", stroke_width=3, stroke_fill="black")
        quadro.save(pasta / f"f{k}.png")
        lista += [f"file f{k}.png", "duration 2"]
    (pasta / "lista.txt").write_text("\n".join([*lista, lista[-2]]), "utf-8")
    executar_ffmpeg(["-y", "-f", "concat", "-i", "lista.txt", "-f", "lavfi", "-i", f"sine=frequency=220:duration={segundos}", "-vf",
                     "fps=30,format=yuv420p", "-t", str(segundos), "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "v.mp4"], pasta)
    return pasta / "v.mp4"


@pytest.mark.skipif(not texto.ha_modelo(), reason="o modelo de texto não está em modelos/")
def test_do_video_ao_corte_a_legenda_queimada_some_e_o_logotipo_fica(tmp_path, monkeypatch):
    from esteira import config, render
    from esteira.aparencia import resolver
    from esteira.conferencia_visual import como_foi_montado, julgar_textos, vistas
    from esteira.modelos import Cue
    from esteira.planos import Plano
    from esteira.quadro import Fonte
    from esteira.receita import Receita

    video = _entrevista_legendada(tmp_path)
    ajustes = config.Config(legenda_estilo="caixa", legenda_altura=1240)
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    (tmp_path / "trabalho").mkdir()
    # Cada tela tem um segundo inteiro no meio dela: é nele que o corte pronto é olhado.
    telas = [Cue(max(0.0, t - 0.5), min(12.0, t + 0.5), ["la nueva", "leyenda"], originais=["la", "nueva", "leyenda"], medida="caixa-100")
             for t in range(13)]
    planos = [Plano(0.0, 12.0, divisao=[{"quadro": "inteiro", "area": [0.0, 0.0, 1.0, 1.0]}])]
    receita = Receita([(0.0, 12.0)], planos, telas, encerramento=False)
    alertas = render.renderizar_final(receita, video, None, tmp_path, tmp_path / "corte.mp4")
    assert any("já vinha com legenda" in a for a in alertas)
    guardadas = texto.guardadas(tmp_path / "trabalho", 0.0, 12.0)
    assert _tipos(guardadas) == [LEGENDA, MARCA] and all(a.tipo != LEGENDA or a.y0 > 0.75 for a in guardadas)

    visual, fonte, segmentos = resolver(ajustes), Fonte(1280, 720), [(0.0, 12.0, planos[0])]
    arranjo = como_foi_montado(receita, visual, "es", [], [], segmentos, lambda: fonte, tmp_path)
    vistos = vistas(receita, visual, "es", [], [], arranjo)
    lidos = texto.olhar(tmp_path / "corte.mp4", 0.0, 12.0)
    assert julgar_textos(lidos, vistos)[0].estado == "ok"
    marca = next(t for t in arranjo.textos if t.tipo == MARCA)
    no_alto = [r for _, regioes in lidos for r in regioes if r[3] * 1920 < marca.caixa[3] + 40]
    assert len(no_alto) >= 10  # o logotipo continua à vista
    # E o mesmo corte com a legenda no lugar de sempre, por cima da queimada, reprova.
    monkeypatch.setattr(render.lugar_da_legenda, "do_corte", lambda telas, visual, *a, **k: render.lugar_da_legenda.Arranjo(
        list(telas), [round(arranjo.coberturas[0].caixa[1]) - 20] * len(telas), [], [], []))
    render.renderizar_final(receita, video, None, tmp_path, tmp_path / "ruim.mp4")
    por_cima = vistas(receita, visual, "es", [], [], render.lugar_da_legenda.do_corte(telas, visual))
    assert julgar_textos(texto.olhar(tmp_path / "ruim.mp4", 0.0, 12.0), por_cima)[0].estado == "falha"


def test_sem_o_modelo_ninguem_sabe(tmp_path, monkeypatch):
    monkeypatch.setattr(texto, "ha_modelo", lambda: False)
    assert texto.ler(tmp_path / "v.mp4", 0.0, 5.0, tmp_path) is None
    assert not (tmp_path / texto.ARQUIVO).exists()
