"""A divisão da fala em telas: nada solto, nada que pisca, nenhum corte feio."""

import pytest

from esteira import quebra
from esteira.legenda import montar_cues
from esteira.modelos import Palavra
from esteira.quebra import Falada

MEDIDA = quebra.Medida(len, limite=28, alvo=24)


def _fala(texto, passo=0.3, pausas=None, vozes=None):
    """Uma palavra a cada `passo` segundos; `pausas`: silêncio depois da palavra de índice k."""
    t, saida = 0.0, []
    for k, palavra in enumerate(texto.split()):
        saida.append(Falada(palavra, round(t, 3), round(t + passo, 3), (vozes or {}).get(k, "")))
        t += passo + (pausas or {}).get(k, 0.0)
    return saida


def _telas(fala, idioma="en", medida=MEDIDA, nomes=()):
    q = quebra.Quebra(fala, idioma, nomes)
    return [" ".join(p.texto for p in fala[i:j]) for i, j in quebra.dividir(q, medida)]


def _leitura(fala, idioma):
    q = quebra.Quebra(fala, idioma)
    telas = quebra.dividir(q, MEDIDA)
    return quebra.medir([fala[i:j] for i, j in telas], quebra.tempos(q, telas), idioma)


def test_nao_deixa_a_ultima_palavra_sozinha():
    telas = _telas(_fala("You know, show my sense of humor."))
    assert all(len(t.split()) > 1 for t in telas)
    assert telas[-1].endswith("humor.")


@pytest.mark.parametrize(
    "idioma, texto, juntos",
    [
        ("en", "I looked at him because the door of the room was open", ["the door", "of the room"]),
        ("pt", "ela falou que a conquista de mercado foi por causa da ideia dela", ["a conquista", "da ideia"]),
        ("es", "me dijo que la casa de los abuelos estaba en el pueblo", ["la casa", "los abuelos", "el pueblo"]),
        ("en", "and that is when Reid Wiseman made some sort of joke", ["Reid Wiseman"]),
        ("en", "it took us 45 minutes to walk back to the station again", ["45 minutes"]),
        ("pt", "quem me contou isso foi a Ana de Souza no fim do ano", ["Ana de Souza"]),
    ],
)
def test_nao_parte_artigo_nome_nem_numero(idioma, texto, juntos):
    telas = _telas(_fala(texto), idioma)
    for expressao in juntos:
        assert any(expressao in t for t in telas), telas


def test_prefere_cortar_na_pontuacao():
    telas = _telas(_fala("And it was cold, so we stayed under the rock all night long."))
    assert telas[0].endswith("cold,")


def test_a_fala_longa_nao_tem_defeito_que_se_meca():
    texto = (
        "And I remember going into my interview, for some reason, the last thing I thought before I walked in the door "
        "was, don't make any jokes. Because I was so worried I was going to say something sarcastic or whatever."
    )
    leitura = _leitura(_fala(texto, 0.22), "en")
    assert leitura.telas >= 8
    assert (leitura.palavra_solta, leitura.piscam, leitura.corte_ruim) == (0, 0, 0)


def test_medir_ve_os_defeitos_da_quebra_antiga():
    fala = _fala("show my sense of humor.", 0.2)
    leitura = quebra.medir([fala[:4], fala[4:]], [(0.0, 0.8), (0.8, 1.0)], "en")
    assert (leitura.palavra_solta, leitura.piscam, leitura.corte_ruim) == (1, 1, 1)


def test_resposta_de_uma_palavra_pode_ficar_sozinha():
    telas = _telas(_fala("Do you still want to come down to Houston? Absolutely. I was so happy that day.", pausas={8: 0.4, 9: 0.4}))
    assert "Absolutely." in telas


def test_troca_de_voz_comeca_outra_tela():
    fala = _fala("we get to make the calls you made the bad ones", vozes={k: "A" if k < 6 else "B" for k in range(11)})
    telas = _telas(fala)
    assert any(t.endswith("the calls") for t in telas) and any(t.startswith("you made") for t in telas)


def test_o_aham_de_quem_ouve_nao_vira_tela():
    fala = _fala("It was cold. Yeah. And we stayed there.", 0.25)
    fala[3] = Falada("Yeah.", fala[3].inicio, fala[3].inicio + 0.1)
    fala[4] = Falada("And", fala[3].inicio + 0.12, fala[4].fim)
    assert "Yeah." not in [p.texto for p in quebra.limpar(fala, "en")]
    pergunta = _fala("Was it cold? Yeah. And we stayed there.", 0.25)
    assert "Yeah." in [p.texto for p in quebra.limpar(pergunta, "en")]


