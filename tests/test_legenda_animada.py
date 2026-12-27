"""As legendas novas, medidas em quadros desenhados pelo ffmpeg."""

import shutil

import pytest
from PIL import Image, ImageChops

from esteira import legenda_animada as animada
from esteira.aparencia import ESTILOS, LEGENDAS_NOVAS, Visual, contraste, cor_acesa, cor_do_texto, resolver
from esteira.config import Config
from esteira.legenda import lembrar_originais, montar_cues
from esteira.midia import executar_ffmpeg
from esteira.modelos import Cue, Palavra

CINZA = (90, 90, 90)
# areasSeguras.ts: o que TikTok, Reels e Shorts deixam livre na altura da coluna de botões
SEGURA = (192, 220, 888, 1440)
NOVAS = LEGENDAS_NOVAS


def _cues(texto, passo=0.3, idioma="pt"):
    palavras = [Palavra(p, round(k * passo, 3), round((k + 1) * passo, 3)) for k, p in enumerate(texto.split())]
    return montar_cues(palavras, [(0.0, 60.0)], [], "equilibrada", True, idioma)


def _quadros(tmp_path, cues, visual, instantes, emendas=(), fundo=CINZA):
    ass = tmp_path / "legenda.ass"
    animada.escrever(cues, ass, visual, emendas)
    for fonte in animada.arquivos_de_fonte(visual):
        shutil.copy(fonte, tmp_path / fonte.name)
    r, g, b = fundo
    quadros = []
    for k, t in enumerate(instantes):
        saida = tmp_path / f"q{k}.png"
        executar_ffmpeg(
            ["-y", "-f", "lavfi", "-i", f"color=0x{r:02x}{g:02x}{b:02x}:s=1080x1920:r=30:d={t + 0.2:.3f},format=yuv420p",
             "-vf", "ass=legenda.ass:fontsdir=.", "-ss", f"{t:.3f}", "-frames:v", "1", saida.name], tmp_path)
        quadros.append(Image.open(saida).convert("RGB"))
    return quadros


def _tinta(quadro, fundo=CINZA, limiar=24):
    """A caixa do que foi desenhado por cima do fundo."""
    diferenca = ImageChops.difference(quadro, Image.new("RGB", quadro.size, fundo)).convert("L")
    return diferenca.point(lambda v: 255 if v > limiar else 0).getbbox()


@pytest.mark.parametrize("legenda", NOVAS)
@pytest.mark.parametrize(
    "texto",
    ["A gente não imaginava que ia dar tão certo assim.", "Desproporcionalmente inconstitucionalissimamente.",
     "Foram 1.250.000 pessoas, né?", "SÓ ASSIM É QUE SE CONSEGUE AVANÇAR"],
)
def test_a_legenda_fica_na_area_livre_dos_aplicativos(tmp_path, legenda, texto):
    visual = resolver(Config(legenda_estilo=legenda, legenda_cor_destaque="&H00ED3A7C"))
    telas = animada.telas(_cues(texto), visual, "pt")
    instantes = [t.palavras[-1][0] + 0.1 for t in telas][:3]
    for quadro, instante in zip(_quadros(tmp_path, telas, visual, instantes), instantes):
        x0, y0, x1, y1 = _tinta(quadro)
        assert SEGURA[0] - 8 <= x0 and x1 <= SEGURA[2] + 8, (texto, instante, x0, x1)  # 8 px: a palavra que cresce
        assert SEGURA[1] <= y0 and y1 <= SEGURA[3]
        assert y0 >= 1150


def test_a_caixa_prevista_e_a_desenhada(tmp_path):
    """A conferência confia nesta conta para saber se a legenda cobre um rosto."""
    for legenda in NOVAS:
        visual = Visual(legenda=legenda, altura=1240)
        telas = animada.telas(_cues("que gente boa por aqui"), visual, "pt")
        x0, y0, x1, y1 = _tinta(_quadros(tmp_path, telas[:1], visual, [0.1])[0], limiar=60)
        prevista = animada.montar_tela(telas[0], visual).caixa
        assert prevista[0] - 14 <= x0 and x1 <= prevista[2] + 14, legenda
        assert prevista[1] - 14 <= y0 and y1 <= prevista[3] + 14, legenda
        assert x1 - x0 >= 0.85 * (prevista[2] - prevista[0]), legenda


