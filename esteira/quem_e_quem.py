"""De quem é cada voz, quando a boca não decide (máscara, rosto longe, imagem escura): uma pergunta por episódio ao agente.

As medidas são as mesmas do enquadramento, e ficam guardadas para ele. Só há pergunta se uma voz que fala bastante nos
cortes ficou sem pessoa e se nesses cortes aparecem ao menos duas pessoas. A resposta entra em `transcricao/pessoas.json`,
onde o dono também corrige à mão; "não dá para saber" não grava nada, e vale o que se mediu.
"""

import json
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from esteira import config, julgamento, rostos
from esteira.caminhos import FONTES
from esteira.cortar import ler_aprovados, pasta_do_corte
from esteira.enquadrar import Rosto, TrechoVoz
from esteira.leitura import Leitura, achar_falas, identificar, ler_corte, tamanho_do_video
from esteira.midia import executar_ffmpeg
from esteira.motor import Pergunta
from esteira.pessoas import folha_pessoas, gravar_pessoas, ler_pessoas
from esteira.transcrever import ler_palavras
from esteira.vozes import ErroVozes, ler_vozes

CHAVE, FOLHA_DAS_PESSOAS, FOLHA_DOS_MOMENTOS = "quem-e-quem", "pessoas.jpg", "quem-fala.jpg"
FALA_MINIMA = 8.0  # s da voz nos cortes: menos que isso não vale uma pergunta
PRESENCA = 0.2  # fração do corte em que a pessoa aparece, para ser uma das que conversam
MOMENTOS_POR_VOZ, VOZES_NA_PERGUNTA = 3, 4
MOMENTO_MINIMO = 4.0  # s: uma fala mais curta que o dobro disso é um momento só
PASSO_DOS_QUADROS = 0.5  # s entre os quadros de um mesmo momento
QUADROS, LARGURA_DO_QUADRO, ALTURA_DO_TITULO = 3, 480, 34
LETRAS_DA_FALA = 260
MOTIVO = 200


@dataclass(frozen=True)
class Momento:
    voz: str
    inicio: float
    fim: float
    fala: str

    @property
    def meio(self) -> float:
        return (self.inicio + self.fim) / 2


@dataclass
class Duvida:
    vozes: list[str]  # as que se quer saber de quem são
    pessoas: list[str]  # quem aparece bastante nos cortes
    momentos: list[Momento]
    folhas: tuple[Path, ...] = ()


# --- há dúvida? -------------------------------------------------------------------------------------------------------


def _tempo_da_voz(vozes: Sequence[TrechoVoz], leituras: Sequence[Leitura]) -> dict[str, float]:
    tempos: dict[str, float] = {}
    for leitura in leituras:
        for v in vozes:
            dentro = min(v.fim, leitura.corte.fim) - max(v.inicio, leitura.corte.inicio)
            if dentro > 0:
                tempos[v.voz] = tempos.get(v.voz, 0.0) + dentro
    return tempos


def quem_conversa(leitura: Leitura, pessoas: Sequence[str]) -> set[str]:
    """As pessoas que aparecem numa boa parte do corte, sem quem só passa no fundo."""
    momentos = len({d.tempo for d in leitura.deteccoes})
    vezes = {p: sum(1 for q in pessoas if q == p) for p in set(pessoas) if p}
    return {p for p, n in vezes.items() if n >= PRESENCA * momentos} - leitura.de_passagem(list(pessoas))


