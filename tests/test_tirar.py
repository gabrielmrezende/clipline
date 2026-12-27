"""Tirar uma frase do meio: achar, recusar o que muda o sentido, emendar no silêncio e poder voltar."""

import json
import math
import struct
import wave

import pytest

from esteira import ajustes, autoria, emenda, frases, recomecos, sentido, soltas, tiradas, tirar
from esteira.cli import criar_parser
from esteira.limpeza import planejar_limpeza
from esteira.midia import executar_ffmpeg, sondar
from esteira.modelos import Palavra
from esteira.motor import Motor
from esteira.receita import duracao_principal, ler_receita
from esteira.tiradas import Tirada
from tests.test_fazer import CORTE, Agente, _corte, mundo, videos  # noqa: F401


def _palavras(texto, passo=0.5, duracao=0.4, inicio=0.0):
    return [Palavra(p, round(inicio + i * passo, 3), round(inicio + i * passo + duracao, 3)) for i, p in enumerate(texto.split())]


# --- recomeço ---------------------------------------------------------------------------------------------------


def _recomeco(texto, quantas, vozes=(), **tempos):
    return recomecos.por_que_nao(_palavras(texto, **tempos), 0, quantas - 1, "pt", vozes)


@pytest.mark.parametrize("texto, quantas", [
    ("eu acho que, eu acho que o governo errou.", 3),
    ("Eu acho que... Eu acho que o governo errou.", 3),
    ("O governo não... O governo não vai pagar essa conta.", 3),  # a negação volta logo em seguida
    ("Eu fui no... Eu fui na padaria de manhã.", 3),
    ("É o gover- É o governo que paga a conta.", 3),
])
def test_recomeco_pode_sair(texto, quantas):
    assert _recomeco(texto, quantas) == ""


@pytest.mark.parametrize("texto, quantas, motivo", [
    ("O pai do João, o pai da Maria também veio aqui.", 4, "não repete tudo"),
    ("O governo não... O governo vai pagar essa conta toda.", 3, "ela tem “não”"),
    ("Eu quero pão. Eu quero pão e também quero leite.", 3, "frase completa"),
    ("é bom, é bom demais.", 2, "ênfase"),
    ("dois mil e dois mil e um foram anos ruins.", 3, "números"),
    ("muito caro o pão hoje.", 2, "não se repetem"),
    ("eu acho que o pão ficou caro e subiu de novo ontem à tarde eu acho que", 14, "não se repetem"),
])
def test_o_que_parece_recomeco_e_nao_e(texto, quantas, motivo):
    assert motivo in _recomeco(texto, quantas)


def test_recomeco_e_da_mesma_pessoa_e_logo_em_seguida():
    texto = "eu acho que eu acho que o governo errou."
    assert "duas pessoas" in _recomeco(texto, 3, ["V1"] * 3 + ["V2"] * 6)
    assert _recomeco(texto, 3, ["V1"] * 9) == ""
    longe = _palavras(texto)
    for p in longe[3:]:
        p.inicio, p.fim = p.inicio + 2, p.fim + 2
    assert "pausa" in recomecos.por_que_nao(longe, 0, 2, "pt")


# --- uma palavra só ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("texto, saem, idioma", [
    ("Então, eu fui na padaria.", ["Então,"], "pt"),
    ("O pão, né, ficou caro.", ["né,"], "pt"),
    ("Olha só, tipo assim, ficou caro.", ["Olha só,", "tipo assim,"], "pt"),
    ("Ficou muito, muito, muito caro.", ["muito,", "muito,"], "pt"),
    ("Well, you know, it got it got expensive.", ["Well,", "you know,"], "en"),
    ("Bueno, ha sido muy muy caro.", ["Bueno,", "muy"], "es"),
])
def test_a_muleta_solta_e_a_repetida_podem_sair(texto, saem, idioma):
    palavras = _palavras(texto)
    assert [frases.texto(palavras[a:b + 1]) for a, b in soltas.achar(palavras, 0, len(palavras) - 1, idioma)] == saem


