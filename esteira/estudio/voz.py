"""A narração feita no próprio computador, de graça e sem internet depois do primeiro uso, para as Skills que partem de
um roteiro.

São dois motores. O "natural" (voz_natural.py) soa como gente, precisa de placa NVIDIA e é instalado à parte. O outro
roda em qualquer computador, na CPU, e é experimental: a voz soa artificial. O modelo dele é o Supertonic 3 (pesos em
OpenRAIL-M, que permite uso comercial), pelo sherpa-onnx do extra `vozes-locais`: um download só serve às quatro línguas.

Nos dois, o texto vira som frase por frase, direto no disco, e cada frase volta com o tempo em que é dita. As vozes são
genéricas. Não há, de propósito, como dar uma gravação para imitar, e o vídeo mostra AVISO.
"""

import importlib.util
import re
import sys
import wave
from collections.abc import Callable
from dataclasses import dataclass
from math import gcd
from pathlib import Path

import numpy as np

from esteira.caminhos import _trocar
from esteira.downloads import Arquivo, baixar, por_extenso
from esteira.estudio import voz_natural
from esteira.estudio.por_extenso import falar
from esteira.estudio.renderizar import Avisar, Cancelado, Parar
from esteira.estudio.som import PICO_DB, TAXA, medir_arquivo
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.pesos import pasta_base
from esteira.preparar import comando
from esteira.vozes_locais import MENSAGEM_SEM_PACOTE, _fios

AVISO = {"pt": "Narração feita por computador", "en": "Computer-generated narration"}
IDIOMAS = ("pt", "en", "es", "fr")
VELOCIDADES = (0.7, 1.5)

LICENCA = "OpenRAIL-M"
REGRAS_DE_USO = {  # o que a licença do modelo pede de quem usa
    "pt": "A voz pode ser usada em vídeo comercial. A licença do modelo proíbe enganar, difamar, se passar por outra "
          "pessoa e dar conselho médico, e pede que o vídeo diga que a narração foi feita por computador.",
    "en": "You can use the voice in commercial videos. The model license forbids deceiving, defaming, impersonating "
          "someone and giving medical advice, and asks that the video says the narration was made by a computer.",
}

# Os mesmos arquivos da versão publicada pelo sherpa-onnx, conferidos com ela por SHA-256 em 27/12/2026.
_ORIGEM = ("https://huggingface.co/csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11/resolve/"
           "cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4")
PASTA = "voz-supertonic-3"
_ARQUIVOS = {
    "duration_predictor": ("duration_predictor.int8.onnx", 3_700_147,
                           "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db"),
    "text_encoder": ("text_encoder.int8.onnx", 36_416_150,
                     "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff"),
    "vector_estimator": ("vector_estimator.int8.onnx", 78_400_833,
                         "20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd"),
    "vocoder": ("vocoder.int8.onnx", 25_991_073, "e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152"),
    "tts_json": ("tts.json", 8_253, "42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09"),
    "unicode_indexer": ("unicode_indexer.bin", 262_144,
                        "8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30"),
    "voice_style": ("voice.bin", 517_168, "67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8"),
}

PASSOS = 8
RITMO = 1.05  # a velocidade que os autores do modelo usam como normal
SEMENTE = 7  # fixa: o mesmo texto dá sempre o mesmo som
LUFS = -16.0  # o volume da narração pronta, o mesmo em todas as vozes
PEDACO_MAXIMO = 220  # letras de uma vez; acima disso a frase é dividida numa vírgula, sem perder a entonação
PAUSAS = {".": 0.42, "!": 0.42, "?": 0.5, "…": 0.65, ":": 0.32, ";": 0.32, ",": 0.16, "": 0.12}  # segundos
PAUSA_DO_PARAGRAFO = 0.8
SOBRA_NO_FIM = 0.25

_ANTES, _DEPOIS = 0.02, 0.07  # segundos guardados em volta da fala: a consoante do começo e o fim da vogal são baixos
_SOBE, _DESCE = 0.008, 0.05
_PASSO = TAXA // 200  # 5 ms
_SILENCIO_DB = -38.0  # em relação ao trecho mais alto da frase
_PICO = 0.89


