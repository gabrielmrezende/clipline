"""O que a pessoa muda na timeline. Cada mudança é uma operação guardada: dá para desfazer, refazer e voltar à proposta
original, e tudo é aplicado de novo quando a proposta é refeita. A mudança da pessoa vence sempre.

A timeline em uso é a proposta com as mudanças por cima; nenhuma das duas partes se perde."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from esteira.caminhos import gravar_atomico
from esteira.estudio.linha import (
    MARCAS_DA_TRILHA, TIPOS, ErroLinha, Item, Linha, Som, Texto, Trilha, Visual, como_dict, montar_item)
from esteira.estudio.movimento import caixa_no_quadro

ARQUIVO = "mudancas.json"
MINIMO_DE_QUADROS = 3
FAZEM = ("mudar", "por", "tirar", "dividir", "tirar_trecho", "video", "trilha")
DO_VIDEO = ("fundo", "lufs", "fonte")  # o que vale para o vídeo inteiro e pode mudar por operação


class ErroMudanca(ValueError):
    """Mudança que não cabe na timeline. A mensagem diz o porquê, para a pessoa."""


@dataclass(frozen=True)
class Mudanca:
    faz: str
    id: str = ""  # o item
    trilha: str = ""  # para onde vai o item novo
    campos: dict = field(default_factory=dict)
    quadro: int = 0  # dividir: onde, contado do começo do item
    de: int = 0  # tirar_trecho: na timeline
    ate: int = 0
    fontes: tuple[tuple[str, int, int], ...] = ()  # tirar_trecho: (arquivo, de_us, ate_us) que saíram
    era: dict = field(default_factory=dict)  # como o item estava: é por aqui que ele é achado numa proposta nova
    quando: str = ""


# --- encurtar um item sem perder o que ele marca --------------------------------------------------------------------


def aparar(item: Item, de: int, ate: int, fps: int) -> Item | None:
    """O item só entre os quadros `de` e `ate` da timeline: o arquivo, o foco e as palavras andam junto."""
    de, ate = max(de, item.inicio), min(ate, item.fim)
    if ate <= de:
        return None
    corte = de - item.inicio
    novo = {"inicio": de, "duracao": ate - de}
    if isinstance(item, (Visual, Som)):
        novo["entrada_us"] = item.entrada_us + round(corte / fps * item.velocidade * 1_000_000)
    if isinstance(item, Visual):
        # O foco e o movimento seguem de onde estavam: o último ponto antes do corte fica, com o quadro negativo.
        pontos = [(q - corte, x, y) for q, x, y in item.foco]
        passados = [p for p in pontos if p[0] <= 0]
        novo["foco"] = tuple(passados[-1:] + [p for p in pontos if p[0] > 0])
        novo["movimento"] = replace(
            item.movimento, fase=item.movimento.fase + corte, inteiro=item.movimento.inteiro or item.duracao)
        novo["cresce_na_batida"] = tuple(q - corte for q in item.cresce_na_batida if q >= corte)
        if item.mascara and corte:
            novo["mascara"] = replace(item.mascara, inicio=max(0, item.mascara.inicio - corte))
        if corte >= item.entrada.duracao:
            novo["entrada"] = replace(item.entrada, tipo="corte", duracao=0) if corte else item.entrada
        elif corte:
            novo["entrada"] = replace(item.entrada, duracao=item.entrada.duracao - corte)
        if ate < item.fim:
            novo["saida"] = replace(item.saida, tipo="corte", duracao=0)
        if item.vem_de and corte:
            novo["vem_de"] = caixa_no_quadro(item, corte) if corte < item.vem_em else None
            novo["vem_em"] = max(0, item.vem_em - corte)
    if isinstance(item, Texto) and item.movimento.tipo != "parado":
        novo["movimento"] = replace(
            item.movimento, fase=item.movimento.fase + corte, inteiro=item.movimento.inteiro or item.duracao)
    if isinstance(item, Texto) and item.palavras:
        ficam = [p for p in item.palavras if corte <= p.quadro < corte + ate - de]
        if not ficam:
            return None
        novo["palavras"] = tuple(replace(p, quadro=p.quadro - corte, ate=min(p.ate - corte, ate - de)) for p in ficam)
        novo["texto"] = " ".join(p.texto for p in ficam)
    if isinstance(item, Som):
        novo["sobe"] = item.sobe if not corte else 0
        novo["desce"] = item.desce if ate == item.fim else 0
    return replace(item, **novo)


def _sem_o_trecho(trilha: Trilha, de: int, ate: int, fps: int) -> Trilha:
    tamanho = ate - de
    if trilha.papel == "musica":  # a música não pula: só acaba antes
        return trilha
    itens = []
    for item in trilha.itens:
        if item.fim <= de:
            itens.append(item)
        elif item.inicio >= ate:
            itens.append(replace(item, inicio=item.inicio - tamanho))
        else:
            antes = aparar(item, item.inicio, de, fps) if item.inicio < de else None
            depois = aparar(item, ate, item.fim, fps) if item.fim > ate else None
            if antes:
                itens.append(antes)
            if depois:
                nome = item.id if not antes else f"{item.id}~{ate}"
                itens.append(replace(depois, id=nome, inicio=de))
    return replace(trilha, itens=tuple(itens))


def tirar_trecho(linha: Linha, de: int, ate: int) -> Linha:
    """Tira o pedaço de todas as trilhas e fecha o espaço."""
    de, ate = max(0, de), min(linha.duracao, ate)
    if ate <= de:
        return linha
    if linha.duracao - (ate - de) < MINIMO_DE_QUADROS:
        raise ErroMudanca("isso tiraria o vídeo inteiro")
    duracao = linha.duracao - (ate - de)
    trilhas = []
    for trilha in linha.trilhas:
        nova = _sem_o_trecho(trilha, de, ate, linha.fps)
        if trilha.papel == "musica":
            itens = [replace(i, duracao=min(i.fim, duracao) - i.inicio) for i in nova.itens if i.inicio < duracao]
            nova = replace(nova, itens=tuple(itens))
        trilhas.append(nova)
    return replace(linha, duracao=duracao, trilhas=tuple(trilhas))


def fontes_do_trecho(linha: Linha, de: int, ate: int) -> tuple[tuple[str, int, int], ...]:
    """Que pedaços dos arquivos aparecem na trilha principal entre `de` e `ate`: é por eles que o corte é reconhecido
    numa proposta nova, em que os tempos mudaram."""
    achados = []
    for trilha, item in linha.itens("visual"):
        if trilha.papel == "principal" and item.arquivo:
            parte = aparar(item, de, ate, linha.fps)
            if parte:
                fim = parte.entrada_us + round(parte.duracao / linha.fps * item.velocidade * 1_000_000)
                achados.append((item.arquivo, parte.entrada_us, fim))
    return tuple(achados)


def _onde_estao(linha: Linha, fontes: tuple[tuple[str, int, int], ...]) -> list[tuple[int, int]]:
    trechos = []
    for trilha, item in linha.itens("visual"):
        if trilha.papel != "principal" or not item.arquivo:
            continue
        por_quadro = item.velocidade * 1_000_000 / linha.fps
        for arquivo, de_us, ate_us in fontes:
            if arquivo == item.arquivo:
                de = item.inicio + round((de_us - item.entrada_us) / por_quadro)
                ate = item.inicio + round((ate_us - item.entrada_us) / por_quadro)
                de, ate = max(de, item.inicio), min(ate, item.fim)
                if ate > de:
                    trechos.append((de, ate))
    return sorted(set(trechos))


def _retrato(item: Item) -> dict:
    """O que identifica o item para a pessoa: as palavras do texto, ou o ponto da gravação."""
    if isinstance(item, Texto):
        return {"texto": item.texto, "inicio": item.inicio}
    return {"arquivo": item.arquivo, "entrada_us": item.entrada_us, "inicio": item.inicio}


def _reencontrar(linha: Linha, mudanca: Mudanca) -> Mudanca:
    """Numa proposta refeita, o número do item pode ser de outro trecho. Vale o retrato: o mesmo texto, ou a mesma
    gravação perto do mesmo ponto."""
    if not mudanca.era or mudanca.faz not in ("mudar", "tirar", "dividir"):
        return mudanca
    era, achado = mudanca.era, linha.achar(mudanca.id)
    candidatos = []
    for _, item in linha.itens("texto" if "texto" in era else ""):
        if "texto" in era:
            igual = item.texto == era["texto"]
        else:
            igual = not isinstance(item, Texto) and item.arquivo == era["arquivo"] and abs(item.entrada_us - era["entrada_us"]) < 400_000
        if igual:
            candidatos.append(item)
    if achado and achado[1] in candidatos:
        return mudanca
    if candidatos:
        return replace(mudanca, id=min(candidatos, key=lambda i: abs(i.inicio - era["inicio"])).id)
    if achado and not isinstance(achado[1], Texto) and "texto" not in era and not era["arquivo"]:
        return mudanca  # uma cor lisa ou um enfeite: o nome basta
    raise ErroMudanca(f"o item mudado antes ({era.get('texto') or era.get('arquivo') or mudanca.id}) não está mais na proposta")


# --- aplicar uma mudança --------------------------------------------------------------------------------------------


def _trocar(linha: Linha, identificador: str, novos: list[Item]) -> Linha:
    trilhas = []
    for trilha in linha.trilhas:
        itens: list[Item] = []
        for item in trilha.itens:
            itens += novos if item.id == identificador else [item]
        trilhas.append(replace(trilha, itens=tuple(sorted(itens, key=lambda i: (i.inicio, i.fim)))))
    return replace(linha, trilhas=tuple(trilhas))


def _juntar_campos(dados: dict, campos: Mapping) -> dict:
    """`campos` por cima de `dados`; "movimento.forca" muda só uma parte."""
    dados = json.loads(json.dumps(dados))
    for nome, valor in campos.items():
        partes, alvo = nome.split("."), dados
        for parte in partes[:-1]:
            if not isinstance(alvo.get(parte), dict):
                alvo[parte] = {}
            alvo = alvo[parte]
        alvo[partes[-1]] = valor
    return dados


def _mudar(linha: Linha, mudanca: Mudanca) -> Linha:
    achado = linha.achar(mudanca.id)
    if achado is None:
        raise ErroMudanca(f"o item {mudanca.id} não existe mais")
    trilha, item = achado
    campos = dict(mudanca.campos)
    if isinstance(item, Texto) and "texto" in campos and "palavras" not in campos:
        campos["palavras"] = _palavras_do_texto_novo(item, str(campos["texto"]))
    try:
        novo = montar_item(trilha.tipo, {**_juntar_campos(como_dict(item), campos), "id": item.id, "quem": "pessoa"}, item.id)
    except ErroLinha as erro:
        raise ErroMudanca(str(erro)) from None
    if novo.duracao < MINIMO_DE_QUADROS:
        raise ErroMudanca("ficou curto demais para aparecer")
    if isinstance(novo, Visual) and novo.entrada.duracao + novo.saida.duracao > novo.duracao:
        novo = replace(novo, entrada=replace(novo.entrada, duracao=min(novo.entrada.duracao, novo.duracao // 2)),
                       saida=replace(novo.saida, duracao=min(novo.saida.duracao, novo.duracao // 2)))
    if novo.fim > linha.duracao:
        novo = replace(novo, duracao=max(MINIMO_DE_QUADROS, linha.duracao - novo.inicio))
    return _trocar(linha, item.id, [novo])


def _palavras_do_texto_novo(item: Texto, texto: str) -> list[dict]:
    """Quem corrige uma palavra não perde o tempo das outras: as iguais ficam, e as novas dividem o espaço entre elas."""
    import difflib

    novas = texto.split()
    if not item.palavras or not novas:
        return []
    antigas = [p.texto for p in item.palavras]
    if len(antigas) == len(novas):
        return [como_dict(replace(p, texto=t)) for p, t in zip(item.palavras, novas)]
    saida: list[dict | None] = [None] * len(novas)
    chave = [t.casefold().strip(".,;:!?…") for t in antigas]
    blocos = difflib.SequenceMatcher(None, chave, [t.casefold().strip(".,;:!?…") for t in novas], autojunk=False)
    for a, b, tamanho in blocos.get_matching_blocks():
        for n in range(tamanho):
            saida[b + n] = como_dict(replace(item.palavras[a + n], texto=novas[b + n]))
    i = 0
    while i < len(novas):
        if saida[i] is not None:
            i += 1
            continue
        j = i
        while j < len(novas) and saida[j] is None:
            j += 1
        # As palavras novas entram no silêncio entre as vizinhas. Sem silêncio, dividem o tempo da vizinha.
        de = saida[i - 1]["ate"] if i else item.palavras[0].quadro
        ate = saida[j]["quadro"] if j < len(novas) else item.palavras[-1].ate
        grupo = range(i, j)
        if ate - de < 2 * (j - i):
            if i:
                grupo, de = range(i - 1, j), saida[i - 1]["quadro"]
            else:
                grupo, ate = range(i, min(j + 1, len(novas))), saida[j]["ate"] if j < len(novas) else ate
        pesos = [len(novas[k]) + 1 for k in grupo]
        for n, k in enumerate(grupo):
            comeco, fim = (round(de + (ate - de) * sum(pesos[:m]) / sum(pesos)) for m in (n, n + 1))
            saida[k] = {**(saida[k] or {}), "texto": novas[k], "quadro": comeco, "ate": fim}
        i = j
    return saida


def _dona(linha: Linha, mudanca: Mudanca) -> Trilha | None:
    if mudanca.faz == "por":
        return next((t for t in linha.trilhas if t.id == mudanca.trilha), None)
    achado = linha.achar(mudanca.id) if mudanca.faz in ("mudar", "tirar", "dividir") else None
    return achado[0] if achado else None


def _na_trilha(linha: Linha, mudanca: Mudanca) -> Linha:
    """Calar, esconder ou trancar uma trilha inteira."""
    trilha = next((t for t in linha.trilhas if t.id == mudanca.trilha), None)
    if trilha is None:
        raise ErroMudanca(f"a trilha {mudanca.trilha} não existe mais")
    if not mudanca.campos or set(mudanca.campos) - set(MARCAS_DA_TRILHA) or not all(isinstance(v, bool) for v in mudanca.campos.values()):
        raise ErroMudanca(f"numa trilha dá para mudar, com true ou false: {', '.join(MARCAS_DA_TRILHA)}")
    if mudanca.campos.get("calada") and trilha.tipo == "texto":
        raise ErroMudanca("uma trilha de texto não tem som para calar")
    if mudanca.campos.get("escondida") and trilha.tipo == "som":
        raise ErroMudanca("uma trilha de som não aparece: use calada")
    return linha.com_trilha(replace(trilha, **mudanca.campos))


def aplicar(linha: Linha, mudanca: Mudanca) -> Linha:
    """A linha com a mudança. Levanta ErroMudanca se ela não couber."""
    if mudanca.faz == "trilha":
        return _na_trilha(linha, mudanca)
    if (dona := _dona(linha, mudanca)) and dona.trancada:
        raise ErroMudanca(f"a trilha {dona.nome or dona.id} está trancada: destranque antes de mudar")
    if mudanca.faz == "mudar":
        return _mudar(linha, mudanca)
    if mudanca.faz == "tirar":
        if linha.achar(mudanca.id) is None:
            return linha
        return _trocar(linha, mudanca.id, [])
    if mudanca.faz == "por":
        trilha = next((t for t in linha.trilhas if t.id == mudanca.trilha), None)
        if trilha is None:
            raise ErroMudanca(f"a trilha {mudanca.trilha} não existe")
        if linha.achar(mudanca.id):
            raise ErroMudanca(f"já existe um item {mudanca.id}")
        try:
            item = montar_item(trilha.tipo, {**mudanca.campos, "id": mudanca.id, "quem": "pessoa"}, mudanca.id)
        except ErroLinha as erro:
            raise ErroMudanca(str(erro)) from None
        if item.inicio >= linha.duracao:
            raise ErroMudanca("começa depois do fim do vídeo")
        item = replace(item, duracao=min(item.fim, linha.duracao) - item.inicio)
        return linha.com_trilha(replace(trilha, itens=tuple(sorted((*trilha.itens, item), key=lambda i: (i.inicio, i.fim)))))
    if mudanca.faz == "dividir":
        achado = linha.achar(mudanca.id)
        if achado is None:
            raise ErroMudanca(f"o item {mudanca.id} não existe mais")
        item = achado[1]
        meio = item.inicio + mudanca.quadro
        if mudanca.quadro < MINIMO_DE_QUADROS or item.fim - meio < MINIMO_DE_QUADROS:
            raise ErroMudanca("não dá para dividir tão perto da ponta")
        partes = [aparar(item, item.inicio, meio, linha.fps), aparar(item, meio, item.fim, linha.fps)]
        novos = [replace(p, id=nome, quem="pessoa") for p, nome in zip(partes, (item.id, f"{item.id}~{mudanca.quadro}")) if p]
        return _trocar(linha, item.id, novos)
    if mudanca.faz == "tirar_trecho":
        trechos = _onde_estao(linha, mudanca.fontes) if mudanca.fontes else [(mudanca.de, mudanca.ate)]
        for de, ate in reversed(trechos):  # do fim para o começo: os tempos de antes não mudam
            linha = tirar_trecho(linha, de, ate)
        return linha
    if mudanca.faz == "video":
        estranhos = sorted(set(mudanca.campos) - set(DO_VIDEO))
        if estranhos:
            raise ErroMudanca(f"{estranhos[0]} não pode ser mudado aqui; dá para mudar: {', '.join(DO_VIDEO)}")
        return replace(linha, **mudanca.campos)
    raise ErroMudanca(f"operação desconhecida: {mudanca.faz}; aceitas: {', '.join(FAZEM)}")


# --- a lista de mudanças ----------------------------------------------------------------------------------------------


@dataclass
class Historico:
    feitas: list[Mudanca] = field(default_factory=list)
    desfeitas: list[Mudanca] = field(default_factory=list)

    def sobre(self, proposta: Linha) -> tuple[Linha, list[str]]:
        """A proposta com todas as mudanças da pessoa. A que não couber mais é contada, e não some da lista."""
        linha, perdidas = proposta, []
        for mudanca in self.feitas:
            try:
                linha = aplicar(linha, _reencontrar(linha, mudanca))
            except ErroMudanca as erro:
                perdidas.append(str(erro))
        return linha, perdidas

    def fazer(self, linha: Linha, mudanca: Mudanca) -> Linha:
        """Aplica em cima de `linha` (a atual) e guarda. Uma mudança nova encerra o que estava desfeito."""
        if mudanca.faz == "tirar_trecho" and not mudanca.fontes:
            mudanca = replace(mudanca, fontes=fontes_do_trecho(linha, mudanca.de, mudanca.ate))
        if mudanca.faz in ("mudar", "tirar", "dividir"):
            if (achado := linha.achar(mudanca.id)) is None:
                raise ErroMudanca(f"o item {mudanca.id} não está mais na linha do tempo")
            mudanca = replace(mudanca, era=_retrato(achado[1]))
        nova = aplicar(linha, mudanca)
        carimbo = datetime.now().astimezone().isoformat(timespec="seconds")
        self.feitas.append(replace(mudanca, quando=mudanca.quando or carimbo))
        self.desfeitas.clear()
        return nova

    def desfazer(self) -> bool:
        if not self.feitas:
            return False
        self.desfeitas.append(self.feitas.pop())
        return True

    def refazer(self) -> bool:
        if not self.desfeitas:
            return False
        self.feitas.append(self.desfeitas.pop())
        return True


def ler(arquivo: Path) -> Historico:
    try:
        dados = json.loads(Path(arquivo).read_text("utf-8"))
        return Historico(*([_de_dict(m) for m in dados[nome]] for nome in ("feitas", "desfeitas")))
    except FileNotFoundError:
        return Historico()
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise ErroMudanca(f"{Path(arquivo).name} está ilegível: {erro}") from None


def _de_dict(dados: Mapping) -> Mudanca:
    dados = dict(dados)
    if dados.get("faz") not in FAZEM:
        raise ErroMudanca(f"operação desconhecida: {dados.get('faz')}; aceitas: {', '.join(FAZEM)}")
    dados["fontes"] = tuple((str(a), int(b), int(c)) for a, b, c in dados.get("fontes", ()))
    return Mudanca(**dados)


def de_pedido(dados: Mapping) -> Mudanca:
    """A mudança que veio do painel ou do agente."""
    if not isinstance(dados, Mapping):
        raise ErroMudanca("a mudança precisa ser um objeto")
    estranhos = sorted(set(dados) - {"faz", "id", "trilha", "campos", "quadro", "de", "ate"})
    if estranhos:
        raise ErroMudanca(f"campo desconhecido: {estranhos[0]}")
    for nome in ("quadro", "de", "ate"):
        if nome in dados and (isinstance(dados[nome], bool) or not isinstance(dados[nome], int) or dados[nome] < 0):
            raise ErroMudanca(f"{nome} precisa ser um número de quadros")
    if not isinstance(dados.get("campos", {}), Mapping):
        raise ErroMudanca("campos precisa ser um objeto")
    return _de_dict(dados)


def gravar(historico: Historico, arquivo: Path) -> None:
    dados = {"versao": 1, "feitas": [_limpo(m) for m in historico.feitas], "desfeitas": [_limpo(m) for m in historico.desfeitas]}
    gravar_atomico(Path(arquivo), json.dumps(dados, ensure_ascii=False, indent=1) + "\n", newline="\n")


def _limpo(mudanca: Mudanca) -> dict:
    return {"faz": mudanca.faz} | {
        k: list(map(list, v)) if k == "fontes" else v for k, v in vars(mudanca).items() if k != "faz" and v not in ("", 0, {}, ())}


__all__ = ["TIPOS", "ErroMudanca", "Historico", "Mudanca", "aparar", "aplicar", "de_pedido", "gravar", "ler", "tirar_trecho"]