@pytest.mark.parametrize("texto, idioma", [
    ("Esse tipo de pão ficou caro assim que ele chegou.", "pt"),  # aqui elas dizem alguma coisa
    ("Quase todos acham que ele supostamente pagou.", "pt"),
    ("Tipo, dez pessoas foram.", "pt"),  # umas dez
    ("Ele pagou a conta, né?", "pt"),  # sem ela, a pergunta vira afirmação
    ("Devolve para ele, ele joga.", "pt"),  # duas pessoas
    ("Foram dois dois sete.", "pt"),
    ("Foi, quer dizer, voltou.", "pt"), ("It was five, I mean, six.", "en"), ("She had had enough.", "en"),
    ("Bom.", "pt"),  # a frase inteira tem a regra dela
    ("Bon, ben, je sais pas.", "fr"),
])
def test_o_que_muda_a_fala_nao_sai_sozinho(texto, idioma):
    palavras = _palavras(texto)
    assert soltas.achar(palavras, 0, len(palavras) - 1, idioma) == []


def test_repeticao_de_duas_pessoas_ou_depois_de_uma_pausa_fica():
    palavras = _palavras("sim sim eu vou.")
    assert soltas.achar(palavras, 0, 3, "pt", ["V1", "V2", "V2", "V2"]) == [] and soltas.achar(palavras, 0, 3, "pt") == [(0, 0)]
    for p in palavras[1:]:
        p.inicio, p.fim = p.inicio + 2, p.fim + 2
    assert soltas.achar(palavras, 0, 3, "pt") == []


# --- a trava de sentido -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("frase, antes, depois, idioma, motivo", [
    ("Eu não votei nele.", "", "", "pt", "não"),
    ("Mas isso foi antes.", "", "", "pt", "mas"),
    ("Se o Senado aprovar.", "O imposto vai cair.", "", "pt", "se"),
    ("Só em São Paulo.", "O pão caiu de preço.", "", "pt", "só"),
    ("Isso é mentira.", "Ele roubou.", "", "pt", "mentira"),
    ("Você roubou?", "Você gosta de pão?", "Sim.", "pt", "pergunta"),
    ("Foi ele.", "Quem roubou?", "Vamos falar de pão agora então.", "pt", "responde"),
    ("I don’t know him.", "", "", "en", "don't"),
    ("Él no vino.", "", "", "es", "no"),
    ("But he paid.", "", "", "fr", "but"),  # idioma sem lista: vale a de todos
])
def test_a_trava_segura_o_que_muda_o_sentido(frase, antes, depois, idioma, motivo):
    assert motivo in sentido.por_que_nao_tirar(frase, antes, depois, idioma)


@pytest.mark.parametrize("frase", [
    "Deixa eu beber uma água aqui.", "O salão estava semana passada cheio.", "Você sabe como é.",  # "sem" dentro de "semana"
])
def test_frase_comum_pode_sair(frase):
    assert sentido.por_que_nao_tirar(frase, "O pão subiu.", "O leite também subiu bastante.", "pt") == ""


# --- a limpeza --------------------------------------------------------------------------------------------------


def _tirada(palavras, a, b, de=None, ate=None):
    return Tirada(palavras[a].inicio, palavras[b].fim, de if de is not None else palavras[a].inicio - 0.05,
                  ate if ate is not None else palavras[b].fim + 0.05, frases.texto(palavras[a:b + 1]))


def test_a_frase_sai_das_faixas_e_as_vizinhas_ficam():
    p = _palavras("Um dois. Três quatro. Cinco seis.")
    faixas, edicoes = planejar_limpeza(p, 0.0, 2.9, tiradas=[_tirada(p, 2, 3)])
    assert faixas == [(0.0, 0.95), (1.95, 2.9)]
    assert [(e.motivo, e.texto) for e in edicoes] == [("tirada a pedido", "Três quatro.")]


