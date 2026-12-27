"""O último olhar: o agente vê o corte pronto, quadro a quadro com a fala, antes da pessoa.

A conferência mede som, rosto e legenda, mas não sabe se a foto na tela é mesmo de quem se fala. Aqui o motor recebe
uma folha com quadros do corte.mp4 e o que se ouve em cada um, e responde duas coisas: quais imagens saem e o que está
estranho nos outros quadros. A imagem reprovada sai e o corte é montado de novo; o resto vira aviso para a pessoa.

Ele só tira: não põe imagem, não muda texto nem trecho, e não toca em corte que a pessoa já mudou ou aprovou.
"""

import json
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from esteira import autoria, caminhos, config, julgamento
from esteira.conferencia import marca_do_video
from esteira.cortar import CORTE_MP4, TRABALHO
from esteira.fluxo_imagens import chave_momento
from esteira.imagens_no_video import no_corte
from esteira.midia import executar_ffmpeg
from esteira.modelos import Corte, Cue
from esteira.motor import Pergunta
from esteira.pedidos import ARQUIVO as PEDIDOS, gravar_pedidos, ler_pedidos
from esteira.receita import duracao_principal, ler_receita

ARQUIVO, FOLHA = "olhar.json", "olhar.jpg"
QUADROS = 12
ABERTURA = 0.5  # segundo do quadro que decide se a pessoa fica
LARGURA, ALTURA, POR_LINHA = 300, 533, 4
FALA_EM_VOLTA = 1.5  # segundos de fala, antes e depois do quadro, que vão junto na pergunta
LIMITE_DO_TEXTO = 140
TIPOS = {"foto": "foto", "ia": "imagem de IA", "noticia": "cartão de notícia"}


@dataclass(frozen=True)
class Quadro:
    numero: int
    tempo: float
    fala: str
    chave: str = ""  # o momento da imagem que está na tela; vazio: é a gravação
    imagem: str = ""  # o que ela é, em palavras


def _curto(texto: object, limite: int = LIMITE_DO_TEXTO) -> str:
    limpo = " ".join(str(texto or "").split())
    return limpo if len(limpo) <= limite else limpo[: limite - 1].rstrip() + "…"


def _fala(legenda: Sequence[Cue], inicio: float, fim: float) -> str:
    return " ".join(" ".join(t.linhas) for t in legenda if t.fim > inicio and t.inicio < fim)


def _espalhar(tempos: list[float], cobertos: list[tuple[float, float]], duracao: float, quantos: int) -> list[float]:
    """Os pontos mais longe dos que já entraram, sem repetir imagem que já tem o seu quadro."""
    livres = [t / 2 for t in range(1, int(duracao * 2)) if not any(a <= t / 2 <= b for a, b in cobertos)]
    escolhidos = list(tempos)
    while livres and len(escolhidos) < quantos:
        melhor = max(livres, key=lambda t: min((abs(t - e) for e in escolhidos), default=duracao))
        if any(abs(melhor - e) < 1.0 for e in escolhidos):
            break
        escolhidos.append(melhor)
        livres.remove(melhor)
    return escolhidos


def escolher_quadros(legenda: Sequence[Cue], imagens: list[dict], duracao: float, quantos: int = QUADROS) -> list[Quadro]:
    """O meio de cada imagem, a abertura e o resto espalhado pelo corte, em ordem de tempo."""
    na_tela = [i for i in imagens if float(i.get("fim", 0)) > float(i.get("inicio", 0))][:quantos]
    cobertos = [(float(i["inicio"]), float(i["fim"])) for i in na_tela]
    das_imagens = {round((a + b) / 2, 2): i for (a, b), i in zip(cobertos, na_tela)}
    tempos = list(das_imagens)
    if len(tempos) < quantos and duracao > ABERTURA and not any(a <= ABERTURA <= b for a, b in cobertos):
        tempos.append(ABERTURA)
    quadros = []
    for numero, tempo in enumerate(sorted(_espalhar(tempos, cobertos, duracao, quantos)), 1):
        imagem = das_imagens.get(tempo)
        if imagem is None:
            quadros.append(Quadro(numero, tempo, _fala(legenda, tempo - FALA_EM_VOLTA, tempo + FALA_EM_VOLTA)))
            continue
        titulo = (imagem.get("credito") or {}).get("titulo") if isinstance(imagem.get("credito"), dict) else ""
        o_que = TIPOS.get(str(imagem.get("tipo")), "imagem") + (f" \"{_curto(titulo)}\"" if titulo else "")
        fala = _fala(legenda, float(imagem["inicio"]) - FALA_EM_VOLTA, float(imagem["fim"]) + FALA_EM_VOLTA)
        quadros.append(Quadro(numero, tempo, fala, str(imagem.get("momento") or ""), o_que))
    return quadros


