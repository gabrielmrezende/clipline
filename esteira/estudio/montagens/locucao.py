"""A narração de um vídeo sem ninguém na tela: o texto lido pelo computador, ou a gravação que a pessoa enviou. De um
jeito ou de outro, sai uma lista de frases com o som de cada uma e o tempo de cada palavra."""

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from esteira import caminhos
from esteira.estudio.linha import Som, Trilha, micros
from esteira.estudio.montagens import Contexto, pecas
from esteira.estudio.registro import AUTOMATICA
from esteira.quebra import Falada

PASTA = "narracao"
ANTES_S, DEPOIS_S = 0.04, 0.12  # em volta da frase, para não comer a primeira nem a última letra
LETRAS_POR_SEGUNDO = 14.0  # sem voz nenhuma, quanto tempo cada frase fica para ser lida
PAUSA_DA_FRASE_S, PAUSA_DO_PARAGRAFO_S = 0.32, 0.7
SOBRA_NO_FIM_S = 0.8
SEM_A_NATURAL = {"voz": "m1", "voz_dos_personagens": "f4"}  # no automático, as do motor comum
_QUEM_FALA = re.compile(r"^\s*[\[(]?([A-ZÀ-Ý][\wÀ-ÿ .'-]{0,24}?)[\])]?\s*:\s+(?=\S)")
_NAO_E_NOME = {"obs", "nota", "atenção", "atencao", "importante", "exemplo", "note", "warning", "example", "ps", "dica", "tip"}


@dataclass(frozen=True)
class Dita:
    """Uma frase do roteiro, no tempo do arquivo de som dela."""

    texto: str
    quem: str = ""
    fecha: bool = False  # acaba um parágrafo
    arquivo: str = ""  # vazio: sem som
    de: float = 0.0
    ate: float = 0.0
    lufs: float | None = None
    pausa: float | None = None  # a que a pessoa fez depois, na gravação dela
    palavras: tuple[tuple[str, float, float], ...] = ()  # contadas do começo da frase

    @property
    def dura(self) -> float:
        return self.ate - self.de


@dataclass(frozen=True)
class NaLinha:
    """A frase posta na timeline, em quadros. `fim` é o da fala; `ate`, onde começa a próxima."""

    dita: Dita
    inicio: int
    fim: int
    ate: int


@dataclass
class Locucao:
    frases: list[Dita]
    por_computador: bool = False
    vozes: dict[str, str] = field(default_factory=dict)  # quem fala -> nome da voz


# --- o roteiro ------------------------------------------------------------------------------------------------------------


def roteiro(c: Contexto) -> list[Dita]:
    """As frases, sem som ainda. É rápido: serve à pergunta e à conferência."""
    if gravada := c.do_papel("narracao"):
        return _da_gravacao(gravada[0])
    from esteira.estudio.voz import em_frases

    saida: list[Dita] = []
    texto = "\n\n".join(v.texto for v in c.do_papel("roteiro"))
    quem = ""
    for bloco in re.split(r"\n\s*\n", texto):
        for linha in bloco.splitlines():
            linha = re.sub(r"^\s*(?:#{1,6}\s+|[-•*]\s+|\d+[.)]\s+)", "", linha).replace("**", "").strip()
            if not linha:
                continue
            achado = _QUEM_FALA.match(linha)
            if achado and achado[1].lower() not in _NAO_E_NOME and c["le_personagens"]:
                quem, linha = achado[1].strip(), linha[achado.end():]
            saida += [Dita(frase, quem) for frase, _ in em_frases(linha)]
        if saida:
            saida[-1] = replace(saida[-1], fecha=True)
        quem = ""  # a fala de alguém vale até o parágrafo acabar
    return saida


def _da_gravacao(visto) -> list[Dita]:
    palavras, saida = visto.analise.palavras, []
    limites = pecas.frases(palavras)
    for n, (i, j) in enumerate(limites):
        de = max(0.0, palavras[i].inicio - ANTES_S)
        depois = palavras[limites[n + 1][0]].inicio if n + 1 < len(limites) else visto.duracao
        ate = min(visto.duracao, palavras[j - 1].fim + DEPOIS_S, depois)
        saida.append(Dita(
            pecas.texto_das(palavras[i:j]), "", depois - ate > PAUSA_DO_PARAGRAFO_S, visto.arquivo, de, ate, visto.analise.lufs, max(0.0, depois - ate),
            tuple((p.texto, p.inicio - de, p.fim - de) for p in palavras[i:j])))
    return saida


# --- a voz ----------------------------------------------------------------------------------------------------------------


