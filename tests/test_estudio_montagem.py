"""O vídeo do Estúdio de verdade: monta, abre o arquivo e confere os pontos da imagem e o som."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from esteira.estudio import renderizar, som
from esteira.estudio.linha import Caixa, Linha, Mascara, PalavraNaTela, Som, Texto, Transicao, Trilha, Visual
from esteira.estudio.quadros import ler_video, medir
from esteira.midia import ErroMidia, executar_ffmpeg

VERMELHO, VERDE, AZUL = (0, 0, 255), (0, 255, 0), (255, 0, 0)  # BGR


@pytest.fixture(scope="module")
def pasta(tmp_path_factory) -> Path:
    raiz = tmp_path_factory.mktemp("estudio")
    (raiz / "midias").mkdir()
    lado = "color=red:s=320x360:r=30:d=4[a];color=lime:s=320x360:r=30:d=4[b];[a][b]hstack,format=yuv420p"
    executar_ffmpeg(["-y", "-filter_complex", lado, "-c:v", "libx264", "-preset", "ultrafast", str(raiz / "midias/lados.mp4")])
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "color=blue:s=360x640:r=25:d=4", "-f", "lavfi", "-i", "sine=1000:d=4",
                     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(raiz / "midias/azul.mp4")])
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "sine=300:d=6:r=48000", "-ac", "2", str(raiz / "midias/tom.wav")])
    fala = "aevalsrc='if(between(t,2,4),0.3*sin(2*PI*700*t),0)':d=6:s=48000"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", fala, "-ac", "2", str(raiz / "midias/fala.wav")])
    return raiz


def _principal(*itens) -> Linha:
    return Linha(duracao=max(i.fim for i in itens), largura=360, altura=640, trilhas=(Trilha("v", "visual", "principal", itens),))


def _perto(ponto, cor, folga=40) -> bool:
    return bool(np.all(np.abs(ponto.astype(int) - np.array(cor)) <= folga))


def _ponto(linha, pasta, quadro, x, y):
    return renderizar.desenhar(linha, pasta, quadro)[int(y * 640), int(x * 360)]


def test_o_foco_escolhe_a_parte_do_video_e_anda_com_o_tempo(pasta):
    linha = _principal(Visual("a", 0, 60, arquivo="midias/lados.mp4", foco=((0, 0.1, 0.5), (59, 0.9, 0.5))))
    assert _perto(_ponto(linha, pasta, 0, 0.5, 0.5), VERMELHO)
    assert _perto(_ponto(linha, pasta, 59, 0.5, 0.5), VERDE)


def test_encaixe_inteiro_mostra_tudo_e_o_fundo_aparece(pasta):
    linha = replace(_principal(Visual("a", 0, 10, arquivo="midias/lados.mp4", encaixe="caber")), fundo="#0000FF")
    assert _perto(_ponto(linha, pasta, 0, 0.1, 0.5), VERMELHO) and _perto(_ponto(linha, pasta, 0, 0.9, 0.5), VERDE)
    assert _perto(_ponto(linha, pasta, 0, 0.5, 0.05), AZUL)


def test_caixa_mascara_e_transicao_ficam_no_lugar_e_na_hora(pasta):
    antes = Visual("antes", 0, 60, arquivo="midias/azul.mp4")
    depois = Visual("depois", 0, 60, cor_lisa="#00FF00", mascara=Mascara("x", 0.0, 1.0, 0, 60, "reta"))
    linha = Linha(duracao=60, largura=360, altura=640, trilhas=(
        Trilha("v", "visual", "principal", (antes,)), Trilha("d", "visual", "apoio", (depois,))))
    meio = renderizar.desenhar(linha, pasta, 30)
    assert _perto(meio[320, 60], VERDE) and _perto(meio[320, 300], AZUL)
    janela = Linha(duracao=60, largura=360, altura=640, trilhas=(
        Trilha("v", "visual", "principal", (antes,)),
        Trilha("j", "visual", "apoio", (Visual("j", 20, 20, cor_lisa="#FF0000", caixa=Caixa(0.5, 0, 0.5, 0.5), entrada=Transicao("fusao", 10)),))))
    assert _perto(_ponto(janela, pasta, 19, 0.75, 0.25), AZUL)
    assert not _perto(_ponto(janela, pasta, 21, 0.75, 0.25), AZUL) and not _perto(_ponto(janela, pasta, 21, 0.75, 0.25), VERMELHO)
    assert _perto(_ponto(janela, pasta, 35, 0.75, 0.25), VERMELHO)
    assert _perto(_ponto(janela, pasta, 35, 0.25, 0.75), AZUL)
    assert _perto(_ponto(janela, pasta, 40, 0.75, 0.25), AZUL)


def test_a_palavra_acende_no_quadro_em_que_e_dita(pasta):
    texto = Texto("t", 0, 60, texto="agora depois", modo="acesa", estilo="impacto", cor_de_destaque="#FF0000", entrada="nenhuma",
                  palavras=(PalavraNaTela("agora", 0, 30), PalavraNaTela("depois", 30, 60)))
    linha = Linha(duracao=60, largura=360, altura=640, trilhas=(
        Trilha("v", "visual", "principal", (Visual("f", 0, 60, cor_lisa="#000000"),)), Trilha("t", "texto", "legenda", (texto,))))

    def meio_do_vermelho(quadro):
        tela = renderizar.desenhar(linha, pasta, quadro).astype(int)
        _, xs = np.nonzero((tela[..., 2] > 180) & (tela[..., 1] < 90))
        assert len(xs) > 50
        return xs.mean()

    assert meio_do_vermelho(20) < 180 < meio_do_vermelho(40)
    assert abs(meio_do_vermelho(40) - meio_do_vermelho(50)) < 3


def test_monta_o_video_reaproveita_os_pedacos_e_a_previa_e_a_mesma_timeline(pasta, tmp_path):
    a = Visual("a", 0, 75, arquivo="midias/azul.mp4", volume_db=0)
    b = Visual("b", 75, 75, arquivo="midias/lados.mp4", foco=((0, 0.1, 0.5),))
    linha = _principal(a, b)
    etapas = []
    feito = renderizar.montar(linha, pasta, tmp_path / "final.mp4", avisar=lambda e, q: etapas.append((e, q)))
    medidas = medir(feito.arquivo)
    assert (medidas.largura, medidas.altura, medidas.tem_som) == (360, 640, True)
    assert medidas.duracao == pytest.approx(5, abs=0.05)
    assert (feito.montados, feito.guardados) == (3, 0)
    assert etapas[-1] == ("juntar", 1.0) and ("imagem", 1.0) in etapas
    saiu = list(ler_video(feito.arquivo, 0, 150, 30, (360, 640)))
    assert _perto(saiu[74][320, 180], AZUL) and _perto(saiu[75][320, 180], VERMELHO)  # o corte é no quadro certo
    # Muda só a segunda parte: o primeiro pedaço, de 0 a 60, não é refeito. Mexer no motivo não refaz nada.
    outra = _principal(replace(a, motivo="porque sim"), replace(b, foco=((0, 0.9, 0.5),)))
    feito = renderizar.montar(outra, pasta, tmp_path / "outro.mp4")
    assert (feito.montados, feito.guardados) == (2, 1)
    previa = renderizar.montar(linha, pasta, tmp_path / "previa.mp4", renderizar.PREVIA)
    assert (medir(previa.arquivo).largura, medir(previa.arquivo).duracao) == (180, pytest.approx(5, abs=0.05))


def test_parar_no_meio_nao_deixa_arquivo_com_cara_de_pronto(pasta, tmp_path):
    linha = _principal(Visual("a", 0, 110, arquivo="midias/lados.mp4", opacidade=0.9))
    with pytest.raises(renderizar.Cancelado):
        renderizar.montar(linha, pasta, tmp_path / "parado.mp4", parar=lambda: True)
    assert list(tmp_path.iterdir()) == []


def test_timeline_com_problema_nao_comeca_a_montar(pasta, tmp_path):
    with pytest.raises(ErroMidia, match="não achei o arquivo"):
        renderizar.montar(_principal(Visual("a", 0, 30, arquivo="midias/sumiu.mp4")), pasta, tmp_path / "x.mp4")
    assert list(tmp_path.iterdir()) == []


# --- o som ---


def _volume(pedaco: np.ndarray, frequencia: float) -> float:
    """dB de uma frequência no pedaço."""
    onda = np.exp(-2j * np.pi * frequencia * np.arange(len(pedaco)) / som.TAXA)
    return 20 * np.log10(abs((pedaco.mean(axis=1) * onda).mean()) * 2 + 1e-9)


def test_a_musica_baixa_sob_a_fala_e_volta(pasta):
    linha = Linha(duracao=180, largura=360, altura=640, trilhas=(
        Trilha("v", "visual", "principal", (Visual("f", 0, 180, cor_lisa="#000000"),)),
        Trilha("voz", "som", "voz", (Som("voz", 0, 180, arquivo="midias/fala.wav"),)),
        Trilha("m", "som", "musica", (Som("m", 0, 180, arquivo="midias/tom.wav", abaixa_na_fala=12),))))
    saiu = som.misturar(linha, pasta)
    assert len(saiu) == 6 * som.TAXA
    s = som.TAXA
    antes, durante, depois = (_volume(saiu[int(a * s):int(b * s)], 300) for a, b in ((0.5, 1.5), (2.5, 3.5), (5, 5.8)))
    assert antes - durante == pytest.approx(12, abs=0.5) and depois == pytest.approx(antes, abs=0.5)
    assert _volume(saiu[int(2.5 * s):int(3.5 * s)], 700) == pytest.approx(20 * np.log10(0.3) - 3, abs=0.5)  # mono em dois lados


def test_o_som_comeca_na_amostra_certa_e_o_volume_final_fica_no_alvo(pasta, tmp_path):
    linha = _principal(Visual("f", 0, 120, cor_lisa="#000000")).com_trilha(
        Trilha("s", "som", "efeito", (Som("s", 45, 60, arquivo="midias/tom.wav", volume_db=-20),)))
    saiu = som.misturar(linha, pasta)
    primeiro = np.nonzero(np.abs(saiu).max(axis=1) > 1e-4)[0][0]
    assert primeiro == pytest.approx(45 * som.TAXA / 30, abs=60)  # 1,5 s, com folga de um milésimo
    volume = som.gravar(linha, pasta, tmp_path / "s.m4a")
    assert volume.lufs == pytest.approx(-14, abs=0.5) and volume.pico <= -1.0


def test_silencio_continua_silencio(pasta, tmp_path):
    linha = _principal(Visual("f", 0, 60, cor_lisa="#000000"))
    som.gravar(linha, pasta, tmp_path / "s.m4a")
    assert np.abs(som.ler(tmp_path / "s.m4a", 0, som.TAXA)).max() < 1e-4


def test_mudar_o_texto_ou_a_cor_no_mesmo_ponto_nao_abre_o_video_de_novo(pasta, monkeypatch):
    """É o quadro que a pessoa vê a cada ajuste: ler o vídeo de novo levaria segundos."""
    from esteira.estudio import quadros

    def com(texto, **campos):
        fala = Texto("t", 0, 60, texto=texto, entrada="nenhuma", caixa=Caixa(0.1, 0.6, 0.8, 0.2))
        return Linha(duracao=60, largura=360, altura=640, trilhas=(
            Trilha("v", "visual", "principal", (Visual("a", 0, 60, arquivo="midias/lados.mp4", **campos),)),
            Trilha("t", "texto", "legenda", (fala,))))

    antes = renderizar.desenhar(com("um"), pasta, 47)
    monkeypatch.setattr(quadros, "ler_video", lambda *a, **k: pytest.fail("leu o vídeo de novo"))
    assert not np.array_equal(renderizar.desenhar(com("dois"), pasta, 47), antes)
    sem_cor = renderizar.desenhar(com("um", cor="preto_e_branco"), pasta, 47)[100, 20].astype(int)
    assert max(sem_cor) - min(sem_cor) < 4 and np.array_equal(renderizar.desenhar(com("um"), pasta, 47), antes)