def test_na_ponta_do_corte_a_frase_encurta_a_faixa():
    p = _palavras("Um dois. Três quatro. Cinco seis.")
    assert planejar_limpeza(p, 0.0, 2.9, tiradas=[_tirada(p, 0, 1)])[0] == [pytest.approx((0.95, 2.9))]
    assert planejar_limpeza(p, 0.0, 2.9, tiradas=[_tirada(p, 4, 5)])[0] == [(0.0, 1.95)]
    todas = [_tirada(p, 0, 5)]
    assert planejar_limpeza(p, 0.0, 2.9, tiradas=todas) == planejar_limpeza(p, 0.0, 2.9)  # nunca sobra corte vazio


def test_hesitacao_encostada_na_frase_sai_no_mesmo_corte():
    p = _palavras("Um dois. hum Três quatro. hum Cinco seis.")
    faixas, _ = planejar_limpeza(p, 0.0, 3.9, tiradas=[_tirada(p, 3, 4)])
    assert faixas == [pytest.approx((0.0, 0.95)), pytest.approx((2.95, 3.9))]


# --- a emenda ---------------------------------------------------------------------------------------------------


def test_o_silencio_mais_proximo_ganha_do_tempo_da_transcricao():
    # fala até 0,90 s; silêncio até 1,20 s; fala. A transcrição dizia que a palavra acabava em 1,00 s.
    volumes = [-20.0] * 90 + [-70.0] * 30 + [-18.0] * 80
    assert emenda.silencio_perto(volumes, 0.0, 1.0) == pytest.approx((0.9, 1.2))
    assert emenda.silencio_perto([-20.0] * 100, 0.0, 0.5) is None  # fala sem parar
    com_ruido = [-20.0] * 50 + [-42.0, -44.0] * 10 + [-20.0] * 50  # a sala nunca fica muda
    assert emenda.silencio_perto(com_ruido, 0.0, 0.5) == pytest.approx((0.5, 0.7))


def test_a_emenda_nunca_passa_do_meio_das_palavras():
    a, b, c = Palavra("a", 0, 1), Palavra("b", 1, 2), Palavra("c", 2, 3)
    achada = emenda.achar("x", a, b, b, c, lambda v, de, ate: [-20.0] * round((ate - de) / 0.01))
    assert (achada.de, achada.ate) == (1.0, 2.0)  # sem silêncio nenhum, a fronteira da transcrição
    muda = emenda.achar("x", a, b, b, c, lambda v, de, ate: [])
    assert (muda.de, muda.ate) == (1.0, 2.0)


# --- no corte pronto: cada frase é um tom -----------------------------------------------------------------------

FALA = {  # frase: (começo no episódio, frequência)
    "O pão ficou mais caro.": (2.0, 300),
    "Deixa eu beber uma água.": (5.0, 1200),
    "O imposto subiu de novo.": (8.0, 500),
    "Eu acho que, eu acho que a conta não fecha.": (11.0, 700),
    "A padaria paga tudo.": (17.0, 400),
}
ERRO = 0.08  # segundos que a transcrição erra no fim de cada palavra


def _ditas():
    return [p for frase, (inicio, _) in FALA.items() for p in _palavras(frase, inicio=inicio)]


def _tons(pasta):
    """Um vídeo em que cada palavra é um tom de 0,32 s; o de cada frase é só dela."""
    taxa, amostras = 48000, [0.0] * (48000 * 30)
    for frase, (inicio, frequencia) in FALA.items():
        for p in _palavras(frase, inicio=inicio):
            for i in range(int(p.inicio * taxa), int((p.fim - ERRO) * taxa)):
                amostras[i] = 0.3 * math.sin(2 * math.pi * frequencia * i / taxa)
    with wave.open(str(pasta / "tons.wav"), "wb") as som:
        som.setnchannels(1), som.setsampwidth(2), som.setframerate(taxa)
        som.writeframes(b"".join(struct.pack("<h", int(a * 32767)) for a in amostras))
    video = pasta / "tons.mp4"
    executar_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=30", "-i", str(pasta / "tons.wav"),
                     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", str(video)])
    return video


