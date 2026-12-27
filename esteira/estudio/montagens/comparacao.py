"""Antes e depois: as duas imagens alinhadas, a revelação no ponto forte e, no fim, as duas lado a lado."""

import hashlib
import json
from dataclasses import dataclass, replace

import numpy as np

from esteira.estudio.linha import TELA, Caixa, Linha, Mascara, Movimento, Texto, Transicao, Trilha, Visual, micros
from esteira.estudio.montagens import Contexto, Visto, pecas

ROTULOS = {"pt": ("Antes", "Depois"), "en": ("Before", "After"), "es": ("Antes", "Después"), "fr": ("Avant", "Après"),
           "it": ("Prima", "Dopo"), "de": ("Vorher", "Nachher")}
CORRE_S = 0.9  # a linha que revela
LADO_MAIOR = 2200
PARECIDAS = 0.35  # quantos dos pontos achados precisam concordar para o alinhamento valer
PONTOS_MINIMOS = 25
MUSICA_SOZINHA = 5.0
TAMANHO_DO_ROTULO = {"impacto": 0.11}  # letra estreita precisa ser maior para ler igual
BEIRADA = 0.06  # do rótulo até o lado da tela
MOSTRA_POUCO = 0.6  # a tela cheia mostraria menos que isto da foto: ela aparece inteira, num cartão
MARGEM = 0.05
COLUNA = 0.19  # a coluna mais estreita em que o rótulo ao lado do cartão ainda é grande
ALTO_DO_ROTULO = 0.095
VOLTA_ATE = 0.35  # quanto do depois continua na tela quando a linha volta
EMBAIXO_DA_LINHA = 0.50  # da altura: logo abaixo de onde a linha para
RAIO, SOMBRA = 0.022, 0.5
NO_CARTAO = {"impacto": (0.12, 0.10), "espacado": (0.042, 0.036)}  # a letra ao lado do cartão e em cima dele


@dataclass(frozen=True)
class Par:
    antes: Visto
    depois: Visto
    arquivo_antes: str
    arquivo_depois: str
    alinhado: bool = False
    area: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)  # o pedaço do depois que ficou, em frações dele


# --- o alinhamento --------------------------------------------------------------------------------------------------------


def _transformacao(antes: np.ndarray, depois: np.ndarray) -> np.ndarray | None:
    """A matriz que leva o antes para cima do depois (gira, aumenta e desloca). None: não dá para ter certeza."""
    import cv2

    cinzas = [cv2.cvtColor(i, cv2.COLOR_BGR2GRAY) for i in (antes, depois)]
    escalas = [min(1.0, 1000 / max(i.shape)) for i in cinzas]
    menores = [cv2.resize(i, None, fx=e, fy=e, interpolation=cv2.INTER_AREA) for i, e in zip(cinzas, escalas)]
    orb = cv2.ORB_create(3000)
    (pa, da), (pd, dd) = (orb.detectAndCompute(i, None) for i in menores)
    if da is None or dd is None or len(pa) < PONTOS_MINIMOS or len(pd) < PONTOS_MINIMOS:
        return None
    pares = [m for m, *n in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, dd, k=2) if n and m.distance < 0.75 * n[0].distance]
    if len(pares) < PONTOS_MINIMOS:
        return None
    de = np.float32([pa[m.queryIdx].pt for m in pares]) / escalas[0]
    para = np.float32([pd[m.trainIdx].pt for m in pares]) / escalas[1]
    matriz, certos = cv2.estimateAffinePartial2D(de, para, method=cv2.RANSAC, ransacReprojThreshold=max(depois.shape) * 0.006)
    if matriz is None or certos.sum() < PONTOS_MINIMOS or certos.mean() < PARECIDAS:
        return None
    escala, giro = float(np.hypot(matriz[0, 0], matriz[1, 0])), abs(float(np.degrees(np.arctan2(matriz[1, 0], matriz[0, 0]))))
    comum = min(depois.shape[1] / antes.shape[1], depois.shape[0] / antes.shape[0])
    return matriz if 0.5 < escala / comum < 2.0 and giro < 20 else None