class ErroVoz(ErroMidia):
    """A mensagem é para a pessoa: diz o que houve e o que fazer."""


@dataclass(frozen=True)
class Voz:
    id: str
    nome: dict[str, str]  # {"pt", "en"}
    idioma: str
    tom: dict[str, str]
    numero: int  # a posição dela no modelo
    motor: str = "supertonic"  # ou "natural"

    @property
    def experimental(self) -> bool:
        return self.motor != "natural"


@dataclass(frozen=True)
class Frase:
    texto: str  # como a pessoa escreveu
    dito: str  # como foi lido, com números e siglas por extenso
    inicio_us: int
    fim_us: int


@dataclass(frozen=True)
class Narracao:
    arquivo: Path
    duracao_us: int
    frases: tuple[Frase, ...]
    voz: str

    @property
    def segundos(self) -> float:
        return self.duracao_us / 1_000_000


# (som de uma frase, taxa). Sem som nenhum: a frase não pôde ser dita.
Sintetizar = Callable[[str], tuple[np.ndarray, int]]


# --- as vozes e o modelo -------------------------------------------------------------------------------------------

_TIPOS = {  # a f3 (2) ficou de fora: o "s" dela chia, uns 10 dB mais alto que o das outras, nas quatro línguas
    "f1": (0, "Feminina serena", "Calm female", "calma e firme, um pouco grave", "calm and steady, slightly low"),
    "f2": (1, "Feminina alegre", "Bright female", "clara e animada", "bright and lively"),
    "f4": (3, "Feminina direta", "Crisp female", "firme e expressiva", "crisp and confident"),
    "f5": (4, "Feminina suave", "Gentle female", "gentil e tranquila", "kind and soothing"),
    "m1": (5, "Masculina animada", "Upbeat male", "confiante e cheia de energia", "confident and lively"),
    "m2": (6, "Masculina grave", "Deep male", "grave e séria", "deep and serious"),
    "m3": (7, "Masculina de locução", "Announcer male", "segura, de apresentação", "polished, presenter style"),
    "m4": (8, "Masculina jovem", "Youthful male", "leve e próxima", "soft and friendly"),
    "m5": (9, "Masculina de história", "Storyteller male", "quente e calma, de quem conta uma história",
           "warm and calm, made for stories"),
}
# Só as que foram geradas e transcritas de volta naquela língua, em 27/12/2026 (doze frases, umas 160 palavras): nenhuma
# passou de quatro palavras erradas. Da que errou menos para a que errou mais; a primeira é a sugerida.
_POR_IDIOMA = {
    "pt": ("f1", "m1", "m2", "f4", "f5", "m4", "f2", "m3", "m5"),
    "en": ("f1", "m1", "m2", "m3", "f2"),
    "es": ("f2", "m2", "m1", "f1", "m3"),
    "fr": ("f1", "m1", "m3", "f2", "m2"),
}


def _lingua(idioma: str) -> str:
    return re.split(r"[-_]", idioma.strip().lower())[0]


def _naturais(idioma: str) -> list[Voz]:
    lingua = _lingua(idioma)
    if lingua not in IDIOMAS:
        return []
    return [Voz(f"{lingua}-{timbre}", dict(zip(("pt", "en"), t.nome, strict=True)), lingua,
                dict(zip(("pt", "en"), t.tom, strict=True)), n, "natural")
            for n, (timbre, t) in enumerate(voz_natural.TIMBRES.items())]


def vozes(idioma: str) -> list[Voz]:
    """As vozes daquele idioma ("pt", "pt-BR"...), a sugerida primeiro. As naturais vêm na frente, em quem as instalou.
    Vazia: a narração não fala essa língua."""
    lingua = _lingua(idioma)
    saida = _naturais(lingua) if voz_natural.disponivel() else []
    for tipo in _POR_IDIOMA.get(lingua, ()):
        numero, nome, nome_en, tom, tom_en = _TIPOS[tipo]
        saida.append(Voz(f"{lingua}-{tipo}", {"pt": nome, "en": nome_en}, lingua, {"pt": tom, "en": tom_en}, numero))
    return saida