@pytest.fixture(scope="module")
def tons(tmp_path_factory):
    return _tons(tmp_path_factory.mktemp("tons"))


def _nivel(video, frequencia, pasta):
    """Quanto da frequência há no áudio, em dB (Goertzel sobre o arquivo inteiro, em blocos de 0,1 s; o mais alto)."""
    arquivo = pasta / "medir.wav"
    executar_ffmpeg(["-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", str(arquivo)])
    with wave.open(str(arquivo)) as som:
        bruto = som.readframes(som.getnframes())
    amostras = [a / 32768 for a in struct.unpack(f"<{len(bruto) // 2}h", bruto)]
    maior = 1e-9
    for i in range(0, len(amostras) - 800, 800):
        bloco = amostras[i:i + 800]
        re = sum(a * math.cos(2 * math.pi * frequencia * k / 8000) for k, a in enumerate(bloco))
        im = sum(a * math.sin(2 * math.pi * frequencia * k / 8000) for k, a in enumerate(bloco))
        maior = max(maior, 2 * math.hypot(re, im) / 800)
    return 20 * math.log10(maior)


@pytest.fixture
def pronto(mundo, tons, tmp_path):  # noqa: F811
    """Um corte de 2 a 19 s feito pelo `fazer`. O áudio é medido de verdade; a montagem só no `montado`."""
    def transcrever(video, pasta, _progresso=None):
        (pasta / "transcricao").mkdir()
        palavras = [{"texto": p.texto, "inicio": p.inicio, "fim": p.fim} for p in _ditas()]
        (pasta / "transcricao" / "palavras.json").write_text(json.dumps(palavras), "utf-8")
        (pasta / "transcricao" / "texto.md").write_text(" ".join(FALA), "utf-8")

    mundo.deps.transcrever, mundo.video = transcrever, tons
    mundo.ajustar(auto_fotos_livres=True, duracao_maxima=30.0)
    momentos = {**CORTE, "momentos": [{"inicio": 2.4, "fim": 4.4, "fala": "água", "tipo": "foto", "nome": "Copo", "busca": "glass"}]}
    r = mundo.rodar(agente=Agente(cortes={"cortes": [_corte("O pão", 2.0, 18.4)]}, corte=momentos))
    assert r.estado == "pronto" and r.cortes[1]["estado"] == "pronto", r
    mundo.pasta, mundo.destino, mundo.tmp = r.pasta, next(r.pasta.glob("01-*")), tmp_path

    def aplicar(**ajuste):
        return ajustes.aplicar(mundo.pasta, 1, ajustes.Ajuste(**ajuste), Motor("claude", executar=Agente()), mundo.deps,
                               pasta_musicas=mundo.musicas, dono=ajuste.pop("dono", False))

    mundo.aplicar = aplicar
    return mundo


@pytest.fixture
def montado(pronto):
    pronto.montador = pronto.montar_de_verdade
    assert pronto.montar_de_verdade(pronto.pasta, 1, True).startswith("ok")
    autoria.registrar(pronto.destino, "corte.mp4", base=pronto.pasta)
    return pronto


def _legenda(m):
    return " ".join(" ".join(c.linhas) for c in ler_receita(m.destino / "trabalho").legenda).casefold()


def _momento(m):
    return json.loads((m.destino / "trabalho" / "pedidos.json").read_text("utf-8"))["momentos"][0]