def desenhar_folha(video: Path, quadros: Sequence[Quadro], saida: Path) -> None:
    """Uma imagem só com os quadros, cada um com o número no canto (vermelho quando há imagem na tela)."""
    from PIL import Image, ImageDraw, ImageFont

    linhas = (len(quadros) + POR_LINHA - 1) // POR_LINHA
    folha = Image.new("RGB", (LARGURA * POR_LINHA, ALTURA * linhas), "black")
    letra = ImageFont.load_default(26)
    with tempfile.TemporaryDirectory(prefix="olhar-") as pasta:
        for posicao, quadro in enumerate(quadros):
            arquivo = Path(pasta) / f"{quadro.numero}.png"
            executar_ffmpeg(["-ss", f"{quadro.tempo:.3f}", "-i", str(video), "-frames:v", "1",
                             "-vf", f"scale={LARGURA}:{ALTURA}", str(arquivo)])
            if not arquivo.is_file():
                continue
            with Image.open(arquivo) as aberto:
                imagem = aberto.convert("RGB")
            desenho = ImageDraw.Draw(imagem)
            desenho.rectangle((0, 0, 44, 36), fill="#c2261c" if quadro.chave else "black")
            desenho.text((22, 18), str(quadro.numero), fill="white", font=letra, anchor="mm")
            folha.paste(imagem, (LARGURA * (posicao % POR_LINHA), ALTURA * (posicao // POR_LINHA)))
    folha.save(saida, quality=88)


# --- a pergunta e a conferência da resposta -----------------------------------------------------------------------


def pergunta(corte: Corte, quadros: Sequence[Quadro], folha: Path, contexto: Path | None = None) -> Pergunta:
    linhas = [f"Quadro {q.numero}, {q.tempo:.1f} s{f', IMAGEM na tela ({q.imagem})' if q.chave else ''}\n  fala: \"{q.fala or '(sem fala)'}\""
              for q in quadros]
    tarefa = f"""Este é o corte {corte.numero} ("{corte.titulo}") já montado, em {len(quadros)} quadros. Olhe a folha como quem
abre o vídeo no celular pela primeira vez e diga o que você não deixaria ir ao ar.
folha: {folha.as_posix()} (o número está no canto de cada quadro; vermelho quando há imagem na tela)

1. Imagens. Uma imagem só fica se quem assiste entende, em dois segundos e sem explicação, que ela mostra o que a fala
diz. Tire quando for outra pessoa, outro lugar ou outra época; quando for documento, tabela ou letra que não dá para ler
no celular; quando for genérica e não ajudar; quando insinuar algo que a fala não diz; ou quando o assunto ficou fora do
quadro. Se você não reconhece a pessoa, compare com o título da foto e com a fala, e não adivinhe. Na dúvida, tire: corte
sem imagem é melhor do que com imagem errada.

2. Os outros quadros. Aponte só o que uma pessoa repararia: rosto cortado ou coberto pela legenda, quadro vazio ou
preto, legenda cortada ou em cima de outro texto. Está tudo certo? Lista vazia. Não comente gosto."""
    exemplo = [q.numero for q in quadros if q.chave] or [2]
    resposta = f"""{{"imagens": {{"{exemplo[0]}": {{"fica": false, "motivo": "a foto é de outra pessoa"}}}},
 "estranhos": [{{"quadro": 1, "problema": "a legenda cobre a boca"}}]}}
Em "imagens", uma resposta para cada quadro com imagem ({', '.join(str(q.numero) for q in quadros if q.chave) or 'nenhum: use {}'}); \
"motivo" é obrigatório quando "fica" é false. Frases curtas, para quem não é técnico."""
    return Pergunta(f"{corte.numero:02d}-olhar", julgamento._pedido(tarefa, resposta, (), "\n".join(linhas), contexto),
                    (folha,) if folha.is_file() else ())


def conferir(dados: dict, quadros: Sequence[Quadro]) -> list[str]:
    imagens, estranhos = dados.get("imagens"), dados.get("estranhos")
    if not isinstance(imagens, dict):
        return ['falta o objeto "imagens" (use {} se nenhum quadro tem imagem)']
    if not isinstance(estranhos, list):
        return ['falta a lista "estranhos" (use [] se está tudo certo)']
    problemas = []
    for q in quadros:
        if not q.chave:
            continue
        valor = imagens.get(str(q.numero))
        if not isinstance(valor, dict) or not isinstance(valor.get("fica"), bool):
            problemas.append(f'quadro {q.numero}: diga se a imagem fica ({{"fica": true}} ou {{"fica": false, "motivo": "..."}})')
        elif not valor["fica"] and not _curto(valor.get("motivo")):
            problemas.append(f"quadro {q.numero}: falta o motivo de tirar a imagem")
    sobram = sorted(set(imagens) - {str(q.numero) for q in quadros if q.chave})
    if sobram:
        problemas.append(f"sem imagem na tela: quadro {', '.join(sobram)}")
    numeros = {q.numero for q in quadros}
    for e in estranhos:
        if not isinstance(e, dict) or type(e.get("quadro")) is not int or e["quadro"] not in numeros or not _curto(e.get("problema")):
            problemas.append(f'cada item de "estranhos" tem "quadro" (1 a {len(quadros)}) e "problema"')
            break
    return problemas


# --- no `fazer` ---------------------------------------------------------------------------------------------------


@dataclass
class Olhada:
    quadros: list[Quadro]
    tirar: dict[str, str]  # chave do momento -> motivo
    avisos: list[str]


def ler(destino: Path) -> dict | None:
    """O que o agente viu, só se for deste corte.mp4."""
    try:
        dados = json.loads((Path(destino) / TRABALHO / ARQUIVO).read_text("utf-8"))
        return dados if dados["video"] == marca_do_video(Path(destino) / CORTE_MP4) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _minuto(segundos: float) -> str:
    return f"{int(segundos) // 60}:{int(segundos) % 60:02d}"


def olhar(r, corte: Corte) -> Olhada | None:
    """Pergunta ao motor o que ele não deixaria ir ao ar. None: este vídeo já foi visto. `r`: a Rodada do `fazer`."""
    destino = r.destino(corte)
    if ler(destino) is not None:
        return None
    receita = ler_receita(destino / TRABALHO)
    quadros = escolher_quadros(receita.legenda, no_corte(destino), duracao_principal(receita))
    if not quadros:
        return None
    folha = caminhos.garantir_escrita(destino / TRABALHO / FOLHA, base_extra=r.pasta)
    r.deps.olhar(destino / CORTE_MP4, quadros, folha)
    dados = r.motor.perguntar(r.pasta, pergunta(corte, quadros, folha), lambda d: conferir(d, quadros))
    por_numero = {q.numero: q for q in quadros}
    tirar = {q.chave: _curto(dados["imagens"][str(q.numero)]["motivo"]) for q in quadros
             if q.chave and not dados["imagens"][str(q.numero)]["fica"]}
    avisos = [f"vale olhar em {_minuto(por_numero[e['quadro']].tempo)}: {_curto(e['problema'])}" for e in dados["estranhos"]]
    return Olhada(quadros, tirar, avisos)


def _tirar_imagens(r, corte: Corte, tirar: dict[str, str]) -> list[str]:
    trabalho = r.destino(corte) / TRABALHO
    momentos, avisos = ler_pedidos(trabalho), []
    for m in momentos:
        motivo = tirar.get(chave_momento(m))
        if motivo and not m.descartar:
            m.descartar, m.motivo = True, f"tirada ao olhar o corte pronto: {motivo}"
            avisos.append(f"tirei a imagem de {_minuto(m.inicio)} ({_curto(m.nome, 60)}): {motivo}")
    if avisos:
        gravar_pedidos(trabalho, momentos)
        r.marcar(corte, f"{TRABALHO}/{PEDIDOS}")
    return avisos


def aplicar(r, corte: Corte, olhada: Olhada) -> list[str]:
    """Tira as imagens reprovadas, monta e confere de novo, e guarda o que foi visto. Devolve os avisos do corte."""
    from esteira.consertos import conferir_e_consertar
    from esteira.fazer import _exigir_montagem

    destino, avisos = r.destino(corte), []
    if olhada.tirar and autoria.e_nosso(destino, f"{TRABALHO}/{PEDIDOS}"):
        avisos = _tirar_imagens(r, corte, olhada.tirar)
        if avisos:
            _exigir_montagem(r.deps.remontar(r.pasta, corte.numero))
            r.marcar(corte, CORTE_MP4)
            if r.deps.conferir is not None:
                relatorio = conferir_e_consertar(r, corte)
                r.andamento.conferencia(corte, relatorio.aprovado)
    elif olhada.tirar:  # a lista de imagens é da pessoa: só conta
        avisos = [f"vale trocar uma imagem: {motivo}" for motivo in olhada.tirar.values()]
    registro = {"video": marca_do_video(destino / CORTE_MP4), "quadros": len(olhada.quadros), "tirou": olhada.tirar,
                "avisos": avisos + olhada.avisos, "data": r.deps.agora().isoformat(timespec="seconds")}
    arquivo = caminhos.garantir_escrita(destino / TRABALHO / ARQUIVO, base_extra=r.pasta)
    caminhos.gravar_atomico(arquivo, json.dumps(registro, ensure_ascii=False, indent=2) + "\n", newline="\n")
    return avisos + olhada.avisos


def ligado(r) -> bool:
    return config.atual().auto_olhar and r.deps.olhar is not None