def test_no_impacto_so_a_palavra_falada_acende_e_as_outras_nao_saem_do_lugar(tmp_path):
    visual = Visual(legenda="impacto", altura=1240, cor="#22D3EE")
    cue = Cue(0.0, 1.2, ["VOU LÁ"], palavras=[[0.0, 0.6], [0.6, 1.2]], originais=["Vou", "lá"])
    primeira, segunda = _quadros(tmp_path, [cue], visual, [0.4, 1.0])
    tela = animada.montar_tela(cue, visual)

    def recorte(quadro, palavra):
        return quadro.crop((round(palavra.x - palavra.largura / 2), 1240, round(palavra.x + palavra.largura / 2), 1390))

    def acesos(imagem):
        return sum(1 for r, g, b in imagem.get_flattened_data() if b > 180 and r < 90)

    def brancos(imagem):
        return imagem.convert("L").point(lambda v: 255 if v > 235 else 0)

    vou, la = tela.palavras
    assert acesos(recorte(primeira, vou)) > 2000 and acesos(recorte(primeira, la)) == 0
    assert acesos(recorte(segunda, vou)) == 0 and acesos(recorte(segunda, la)) > 1000
    parada = _quadros(tmp_path, [Cue(0.0, 1.2, ["VOU LÁ"], palavras=[[0.0, 0.0], [0.0, 1.2]])], visual, [1.0])[0]
    assert brancos(recorte(segunda, vou)).getbbox() == brancos(recorte(parada, vou)).getbbox()


def test_a_palavra_falada_cresce_e_volta(tmp_path):
    visual = Visual(legenda="impacto", altura=1240)
    cue = Cue(0.0, 2.0, ["AGORA"], palavras=[[0.5, 2.0]], originais=["agora"])
    antes, no_pico, depois = (
        _tinta(q)[2] - _tinta(q)[0] for q in _quadros(tmp_path, [cue], visual, [0.2, 0.6, 1.2]))
    assert no_pico > 1.07 * antes
    assert antes < depois < no_pico


def test_a_caixa_anda_ate_a_palavra_falada_com_texto_que_se_le(tmp_path):
    visual = Visual(legenda="caixa", altura=1240, cor="#F59E0B")
    cue = Cue(0.0, 1.6, ["casa cheia"], palavras=[[0.0, 0.8], [0.8, 1.6]], originais=["casa", "cheia"])
    quadros = _quadros(tmp_path, [cue], visual, [0.5, 1.4])
    cor = (0xF5, 0x9E, 0x0B)

    def caixa(quadro):
        fora = ImageChops.difference(quadro, Image.new("RGB", quadro.size, cor)).convert("L")
        return fora.point(lambda v: 255 if v < 12 else 0).getbbox()

    primeira, segunda = map(caixa, quadros)
    tela = animada.montar_tela(cue, visual)
    for achada, palavra in ((primeira, tela.palavras[0]), (segunda, tela.palavras[1])):
        assert achada[0] < palavra.x - palavra.largura / 2 and achada[2] > palavra.x + palavra.largura / 2
    assert primeira[2] < segunda[2] and primeira[1] == segunda[1]
    assert contraste(cor_do_texto(visual.cor), visual.cor) >= 4.5


