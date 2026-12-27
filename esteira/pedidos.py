import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

from esteira import config, fala, idiomas
from esteira.receita import TOLERANCIA
from esteira.caminhos import gravar_atomico

TIPOS = ("foto", "noticia", "ia")
ARQUIVO = "pedidos.json"
# Seções do glossario.md com nomes de gente, em português, inglês e espanhol.
SECOES_DE_PESSOAS = (
    "Apresentadores", "Convidados", "Pessoas", "Apelidos", "Cargos", "Hosts", "Guests", "People", "Nicknames", "Public offices",
    "Presentadores", "Invitados", "Personas", "Apodos",
)
# Cargos que apontam para uma pessoa real, seja qual for o assunto do canal ("o presidente" é o presidente de agora).
# As listas por idioma estão em esteira/idiomas.py; o filtro usa a do idioma do canal mais a do inglês (os prompts
# costumam ir em inglês). Este é o padrão, o de um canal em português.
CARGOS = idiomas.cargos(idiomas.PADRAO)
IMAGEM_MINIMA = 2.0
IMAGEM_MAXIMA = 5.0
MAXIMO_ESCOLHAS = 3


@dataclass
class Momento:
    inicio: float
    fim: float
    fala: str
    tipo: str
    nome: str
    busca: str = ""
    titulo: str = ""
    veiculo: str = ""
    data: str = ""
    prompt: str = ""
    candidatas: list[dict] = field(default_factory=list)
    escolhas: list[int] = field(default_factory=list)
    descartar: bool = False
    motivo: str = ""
    url: list[str] = field(default_factory=list)  # paralela a escolhas
    bytes: list[int | None] = field(default_factory=list)  # paralela a escolhas
    resumidas: list[int] = field(default_factory=list)  # escolhas do último resumo
    aprovado: bool = False  # IA: o dono aprovou o prompt no painel
    # Busca conferida ([imagens] busca = "conferida"): quem ou o que a foto precisa mostrar.
    quem: str = ""  # a pessoa, pelo nome; a foto só entra se uma fonte confirmar que é ela
    o_que: str = ""  # a coisa com nome próprio: lugar, instituição, objeto, acontecimento
    contexto: str = ""  # cargo, profissão ou lugar, em poucas palavras: separa os xarás
    buscas: list[str] = field(default_factory=list)  # até 3, da mais exata para a mais ampla
    identidade: str = ""  # quem o Wikidata confirmou, com a descrição dele
    aviso: str = ""  # o que o dono precisa conferir (nome corrigido pela identidade)
    vejo: str = ""  # o que quem escolheu viu na foto
    combina: str = ""  # por que ela mostra o que a fala diz: o motivo que o painel conta ao dono
    rodada: int = 0  # quantas vezes já se procurou com termos novos
    recusadas: list[str] = field(default_factory=list)  # páginas das fotos que quem escolhe já viu e não quis
    olhada: bool = False  # o quadro pronto já passou pelo último olhar
    faltou: str = ""  # a fonte que não respondeu, embora outras tenham trazido candidatas
    pendente: str = ""  # por que a busca ficou para depois (serviço ocupado); o próximo `fazer` procura de novo
    no_video: str = ""  # arquivo pronto que entra no corte.mp4; vazio = o padrão (imagens_no_video)


# O que a busca e a escolha das fotos escrevem no momento: vem da esteira, e some quando a busca muda.
LISTAS_DA_BUSCA = ("candidatas", "url", "bytes", "resumidas", "recusadas")
O_QUE_MOSTRAR = ("quem", "o_que", "contexto", "buscas")
RESULTADO_DA_BUSCA = {
    "identidade": "", "aviso": "", "vejo": "", "combina": "", "rodada": 0, "olhada": False, "faltou": "", "pendente": "",
}


def pede_outra_coisa(novo: Momento, antigo: Momento) -> bool:
    """As fotos e a prova de quem é valem para o pedido antigo: com outro nome, elas mostrariam a pessoa errada."""
    return any(getattr(novo, c) and getattr(novo, c) != getattr(antigo, c) for c in O_QUE_MOSTRAR)


