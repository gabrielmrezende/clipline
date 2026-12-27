"""A narração por computador: o texto por extenso, o corte em frases e a emenda do som, com uma voz de mentira.

O último teste usa o modelo de verdade e só roda onde ele já foi baixado."""

import hashlib
import inspect
import re
import subprocess
import sys
import wave
from dataclasses import fields
from types import SimpleNamespace

import numpy as np
import pytest

from esteira.downloads import Arquivo, ErroDownload
from esteira.estudio import voz
from esteira.estudio.por_extenso import IDIOMAS, falar, inteiro, ordinal
from esteira.estudio.som import TAXA
from esteira.estudio.voz import AVISO, Cancelado, ErroVoz, em_frases, narrar

DE_ORIGEM = 44100


# --- o texto antes da voz ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("idioma", "escrito", "dito"), [
    ("pt", "Custa R$ 1.299,90.", "Custa mil duzentos e noventa e nove reais e noventa centavos."),
    ("pt", "R$ 1, R$ 0,50 e R$ 1.000.000", "um real, cinquenta centavos e um milhão de reais"),
    ("pt", "R$ 2,5 milhões e US$ 3 mil", "dois vírgula cinco milhões de reais e três mil dólares"),
    ("en", "It costs $1,299.90.", "It costs one thousand two hundred ninety-nine dollars and ninety cents."),
    ("en", "R$ 5, $2.5 million and $3B", "five reais, two point five million dollars and three billion dollars"),
    ("es", "Cuesta 1.299,90 €.", "Cuesta mil doscientos noventa y nueve euros y noventa céntimos."),
    ("es", "$ 1,299.90", "mil doscientos noventa y nueve dólares y noventa centavos"),
    ("fr", "Ça coûte 1 299,90 €.",
     "Ça coûte mille deux cent quatre-vingt-dix-neuf euros et quatre-vingt-dix centimes."),
    ("fr", "3 millions d'euros", "trois millions d'euros"),
])
def test_moeda(idioma, escrito, dito):
    assert falar(escrito, idioma) == dito


@pytest.mark.parametrize(("idioma", "escrito", "dito"), [
    ("pt", "50%", "cinquenta por cento"), ("pt", "de 10-20%", "de dez a vinte por cento"),
    ("pt", "0,5 %", "zero vírgula cinco por cento"),
    ("en", "50%", "fifty percent"), ("en", "0.5%", "zero point five percent"),
    ("es", "50%", "cincuenta por ciento"), ("es", "21 %", "veintiuno por ciento"),
    ("fr", "50 %", "cinquante pour cent"),
])
def test_porcentagem(idioma, escrito, dito):
    assert falar(escrito, idioma) == dito


@pytest.mark.parametrize(("idioma", "escrito", "dito"), [
    ("pt", "3,5 km", "três vírgula cinco quilômetros"), ("pt", "1 kg", "um quilo"), ("pt", "2 h", "duas horas"),
    ("pt", "120 km/h", "cento e vinte quilômetros por hora"), ("pt", "-5°C", "menos cinco graus Celsius"),
    ("pt", "80 m²", "oitenta metros quadrados"),
    ("pt", "3,25 e 3,05", "três vírgula vinte e cinco e três vírgula zero cinco"),
    ("en", "3.5 km", "three point five kilometers"), ("en", "60 mph", "sixty miles per hour"),
    ("es", "3,5 km", "tres coma cinco kilómetros"), ("es", "21 km", "veintiún kilómetros"),
    ("fr", "3,5 km", "trois virgule cinq kilomètres"),
])
def test_medida(idioma, escrito, dito):
    assert falar(escrito, idioma) == dito


@pytest.mark.parametrize(("idioma", "escrito", "dito"), [
    ("pt", "Às 14h30", "Às quatorze e trinta"), ("pt", "2h30 de prova", "duas horas e trinta minutos de prova"),
    ("pt", "das 9h às 18h", "das nove horas às dezoito horas"),
    ("pt", "às 00:30 ou às 1h", "à zero hora e trinta minutos ou à uma hora"),
    ("en", "At 2:30 pm", "At two thirty P M"), ("en", "14:30", "fourteen thirty"), ("en", "9:05", "nine oh five"),
    ("en", "9:00", "nine o'clock"), ("es", "a las 14:30", "a las catorce y treinta"),
    ("fr", "À 14h30", "À quatorze heures trente"), ("fr", "à 21h", "à vingt et une heures"),
])
def test_hora(idioma, escrito, dito):
    assert falar(escrito, idioma) == dito