def test_o_karaoke_se_enche_com_a_voz_e_guarda_a_cor(tmp_path):
    visual = Visual(legenda="karaoke", altura=1240, cor="#22D3EE")
    cue = Cue(0.0, 2.4, ["Não acabou,", "é só começo"], palavras=[[0.0, 0.4], [0.4, 1.0], [1.0, 1.2], [1.2, 1.6], [1.6, 2.4]])
    tela = animada.montar_tela(cue, visual)

    def cheias(quadro):
        """De 0 a 1, quanto da largura de cada palavra já está na cor."""
        partes = []
        for p in tela.palavras:
            x0, x1 = round(p.x - p.largura / 2), round(p.x + p.largura / 2)
            faixa = quadro.crop((x0, round(p.base - tela.corpo), x1, round(p.base + 0.2 * tela.corpo)))
            colunas = {i % faixa.width for i, (r, g, b) in enumerate(faixa.get_flattened_data()) if b > 190 and r < 90}
            partes.append((max(colunas) + 1) / faixa.width if colunas else 0.0)
        return partes

    cedo, meio, fim = map(cheias, _quadros(tmp_path, [cue], visual, [0.2, 1.4, 2.35]))
    assert 0.25 < cedo[0] < 0.75 and cedo[1:] == [0.0] * 4
    assert min(meio[:3]) > 0.9 and 0.2 < meio[3] < 0.8 and meio[4] == 0.0
    assert min(fim) > 0.9


def test_o_gigante_mostra_uma_ou_duas_palavras_maiores_que_as_do_impacto():
    texto = "A informação não é só para você, né? Quem escreveu isto foi a comunidade inteira durante anos."
    gigante, impacto = (animada.telas(_cues(texto, 0.35), Visual(legenda=n, altura=1240), "pt") for n in ("gigante", "impacto"))
    assert max(len(t.originais) for t in gigante) <= 3 and len(texto.split()) / len(gigante) < 2 and len(gigante) > len(impacto)
    assert " ".join(_textos(gigante)).replace(",", "").split() == texto.upper().replace(",", "").replace(".", "").split()
    menor = min(animada.montar_tela(t, Visual(legenda="gigante")).corpo for t in gigante)
    assert menor > animada.ESTILOS["impacto"].corpo * 0.95