def test_o_tom_da_frase_tirada_some_do_corte_e_volta_ao_desfazer(montado):
    pronto = montado
    video, trabalho = pronto.destino / "corte.mp4", pronto.destino / "trabalho"
    antes, duracao = {f: _nivel(video, f, pronto.tmp) for f in (300, 500, 1200)}, sondar(video).duracao
    receita_antes, imagem_antes = ler_receita(trabalho), _momento(pronto)
    assert min(antes.values()) > -20 and "água" in _legenda(pronto) and not imagem_antes["descartar"]

    r = pronto.aplicar(tirar_frases=("deixa eu beber uma AGUA",))
    assert r.estado == "pronto", r.mensagem
    assert _nivel(video, 1200, pronto.tmp) < antes[1200] - 40  # o tom dela sumiu
    assert abs(_nivel(video, 300, pronto.tmp) - antes[300]) < 1.5 and abs(_nivel(video, 500, pronto.tmp) - antes[500]) < 1.5
    assert "água" not in _legenda(pronto) and "caro o imposto" in _legenda(pronto).replace(".", "")
    assert sondar(video).duracao == pytest.approx(duracao - 2.5, abs=0.25)  # 5 palavras de 0,5 s
    assert "tirada a pedido Deixa eu beber uma água." in (trabalho / "edicoes.md").read_text("utf-8")
    assert any("O pão ficou mais caro. / O imposto subiu de novo." in a for a in r.avisos), r.avisos
    assert _momento(pronto)["descartar"] and any("Copo" in a for a in r.avisos)  # a imagem da frase sai com ela
    assert autoria.por_que_nao_refazer(pronto.destino, 1) is None

    r = pronto.aplicar(devolver_frases=("Deixa eu beber uma água",))
    assert r.estado == "pronto", r.mensagem
    assert abs(_nivel(video, 1200, pronto.tmp) - antes[1200]) < 1.5
    depois = ler_receita(trabalho)
    assert depois.faixas == receita_antes.faixas and depois.legenda == receita_antes.legenda
    assert _momento(pronto) == imagem_antes


def test_o_recomeco_sai_e_a_frase_inteira_fica(pronto):
    r = pronto.aplicar(tirar_frases=("eu acho que #1",))
    assert r.estado == "pronto", r.mensagem
    assert _legenda(pronto).count("eu acho que") == 1 and "a conta não fecha" in _legenda(pronto)


@pytest.mark.parametrize("frase, motivo", [
    ("eu acho que", "aparece 2 vezes neste corte. Diga qual, com o número no fim (“eu acho que #1”)"),
    ("o imposto baixou de novo", "Não achei “o imposto baixou de novo” neste corte. As mais parecidas: “O imposto subiu de novo.”"),
    ("subiu de novo", "é só um pedaço de “O imposto subiu de novo.”"),
    ("eu acho que, eu acho que a conta não fecha", "ela tem “não”"),
    ("eu acho que #3", "não há a #3"),
])
def test_recusas_dizem_o_que_fazer_e_nao_mudam_nada(pronto, frase, motivo):
    antes = {a: a.read_bytes() for a in pronto.pasta.rglob("*") if a.is_file() and "agente" not in a.parts}
    r = pronto.aplicar(tirar_frases=(frase,))
    assert r.estado == "erro" and motivo in r.mensagem, r.mensagem
    assert {a: a.read_bytes() for a in antes} == antes and not (pronto.destino / "trabalho" / tiradas.ARQUIVO).exists()


def test_montagem_que_falha_devolve_a_frase(pronto):
    antes = {a: a.read_bytes() for a in (pronto.destino / "trabalho").glob("*.json")} | {
        pronto.destino / "corte.mp4": (pronto.destino / "corte.mp4").read_bytes()}
    pronto.deps.refazer_video = lambda p, n: "erro: sem espaço"
    r = pronto.aplicar(tirar_frases=("deixa eu beber uma água",))
    assert r.estado == "erro" and "sem espaço" in r.mensagem
    assert {a: a.read_bytes() for a in antes} == antes
    assert not (pronto.destino / "trabalho" / tiradas.ARQUIVO).exists()
    assert not list((pronto.pasta / "aprovados-anteriores").glob("*")) if (pronto.pasta / "aprovados-anteriores").exists() else True