@pytest.mark.parametrize(("idioma", "escrito", "dito"), [
    ("pt", "25/12/2026", "vinte e cinco de dezembro de dois mil e vinte e seis"),
    ("pt", "1º de janeiro de 1998", "primeiro de janeiro de mil novecentos e noventa e oito"),
    ("pt", "2026-12-25", "vinte e cinco de dezembro de dois mil e vinte e seis"),
    ("pt", "de 2020-2024", "de dois mil e vinte a dois mil e vinte e quatro"),
    ("en", "12/25/2026", "December twenty-fifth, twenty twenty-six"),
    ("en", "25/12/2026", "December twenty-fifth, twenty twenty-six"),
    ("en", "July 4, 1998", "July fourth, nineteen ninety-eight"), ("en", "in 2005", "in two thousand five"),
    ("en", "the 1990s", "the nineteen nineties"),
    ("es", "25/12/2026", "veinticinco de diciembre de dos mil veintiséis"),
    ("fr", "25/12/2026", "vingt-cinq décembre deux mille vingt-six"),
    ("fr", "le 1er janvier", "le premier janvier"),
])
def test_data(idioma, escrito, dito):
    assert falar(escrito, idioma) == dito


@pytest.mark.parametrize(("idioma", "escrito", "dito"), [
    ("pt", "o 1º e a 2ª", "o primeiro e a segunda"), ("pt", "a 105ª edição", "a centésima quinta edição"),
    ("pt", "o nº 5", "o número cinco"), ("pt", "século XXI", "século vinte e um"),
    ("pt", "Dom Pedro II e Luís XIV", "Dom Pedro segundo e Luís quatorze"),
    ("en", "the 1st, 22nd and 30th", "the first, twenty-second and thirtieth"), ("en", "No. 5", "number five"),
    ("en", "Elizabeth II", "Elizabeth the second"),
    ("es", "el 1er lugar y la 3ª", "el primer lugar y la tercera"), ("es", "el nº 5", "el número cinco"),
    ("fr", "le 1er, la 1re et le 21e", "le premier, la première et le vingt et unième"), ("fr", "n° 5", "numéro cinq"),
    ("fr", "le XXe siècle", "le vingtième siècle"),
])
def test_ordinal_e_numero_de_ordem(idioma, escrito, dito):
    assert falar(escrito, idioma) == dito


@pytest.mark.parametrize(("idioma", "escrito", "dito"), [
    ("pt", "Os EUA e a ONU", "Os Estados Unidos e a onu"), ("pt", "a NASA e o PIB", "a nasa e o pib"),
    ("pt", "O INSS e o FGTS", "O í êne ésse ésse e o éfe gê tê ésse"), ("pt", "GPT-4", "gê pê tê quatro"),
    ("pt", "Dr. João, a Sra. Ana etc.", "doutor João, a senhora Ana etcétera."),
    ("en", "The USA and NASA", "The U S A and nasa"),
    ("en", "Dr. Smith vs. Mr. Jones", "Doctor Smith versus Mister Jones"),
    ("es", "EE. UU. y la ONU", "Estados Unidos y la onu"), ("es", "el Sr. López", "el señor López"),
    ("fr", "M. Dupont et Mme Durand", "monsieur Dupont et madame Durand"), ("fr", "la SNCF", "la esse enne cé effe"),
])
def test_sigla_e_abreviacao(idioma, escrito, dito):
    assert falar(escrito, idioma) == dito


def test_enfase_em_maiusculas_nao_vira_sigla():
    assert falar("NUNCA FAÇA ISSO EM CASA!", "pt") == "nunca faça isso em casa!"
    assert falar("Eu NÃO vou, e ela TAMBÉM não.", "pt") == "Eu não vou, e ela também não."
    assert falar("This is the BEST thing. STOP NOW!", "en") == "This is the best thing. stop now!"


@pytest.mark.parametrize("idioma", IDIOMAS)
def test_endereco_emoji_e_marcacao_nao_sao_lidos(idioma):
    dito = falar("**Olá** 😀👍🏽 https://www.exemplo.com.br/pagina?id=12&x=ab <laugh> #podcast 1️⃣ 🇧🇷", idioma)
    assert "http" not in dito and "pagina" not in dito and "laugh" not in dito
    assert dito.startswith("Olá exemplo ") and dito.endswith(" podcast")
    assert falar("🚀🚀", idioma) == ""