@pytest.mark.parametrize("fundo", [(255, 255, 255), (250, 230, 60), (0, 0, 0), (120, 160, 200)])
def test_a_placa_se_le_em_qualquer_fundo(tmp_path, fundo):
    """A placa deixa passar um pouco da imagem: no pior fundo, a letra e a palavra acesa continuam legíveis."""
    visual = Visual(legenda="placa", altura=1240, cor="#7C3AED")
    cue = Cue(0.0, 1.0, ["Muita atenção"], palavras=[[0.0, 0.5], [0.5, 1.0]], originais=["Muita", "atenção"])
    quadro = _quadros(tmp_path, [cue], visual, [0.4], fundo=fundo)[0]
    x0, y0, x1, y1 = map(round, animada.montar_tela(cue, visual).caixa)
    placa = quadro.getpixel((x0 + 10, (y0 + y1) // 2))
    assert contraste("#FFFFFF", placa) >= 7 and contraste(cor_acesa(visual.cor, "#0B0B0F"), placa) >= 4.5


@pytest.mark.parametrize("fundo", [(255, 255, 255), (250, 230, 60), (0, 0, 0), (120, 160, 200)])
def test_a_limpa_se_le_em_qualquer_fundo(tmp_path, fundo):
    """O que cerca a letra branca, com a sombra por cima do fundo real, dá contraste de 4,5 para cima."""
    visual = Visual(legenda="limpa", altura=1240)
    cue = Cue(0.0, 1.0, ["Muito minimalismo"], palavras=[[0.0, 0.5], [0.5, 1.0]], originais=["Muito", "minimalismo"])
    quadro = _quadros(tmp_path, [cue], visual, [0.5], fundo=fundo)[0]
    x0, y0, x1, y1 = map(round, animada.montar_tela(cue, visual).caixa)
    regiao = quadro.crop((x0, y0, x1, y1)).convert("L")
    letra = regiao.point(lambda v: 255 if v >= 250 else 0)
    if fundo == (255, 255, 255):
        letra = letra.crop(letra.getbbox())
    pixels = regiao.load()
    vizinhos = []
    for x in range(3, regiao.width - 3):
        for y in range(regiao.height):
            if pixels[x, y] >= 250 and pixels[x - 1, y] < 250:
                vizinhos.append(min(pixels[x - k, y] for k in (1, 2, 3)))
    vizinhos.sort()
    tipico = vizinhos[len(vizinhos) // 2]
    assert contraste((255, 255, 255), (tipico,) * 3) >= 4.5


def test_tela_dividida_vai_para_a_emenda(tmp_path):
    for legenda in NOVAS:
        visual = Visual(legenda=legenda, altura=1240)
        cue = Cue(0.0, 1.0, ["Olha só"], palavras=[[0.0, 0.5], [0.5, 1.0]], originais=["Olha", "só"])
        _, y0, _, y1 = _tinta(_quadros(tmp_path, [cue], visual, [0.3], [(0.0, 1.0, 960)])[0])
        assert abs((y0 + y1) / 2 - 960) < 120, legenda


def test_a_linha_entre_as_metades_nao_risca_a_legenda(tmp_path):
    """Na tela dividida há um traço preto na emenda. Com uma linha só, a legenda ficava centrada nele: riscada no meio."""
    for legenda in set(NOVAS) - {"placa"}:  # a placa tapa o traço
        visual = Visual(legenda=legenda, altura=1240)
        uma = Cue(0.0, 1.0, ["Olha só"], palavras=[[0.0, 0.5], [0.5, 1.0]], originais=["Olha", "só"])
        quadro = _quadros(tmp_path, [uma], visual, [0.3], [(0.0, 1.0, 960)])[0].convert("RGB")
        assert _tinta(quadro)[3] <= 957, legenda
        if animada.ESTILOS[legenda].linhas > 1:
            duas = Cue(0.0, 1.0, ["Olha só", "que bom"], palavras=[[0.25 * k, 0.25 * k + 0.25] for k in range(4)])
            bases = [animada.montar_tela(c, visual, 960).palavras[0].base for c in (uma, duas)]
            assert bases[0] == bases[1], legenda  # a primeira linha não pula quando a frase ganha a segunda
            assert _tinta(_quadros(tmp_path, [duas], visual, [0.3], [(0.0, 1.0, 960)])[0].crop((0, 957, 1080, 963))) is None, legenda


def test_letra_maior_e_letra_menor(tmp_path):
    larguras = []
    for tamanho in (80, 100, 125):
        visual = Visual(legenda="limpa", altura=1240, tamanho=tamanho)
        x0, _, x1, _ = _tinta(_quadros(tmp_path, animada.telas(_cues("bom dia"), visual, "pt"), visual, [0.3])[0])
        larguras.append(x1 - x0)
    assert larguras[1] / larguras[0] == pytest.approx(1.25, abs=0.08)
    assert larguras[2] / larguras[1] == pytest.approx(1.25, abs=0.08)


# --- o que vai em cada tela --------------------------------------------------------------------------------------


def _textos(telas):
    return [" ".join(t.linhas) for t in telas]


def test_impacto_mostra_ate_tres_palavras_em_maiusculas_e_quebra_na_pausa():
    cues = _cues("Eu falei, olha, isso aqui vai dar muito certo no fim do ano.")
    telas = _textos(animada.telas(cues, Visual(legenda="impacto"), "pt"))
    assert all(1 <= len(t.split()) <= 3 for t in telas) and all(t == t.upper() for t in telas)
    assert " ".join(telas).replace(",", "") == "EU FALEI OLHA ISSO AQUI VAI DAR MUITO CERTO NO FIM DO ANO"
    assert not any(t.endswith((",", ".")) for t in telas)  # no fim, a troca de tela já separa
    com_pausa = [Palavra("Eu", 0.0, 0.3), Palavra("vou", 0.8, 1.1), Palavra("sim.", 1.1, 1.5)]
    cues = montar_cues(com_pausa, [(0.0, 5.0)], [], "equilibrada", True, "pt")
    assert _textos(animada.telas(cues, Visual(legenda="impacto"), "pt"))[0] == "EU"


def test_a_virgula_fica_onde_a_falta_dela_embola_a_leitura():
    """Vídeo 02: "devolve para ele ele joga na lata" não se lê de primeira."""
    for legenda in ("caixa", "impacto"):
        cue = Cue(0.0, 1.5, ["para ele ele joga"], palavras=[[0, .3], [.3, .6], [.6, .9], [.9, 1.5]],
                  originais=["para", "ele,", "ele", "joga."])
        texto = " ".join(_textos(animada.telas([cue], Visual(legenda=legenda), "pt"))).lower()
        assert texto in ("para ele, ele joga", "para ele ele joga")
        assert "ele ele" not in _textos(animada.telas([cue], Visual(legenda=legenda), "pt"))[0].lower()
    hesita = _cues("Eu queria... ter alguma informação.")
    assert "..." not in " ".join(_textos(animada.telas(hesita, Visual(legenda="caixa"), "pt")))


def test_a_caixa_nao_junta_o_fim_de_uma_ideia_com_o_comeco_de_outra():
    """Vídeo 01, 0:12, com os tempos da transcrição: a tela era "muestran / tu portafolio hablan"."""
    dito = [("que", 11.68, 11.92), ("sabes", 11.92, 12.16), ("hacer,", 12.16, 12.58), ("muestran", 12.66, 13.92),
            ("tu", 13.92, 14.06), ("portafolio,", 14.06, 14.92), ("hablan", 14.92, 15.24), ("de", 15.24, 15.34),
            ("tu", 15.34, 15.52), ("proyecto.", 15.52, 15.94)]
    cues = montar_cues([Palavra(*p) for p in dito], [(0.0, 60.0)], [], "equilibrada", True, "es")
    telas = _textos(animada.telas(cues, Visual(legenda="caixa"), "es"))
    assert telas == ["que sabes hacer", "muestran tu portafolio", "hablan de tu proyecto"]


@pytest.mark.parametrize("estilo", [e for e in ESTILOS if e != "classico"])
def test_o_texto_que_se_revisa_e_o_que_aparece(monkeypatch, estilo):
    from esteira import config
    from esteira.aparencia import resolver
    from esteira.legenda import cues_do_canal

    ajustes = config.Config(visual_estilo=estilo)
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    texto = "Cuestionan dos veces el sentido que sabes hacer, muestran tu portafolio, hablan de tu proyecto. Es difícil, sí."
    palavras = [Palavra(p, k * 0.3, (k + 1) * 0.3) for k, p in enumerate(texto.split())]
    guardadas = cues_do_canal(palavras, [(0.0, 60.0)], [])
    na_tela = animada.telas(guardadas, resolver(ajustes), "es")
    assert [[l.casefold() for l in c.linhas] for c in guardadas] == [[l.casefold() for l in c.linhas] for c in na_tela]


def test_a_tela_editada_que_nao_cabe_mais_e_dividida_sem_mexer_nas_outras():
    visual = Visual(legenda="caixa")
    marca = animada.assinatura(visual)
    cues = [Cue(0.0, 1.0, ["Olha só, gente"], palavras=[[0, .3], [.3, .6], [.6, 1.0]], medida=marca),
            Cue(1.0, 4.0, ["Uma frase que a pessoa escreveu bem maior"], palavras=None, medida=marca),
            Cue(4.0, 5.0, ["e acabou"], palavras=[[4.0, 4.5], [4.5, 5.0]], medida=marca)]
    telas = animada.telas(cues, visual, "pt")
    textos = _textos(telas)
    assert textos[0] == "Olha só, gente" and textos[-1] == "e acabou"
    assert len(textos) > 3 and " ".join(textos[1:-1]) == "Uma frase que a pessoa escreveu bem maior"
    assert telas[-2].fim == pytest.approx(telas[-1].inicio)
    outra = animada.telas(cues, Visual(legenda="caixa", tamanho=130), "pt")
    assert _textos(outra) != textos  # a letra mudou: a fala é dividida de novo


def test_limpa_escreve_a_frase_como_ela_e_dita():
    cues = _cues("I was cold. Then Kayla laughed, and I went home.", idioma="en")
    texto = " ".join(_textos(animada.telas(cues, Visual(legenda="limpa"), "en")))
    assert texto.startswith("I was cold. Then Kayla laughed")
    assert texto.endswith("and I went home.")


def test_a_correcao_feita_no_painel_aparece_no_estilo_novo():
    cue = Cue(0.0, 1.2, ["fui no Sebrae hoje"], palavras=[[0, .3], [.3, .6], [.6, .9], [.9, 1.2]],
              originais=["Fui", "no", "cebrai", "hoje."])
    assert _textos(animada.telas([cue], Visual(legenda="limpa"), "pt")) == ["Fui no Sebrae hoje."]


def test_tela_reescrita_com_outro_numero_de_palavras_ganha_tempos_estimados():
    cue = Cue(1.0, 2.0, ["fui lá ver isso"], palavras=None, originais=["Fui", "ver."])
    faladas = animada.faladas_das_telas([cue])
    assert [p.texto for p in faladas] == ["Fui", "lá", "ver", "isso."]
    assert faladas[0].inicio == 1.0 and faladas[-1].fim == pytest.approx(2.0)
    assert all(a.fim <= b.inicio + 1e-9 for a, b in zip(faladas, faladas[1:]))


def test_receita_antiga_sem_originais_ainda_desenha(tmp_path):
    cue = Cue(0.0, 1.0, ["isso é muito", "importante"], palavras=[[0, .2], [.2, .4], [.4, .6], [.6, 1.0]])
    for legenda in NOVAS:
        visual = Visual(legenda=legenda, altura=1240)
        assert _tinta(_quadros(tmp_path, animada.telas([cue], visual, "pt"), visual, [0.3])[0])


def test_lembra_a_caixa_da_fala_de_um_corte_antigo():
    palavras = [Palavra("Olha.", 10.0, 10.4), Palavra("Kayla", 10.4, 10.8, "B")]
    antiga = [Cue(0.0, 0.8, ["olha. Kayla"], palavras=[[0.0, 0.4], [0.4, 0.8]])]
    nova = lembrar_originais(antiga, palavras, [(10.0, 11.0)])
    assert nova[0].originais == ["Olha.", "Kayla"] and nova[0].vozes == ["", "B"]
    outra = [Cue(0.0, 0.7, ["outra coisa"], palavras=[[0.0, 0.3], [0.3, 0.7]])]
    assert lembrar_originais(outra, palavras, [(10.0, 11.0)]) == outra


def test_as_telas_nao_se_sobrepoem_e_entram_antes_da_fala():
    telas = animada.telas(_cues("Primeiro a gente faz isso. Depois a gente vê o resto com calma."), Visual(legenda="caixa"), "pt")
    assert all(a.fim <= b.inicio + 1e-9 for a, b in zip(telas, telas[1:]))
    assert all(0 <= t.palavras[0][0] - t.inicio <= 0.1 for t in telas)


@pytest.mark.parametrize("cor", ["#FFE500", "#7C3AED", "#000000", "#FFFFFF", "#1E3A8A", "#EF4444", "#22C55E", "#808080"])
def test_qualquer_cor_de_canal_da_para_ler(cor):
    assert contraste(cor_do_texto(cor), cor) >= 4.5
    assert contraste(cor_acesa(cor), "#0B0B0F") >= 4.5


@pytest.mark.parametrize("estilo", NOVAS)
def test_a_ultima_tela_fica_ate_o_corte_acabar(estilo):
    palavras = [Palavra("muito", 0.0, 0.4), Palavra("obrigado.", 0.4, 1.0)]
    cues = montar_cues(palavras, [(0.0, 1.4)], [], "equilibrada", True, "pt")
    assert animada.telas(cues, Visual(legenda=estilo), "pt")[-1].fim == pytest.approx(1.4)