def _voz_de(c: Contexto, qual: str):
    """A voz pedida em `qual`, na língua do vídeo. No automático, e quando ela não fala essa língua, a sugerida."""
    from esteira.estudio import voz

    da_lingua = voz.vozes(c.idioma)
    if not da_lingua:
        return None
    escolhida = str(c[qual])
    if escolhida == AUTOMATICA and da_lingua[0].experimental:
        escolhida = f"{c.idioma}-{SEM_A_NATURAL[qual]}"
    tipo = escolhida.partition("-")[2]
    return next((v for v in da_lingua if v.id == escolhida), None) or next((v for v in da_lingua if v.id.partition("-")[2] == tipo), da_lingua[0])


def _elenco(c: Contexto, frases: Sequence[Dita]) -> dict[str, object]:
    """Uma voz para cada personagem: a de quem narra é a escolhida, e as outras são as próximas da lista."""
    from esteira.estudio import voz

    narrador = _voz_de(c, "voz")
    if narrador is None:
        return {}
    livres = [v for v in voz.vozes(c.idioma) if v.id != narrador.id]
    if (outra := _voz_de(c, "voz_dos_personagens")) and outra.id != narrador.id:
        livres = [outra, *(v for v in livres if v.id != outra.id)]
    nomes = list(dict.fromkeys(f.quem for f in frases))
    elenco = {"": narrador}
    for n, nome in enumerate(n for n in nomes if n):
        elenco[nome] = livres[n % len(livres)] if livres else narrador
    return elenco


def _lufs(arquivo: Path) -> float | None:
    from esteira.estudio.analise import medir_volume

    try:
        return medir_volume(arquivo).get("lufs")
    except (RuntimeError, OSError):
        return None


