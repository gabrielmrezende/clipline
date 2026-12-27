"""Separação de vozes sem conta: a lógica, com vozes de mentira. Os modelos de verdade não entram aqui."""

import tarfile
import wave

import numpy as np
import pytest

from esteira import vozes, vozes_locais
from esteira.vozes import ErroVozes

TAXA = vozes_locais.TAXA


def _unitario(*valores):
    v = np.array(valores, np.float32)
    return v / np.linalg.norm(v)


def _tom(frequencia, segundos):
    return 0.3 * np.sin(2 * np.pi * frequencia * np.arange(int(segundos * TAXA)) / TAXA).astype(np.float32)


def _medir_tom(amostras):
    """A "voz" de mentira é a frequência: a assinatura é o espectro em faixas de 100 Hz."""
    if len(amostras) < TAXA * 0.4:
        return None
    espectro = np.abs(np.fft.rfft(amostras[:TAXA * 30]))
    faixas = np.add.reduceat(espectro, np.arange(0, len(espectro), max(1, len(espectro) // 80)))[:80]
    return (faixas / np.linalg.norm(faixas)).astype(np.float32)


def _varredura_completa(v, limiar):
    """O agrupamento ingênuo, que o rápido precisa repetir."""
    s = (v @ v.T).astype(np.float64)
    np.fill_diagonal(s, -np.inf)
    tamanho, rotulos = np.ones(len(v)), np.arange(len(v))
    while True:
        i, j = np.unravel_index(int(np.argmax(s)), s.shape)
        if s[i, j] < limiar:
            return rotulos
        linha = (s[i] * tamanho[i] + s[j] * tamanho[j]) / (tamanho[i] + tamanho[j])
        s[i], s[:, i], s[j], s[:, j] = linha, linha, -np.inf, -np.inf
        s[i, i] = -np.inf
        tamanho[i] += tamanho[j]
        rotulos[rotulos == rotulos[j]] = rotulos[i]


def _grupos(rotulos):
    return {frozenset(np.flatnonzero(rotulos == r).tolist()) for r in np.unique(rotulos)}


@pytest.mark.parametrize("semente", range(4))
def test_agrupar_rapido_junta_igual_ao_que_varre_tudo(semente):
    sorteio = np.random.default_rng(semente)
    centros = sorteio.normal(size=(4, 24))
    v = np.concatenate([c + sorteio.normal(scale=1.1, size=(30, 24)) for c in centros]).astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    assert _grupos(vozes_locais.agrupar(v, 0.3)) == _grupos(_varredura_completa(v, 0.3))


def test_episodio_de_duas_horas_mede_pedacos_curtos():
    turnos = [(k * 10.0, k * 10.0 + 9.5) for k in range(720)]
    fala = sum(b - a for a, b in turnos)
    pedacos = vozes_locais.em_pedacos(turnos, max(vozes_locais.PEDACO, fala / vozes_locais.MAXIMO_DE_PEDACOS))
    assert max(b - a for a, b, _ in pedacos) < 1.7  # com o teto de 600 do original, seriam 9,5 s
    assert sum(b - a for a, b, _ in pedacos) == pytest.approx(fala)


def _juntar(tempos_e_medidas, pessoas=None):
    """Uma voz por item, cada uma num turno só, com a assinatura dada."""
    turnos, medidas, inicio = [], {}, 0.0
    for voz, (segundos, medida) in enumerate(tempos_e_medidas):
        turnos.append((inicio, inicio + segundos, voz))
        medidas[inicio] = (segundos, medida)
        inicio += segundos + 1

    def medir(trechos):
        soma = sum(medidas[a][0] * medidas[a][1] for a, _ in trechos)
        return soma / np.linalg.norm(soma)

    soltas = [m for _, m in tempos_e_medidas]
    return [v for *_, v in vozes_locais.resolver_vozes(turnos, soltas, medir, pessoas)]


def _com_cosseno(c):
    return _unitario(c, np.sqrt(1 - c * c), 0)


def test_duas_pessoas_parecidas_no_mesmo_estudio_ficam_separadas():
    """0,76 foi o máximo medido entre duas mulheres no mesmo estúdio: com o limite antigo (0,62), viravam uma só."""
    assert len(set(_juntar([(300, _unitario(1, 0, 0)), (200, _com_cosseno(0.76))]))) == 2
    assert len(set(_juntar([(300, _unitario(1, 0, 0)), (200, _com_cosseno(0.83))]))) == 1


def test_fala_curta_vai_para_a_voz_mais_parecida_e_barulho_sai():
    ana, bia = _unitario(1, 0, 0), _unitario(0, 1, 0)
    assert _juntar([(60, ana), (60, bia), (1.0, _unitario(0.3, 0.5, 0.8))]) == [0, 1, 1]
    assert _juntar([(60, ana), (60, bia), (1.0, _unitario(0.1, 0.05, 1))]) == [0, 1]
    assert _juntar([(60, ana), (60, bia), (6.0, _unitario(0.3, 0.5, 0.9))]) == [0, 1, 2]  # falou pouco, mas é outra


def test_sobras_em_pedacos_soltos_nao_viram_pessoa():
    """Riso e fala por cima somam segundos, mas nunca uma fala seguida: cada pedaço vai para quem ele mais parece."""
    ana, bia, sobra = _unitario(1, 0, 0), _unitario(0, 1, 0), 9
    turnos = [(0, 60, 1), (60, 120, 2)] + [(130 + 5 * k, 131.5 + 5 * k, sobra) for k in range(10)]
    medidas = [ana, bia] + [_unitario(0.6, 0.3, 0.5), _unitario(0.2, 0.7, 0.5)] * 5
    achados = vozes_locais.resolver_vozes(
        turnos, medidas, lambda trechos: {0: ana, 60: bia}.get(trechos[0][0], _unitario(0.5, 0.5, 0.6)))
    assert [v for *_, v in achados] == [1, 2] + [1, 2] * 5


def test_pessoas_limita_quantas_vozes_ficam():
    itens = [(60, _unitario(1, 0, 0)), (50, _unitario(0, 1, 0)), (9, _unitario(0.4, 0.1, 1))]
    assert _juntar(itens) == [0, 1, 2]
    assert _juntar(itens, pessoas=2) == [0, 1, 0]
    assert _juntar(itens, pessoas=5) == [0, 1, 2]  # não inventa quem não achou


def test_diarizar_conta_as_pessoas_e_acerta_as_trocas():
    vozes_no_audio = [(300, 9), (900, 12), (300, 3), (2100, 10), (900, 2), (300, 6)]
    audio, turnos, inicio = [], [], 0.0
    for frequencia, segundos in vozes_no_audio:
        audio.append(_tom(frequencia, segundos))
        turnos.append((inicio, inicio + segundos))
        inicio += segundos
    achados = vozes_locais.diarizar(np.concatenate(audio), turnos, _medir_tom)
    ordem = [v for *_, v in achados]
    assert [ordem.index(v) for v in ordem] == [0, 1, 0, 3, 1, 0]
    assert [(a, b) for a, b, _ in achados] == turnos


def test_turnos_da_mesma_voz_se_emendam_e_piscadas_somem():
    assert vozes_locais.arrumar([(0, 2, 7), (2.2, 4, 7), (4.1, 4.2, 9), (5, 6, 7)]) == [(0, 4, 7), (5, 6, 7)]


def test_audio_da_fala_sobreposta_nao_conta_como_amostra():
    limpos = vozes_locais.sozinhos([(0, 10, 1), (4, 6, 2), (12, 14, 2)])
    assert limpos == {1: [(0, 4), (6, 10)], 2: [(12, 14)]}


# --- modelos ---


def _pacote(pasta, conteudo=b"modelo"):
    origem = pasta / "model.onnx"
    origem.write_bytes(conteudo)
    pacote = pasta / "pacote.tar.bz2"
    with tarfile.open(pacote, "w:bz2") as aberto:
        aberto.add(origem, f"{vozes_locais.PASTA_SEGMENTACAO}/model.onnx")
    return pacote.read_bytes()


def test_modelo_trocado_no_caminho_nao_e_usado(tmp_path):
    modelos = tmp_path / "modelos"
    with pytest.raises(ErroVozes, match="SHA-256"):
        vozes_locais.garantir_modelos(modelos, lambda url, destino: destino.write_bytes(b"outra coisa"), lambda _: None)
    assert list(modelos.iterdir()) == []


def test_modelos_baixados_uma_vez_e_conferidos(tmp_path, monkeypatch):
    pacote = _pacote(tmp_path)
    modelos, pedidos = tmp_path / "modelos", []

    def baixar(url, destino):
        pedidos.append(url)
        destino.write_bytes(pacote if url.endswith(".bz2") else b"assinatura")

    import hashlib
    for nome, conteudo in (("SHA_PACOTE", pacote), ("SHA_SEGMENTACAO", b"modelo"), ("SHA_ASSINATURA", b"assinatura")):
        monkeypatch.setattr(vozes_locais, nome, hashlib.sha256(conteudo).hexdigest())
    for _ in range(2):
        segmentacao, assinatura = vozes_locais.garantir_modelos(modelos, baixar, lambda _: None)
    assert (segmentacao.read_bytes(), assinatura.read_bytes()) == (b"modelo", b"assinatura")
    assert len(pedidos) == 2 and all(u.startswith("https://github.com/k2-fsa/sherpa-onnx/releases/") for u in pedidos)
    assert sorted(p.name for p in modelos.iterdir()) == sorted([segmentacao.name, assinatura.name])


def test_sem_internet_diz_o_que_houve(tmp_path):
    def cai(url, destino):
        raise OSError("sem rede")

    with pytest.raises(ErroVozes, match="não consegui baixar.*sem rede"):
        vozes_locais.garantir_modelos(tmp_path, cai, lambda _: None)


def test_wav_de_outro_formato_e_recusado(tmp_path):
    arquivo = tmp_path / "a.wav"
    with wave.open(str(arquivo), "wb") as saida:
        saida.setnchannels(2)
        saida.setsampwidth(2)
        saida.setframerate(44100)
        saida.writeframes(b"\0" * 400)
    with pytest.raises(ErroVozes, match="16 kHz"):
        vozes_locais._ler_wav(arquivo)


# --- qual caminho ---


@pytest.mark.parametrize("token,pyannote,local,dispositivo,esperado", [
    (True, True, True, "auto", "pyannote"),  # quem já usa continua igual
    (True, False, True, "auto", "local"),
    (False, True, True, "auto", "local"),
    (False, False, True, "cpu", "local"),
    (True, True, True, "cuda", "pyannote"),
])
def test_escolhe_o_caminho(monkeypatch, token, pyannote, local, dispositivo, esperado):
    monkeypatch.setenv("HF_TOKEN", "hf_x" if token else "")
    monkeypatch.setattr(vozes, "_tem_pyannote", lambda: pyannote)
    monkeypatch.setattr(vozes_locais, "disponivel", lambda: local)
    monkeypatch.setattr(vozes_locais, "criar_diarizador", lambda avisar: "local")
    monkeypatch.setattr(vozes, "_criar_pyannote", lambda dispositivo, avisar: "pyannote")
    assert vozes.criar_pipeline(dispositivo) == esperado


def test_sem_nenhum_caminho_ensina_o_que_nao_pede_conta(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr(vozes_locais, "disponivel", lambda: False)
    with pytest.raises(ErroVozes, match=r"\.\[vozes-locais\]"):
        vozes.criar_pipeline()