def achar(voz: str | Voz) -> Voz:
    """A voz por identificador ("pt-f1"), ou a sugerida, quando vem só o idioma."""
    if isinstance(voz, Voz):
        return voz
    do_idioma = vozes(voz)
    if not do_idioma:
        raise ErroVoz(f"não há voz de computador para \"{voz}\". As línguas são: {', '.join(IDIOMAS)}")
    for uma in [*do_idioma, *_naturais(voz)]:  # a natural existe mesmo sem instalar: a mensagem diz como
        if uma.id == voz:
            return uma
    if re.fullmatch(r"[a-z]{2}(?:[-_][a-z]{2})?", voz.strip().lower()) and voz not in _TIPOS:  # "pt", "pt-BR"
        return do_idioma[0]
    raise ErroVoz(f"a voz \"{voz}\" não existe. Use uma destas: {', '.join(v.id for v in do_idioma)}")


def arquivos() -> dict[str, Arquivo]:
    pasta = pasta_base() / PASTA
    return {papel: Arquivo(f"{_ORIGEM}/{nome}", pasta / nome, sha256, tamanho)
            for papel, (nome, tamanho, sha256) in _ARQUIVOS.items()}


def _e_natural(voz: str | Voz) -> bool:
    """Só quando pedem uma voz natural pelo identificador: "pt" sozinho fala do motor comum, que é o de todo mundo."""
    achada = achar(voz)
    return achada.motor == "natural" and voz in (achada, achada.id)


def faltam(voz: str | Voz = "pt") -> int:
    """Quantos bytes ainda é preciso baixar (0: nada). O modelo é o mesmo para todas as vozes do mesmo motor."""
    if _e_natural(voz):
        return voz_natural.faltam()
    return sum(a.bytes for a in arquivos().values() if not a.pronto)


def garantir(voz: str | Voz = "pt", avisar: Callable[[int, int], None] = lambda veio, total: None,
             parar: Parar = lambda: False, baixar=baixar) -> Path:
    """Deixa o modelo no computador e devolve a pasta. O que já veio fica guardado, e rodar de novo continua dali."""
    if _e_natural(voz):
        return voz_natural.instalar(avisar, parar, baixar)
    lista = list(arquivos().values())
    total, antes = sum(a.bytes for a in lista), 0

    def andar(veio: int, antes: int) -> None:
        if parar():
            raise Cancelado
        avisar(antes + veio, total)

    for arquivo in lista:
        if not arquivo.pronto:
            baixar(arquivo, lambda veio, _, antes=antes: andar(veio, antes))
        antes += arquivo.bytes
    return lista[0].destino.parent


def disponivel(voz: str | Voz = "pt") -> bool:
    """O programa que fala está instalado, numa versão que conhece o modelo daquela voz."""
    if _e_natural(voz):
        return voz_natural.disponivel()
    if importlib.util.find_spec("sherpa_onnx") is None:
        return False
    import sherpa_onnx

    return hasattr(sherpa_onnx, "OfflineTtsSupertonicModelConfig")


def comando_de_baixar(natural: bool = False) -> str:
    return f"{comando()}.estudio.voz baixar{' --natural' * natural}"  # python -m esteira.estudio.voz baixar


def _calma(dito: str) -> float:
    """O modelo atropela a frase curta e engole o fim ("Empieza hoy" saía "Empieza"). Até 20 letras, um quarto mais
    devagar; de 40 em diante, o ritmo normal."""
    return min(1.0, 0.75 + 0.25 * max(0, len(dito) - 20) / 20)