@pytest.mark.parametrize("idioma", IDIOMAS)
def test_nada_que_a_voz_teria_de_adivinhar_sobra(idioma):
    texto = ("(11) 99999-1234, 01310-100, 123.456.789-00, 007, 1920x1080, 3x, 1/2, 9/10, 24/7, 2+2=4, A&B, 10ºC, "
             "½, B2B, 4K, 1.234.567,89, 1,234,567.89, 99999999999999999999, 31/02/2026, 99:99, R$, %, 5%5, 1-2-3, ²³, "
             "@fulano, a_b, 12h61")
    dito = falar(texto, idioma)
    assert not re.search(r"[\d$%@#&+=/_*<>°ºª²³]", dito), dito


def test_numeros_que_costumam_sair_errado():
    assert [inteiro(n, "pt") for n in (100, 101, 1100, 1101, 1200, 2026)] == [
        "cem", "cento e um", "mil e cem", "mil cento e um", "mil e duzentos", "dois mil e vinte e seis"]
    assert [inteiro(n, "fr") for n in (71, 80, 81, 91, 200, 201, 80_000)] == [
        "soixante et onze", "quatre-vingts", "quatre-vingt-un", "quatre-vingt-onze", "deux cents", "deux cent un",
        "quatre-vingt mille"]
    assert [inteiro(n, "es", antes_de_nome=False) for n in (1, 21, 31, 100, 1_000_000)] == [
        "uno", "veintiuno", "treinta y uno", "cien", "un millón"]
    assert falar("2 mil pessoas, 21 mulheres, 2 dias e 200 casas", "pt") == (
        "duas mil pessoas, vinte e uma mulheres, dois dias e duzentas casas")
    assert falar("200 personas y 21 casas", "es") == "doscientas personas y veintiuna casas"
    assert [ordinal(n, "en") for n in (5, 9, 12, 20, 21, 100)] == [
        "fifth", "ninth", "twelfth", "twentieth", "twenty-first", "one hundredth"]
    assert [ordinal(n, "fr") for n in (3, 5, 9, 16, 80)] == [
        "troisième", "cinquième", "neuvième", "seizième", "quatre-vingtième"]


# --- frases --------------------------------------------------------------------------------------------------------


def test_frases_nao_quebram_em_abreviacao_nem_em_numero():
    texto = ("Título\n\nO Dr. João chegou às 9 a.m. de hoje. Custou R$ 1.299,90! J. R. R. Tolkien sabia? "
             "Isso etc. e tal... “Acabou.” Fim")
    assert em_frases(texto) == [
        ("Título", True), ("O Dr. João chegou às 9 a.m. de hoje.", False), ("Custou R$ 1.299,90!", False),
        ("J. R. R. Tolkien sabia?", False), ("Isso etc. e tal...", False), ("“Acabou.”", False), ("Fim", True)]
    assert [f for f, _ in em_frases("The U.S. Army came to the U.S. It was big. No. 5 won.")] == [
        "The U.S. Army came to the U.S.", "It was big.", "No. 5 won."]


# --- a emenda, com uma voz de mentira ------------------------------------------------------------------------------


class VozDeMentira:
    """Um tom do tamanho do texto, com silêncio desigual em volta. `seca`: sem silêncio, cortado no meio da onda."""

    def __init__(self, taxa=DE_ORIGEM, seca=False):
        self.taxa, self.seca, self.ditos = taxa, seca, []

    def __call__(self, dito):
        self.ditos.append(dito)
        antes, fala, depois = 0.1 + 0.05 * (len(self.ditos) % 3), len(dito) * 0.02, 0.3
        tom = 0.4 * np.cos(2 * np.pi * 220 * np.arange(int(fala * self.taxa)) / self.taxa)
        if self.seca:
            return tom, self.taxa
        return np.concatenate([np.zeros(int(antes * self.taxa)), tom, np.zeros(int(depois * self.taxa))]), self.taxa