def _maior_area(cheio: np.ndarray) -> tuple[int, int, int, int]:
    """O retângulo, com o mesmo centro que vai encolhendo, em que as duas imagens têm conteúdo."""
    h, w = cheio.shape
    x0, y0, x1, y1 = 0, 0, w, h
    for _ in range(400):
        lados = {"x0": cheio[y0:y1, x0].mean(), "x1": cheio[y0:y1, x1 - 1].mean(), "y0": cheio[y0, x0:x1].mean(), "y1": cheio[y1 - 1, x0:x1].mean()}
        pior = min(lados, key=lados.get)
        if lados[pior] > 0.995 or x1 - x0 < w * 0.4 or y1 - y0 < h * 0.4:
            break
        passo = max(1, min(w, h) // 200)
        x0, x1 = (x0 + passo, x1) if pior == "x0" else (x0, x1 - passo) if pior == "x1" else (x0, x1)
        y0, y1 = (y0 + passo, y1) if pior == "y0" else (y0, y1 - passo) if pior == "y1" else (y0, y1)
    return x0, y0, x1, y1


def _alinhar(c: Contexto, antes: Visto, depois: Visto) -> tuple[str, str, tuple[float, float, float, float]] | None:
    """As duas fotos recortadas na mesma área, prontas para uma ficar por cima da outra, e que área do depois é essa. As
    originais não mudam."""
    import cv2

    from esteira import caminhos
    from esteira.estudio import quadros

    origens = [c.projeto.pasta / v.arquivo for v in (antes, depois)]
    marca = hashlib.sha256("|".join(f"{o.name}{o.stat().st_size}{o.stat().st_mtime_ns}" for o in origens).encode()).hexdigest()[:12]
    pasta = c.projeto.pasta / "analise" / "alinhadas"
    destinos = [pasta / f"{marca}-{lado}.jpg" for lado in ("antes", "depois")]
    medida = pasta / f"{marca}.json"
    if not all(d.is_file() for d in (*destinos, medida)):
        if (pasta / f"{marca}.nao").is_file():
            return None
        a, b = (quadros.ler_imagem(o, LADO_MAIOR)[..., :3] for o in origens)
        matriz = _transformacao(np.ascontiguousarray(a), np.ascontiguousarray(b))
        caminhos.garantir_escrita(pasta, base_extra=c.projeto.pasta)
        pasta.mkdir(parents=True, exist_ok=True)
        if matriz is None:
            (pasta / f"{marca}.nao").touch()
            return None
        h, w = b.shape[:2]
        movida = cv2.warpAffine(a, matriz, (w, h), flags=cv2.INTER_CUBIC)
        cheio = cv2.warpAffine(np.ones(a.shape[:2], np.float32), matriz, (w, h), flags=cv2.INTER_NEAREST)
        x0, y0, x1, y1 = _maior_area(cheio)
        if cheio[y0:y1, x0:x1].mean() < 0.99:
            (pasta / f"{marca}.nao").touch()
            return None
        for destino, imagem in zip(destinos, (movida, b)):
            destino.write_bytes(cv2.imencode(".jpg", imagem[y0:y1, x0:x1], [cv2.IMWRITE_JPEG_QUALITY, 94])[1].tobytes())
        medida.write_text(json.dumps([x0 / w, y0 / h, x1 / w, y1 / h]), "utf-8")
    um, outro = (d.relative_to(c.projeto.pasta).as_posix() for d in destinos)
    return um, outro, tuple(json.loads(medida.read_text("utf-8")))


def _pares(c: Contexto) -> list[Par]:
    antes, depois = c.do_papel("antes"), c.do_papel("depois")
    if len(antes) != len(depois):
        c.avisos.append(f"Há {len(antes)} de antes e {len(depois)} de depois: usei {min(len(antes), len(depois))} par(es), na ordem.")
    saida = []
    for n, (a, d) in enumerate(zip(antes, depois), 1):
        juntos = _alinhar(c, a, d) if c["alinhar"] and not a.video and not d.video else None
        if juntos:
            saida.append(Par(a, d, juntos[0], juntos[1], True, juntos[2]))
            continue
        if c["alinhar"]:
            c.avisos.append(f"Par {n}: não alinhei as duas imagens (não dá para ter certeza de que mostram o mesmo ângulo). Elas só ficam enquadradas igual.")
        saida.append(Par(a, d, a.arquivo, d.arquivo))
    return saida


# --- o plano --------------------------------------------------------------------------------------------------------------


def perguntar(c: Contexto) -> str:
    return ""  # nada aqui é de gosto do agente: a ordem é a da pessoa, e o texto, só o dela


def conferir(plano: dict, c: Contexto) -> list[str]:
    return []


def sem_agente(c: Contexto) -> dict:
    return {"motivo": "primeiro como era, depois a revelação, e no fim as duas juntas"}


# --- a timeline ----------------------------------------------------------------------------------------------------------


def _metades(c: Contexto, par: Par) -> tuple[Caixa, Caixa]:
    """A tela partida ao meio, no sentido que corta menos as fotos. No 9:16, sempre uma em cima da outra."""
    de_pe, deitadas = (Caixa(0, 0, 0.5, 1), Caixa(0.5, 0, 0.5, 1)), (Caixa(0, 0, 1, 0.5), Caixa(0, 0.5, 1, 0.5))
    if pecas.forma_da_tela(c) == "em pé":
        return deitadas
    return max((de_pe, deitadas), key=lambda lado: min(pecas.janela_mostrada(par.depois, c, lado[0])))


def _aspecto(par: Par) -> float:
    """Largura por altura do que as duas mostram."""
    m, (x0, y0, x1, y1) = par.depois.medidas, par.area
    return m.largura * (x1 - x0) / (m.altura * (y1 - y0))


def _em_cartao(c: Contexto, par: Par) -> bool:
    """A foto em pé num quadro deitado (ou o contrário) perderia a cena: melhor inteira. No 9:16, vale a tela cheia."""
    if pecas.forma_da_tela(c) == "em pé":
        return False
    mostra = min(pecas.janela_mostrada(par.depois, c))
    return mostra < (0.98 if c["encaixe"] == "desfocado" else MOSTRA_POUCO)


def _cartao(c: Contexto, par: Par, com_texto: bool, dos_dois_lados: bool) -> tuple[Caixa, bool]:
    """(onde fica a foto inteira, se o texto vai ao lado dela). Em cima dela, quando dos lados não sobra lugar.
    `dos_dois_lados`: há rótulo à esquerda e à direita; sem isso, o texto e a foto dividem a tela."""
    tela, aspecto = c.tamanho[0] / c.tamanho[1], _aspecto(par)
    if c.orientacao == "deitado":
        h = 1 - 2 * MARGEM
        w = min(h * aspecto / tela, 1 - 2 * (MARGEM + COLUNA + 0.03))
        h = w * tela / aspecto
        if h > 0.6:
            x = (1 - w) / 2 if dos_dois_lados else min(1 - MARGEM - w, (1 - w) / 2 + 0.13)
            return Caixa(round(x, 4), round((1 - h) / 2, 4), round(w, 4), round(h, 4)), True
    embaixo = 0.15 if com_texto else 0.0
    w = min(1 - 2 * MARGEM, (1 - 2 * MARGEM - ALTO_DO_ROTULO - embaixo) * aspecto / tela)
    h = w * tela / aspecto
    y = (1 - h - ALTO_DO_ROTULO - embaixo) / 2 + ALTO_DO_ROTULO
    return Caixa(round((1 - w) / 2, 4), round(y, 4), round(w, 4), round(h, 4)), False


def _dois_cartoes(c: Contexto, par: Par, com_texto: bool) -> tuple[Caixa, Caixa]:
    """As duas fotos do fim, lado a lado ou uma sobre a outra: o arranjo em que elas ficam maiores."""
    tela, aspecto, vao = c.tamanho[0] / c.tamanho[1], _aspecto(par), 0.025
    corta = 1.0 if c["encaixe"] == "desfocado" else 0.72  # quanto da foto precisa aparecer
    base = 1 - MARGEM - (0.13 if com_texto else 0.0)
    opcoes = []
    for ao_lado in (True, False):
        cabe_w = (1 - 2 * MARGEM - vao) / 2 if ao_lado else 1 - 2 * MARGEM
        cabe_h = base - MARGEM - ALTO_DO_ROTULO if ao_lado else (base - MARGEM - vao) / 2 - ALTO_DO_ROTULO
        forma = min(max(cabe_w * tela / cabe_h, aspecto * corta), aspecto / corta)
        w = min(cabe_w, cabe_h * forma / tela)
        opcoes.append((w * w / forma, ao_lado, w, w * tela / forma))
    _, ao_lado, w, h = max(opcoes)
    if ao_lado:
        x, y = (1 - 2 * w - vao) / 2, (MARGEM + base - h - ALTO_DO_ROTULO) / 2 + ALTO_DO_ROTULO
        return Caixa(round(x, 4), round(y, 4), round(w, 4), round(h, 4)), Caixa(round(x + w + vao, 4), round(y, 4), round(w, 4), round(h, 4))
    x, passo = (1 - w) / 2, h + ALTO_DO_ROTULO + vao
    y = (MARGEM + base - 2 * passo + vao) / 2 + ALTO_DO_ROTULO
    return Caixa(round(x, 4), round(y, 4), round(w, 4), round(h, 4)), Caixa(round(x, 4), round(y + passo, 4), round(w, 4), round(h, 4))


def _de_lado(c: Contexto) -> bool:
    return str(c["revelacao"]) == "cortina" and c["direcao"] != "vertical"


def _escurece_em_cima(c: Contexto, nome: str, inicio: int, dura: int) -> list[Visual]:
    """A letra pequena sem fundo some em céu claro. No 9:16 continua como sempre foi."""
    if str(c["estilo_do_rotulo"]) != "espacado" or c["cor_do_rotulo"] or pecas.forma_da_tela(c) == "em pé":
        return []
    return [Visual(nome, inicio, dura, cor_lisa="#00000094,#00000000", caixa=Caixa(0, 0, 1, 0.26), motivo="deixa o rótulo legível sobre imagem clara")]


def _chao(c: Contexto, par: Par) -> str:
    """A cor escura da própria foto, para o cartão não ficar em cima de um preto qualquer."""
    from esteira.estudio import quadros
    from esteira.estudio.montagens.foto_de_produto import misturar

    escuro = "#0E0F13"
    if not par.depois.video:
        b, g, r = quadros.ler_imagem(c.projeto.pasta / par.depois.arquivo, 64)[..., :3].reshape(-1, 3).mean(axis=0)
        escuro = misturar(escuro, f"#{int(r):02X}{int(g):02X}{int(b):02X}", 0.38)
    return f"{escuro},{misturar(escuro, '#000000', 0.5)},redondo"


def _do_cartao(c: Contexto, nome: str, texto: str, inicio: int, dura: int, caixa: Caixa, ao_lado: bool, lado: str, com_texto: bool = False) -> Texto:
    """O rótulo fora da foto: grande na coluna ao lado dela, ou em cima, na beirada dela."""
    estilo, fundo = str(c["estilo_do_rotulo"]), str(c["cor_do_rotulo"])
    if estilo == "faixa" and fundo in ("", "#0B0B0F"):
        estilo, fundo = "liso", ""  # faixa escura em cima de chão escuro é só um borrão
    grande, menor = NO_CARTAO.get(estilo, (0.085, 0.05))
    if estilo == "espacado" and pecas.forma_da_tela(c) != "em pé":
        grande, menor = 0.058, 0.050
    if ao_lado:
        w = caixa.x - MARGEM - 0.03
        lugar = Caixa(round(MARGEM if lado == "esquerda" else caixa.x + caixa.w + 0.03, 4), 0.33 if com_texto else 0.42, round(w, 4), 0.16)
        alinhar = "direita" if lado == "esquerda" else "esquerda"  # encostado na foto
    else:
        lugar = Caixa(caixa.x, round(caixa.y - ALTO_DO_ROTULO + 0.008, 4), caixa.w, round(ALTO_DO_ROTULO - 0.02, 4))
        alinhar = lado
    return Texto(nome, inicio, dura, texto=texto, estilo=estilo, caixa=lugar, alinhar=alinhar, tamanho=grande if ao_lado else menor, fundo=fundo,
                 entrada="subir", saida="fusao", motivo="diz qual das duas é esta")


def _rotulo(c: Contexto, nome: str, texto: str, inicio: int, dura: int, caixa: Caixa = TELA, lado: str = "centro") -> Texto:
    """`lado`: com a linha que passa de lado, o depois mora à esquerda e o antes à direita, cada um sobre a própria imagem."""
    largura = 0.44 if c.orientacao != "deitado" else 0.24
    altura = 0.055 if c.orientacao == "em pé" else 0.085
    tamanho = TAMANHO_DO_ROTULO.get(str(c["estilo_do_rotulo"]), 0.058)
    if c["estilo_do_rotulo"] == "espacado" and pecas.forma_da_tela(c) != "em pé":
        tamanho = 0.072  # letra fina e aberta: do tamanho das outras, some na tela larga
    altura = round(altura * tamanho / 0.058, 4)
    topo = 0.115 if c.orientacao == "em pé" else 0.07
    if not caixa.cheia:  # dentro da metade dela
        largura = min(largura, caixa.w - 0.08)
        y = caixa.y + (topo if caixa.y == 0 else 0.03)
    else:
        y = topo
    x = {"esquerda": caixa.x + BEIRADA, "direita": caixa.x + caixa.w - BEIRADA - largura}.get(lado, caixa.x + (caixa.w - largura) / 2)
    lugar = Caixa(x, y, largura, altura)
    return Texto(nome, inicio, dura, texto=texto, estilo=str(c["estilo_do_rotulo"]), caixa=lugar, alinhar=lado, tamanho=tamanho, fundo=str(c["cor_do_rotulo"]),
                 entrada="subir", saida="fusao", motivo="diz qual das duas é esta")


class _Mesa:
    def __init__(self, c: Contexto, pares: int = 1):
        self.c, self.pares = c, pares
        self.base: list[Visual] = []
        self.cima: list[Visual] = []
        self.rotulos: list[Texto] = []
        self.efeitos: list[tuple[str, int, float, str]] = []
        self.quadro = 0
        self.chao: list[Visual] = []
        self.sombras: list[Visual] = []
        self.escritos: list[Texto] = []  # o título e o resultado
        self.divide = False  # o fim em duas metades da tela, com o traço no meio

    def imagem(self, nome: str, visto: Visto, arquivo: str, inicio: int, dura: int, correu: int = 0, caixa: Caixa = TELA, par: Par | None = None,
               **campos) -> Visual:
        """`correu`: quadros do vídeo que já passaram, para ele continuar de onde estava. `par`: as duas alinhadas olham para o
        mesmo ponto, o rosto do depois."""
        c = self.c
        campos.setdefault("movimento", Movimento())
        if par and par.alinhado:
            x0, y0, x1, y1 = par.area
            _, x, y = pecas.foco(par.depois, c, 0.0, 0.1, caixa).pontos[0]
            olhar = pecas.Foco(((0, min(1.0, max(0.0, (x - x0) / (x1 - x0))), min(1.0, max(0.0, (y - y0) / (y1 - y0)))),))
        else:
            # Sem rosto em nenhuma, as duas são cortadas na mesma altura, que é a do depois.
            olha = par.depois if par and not visto.analise.rostos and not par.depois.analise.rostos else visto
            olhar = pecas.foco(olha, c, 0.0, max(0.1, dura / c.fps), caixa)
        entrada = 0.0
        if visto.video:
            entrada = correu / c.fps % max(0.1, visto.duracao)
        return Visual(nome, inicio, dura, arquivo=arquivo, entrada_us=micros(entrada), repetir=visto.video, caixa=caixa,
                      encaixe="cobrir" if "raio" in campos else str(c["encaixe"]),
                      foco=olhar.pontos, cor="" if c["cor"] == "original" else str(c["cor"]), **campos)


    def escrever(self, n: int, escrito: tuple[str, str], comeco: int, revela: int, aparece: int, fim: int, caixa: Caixa, no_cartao: bool,
                 ao_lado: bool, de_lado: bool) -> None:
        """O título fica com o antes do primeiro par, e o resultado, com o depois do último. Com a foto num cartão, os dois
        vão para o chão, e não para cima dela."""
        c, (titulo, resultado) = self.c, escrito
        if titulo and n == 0:
            onde, alinhar = _do_texto(caixa, ao_lado, "direita" if de_lado else "esquerda") if no_cartao else (pecas.lugar(c, "legenda"), "centro")
            ate = revela if no_cartao else min(fim, c.q(max(1.6, float(c["segundos_do_antes"]))))
            self.escritos.append(Texto(
                "titulo", comeco, ate - comeco, texto=titulo, estilo="titulo", caixa=onde, alinhar=alinhar, tamanho=0.07 if no_cartao else 0.0,
                entrada="mola", saida="fusao", motivo="o título que você escreveu"))
        if resultado and no_cartao and n == self.pares - 1:
            onde, alinhar = _do_texto(caixa, ao_lado, "esquerda")
            self.escritos.append(Texto("resultado", aparece, fim - aparece, texto=resultado, estilo="liso", caixa=onde, alinhar=alinhar, tamanho=0.044,
                                       entrada="subir", saida="fusao", motivo="o que você informou sobre o resultado"))


def _do_texto(caixa: Caixa, ao_lado: bool, lado: str) -> tuple[Caixa, str]:
    """(onde, alinhamento) do texto que acompanha o cartão: embaixo do rótulo, na coluna, ou embaixo da foto."""
    if not ao_lado:
        return Caixa(caixa.x, round(caixa.y + caixa.h + 0.02, 4), caixa.w, 0.13), "esquerda"
    x = MARGEM if lado == "esquerda" else caixa.x + caixa.w + 0.03
    return Caixa(round(x, 4), 0.50, round(caixa.x - MARGEM - 0.03, 4), 0.26), "direita" if lado == "esquerda" else "esquerda"


def _escritos(c: Contexto) -> tuple[str, str]:
    return str(c["titulo"]).strip(), str(c["resultado"]).strip()


def _batidas(c: Contexto, faixa: Visto | None) -> tuple[float, list[int]]:
    if faixa is None or not faixa.analise.batidas:
        return 0.0, []
    entrada = next(iter(faixa.analise.fortes or faixa.analise.batidas))
    return entrada, [c.q(b - entrada) for b in (faixa.analise.fortes or faixa.analise.batidas) if b > entrada + 0.05]


def _na_batida(quadro: int, batidas: list[int], folga: int, depois_de: int) -> int:
    perto = [b for b in batidas if abs(b - quadro) <= folga and b > depois_de]
    return min(perto, key=lambda b: abs(b - quadro)) if perto else quadro


def _enquanto_volta(c: Contexto, comeca: int, passo: int, voltas: int, fim: int, ate: float) -> tuple[int, int] | None:
    """(de, até) em quadros: a primeira volta da linha, enquanto o depois ocupa menos que `ate` da imagem."""
    from esteira.estudio.movimento import andamento

    anda, desce, sobe = round(passo * 0.8), None, None
    for q in range(passo):
        if desce is None and 1 - (1 - VOLTA_ATE) * andamento(q, 0, anda, "suave") < ate:
            desce = comeca + q
    corre = anda if voltas > 1 else c.q(0.5)
    for q in range(corre + 1):
        if sobe is None and VOLTA_ATE + (1 - VOLTA_ATE) * andamento(q, 0, corre, "suave") > ate:
            sobe = comeca + passo + q
    return (desce, sobe) if desce and sobe and desce + 2 <= sobe <= fim - 2 else None


def _um_par(m: _Mesa, n: int, par: Par, rotulos: tuple[str, str], batidas: list[int]) -> None:
    c, comeco = m.c, m.quadro
    espera, corre = c.q(float(c["segundos_do_antes"])), c.q(CORRE_S)
    revela = max(comeco + c.q(0.6), _na_batida(comeco + espera, batidas, c.q(0.7), comeco + c.q(0.6)))
    fica = c.q(float(c["segundos_do_depois"]))
    jeito, eixo = str(c["revelacao"]), "y" if c["direcao"] == "vertical" else "x"
    cor = str(c["cor_de_destaque"])
    voltas = int(c["voltas"]) if jeito == "cortina" else 0
    passo = c.q(0.95)
    fim = revela + (corre if jeito == "cortina" else 0) + voltas * passo + fica
    de_lado = _de_lado(c)
    forca = float(c["movimento"])
    # Alinhadas, as duas andam juntas e do mesmo jeito: o ponto que se compara não sai do lugar.
    junto = Movimento("aproximar", forca, "suave", 0, fim - comeco) if forca else Movimento()
    escrito, no_cartao = _escritos(c), _em_cartao(c, par)
    com_texto = no_cartao and any(escrito) and n in (0, m.pares - 1)
    caixa, ao_lado = _cartao(c, par, com_texto, de_lado) if no_cartao else (TELA, False)
    cartao = {"caixa": caixa, "raio": RAIO, "sombra": SOMBRA} if no_cartao else {}
    de_cima = {k: v for k, v in cartao.items() if k != "sombra"}  # a sombra do cartão de cima cairia na foto de baixo
    if no_cartao:
        m.chao.append(Visual(f"chao-{n}", comeco, fim - comeco, cor_lisa=_chao(c, par), motivo="as fotos aparecem inteiras em cima dele"))
    else:
        m.sombras += _escurece_em_cima(c, f"sombra-{n}", comeco, fim - comeco)

    def rotulo(nome: str, texto: str, a: int, dura: int, lado: str) -> Texto:
        if not no_cartao:
            return _rotulo(c, nome, texto, a, dura, lado=lado)
        if lado == "centro":
            lado = "esquerda"
        return _do_cartao(c, nome, texto, a, dura, caixa, ao_lado, lado, com_texto)

    m.base.append(m.imagem(f"antes-{n}", par.antes, par.arquivo_antes, comeco, fim - comeco, par=par, movimento=junto, **cartao,
                           motivo="como era", prova=pecas.prova(par.antes, 0, 0, par.antes.material.nome)))
    prova = pecas.prova(par.depois, 0, 0, par.depois.material.nome)
    motivo = "a revelação" + (", com as duas alinhadas" if par.alinhado else "") + (", na batida da música" if revela in batidas else "")

    def depois(parte: int, a: int, b: int, **campos) -> None:
        mexe = replace(junto, fase=a - comeco) if forca else Movimento()
        m.cima.append(m.imagem(f"depois-{n}-{parte}", par.depois, par.arquivo_depois, a, b - a, a - revela, par=par, movimento=mexe, prova=prova, **de_cima, **campos))

    if jeito == "cortina":
        depois(0, revela, revela + corre, mascara=Mascara(eixo, 0, 1, 0, corre, "chega_suave", cor), motivo=motivo)
        agora, largura = revela + corre, 1.0
        for v in range(voltas):  # a linha volta, e a pessoa compara de novo
            para = VOLTA_ATE if v % 2 == 0 else 1.0
            if para < 1 and de_lado:  # o antes volta a aparecer à direita, com o nome dele
                volta = agora + round(passo * 0.45)
                m.rotulos.append(rotulo(f"rotulo-antes-{n}-{v + 1}", rotulos[0], volta, min(fim, agora + round(passo * 1.3)) - volta, "direita"))
            depois(v + 1, agora, agora + passo, mascara=Mascara(eixo, largura, para, 0, round(passo * 0.8), "suave", cor), motivo="a linha volta, para comparar de novo")
            agora, largura = agora + passo, para
        final = {"mascara": Mascara(eixo, largura, 1.0, 0, c.q(0.5), "suave", cor)} if largura < 1 else {}
        depois(voltas + 1, agora, fim, motivo="como ficou", **final)
        ponto = revela + corre // 2
    else:
        tipo, dura = {"flash": ("flash", 0.22), "zoom": ("zoom", 0.3), "circulo": ("circulo", 0.55), "fusao": ("fusao", 0.8)}[jeito]
        depois(0, revela, fim, entrada=Transicao(tipo, c.q(dura), "sai_rapido" if tipo != "fusao" else "suave"), motivo=motivo)
        ponto = revela
    m.rotulos.append(rotulo(f"rotulo-antes-{n}", rotulos[0], comeco + 2, revela - comeco - 2, "direita" if de_lado else "centro"))
    aparece = revela + (corre if jeito == "cortina" else c.q(0.15))
    volta = _enquanto_volta(c, revela + corre, passo, voltas, fim, 0.6 if no_cartao else EMBAIXO_DA_LINHA) if voltas and not de_lado else None
    if volta is None:
        m.rotulos.append(rotulo(f"rotulo-depois-{n}", rotulos[1], aparece, fim - aparece, "esquerda" if de_lado else "centro"))
    elif no_cartao:  # o rótulo mora fora da foto: ele troca quando a maior parte dela troca
        m.rotulos += [rotulo(f"rotulo-depois-{n}", rotulos[1], aparece, volta[0] - aparece, "centro"),
                      rotulo(f"rotulo-antes-{n}-1", rotulos[0], volta[0], volta[1] - volta[0], "centro"),
                      rotulo(f"rotulo-depois-{n}-1", rotulos[1], volta[1], fim - volta[1], "centro")]
    else:  # em cima da foto: o depois continua no alto, e o antes aparece no pedaço dele, embaixo da linha
        embaixo = rotulo(f"rotulo-antes-{n}-1", rotulos[0], volta[0], volta[1] - volta[0], "centro")
        m.rotulos += [rotulo(f"rotulo-depois-{n}", rotulos[1], aparece, fim - aparece, "centro"),
                      replace(embaixo, caixa=replace(embaixo.caixa, y=EMBAIXO_DA_LINHA))]
    m.escrever(n, escrito, comeco, revela, aparece, fim, caixa, no_cartao, ao_lado, de_lado)
    if revela - comeco > c.q(1.7):
        m.efeitos.append(("subida", ponto - 1, -20.0, "prepara a revelação"))
    m.efeitos.append(("sopro" if jeito in ("cortina", "fusao") else "impacto", ponto, -15.0, "o som cai na revelação"))
    m.quadro = fim


def _lado_a_lado(m: _Mesa, par: Par, rotulos: tuple[str, str]) -> None:
    c, inicio, dura = m.c, m.quadro, m.c.q(float(m.c["segundos_do_fim"]))
    if dura < 2:
        return
    vem, veio, cartao, resultado = c.q(0.45), TELA, {}, _escritos(c)[1]
    a, b = _metades(c, par)
    em_cartao = _em_cartao(c, par)
    if em_cartao or (pecas.forma_da_tela(c) != "em pé" and min(pecas.janela_mostrada(par.depois, c, a)) < MOSTRA_POUCO):
        a, b = _dois_cartoes(c, par, bool(resultado))
        cartao = {"raio": RAIO, "sombra": SOMBRA}
        if em_cartao:
            veio = _cartao(c, par, any(_escritos(c)), _de_lado(c))[0]
        m.chao.append(Visual("fim-chao", inicio, dura, cor_lisa=_chao(c, par), motivo="as fotos aparecem inteiras em cima dele"))
    m.divide = not cartao
    if m.divide:
        m.sombras += _escurece_em_cima(c, "sombra-do-fim", inicio, dura)
    m.base.append(m.imagem("fim-antes", par.antes, par.arquivo_antes, inicio, dura, caixa=a, par=par, vem_de=veio, vem_em=vem, **cartao, motivo="as duas juntas, para comparar",
                           prova=pecas.prova(par.antes, 0, 0, par.antes.material.nome)))
    m.cima.append(m.imagem("fim-depois", par.depois, par.arquivo_depois, inicio, dura, caixa=b, par=par, vem_de=veio, vem_em=vem, **cartao, motivo="as duas juntas, para comparar",
                           prova=pecas.prova(par.depois, 0, 0, par.depois.material.nome)))
    entra = min(vem, dura // 3)
    canto = "centro" if a.y == b.y else "esquerda"
    if cartao:
        m.rotulos += [_do_cartao(c, "fim-rotulo-antes", rotulos[0], inicio + entra, dura - entra, a, False, "esquerda"),
                      _do_cartao(c, "fim-rotulo-depois", rotulos[1], inicio + entra, dura - entra, b, False, "esquerda")]
        if resultado:
            m.escritos.append(Texto(
                "resultado-no-fim", inicio + entra, dura - entra, texto=resultado, estilo="liso", tamanho=0.044, entrada="fusao", saida="fusao",
                caixa=Caixa(a.x, round(b.y + b.h + 0.02, 4), round(b.x + b.w - a.x, 4), 0.11), alinhar="esquerda",
                motivo="o que você informou sobre o resultado"))
    else:
        m.rotulos += [_rotulo(c, "fim-rotulo-antes", rotulos[0], inicio + entra, dura - entra, a, canto),
                      _rotulo(c, "fim-rotulo-depois", rotulos[1], inicio + entra, dura - entra, b, canto)]
    m.efeitos.append(("estalo", inicio + vem, -18.0, "as duas se encaixam"))
    m.quadro += dura


def _divisoria(c: Contexto, inicio: int, dura: int, de_pe: bool) -> Trilha:
    traco = 0.004
    caixa = Caixa(0.5 - traco / 2, 0, traco, 1) if de_pe else Caixa(0, 0.5 - traco / 2, 1, traco)
    return Trilha("divisoria", "visual", "enfeite", (Visual("divisoria", inicio, dura, cor_lisa=str(c["cor_de_destaque"]), caixa=caixa, motivo="separa as duas"),))


def montar(c: Contexto, plano: dict) -> Linha:
    pares = _pares(c)
    lingua = c.idioma.split("-")[0].lower()
    padrao = ROTULOS.get(lingua, ROTULOS["en"])
    rotulos = str(c["rotulo_antes"]).strip() or padrao[0], str(c["rotulo_depois"]).strip() or padrao[1]
    faixa = pecas.escolher_musica(c, 30.0, str(c["musica"]))
    entrada, batidas = _batidas(c, faixa)
    m = _Mesa(c, len(pares))
    for n, par in enumerate(pares):
        _um_par(m, n, par, rotulos, batidas)
    antes_do_fim = m.quadro
    _lado_a_lado(m, pares[-1], rotulos)
    total = m.quadro
    trilhas: list[Trilha | None] = [
        Trilha("chao", "visual", "enfeite", tuple(m.chao)) if m.chao else None,
        Trilha("antes", "visual", "principal", tuple(m.base)), Trilha("depois", "visual", "principal", tuple(m.cima))]
    if m.sombras:
        trilhas.append(Trilha("sombras", "visual", "enfeite", tuple(m.sombras)))
    if m.divide:
        espera = min(c.q(0.45), total - antes_do_fim - 1)
        trilhas.append(_divisoria(c, antes_do_fim + espera, total - antes_do_fim - espera, m.base[-1].caixa.h == 1))
    alto, baixo = _em_duas_trilhas(m.rotulos)
    trilhas += [Trilha("rotulos", "texto", "detalhe", alto), Trilha("rotulos-2", "texto", "detalhe", baixo)]
    escritos = {x.id: x for x in m.escritos}
    if (resultado := _escritos(c)[1]) and "resultado" not in escritos:
        ate = antes_do_fim if "resultado-no-fim" in escritos else total
        inicio = min(ate - 2, next(r.inicio for r in m.rotulos if r.id == "rotulo-depois-0"))
        m.escritos.append(Texto("resultado", inicio, ate - inicio, texto=resultado, estilo="faixa", caixa=pecas.lugar(c, "rodape"), entrada="subir",
                                saida="fusao", motivo="o que você informou sobre o resultado"))
    m.escritos.sort(key=lambda x: x.inicio)
    if "titulo" in escritos and not _em_cartao(c, pares[0]) and pecas.forma_da_tela(c) != "em pé":
        t = escritos["titulo"]
        trilhas.append(Trilha("sombra-do-titulo", "visual", "enfeite", (Visual(
            "sombra-do-titulo", t.inicio, t.duracao, cor_lisa="#00000000,#000000B0", caixa=Caixa(0, 0.55, 1, 0.45),
            saida=Transicao("fusao", min(c.q(0.3), t.duracao // 3)), motivo="deixa o título legível sobre imagem clara"),)))
    # Cada um na sua trilha: o título ainda está saindo quando o resultado entra.
    trilhas += [Trilha(nome, "texto", "titulo", feitos) for nome in ("titulo", "resultado")
                if (feitos := tuple(x for x in m.escritos if x.id.startswith(nome)))]
    if c["barra"]:
        trilhas.append(pecas.barra_de_andamento(c, total, str(c["cor_de_destaque"])))
    trilhas.append(pecas.trilha_da_musica(c, faixa, total, abaixa=0.0, volume=float(c["volume_da_musica"]) + MUSICA_SOZINHA, entrada=entrada))
    if c["efeitos"]:
        from esteira.estudio.montagens.cinema import _sons

        trilhas += _sons(c, m.efeitos, total)
    return c.linha(trilhas, total)


def _em_duas_trilhas(textos: list[Texto]) -> tuple[tuple[Texto, ...], tuple[Texto, ...]]:
    """No fim há dois rótulos ao mesmo tempo, e numa trilha só cabe um por vez."""
    trilhas: tuple[list[Texto], list[Texto]] = [], []
    for item in sorted(textos, key=lambda i: i.inicio):
        livre = next((t for t in trilhas if not t or t[-1].fim <= item.inicio), trilhas[1])
        livre.append(item)
    return tuple(trilhas[0]), tuple(trilhas[1])


__all__ = ["conferir", "montar", "perguntar", "sem_agente"]
