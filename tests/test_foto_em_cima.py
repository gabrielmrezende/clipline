"""`[imagens] disposicao = "dividida"`: a foto em cima, quem fala embaixo e a legenda na emenda."""

import dataclasses
import json
import os

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from esteira import config, foto_em_cima
from esteira.cartao import gerar_cartao
from esteira.dividida import intervalos_na_saida
from esteira.enquadrar import Rosto
from esteira.foto_em_cima import DIVIDIDA, abrir_espaco, com_a_legenda, compor, miolo
from esteira.imagens import preparar_foto
from esteira.imagens_no_video import _assinatura
from esteira.midia import executar_ffmpeg
from esteira.modelos import Cue
from esteira.na_tela import janelas, onde_aparece
from esteira.planos import Plano
from esteira.quadro import ALTURA_DE_CIMA, Fonte, Olhar, disposicao, plano_de_dois, plano_de_um, plano_em_pe, plano_inteiro
from esteira.receita import ImagemNoVideo, Receita
from esteira.render import renderizar_final

HD = Fonte(1280, 720)
VERDE, ROXO, AZUL = (20, 200, 60), (170, 40, 190), (30, 60, 200)
ANA = Rosto("P1", 0.4, 0.36, 0.13, 0.3)


def foto_de(largura, altura, tmp_path, marcas=()):
    """Uma foto com textura e cantos marcados, como a esteira a grava depois de baixar."""
    rng = np.random.default_rng(5)
    base = Image.fromarray(rng.integers(60, 190, (altura // 8, largura // 8, 3), dtype=np.uint8)).resize((largura, altura))
    desenho = ImageDraw.Draw(base)
    for (x, y, lado), cor in marcas:
        desenho.rectangle([x * largura - lado, y * altura - lado, x * largura + lado, y * altura + lado], fill=cor)
    base.save(tmp_path / "baixada.png")
    return preparar_foto(tmp_path / "baixada.png", tmp_path / "foto.jpg")


def tem_cor(imagem, cor, folga=70):
    return bool((np.abs(np.asarray(imagem).astype(int) - np.array(cor)).sum(axis=2) < folga).sum() > 200)


# --- a foto ---


@pytest.mark.parametrize("largura, altura", [(1600, 900), (1500, 1000), (1200, 1200), (1200, 900)])
def test_miolo_acha_a_foto_dentro_do_arquivo_vertical(tmp_path, largura, altura):
    achada = miolo(Image.open(foto_de(largura, altura, tmp_path)))
    assert achada.width == 1080 and achada.height == pytest.approx(1080 * altura / largura, abs=4)


def test_miolo_com_ceu_liso_nas_bordas(tmp_path):
    foto = Image.new("RGB", (1600, 900), (120, 170, 230))
    desenho = ImageDraw.Draw(foto)
    for x in range(0, 1600, 20):
        desenho.rectangle([x, 380, x + 9, 560], fill=(40, 40, 40))
    foto.save(tmp_path / "a.png")
    achada = miolo(Image.open(preparar_foto(tmp_path / "a.png", tmp_path / "foto.jpg")))
    assert achada.height == 608  # o céu é igual ao desfoque: vale a proporção comum mais próxima, sem cortar o assunto


def test_foto_vertical_ja_era_a_tela_inteira(tmp_path):
    assert miolo(Image.open(foto_de(900, 1600, tmp_path))).size == (1080, 1920)


def test_foto_comum_cobre_a_parte_de_cima(tmp_path):
    arquivo = foto_de(1500, 1000, tmp_path, [((0.5, 0.5, 60), VERDE)])
    quadro = Image.open(compor(arquivo, "foto", tmp_path / "s.png", lambda f: []))
    assert quadro.size == (2160, 1768) and tem_cor(quadro, VERDE)
    bordas = np.asarray(quadro.convert("L")).astype(int)
    assert np.abs(np.diff(bordas[:, :200], axis=0)).mean() > 0.8  # nítida até a borda: não há desfoque dos lados


@pytest.mark.parametrize("largura, altura", [(900, 1600), (900, 1350), (2000, 800)])
def test_foto_que_perderia_demais_entra_inteira(tmp_path, largura, altura):
    cantos = [((0.12, 0.12, 40), VERDE), ((0.88, 0.88, 40), ROXO)]
    quadro = Image.open(compor(foto_de(largura, altura, tmp_path, cantos), "foto", tmp_path / "s.png", lambda f: []))
    if altura / largura < 1.5:  # a vertical mais alta já tinha sido ajustada à tela 9:16 ao baixar
        assert tem_cor(quadro, VERDE) and tem_cor(quadro, ROXO)
    lado = np.asarray(quadro.convert("L")).astype(int)
    fora = lado[:, :60] if altura > largura else lado[:60, :]
    assert np.abs(np.diff(fora, axis=1)).mean() < 1.5  # em volta, só o desfoque


def test_rosto_na_ponta_da_foto_nao_e_cortado(tmp_path):
    arquivo = foto_de(1600, 900, tmp_path, [((0.08, 0.4, 50), VERDE)])
    quadro = Image.open(compor(arquivo, "foto", tmp_path / "s.png", lambda f: [(0.03, 0.3, 0.13, 0.5)]))
    assert tem_cor(quadro, VERDE)
    dois = Image.open(compor(foto_de(1600, 900, tmp_path, [((0.05, 0.4, 40), VERDE), ((0.95, 0.4, 40), ROXO)]), "foto",
                             tmp_path / "d.png", lambda f: [(0.02, 0.3, 0.08, 0.5), (0.92, 0.3, 0.98, 0.5)]))
    assert tem_cor(dois, VERDE) and tem_cor(dois, ROXO)


def _foto_baixada(largura, altura, tmp_path, marcas):
    foto_de(largura, altura, tmp_path, marcas)
    return tmp_path / "baixada.png"


def _cobre_tudo(quadro):
    bordas = np.asarray(quadro.convert("L")).astype(int)
    return min(np.abs(np.diff(b, axis=0)).mean() for b in (bordas[:, :100], bordas[:, -100:])) > 0.8


@pytest.mark.parametrize("largura, altura, x, y", [
    (1000, 1500, 0.2, 0.88), (900, 1600, 0.5, 0.1), (1920, 1080, 0.95, 0.5), (2400, 1000, 0.1, 0.3),
])
def test_o_corte_segue_o_que_importa_na_foto(tmp_path, largura, altura, x, y):
    """Uma foto em pé virava uma tira no meio do desfoque: sabendo onde está o assunto, ela cobre a parte de cima."""
    foto = _foto_baixada(largura, altura, tmp_path, [((x, y, 30), VERDE)])
    onde = [max(0, x - 0.08), max(0, y - 0.08), min(1, x + 0.08), min(1, y + 0.08)]
    quadro = Image.open(compor(foto, "foto", tmp_path / "s.png", lambda f: [], onde=onde))
    assert _cobre_tudo(quadro) and tem_cor(quadro, VERDE)


def test_o_texto_que_nao_cabe_no_corte_mostra_a_foto_inteira(tmp_path):
    """Caso de verdade: uma placa larga ficava com as letras das pontas de fora."""
    foto = _foto_baixada(1600, 900, tmp_path, [((0.05, 0.5, 40), VERDE), ((0.95, 0.5, 40), ROXO)])
    quadro = Image.open(compor(foto, "foto", tmp_path / "s.png", lambda f: [], onde=[0.02, 0.4, 0.98, 0.6]))
    assert tem_cor(quadro, VERDE) and tem_cor(quadro, ROXO)


@pytest.mark.parametrize("largura, altura, onde, dentro, fora", [
    (900, 1600, [0.2, 0.1, 0.8, 0.7], (0.5, 0.15), (0.5, 0.97)), (2400, 1000, [0.1, 0.2, 0.75, 0.8], (0.15, 0.5), (0.97, 0.5)),
])
def test_o_assunto_que_nao_cobre_a_tela_entra_o_maior_possivel(tmp_path, largura, altura, onde, dentro, fora):
    """Caso de verdade: a torre inteira, mas pequena, no meio de uma foto em pé com chão e céu sobrando."""
    vermelho = (255, 0, 0)  # não existe na textura da foto
    foto = _foto_baixada(largura, altura, tmp_path, [((*dentro, 30), VERDE), ((*fora, 20), vermelho)])
    quadro = Image.open(compor(foto, "foto", tmp_path / "s.png", lambda f: [], onde=onde))
    assert tem_cor(quadro, VERDE) and not tem_cor(quadro, vermelho)


def test_o_assunto_quase_do_tamanho_da_tela_nao_deixa_um_fio_de_desfoque(tmp_path):
    """Caso de verdade: um globo pouco mais largo que a parte de cima ficou com 26 px de desfoque em cima e embaixo."""
    foto = _foto_baixada(1600, 900, tmp_path, [((0.19, 0.5, 30), VERDE), ((0.81, 0.5, 30), ROXO)])
    quadro = Image.open(compor(foto, "foto", tmp_path / "s.png", lambda f: [], onde=[0.15, 0.1, 0.85, 0.9]))
    assert _cobre_tudo(quadro) and tem_cor(quadro, VERDE) and tem_cor(quadro, ROXO)


def test_o_rosto_perto_do_assunto_entra_junto_se_couber(tmp_path):
    foto = _foto_baixada(1600, 900, tmp_path, [((0.6, 0.5, 40), VERDE), ((0.2, 0.3, 40), ROXO)])
    rosto = [(0.17, 0.2, 0.23, 0.4)]
    quadro = Image.open(compor(foto, "foto", tmp_path / "s.png", lambda f: rosto, onde=[0.5, 0.4, 0.7, 0.6]))
    assert tem_cor(quadro, VERDE) and tem_cor(quadro, ROXO)
    longe = Image.open(compor(foto, "foto", tmp_path / "l.png", lambda f: rosto, onde=[0.5, 0.4, 0.98, 0.6]))
    assert tem_cor(longe, VERDE) and _cobre_tudo(longe)  # os dois não cabem: vale o que quem escolheu marcou


def test_a_foto_do_corte_vem_do_arquivo_baixado_enquanto_ele_e_o_mesmo(tmp_path):
    sugeridas, baixadas = tmp_path / "imagens-sugeridas", tmp_path / "trabalho" / "fotos"
    sugeridas.mkdir()
    baixadas.mkdir(parents=True)
    Image.new("RGB", (1080, 1920), ROXO).save(sugeridas / "foto.jpg")
    Image.new("RGB", (1500, 1000), VERDE).save(baixadas / "a.jpg")
    agora = (sugeridas / "foto.jpg").stat().st_mtime_ns
    os.utime(baixadas / "a.jpg", ns=(agora, agora))
    imagem = _imagem(1, 3, original="trabalho/fotos/a.jpg", modificado_ns=agora)
    assert tem_cor(Image.open(foto_em_cima.da_imagem(tmp_path, imagem, tmp_path / "s.png")), VERDE)
    trocada = dataclasses.replace(imagem, modificado_ns=agora + 1)  # o dono pôs outra foto no lugar, com o mesmo nome
    assert tem_cor(Image.open(foto_em_cima.da_imagem(tmp_path, trocada, tmp_path / "t.png")), ROXO)
    antiga = dataclasses.replace(imagem, original="")  # corte de antes de a foto baixada ser guardada
    assert tem_cor(Image.open(foto_em_cima.da_imagem(tmp_path, antiga, tmp_path / "u.png")), ROXO)


def test_a_previa_mostra_a_tela_do_corte_e_nao_a_foto_em_tela_cheia(tmp_path):
    foto = _foto_baixada(1500, 1000, tmp_path, [((0.5, 0.5, 60), VERDE)])
    tela = Image.open(foto_em_cima.previa(foto, tmp_path / "p.jpg"))
    assert tela.size == (1080, 1920)
    assert tem_cor(tela.crop((0, 0, 1080, ALTURA_DE_CIMA)), VERDE)
    assert not tem_cor(tela.crop((0, ALTURA_DE_CIMA, 1080, 1920)), VERDE)


def test_cartao_de_noticia_mostra_a_manchete_inteira(tmp_path):
    manchete = "Agência espacial anuncia nova turma de astronautas depois de seis anos sem seleção aberta ao público"
    cartao = gerar_cartao(manchete, "Folha", "12/03/2026", tmp_path / "c.png")
    quadro = np.asarray(Image.open(compor(cartao, "noticia", tmp_path / "s.png")).convert("L"))
    linhas, colunas = np.nonzero(quadro > 120)
    assert linhas.min() >= 130 * 2 and linhas.max() <= 780 * 2  # entre as abas do aplicativo e a legenda
    assert colunas.min() > 60 and colunas.max() < 2160 - 60
    y, x = np.nonzero(np.asarray(Image.open(cartao).convert("L"))[600:] > 120)
    antes = (x.max() - x.min()) / (y.max() - y.min())
    assert np.ptp(colunas) / np.ptp(linhas) == pytest.approx(antes, rel=0.02)  # o bloco inteiro do texto, sem deformar


# --- quem fala embaixo ---


def _imagem(inicio, fim, **campos):
    return ImagemNoVideo(inicio, fim, "imagens-sugeridas/foto.jpg", "foto", disposicao=DIVIDIDA, **campos)


def _na_tela(plano, rosto, fonte=HD, tempo=None):
    vistas = janelas(plano, plano.inicio if tempo is None else tempo, fonte, 1250)
    return onde_aparece((rosto.x, rosto.y, rosto.largura, rosto.altura), vistas)


def test_segmentos_abrem_espaco_so_durante_a_imagem():
    plano = plano_de_um(100, 110, ANA, Olhar(), HD, [], 1250)
    novos = abrir_espaco([(100, 106, plano), (107, 110, plano)], [_imagem(4.0, 7.0)], HD)
    assert [(round(a, 3), round(b, 3), disposicao(p)) for a, b, p in novos] == [
        (100, 104, "cheio"), (104, 106, "apoio"), (107, 108, "apoio"), (108, 110, "cheio")]
    assert [(tuple(i), i.y) for i in intervalos_na_saida(novos)] == [((4, 7), ALTURA_DE_CIMA)]
    iguais = [(100, 106, plano)]
    assert abrir_espaco(iguais, [dataclasses.replace(_imagem(1, 3), disposicao="")], HD) is iguais


def test_quem_fala_fica_inteiro_embaixo_em_qualquer_disposicao():
    bia = Rosto("P2", 0.8, 0.38, 0.09, 0.2)
    ana = Rosto("P1", 0.2, 0.35, 0.09, 0.2)
    cheio, medio = (plano_de_um(0, 5, ANA, Olhar(bordas={"P1": b}), HD, [], 1250) for b in (2.6, 4.5))
    faixa = Plano(0, 5, ANA.x, 0.5, 1.0)
    dupla = plano_de_dois(0, 5, [ana, bia], Olhar(), HD, {})
    grupo = plano_inteiro(0, 5, None)
    casos = [(cheio, [ANA]), (medio, [ANA]), (faixa, [ANA]), (dupla, [ana, bia]), (grupo, [ana, bia])]
    for plano, rostos in casos:
        ((_, _, apoio),) = abrir_espaco([(0, 5, plano)], [_imagem(0, 5)], HD)
        for rosto in rostos:
            visto = _na_tela(apoio, rosto)
            assert visto.fracao == pytest.approx(1), disposicao(plano)
            assert visto.caixa[1] > ALTURA_DE_CIMA and visto.caixa[3] < 1500


def test_o_apoio_nao_amplia_mais_que_o_quadro_de_antes():
    from esteira.quadro import ALTURA_MEDIO, ampliacao, plano_de_apoio

    pequeno = Rosto("P1", 0.4, 0.36, 0.05, 0.12)
    medio = plano_de_um(0, 5, pequeno, Olhar(bordas={"P1": 4.5}), HD, [], 1250)
    assert ampliacao(plano_de_apoio(medio, HD).zoom, HD, 1080, 1036) <= ampliacao(medio.zoom, HD, 1080, ALTURA_MEDIO) + 0.01


def test_video_em_pe_tambem_divide_a_tela():
    fonte = Fonte(1080, 1920)
    ((_, _, apoio),) = abrir_espaco([(0, 5, plano_em_pe(0, 5))], [_imagem(0, 5)], fonte)
    assert _na_tela(apoio, Rosto("P1", 0.5, 0.35, 0.4, 0.2), fonte).fracao == pytest.approx(1)


# --- o corte montado ---


@pytest.fixture
def corte(tmp_path, monkeypatch):
    ajustes = dataclasses.replace(config.Config(), enquadramento_quadro="cheio", legenda_altura=1250)
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    quadro = Image.new("RGB", (1280, 720), AZUL)
    desenho = ImageDraw.Draw(quadro)
    desenho.rectangle([1280 * (0.4 - 0.065), 720 * 0.21, 1280 * (0.4 + 0.065), 720 * 0.51], fill=VERDE)
    quadro.save(tmp_path / "f.png")
    video = tmp_path / "v.mp4"
    executar_ffmpeg(["-y", "-loop", "1", "-framerate", "30", "-t", "6", "-i", str(tmp_path / "f.png"), "-f", "lavfi", "-i",
                     "sine=300:d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-shortest", str(video)])
    pasta = tmp_path / "corte"
    (pasta / "imagens-sugeridas").mkdir(parents=True)
    foto_de(1500, 1000, tmp_path, [((0.5, 0.5, 240), (0, 0, 0)), ((0.5, 0.5, 200), ROXO)]).replace(pasta / "imagens-sugeridas" / "foto.jpg")
    receita = Receita([(0.0, 6.0)], [plano_de_um(0, 6, ANA, Olhar(), HD, [], 1250)], [Cue(2.2, 3.8, ["AAAA"])], None, False)
    return pasta, video, receita


def _quadros(video, tmp_path):
    executar_ffmpeg(["-y", "-i", str(video), "-vf", "scale=270:480:flags=area", str(tmp_path / "q%03d.png")])
    return [np.asarray(Image.open(a).convert("RGB")).astype(int) for a in sorted(tmp_path.glob("q*.png"))]


def test_corte_com_foto_em_cima(corte, tmp_path):
    pasta, video, receita = corte
    renderizar_final(receita, video, None, pasta, pasta / "corte.mp4", imagens=[_imagem(2.01, 4.02)])
    assert not (pasta / ".legenda_tmp").exists()
    quadros = _quadros(pasta / "corte.mp4", tmp_path)
    assert len(quadros) == 180
    foto = [np.abs(q[:200, 100:170] - np.array(ROXO)).sum(axis=2).min() < 90 for q in quadros]
    assert [i for i, f in enumerate(foto) if f] == list(range(60, 121))  # 2,01 s a 4,02 s: do quadro 60 ao 120, sem falha
    preto_em_cima = [q[20:200].max() < 40 for q in quadros]
    assert not any(preto_em_cima)  # em nenhum quadro falta a foto
    verde = np.abs(quadros[90][230:] - np.array(VERDE)).sum(axis=2) < 90
    assert verde.sum() > 1500  # quem fala continua na tela, embaixo
    emenda = quadros[90][ALTURA_DE_CIMA // 4 - 14:ALTURA_DE_CIMA // 4 + 14, 90:180]
    assert (emenda.min(axis=2) > 215).sum() > 30  # a legenda branca, por cima da emenda
    assert (quadros[30][ALTURA_DE_CIMA // 4 - 14:ALTURA_DE_CIMA // 4 + 14, 90:180].min(axis=2) > 215).sum() == 0


def test_a_foto_chega_junto_com_o_plano_de_baixo_num_corte_de_muitos_pedacos(corte, tmp_path):
    """Caso de verdade: o `concat` arredonda o tempo de cada pedaço para baixo, e a foto entrava um quadro depois do plano
    de baixo: uma piscada preta na parte de cima."""
    pasta, video, receita = corte
    receita.faixas = [(0.0, 0.21), (0.4, 0.75), (0.9, 1.31), (1.45, 1.72), (2.0, 6.0)]
    renderizar_final(receita, video, None, pasta, pasta / "corte.mp4", imagens=[_imagem(1.6, 3.6)])
    quadros = _quadros(pasta / "corte.mp4", tmp_path)
    assert not [i for i, q in enumerate(quadros) if q[20:200].max() < 40]
    foto = [i for i, q in enumerate(quadros) if np.abs(q[:200, 100:170] - np.array(ROXO)).sum(axis=2).min() < 90]
    assert foto == list(range(48, 108))


def test_a_foto_se_move_devagar_e_sem_tremer(corte, tmp_path):
    pasta, video, receita = corte
    renderizar_final(receita, video, None, pasta, pasta / "corte.mp4", imagens=[_imagem(1.0, 4.0)])
    larguras = []
    for q in _quadros(pasta / "corte.mp4", tmp_path)[31:119]:
        fora = np.nonzero(np.abs(q[110] - np.array(ROXO)).sum(axis=1) > 120)[0]  # a marca roxa, a partir do meio
        larguras.append(fora[fora > 135].min() - fora[fora < 135].max())
    assert 0.03 * larguras[0] < larguras[-1] - larguras[0] <= 0.09 * larguras[0]
    assert all(0 <= b - a <= 1 for a, b in zip(larguras, larguras[1:]))


# --- a chave ---


def test_chave_no_clipline_toml(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text('[imagens]\ndisposicao = "dividida"\n', "utf-8")
    assert config.ler(arquivo).imagens_disposicao == DIVIDIDA
    arquivo.write_text('[imagens]\ndisposicao = "torta"\n', "utf-8")
    with pytest.raises(config.ErroConfig, match="disposicao"):
        config.ler(arquivo)
    assert config.Config().imagens_disposicao == "cheia"


def test_registro_antigo_nao_vira_montagem_desatualizada():
    antigo = {"arquivo": "a.jpg", "inicio": 1.0, "fim": 3.0, "modificado_ns": 7}
    novo = dataclasses.asdict(ImagemNoVideo(1.0, 3.0, "a.jpg", modificado_ns=7))
    assert _assinatura([json.loads(json.dumps(antigo))]) == _assinatura([novo])
    assert _assinatura([novo]) != _assinatura([{**novo, "disposicao": DIVIDIDA}])


def test_desfoque_do_teste_e_o_da_esteira():
    """Se o desfoque da foto horizontal mudar em `imagens.py`, o `miolo` precisa ser medido de novo."""
    from esteira import imagens

    assert imagens.DESFOQUE >= 30 and foto_em_cima.DETALHE_DO_DESFOQUE < 2
    ruido = Image.fromarray(np.random.default_rng(2).integers(0, 255, (400, 400, 3), dtype=np.uint8))
    borrada = np.asarray(ruido.filter(ImageFilter.GaussianBlur(imagens.DESFOQUE)).convert("L")).astype(int)
    assert np.abs(np.diff(borrada, axis=1)).mean() < foto_em_cima.DETALHE_DO_DESFOQUE


# --- a hora de entrar e de sair ---


def _telas(*tempos):
    return [Cue(a, b, ["uma tela"]) for a, b in tempos]


TELAS = _telas((0, 2.0), (2.0, 3.7), (3.9, 6.0), (6.0, 9.2), (9.2, 12.4))


@pytest.mark.parametrize("pedido, sai", [
    ((2.6, 5.4), (2.0, 6.0)),  # no meio de duas telas: entra no começo de uma e sai no fim da outra
    ((3.5, 6.3), (3.7, 6.0)),  # a troca de tela está logo ali
    ((3.8, 6.0), (3.8, 6.0)),  # entre duas telas, a legenda não pula
    ((7.9, 10.8), (7.9, 10.8)),  # nenhuma troca por perto: fica no tempo pedido
    ((2.9, 5.1), (2.0, 6.0)),
])
def test_a_imagem_dividida_entra_e_sai_na_troca_de_tela_da_legenda(pedido, sai):
    """Caso de verdade: "ainda há riscos para a saúde" começava na emenda e a última palavra pulava para baixo."""
    [pronta] = com_a_legenda([_imagem(*pedido)], TELAS, 12)
    assert (pronta.inicio, pronta.fim) == sai
    assert pronta.pedido == (None if sai == pedido else list(pedido))
    assert _assinatura([dataclasses.asdict(pronta)]) == _assinatura([dataclasses.asdict(_imagem(*pedido))])  # não é outra montagem


def test_uma_imagem_nao_entra_por_cima_da_outra_nem_passa_do_fim():
    juntas = com_a_legenda([_imagem(2.0, 5.2), _imagem(5.2, 8.9), _imagem(9.4, 11.9)], TELAS, 11.95)
    assert all(a.fim <= b.inicio for a, b in zip(juntas, juntas[1:])) and juntas[-1].fim <= 11.95


def test_a_imagem_de_tela_cheia_fica_no_tempo_pedido():
    cheia = dataclasses.replace(_imagem(2.6, 5.4), disposicao="")
    assert com_a_legenda([cheia], TELAS, 12) == [cheia]