def nova_busca(m: Momento, busca: str) -> None:
    """A pessoa trocou o que procurar: o termo dela vale sozinho, e nada da busca anterior sobra."""
    m.busca, m.quem, m.o_que, m.contexto, m.buscas = busca, "", "", "", []
    m.escolhas, m.motivo, m.no_video = [], "", ""
    for campo in LISTAS_DA_BUSCA:
        setattr(m, campo, [])
    for campo, vazio in RESULTADO_DA_BUSCA.items():
        setattr(m, campo, vazio)


def ler_pedidos(pasta: Path) -> list[Momento]:
    return pedidos_dos_bytes((Path(pasta) / ARQUIVO).read_bytes())


def pedidos_dos_bytes(conteudo: bytes) -> list[Momento]:
    dados = json.loads(conteudo.decode("utf-8"))
    return [Momento(**_atualizar(item)) for item in dados["momentos"]]


def _atualizar(item: dict) -> dict:
    """Converte o formato antigo (escolha única, numero, url e bytes simples)."""
    item = dict(item)
    item.pop("numero", None)
    if "escolha" in item:
        escolha = item.pop("escolha")
        item.setdefault("escolhas", [escolha] if escolha else [])
    if not isinstance(item.get("url", []), list) or not isinstance(item.get("bytes", []), list):
        item["url"], item["bytes"] = [], []
    return item


def texto_dos_pedidos(momentos: list[Momento]) -> str:
    return json.dumps({"momentos": [asdict(m) for m in momentos]}, ensure_ascii=False, indent=2)


def gravar_pedidos(pasta: Path, momentos: list[Momento]) -> None:
    gravar_atomico(Path(pasta) / ARQUIVO, texto_dos_pedidos(momentos))


def pessoas_do_glossario(caminho: Path) -> list[str]:
    pessoas: list[str] = []
    em_secao_de_pessoas = False
    for linha in Path(caminho).read_text("utf-8").splitlines():
        if linha.startswith("## "):
            em_secao_de_pessoas = any(p in linha for p in SECOES_DE_PESSOAS)
        elif em_secao_de_pessoas:
            texto = linha.strip().lstrip("-* ")
            if texto.endswith(".") and not re.search(r"[,;]", texto):
                continue
            for nome in re.split(r"[,;]", texto):
                nome = nome.strip().rstrip(".").strip()
                if nome:
                    pessoas.append(nome)
    return pessoas