def _gravar_voz(c: Contexto, texto: str, voz) -> tuple[Path, list[dict], float | None]:
    """O texto de uma pessoa inteiro, num arquivo só. Fica guardado: o mesmo texto na mesma voz não é gerado de novo."""
    from esteira.estudio import voz as vozes

    velocidade = float(c["velocidade_da_voz"])
    marca = hashlib.sha256(f"{voz.id}|{velocidade}|{texto}".encode()).hexdigest()[:16]
    pasta = c.projeto.pasta / PASTA
    arquivo, dados = pasta / f"{marca}.wav", pasta / f"{marca}.json"
    if arquivo.is_file() and dados.is_file():
        guardado = json.loads(dados.read_text("utf-8"))
        return arquivo, guardado["frases"], guardado["lufs"]
    caminhos.garantir_escrita(pasta, base_extra=c.projeto.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    feita = vozes.narrar(texto, voz, arquivo, velocidade)
    frases = [{"texto": f.texto, "de": f.inicio_us / 1e6, "ate": f.fim_us / 1e6} for f in feita.frases]
    lufs = _lufs(arquivo)
    caminhos.gravar_atomico(dados, json.dumps({"voz": voz.id, "frases": frases, "lufs": lufs}, ensure_ascii=False, indent=1) + "\n", newline="\n")
    return arquivo, frases, lufs


def _palavras_no_tempo(texto: str, dura: float) -> tuple[tuple[str, float, float], ...]:
    """O tempo de cada palavra, estimado pelo tamanho dela. A pontuação conta como um respiro."""
    palavras = texto.split()
    pesos = [len(re.sub(r"\W", "", p)) + 1.5 + (2.5 if p[-1] in ",;:—" else 0) for p in palavras]
    total, corrido, saida = sum(pesos) or 1, 0.0, []
    for p, peso in zip(palavras, pesos):
        saida.append((p, dura * corrido / total, dura * (corrido + peso) / total))
        corrido += peso
    return tuple(saida)


def _casar(frases: Sequence[Dita], lidas: Sequence[dict]) -> list[tuple[float, float]] | None:
    """Onde está cada frase do roteiro dentro do arquivo: a voz pode ter dividido ou juntado de outro jeito."""
    def limpo(t: str) -> str:
        return re.sub(r"\W", "", t).lower()

    tempos, k = [], 0
    for f in frases:
        falta, de, ate = limpo(f.texto), None, 0.0
        while falta and k < len(lidas):
            pedaco = limpo(lidas[k]["texto"])
            if pedaco and not falta.startswith(pedaco):
                return None
            de = lidas[k]["de"] if de is None else de
            ate, falta, k = lidas[k]["ate"], falta[len(pedaco):], k + 1
        if falta or de is None:
            return None
        tempos.append((de, ate))
    return tempos


def _sem_voz(frases: Sequence[Dita]) -> list[Dita]:
    return [replace(f, ate=max(1.2, len(f.texto) / LETRAS_POR_SEGUNDO), palavras=_palavras_no_tempo(f.texto, max(1.2, len(f.texto) / LETRAS_POR_SEGUNDO)))
            for f in frases]


def narrar(c: Contexto) -> Locucao:
    """O roteiro com som. Sem voz instalada, o vídeo sai só com o texto na tela, e a pessoa fica sabendo."""
    frases = roteiro(c)
    if c.do_papel("narracao"):
        return Locucao(frases)
    from esteira.estudio import voz as vozes

    elenco = _elenco(c, frases)
    problema = ""
    if not elenco:
        problema = f"O computador não narra neste idioma ({c.idioma}). Envie a sua gravação."
    elif not all(vozes.disponivel(v) for v in elenco.values()):
        problema = "A voz do computador não está instalada."
    elif any(vozes.faltam(v) for v in elenco.values()):
        problema = f"Falta baixar a voz do computador. No terminal: {vozes.comando_de_baixar()}"
    if problema:
        c.avisos.append(f"{problema} O vídeo ficou sem narração, só com o texto na tela. Gravar com a sua voz também serve, e fica melhor.")
        return Locucao(_sem_voz(frases))
    prontas: list[Dita | None] = [None] * len(frases)
    try:
        for quem, voz in elenco.items():
            dele = [k for k, f in enumerate(frases) if f.quem == quem]
            if not dele:
                continue
            texto = "\n".join(frases[k].texto for k in dele)
            arquivo, lidas, lufs = _gravar_voz(c, texto, voz)
            tempos = _casar([frases[k] for k in dele], lidas)
            for n, k in enumerate(dele):
                origem = arquivo
                if tempos is None:  # a divisão não bateu: uma frase por arquivo, que não tem como errar
                    origem, partes, lufs = _gravar_voz(c, frases[k].texto, voz)
                    de, ate = partes[0]["de"], partes[-1]["ate"]
                else:
                    de, ate = tempos[n]
                antes = min(ANTES_S, de)
                prontas[k] = replace(
                    frases[k], arquivo=origem.relative_to(c.projeto.pasta).as_posix(), de=de - antes, ate=ate, lufs=lufs,
                    palavras=tuple((p, a + antes, b + antes) for p, a, b in _palavras_no_tempo(frases[k].texto, ate - de)))
    except vozes.ErroVoz as erro:
        c.avisos.append(f"A narração não saiu ({erro}). O vídeo ficou só com o texto na tela.")
        return Locucao(_sem_voz(frases))
    c.avisos.append(
        "Narração feita por computador, em fase experimental: ouça antes de publicar. A sua gravação soa melhor."
        if any(v.experimental for v in elenco.values()) else "Narração feita por computador: ouça antes de publicar.")
    return Locucao([p for p in prontas if p], True, {q: v.nome.get("pt", v.id) for q, v in elenco.items()})


# --- na timeline --------------------------------------------------------------------------------------------------------


def enfileirar(c: Contexto, frases: Sequence[Dita], virada: int = -1, silencio: float = 0.0, comeco: float = 0.0, aperta: bool = False) -> list[NaLinha]:
    """As frases uma atrás da outra, com as pausas. `virada`: a frase da revelação, que vem depois de um silêncio.
    `aperta`: as pausas encurtam até ela."""
    ritmo, saida, agora = float(c["pausas"]), [], comeco
    for k, f in enumerate(frases):
        if f.pausa is not None:
            pausa = min(f.pausa, PAUSA_DO_PARAGRAFO_S * ritmo) if c["corta_pausas"] else f.pausa
        else:
            pausa = (PAUSA_DO_PARAGRAFO_S if f.fecha else PAUSA_DA_FRASE_S) * ritmo
        if aperta and virada > 0 and k < virada:
            pausa *= 1 - 0.55 * k / virada
        if k + 1 == virada:
            pausa = max(pausa, silencio)
        if k + 1 == len(frases):
            pausa = SOBRA_NO_FIM_S
        inicio, fim = c.q(agora), c.q(agora + f.dura)
        agora += f.dura + pausa
        saida.append(NaLinha(f, inicio, max(inicio + 2, fim), max(inicio + 2, c.q(agora))))
    return saida


def faladas(c: Contexto, postas: Sequence[NaLinha]) -> list[Falada]:
    return [Falada(p, x.inicio / c.fps + a, x.inicio / c.fps + max(b, a + 0.04), x.dita.quem) for x in postas for p, a, b in x.dita.palavras]


def trilha_da_voz(c: Contexto, postas: Sequence[NaLinha]) -> Trilha:
    itens = []
    for k, x in enumerate(postas):
        if not x.dita.arquivo:
            continue
        itens.append(Som(
            f"voz-{k:03d}", x.inicio, x.fim - x.inicio, arquivo=x.dita.arquivo, entrada_us=micros(x.dita.de),
            volume_db=pecas.ajuste_de_volume(x.dita.lufs, pecas.FALA_LUFS), sobe=1, desce=min(2, (x.fim - x.inicio) // 3),
            motivo="a narração" + (f" ({x.dita.quem})" if x.dita.quem else "")))
    return Trilha("voz", "som", "voz", tuple(itens))
