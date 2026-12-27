"""A palavra dita com mais força, com vozes de mentira de volume e tom conhecidos."""

import numpy as np

from esteira import enfase
from esteira.modelos import Cue, Palavra

TEXTO = ("quando cheguei aqui ninguém falava desse assunto porque parecia pequeno demais para alguém reparar "
         "mesmo assim continuei mostrando resultado toda semana naquele quadro branco").split()


def _voz(palavras, tom=120.0, volume=0.05, fortes=()):
    """Uma voz de dente de serra; `fortes`: posição -> (vezes o volume, semitons acima)."""
    som = np.zeros(int((palavras[-1].fim + 0.5) * enfase.TAXA), dtype=np.float32)
    for k, p in enumerate(palavras):
        ganho, sobe = dict(fortes).get(k, (1.0, 0.0))
        t = np.arange(int((p.fim - p.inicio) * enfase.TAXA)) / enfase.TAXA
        f = tom * 2 ** (sobe / 12) * (1 + 0.01 * np.sin(k))
        onda = sum(np.sin(2 * np.pi * f * n * t) / n for n in range(1, 8))
        de = int(p.inicio * enfase.TAXA)
        som[de:de + len(t)] = volume * ganho * (1 + 0.05 * np.cos(3 * k)) * onda
    return som


def _palavras(textos=TEXTO, passo=0.5, voz=""):
    return [Palavra(t, round(k * passo, 3), round(k * passo + 0.4, 3), voz) for k, t in enumerate(textos)]


def _escolher(palavras, som, idioma="pt"):
    medidas = [enfase.medir(som, p.inicio, p.fim) for p in palavras]
    return [palavras[k].texto for k in enfase.escolher(palavras, medidas, idioma)]


def test_mede_o_tom_e_o_volume():
    palavras = _palavras()
    som = _voz(palavras, tom=200.0, fortes=[(3, (2.0, 0.0))])
    normal, forte = enfase.medir(som, 1.0, 1.4), enfase.medir(som, 1.5, 1.9)
    assert abs(normal.tom - 12) < 0.5  # 200 Hz é uma oitava acima de 100 Hz
    assert 5 < forte.volume - normal.volume < 7


def test_destaca_a_palavra_dita_com_mais_forca():
    palavras = _palavras()
    assert _escolher(palavras, _voz(palavras, fortes=[(9, (2.2, 4.0))])) == ["pequeno"]


def test_sem_variacao_nenhuma_palavra_ganha_destaque():
    palavras = _palavras()
    assert _escolher(palavras, _voz(palavras)) == []


def test_no_maximo_uma_a_cada_oito_segundos_e_fica_a_mais_forte():
    palavras = _palavras(TEXTO * 2)
    som = _voz(palavras, fortes=[(1, (2.0, 2.0)), (9, (3.0, 5.0)), (32, (2.4, 3.0))])
    assert _escolher(palavras, som) == ["pequeno", palavras[32].texto]


def test_artigo_e_expressao_feita_nao_sao_enfase():
    textos = list(TEXTO)
    textos[9] = "para"
    palavras = _palavras(textos)
    assert _escolher(palavras, _voz(palavras, fortes=[(9, (2.5, 4.0))])) == []


def test_cada_pessoa_e_comparada_com_ela_mesma():
    """A convidada fala sempre mais alto que o apresentador: isso não é ênfase."""
    baixo, alta = _palavras(voz="A"), _palavras(voz="B")
    fim = baixo[-1].fim + 0.5
    alta = [Palavra(p.texto, p.inicio + fim, p.fim + fim, "B") for p in alta]
    som = np.concatenate([_voz(baixo)[:int(fim * enfase.TAXA)], _voz(_palavras(), tom=210.0, volume=0.2)])
    assert _escolher(baixo + alta, som) == []


def test_marca_a_palavra_na_tela_certa():
    cues = [Cue(0.0, 1.0, ["muito bom"], palavras=[[0.0, 0.4], [0.5, 1.0]]),
            Cue(1.0, 2.0, ["bom mesmo"], palavras=[[1.0, 1.4], [1.5, 2.0]]),
            Cue(2.0, 3.0, ["tela reescrita agora"], palavras=None)]
    marcadas = enfase.destacar(cues, [("bom,", 1.0), ("agora", 2.5)])
    assert [c.destaque for c in marcadas] == [None, "bom", None]
