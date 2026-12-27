"""A conferência passa num corte bom e acusa cada defeito posto de propósito."""

import dataclasses
import json
import shutil
from datetime import datetime

import pytest

from esteira import conferencia, conferencia_visual, config, texto_na_imagem
from esteira.aparencia import LEGENDAS_NOVAS
from esteira.caminhos import FONTES
from esteira.conferencia import AVISO, FALHA, OK, PULADO
from esteira.legenda import _chave, escrever_ass, lembrar_originais
from esteira.leitura import QuemOnde
from esteira.midia import executar_ffmpeg, sondar
from esteira.modelos import Corte, Cue, Palavra
from esteira.planos import Plano
from esteira.quem_fala import Fala
from esteira.receita import Musica, Receita, gravar_receita, ler_receita
from esteira.rostos import Deteccao
from esteira.segunda_escuta import SemEscuta
from esteira.texto_na_imagem import Area
from esteira.transcrever import ler_palavras

DURACAO = 10
ALTURA_DA_LEGENDA = 1250
FRASE = "o governo gastou mais do que podia neste ano inteiro".split()


def _video(saida, som="volume=7dB", tamanho="1080x1920", extra="null", segundos=DURACAO):
    """Imagem que se mexe e um som com o volume de uma fala nivelada."""
    executar_ffmpeg([
        "-y", "-f", "lavfi", "-i", f"testsrc2=size={tamanho}:rate=30:duration={segundos}",
        "-f", "lavfi", "-i", f"sine=frequency=1000:duration={segundos}", "-vf", extra, "-af", f"{som},aformat=channel_layouts=stereo",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(saida)])
    return saida


def test_os_rostos_sao_olhados_no_instante_da_legenda(tmp_path, monkeypatch):
    """Caso de verdade: perto da entrada e da saída de cada foto, o quadro olhado era o de 0,25 s depois."""
    from esteira import rostos

    video = tmp_path / "corte.mp4"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "color=black:size=270x480:rate=30:duration=1.6", "-f", "lavfi", "-i",
                     "color=white:size=270x480:rate=30:duration=1.4", "-filter_complex", "[0][1]concat=n=2:v=1", str(video)])
    monkeypatch.setattr(rostos, "MODELOS", tmp_path)
    (tmp_path / rostos.MODELO_DETECTOR).write_bytes(b"")
    monkeypatch.setattr(rostos, "_detector_opencv", lambda reconhecer=True, de_perto=False: (
        lambda quadro: [((quadro.shape[1] * 0.3, quadro.shape[0] * 0.3, 200, 300), 0.9, [])] if quadro.mean() > 128 else []))
    assert min(d.tempo for d in conferencia._rostos(video, 3.0)) == 2.0  # o branco começa em 1,6 s


def _telas():
    """As quatro telas da legenda: a frase, duas vezes, cinco palavras por vez."""
    cues = []
    for frase in range(2):
        for a, b in ((0, 5), (5, 10)):
            tempos = [[frase * 5 + k * 0.48, frase * 5 + k * 0.48 + 0.4] for k in range(a, b)]
            cues.append(Cue(tempos[0][0], tempos[-1][1], [" ".join(FRASE[a:b])], palavras=tempos))
    return cues


def _com_legenda(video, saida, cues, altura=ALTURA_DA_LEGENDA):
    """O vídeo com a legenda desenhada como o render desenha."""
    pasta = saida.parent / "fontes"
    pasta.mkdir(exist_ok=True)
    shutil.copy(FONTES / "Montserrat-Bold.ttf", pasta)
    escrever_ass(cues, pasta / "l.ass", altura=altura)
    executar_ffmpeg(["-y", "-i", str(video), "-vf", "ass=fontes/l.ass:fontsdir=fontes", "-c:v", "libx264", "-preset", "ultrafast",
                     "-pix_fmt", "yuv420p", "-c:a", "copy", str(saida)], cwd=saida.parent)
    return saida