def vozes_em_duvida(
    leituras: Sequence[Leitura], donos: Sequence[list[str]], vozes: Sequence[TrechoVoz], ligacao: dict[str, str]
) -> tuple[list[str], list[str]]:
    """(vozes sem dono que falam bastante, pessoas que podem ser elas)."""
    com_varios = [(leitura, quem_conversa(leitura, quem)) for leitura, quem in zip(leituras, donos)]
    com_varios = [(leitura, delas) for leitura, delas in com_varios if len(delas) > 1]
    juntas = {p for _, delas in com_varios for p in delas}
    tempos = _tempo_da_voz(vozes, [leitura for leitura, _ in com_varios])
    faltam = [v for v, t in sorted(tempos.items(), key=lambda i: -i[1]) if t >= FALA_MINIMA and v not in ligacao]
    livres = sorted(juntas - set(ligacao.values()))
    return (faltam[:VOZES_NA_PERGUNTA], livres) if livres else ([], [])


def _momentos(voz: str, vozes: Sequence[TrechoVoz], leituras: Sequence[Leitura], palavras: Sequence) -> list[Momento]:
    """Os trechos mais longos em que só essa voz soa, dentro dos cortes, com o que se diz neles. Uma fala comprida rende
    mais de um momento: num quadro só, a boca de quem fala pode estar fechada."""
    achados: list[tuple[float, float]] = []
    for leitura in leituras:
        for v in vozes:
            a, b = max(v.inicio, leitura.corte.inicio), min(v.fim, leitura.corte.fim)
            sozinha = not any(o.voz != voz and o.inicio < b and a < o.fim for o in vozes)
            if v.voz == voz and b - a > QUADROS * PASSO_DOS_QUADROS and sozinha:
                achados.append((a, b))
    pedacos = []
    for a, b in achados:
        n = max(1, min(-(-MOMENTOS_POR_VOZ // len(achados)), int((b - a) / MOMENTO_MINIMO)))
        pedacos += [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n) for k in range(n)]
    longos = sorted(sorted(pedacos, key=lambda p: p[0] - p[1])[:MOMENTOS_POR_VOZ])
    return [Momento(voz, a, b, " ".join(p.texto for p in palavras if a <= p.inicio < b)[:LETRAS_DA_FALA]) for a, b in longos]


# --- as folhas --------------------------------------------------------------------------------------------------------


def _onde_estavam(tempo: float, leituras: Sequence[Leitura], donos: Sequence[list[str]]) -> dict[str, rostos.Deteccao]:
    perto: dict[str, rostos.Deteccao] = {}
    for leitura, quem in zip(leituras, donos):
        for d, p in zip(leitura.deteccoes, quem):
            if p and abs(d.tempo - tempo) <= 1.0 and (p not in perto or abs(d.tempo - tempo) < abs(perto[p].tempo - tempo)):
                perto[p] = d
    return perto


def desenhar_momentos(
    video: Path, momentos: Sequence[Momento], leituras: Sequence[Leitura], donos: Sequence[list[str]], pessoas: Sequence[str],
    saida: Path,
) -> Path:
    """Uma linha por momento, com três quadros seguidos e o código de cada pessoa em cima do rosto dela."""
    from PIL import Image, ImageDraw, ImageFont

    letra = ImageFont.truetype(str(FONTES / "Montserrat-Bold.ttf"), 20)
    linhas = []
    with tempfile.TemporaryDirectory(prefix="quem-") as pasta:
        for n, momento in enumerate(momentos):
            quadros = []
            for k in range(QUADROS):
                tempo, arquivo = momento.meio + (k - 1) * PASSO_DOS_QUADROS, Path(pasta) / f"{n}-{k}.jpg"
                executar_ffmpeg(["-y", "-ss", f"{tempo:.3f}", "-i", str(video), "-frames:v", "1",
                                 "-vf", f"scale={LARGURA_DO_QUADRO}:-2", str(arquivo)])
                with Image.open(arquivo) as aberta:
                    quadro = aberta.convert("RGB")
                desenho = ImageDraw.Draw(quadro)
                for p, d in _onde_estavam(tempo, leituras, donos).items():
                    if p in pessoas:
                        x, topo = d.x * quadro.width, (d.y - d.altura * 0.95) * quadro.height
                        desenho.text((x, max(2, topo)), p, font=letra, fill="#FFEE00", stroke_width=3, stroke_fill="#000000", anchor="ma")
                quadros.append(quadro)
            linhas.append((momento, quadros))
    altura = max(q.height for _, quadros in linhas for q in quadros)
    folha = Image.new("RGB", (QUADROS * LARGURA_DO_QUADRO, len(linhas) * (altura + ALTURA_DO_TITULO)), "#000000")
    desenho = ImageDraw.Draw(folha)
    for n, (momento, quadros) in enumerate(linhas):
        y = n * (altura + ALTURA_DO_TITULO)
        desenho.text((8, y + 4), f"momento {n + 1}: soa a voz {momento.voz}", font=letra, fill="#FFFFFF")
        for k, quadro in enumerate(quadros):
            folha.paste(quadro, (k * LARGURA_DO_QUADRO, y + ALTURA_DO_TITULO))
    folha.save(saida, quality=85)
    return Path(saida)


# --- a pergunta -------------------------------------------------------------------------------------------------------


def pergunta(duvida: Duvida, contexto: Path | None = None) -> Pergunta:
    linhas = [f"momento {n}: voz {m.voz}, {m.inicio:.1f} a {m.fim:.1f} s\n  fala: \"{m.fala or '(sem transcrição)'}\""
              for n, m in enumerate(duvida.momentos, 1)]
    folhas = "\n".join(f"folha: {f.as_posix()}" for f in duvida.folhas)
    tarefa = f"""O programa separou as vozes do episódio e reconheceu os rostos, mas não conseguiu ligar uma coisa à outra: a boca
não aparece bem. Diga qual pessoa é cada voz: {', '.join(duvida.vozes)}.
{folhas}
A primeira folha mostra cada pessoa com o código dela. A segunda mostra, linha por linha, três quadros seguidos de um
momento em que soa uma voz só, com o código em cima de cada rosto.

Use o que dá para ver e o que se diz: quem pergunta e quem responde, quem segura o microfone ou o celular virado para o
outro, quem gesticula enquanto a voz soa, quem só escuta, se a pessoa que fala diz algo de si que combina com a imagem. A
mesma voz é sempre da mesma pessoa, e duas vozes não são da mesma pessoa.

Não adivinhe: se nada indica com clareza, ou se quem fala não aparece, responda null. Voz errada põe na tela quem está
calado, e isso é pior do que mostrar todos."""
    exemplo = {"vozes": {v: {"pessoa": duvida.pessoas[0], "porque": "segura o microfone e responde às perguntas"} if i == 0
                         else {"pessoa": None, "porque": "não aparece na imagem"} for i, v in enumerate(duvida.vozes[:2])}}
    resposta = f"""{json.dumps(exemplo, ensure_ascii=False)}
Uma resposta para cada voz ({', '.join(duvida.vozes)}). "pessoa" é um destes códigos ou null: {', '.join(duvida.pessoas)}.
"porque" em uma frase curta."""
    return Pergunta(CHAVE, julgamento._pedido(tarefa, resposta, (), "\n".join(linhas), contexto), duvida.folhas)


def conferir(dados: dict, duvida: Duvida) -> list[str]:
    vozes = dados.get("vozes")
    if not isinstance(vozes, dict):
        return ['falta o objeto "vozes"']
    problemas = [f"falta a voz {v}" for v in duvida.vozes if not isinstance(vozes.get(v), dict)]
    problemas += [f"a voz {v} não está na pergunta" for v in vozes if v not in duvida.vozes]
    usadas: dict[str, str] = {}
    for voz in duvida.vozes:
        valor = vozes.get(voz)
        if not isinstance(valor, dict):
            continue
        pessoa = valor.get("pessoa")
        if pessoa is not None and pessoa not in duvida.pessoas:
            problemas.append(f'{voz}: "pessoa" é {", ".join(duvida.pessoas)} ou null')
        elif pessoa is not None and pessoa in usadas:
            problemas.append(f"{voz} e {usadas[pessoa]} não podem ser a mesma pessoa ({pessoa})")
        elif pessoa is not None:
            usadas[pessoa] = voz
        if not str(valor.get("porque") or "").strip():
            problemas.append(f'{voz}: falta o "porque"')
    return problemas


# --- no `fazer` -------------------------------------------------------------------------------------------------------


def procurar(pasta: Path, ler=ler_corte) -> Duvida | None:
    """Mede os cortes (o enquadramento aproveita) e devolve o que precisa ser perguntado; None: nada."""
    pasta = Path(pasta)
    ajustes = config.atual()
    if not ajustes.acha_quem_fala:
        return None
    try:
        vozes, existente = ler_vozes(pasta), ler_pessoas(pasta)
        palavras = ler_palavras(pasta)
    except (ErroVozes, OSError, ValueError, KeyError, TypeError):
        return None  # sem as vozes separadas não há o que ligar
    cortes = ler_aprovados(pasta)
    video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
    if not vozes or not cortes:
        return None
    tamanho = tamanho_do_video(video)
    leituras = [ler(video, pasta_do_corte(pasta, c), c, tamanho) for c in cortes]
    conhecidas, antigas, nomes = existente or ({}, {}, {})
    donos, assinaturas = identificar(leituras, antigas)
    ligacao, _ = achar_falas(leituras, donos, vozes, conhecidas)
    faltam, pessoas = vozes_em_duvida(leituras, donos, vozes, ligacao)
    momentos = [m for voz in faltam for m in _momentos(voz, vozes, leituras, palavras)]
    if not momentos:
        return None
    gravar_pessoas(pasta, conhecidas, {**assinaturas, **antigas}, nomes)  # os códigos da folha continuam os mesmos depois
    melhores: dict[str, tuple[float, Rosto]] = {}
    for leitura, quem in zip(leituras, donos):
        for d, p in zip(leitura.deteccoes, quem):
            if p in pessoas and (p not in melhores or d.altura > melhores[p][1].altura):
                melhores[p] = d.tempo, Rosto(p, d.x, d.y, d.largura, d.altura)
    das_pessoas, dos_momentos = (pasta / "transcricao" / n for n in (FOLHA_DAS_PESSOAS, FOLHA_DOS_MOMENTOS))
    folha_pessoas(video, melhores, ligacao, _tempo_da_voz(vozes, leituras), nomes, das_pessoas)
    desenhar_momentos(video, momentos, leituras, donos, pessoas, dos_momentos)
    vozes_perguntadas = [v for v in faltam if any(m.voz == v for m in momentos)]
    return Duvida(vozes_perguntadas, pessoas, momentos, (das_pessoas, dos_momentos))


def gravar_resposta(pasta: Path, dados: dict) -> list[str]:
    """Põe as vozes respondidas no pessoas.json, sem mexer no que já estava lá. Devolve o que mudou, em palavras."""
    ligacao, assinaturas, nomes = ler_pessoas(pasta) or ({}, {}, {})
    novas = []
    for voz, valor in dados["vozes"].items():
        pessoa = valor["pessoa"]
        if pessoa is None or voz in ligacao or pessoa in ligacao.values():
            continue
        ligacao[voz] = pessoa
        novas.append(f"A voz {voz} é de {nomes.get(pessoa) or pessoa} ({' '.join(str(valor['porque']).split())[:MOTIVO]})")
    if novas:
        gravar_pessoas(pasta, ligacao, assinaturas, nomes)
    return novas


def resolver(r, achar=procurar) -> list[str]:
    """Pergunta ao motor, se for preciso, e grava. Levanta Pendente quando quem responde é a sessão."""
    duvida = achar(r.pasta)
    if duvida is None:
        return []
    dados = r.motor.perguntar(r.pasta, pergunta(duvida), lambda d: conferir(d, duvida))
    return gravar_resposta(r.pasta, dados)