def _normalizar(texto: str) -> str:
    """Sem acento, minúsculo e com cada sequência de espaços, tabs ou quebras de linha virando um espaço."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def _pessoa_citada(prompt: str, pessoas: list[str], cargos: tuple[str, ...] | None = None) -> str | None:
    """O nome (do glossário) ou o cargo público que o prompt cita; None se nenhum.

    É uma lista, não um classificador: pega o óbvio. Descrição que identifica alguém sem nome nem cargo passa,
    e por isso o dono aprova cada prompt no painel antes de gerar. Sem `cargos`, os do idioma do canal."""
    if cargos is None:
        cargos = idiomas.cargos(fala.idioma())
    texto = _normalizar(prompt)
    for pessoa in pessoas:
        nome = _normalizar(pessoa)
        if nome and re.search(rf"\b{re.escape(nome)}\b", texto):
            return pessoa
    for cargo in cargos:
        if re.search(rf"(?<![\w-]){re.escape(cargo)}s?(?![\w-])", texto):
            return f"cargo público: {cargo}"
    return None


def tempo_texto(segundos: float) -> str:
    minutos, resto = divmod(max(0, int(segundos)), 60)
    return f"{minutos}:{resto:02d}"


def rotulo_momento(numero: int, m: Momento, painel: bool = False, com_nome: bool = False) -> str:
    """Como as mensagens nomeiam o momento. Na CLI, a posição no arquivo ("momento 2" ou "momento 2 (nome)");
    no painel, o tempo e o nome que o cartão mostra ("0:12 Ministro"), já que a posição não aparece lá."""
    if painel:
        return f"{tempo_texto(m.inicio)} {m.nome}"
    return f"momento {numero} ({m.nome})" if com_nome else f"momento {numero}"


def _diz_o_que_buscar(m: Momento) -> bool:
    """Na busca conferida, `quem`, `o_que` ou `buscas` bastam; a simples só entende `busca`."""
    return bool(m.busca or config.atual().imagens_busca == "conferida" and (m.quem or m.o_que or m.buscas))


def validar_pedidos(momentos: list[Momento], duracao: float, pessoas: list[str], painel: bool = False) -> list[str]:
    erros = []
    for numero, m in enumerate(momentos, 1):
        if m.descartar:
            continue
        prefixo = rotulo_momento(numero, m, painel)
        if m.tipo not in TIPOS:
            erros.append(f"{prefixo}: tipo inválido '{m.tipo}'")
        elif m.tipo == "foto" and not _diz_o_que_buscar(m):
            erros.append(f"{prefixo}: foto sem busca")
        elif m.tipo == "noticia":
            for campo in ("titulo", "veiculo", "data"):
                if not getattr(m, campo):
                    erros.append(f"{prefixo}: notícia sem {campo}")
        elif m.tipo == "ia":
            if not m.prompt:
                dica = "IA sem prompt (escreva o prompt ou descarte o momento)" if painel else "ia sem prompt"
                erros.append(f"{prefixo}: {dica}")
            else:
                pessoa = _pessoa_citada(m.prompt, pessoas)
                if pessoa:
                    erros.append(f"{prefixo}: prompt cita pessoa real ({pessoa})")
        if m.inicio < 0 or m.fim > duracao or m.inicio >= m.fim:
            erros.append(f"{prefixo}: fora do corte")
    return erros


def validar_escolhas(momentos: list[Momento], painel: bool = False) -> list[str]:
    erros = []
    for numero, m in enumerate(momentos, 1):
        if m.descartar or m.tipo != "foto":
            continue
        e = m.escolhas
        if not (
            isinstance(e, list) and 1 <= len(e) <= MAXIMO_ESCOLHAS and len(set(e)) == len(e)
            and all(type(n) is int and 1 <= n <= len(m.candidatas) for n in e)
        ):
            problema = "escolhas inválidas"
            if painel and isinstance(e, list) and not e:
                problema = "nenhuma foto escolhida (escolha ao menos uma foto ou descarte o momento)"
            erros.append(f"{rotulo_momento(numero, m, painel)}: {problema}")
    return erros


def ajustar_tempos(momentos: list[Momento], duracao: float, painel: bool = False) -> list[str]:
    rotulos = [rotulo_momento(i, m, painel, com_nome=True) for i, m in enumerate(momentos, 1)]  # antes de ajustar
    mantidos = [m for m in momentos if not m.descartar]
    originais = [(m.inicio, m.fim) for m in mantidos]
    avisos: list[str] = []
    while True:
        novos = _ajustar_uma_vez(momentos, duracao)
        if not novos:
            return avisos
        avisos.extend(f"{rotulos[i]} descartado: {momentos[i].motivo}" for i in novos)
        for m, (inicio, fim) in zip(mantidos, originais):
            if not m.descartar:
                m.inicio, m.fim = inicio, fim


def _ajustar_uma_vez(momentos: list[Momento], duracao: float) -> list[int]:
    descartados = []
    ordem = sorted((i for i, m in enumerate(momentos) if not m.descartar), key=lambda i: momentos[i].inicio)
    anterior_fim = 0.0
    for posicao, i in enumerate(ordem):
        m = momentos[i]
        proximo_inicio = momentos[ordem[posicao + 1]].inicio if posicao + 1 < len(ordem) else duracao
        m.fim = min(m.fim, m.inicio + IMAGEM_MAXIMA, proximo_inicio)
        if m.fim - m.inicio < IMAGEM_MINIMA:
            m.fim = max(m.fim, min(m.inicio + IMAGEM_MINIMA, proximo_inicio, duracao))
        if m.fim - m.inicio < IMAGEM_MINIMA:
            m.inicio = min(m.inicio, max(m.fim - IMAGEM_MINIMA, anterior_fim, 0))
        if m.fim - m.inicio < IMAGEM_MINIMA - TOLERANCIA:
            m.descartar = True
            m.motivo = f"não cabe em {IMAGEM_MINIMA:g} s"
            descartados.append(i)
            continue
        anterior_fim = m.fim
    return descartados