def criar_sintetizador(voz: str | Voz, velocidade: float = 1.0) -> Sintetizar:
    """Abre o modelo. Quem chama solta a memória ao largar o que recebeu; o natural tem `fechar()`, que solta a placa na
    hora."""
    voz = achar(voz)
    if voz.motor == "natural":
        if not voz_natural.disponivel():
            raise ErroVoz(f"a voz {voz.nome['pt']} é das naturais, que são instaladas à parte. Rode: "
                          f"{comando_de_baixar(natural=True)}")
        return voz_natural.Falante(voz.id.partition("-")[2], voz.idioma, velocidade)
    if not disponivel():
        raise ErroVoz(f"falta o programa que faz a narração. Para continuar, {MENSAGEM_SEM_PACOTE}")
    if falta := faltam(voz):  # o sherpa-onnx encerra o Python inteiro com um arquivo cortado: conferir antes
        raise ErroVoz(f"falta baixar a voz do computador ({por_extenso(falta)}, só uma vez). "
                      f"Rode: {comando_de_baixar()}")
    import sherpa_onnx as s

    caminhos = {papel: str(a.destino) for papel, a in arquivos().items()}
    ajustes = s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(
        supertonic=s.OfflineTtsSupertonicModelConfig(**caminhos), num_threads=_fios()))
    if not ajustes.validate():
        raise ErroVoz(f"o modelo da voz não abriu. Apague a pasta {arquivos()['tts_json'].destino.parent} e rode: "
                      f"{comando_de_baixar()}")
    modelo = s.OfflineTts(ajustes)

    def sintetizar(dito: str) -> tuple[np.ndarray, int]:
        pedido = s.GenerationConfig()
        pedido.sid, pedido.num_steps, pedido.speed = voz.numero, PASSOS, RITMO * velocidade * _calma(dito)
        # O dicionário inteiro de uma vez: `extra["lang"] = ...` muda uma cópia, e o modelo lê tudo com sotaque inglês.
        pedido.extra = {"lang": voz.idioma, "seed": str(SEMENTE)}
        som = modelo.generate(dito, pedido)
        return np.asarray(som.samples, np.float32), som.sample_rate

    return sintetizar


# --- o texto em frases ---------------------------------------------------------------------------------------------

_FIM = re.compile(r"[.!?…]+[\"”’»')\]]*(?=\s|$)")
_ABREVIADA = re.compile(
    r"(?:^|[\s(\"“«'’])(?:sr|sra|srs|sras|srta|sres|dr|dra|drs|dre|prof|profa|eng|av|avda|p|p\. ?ex|p\. ?ej|ex|pág|"
    r"págs|vs|aprox|máx|mín|tel|tél|obs|séc|a\. ?c|d\. ?c|mr|mrs|ms|st|jr|no|nº|n|núm|ud|uds|d|dña|ee|env|approx|ave|"
    r"e\.g|i\.e|m|mm|mme|mlle|cia|a\. ?j|av\. ?j)\.$", re.IGNORECASE)
_INICIAL = re.compile(r"(?:^|[A-ZÀ-Ý]\.\s*|[A-ZÀ-Ý][a-zà-ÿ]+ )[A-ZÀ-Ý]\.$")
_LINHA_CORTADA = re.compile(r"(?<=[^\s.!?…:;])[ \t]*\r?\n[ \t]*(?=[a-zà-ÿ])")  # texto colado de e-mail ou PDF
_COMECO_EM_INGLES = re.compile(
    r"(?:The|It|I|He|She|We|You|They|In|On|At|But|And|A|An|This|That|There|If|When|So|Then)\b")


def _nao_fecha(ate_aqui: str, depois: str) -> bool:
    """O ponto que não acaba a frase: "Dr. João", "J. R. R. Tolkien", "às 9 a.m. de hoje"."""
    depois = depois.lstrip()
    if not ate_aqui.endswith(".") or not depois:
        return False
    if _ABREVIADA.search(ate_aqui):
        # "a. C." e "no." também acabam frase; o título antes do nome, nunca.
        return not (re.search(r"[cC]\.$|\b(?:no|n|d|m|p)\.$", ate_aqui) and depois[0].isupper()) or bool(
            re.search(r"\b[MD]\.$", ate_aqui))
    if re.search(r"\bU\.[SK]\.$", ate_aqui) and depois[0].isupper():
        return not _COMECO_EM_INGLES.match(depois)  # "the U.S. Army" segue; "in the U.S. It is" acabou
    if re.search(r"\b(?:\w\.){2,}$|\betc\.$|\b[A-ZÀ-Ý]\.$", ate_aqui) and not depois[0].isupper():
        return True
    return bool(_INICIAL.search(ate_aqui.strip())) and depois[0].isupper()