def test_uma_palavra_de_voz_trocada_no_meio_da_frase_e_tremor_da_medicao():
    vozes = {k: "B" if k == 2 else "A" for k in range(8)}
    limpas = quebra.limpar(_fala("I was just looking at the sky.", vozes=vozes), "en")
    assert {p.voz for p in limpas} == {"A"}


def test_tela_espera_no_silencio_curto_e_nunca_cobre_a_seguinte():
    fala = _fala("He was so tired. Then we walked home.", 0.25, pausas={3: 0.3})
    q = quebra.Quebra(fala, "en")
    telas = quebra.dividir(q, MEDIDA)
    tempos = quebra.tempos(q, telas)
    assert tempos[0][1] == pytest.approx(tempos[1][0])
    assert all(a[1] <= b[0] + 1e-9 for a, b in zip(tempos, tempos[1:]))


def test_tela_que_piscaria_toma_um_instante_das_vizinhas():
    tempos = quebra._emprestar([(0.0, 1.0), (1.0, 1.2), (1.2, 2.5)])
    assert tempos[1][1] - tempos[1][0] >= quebra.TELA_MINIMA - 1e-9
    assert tempos[0][1] == tempos[1][0] and tempos[1][1] == tempos[2][0]
    assert max(abs(a - b) for a, b in zip(tempos[1], (1.0, 1.2))) <= quebra.EMPRESTIMO + 1e-9


def test_tempos_fora_de_ordem_e_palavras_espremidas_nao_quebram():
    fala = [Falada(p, t, t) for p, t in zip("I would go to the party and all that".split(), [0.1] * 6 + [0.05, 0.2, 0.3])]
    q = quebra.Quebra(quebra.em_ordem(fala), "en")
    telas = quebra.dividir(q, MEDIDA)
    assert telas[0][0] == 0 and telas[-1][1] == len(fala)


def test_idioma_sem_lista_ainda_divide():
    texto = "w tym roku pojechaliśmy nad morze i na wyspę do naszych przyjaciół"
    telas = _telas(_fala(texto), "pl")
    assert " ".join(telas) == texto
    assert not any(t.split()[-1] in ("w", "i", "na", "do", "nad") for t in telas), telas


# --- o fim de uma ideia e o começo de outra ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "idioma, texto, juntas",
    [
        # Vídeo 01, 0:12: a tela era "muestran tu portafolio, hablan".
        ("es", "Cuestionan dos veces el sentido que sabes hacer, muestran tu portafolio, hablan de tu proyecto.", "portafolio, hablan"),
        ("es", "Así lo somos, pero no necesariamente tiene que ser un obstáculo.", "somos, pero"),
        ("pt", "O professor lê, devolve para ele, ele joga na lata política.", "lê, devolve"),
        ("en", "We walked back to the station, nobody said a single word on the way.", "station, nobody"),
        ("fr", "On allait chercher l'eau dans les puits, personne ne nous disait rien.", "puits, personne"),
        # Sem vírgula nenhuma, quem avisa é o "e": "directivos además", "rudezas y ella".
        ("pt", "ela falou sobre toda essa informação e disse que mesmo assim a gente tinha que voltar", "informação e disse"),
    ],
)
def test_o_fim_de_uma_ideia_nao_divide_a_tela_com_o_comeco_de_outra(idioma, texto, juntas):
    telas = _telas(_fala(texto), idioma)
    assert not any(juntas in t for t in telas), telas


def test_a_abertura_curta_fica_com_a_frase_que_ela_abre():
    telas = _telas(_fala("Fábio, quais são as habilidades que o estudante aprende?"), "pt")
    assert telas[0].startswith("Fábio, quais são")


def test_o_ou_com_reticencias_e_da_ideia_seguinte():
    """Vídeo 05, 0:16: a tela era "que você beba um pouco ou" e a seguinte começava em "em níveis"."""
    fala = _fala("e disse que mesmo que você beba um pouco ou... em níveis consideráveis há riscos", pausas={9: 0.22})
    telas = _telas(fala, "pt")
    assert any("ou... em níveis" in t for t in telas), telas


def test_a_virgula_depois_do_que_e_hesitacao():
    telas = _telas(_fala("como muito grave porque indica que, no fim das contas, acabou sendo assim"), "pt")
    assert not any(t.endswith("que,") for t in telas), telas


