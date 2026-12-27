"""O cartão do gancho: o desenho, o lugar livre de rosto e a entrada e a saída, medidos em quadros do corte pronto."""

import dataclasses

import pytest
from PIL import Image, ImageDraw, ImageFont

from esteira import cartao, config, gancho, render
from esteira.aparencia import Visual, contraste, cor_do_texto
from esteira.midia import executar_ffmpeg
from esteira.modelos import Cue
from esteira.receita import ImagemNoVideo, Receita, ler_receita, gravar_receita
from tests.auxiliares import gerar_video_teste

TEXTO = "Por que mais mulheres estão abrindo empresa?"


def _canal(monkeypatch, **campos):
    ajustes = config.Config(**campos, escritas=frozenset(campos))
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    return ajustes


@pytest.mark.parametrize("estilo", ["bloco", "papel", "vidro"])
@pytest.mark.parametrize("texto", [TEXTO, "Sim.", "x" * 24 + " " + "y" * 24, "ÀS VEZES É SÓ ISSO, NÃO É? ENTÃO ME DIZ JÁ O QUE HÁ ALI"])
def test_o_cartao_cabe_na_largura_e_na_altura_do_lugar_dele(estilo, texto):
    imagem = cartao.desenhar_gancho(texto, estilo, "#7C3AED", gancho.LARGURA_NO_ALTO, "pt")
    folga = 2 * cartao.FOLGA_DA_SOMBRA
    assert imagem.width - folga <= gancho.LARGURA_NO_ALTO + 12
    assert imagem.height - folga <= gancho.BASE - gancho.TOPO + 30


def test_o_gancho_quebra_em_duas_linhas_parecidas_e_nao_depois_de_artigo():
    fonte = ImageFont.truetype(str(cartao.FONTES / "Montserrat-ExtraBold.ttf"), 60)
    linhas = cartao.linhas_do_gancho("O negócio que nasceu de uma ideia", fonte, 800, "pt")
    assert linhas == ["O negócio que", "nasceu de uma ideia"]
    assert cartao.linhas_do_gancho("palavra " * 12, fonte, 500, "pt") is None
    assert cartao.texto_do_gancho(" Ela  mudou tudo. ") == "Ela mudou tudo"
    assert cartao.texto_do_gancho("E agora?") == "E agora?"


@pytest.mark.parametrize("cor", ["#FFE500", "#7C3AED", "#EF4444", "#101010"])
def test_o_texto_do_bloco_se_le_na_cor_do_canal(cor):
    imagem = cartao.desenhar_gancho("Olha isso", "bloco", cor, 900, "pt").convert("RGBA")
    cores = {p[:3] for p in imagem.get_flattened_data() if p[3] == 255}
    escrita = tuple(int(cor_do_texto(cor)[i:i + 2], 16) for i in (1, 3, 5))
    assert escrita in cores and contraste(escrita, cor) >= 4.5


# --- lugar -------------------------------------------------------------------------------------------------------


def test_sem_rosto_no_caminho_fica_no_alto():
    y = gancho.lugar(800, 190, [(300, 600, 700, 1000)])
    assert gancho.TOPO <= y and y + 190 <= gancho.BASE


def test_nunca_por_cima_de_um_rosto():
    rosto = (250, 180, 800, 860)
    assert gancho.lugar(800, 190, [rosto]) is None
    y = gancho.lugar(680, 190, [rosto], topo_da_legenda=1240)
    assert y >= rosto[3] + gancho.FOLGA_DO_ROSTO and y + 190 < 1240
    assert gancho.lugar(680, 190, [(100, 100, 1000, 1240)], topo_da_legenda=1240) is None


def test_na_tela_dividida_com_rosto_no_alto_nao_ha_cartao(tmp_path):
    visual = Visual(gancho=True, altura=1240)
    assert gancho.preparar(TEXTO, visual, "pt", [(300, 200, 700, 700)], True, 10.0, tmp_path / "g.png") is None
    assert gancho.preparar(TEXTO, visual, "pt", [(300, 200, 700, 700)], False, 10.0, tmp_path / "g.png").y > 700


# --- no corte pronto ---------------------------------------------------------------------------------------------


def _quadro(video, t, destino):
    executar_ffmpeg(["-y", "-ss", f"{t}", "-i", str(video), "-frames:v", "1", str(destino)])
    return Image.open(destino).convert("RGB")


def _amarelos(quadro):
    """A caixa do cartão amarelo na parte de cima da tela."""
    mascara = Image.new("L", quadro.size, 0)
    dados = [255 if r > 200 and g > 180 and b < 110 else 0 for r, g, b in quadro.get_flattened_data()]
    mascara.putdata(dados)
    return mascara.crop((0, 0, 1080, 760)).getbbox()