def em_frases(texto: str) -> list[tuple[str, bool]]:
    """(frase, se ela fecha um parágrafo). Uma linha sem ponto final, como um título, é uma frase; a que continua em
    minúscula na linha de baixo, não."""
    saida = []
    for linha in re.split(r"\s*\n\s*", _LINHA_CORTADA.sub(" ", texto.strip())):
        inicio, do_paragrafo = 0, []
        for achado in _FIM.finditer(linha):
            if not _nao_fecha(linha[inicio:achado.end()], linha[achado.end():]):
                do_paragrafo.append(linha[inicio:achado.end()].strip())
                inicio = achado.end()
        do_paragrafo = [f for f in [*do_paragrafo, linha[inicio:].strip()] if f]
        saida += [(f, i + 1 == len(do_paragrafo)) for i, f in enumerate(do_paragrafo)]
    return saida


def _em_pedacos(dito: str) -> list[str]:
    """Uma frase comprida demais para o modelo, dividida onde quem lê respiraria."""
    if len(dito) <= PEDACO_MAXIMO:
        return [dito]
    meio = len(dito) / 2
    for corte in (r"[;:]\s", r",\s", r"\s(?=(?:e|ou|mas|que|and|or|but|that|y|o|pero|et|ou|mais|qui)\s)", r"\s"):
        lugares = [m.end() for m in re.finditer(corte, dito) if 0.2 * len(dito) < m.end() < 0.8 * len(dito)]
        if lugares:
            onde = min(lugares, key=lambda p: abs(p - meio))
            return _em_pedacos(dito[:onde].strip()) + _em_pedacos(dito[onde:].strip())
    return [dito]


def _pausa(dito: str, fecha_paragrafo: bool) -> float:
    if fecha_paragrafo:
        return PAUSA_DO_PARAGRAFO
    limpo = dito.rstrip("\"”’»')] ")
    if limpo.endswith("..."):
        return PAUSAS["…"]
    return PAUSAS.get(limpo[-1:], PAUSAS[""])


@dataclass(frozen=True)
class _Fala:
    texto: str
    pedacos: tuple[tuple[str, float], ...]  # (o que dizer, pausa depois)

    @property
    def dito(self) -> str:
        return " ".join(p for p, _ in self.pedacos)


def _preparar(texto: str, idioma: str) -> list[_Fala]:
    falas = []
    for frase, fecha in em_frases(texto):
        dito = falar(frase, idioma)
        if not dito:  # só emoji ou enfeite
            continue
        if idioma == "fr":  # com hífen o modelo engole o fim: "quatre-vingt-dix-huit" vira "quatre-vingt-huit"
            dito = re.sub(r"(?<=\w)-(?=\w)", " ", dito)
        if dito[-1] not in ".!?…:;,\"”’»')":
            dito += "."  # sem ponto, a voz termina no ar
        pedacos = _em_pedacos(dito)
        falas.append(_Fala(frase, tuple(
            (p, _pausa(p, fecha and i + 1 == len(pedacos))) for i, p in enumerate(pedacos))))
    return falas


# --- o som ---------------------------------------------------------------------------------------------------------