def test_corte_mexido_ou_aprovado_so_pelo_painel(pronto):
    (pronto.destino / "post.md").write_text("meu texto", "utf-8")
    r = pronto.aplicar(tirar_frases=("deixa eu beber uma água",))
    assert r.estado == "erro" and "foi mudado" in r.mensagem and "água" in _legenda(pronto)


# --- escolher ---------------------------------------------------------------------------------------------------


def _falas(texto):
    from esteira.receita import Receita

    palavras = _palavras(texto)
    return tirar.Falas(palavras, Receita([(0.0, palavras[-1].fim)], [], []), [None] * len(palavras), "pt")


def test_pergunta_e_resposta_saem_juntas_mas_nao_uma_so():
    falas = _falas("Vamos lá. Quem fez o pão? Foi ele. Agora o preço.")
    with pytest.raises(tirar.ErroFrase, match="responde"):
        tirar.escolher(falas, ["quem fez o pão"])
    assert tirar.escolher(falas, ["foi ele", "quem fez o pão"]) == [(2, 7)]
    with pytest.raises(tirar.ErroFrase, match="tudo o que se ouve"):
        tirar.escolher(_falas("Vamos lá agora."), ["vamos lá agora"])
    with pytest.raises(tirar.ErroFrase, match="duas vezes"):
        tirar.escolher(falas, ["vamos lá", "Vamos lá."])


def test_pelo_painel_a_frase_vem_pelo_tempo():
    falas = _falas("Vamos lá. O pão subiu. Vamos lá.")
    assert tirar.escolher(falas, [(falas.palavras[5].inicio, falas.palavras[6].fim)]) == [(5, 6)]
    with pytest.raises(tirar.ErroFrase, match="não está mais"):
        tirar.escolher(falas, [(90.0, 91.0)])


def test_a_palavra_tocada_sai_e_as_outras_recusam():
    falas = _falas("Então, o pão, né, ficou quase de graça. Vamos lá agora.")
    p = falas.palavras
    assert tirar.escolher(falas, [(p[0].inicio, p[0].fim), (p[3].inicio, p[3].fim)]) == [(0, 0), (3, 3)]
    with pytest.raises(tirar.ErroFrase, match="só um pedaço"):
        tirar.escolher(falas, [(p[5].inicio, p[5].fim)])  # quase
    muito = _falas("Ficou muito, muito, muito caro. Vamos lá.")
    q = muito.palavras
    assert tirar.escolher(muito, [(q[1].inicio, q[1].fim), (q[2].inicio, q[2].fim)]) == [(1, 2)]
    with pytest.raises(tirar.ErroFrase):
        tirar.escolher(muito, [(q[1].inicio, q[3].fim)])  # as três: a frase perderia o "muito"


def test_a_frase_tirada_continua_fora_quando_o_comeco_muda(pronto):
    pronto.aplicar(tirar_frases=("deixa eu beber uma água",))
    r = pronto.aplicar(inicio=8.0)
    assert r.estado == "pronto", r.mensagem
    r = pronto.aplicar(inicio=2.0)
    assert r.estado == "pronto" and "água" not in _legenda(pronto)
    assert duracao_principal(ler_receita(pronto.destino / "trabalho")) < 15


def test_o_terminal_aceita_varias_frases():
    args = criar_parser().parse_args(["refazer", "x", "--numero", "2", "--tirar", "a", "--tirar", "b", "--devolver", "tudo"])
    assert args.tirar == ["a", "b"] and args.devolver == ["tudo"]
    ajuste = ajustes.ler_ajuste({"tirar_frases": args.tirar, "devolver_frases": args.devolver}, set())
    assert ajuste.tirar_frases == ("a", "b") and ajuste.muda_o_video and not ajuste.vazio