@pytest.fixture(scope="module")
def cenario(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("Meu Canal (teste)")
    return pasta, gerar_video_teste(pasta / "origem.mp4", 5)


def _cinza(pasta, segundos=5):
    video = pasta / "cinza.mp4"
    if not video.exists():
        executar_ffmpeg(["-y", "-f", "lavfi", "-i", f"color=0x506070:s=1280x720:r=30:d={segundos}", "-f", "lavfi", "-i",
                         f"sine=frequency=300:duration={segundos}", "-shortest", "-pix_fmt", "yuv420p", str(video)])
    return video


def test_o_cartao_entra_fica_e_sai(monkeypatch, cenario):
    pasta, _ = cenario
    _canal(monkeypatch, visual_estilo="impacto", cor="#FFE500")
    monkeypatch.setattr(gancho, "rostos_do_comeco", lambda *a, **k: [])
    receita = Receita([(0.0, 5.0)], [], [Cue(3.5, 4.5, ["olá"])], encerramento=False, gancho=TEXTO)
    saida = pasta / "com.mp4"
    render.renderizar_final(receita, _cinza(pasta), None, pasta, saida)
    primeiro = _amarelos(_quadro(saida, 0.0, pasta / "a.png"))
    parado = _amarelos(_quadro(saida, 1.5, pasta / "b.png"))
    assert primeiro is None or primeiro[1] < parado[1]
    assert gancho.TOPO - 4 <= parado[1] and parado[3] <= gancho.BASE + 4
    assert abs((parado[0] + parado[2]) / 2 - 540) <= 4
    assert _amarelos(_quadro(saida, gancho.DURACAO + 0.05, pasta / "c.png")) is None
    assert not (pasta / ".legenda_tmp").exists()


def test_rosto_sem_espaco_vira_aviso_e_o_corte_sai(monkeypatch, cenario):
    pasta, _ = cenario
    _canal(monkeypatch, visual_estilo="impacto", cor="#FFE500")
    monkeypatch.setattr(gancho, "rostos_do_comeco", lambda *a, **k: [(0, 100, 1080, 1300)])
    receita = Receita([(0.0, 3.0)], [], [Cue(0.0, 1.0, ["olá"])], encerramento=False, gancho=TEXTO)
    alertas = render.renderizar_final(receita, _cinza(pasta), None, pasta, pasta / "sem.mp4")
    assert gancho.SEM_LUGAR in alertas
    assert _amarelos(_quadro(pasta / "sem.mp4", 1.0, pasta / "d.png")) is None


def test_os_rostos_sao_procurados_no_quadro_ja_enquadrado(monkeypatch, cenario):
    pasta, origem = cenario
    vistos = []

    def ler(quadros):
        vistos.extend(Image.open(q).size for q in quadros)
        return []

    monkeypatch.setattr(gancho.rostos_do_comeco, "__defaults__", (ler,))
    _canal(monkeypatch, visual_estilo="podcast")
    receita = Receita([(0.0, 5.0)], [], [Cue(0.0, 1.0, ["olá"])], encerramento=False, gancho=TEXTO)
    render.renderizar_final(receita, origem, None, pasta, pasta / "r.mp4")
    assert vistos == [(540, 960)] * 3


def test_le_rostos_em_pixels_da_tela(tmp_path):
    Image.new("RGB", (540, 960)).save(tmp_path / "q.png")
    caixas = gancho.rostos_nos_quadros([tmp_path / "q.png"], lambda quadro: [((100.0, 200.0, 50.0, 60.0), 0.9, [])])
    assert caixas == [(200.0, 400.0, 300.0, 520.0)]


def test_canal_antigo_nao_ganha_cartao_nem_com_gancho_gravado(monkeypatch, cenario):
    pasta, _ = cenario
    _canal(monkeypatch)
    guardados = []
    monkeypatch.setattr(render, "_codificar", lambda args, *a, **k: guardados.append(args))
    cues = [Cue(0.0, 1.0, ["olá"])]
    for texto in ("", TEXTO):
        render.renderizar_final(Receita([(0.0, 3.0)], [], cues, encerramento=False, gancho=texto), _cinza(pasta), None, pasta, pasta / "y.mp4")
    assert guardados[0] == guardados[1]


def test_a_receita_so_guarda_o_que_existe(tmp_path):
    receita = Receita([(0.0, 3.0)], [], [Cue(0.0, 1.0, ["olá"])])
    gravar_receita(tmp_path, receita)
    texto = (tmp_path / "montagem.json").read_text("utf-8")
    assert not any(campo in texto for campo in ('"gancho"', '"visual"', '"originais"', '"vozes"'))
    cheia = dataclasses.replace(receita, gancho=TEXTO, visual={"estilo": "podcast", "gancho_texto": "outro"})
    gravar_receita(tmp_path, cheia)
    assert ler_receita(tmp_path) == cheia


def test_o_texto_pedido_para_o_corte_vale_mais_e_da_para_desligar(monkeypatch):
    receita = Receita([(0.0, 3.0)], [], [], gancho="do julgamento", visual={"gancho_texto": "do dono"})
    assert render.gancho_do_corte(receita, Visual(gancho=True)) == "do dono"
    assert render.gancho_do_corte(receita, Visual(gancho=False)) == ""


# --- legenda por cima das imagens ----------------------------------------------------------------------------------


def _pagina(caminho, com_texto):
    imagem = Image.new("RGB", (1080, 1920), "#F0EEE6")
    if com_texto:
        desenho = ImageDraw.Draw(imagem)
        for y in range(0, 1920, 36):
            desenho.text((10, y), "o programa recebe inscrições até sexta e atende quem quer " * 2, fill="#222222", font=ImageFont.load_default(26))
    imagem.save(caminho)
    return caminho


@pytest.mark.parametrize("com_texto", [False, True])
def test_a_legenda_continua_por_cima_da_foto_e_se_le(monkeypatch, cenario, com_texto):
    pasta, _ = cenario
    _canal(monkeypatch, visual_estilo="sobrio")
    _pagina(pasta / "pagina.jpg", com_texto)
    cue = Cue(0.0, 3.0, ["muito minimalismo"], palavras=[[0.0, 1.5], [1.5, 3.0]], originais=["Muito", "minimalismo."])
    render.renderizar_final(Receita([(0.0, 3.0)], [], [cue], encerramento=False), _cinza(pasta), None, pasta, pasta / "f.mp4",
                            imagens=[ImagemNoVideo(0.5, 2.5, "pagina.jpg")])
    quadro = _quadro(pasta / "f.mp4", 1.5, pasta / "f.png").convert("L")
    assert quadro.getpixel((540, 300)) > 200  # a foto está na tela
    faixa = quadro.crop((250, 1255, 830, 1310))
    letras = sum(1 for v in faixa.get_flattened_data() if v > 245)
    escuros = sum(1 for v in faixa.get_flattened_data() if v < 110)
    assert letras > 3000 and escuros > 4000
    if com_texto:  # atrás da legenda, a mancha apaga o texto da página
        beira = quadro.crop((360, 1236, 720, 1246))
        assert max(beira.get_flattened_data()) < 90


def test_canal_antigo_continua_sem_legenda_na_foto(monkeypatch, cenario):
    pasta, _ = cenario
    _canal(monkeypatch)
    _pagina(pasta / "lisa.jpg", False)
    cue = Cue(0.0, 3.0, ["olá Brasil"])
    render.renderizar_final(Receita([(0.0, 3.0)], [], [cue], encerramento=False), _cinza(pasta), None, pasta, pasta / "v.mp4",
                            imagens=[ImagemNoVideo(0.2, 2.8, "lisa.jpg")])
    faixa = _quadro(pasta / "v.mp4", 1.5, pasta / "v.png").convert("L").crop((200, 1530, 880, 1640))
    assert min(faixa.get_flattened_data()) > 200


def test_a_cor_da_legenda_e_a_do_canal(monkeypatch, cenario):
    """O libass supõe a matriz BT.601 num vídeo BT.709 e puxa a cor para o azul, se o .ass não disser nada."""
    pasta, _ = cenario
    _canal(monkeypatch, visual_estilo="podcast", cor="#22D3EE")
    cue = Cue(0.0, 2.0, ["olá"], palavras=[[0.0, 2.0]], originais=["olá"])
    grafo = "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"
    executar_ffmpeg(["-y", "-i", str(_cinza(pasta)), "-vf", grafo, "-t", "2", str(pasta / "hd.mp4")])
    render.renderizar_final(Receita([(0.0, 2.0)], [], [cue], encerramento=False), pasta / "hd.mp4", None, pasta, pasta / "h.mp4")
    cores = _quadro(pasta / "h.mp4", 1.0, pasta / "h.png").crop((300, 1240, 780, 1330)).getcolors(200000)
    comum = max((c for c in cores if c[1][2] > 200 and c[1][0] < 90), key=lambda c: c[0])[1]
    assert all(abs(a - b) <= 6 for a, b in zip(comum, (0x22, 0xD3, 0xEE)))