def _para_48k(som: np.ndarray, taxa: int) -> np.ndarray:
    """Troca a taxa pelo espectro, sem perda. O silêncio posto no fim impede que uma ponta vaze na outra."""
    if taxa == TAXA or not len(som):
        return som.astype(np.float32)
    divisor = gcd(taxa, TAXA)
    de, para = taxa // divisor, TAXA // divisor
    cabem = ((len(som) + taxa // 20) // de // 256 + 1) * 256  # tamanho redondo: a conta sai muitas vezes mais rápida
    espectro = np.fft.rfft(som, cabem * de)
    saida = np.fft.irfft(espectro[:cabem * para // 2 + 1], cabem * para) * (para / de)
    return saida[:round(len(som) * TAXA / taxa)].astype(np.float32)


def _aparar(som: np.ndarray) -> tuple[np.ndarray, int, int]:
    """(som sem o silêncio das pontas, onde a fala começa, onde acaba). As pontas sobem e descem do zero: a emenda com a
    pausa não estala."""
    passos = len(som) // _PASSO
    volume = np.sqrt((som[:passos * _PASSO].reshape(passos, _PASSO) ** 2).mean(axis=1)) if passos else np.zeros(1)
    if volume.max() < 1e-3:
        return np.zeros(0, np.float32), 0, 0
    fala = np.flatnonzero(volume > max(volume.max() * 10 ** (_SILENCIO_DB / 20), 1e-3))
    comeca, acaba = int(fala[0]) * _PASSO, (int(fala[-1]) + 1) * _PASSO
    de = max(0, comeca - round(_ANTES * TAXA))
    trecho = som[de:acaba + round(_DEPOIS * TAXA)].copy()
    for tamanho, no_fim in ((round(_SOBE * TAXA), False), (round(_DESCE * TAXA), True)):
        tamanho = min(tamanho, len(trecho))
        curva = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, tamanho, dtype=np.float32))
        if no_fim:
            trecho[-tamanho:] *= curva[::-1]
        else:
            trecho[:tamanho] *= curva
    if (pico := float(np.abs(trecho).max())) > _PICO:
        trecho *= _PICO / pico
    return trecho, comeca - de, acaba - de


def _us(amostras: int) -> int:
    return round(amostras * 1_000_000 / TAXA)


class _Fita:
    """O WAV de 48 kHz sendo gravado, uma frase por vez: vinte minutos não passam pela memória."""

    def __init__(self, saida: wave.Wave_write):
        self.saida, self.amostras = saida, 0
        saida.setnchannels(1)
        saida.setsampwidth(2)
        saida.setframerate(TAXA)

    def por(self, som: np.ndarray) -> None:
        self.saida.writeframesraw((np.clip(som, -1, 1) * 32767).round().astype("<i2").tobytes())
        self.amostras += len(som)

    def calar(self, segundos: float) -> None:
        self.por(np.zeros(round(segundos * TAXA), np.float32))


def _gravar(falas: list[_Fala], fita: _Fita, sintetizar: Sintetizar, velocidade: float, avisar: Avisar,
            parar: Parar) -> list[Frase]:
    frases = []
    total, feitos = sum(len(f.dito) for f in falas), 0
    for n, fala in enumerate(falas):
        inicio = fim = None
        for i, (dito, pausa) in enumerate(fala.pedacos):
            if parar():
                raise Cancelado
            som, comeca, acaba = _aparar(_para_48k(*sintetizar(dito)))
            if not len(som):
                raise ErroVoz(f"a voz não conseguiu ler esta frase: \"{fala.texto}\". Escreva de outro jeito e rode de "
                              "novo")
            inicio = fita.amostras + comeca if inicio is None else inicio
            fim = fita.amostras + acaba
            fita.por(som)
            ultima = n + 1 == len(falas) and i + 1 == len(fala.pedacos)
            fita.calar(SOBRA_NO_FIM if ultima else pausa / velocidade)
            feitos += len(dito)
            avisar("voz", min(1.0, feitos / total))
        frases.append(Frase(fala.texto, fala.dito, _us(inicio), _us(fim)))
    return frases


def _acertar_volume(arquivo: Path) -> None:
    """Leva a narração para LUFS, sem passar do pico e sem mudar a duração. O ganho é um só: a voz não sobe nem desce
    entre as frases."""
    medido = medir_arquivo(arquivo)
    if not np.isfinite(medido.lufs) or medido.lufs <= -69:
        return
    pronto = arquivo.with_name(arquivo.name + ".volume")
    try:
        executar_ffmpeg([
            "-nostdin", "-y", "-i", str(arquivo), "-af",
            f"volume={LUFS - medido.lufs:.2f}dB,aresample=192000,"
            f"alimiter=limit={10 ** (PICO_DB / 20):.4f}:attack=3:release=60:level=disabled:latency=1,aresample={TAXA}",
            "-c:a", "pcm_s16le", "-bitexact", "-f", "wav", str(pronto)])
        _trocar(pronto, arquivo)
    finally:
        pronto.unlink(missing_ok=True)


def narrar(texto: str, voz: str | Voz, destino: Path, velocidade: float = 1.0,
           avisar: Avisar = lambda etapa, quanto: None, parar: Parar = lambda: False,
           sintetizar: Sintetizar | None = None) -> Narracao:
    """Lê `texto` em voz alta e grava em `destino` (WAV mono de 48 kHz). O arquivo só aparece quando está inteiro.

    `parar` é consultado a cada frase e levanta Cancelado. `sintetizar` troca o modelo, para os testes."""
    voz, destino = achar(voz), Path(destino)
    if not VELOCIDADES[0] <= velocidade <= VELOCIDADES[1]:
        raise ErroVoz(f"a velocidade da voz vai de {VELOCIDADES[0]:g} a {VELOCIDADES[1]:g}".replace(".", ","))
    falas = _preparar(texto, voz.idioma)
    if not falas:
        raise ErroVoz("não há nada para ler: escreva o texto da narração")
    do_modelo = sintetizar is None
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".parcial")
    try:
        sintetizar = sintetizar or criar_sintetizador(voz, velocidade)
        if preparar := getattr(sintetizar, "preparar", None):
            preparar([dito for fala in falas for dito, _ in fala.pedacos])
        with wave.open(str(parcial), "wb") as saida:
            fita = _Fita(saida)
            frases = _gravar(falas, fita, sintetizar, velocidade, avisar, parar)
        if do_modelo:
            _acertar_volume(parcial)
        _trocar(parcial, destino)
    finally:
        if fechar := getattr(sintetizar, "fechar", None):
            fechar()
        parcial.unlink(missing_ok=True)
    return Narracao(destino, _us(fita.amostras), tuple(frases), voz.id)


# --- terminal ------------------------------------------------------------------------------------------------------


def _no_terminal() -> Callable[[int, int], None]:
    ultimo = -1

    def avisar(veio: int, total: int) -> None:
        nonlocal ultimo
        if (porcento := veio * 100 // total) // 5 != ultimo:
            ultimo = porcento // 5
            print(f"  {porcento}%", flush=True)

    return avisar


def _baixar_natural() -> int:
    if voz_natural.disponivel():
        print(f"As vozes naturais já estão aqui, em {voz_natural.VOZ_NATURAL}.")
        return 0
    if motivo := voz_natural.sem_placa():
        print(motivo[0].upper() + motivo[1:] + ".", file=sys.stderr)
        return 1
    print(f"Instalando as vozes naturais em {voz_natural.VOZ_NATURAL}: faltam {por_extenso(voz_natural.faltam())} para "
          f"baixar, só uma vez, e a pasta ocupa uns 10 GB depois de pronta. No fim, as {len(voz_natural.TIMBRES)} vozes são criadas na "
          f"sua placa, o que leva uns seis minutos.\nModelo Qwen3-TTS, licença {voz_natural.LICENCA} "
          f"({voz_natural.PAGINA}). {voz_natural.REGRAS_DE_USO['pt']}", flush=True)
    try:
        voz_natural.instalar(_no_terminal())
    except ErroMidia as erro:
        print(erro, file=sys.stderr)
        return 1
    print("Pronto. As vozes naturais aparecem na frente das outras.")
    return 0


def principal(argumentos: list[str]) -> int:
    """`python -m esteira.estudio.voz baixar`: traz o modelo, com a licença dita antes. Com --natural, traz o outro."""
    if argumentos == ["baixar", "--natural"]:
        return _baixar_natural()
    if argumentos != ["baixar"]:
        print(f"Use: {comando_de_baixar()}, ou {comando_de_baixar(natural=True)} para as vozes naturais")
        return 2
    if not (falta := faltam()):
        print("A voz do computador já está aqui.")
        return 0
    print(f"Baixando a voz do computador ({por_extenso(falta)}, só uma vez). Licença {LICENCA}. {REGRAS_DE_USO['pt']}")
    try:
        garantir(avisar=_no_terminal())
    except ErroMidia as erro:
        print(erro, file=sys.stderr)
        return 1
    print("Pronto." if disponivel() else f"Pronto. Agora {MENSAGEM_SEM_PACOTE}")
    return 0


__all__ = ["AVISO", "IDIOMAS", "LICENCA", "REGRAS_DE_USO", "VELOCIDADES", "Cancelado", "ErroVoz", "Frase", "Narracao",
           "Voz", "achar", "comando_de_baixar", "criar_sintetizador", "disponivel", "em_frases", "faltam", "garantir",
           "narrar", "vozes"]

if __name__ == "__main__":
    raise SystemExit(principal(sys.argv[1:]))
