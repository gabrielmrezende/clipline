"""Onde cortar a fala em telas de legenda.

A quebra antiga enchia a tela até o limite e deixava a sobra sozinha ("sense of" / "humor"). Aqui a fala inteira é
dividida de uma vez: entre todas as divisões possíveis, fica a de menor custo. O custo soma o que incomoda quem lê:
tela que pisca ou que fica parada, palavra solta, telas de tamanhos muito diferentes, corte no meio de um nome, de um
número ou entre um artigo e o substantivo dele, e, o pior, o fim de uma ideia na mesma tela que o começo de outra
("muestran tu portafolio, hablan" / "de tu proyecto"). As listas de palavras de cada idioma estão em `idiomas.py`.

Lógica pura: serve a qualquer estilo de legenda, que só diz o que cabe numa tela (`Medida`).
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from esteira import idiomas

FIM_DE_FRASE = re.compile(r"[.?!…][\"”’')\]]*$")
FIM_DE_TRECHO = re.compile(r"[,;:][\"”’')\]]*$|[—–-]$")
RETICENCIAS = re.compile(r"(?:\.\.\.|…)[\"”’')\]]*$")
# "l" + "'eau", "10" + "%", "$" + "50": a transcrição separou, mas quem lê vê uma palavra só.
COLA_NA_ANTERIOR = re.compile(r"^(?:['’%°º)\]]|\.\w)")
COLA_NA_SEGUINTE = re.compile(r"(?:^|\W)[$€£#(\[]$|['’]$")
SEM_FIM_DE_FRASE = re.compile(r"^(?:[A-Z]\.)+$|^(?:sr|sra|dr|dra|prof|mr|mrs|ms|vs|etc|av|st|no|n)\.$", re.IGNORECASE)
PAUSA_QUE_QUEBRA = 0.35
PAUSA_DE_HESITACAO = 0.6
ESTICAR = 0.5  # quanto a tela pode esperar no silêncio pela próxima, sem piscar
TELA_MINIMA = 0.35  # menos que isto ninguém lê
TELA_CURTA = 0.5
TELA_BOA = 0.8
TELA_PARADA = 3.5  # só para medir
TELA_LONGA = 2.8  # daqui para cima a tela parece travada, mesmo com quem fala devagar
PAUSA_LONGA = 0.8  # de fala parada: o que vem depois é de outra tela
ABERTURA = 2  # palavras: "Fábio, quais são", "Então, essa é" abrem a mesma ideia que segue
ANTES_DA_FALA = 0.4  # com um "A..." solto antes de uma pausa longa, a tela só entra perto do resto da frase
TELA_COM_SOBRA = 0.42  # daqui para cima a tela pode ceder até EMPRESTIMO à vizinha que piscaria
EMPRESTIMO = 0.1
INTERJEICAO_CURTA = 0.35  # "yeah" de quem ouve, por cima da fala do outro
PALAVRAS_A_MAIS = 3  # só para a transcrição que espreme uma frase inteira num instante
CUSTO_POR_TELA = 0.4
PESO_DA_MISTURA = 2.2
IMPOSSIVEL = 1e9


@dataclass(frozen=True)
class Falada:
    """Uma palavra da legenda: como foi dita (caixa e pontuação da transcrição) e quando, na linha do corte."""

    texto: str
    inicio: float
    fim: float
    voz: str = ""  # quem fala, quando a diarização rodou
    destaque: bool = False  # dita com mais força que as outras (enfase.py)


@dataclass(frozen=True)
class Medida:
    """O que cabe numa tela. `largura` mede um texto na unidade de `limite` (caracteres ou pixels)."""

    largura: Callable[[str], float]
    limite: float  # de cada linha
    alvo: float  # largura total confortável da tela
    linhas: int = 2
    palavras: int = 7
    minimo_bom: float = TELA_BOA
    pausa_quebra: bool = False  # telas curtas: nunca uma pausa no meio, e a vírgula quase sempre no fim


def chave(texto: str) -> str:
    return re.sub(r"[^\w'’]", "", texto).casefold().replace("’", "'")


def fecha_frase(texto: str) -> bool:
    return bool(FIM_DE_FRASE.search(texto)) and not SEM_FIM_DE_FRASE.match(texto)


def fecha_trecho(texto: str) -> bool:
    return bool(FIM_DE_TRECHO.search(texto)) and not fecha_frase(texto)


def _maiuscula(texto: str) -> bool:
    letras = re.sub(r"^\W+", "", texto)
    return letras[:1].isupper() and not re.fullmatch(r"I(['’]\w+)?\W*", letras)


class Quebra:
    """As notas de cada ponto de corte de uma fala, calculadas uma vez."""

    def __init__(self, palavras: Sequence[Falada], idioma: str, nomes: Sequence[str] = ()):
        self.palavras = list(palavras)
        self.lista = idiomas.quebra(idioma)
        self.chaves = [chave(p.texto) for p in self.palavras]
        self.funcao = self._palavras_de_ligacao()
        self.numeros = frozenset(idiomas.NUMEROS.get(idioma, ())) - self.lista.presas  # por extenso
        self.limites = [self._limite(i) for i in range(len(self.palavras))]
        self.nos_nomes = self._pontos_dentro_de_nomes(nomes)
        self.notas = [self._nota(i) for i in range(len(self.palavras))]  # cortar depois da palavra i

    def _pontos_dentro_de_nomes(self, nomes: Sequence[str]) -> set[int]:
        dentro = set()
        for nome in nomes:
            alvo = [chave(p) for p in nome.split()]
            if len(alvo) < 2:
                continue
            for i in range(len(self.chaves) - len(alvo) + 1):
                if self.chaves[i:i + len(alvo)] == alvo:
                    dentro |= set(range(i, i + len(alvo) - 1))
        for i in range(len(self.palavras) - 1):
            if self._parece_nome(i):
                dentro.add(i)
        return dentro

    def _palavras_de_ligacao(self) -> frozenset[str]:
        """Artigo, preposição e conjunção, que pedem o que vem depois. Num idioma sem lista, as palavras de até três
        letras: em quase todos são elas que ligam as outras."""
        if self.lista.presas:
            return self.lista.presas | self.lista.conjuncoes
        return frozenset(c for c in self.chaves if 0 < len(c) <= 3 and c.isalpha())

    def _limite(self, i: int) -> int:
        """Onde uma ideia acaba: 2 no fim da frase, 1 na vírgula, 0 no meio. A vírgula ou as reticências depois de "que"
        ou de "ou" são hesitação ("porque indica que, no fim das contas"): a ideia continua na palavra seguinte."""
        if i + 1 >= len(self.palavras):
            return 2
        texto = self.palavras[i].texto
        ligacao = self.chaves[i] in self.funcao
        if RETICENCIAS.search(texto):
            return 0 if ligacao or not _maiuscula(self.palavras[i + 1].texto) else 2
        if fecha_frase(texto):
            return 2
        return 1 if fecha_trecho(texto) and not ligacao else 0

    def conta(self, i: int) -> bool:
        """A palavra i é um número que pede o que ele conta ("45 | minutes"). O ano ("em 2011") se basta."""
        texto = self.chaves[i]
        numero = re.fullmatch(r"\d+\w{0,2}", texto) and not re.fullmatch(r"(?:1[5-9]|20)\d\d", texto)
        return bool(numero) or texto in self.numeros

    def grudada(self, i: int) -> bool:
        """A palavra i e a seguinte são uma só, que a transcrição separou."""
        if i + 1 >= len(self.palavras):
            return False
        return bool(COLA_NA_ANTERIOR.search(self.palavras[i + 1].texto) or COLA_NA_SEGUINTE.search(self.palavras[i].texto))

    def _comeca_frase(self, i: int) -> bool:
        return i == 0 or self.limites[i - 1] == 2

    def _parece_nome(self, i: int) -> bool:
        """"Reid | Wiseman", "Ana | de Souza", "de | Souza": o corte depois da palavra i partiria um nome."""
        texto, seguinte = self.palavras[i].texto, self.palavras[i + 1].texto
        if re.search(r"\W$", texto):
            return False
        particula = self.lista.particulas
        if _maiuscula(texto) and _maiuscula(seguinte):
            return not (self._comeca_frase(i) and self.chaves[i] in self.lista.presas | self.lista.abrem)
        if _maiuscula(texto) and self.chaves[i + 1] in particula and i + 2 < len(self.palavras):
            return _maiuscula(self.palavras[i + 2].texto) and not self._comeca_frase(i)
        return (self.chaves[i] in particula and _maiuscula(seguinte) and i > 0
                and _maiuscula(self.palavras[i - 1].texto) and not re.search(r"\W$", self.palavras[i - 1].texto))

    def termina_mal(self, i: int) -> bool:
        """Uma linha não pode acabar na palavra i: artigo, preposição ou conjunção, ou metade de uma palavra."""
        return self.grudada(i) or (self.limites[i] == 0 and self.chaves[i] in self.funcao)

    def pausa(self, i: int) -> float:
        """O silêncio depois da palavra i."""
        if i + 1 >= len(self.palavras):
            return ESTICAR
        return max(0.0, self.palavras[i + 1].inicio - self.palavras[i].fim)

    def troca_de_voz(self, i: int) -> bool:
        """Outra pessoa fala a palavra seguinte. Depois de um artigo ou de um "que" é a medição fora do lugar: ninguém
        completa a frase do outro ali ("qual é a" / "importância")."""
        if i + 1 >= len(self.palavras) or (self.limites[i] == 0 and self.chaves[i] in self.funcao):
            return False
        a, b = self.palavras[i].voz, self.palavras[i + 1].voz
        return bool(a and b and a != b)

    def _nota(self, i: int) -> float:
        """Quanto custa cortar depois da palavra i. Negativo: é um bom lugar."""
        if i + 1 >= len(self.palavras) or self.troca_de_voz(i):
            return 0.0
        texto, atual, seguinte = self.palavras[i].texto, self.chaves[i], self.chaves[i + 1]
        pausa = min(self.pausa(i), 1.0)
        if self.grudada(i):
            return 12.0
        if self.limites[i] == 2:
            return -1.5
        if i in self.nos_nomes:
            return 7.0 - 2 * pausa
        if self.limites[i] == 1:
            return -0.8 - pausa
        nota = 0.6 - 2.5 * pausa
        if seguinte in self.lista.presas and re.search(r"\W$", self.palavras[i + 1].texto):
            nota += 3.0  # "what they're looking | for,": a preposição solta é da tela anterior
        if self.conta(i):
            nota += 4.0
        if (atual, seguinte) in self.lista.pares:
            nota += 3.0
        if atual in self.lista.presas:
            return nota + 6.0
        if atual in self.funcao:
            nota += 4.5
        elif atual in self.lista.penduradas:
            nota += 2.4
        elif RETICENCIAS.search(texto):
            nota -= 1.0
        if seguinte in self.lista.retomam:
            nota -= 1.2
        elif seguinte in self.lista.abrem:
            nota -= 0.7
        return nota

    def abre(self, i: int) -> bool:
        """A palavra i começa uma ideia: vem depois de vírgula, de ponto, de outra voz ou de uma pausa longa."""
        return i == 0 or self.limites[i - 1] > 0 or self.troca_de_voz(i - 1) or self.pausa(i - 1) > PAUSA_LONGA

    def fecha(self, i: int) -> bool:
        """A palavra i acaba uma ideia."""
        return self.limites[i] > 0 or self.abre(i + 1)

    def mistura(self, i: int, j: int) -> float:
        """Quanto a tela de i a j (sem o j) junta o fim de uma ideia com o começo de outra. 0: nada."""
        dentro = [k for k in range(i, j - 1) if self.limites[k]]
        if not dentro:
            return self._mistura_sem_virgula(i, j)
        antes, depois = dentro[0] + 1 - i, j - 1 - dentro[-1]
        inteira_antes, inteira_depois = self.abre(i), self.fecha(j - 1)
        frase = any(self.limites[k] == 2 for k in dentro)
        if inteira_antes and inteira_depois:
            return 1.0 if frase else 0.0
        if frase:
            return 3.0
        if inteira_antes:
            if antes > ABERTURA:
                return 2.0
            return 1.5 if depois == 1 else 0.3
        if inteira_depois:
            return 0.3 if depois <= ABERTURA else 1.5
        return 3.0

    def _mistura_sem_virgula(self, i: int, j: int) -> float:
        """"rudezas y ella | al contrario", "informação e disse | que": a palavra que sobrou de uma ideia, ou a primeira
        da outra, sozinha do lado errado do "e"."""
        for k in range(i + 1, j - 1):
            if self.chaves[k] in self.lista.retomam:
                if k + 2 == j and not self.fecha(j - 1):
                    return 0.7
                if k == i + 1 and k + 2 < j and not self.abre(i):
                    return 0.7
        return 0.0


def _uma_linha(textos: Sequence[str], medida: Medida) -> bool:
    return medida.largura(" ".join(textos)) <= medida.limite


def linhas_da_tela(q: Quebra, i: int, j: int, medida: Medida) -> tuple[float, list[tuple[int, int]]] | None:
    """As linhas da tela com as palavras de i a j (sem o j): (custo, [(de, até)]). None: não cabe."""
    textos = [p.texto for p in q.palavras[i:j]]
    if _uma_linha(textos, medida):
        return 0.0, [(i, j)]
    if medida.linhas < 2:
        return None
    melhor = None
    for meio in range(i + 1, j):
        a, b = medida.largura(" ".join(textos[:meio - i])), medida.largura(" ".join(textos[meio - i:]))
        if a > medida.limite or b > medida.limite:
            continue
        custo = 1.5 * abs(a - b) / medida.limite + 0.3 * max(0.0, q.notas[meio - 1] + 1.0)
        custo += 1.5 * q.termina_mal(meio - 1)
        if min(a, b) < 0.4 * medida.limite and j - i > 2:
            custo += 0.6  # uma linha com uma palavrinha embaixo de outra cheia
        if j - i > 3 and j - meio == 1:
            custo += 0.4  # "que são do interesse" / "dele"
        if melhor is None or custo < melhor[0]:
            melhor = custo, [(i, meio), (meio, j)]
    return melhor


def _custo_da_tela(q: Quebra, i: int, j: int, medida: Medida) -> float:
    palavras = q.palavras[i:j]
    n = j - i
    if n > medida.palavras + PALAVRAS_A_MAIS:
        return IMPOSSIVEL
    disposicao = linhas_da_tela(q, i, j, medida)
    if disposicao is None and n > 1:
        return IMPOSSIVEL
    dura = palavras[-1].fim - _entrada(q, i, j) + min(q.pausa(j - 1), ESTICAR)
    custo = CUSTO_POR_TELA + (disposicao[0] if disposicao else 0.0)
    custo += (1.5 if dura < TELA_MINIMA else 4.0) * max(0, n - medida.palavras)
    custo += PESO_DA_MISTURA * q.mistura(i, j)
    if dura > TELA_LONGA and n > 1:
        custo += 1.6 * (dura - TELA_LONGA)
    for k in range(i, j - 1):  # o que fica junto na tela e não devia
        if q.troca_de_voz(k):
            return IMPOSSIVEL
        if q.limites[k] == 2:
            curta = min(k + 1 - i, j - k - 1) <= 2
            custo += 1.2 if curta and not medida.pausa_quebra else 3.2
        elif q.pausa(k) > PAUSA_LONGA and not q.termina_mal(k):
            custo += 6.0
        elif q.pausa(k) > PAUSA_QUE_QUEBRA:
            if medida.pausa_quebra:
                return IMPOSSIVEL
            # Depois de "a", "de" ou "que" a pausa é hesitação: "A... minha ideia" segue na mesma tela.
            pausa = min(q.pausa(k), PAUSA_DE_HESITACAO) if q.termina_mal(k) else q.pausa(k)
            custo += 1.0 + 3.0 * (pausa - PAUSA_QUE_QUEBRA)
        elif medida.pausa_quebra and q.limites[k]:
            custo += 2.5
    if dura < medida.minimo_bom:
        custo += 3.5 * ((medida.minimo_bom - dura) / medida.minimo_bom) ** 2
    if dura < TELA_MINIMA:
        custo += 4.0
    largura = medida.largura(" ".join(p.texto for p in palavras))
    custo += 1.6 * ((largura - medida.alvo) / medida.alvo) ** 2
    if n == 1 and not _sozinha_de_proposito(q, i) and largura < 0.55 * medida.limite:
        custo += 2.5
    return custo


def _sozinha_de_proposito(q: Quebra, i: int) -> bool:
    """"Absolutely.": a palavra é uma frase inteira, dita com tempo de ler."""
    p = q.palavras[i]
    sozinha = q.abre(i) and (q.limites[i] == 2 or q.troca_de_voz(i))
    return sozinha and p.fim - p.inicio + min(q.pausa(i), ESTICAR) >= TELA_MINIMA


def dividir(q: Quebra, medida: Medida) -> list[tuple[int, int]]:
    """A divisão de menor custo: [(de, até)] em índices das palavras."""
    total = len(q.palavras)
    melhor = [0.0] + [IMPOSSIVEL] * total
    anterior = [0] * (total + 1)
    for j in range(1, total + 1):
        for i in range(max(0, j - medida.palavras - PALAVRAS_A_MAIS), j):
            custo = melhor[i] + _custo_da_tela(q, i, j, medida) + q.notas[j - 1]
            if custo < melhor[j]:
                melhor[j], anterior[j] = custo, i
    telas, j = [], total
    while j > 0:
        telas.append((anterior[j], j))
        j = anterior[j]
    return telas[::-1]


def tempos(q: Quebra, telas: list[tuple[int, int]]) -> list[tuple[float, float]]:
    """Quando cada tela aparece e some: espera a próxima num silêncio curto e nunca fica por cima dela."""
    saida = []
    for n, (i, j) in enumerate(telas):
        inicio, fim = _entrada(q, i, j), max(p.fim for p in q.palavras[i:j])
        if n + 1 < len(telas):
            seguinte = _entrada(q, *telas[n + 1])
            fim = seguinte if seguinte - fim <= ESTICAR else fim + ESTICAR / 2
        saida.append((inicio, max(fim, inicio)))
    return _emprestar(saida)


def _entrada(q: Quebra, i: int, j: int) -> float:
    """Quando a tela entra: com a primeira palavra. Com um "A..." e uma pausa longa antes do resto, ela espera o resto:
    três segundos com a mesma tela, em silêncio, parecem defeito."""
    for k in range(i, min(i + ABERTURA, j - 1)):
        if not q.termina_mal(k):
            break
        if q.pausa(k) > PAUSA_LONGA:
            return q.palavras[k + 1].inicio - ANTES_DA_FALA
    return q.palavras[i].inicio


def _emprestar(tempos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """A tela que piscaria toma um instante das vizinhas coladas que têm de sobra: três quadros fora do som não se
    percebem, uma tela que não deu para ler, sim."""
    saida = list(tempos)
    for n, (inicio, fim) in enumerate(saida):
        falta = TELA_MINIMA - (fim - inicio)
        if falta <= 0:
            continue
        if n and inicio - saida[n - 1][1] < 0.001:
            antes, _ = saida[n - 1]
            passo = max(0.0, min(falta, EMPRESTIMO, inicio - antes - TELA_COM_SOBRA))
            saida[n - 1], inicio, falta = (antes, inicio - passo), inicio - passo, falta - passo
        if falta > 0 and n + 1 < len(saida) and saida[n + 1][0] - fim < 0.001:
            depois = saida[n + 1][1]
            passo = max(0.0, min(falta, EMPRESTIMO, depois - fim - TELA_COM_SOBRA))
            saida[n + 1], fim = (fim + passo, depois), fim + passo
        saida[n] = inicio, fim
    return saida


def em_ordem(palavras: Sequence[Falada]) -> list[Falada]:
    """Tempos que só andam para a frente: a palavra que começaria antes da anterior começa junto com ela."""
    saida: list[Falada] = []
    piso = 0.0
    for p in palavras:
        inicio = max(p.inicio, piso)
        saida.append(replace(p, inicio=inicio, fim=max(p.fim, inicio)))
        piso = inicio
    return saida


def vozes_por_trecho(palavras: Sequence[Falada]) -> list[Falada]:
    """Quem fala, sem o tremor da diarização: dentro de um trecho pontuado, uma ou duas palavras "de outra pessoa"
    são quase sempre a fronteira medida fora do lugar."""
    if not any(p.voz for p in palavras):
        return list(palavras)
    saida: list[Falada] = []
    de = 0
    for i, p in enumerate(palavras):
        if not (fecha_frase(p.texto) or fecha_trecho(p.texto) or i + 1 == len(palavras)):
            continue
        saida += _voz_do_trecho(list(palavras[de:i + 1]))
        de = i + 1
    return saida


def _voz_do_trecho(trecho: list[Falada]) -> list[Falada]:
    vozes = [p.voz for p in trecho]
    corridas: list[list[int]] = []  # [de, até] de cada voz seguida
    for k, voz in enumerate(vozes):
        if corridas and vozes[corridas[-1][0]] == voz:
            corridas[-1][1] = k + 1
        else:
            corridas.append([k, k + 1])
    if len(corridas) == 1:
        return trecho
    if all(b - a >= 3 for a, b in corridas):
        return trecho  # a troca é de verdade, no meio da frase
    peso: dict[str, float] = {}
    for p in trecho:
        peso[p.voz] = peso.get(p.voz, 0.0) + max(p.fim - p.inicio, 0.01)
    dona = max(peso, key=peso.get)
    return [replace(p, voz=dona) for p in trecho]


def sem_interjeicoes(palavras: Sequence[Falada], idioma: str) -> list[Falada]:
    """Tira o "yeah" ou o "uhum" que alguém solta por cima da fala do outro: sozinho na tela, ele só pisca.

    Só sai a interjeição da lista do idioma, que é uma frase inteira, dura menos que o tempo de ler e está colada na
    fala dos dois lados. Depois de uma pergunta ela é resposta, e fica."""
    interjeicoes = idiomas.quebra(idioma).interjeicoes
    saida: list[Falada] = []
    for i, p in enumerate(palavras):
        antes, depois = palavras[i - 1] if i else None, palavras[i + 1] if i + 1 < len(palavras) else None
        inteira = fecha_frase(p.texto) and (antes is None or fecha_frase(antes.texto))
        colada = depois is not None and depois.inicio - p.inicio < INTERJEICAO_CURTA
        resposta = antes is not None and antes.texto.rstrip("\"”’')").endswith("?") and p.fim - p.inicio >= 0.2
        if inteira and colada and not resposta and chave(p.texto) in interjeicoes:
            continue
        saida.append(p)
    return saida


def limpar(palavras: Sequence[Falada], idioma: str) -> list[Falada]:
    """O que se faz com a fala antes de dividir: tempos em ordem, vozes sem tremor e sem interjeição que só pisca."""
    return sem_interjeicoes(vozes_por_trecho(em_ordem(palavras)), idioma)


# --- medir -------------------------------------------------------------------------------------------------------


@dataclass
class Leitura:
    """O que se mede das telas prontas, para comparar um jeito de quebrar com outro."""

    telas: int = 0
    curtas: int = 0  # menos de meio segundo
    piscam: int = 0  # menos de TELA_MINIMA: ninguém lê
    uma_palavra: int = 0
    palavra_solta: int = 0  # uma palavra só, que não é uma frase inteira
    corte_ruim: int = 0  # muda de tela dentro de um nome ou de um número, ou depois de artigo, preposição ou conjunção
    linha_ruim: int = 0  # linhas (não telas) que terminam em artigo, preposição ou conjunção
    mistura: int = 0  # o fim de uma ideia e o começo de outra na mesma tela
    paradas: int = 0  # a mesma tela por mais de TELA_PARADA

    def parcela(self, campo: str) -> float:
        return getattr(self, campo) / self.telas if self.telas else 0.0


def medir(
    telas: Sequence[Sequence[Falada]], tempos: Sequence[tuple[float, float]], idioma: str, nomes: Sequence[str] = (),
    linhas: Sequence[Sequence[int]] = (),
) -> Leitura:
    """`telas`: as palavras de cada tela, com a pontuação da fala; `tempos`: quando cada uma aparece e some;
    `linhas`: quantas palavras há em cada linha de cada tela (sem isto, uma linha por tela)."""
    todas = [p for tela in telas for p in tela]
    q = Quebra(todas, idioma, nomes)
    leitura, k = Leitura(len(telas)), 0
    for n, (tela, (inicio, fim)) in enumerate(zip(telas, tempos)):
        if len(tela) == 1:
            leitura.uma_palavra += 1
            leitura.palavra_solta += not (q._comeca_frase(k) and fecha_frase(tela[0].texto))
        leitura.curtas += fim - inicio < TELA_CURTA - 0.005
        leitura.piscam += fim - inicio < TELA_MINIMA - 0.005
        leitura.paradas += fim - inicio > TELA_PARADA
        leitura.mistura += q.mistura(k, k + len(tela)) > 1.0
        ultima = k - 1
        for quantas in linhas[n] if linhas else [len(tela)]:
            ultima += quantas
            leitura.linha_ruim += ultima + 1 < len(todas) and q.termina_mal(ultima)
        k += len(tela)
        leitura.corte_ruim += k < len(todas) and _corte_ruim(q, k - 1)
    return leitura


def _corte_ruim(q: Quebra, i: int) -> bool:
    if q.limites[i] or q.troca_de_voz(i):
        return False
    return i in q.nos_nomes or q.termina_mal(i) or q.conta(i)