@pytest.fixture(scope="module")
def filmes(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("filmes")
    return {
        "bom": _com_legenda(_video(pasta / "limpo.mp4"), pasta / "bom.mp4", _telas()),
        "sem legenda": pasta / "limpo.mp4",
        "ruim": _video(pasta / "ruim.mp4", som="volume=-20dB", tamanho="720x1280",
                       extra="drawbox=c=black:t=fill:enable='between(t,4,6)'"),
    }


@pytest.fixture
def corte(tmp_path, monkeypatch, filmes):
    """Um corte de 10 s com duas frases, uma foto com crédito e uma música creditada no post."""
    ajustes = dataclasses.replace(config.Config(), legenda_altura=ALTURA_DA_LEGENDA, legenda_sobre_imagens=True)
    monkeypatch.setattr(config, "atual", lambda: ajustes)

    def sem_whisper(*_):
        raise SemEscuta("os testes não carregam o modelo")

    monkeypatch.setattr(conferencia, "ouvir_ondas", sem_whisper)
    pasta = tmp_path / "ep"
    destino = pasta / "01-o-gasto"
    (destino / "trabalho").mkdir(parents=True)
    (pasta / "transcricao").mkdir()
    palavras = [Palavra("Antes.", 98.0, 98.9)]
    for frase in range(2):
        for k, texto in enumerate(FRASE):
            t = 100 + frase * 5 + k * 0.48
            palavras.append(Palavra((texto.capitalize() if k == 0 else texto) + ("." if k == len(FRASE) - 1 else ""), t, t + 0.4))
    palavras.append(Palavra("Depois.", 111.0, 111.9))
    (pasta / "transcricao" / "palavras.json").write_text(json.dumps([dataclasses.asdict(p) for p in palavras]), "utf-8")
    (pasta / "aprovados.json").write_text(json.dumps({"cortes": [
        {"numero": 1, "titulo": "O gasto", "inicio": 100.0, "fim": 110.0, "clima": "leve"}]}), "utf-8")
    cues = _telas()
    planos = [Plano(100.0, 105.0, 0.4, 0.4, 1.0), Plano(105.0, 110.0, 0.6, 0.4, 1.0)]
    gravar_receita(destino / "trabalho", Receita([(100.0, 110.0)], planos, cues, Musica("m.mp3", -26.0, "M", "Música: M")))
    (destino / "trabalho" / "registro.json").write_text(json.dumps({"imagens": [
        {"inicio": 6.0, "fim": 8.0, "tipo": "foto", "arquivo": "imagens-sugeridas/a.jpg",
         "credito": {"autor": "Fulana", "licenca": "CC BY 4.0", "pagina": "https://commons.wikimedia.org/x"}}]}), "utf-8")
    (destino / "post.md").write_text("Descrição. Música: M.", "utf-8")
    (destino / "corte.mp4").write_bytes(filmes["bom"].read_bytes())

    class Caso:
        pass

    c = Caso()
    c.pasta, c.destino, c.filmes = pasta, destino, filmes
    c.rosto = (0.5, 0.45, 0.3, 0.2)
    c.quem = QuemOnde([Fala(100.0, 110.0, "P1", 0.99)], {"P1": [[100 + i * 0.5, 0.45, 0.4, 0.1, 0.2] for i in range(20)]})
    (pasta / "episodio.json").write_text(json.dumps({"video": str(tmp_path / "nao-existe.mp4")}), "utf-8")
    c.ouvidas, c.textos = FRASE * 2, []
    c.conferir = lambda **o: conferencia.conferir_corte(pasta, 1, **{
        "rostos": lambda v, d: [Deteccao(i * 0.5, *c.rosto, []) for i in range(int(d * 2))],
        "textos": lambda v, d: c.textos, "ouvir": lambda v, d: c.ouvidas, "quem_fala": lambda p, corte: c.quem, "agora": lambda: datetime(2026, 12, 26, 10), **o})
    c.item = lambda chave, **o: next(i for i in c.conferir(folha=False, **o).itens if i.chave == chave)
    return c


def test_corte_bom_passa_em_tudo(corte):
    r = corte.conferir()
    assert r.aprovado and {i.estado for i in r.itens} == {OK}, [i for i in r.itens if i.estado != OK]
    assert {i.chave for i in r.itens} == {"formato", "som", "imagem", "rosto", "quem-fala", "quadro", "legenda", "contraste", "sem-legenda",
                                          "texto-na-imagem", "hora", "pontas", "palavras", "gancho", "ritmo", "creditos"}
    assert r.avisos == []
    gravado = json.loads((corte.destino / "trabalho" / "conferencia.json").read_text("utf-8"))
    assert gravado["aprovado"] and gravado["data"] == "2026-12-26T10:00:00"
    assert (corte.destino / "trabalho" / "conferencia.jpg").stat().st_size > 5000
    assert conferencia.ler_relatorio(corte.destino) == r


def test_relatorio_de_outro_video_nao_vale(corte):
    corte.conferir(folha=False)
    (corte.destino / "corte.mp4").write_bytes(b"outro")
    assert conferencia.ler_relatorio(corte.destino) is None


def test_video_estragado_acusa_tudo_de_uma_vez(corte):
    (corte.destino / "corte.mp4").write_bytes(corte.filmes["ruim"].read_bytes())
    r = corte.conferir()
    falhas = {i.chave: i for i in r.de(FALHA)}
    assert not r.aprovado and set(falhas) == {"formato", "som", "imagem"}
    assert "720x1280" in falhas["formato"].mensagem and falhas["formato"].acao == "remontar"
    assert "baixa demais" in falhas["som"].mensagem and falhas["som"].acao == "voz"
    assert "tela preta em 0:04" in falhas["imagem"].mensagem and 3.8 < falhas["imagem"].em < 4.2
    assert all(i.conserto for i in falhas.values()) and "não passou na conferência" in r.avisos[0]
    texto = conferencia.texto_do_relatorio(r, "O gasto")
    assert "3 problema(s)" in texto and "o que fazer:" in texto


def test_video_cortado_no_fim(corte, tmp_path):
    curto = _video(tmp_path / "curto.mp4", segundos=5)
    (corte.destino / "corte.mp4").write_bytes(curto.read_bytes())
    assert "o fim foi cortado" in corte.item("formato").mensagem


@pytest.mark.parametrize("medidas, estado, trecho", [
    ({"lufs": -14.0, "pico": -1.5}, OK, "volume"), ({"lufs": -19.0, "pico": -3.0}, AVISO, "baixa"),
    ({"lufs": -22.0, "pico": -3.0}, FALHA, "baixa"), ({"lufs": -9.0, "pico": -1.0}, FALHA, "alta"),
    ({"lufs": -14.0, "pico": 0.9}, FALHA, "estoura"), ({"lufs": -14.0, "pico": -0.2}, AVISO, "perto"),
    ({"lufs": float("-inf"), "pico": float("-inf")}, FALHA, "mudo"), ({"lufs": -14.0, "pico": -2.0, "variacao": 14.0}, AVISO, "varia"),
])
def test_som(medidas, estado, trecho):
    item = conferencia.julgar_som(medidas)[0]
    assert item.estado == estado and trecho in item.mensagem


@pytest.mark.parametrize("volume, pico, estado", [
    (-14.0, -1.4, OK), (-15.0, -1.4, OK), (-13.0, -1.4, OK), (-16.1, -1.5, FALHA), (-12.9, -1.4, FALHA), (-14.0, -0.7, AVISO)])
def test_corte_nivelado_tem_de_sair_no_alvo(volume, pico, estado):
    """O defeito real: -16,1 LUFS num canal com o volume em -14 passava como "volume -16,1"."""
    item = conferencia.julgar_som({"lufs": volume, "pico": pico}, nivelado=True)[0]
    assert item.estado == estado and (estado == OK or item.acao == "voz")


def test_imagem_parada():
    assert conferencia.julgar_imagem({"preto": [], "parado": [(2.0, 6.0)]})[0].estado == AVISO
    assert conferencia.julgar_imagem({"preto": [], "parado": [(2.0, 14.0)]})[0].estado == FALHA
    # A tela preta também está parada: conta uma vez só.
    assert [i.estado for i in conferencia.julgar_imagem({"preto": [(2.0, 14.0)], "parado": [(2.0, 14.0)]})] == [FALHA]


def test_rosto_na_borda_e_sem_rosto(corte):
    corte.rosto = (0.05, 0.45, 0.3, 0.2)
    assert corte.item("rosto").estado == FALHA and "borda" in corte.item("rosto").mensagem
    assert corte.item("rosto", rostos=lambda v, d: [], quem_fala=None).estado == AVISO
    # O episódio mostra a pessoa, e o recorte está na parede: o detector não acha nada, e a conta também não.
    corte.quem = QuemOnde(corte.quem.falas, {"P1": [[100 + i * 0.5, 0.05, 0.4, 0.05, 0.1] for i in range(20)]})
    item = corte.item("rosto", rostos=lambda v, d: [])
    assert item.estado == AVISO and "do tempo em que o episódio mostra alguém" in item.mensagem


def test_legenda_sobre_o_rosto(corte):
    corte.rosto = (0.5, 0.67, 0.3, 0.2)  # queixo na altura da legenda
    item = corte.item("legenda")
    assert item.estado == FALHA and "por cima do rosto" in item.mensagem


def test_legenda_larga_e_atras_do_texto_dos_apps():
    larga = [Cue(0.0, 1.0, ["MMMMMMMMMMMMMMMMMMMMMMMMMMMM"])]
    normal = conferencia.caixa_da_legenda(Cue(0.0, 1.0, ["responsabilidade da gente mm"]), False, 1250)
    assert abs((normal[2] - normal[0]) - 933) < 12  # a mesma linha, medida num quadro renderizado pelo ffmpeg
    assert "encosta na borda" in conferencia.julgar_legenda(larga, [], {}, 1250)[0].mensagem
    itens = conferencia.julgar_legenda([Cue(0.0, 1.0, ["curta"])], [], {}, 1530)
    assert [(i.chave, i.estado) for i in itens] == [("legenda-apps", AVISO)]
    assert conferencia.julgar_legenda([], [], {}, 1250)[0].estado == FALHA


@pytest.mark.parametrize("inicio, fim, trecho", [
    (100.96, 110.0, "começa no meio de uma frase"), (100.0, 107.9, "termina no meio de uma frase"),
    (100.2, 110.0, "o começo parte a palavra"), (100.0, 109.5, "o fim parte a palavra"), (60.0, 70.0, "não há fala"),
])
def test_pontas(corte, inicio, fim, trecho):
    palavras = [Palavra(**p) for p in json.loads((corte.pasta / "transcricao" / "palavras.json").read_text("utf-8"))]
    itens = conferencia.julgar_pontas(palavras, Corte(1, "x", inicio, fim, "leve"))
    assert itens[0].estado == FALHA and trecho in itens[0].mensagem, itens


def test_palavras_que_sumiram(corte):
    corte.ouvidas = FRASE + FRASE[:2] + FRASE[7:]
    item = corte.item("palavras")
    assert item.estado == FALHA and item.acao == "volume" and "mais do que podia" in item.mensagem or "gastou" in item.mensagem
    assert 5.5 < item.em < 7
    corte.ouvidas = [p if i % 10 else "outro" for i, p in enumerate(FRASE * 2)]
    assert corte.item("palavras").estado == AVISO
    corte.ouvidas = [p if i % 4 else "outra" for i, p in enumerate(FRASE * 2)]
    assert corte.item("palavras").estado == FALHA


def test_gancho():
    def cue(inicio, texto):
        return [Cue(inicio, inicio + 2.0, [texto])]

    assert conferencia.julgar_gancho(cue(0.1, "o governo gastou mais do que podia"), "pt")[0].estado == OK
    assert "só começa em 1.4 s" in conferencia.julgar_gancho(cue(1.4, "o governo gastou mais do que podia"), "pt")[0].mensagem
    assert "não prende" in conferencia.julgar_gancho(cue(0.0, "Então, o governo gastou mais que podia"), "pt")[0].mensagem
    assert "só 2 palavras" in conferencia.julgar_gancho(cue(0.0, "governo gastou"), "pt")[0].mensagem


def test_ritmo():
    plano = Plano(0.0, 60.0, 0.5, 0.5, 1.0)
    cues = [Cue(t, t + 2.0, ["x"], palavras=[[t, t + 2.0]]) for t in range(0, 60, 2)]
    parado = conferencia.julgar_ritmo(Receita([(0.0, 60.0)], [plano], cues), [])
    assert parado[0].estado == AVISO and "60 s sem trocar" in parado[0].mensagem
    assert conferencia.julgar_ritmo(Receita([(0.0, 60.0)], [plano], cues), [(18.0, 22.0), (40.0, 44.0)])[0].estado == OK
    com_pausa = conferencia.julgar_ritmo(Receita([(0.0, 20.0)], [plano], [cues[0], cues[3]]), [])
    assert com_pausa[0].estado == FALHA and "pausa de 4.0 s" in com_pausa[0].mensagem


def test_rosto_que_o_detector_perde_conta_pelo_enquadramento():
    """O defeito real: "há rosto em só 44% do vídeo" e, no mesmo relatório, "rostos inteiros em 100%"."""
    tempos = [i * 0.5 for i in range(40)]
    achados = {t: [(300.0, 500.0, 700.0, 1000.0)] for t in tempos[:16]}
    assert conferencia.julgar_rostos(achados, tempos, [])[0].estado == AVISO
    na_conta = dict.fromkeys(tempos, True)
    item = conferencia.julgar_rostos(achados, tempos, [], na_conta)[0]
    assert item.estado == OK and "100%" in item.mensagem
    fora = conferencia.julgar_rostos({}, tempos, [], dict.fromkeys(tempos, False))[0]
    assert fora.estado == AVISO and "o episódio mostra alguém" in fora.mensagem


@pytest.mark.parametrize("na_conta", [{}, {0.5: False}])
def test_episodio_sem_gente_na_tela_nao_pede_rosto(na_conta):
    item = conferencia.julgar_rostos({}, [i * 0.5 for i in range(40)], [], na_conta)[0]
    assert (item.estado, item.mensagem) == (OK, conferencia.SEM_ROSTO)


def test_so_audio_pula_tudo_o_que_fala_de_rosto(corte):
    from esteira.fonte import SO_AUDIO

    dados = json.loads((corte.pasta / "episodio.json").read_text("utf-8"))
    (corte.pasta / "episodio.json").write_text(json.dumps(dados | {"ajustes_da_fonte": [SO_AUDIO]}), "utf-8")

    def nunca(*_):
        raise AssertionError("não há rosto a procurar aqui")

    r = corte.conferir(rostos=nunca, quem_fala=nunca)
    assert r.aprovado and r.avisos == [] and not {i.chave for i in r.itens} & {"quem-fala", "quadro"}
    assert next(i for i in r.itens if i.chave == "rosto").mensagem == conferencia.SO_AUDIO


def test_capa_sem_rosto_e_foto_nao_viram_aviso(corte):
    corte.quem = QuemOnde([Fala(100.0, 110.0, None, 0.0)], {}, [100.0])
    r = corte.conferir(rostos=lambda v, d: [], folha=False)
    assert r.avisos == [] and {i.mensagem for i in r.itens if i.chave in ("rosto", "quem-fala")} == {conferencia.SEM_ROSTO}
    parados = {p: [[100 + i * 0.5, x, 0.4, 0.1, 0.2] for i in range(20)] for p, x in (("P1", 0.42), ("P2", 0.55))}
    corte.quem = QuemOnde([Fala(100.0, 110.0, None, 0.0)], parados, [100.0])
    r = corte.conferir(folha=False)
    assert next(i for i in r.itens if i.chave == "quem-fala").mensagem == conferencia.SO_FOTO


def test_creditos(corte):
    (corte.destino / "post.md").write_text("Sem crédito.", "utf-8")
    assert "crédito da música" in corte.item("creditos").mensagem
    itens = conferencia.julgar_creditos([{"tipo": "foto", "arquivo": "x/a.jpg", "credito": None}, {"tipo": "ia"}], "", "")
    assert [i.estado for i in itens] == [FALHA] and "a.jpg" in itens[0].mensagem


def test_credito_da_musica_no_post_vale_no_idioma_do_post():
    """O defeito real: a receita dizia "Música: ..., licença" e o post, em inglês, "Music: ..., licensed under"."""
    from esteira.musica import credito

    da_receita, no_post = credito("Rains Will Fall"), credito("Rains Will Fall", "en")
    post = f"## YouTube\nTítulo: T\n\nDescrição:\nd\n\n{no_post}\n\n## Instagram\ni\n\n{no_post}\n\n## TikTok\nt\n\n{no_post}\n"
    assert conferencia.julgar_creditos([], post, da_receita)[0].estado == OK
    so_na_secao = f"## YouTube\nTítulo: T\n\nDescrição:\nd\n\n## Instagram\ni\n\n## TikTok\nt\n\n## Música\nCrédito: {no_post}\n"
    item = conferencia.julgar_creditos([], so_na_secao, da_receita)[0]  # a seção Música não é publicada
    assert item.estado == FALHA and "crédito da música" in item.mensagem
    sem_no_tiktok = post.replace(f"t\n\n{no_post}", "t")
    assert "TikTok" in conferencia.julgar_creditos([], sem_no_tiktok, da_receita)[0].mensagem


def test_o_que_nao_foi_medido_nunca_sai_como_aprovado_calado(corte):
    def quebra(*_):
        raise RuntimeError("sem memória")

    r = corte.conferir(folha=False, rostos=None, ouvir=quebra)
    assert {i.chave for i in r.de(PULADO)} == {"rosto", "palavras"}
    assert sum("não conferido" in a for a in r.avisos) == 2 and any("sem memória" in a for a in r.avisos)


def test_volume_so_deste_corte_fica_na_receita(corte):
    trabalho = corte.destino / "trabalho"
    assert "lufs" not in json.loads((trabalho / "montagem.json").read_text("utf-8"))
    gravar_receita(trabalho, dataclasses.replace(ler_receita(trabalho), lufs=-16.0))
    assert ler_receita(trabalho).lufs == -16.0


def test_sondar_le_os_quadros_por_segundo(filmes):
    assert sondar(filmes["bom"]).fps == 30


# --- a legenda contra a fala ----------------------------------------------------------------------------------------


def _legenda_de(texto):
    """Uma tela por palavra, uma palavra por segundo."""
    return [Cue(float(i), i + 0.9, [p], palavras=[(float(i), i + 0.9)]) for i, p in enumerate(texto.split())]


def _julgar(legenda, ouvido, no_corte=None, na_fonte=None, **opcoes):
    """`no_corte` e `na_fonte`: o que se ouve de novo só naquele ponto. Sem eles, não há segunda escuta."""
    pontos = []

    def de_novo(em, fim):
        pontos.append(em)
        return [[_chave(p) for p in t.split()] for t in no_corte or [""]], [[_chave(p) for p in t.split()] for t in na_fonte or [""]]

    ouvir = de_novo if no_corte is not None or na_fonte is not None else None
    itens = conferencia.julgar_palavras(_legenda_de(legenda), ouvido.split(), de_novo=ouvir, **opcoes)
    return itens[0], pontos


FALA = "ele joga na lata do lixo porque não tem como fazer com aquilo nada"


def test_antes_de_dizer_que_nao_se_ouve_ouve_de_novo_so_o_ponto():
    sem = FALA.replace("como fazer com aquilo ", "")
    item, _ = _julgar(FALA, sem, tem_musica=True)
    assert item.estado == FALHA and "não se ouve" in item.mensagem and item.acao == "volume"  # sem segunda escuta
    item, pontos = _julgar(FALA, sem, no_corte=["tem como fazer com aquilo nada"], tem_musica=True)
    assert item.estado != FALHA and pontos == [9.0] and not item.acao  # era a escuta que tinha pulado
    item, _ = _julgar(FALA, sem, na_fonte=["tem como fazer com aquilo nada"], tem_musica=True)
    assert item.estado == FALHA and "a música cobre" in item.mensagem and item.acao == "volume"
    item, _ = _julgar(FALA, sem, na_fonte=["tem como fazer com aquilo nada"])
    assert item.estado == AVISO and not item.acao
    item, _ = _julgar(FALA, sem, na_fonte=["outra coisa"], tem_musica=True)
    assert item.estado == FALHA and "nem no vídeo original" in item.mensagem
    assert not item.acao  # baixar a música não conserta legenda errada


def test_fala_que_falta_na_legenda_reprova():
    sem = FALA.replace("como fazer com aquilo ", "")
    item, _ = _julgar(sem, FALA, na_fonte=["tem como fazer com aquilo nada"])
    assert item.estado == FALHA and "falta na legenda \"como fazer com aquilo\"" in item.mensagem and item.em == 9.0
    assert _julgar(sem, FALA, na_fonte=["tem nada"])[0].estado != FALHA  # a escuta inventou
    assert _julgar(sem, FALA)[0].estado == AVISO  # uma escuta só não reprova


def test_uma_palavra_que_muda_o_sentido_basta():
    item, _ = _julgar(FALA.replace("não ", ""), FALA, na_fonte=["porque não tem como"])
    assert item.estado == FALHA and "o contrário" in item.mensagem and "porque não tem" in item.mensagem
    item, _ = _julgar(FALA.replace("não ", ""), FALA, na_fonte=["porque não tem como", "porque tem como"])
    assert item.estado == AVISO  # as escutas não combinam
    item, _ = _julgar("custa 200 reais por mês", "custa 300 reais por mês", na_fonte=["custa 300 reais"], idioma="pt")
    assert item.estado == FALHA and "300" in item.mensagem


def test_o_que_ja_foi_decidido_nao_volta_a_ser_acusado():
    outra = FALA.replace("não ", "")
    assert _julgar(outra, FALA, na_fonte=["porque não tem como"], decididos=[(6.5, 7.5)])[1] == []


def test_a_troca_de_palavra_e_listada():
    item, _ = _julgar(FALA, FALA.replace("lixo", "luxo"))
    assert item.estado == OK and "\"lixo\" por \"luxo\" em 0:05" in item.mensagem
    assert "Ouvi diferente" not in _julgar("são três reais, à vista", "são 3 reais a vista", idioma="pt")[0].mensagem


def test_o_relatorio_diz_o_que_a_segunda_escuta_corrigiu(corte):
    from esteira import correcoes

    palavras = ler_palavras(corte.pasta)
    alvo = next(i for i, p in enumerate(palavras) if p.inicio >= 100.0)
    certa = palavras[alvo].texto
    crua = json.loads((corte.pasta / "transcricao" / "palavras.json").read_text("utf-8"))
    crua[alvo]["texto"] = "Goberno"
    (corte.pasta / "transcricao" / "palavras.json").write_text(json.dumps(crua), "utf-8")
    correcoes.guardar(corte.pasta, [correcoes.nova(ler_palavras(corte.pasta), alvo, alvo + 1, [certa], como="ouvido em 3 de 5 escutas")])
    relatorio = corte.conferir()
    assert [(m["ouvido"], m["ficou"]) for m in relatorio.fala] == [("Goberno", certa)]
    assert f"ouvi “Goberno”, corrigi para “{certa}”" in conferencia.texto_do_relatorio(relatorio)
    guardado = json.loads((corte.destino / "trabalho" / "conferencia.json").read_text("utf-8"))
    assert guardado["fala"] == relatorio.fala


def test_pela_linha_de_comando(corte, monkeypatch, capsys):
    from esteira import cli

    monkeypatch.setattr(cli, "garantir_escrita", lambda p, base_extra=None: p)
    monkeypatch.setattr(conferencia, "_ouvir", lambda v, d: corte.ouvidas)
    monkeypatch.setattr(texto_na_imagem, "ha_modelo", lambda: False)  # o vídeo de teste tem números desenhados
    assert cli.principal(["conferir-corte", str(corte.pasta), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["cortes"][0]["aprovado"]
    corte.ouvidas = []
    assert cli.principal(["conferir-corte", str(corte.pasta), "--numero", "1"]) == 1
    assert "FALHA" in capsys.readouterr().out
    assert cli.principal(["conferir-corte", str(corte.pasta), "--numero", "9"]) == 1


# --- o que se lê na tela ------------------------------------------------------------------------------------------


def _mudar_config(monkeypatch, **campos):
    ajustes = dataclasses.replace(config.atual(), **campos)
    monkeypatch.setattr(config, "atual", lambda: ajustes)


def _guardar(corte, **campos):
    trabalho = corte.destino / "trabalho"
    gravar_receita(trabalho, dataclasses.replace(ler_receita(trabalho), **campos))


def test_legenda_que_nao_esta_no_video(corte):
    """A receita diz que há legenda, mas nos quadros ela não aparece ou some no fundo."""
    (corte.destino / "corte.mp4").write_bytes(corte.filmes["sem legenda"].read_bytes())
    item = corte.item("contraste")
    assert item.estado == FALHA and "4 de 4 telas" in item.mensagem and "4.5" in item.mensagem


def test_foto_que_esconde_a_legenda(corte, monkeypatch):
    """Zero segundo de fala sem legenda. No canal antigo, que não pediu a legenda sobre as fotos, é aviso com o conserto."""
    _mudar_config(monkeypatch, legenda_sobre_imagens=False)
    item = corte.item("sem-legenda")
    assert item.estado == AVISO and "s de fala sem legenda" in item.mensagem and "sobre_imagens = true" in item.conserto
    _mudar_config(monkeypatch, legenda_sobre_imagens=True)
    assert corte.item("sem-legenda").estado == OK


def test_fala_sem_legenda_reprova(corte):
    _guardar(corte, legenda=_telas()[:3])
    item = corte.item("sem-legenda")
    assert item.estado == FALHA and item.em == pytest.approx(7.35, abs=0.1) and "2.4 s" in item.mensagem


@pytest.mark.parametrize("vozes, estado, onde", [
    (None, FALHA, "0:02.0 a 0:05.0"), ([], FALHA, "0:02.0 a 0:05.0"),  # sem o detector, vale o tempo das palavras
    ([(0.0, 2.1), (4.8, 9.0)], FALHA, "0:02.1 a 0:04.8"),
    ([(0.0, 2.0), (3.0, 3.4), (5.0, 9.0)], FALHA, "0:02.0 a 0:05.0"),  # um "hã" no meio da pausa
    ([(0.0, 2.0), (3.8, 9.0)], AVISO, "0:02.0 a 0:03.8"),  # a palavra seguinte começou antes do que a legenda diz
    ([(0.0, 3.6), (4.4, 9.0)], OK, ""), ([(0.0, 9.0)], OK, ""),  # fala que a transcrição não entendeu
])
def test_pausa_e_onde_nao_ha_voz(vozes, estado, onde):
    telas = [Cue(0.0, 2.0, ["uma frase"], palavras=[[0.0, 1.0], [1.0, 2.0]]), Cue(5.0, 9.0, ["e outra"], palavras=[[5.0, 7.0], [7.0, 9.0]])]
    receita = Receita(faixas=[(0.0, 9.0)], planos=[Plano(0.0, 9.0)], legenda=telas)
    [item] = conferencia.julgar_ritmo(receita, [], onde_ha_voz=lambda: vozes)
    assert item.estado == estado and onde in item.mensagem


def test_frase_que_so_muda_de_altura_com_o_plano_tem_tempo_de_ler():
    partida = [Cue(1.0, 1.2, ["Mi madre", "tiene que"]), Cue(1.2, 2.0, ["Mi madre tiene que"])]
    assert conferencia_visual.julgar_leitura(conferencia._sem_emendas(partida)) == []
    [item] = conferencia_visual.julgar_leitura(conferencia._sem_emendas([Cue(1.0, 1.2, ["uma"]), Cue(1.2, 2.0, ["outra"])]))
    assert item.estado == AVISO and '"uma"' in item.mensagem


def test_legenda_fora_da_hora_da_fala(corte):
    atrasadas = [dataclasses.replace(c, inicio=c.inicio + 1.5, fim=c.fim + 1.5) for c in _telas()]
    _guardar(corte, legenda=atrasadas)
    item = corte.item("hora")
    assert item.estado == FALHA and "fora da hora" in item.mensagem
    adiantadas = [dataclasses.replace(c, inicio=max(0, c.inicio - 0.2)) for c in _telas()]
    _guardar(corte, legenda=adiantadas)
    assert corte.item("hora").estado == OK


@pytest.mark.parametrize("nome", LEGENDAS_NOVAS)
def test_estilos_novos_na_area_livre_e_fora_do_rosto(corte, monkeypatch, nome):
    _mudar_config(monkeypatch, legenda_estilo=nome, legenda_altura=1240)
    assert corte.item("legenda").estado == OK
    corte.rosto = (0.5, 0.67, 0.3, 0.2)
    assert corte.item("legenda").estado == FALHA and "rosto" in corte.item("legenda").mensagem
    corte.rosto = (0.5, 0.3, 0.3, 0.2)
    _mudar_config(monkeypatch, legenda_altura=1500)
    assert corte.item("legenda-apps").estado == AVISO and "TikTok" in corte.item("legenda-apps").mensagem


def test_o_cartao_do_gancho_no_video_e_o_rosto(corte, monkeypatch, tmp_path):
    from esteira import render

    _mudar_config(monkeypatch, visual_estilo="podcast", cor="#22D3EE")
    telas = lembrar_originais(_telas()[:2], ler_palavras(corte.pasta), [(100.0, 105.0)])  # como o montar entrega
    receita = Receita([(0.0, 5.0)], [], telas, encerramento=False, gancho="O gasto que ninguém viu")
    monkeypatch.setattr(render.gancho, "rostos_do_comeco", lambda *a, **k: [])
    pronto = tmp_path / "gancho" / "corte.mp4"
    pronto.parent.mkdir()
    render.renderizar_final(receita, corte.filmes["sem legenda"], None, pronto.parent, pronto)
    (corte.destino / "corte.mp4").write_bytes(pronto.read_bytes())
    _guardar(corte, faixas=[(100.0, 105.0)], legenda=receita.legenda, gancho=receita.gancho, musica=None)
    assert corte.item("gancho-na-tela").estado == OK and corte.item("contraste").estado == OK
    corte.rosto = (0.5, 0.2, 0.3, 0.2)  # um rosto onde o cartão está
    assert corte.item("gancho-na-tela").estado == FALHA
    _guardar(corte, gancho="Outra frase que não está no vídeo")
    assert corte.item("gancho-na-tela").estado == AVISO
    _guardar(corte, visual={"gancho": False})
    assert "gancho-na-tela" not in {i.chave for i in corte.conferir(folha=False).itens}


# --- o texto que já vem na imagem ---


def _regiao(x0, y0, x1, y1):
    return x0 / 1080, y0 / 1920, x1 / 1080, y1 / 1920


def _guardar_areas(corte, *areas):
    dados = {**texto_na_imagem._chave(100.0, 110.0), "areas": [dataclasses.asdict(a) for a in areas]}
    (corte.destino / "trabalho" / texto_na_imagem.ARQUIVO).write_text(json.dumps(dados), "utf-8")


def test_legenda_por_cima_de_outro_texto_reprova(corte):
    """Vídeo 01: a legenda nova por cima da queimada. O detector vê uma região mais larga que a nossa legenda."""
    nossa = _regiao(180, 1255, 900, 1335)
    corte.textos = [(float(t), [nossa]) for t in range(10)]
    assert corte.item("texto-na-imagem").estado == OK
    corte.textos = [(float(t), [nossa, _regiao(60, 1100, 480, 1190), _regiao(800, 60, 1000, 160)]) for t in range(10)]
    assert corte.item("texto-na-imagem").estado == OK  # tarja e logotipo longe dela
    corte.textos = [(6.5, [_regiao(10, 1230, 1070, 1330)])]
    assert corte.item("texto-na-imagem").estado == OK  # a foto que a esteira pôs entre 6 e 8 s tem letras: é de propósito
    corte.textos = [(1.0, [nossa]), (2.0, [_regiao(10, 1230, 1070, 1330)]), (3.0, [nossa, _regiao(300, 1180, 700, 1275)])]
    item = corte.item("texto-na-imagem")
    assert item.estado == FALHA and item.em == 2.0 and "2 momentos" in item.mensagem and item.acao == "remontar"
    _guardar_areas(corte)  # a montagem já olhou o texto da imagem: montar de novo daria no mesmo
    item = corte.item("texto-na-imagem")
    assert item.estado == FALHA and not item.acao and "Refazer" in item.conserto


def test_sem_o_modelo_o_texto_fica_nao_conferido(corte):
    assert corte.item("texto-na-imagem", textos=lambda v, d: None).estado == PULADO
    assert corte.item("texto-na-imagem", textos=None).estado == PULADO


def test_onde_so_a_legenda_da_imagem_aparece_a_fala_nao_esta_sem_legenda(corte, monkeypatch):
    frases = [(100.0 + k, 101.0 + k, 0.5 - 0.1 - 0.02 * k, 0.5 + 0.1 + 0.02 * k) for k in range(5)]
    _guardar_areas(corte, *(Area(a, b, x0, 0.8, x1, 0.85, "legenda") for a, b, x0, x1 in frases))
    _mudar_config(monkeypatch, legenda_queimada="original")
    assert corte.item("sem-legenda").estado == OK
    (corte.destino / "trabalho" / texto_na_imagem.ARQUIVO).unlink()
    assert corte.item("sem-legenda").estado == OK  # um corte antigo: a legenda é a nossa


def test_o_cartao_por_cima_do_logotipo():
    """Vídeo 04: o cartão do gancho tapava metade do logotipo, que reaparece quando ele sai."""
    cartao, logo = (90.0, 250.0, 990.0, 440.0), _regiao(730, 255, 986, 307)
    quadros = [(0.0, []), (1.0, []), (2.0, []), (3.0, [logo]), (4.0, [logo])]
    assert conferencia_visual.atras_do_cartao(quadros, cartao, 2.8, [])
    assert not conferencia_visual.atras_do_cartao(quadros, (90.0, 850.0, 990.0, 1040.0), 2.8, [])
    assert not conferencia_visual.atras_do_cartao(quadros, cartao, 2.8, [2.5])  # outro enquadramento: não estava ali antes


# --- quem fala na tela ---


def _tres_na_mesa(falas):
    """O caso que motivou a regra: mesa com três pessoas, e o recorte parado em quem está no meio."""
    lugares = {"P1": 0.17, "P2": 0.82, "P3": 0.49}
    return QuemOnde(falas, {p: [[100 + i * 0.5, x + i % 2 * 0.006, 0.18, 0.05, 0.12] for i in range(20)] for p, x in lugares.items()})


def test_quem_fala_fora_da_tela_reprova_o_corte(corte):
    corte.quem = _tres_na_mesa([Fala(100.0, 110.0, "P1", 0.99)])
    receita = ler_receita(corte.destino / "trabalho")
    no_meio = [Plano(100.0, 105.0, 0.49, 0.5, 1.0), Plano(105.0, 110.0, 0.17, 0.27, 2.0)]
    gravar_receita(corte.destino / "trabalho", dataclasses.replace(receita, planos=no_meio))
    item = corte.item("quem-fala")
    assert item.estado == FALHA and "0:00.0 a 0:05.0" in item.mensagem and "achar_quem_fala" in item.conserto
    assert item.acao == ""  # canal sem a chave: só avisa, não muda a aparência do corte

    certo = [Plano(100.0, 110.0, 0.17, 0.27, 2.0)]
    gravar_receita(corte.destino / "trabalho", dataclasses.replace(receita, planos=certo))
    assert corte.item("quem-fala").estado == OK


def test_sem_saber_quem_fala_so_avisa(corte):
    corte.quem = _tres_na_mesa([Fala(100.0, 110.0, None, 0.5)])
    item = corte.item("quem-fala")
    assert item.estado == AVISO and "não dá para saber" in item.mensagem


def test_quem_fala_fora_da_imagem_do_episodio_nao_reprova(corte):
    """A câmera do episódio mostrou quem ouve: não há outra imagem para pôr no lugar."""
    corte.quem = QuemOnde([Fala(100.0, 110.0, "P9", 0.99)], {"P1": [[105.0, 0.5, 0.4, 0.1, 0.2]]})
    assert corte.item("quem-fala").estado == OK


def test_reacao_curta_nao_reprova(corte):
    """Até 1,5 s mostrando quem ouve é reação, não erro."""
    corte.quem = _tres_na_mesa([Fala(100.0, 108.8, "P1", 0.99), Fala(108.8, 110.0, "P2", 0.9)])
    receita = ler_receita(corte.destino / "trabalho")
    gravar_receita(corte.destino / "trabalho", dataclasses.replace(receita, planos=[Plano(100.0, 110.0, 0.17, 0.27, 2.0)]))
    assert corte.item("quem-fala").estado == FALHA  # 1,2 s em 10: só 88% da fala
    corte.quem = _tres_na_mesa([Fala(100.0, 109.25, "P1", 0.99), Fala(109.25, 110.0, "P2", 0.9)])
    assert corte.item("quem-fala").estado == OK


def test_com_a_chave_ligada_a_esteira_conserta(corte, monkeypatch):
    ajustes = dataclasses.replace(config.Config(), legenda_altura=1250, enquadramento_achar_quem_fala=True)
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    corte.quem = _tres_na_mesa([Fala(100.0, 110.0, "P2", 0.99)])
    assert corte.item("quem-fala").acao == "quadro"