def _ler(arquivo):
    with wave.open(str(arquivo), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (TAXA, 1, 2)
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767


@pytest.mark.parametrize("taxa", [24000, DE_ORIGEM, TAXA])
def test_cada_frase_volta_com_o_tempo_em_que_e_dita(tmp_path, taxa):
    feita = narrar("Primeira frase aqui. E a segunda? Fim.\n\nOutro parágrafo.", "pt", tmp_path / "n.wav",
                   sintetizar=VozDeMentira(taxa))
    som = _ler(feita.arquivo)
    assert len(som) == round(feita.duracao_us * TAXA / 1_000_000)
    assert [f.texto for f in feita.frases] == ["Primeira frase aqui.", "E a segunda?", "Fim.", "Outro parágrafo."]
    fim_de_antes = 0
    for frase in feita.frases:
        assert fim_de_antes <= frase.inicio_us < frase.fim_us
        assert frase.fim_us - frase.inicio_us == pytest.approx(len(frase.dito) * 20_000, abs=12_000)
        a, b = (round(us * TAXA / 1_000_000) for us in (frase.inicio_us, frase.fim_us))
        assert np.abs(som[a + 960:b - 960]).max() > 0.35
        fim_de_antes = frase.fim_us
    pausas = [b.inicio_us - a.fim_us for a, b in zip(feita.frases, feita.frases[1:])]
    assert pausas[2] > pausas[1] > 500_000  # a troca de parágrafo respira mais
    assert pausas[2] > 850_000


def test_a_emenda_nao_estala_e_a_pausa_e_silencio(tmp_path):
    feita = narrar("Uma. Duas! Três? Quatro.", "pt", tmp_path / "n.wav", sintetizar=VozDeMentira(seca=True))
    som = _ler(feita.arquivo)
    passo_do_tom = 0.4 * 2 * np.pi * 220 / TAXA
    assert np.abs(np.diff(som)).max() < passo_do_tom * 1.3  # nenhum salto maior que o do próprio tom
    for a, b in zip(feita.frases, feita.frases[1:]):
        meio = round((a.fim_us + b.inicio_us) / 2 * TAXA / 1_000_000)
        assert not som[meio - 4800:meio + 4800].any()
    assert som[0] == som[-1] == 0


def test_a_velocidade_encurta_as_pausas_e_tem_limite(tmp_path):
    lenta, rapida = (
        narrar("Uma. Duas.", "pt", tmp_path / f"{v}.wav", v, sintetizar=VozDeMentira()) for v in (0.8, 1.4))
    pausa = [f.frases[1].inicio_us - f.frases[0].fim_us for f in (lenta, rapida)]
    assert pausa[0] > pausa[1] + 150_000
    with pytest.raises(ErroVoz, match="0,7 a 1,5"):
        narrar("Oi.", "pt", tmp_path / "x.wav", 3, sintetizar=VozDeMentira())


def test_frase_comprida_e_dividida_na_virgula_e_continua_uma_frase_so(tmp_path):
    comprida = "Quando o vento sopra do norte, " * 14 + "a cidade inteira acorda mais cedo."
    fala = VozDeMentira()
    feita = narrar(comprida, "pt", tmp_path / "n.wav", sintetizar=fala)
    assert len(feita.frases) == 1 and len(fala.ditos) > 1
    assert max(len(d) for d in fala.ditos) <= voz.PEDACO_MAXIMO
    assert all(d.endswith((",", ".")) for d in fala.ditos)
    assert " ".join(fala.ditos) == feita.frases[0].dito


def test_vinte_minutos_saem_frase_por_frase_sem_juntar_tudo_na_memoria(tmp_path):
    maior = 0
    escrever = wave.Wave_write.writeframesraw

    def contar(self, dados):
        nonlocal maior
        maior = max(maior, len(dados))
        escrever(self, dados)

    with pytest.MonkeyPatch.context() as m:
        m.setattr(wave.Wave_write, "writeframesraw", contar)
        feita = narrar("Esta é uma frase de tamanho comum, dessas que todo roteiro tem. " * 700, "pt",
                       tmp_path / "n.wav", sintetizar=VozDeMentira(8000))
    assert feita.segundos > 20 * 60 and len(feita.frases) == 700
    assert maior < 3 * TAXA * 2  # nunca mais do que uma frase de cada vez
    with wave.open(str(feita.arquivo), "rb") as w:
        assert w.getnframes() == round(feita.duracao_us * TAXA / 1_000_000)


def test_parar_no_meio_nao_deixa_arquivo_pela_metade(tmp_path):
    fala, andou = VozDeMentira(), []
    with pytest.raises(Cancelado):
        narrar("Uma. Duas. Três. Quatro.", "pt", tmp_path / "n.wav", sintetizar=fala,
               avisar=lambda etapa, quanto: andou.append((etapa, quanto)), parar=lambda: len(fala.ditos) >= 2)
    assert len(fala.ditos) == 2 and list(tmp_path.iterdir()) == []
    assert [e for e, _ in andou] == ["voz", "voz"] and 0 < andou[0][1] < andou[1][1] < 1


def test_o_que_nao_tem_o_que_ler_e_a_voz_muda_viram_mensagem(tmp_path):
    with pytest.raises(ErroVoz, match="nada para ler"):
        narrar(" 😀 \n\n", "pt", tmp_path / "n.wav", sintetizar=VozDeMentira())
    with pytest.raises(ErroVoz, match="Frase dois"):
        narrar("Frase um. Frase dois.", "pt", tmp_path / "n.wav",
               sintetizar=lambda dito: (np.zeros(0 if "dois" in dito else DE_ORIGEM) + 0.2, DE_ORIGEM))
    assert list(tmp_path.iterdir()) == []


# --- vozes e modelo ------------------------------------------------------------------------------------------------


def test_cada_lingua_tem_vozes_genericas_nas_duas_linguas_da_tela():
    for idioma in IDIOMAS:
        lista = voz.vozes(idioma)
        assert len(lista) >= 4 and len({v.id for v in lista}) == len(lista)
        assert all(v.idioma == idioma and set(v.nome) == set(v.tom) == {"pt", "en"} for v in lista)
        assert all(v.nome["pt"].startswith(("Feminina", "Masculina")) for v in lista)
        assert {v.nome["pt"].split()[0] for v in lista} == {"Feminina", "Masculina"}
    assert voz.vozes("pt-BR") == voz.vozes("pt") and voz.vozes("ja") == []
    assert voz.achar("pt-BR") == voz.achar("pt") == voz.vozes("pt")[0]
    for errada in ("ja", "pt-f99"):
        with pytest.raises(ErroVoz):
            voz.achar(errada)


def test_nao_ha_como_dar_uma_voz_para_imitar():
    nomes = [p for f in (narrar, voz.criar_sintetizador, voz.garantir) for p in inspect.signature(f).parameters]
    nomes += [f.name for f in fields(voz.Voz)]
    assert not [n for n in nomes if re.search("refer|amostra|clon|imita|grava", n)]
    assert AVISO["pt"] and AVISO["en"]


def test_download_confere_continua_e_pode_parar(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    conteudo = {"tts_json": b"a" * 100, "voice_style": b"b" * 300}
    monkeypatch.setattr(voz, "_ARQUIVOS", {
        k: (f"{k}.bin", len(v), hashlib.sha256(v).hexdigest()) for k, v in conteudo.items()})
    assert voz.faltam("pt-f1") == 400
    chamadas, andou = [], []

    def baixar(arquivo: Arquivo, avisar):
        chamadas.append(arquivo.destino.name)
        dados = conteudo[arquivo.destino.stem]
        avisar(len(dados) // 2, len(dados))
        arquivo.destino.parent.mkdir(parents=True, exist_ok=True)
        arquivo.destino.write_bytes(dados)
        avisar(len(dados), len(dados))

    with pytest.raises(Cancelado):
        voz.garantir("pt", parar=lambda: len(chamadas) > 1, baixar=baixar)
    assert voz.faltam() == 300  # o que já veio fica
    chamadas.clear()
    pasta = voz.garantir("pt", lambda veio, total: andou.append((veio, total)), baixar=baixar)
    assert chamadas == ["voice_style.bin"] and andou == [(250, 400), (400, 400)]
    assert voz.faltam() == 0 and pasta == tmp_path / "clipline" / voz.PASTA


def test_sem_o_pacote_ou_sem_o_modelo_a_mensagem_diz_o_que_rodar(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    monkeypatch.setattr(voz, "disponivel", lambda: False)
    with pytest.raises(ErroVoz, match=r"pip install -e \"\.\[vozes-locais\]\""):
        narrar("Oi.", "pt", tmp_path / "n.wav")
    monkeypatch.setattr(voz, "disponivel", lambda: True)
    with pytest.raises(ErroVoz, match=r"145,3 MB.*-m esteira\.estudio\.voz baixar"):
        narrar("Oi.", "pt", tmp_path / "n.wav")

    def sem_internet(**_):
        raise ErroDownload("a internet caiu")

    monkeypatch.setattr(voz, "garantir", sem_internet)
    assert voz.principal(["baixar"]) == 1
    saida = capsys.readouterr()
    assert "OpenRAIL-M" in saida.out and "a internet caiu" in saida.err


def test_linha_cortada_no_meio_da_frase_continua_a_mesma_frase():
    assert em_frases("Ele transcreve a\nlegenda, a música\r\n  e o texto. Fim\nOutra linha\n\nmais uma") == [
        ("Ele transcreve a legenda, a música e o texto.", False), ("Fim", True), ("Outra linha", True),
        ("mais uma", True)]


def test_o_frances_vai_para_a_voz_sem_hifen(tmp_path):
    fala = VozDeMentira()
    frase = narrar("Il y a 98 places.", "fr", tmp_path / "n.wav", sintetizar=fala).frases[0]
    assert fala.ditos == ["Il y a quatre vingt dix huit places."] and frase.texto == "Il y a 98 places."


class PedidoComoNoSherpa:
    """O `extra` do pacote de verdade devolve uma cópia: escrever nela não muda nada e não dá erro."""

    def __init__(self):
        self._extra = {}

    extra = property(lambda self: dict(self._extra), lambda self, novo: self._extra.update(novo))


def test_o_modelo_recebe_a_lingua_e_a_semente(tmp_path, monkeypatch):
    pedidos = []

    def gerar(dito, pedido):
        pedidos.append((dito, pedido))
        som, taxa = VozDeMentira()(dito)
        return SimpleNamespace(samples=som.tolist(), sample_rate=taxa)

    def ajustes(**campos):
        return SimpleNamespace(validate=lambda: True, **campos)

    monkeypatch.setitem(sys.modules, "sherpa_onnx", SimpleNamespace(
        GenerationConfig=PedidoComoNoSherpa, OfflineTtsConfig=ajustes, OfflineTtsModelConfig=ajustes,
        OfflineTtsSupertonicModelConfig=ajustes, OfflineTts=lambda c: SimpleNamespace(generate=gerar)))
    monkeypatch.setattr(voz, "disponivel", lambda: True)
    monkeypatch.setattr(voz, "faltam", lambda qual: 0)
    comprida = "Uma frase comprida o bastante para sair no ritmo normal da voz."
    for idioma in IDIOMAS:
        narrar(comprida, f"{idioma}-m2", tmp_path / "n.wav", 1.2)
    assert [p.extra["lang"] for _, p in pedidos] == list(IDIOMAS)
    assert {(p.sid, p.extra["seed"], round(p.speed, 3)) for _, p in pedidos} == {
        (6, str(voz.SEMENTE), round(1.2 * voz.RITMO, 3))}
    narrar("Empieza hoy.", "es-m2", tmp_path / "n.wav")  # a curta sai mais devagar, para não engolir o fim
    assert pedidos[-1][1].speed == pytest.approx(voz.RITMO * 0.75)


def test_importar_o_modulo_nao_puxa_o_pacote_opcional():
    codigo = "import sys, esteira.estudio.voz; raise SystemExit('sherpa_onnx' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", codigo], check=False).returncode == 0


@pytest.mark.skipif(not voz.disponivel() or voz.faltam() > 0, reason="o modelo de voz não foi baixado")
def test_a_voz_de_verdade_le_nas_quatro_linguas_e_repete_igual(tmp_path):
    textos = {"pt": "Faltam 3 dias.", "en": "Three days left.", "es": "Faltan 3 días.", "fr": "Il reste 3 jours."}
    for idioma, texto in textos.items():
        feita = narrar(texto, idioma, tmp_path / f"{idioma}.wav")
        som = _ler(feita.arquivo)
        assert 0.6 < feita.segundos < 4 and 0.05 < np.abs(som).max() < 0.95
        assert np.abs(np.diff(som)).max() < 0.5
    outra = narrar(textos["pt"], "pt", tmp_path / "outra.wav")
    assert outra.arquivo.read_bytes() == (tmp_path / "pt.wav").read_bytes()
