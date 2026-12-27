"""Qualquer arquivo de fala vira uma fonte que a esteira sabe cortar. Cada caso é um arquivo de verdade, medido depois."""

import json
import re

import pytest
from PIL import Image

from esteira import fonte
from esteira.audiograma import TITULO
from esteira.episodio import criar_episodio, video_do_episodio
from esteira.fonte import examinar, faixa_com_fala, preparar
from esteira.midia import ErroMidia, executar_ffmpeg, ler_faixas, saida_ffmpeg, sondar

X264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]


def _ff(*args):
    executar_ffmpeg(["-y", *map(str, args)])


def _video(saida, largura=640, altura=360, segundos=3, extra=(), som="sine=frequency=440"):
    _ff("-f", "lavfi", "-i", f"testsrc2=size={largura}x{altura}:rate=30:duration={segundos}", "-f", "lavfi", "-i",
        f"{som}:duration={segundos}" if som.startswith("sine") else som, "-t", segundos, *X264, "-c:a", "aac", *extra, saida)
    return saida


def _pixel(video, t, x, y):
    quadro = video.with_suffix(".png")
    _ff("-ss", t, "-i", video, "-frames:v", 1, quadro)
    with Image.open(quadro) as imagem:
        return imagem.convert("RGB").getpixel((x, y))


def _inicio_do_som(video):
    """O instante em que o primeiro som aparece, na linha do tempo do arquivo."""
    log = saida_ffmpeg(["-i", str(video), "-af", "aresample=async=1:first_pts=0,silencedetect=noise=-40dB:d=0.1", "-vn", "-f", "null", "-"])
    achado = re.search(r"silence_end: ([\d.]+)", log)
    return float(achado.group(1)) if achado else 0.0


def test_video_comum_entra_como_esta(tmp_path):
    v = _video(tmp_path / "v.mp4")
    assert examinar(v).motivos == [] and preparar(v, tmp_path / "ep") == (v.resolve(), [])
    assert not (tmp_path / "ep").exists()


def test_celular_girado_e_lido_em_pe(tmp_path):
    deitado = _video(tmp_path / "d.mp4")
    _ff("-display_rotation", -90, "-i", deitado, "-c", "copy", tmp_path / "g.mp4")
    m = sondar(tmp_path / "g.mp4")
    assert (m.largura, m.altura) == (360, 640)
    assert examinar(tmp_path / "g.mp4").motivos == []  # o ffmpeg gira sozinho: não precisa de cópia


def test_so_audio_vira_video_em_pe_com_a_voz_inteira(tmp_path):
    audio = tmp_path / "programa.mp3"
    _ff("-f", "lavfi", "-i", "sine=frequency=300:duration=4", audio)
    copia, motivos = preparar(audio, tmp_path / "ep", "Conversa de Bastidor")
    m = sondar(copia)
    assert (m.largura, m.altura, m.tem_audio) == (1080, 1920, True) and m.duracao == pytest.approx(4, abs=0.1)
    assert "só áudio" in motivos[0] and copia == tmp_path / "ep" / "trabalho" / "fonte.mp4"
    r, g, b = _pixel(copia, 2, *_centro_de_uma_barra())
    assert r > 180 and g > 150 and b < 90  # a onda, na cor de destaque da legenda
    assert max(_pixel(copia, 2, 540, 1700)) < 45  # embaixo fica limpo para a legenda


def _centro_de_uma_barra():
    largura, altura = fonte.ONDA_SEM_CAPA
    passo = largura / fonte.BARRAS
    return round((1080 - largura) / 2 + passo * 20 + passo * 0.25), fonte.TOPO_SEM_CAPA + altura // 2


def test_capa_do_mp3_aparece_inteira_e_nao_vira_o_video(tmp_path):
    _ff("-f", "lavfi", "-i", "color=red:s=600x600:d=1", "-frames:v", 1, tmp_path / "arte.jpg")
    audio = tmp_path / "com-capa.mp3"
    _ff("-f", "lavfi", "-i", "sine=duration=3", "-i", tmp_path / "arte.jpg", "-map", "0", "-map", "1", "-c:v", "copy", "-id3v2_version", 3,
        "-disposition:v", "attached_pic", audio)
    with pytest.raises(ErroMidia, match="sem faixa de vídeo"):
        sondar(audio)  # a capa não é vídeo
    copia, _ = preparar(audio, tmp_path / "ep", "x")
    meio = fonte.TOPO_DA_CAPA + fonte.CAPA // 2
    r, g, b = _pixel(copia, 1, 540, meio)
    assert r > 200 and g < 40 and b < 40
    assert _pixel(copia, 1, 20, 20)[0] < 130  # o fundo é a mesma capa, escurecida