# --- no automático ----------------------------------------------------------------------------------------------


def _com_recomecos(*itens):
    return {**CORTE, "momentos": [], "recomecos": [{"fala": f, "em": e} for f, e in itens]}


def _fazer(mundo, tons, resposta):  # noqa: F811
    def transcrever(video, pasta, _progresso=None):
        (pasta / "transcricao").mkdir()
        palavras = [{"texto": p.texto, "inicio": p.inicio, "fim": p.fim} for p in _ditas()]
        (pasta / "transcricao" / "palavras.json").write_text(json.dumps(palavras), "utf-8")
        (pasta / "transcricao" / "texto.md").write_text(" ".join(FALA), "utf-8")

    vistas = []
    mundo.deps.transcrever, mundo.video = transcrever, tons
    mundo.ajustar(duracao_maxima=30.0, **mundo.chave)
    r = mundo.rodar(agente=Agente(cortes={"cortes": [_corte("O pão", 2.0, 18.4)]}, corte=lambda t: vistas.append(t) or resposta))
    destino = next(r.pasta.glob("01-*"))
    return r, " ".join(" ".join(c.linhas) for c in ler_receita(destino / "trabalho").legenda).casefold(), destino, vistas[0]


def test_no_automatico_so_sai_o_recomeco_que_a_regra_confirma(mundo, tons):  # noqa: F811
    mundo.chave = {"auto_recomecos": True}
    apontados = _com_recomecos(("eu acho que", 6.9), ("deixa eu beber", 2.4), ("o imposto", 4.6))
    r, legenda, destino, pergunta = _fazer(mundo, tons, apontados)
    assert r.estado == "pronto" and "recomecos" in pergunta
    assert legenda.count("eu acho que") == 1 and "deixa eu beber" in legenda and "o imposto subiu" in legenda
    assert [t.motivo for t in tiradas.valendo(destino / "trabalho")] == ["recomeço"]
    assert not (destino / "trabalho" / recomecos.ARQUIVO).exists()
    assert autoria.por_que_nao_refazer(destino, 1) is None
    assert any(a.startswith("Tirei “Eu acho que,”") for a in r.cortes[1]["avisos"])


def test_sem_a_chave_nada_e_perguntado_nem_tirado(mundo, tons):  # noqa: F811
    mundo.chave = {}
    r, legenda, destino, pergunta = _fazer(mundo, tons, _com_recomecos(("eu acho que", 6.9)))
    assert r.estado == "pronto" and "recomecos" not in pergunta
    assert legenda.count("eu acho que") == 2 and not (destino / "trabalho" / tiradas.ARQUIVO).exists()


# --- no painel --------------------------------------------------------------------------------------------------


def test_a_tela_mostra_cada_frase_e_o_que_da_para_fazer(pronto):
    corte = ajustes._corte(pronto.pasta, 1)
    itens = {i["texto"]: i for i in tirar.para_a_tela(pronto.pasta, corte, [])}
    assert [i for i in itens] == list(FALA)
    assert itens["Deixa eu beber uma água."]["porque_fica"] == ""
    conta = itens["Eu acho que, eu acho que a conta não fecha."]
    assert "não" in conta["porque_fica"] and conta["recomeco"]["texto"] == "Eu acho que,"
    assert [p["texto"] for p in conta["palavras"]] == conta["texto"].split() and conta["soltas"] == []
    assert conta["palavras"][0]["inicio"] == conta["inicio"] and conta["palavras"][-1]["fim"] == conta["fim"]
    agua = itens["Deixa eu beber uma água."]
    pronto.aplicar(tirar_frases=((agua["inicio"], agua["fim"]),))
    itens = tirar.para_a_tela(pronto.pasta, corte, [])
    assert [i["texto"] for i in itens if i["fora"]] == ["Deixa eu beber uma água."] and len(itens) == 5