def test_a_tela_nao_fica_parada_quando_a_pessoa_estica_a_palavra():
    """Vídeo 11, 0:47: "por ser essa, digamos assim," ficava 4,4 segundos sem mudar. Os tempos são os da transcrição."""
    tempos = [(45.78, 46.34), (46.34, 46.68), (46.68, 47.74), (47.76, 49.16), (49.61, 50.01), (50.19, 50.91), (50.91, 51.75)]
    fala = [Falada(p, *t) for p, t in zip("por ser essa, digamos assim, essa enciclopédia".split(), tempos)]
    q = quebra.Quebra(fala, "pt")
    duracoes = [b - a for a, b in quebra.tempos(q, quebra.dividir(q, MEDIDA))]
    assert max(duracoes) < 3.0, duracoes


def test_a_tela_com_uma_palavra_solta_antes_do_silencio_espera_a_frase():
    fala = _fala("do interesse deles e também alguma coisa que dá certo", pausas={3: 3.2})
    q = quebra.Quebra(fala, "pt")
    telas = quebra.dividir(q, MEDIDA)
    textos = [" ".join(p.texto for p in fala[i:j]) for i, j in telas]
    n = next(n for n, t in enumerate(textos) if t.startswith("e também"))
    assert quebra.tempos(q, telas)[n][0] == pytest.approx(fala[4].inicio - quebra.ANTES_DA_FALA)


@pytest.mark.parametrize(
    "idioma, texto, juntos",
    [
        ("fr", "Quand j'étais jeune il n'y avait pas de cabinet de toilettes dans les maisons du village",
         ["de cabinet", "les maisons"]),
        ("it", "una frase in italiano con tutti gli articoli della lingua messa nelle liste di quebra", ["gli articoli", "della lingua"]),
        ("de", "wir sind mit dem Auto in die Stadt gefahren weil der Zug an diesem Tag nicht kam", ["dem Auto", "die Stadt", "der Zug"]),
    ],
)
def test_frances_italiano_e_alemao_tambem_nao_partem_o_artigo(idioma, texto, juntos):
    telas = _telas(_fala(texto), idioma)
    for expressao in juntos:
        assert any(expressao in t for t in telas), telas


def test_a_palavra_que_a_transcricao_separou_nao_muda_de_tela():
    telas = _telas(_fala("Il n 'y avait pas d 'eau à terre et on allait chercher l 'eau dans les puits du village"), "fr")
    assert not any(t.startswith("'") for t in telas), telas
    telas = _telas(_fala("The view transition works from yuna .com only when it is 100 % on the same domain"), "en")
    assert not any(t.startswith((".com", "%")) for t in telas), telas


def test_a_voz_que_muda_depois_do_artigo_e_medicao_fora_do_lugar():
    fala = _fala("para a Thais qual é a importância dos dados abertos", vozes={k: "A" if k < 6 else "B" for k in range(10)})
    assert not any(t.endswith(" a") for t in _telas(fala, "pt"))


# --- na legenda do corte -----------------------------------------------------------------------------------------


def _palavras(texto, passo=0.3):
    return [Palavra(p.texto, p.inicio, p.fim) for p in _fala(texto, passo)]


def test_a_quebra_de_sempre_nao_muda():
    """O resultado de antes, palavra por palavra: quem não mexeu no clipline.toml não vê diferença."""
    cues = montar_cues(_palavras("You know, show my sense of humor. And it was fine."), [(0.0, 10.0)])
    assert [c.linhas for c in cues] == [["you know, show my sense of"], ["humor"], ["and it was fine"]]


def test_equilibrada_guarda_a_caixa_da_frase_quando_o_estilo_pede():
    palavras = _palavras("I was cold. Then Kayla called me, right after the parade.")
    com = montar_cues(palavras, [(0.0, 10.0)], ["Kayla"], "equilibrada", frase=True, idioma="en")
    sem = montar_cues(palavras, [(0.0, 10.0)], ["Kayla"], "equilibrada", frase=False, idioma="en")
    texto = " ".join(" ".join(c.linhas) for c in com)
    assert texto == "I was cold. Then Kayla called me, right after the parade."
    assert " ".join(" ".join(c.linhas) for c in sem).startswith("I was cold then Kayla called me")
    assert [c.originais for c in com] == [c.originais for c in sem]


def test_artigo_antes_de_uma_pausa_longa_nao_fica_pendurado_na_frase_anterior():
    """"Sempre me saio bem. A... minha ideia": o "A" é da frase que vem, mesmo com 5 segundos de pausa no meio."""
    antes, depois = _fala("e sempre me saio bem. A"), _fala("minha ideia não era empreender.")
    atraso = antes[-1].fim + 5.2 - depois[0].inicio
    fala = antes + [quebra.Falada(p.texto, p.inicio + atraso, p.fim + atraso) for p in depois]
    telas = _telas(fala, "pt")
    assert not any(t.endswith(" A") or t == "A" for t in telas), telas
    assert any(t.startswith("A minha") for t in telas), telas