def test_capa_ao_lado_do_audio(tmp_path):
    _ff("-f", "lavfi", "-i", "color=blue:s=300x300:d=1", "-frames:v", 1, tmp_path / "capa.png")
    _ff("-f", "lavfi", "-i", "sine=duration=2", tmp_path / "a.wav")
    copia, _ = preparar(tmp_path / "a.wav", tmp_path / "ep")
    assert _pixel(copia, 1, 540, fonte.TOPO_DA_CAPA + fonte.CAPA // 2)[2] > 200


def test_titulo_comprido_cabe_no_quadro(tmp_path):
    fonte.desenhar_fundo(None, "Otorrinolaringologia para quem tem pressa e nenhum tempo a perder com explicação", tmp_path / "f.png")
    with Image.open(tmp_path / "f.png") as imagem:
        claro = imagem.convert("L").point(lambda v: 255 if v > 120 else 0).getbbox()
    margem = (1080 - fonte.CAPA) // 2
    assert margem - 4 <= claro[0] and claro[2] <= 1080 - margem + 4 and claro[3] < fonte.TOPO_DA_ONDA


def test_pixel_retangular_ganha_a_largura_certa(tmp_path):
    v = _video(tmp_path / "dv.mp4", 720, 480, extra=["-vf", "setsar=32/27"])
    copia, motivos = preparar(v, tmp_path / "ep")
    m = sondar(copia)
    assert (m.largura, m.altura) == (852, 480) and "achatada" in motivos[0]


def test_diferenca_minima_de_pixel_nao_paga_uma_copia(tmp_path):
    assert examinar(_video(tmp_path / "v.mp4", extra=["-vf", "setsar=405/404"])).motivos == []


def test_hdr_vira_cor_comum(tmp_path):
    v = _video(tmp_path / "hdr.mp4", extra=["-vf", "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc"])
    copia, motivos = preparar(v, tmp_path / "ep")
    faixa = next(s for s in ler_faixas(copia)["streams"] if s["codec_type"] == "video")
    assert faixa["color_transfer"] == "bt709" and faixa["pix_fmt"] == "yuv420p" and "HDR" in motivos[0]


def test_som_que_comeca_depois_fica_no_tempo_da_imagem(tmp_path):
    v = _video(tmp_path / "v.mp4", segundos=5)
    atrasado = tmp_path / "atrasado.mkv"
    _ff("-i", v, "-itsoffset", 1.5, "-i", v, "-map", "0:v", "-map", "1:a", "-c", "copy", atrasado)
    copia, motivos = preparar(atrasado, tmp_path / "ep")
    sons = [s for s in ler_faixas(copia)["streams"] if s["codec_type"] == "audio"]
    assert float(sons[0]["start_time"]) == pytest.approx(0, abs=0.03)  # quem lê só o som também começa do zero
    assert _inicio_do_som(copia) == pytest.approx(1.5, abs=0.05) and "tempos diferentes" in motivos[0]


def test_fala_na_segunda_faixa(tmp_path):
    v = _video(tmp_path / "v.mp4")
    duas = tmp_path / "duas.mkv"
    _ff("-i", v, "-f", "lavfi", "-t", 3, "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a", "-map", "0:a", "-c:v", "copy",
        "-c:a", "aac", duas)
    copia, motivos = preparar(duas, tmp_path / "ep")
    log = saida_ffmpeg(["-i", str(copia), "-af", "volumedetect", "-vn", "-f", "null", "-"])
    assert float(re.search(r"mean_volume: (-?[\d.]+)", log).group(1)) > -40 and "faixa de som 2" in motivos[0]


@pytest.mark.parametrize(("volumes", "esperada"), [([-20.0, -18.0], 0), ([-91.0, -30.0], 1), ([-91.0, -91.0], 0), ([-61.0, -91.0, -25.0], 2)])
def test_faixa_com_fala(volumes, esperada):
    assert faixa_com_fala(volumes) == esperada


def test_gravacao_do_navegador_sem_duracao(tmp_path):
    v = tmp_path / "navegador.webm"
    _ff("-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=3", "-f", "lavfi", "-i", "sine=duration=3", "-c:v", "libvpx", "-deadline",
        "realtime", "-cpu-used", 8, "-c:a", "libopus", "-live", 1, v)
    if (ler_faixas(v)["format"]).get("duration"):
        pytest.skip("este ffmpeg escreveu a duração")
    assert sondar(v).duracao == pytest.approx(3, abs=0.2)
    copia, motivos = preparar(v, tmp_path / "ep")
    assert float(ler_faixas(copia)["format"]["duration"]) == pytest.approx(3, abs=0.2) and "índice" in motivos[0]


def test_sem_som_diz_o_motivo(tmp_path):
    _ff("-f", "lavfi", "-i", "testsrc2=size=320x240:duration=1", *X264, tmp_path / "mudo.mp4")
    with pytest.raises(ErroMidia, match="não tem som"):
        examinar(tmp_path / "mudo.mp4")


def test_episodio_aponta_para_a_copia_e_guarda_o_original(tmp_path):
    audio = tmp_path / "Programa 7.mp3"
    _ff("-f", "lavfi", "-i", "sine=duration=2", audio)
    pasta = criar_episodio(audio, "Conversa", 7, "Ana", tmp_path / "cortes")
    dados = json.loads((pasta / "episodio.json").read_text("utf-8"))
    assert dados["original"] == str(audio.resolve()) and video_do_episodio(pasta) == pasta / "trabalho" / "fonte.mp4"
    antes = video_do_episodio(pasta).stat().st_mtime_ns
    assert criar_episodio(audio, "Conversa", 7, "Ana", tmp_path / "cortes") == pasta  # de novo: não refaz
    assert video_do_episodio(pasta).stat().st_mtime_ns == antes


def test_copia_que_falha_nao_deixa_resto(tmp_path, monkeypatch):
    audio = tmp_path / "a.mp3"
    _ff("-f", "lavfi", "-i", "sine=duration=1", audio)

    def quebra(*_):
        raise ErroMidia("disco cheio")

    monkeypatch.setattr(fonte, "_video_do_audio", quebra)
    with pytest.raises(ErroMidia, match="disco cheio"):
        preparar(audio, tmp_path / "ep")
    assert list((tmp_path / "ep").rglob("*.mp4")) == []


def test_so_audio_sem_capa_deixa_o_meio_para_o_titulo_e_avisa(tmp_path, monkeypatch):
    monkeypatch.setattr(fonte.caminhos, "IDENTIDADE", tmp_path / "identidade")
    audio = tmp_path / "programa.mp3"
    _ff("-f", "lavfi", "-i", "sine=frequency=300:duration=3", audio)
    copia, motivos = preparar(audio, tmp_path / "ep", "Conversa de Bastidor")
    assert "capa.jpg" in motivos[0] and fonte.sem_capa(tmp_path / "ep")
    x0, y0, x1, y1 = TITULO
    _ff("-ss", 1, "-i", copia, "-frames:v", 1, tmp_path / "q.png")
    with Image.open(tmp_path / "q.png") as imagem:
        meio, onda = imagem.convert("RGB").crop((x0, y0, x1, y1)), imagem.convert("RGB").crop((0, fonte.TOPO_SEM_CAPA, 1080, 1150))
        assert max(max(faixa) for faixa in meio.getextrema()) < 90  # nada escrito onde o título entra
        assert onda.getextrema()[0][1] > 180


def test_com_capa_nao_avisa_nem_muda_o_desenho(tmp_path, monkeypatch):
    monkeypatch.setattr(fonte.caminhos, "IDENTIDADE", tmp_path / "identidade")
    (tmp_path / "identidade").mkdir()
    Image.new("RGB", (300, 300), "blue").save(tmp_path / "identidade" / "capa.png")
    _ff("-f", "lavfi", "-i", "sine=duration=2", tmp_path / "a.wav")
    _, motivos = preparar(tmp_path / "a.wav", tmp_path / "ep")
    assert "capa.jpg" not in motivos[0] and not fonte.sem_capa(tmp_path / "ep")
