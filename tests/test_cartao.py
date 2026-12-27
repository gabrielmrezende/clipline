import pytest
from PIL import Image

from esteira import cartao


def test_cartao_tamanho_e_manchete_longa(tmp_path):
    saida = cartao.gerar_cartao("Manchete muito longa " * 10, "O Globo", "14/08/2002", tmp_path / "c.png")
    assert Image.open(saida).size == (1080, 1920)


def test_manchete_longa_cabe_nas_margens():
    linhas, fonte = cartao.ajustar_manchete("Manchete muito longa " * 10)
    assert all(fonte.getlength(l) <= cartao.LARGURA_TEXTO for l in linhas)
    assert len(linhas) * fonte.size * 1.25 <= cartao.ALTURA_TEXTO


def test_linha_de_fonte():
    assert cartao.linha_fonte("O Globo", "14/08/2002") == "Fonte: O Globo, 14/08/2002"



def _logo_falsa(tmp_path, monkeypatch, arroba):
    from esteira import config

    logo = tmp_path / "logo.png"
    Image.new("RGBA", (400, 200), (30, 80, 220, 255)).save(logo)
    monkeypatch.setattr(cartao, "LOGO", logo)
    monkeypatch.setattr(config, "atual", lambda: config.Config(arroba=arroba))


def test_sobreposicao_com_a_logo_e_a_arroba_do_canal(tmp_path, monkeypatch):
    _logo_falsa(tmp_path, monkeypatch, "@meucanal")
    imagem = Image.open(cartao.gerar_sobreposicao(tmp_path / "s.png"))
    assert imagem.mode == "RGBA" and imagem.size == (1080, 1920)
    assert imagem.crop((0, 0, 1080, 260)).getchannel("A").getextrema()[1] == 255  # logo
    assert imagem.crop((0, 300, 1080, 420)).getchannel("A").getextrema()[1] == 255  # SIGA @meucanal


def test_sobreposicao_sem_arroba_tem_so_a_logo(tmp_path, monkeypatch):
    _logo_falsa(tmp_path, monkeypatch, "")
    imagem = Image.open(cartao.gerar_sobreposicao(tmp_path / "s.png"))
    assert imagem.crop((0, 280, 1080, 1920)).getchannel("A").getextrema() == (0, 0)


def test_sobreposicao_sem_logo_leva_so_a_arroba(tmp_path, monkeypatch):
    _logo_falsa(tmp_path, monkeypatch, "@um_nome_de_canal_bem_comprido_que_nao_cabe")
    monkeypatch.setattr(cartao, "LOGO", tmp_path / "nao-tem.png")
    transparencia = Image.open(cartao.gerar_sobreposicao(tmp_path / "s.png")).getchannel("A")
    esquerda, topo, direita, base = transparencia.getbbox()
    assert topo >= 60 and base < 200 and esquerda >= 70 and direita <= 1010  # encolhe até caber


def test_sobreposicao_sem_logo_nem_arroba_e_erro_claro(tmp_path, monkeypatch):
    from esteira.midia import ErroMidia

    _logo_falsa(tmp_path, monkeypatch, "")
    monkeypatch.setattr(cartao, "LOGO", tmp_path / "nao-tem.png")
    with pytest.raises(ErroMidia, match="nem \\[canal\\] arroba"):
        cartao.gerar_sobreposicao(tmp_path / "s.png")
    assert not (tmp_path / "s.png").exists()


def test_linha_fonte_no_idioma_do_canal():
    assert cartao.linha_fonte("BBC", "14/08/2002", idioma="en") == "Source: BBC, 14/08/2002"
    assert cartao.linha_fonte("El País", "14/08/2002", idioma="es") == "Fuente: El País, 14/08/2002"
    assert cartao.linha_fonte("Le Monde", "14/08/2002", idioma="fr") == "Source: Le Monde, 14/08/2002"
    assert cartao.linha_fonte("Gazeta", "14/08/2002", idioma="pl") == "Fonte: Gazeta, 14/08/2002"  # sem tradução, o português
