"""`clipline fazer <link, arquivo ou pasta>`: do vídeo aos cortes prontos, sem perguntar nada no caminho.

O que é mecânico, este módulo chama na ordem; o que é julgamento vira pergunta para o motor (`motor.py`), com a
resposta conferida (`julgamento.py`) antes de virar arquivo. Nada aqui publica, aprova, gasta fora do teto nem mexe no
que a pessoa já mudou.

Cada passo olha o que já está pronto no disco: rodar de novo continua de onde parou. Um corte com problema não para os
outros. O andamento fica em `<episódio>/fazer.json`, que o painel e o `status` leem.
"""

import json
import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from esteira import assunto, autoria, caminhos, config, diagnostico, entrada, escolha, julgamento, motor as motores, recomecos
from esteira.agente import ErroAgente
from esteira.conferencia import Relatorio
from esteira.consertos import conferir_e_consertar
from esteira.cortar import CORTE_MP4, IMAGENS_SUGERIDAS, TRABALHO, ler_aprovados, pasta_do_corte
from esteira.fluxo_imagens import ErroBusca, _ler_sugeridas, chave_momento, ler_creditos
from esteira.imagens_no_video import fotos_prontas, montagem_desatualizada
from esteira.midia import ErroMidia
from esteira.modelos import Corte
from esteira.motor import Motor, Pendente
from esteira.pedidos import ARQUIVO as PEDIDOS, gravar_pedidos, ler_pedidos, pessoas_do_glossario
from esteira.publicar.fila import trava
from esteira.receita import NOME_ARQUIVO, duracao_principal, ler_receita
from esteira.transcrever import carregar_glossario, ler_palavras

ARQUIVO = "fazer.json"
PEDIDO_DO_PAINEL = "CLIPLINE_PEDIDO"  # o painel marca o processo com o pedido dele, para achar o episódio que nasceu
TRAVA = ".fazer.trava"
IDADE_DA_TRAVA = 24 * 3600  # transcrever um episódio longo sem GPU passa de 2 horas
PERGUNTAS_JUNTAS = 3
MONTAGEM = f"{TRABALHO}/{NOME_ARQUIVO}"
ENQUADRAMENTO = f"{TRABALHO}/enquadramento.json"
MOMENTOS = f"{TRABALHO}/{PEDIDOS}"
PASSOS = {
    "video": "Pegar o vídeo",
    "transcricao": "Transcrever a fala",
    "vozes": "Separar quem fala",
    "cortes": "Escolher os melhores trechos",
    "preparar": "Enquadrar, tirar as pausas e legendar",
    "imagens": "Escolher as imagens e escrever os textos",
    "montar": "Montar os vídeos",
    "conferir": "Conferir cada corte",
    "olhar": "Olhar o corte pronto",
}
FAZENDO, ESPERANDO, PRONTO, PARADO, ERRO = "fazendo", "esperando", "pronto", "parado", "erro"
ERROS_DE_UM_CORTE = (ErroMidia, ErroAgente, ErroBusca, OSError, ValueError, KeyError, TypeError)
SEM_VOZES = ("Sem separar quem fala: o enquadramento segue o rosto que aparece. Para ligar, instale o extra \"vozes\" e "
             "configure o HF_TOKEN (clipline doctor explica)")


class Parado(Exception):
    """Falta uma decisão ou um conserto que só a pessoa pode fazer. A mensagem diz o quê."""


@dataclass
class Opcoes:
    quadro: str = ""
    numero: int | None = None
    convidado: str = ""
    quantos: int | None = None
    pessoas: int = 3
    fotos_livres: bool = False  # a pessoa autorizou, só nesta rodada, baixar as fotos escolhidas
    sobre: str | None = None  # o assunto dos cortes; "" tira o de uma rodada anterior, None deixa como estava


@dataclass
class Resultado:
    estado: str
    mensagem: str
    pasta: Path | None = None
    cortes: dict[int, dict] = field(default_factory=dict)
    pedidos: list[Pendente] = field(default_factory=list)


# --- o que toca em rede, modelo e ffmpeg (os testes trocam por falsos) ------------------------------------------


def _faltas() -> list[str]:
    essenciais = ("ffmpeg", "ffprobe", "faster-whisper", "modelos/", "pasta de contexto", "clipline.toml")
    return [f"{i.nome}: {i.detalhe}" for i in diagnostico.doctor() if i.estado == "falta" and i.nome.startswith(essenciais)]


def _criar(video: Path, quadro: str, numero: int, convidado: str) -> Path:
    from esteira.episodio import criar_episodio

    return criar_episodio(video, quadro, numero, convidado)


def _transcrever(video: Path, pasta: Path) -> None:
    from esteira.transcrever import carregar_glossario, escolher_modos, transcrever

    glossario = caminhos.CONTEXTO / "glossario.md"
    nomes = carregar_glossario(glossario) if glossario.is_file() else []
    transcrever(video, pasta, nomes, modos=escolher_modos("auto"), idioma=config.atual().transcricao_idioma)


def _vozes(video: Path, pasta: Path, pessoas: int) -> None:
    from esteira.cli import _gravar_texto_com_falantes
    from esteira.vozes import separar_vozes

    separar_vozes(video, pasta, pessoas)
    _gravar_texto_com_falantes(pasta)


def _planejar(pasta: Path, numeros: set[int]) -> dict[int, str]:
    from esteira.fluxo_planos import planejar_episodio

    return planejar_episodio(pasta, numeros, sem_vozes=True)


def _preparar(pasta: Path, numero: int) -> str:
    from esteira.cortar import preparar_episodio

    return preparar_episodio(pasta, {numero}).get(numero, "erro: corte não preparado")


def _montar(pasta: Path, numero: int) -> str:
    from esteira.montar import montar_episodio

    return montar_episodio(pasta, {numero}).get(numero, "erro: corte não montado")


def _refazer_video(pasta: Path, numero: int) -> str:
    """Monta por cima. Quem chama já guardou o corte de antes (ver `_remontar`)."""
    from esteira.montar import montar_episodio

    return montar_episodio(pasta, {numero}, forcar=True).get(numero, "erro: corte não montado")


def _remontar(pasta: Path, numero: int, montar: Callable[[Path, int], str] = _refazer_video) -> str:
    """Monta de novo, com o corte de antes guardado até dar certo."""
    from esteira.painel.troca_musica import remontar

    feito = remontar(pasta, numero, montar, base=Path(pasta).parent)
    return feito.mensagem if feito.estado == "pronto" else f"erro: {feito.mensagem}"


def _replanejar(pasta: Path, numeros: set[int]) -> dict[int, str]:
    from esteira.fluxo_planos import planejar_episodio

    return planejar_episodio(pasta, numeros, forcar=True, sem_vozes=True)


def _repreparar(pasta: Path, numero: int, nomes: list[str]) -> str:
    from esteira.cortar import preparar_episodio

    return preparar_episodio(pasta, {numero}, forcar=True, nomes=nomes).get(numero, "erro: corte não preparado")


def _conferir(pasta: Path, numero: int) -> Relatorio:
    from esteira.conferencia import conferir_corte

    return conferir_corte(pasta, numero)


def _folha_do_corte(video: Path, quadros: list, folha: Path) -> None:
    from esteira.olhar import desenhar_folha

    desenhar_folha(video, quadros, folha)


def _exigir_montagem(resultado: str) -> None:
    if resultado.startswith("erro"):
        raise ErroMidia(resultado.removeprefix("erro: "))


def _buscar(pasta: Path, numero: int, pessoas: list[str]) -> str:
    from esteira.fluxo_imagens import buscar_episodio

    return buscar_episodio(pasta, {numero}, pessoas).get(numero, "ok")


def _baixar_fotos(pasta: Path, numero: int, pessoas: list[str]) -> str:
    from esteira.fluxo_imagens import resumir_episodio, sugerir_episodio

    resumo = resumir_episodio(pasta, {numero}, pessoas=pessoas)[2].get(numero, "ok")
    return resumo if resumo.startswith("erro") else sugerir_episodio(pasta, {numero}, pessoas).get(numero, "ok")


def _gerar_ia(destino: Path, pessoas: list[str], chaves: set[str]) -> list[str]:
    from esteira.imagens_ia.config import ler_config, provedor_atual
    from esteira.imagens_ia.gerar import gerar_cortes

    ajustes = ler_config()
    return gerar_cortes([destino], provedor_atual(ajustes), ajustes, pessoas, permitidos={(destino, c) for c in chaves})[1]


def _preco_ia() -> float:
    from esteira.imagens_ia.config import ler_config

    ajustes = ler_config()
    return float(ajustes.provedores[ajustes.provedor]["preco_usd"])


def _resultados(base: Path, canais: tuple, agora: datetime) -> None:
    from esteira.resultados import atualizar_se_preciso

    atualizar_se_preciso(base, canais, agora)


def _revisao(pasta: Path) -> None:
    from esteira.revisao import escrever_revisao

    escrever_revisao(pasta)


@dataclass
class Dependencias:
    faltas: Callable[[], list[str]] = _faltas
    baixar: Callable[..., tuple[Path, entrada.Origem]] = entrada.baixar
    criar: Callable[[Path, str, int, str], Path] = _criar
    transcrever: Callable[[Path, Path], None] = _transcrever
    vozes: Callable[[Path, Path, int], None] = _vozes
    planejar: Callable[[Path, set[int]], dict[int, str]] = _planejar
    preparar: Callable[[Path, int], str] = _preparar
    buscar: Callable[[Path, int, list[str]], str] = _buscar
    baixar_fotos: Callable[[Path, int, list[str]], str] = _baixar_fotos
    preco_ia: Callable[[], float] = _preco_ia
    gerar_ia: Callable[[Path, list[str], set[str]], list[str]] = _gerar_ia
    montar: Callable[[Path, int], str] = _montar
    remontar: Callable[[Path, int], str] = _remontar
    refazer_video: Callable[[Path, int], str] = _refazer_video
    replanejar: Callable[[Path, set[int]], dict[int, str]] = _replanejar
    repreparar: Callable[[Path, int, list[str]], str] = _repreparar
    conferir: Callable[[Path, int], Relatorio] | None = _conferir
    olhar: Callable[[Path, list, Path], None] | None = _folha_do_corte
    revisar: Callable[[Path], None] = _revisao
    resultados: Callable[[Path, tuple, datetime], None] = _resultados
    pasta_cortes: Path = caminhos.CORTES
    pasta_entrada: Path = entrada.PASTA
    pasta_musicas: Path = caminhos.MUSICAS
    agora: Callable[[], datetime] = datetime.now


# --- andamento --------------------------------------------------------------------------------------------------


class Andamento:
    """O que está acontecendo, em palavras de quem não programa: no terminal e no fazer.json."""

    def __init__(self, avisar: Callable[[str], None], agora: Callable[[], datetime]) -> None:
        self._avisar, self._agora = avisar, agora
        self.pasta: Path | None = None
        self.dados: dict = {"versao": 1, "passo": "", "estado": FAZENDO, "mensagem": "", "opcoes": {}, "avisos": [], "cortes": {}}

    def abrir(self, pasta: Path) -> None:
        self.pasta = pasta
        anteriores = ler_andamento(pasta) or {}
        self.dados["opcoes"] = {**anteriores.get("opcoes", {}), **self.dados["opcoes"]}
        self.dados["avisos"] = []
        self.dados["pedido"] = os.environ.get(PEDIDO_DO_PAINEL, "")
        self.gravar()

    def passo(self, chave: str, detalhe: str = "") -> None:
        self.dados.update(passo=chave, estado=FAZENDO, mensagem=PASSOS[chave] + (f": {detalhe}" if detalhe else ""))
        self._avisar(self.dados["mensagem"])
        self.gravar()

    def aviso(self, texto: str) -> None:
        if texto not in self.dados["avisos"]:
            self.dados["avisos"].append(texto)
            self._avisar(f"Aviso: {texto}")
            self.gravar()

    def corte(self, corte: Corte, estado: str, avisos: list[str] | None = None) -> None:
        atual = self.dados["cortes"].setdefault(str(corte.numero), {"titulo": corte.titulo, "estado": estado, "avisos": []})
        atual.update(titulo=corte.titulo, estado=estado)
        atual["avisos"] += [a for a in avisos or [] if a not in atual["avisos"]]
        self.gravar()

    def conferencia(self, corte: Corte, passou: bool) -> None:
        self.dados["cortes"][str(corte.numero)]["conferencia"] = "passou" if passou else "não passou"
        self.gravar()

    def fim(self, estado: str, mensagem: str) -> None:
        self.dados.update(estado=estado, mensagem=mensagem)
        self.gravar()

    def gravar(self) -> None:
        if self.pasta is None:
            return
        self.dados["atualizado"] = self._agora().isoformat(timespec="seconds")
        texto = json.dumps(self.dados, ensure_ascii=False, indent=2) + "\n"
        destino = caminhos.garantir_escrita(self.pasta / ARQUIVO, base_extra=self.pasta)
        try:
            caminhos.gravar_atomico(destino, texto, newline="\n")
        except PermissionError:
            pass  # é só o andamento: um arquivo aberto noutro programa não pode parar o trabalho


def ler_andamento(pasta: Path) -> dict | None:
    try:
        dados = json.loads((Path(pasta) / ARQUIVO).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


# --- achar o vídeo e o episódio ---------------------------------------------------------------------------------


def e_link(alvo: str) -> bool:
    return bool(re.match(r"https?://", alvo.strip(), re.I))


def _sem_autorizacao(origem: entrada.Origem) -> str:
    linhas = [f"O vídeo é de um canal que você ainda não liberou: {origem.canal or 'canal desconhecido'}.",
              entrada.AVISO_DIREITOS]
    if origem.site.casefold() == "youtube" and origem.canal_id:
        linhas += ["Se o canal é seu, libere uma vez só: ponha estas linhas no clipline.toml e rode de novo.", "",
                   "[automatico]", f'canais = ["{origem.canal_id}"]  # {origem.canal}', ""]
    linhas.append(f"Para baixar só este vídeo, rode você mesmo: clipline baixar \"{origem.url}\" --confirmar")
    return "\n".join(linhas)


def _baixar(url: str, deps: Dependencias) -> Path:
    guardado = entrada.ja_baixado(url, deps.pasta_entrada)
    if guardado is not None:
        return guardado

    def conferir(origem: entrada.Origem) -> None:
        if not entrada.canal_autorizado(origem, config.atual().auto_canais):
            raise Parado(_sem_autorizacao(origem))

    try:
        return deps.baixar(url, deps.pasta_entrada, conferir=conferir)[0]
    except FileExistsError as erro:
        raise Parado(f"Este vídeo já foi baixado: {erro}") from None


def _episodios(base: Path) -> list[tuple[Path, dict]]:
    achados = []
    for arquivo in sorted(Path(base).glob("*/episodio.json")):
        try:
            dados = json.loads(arquivo.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(dados, dict):
            achados.append((arquivo.parent, dados))
    return achados


def _nome_de_pasta(texto: str) -> str:
    """Um nome que o Windows aceita, curto para o caminho inteiro caber no limite dele."""
    limpo = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", texto).split())[:60]
    return limpo.rstrip(" .") or "Sem título"


def _abrir_episodio(video: Path, opcoes: Opcoes, deps: Dependencias) -> Path:
    """A pasta do episódio deste vídeo: a que já existe ou uma nova, com o próximo número do quadro."""
    video = video.resolve()
    existentes = _episodios(deps.pasta_cortes)
    for pasta, dados in existentes:
        if dados.get("video") == str(video):
            return pasta
    quadro = _nome_de_pasta(opcoes.quadro or config.atual().auto_quadro)
    usados = [d["numero"] for _, d in existentes if d.get("quadro") == quadro and isinstance(d.get("numero"), int)]
    origem = entrada.ler_origem(video) or {}
    convidado = _nome_de_pasta(opcoes.convidado or str(origem.get("titulo") or "") or video.stem)
    return deps.criar(video, quadro, opcoes.numero or max(usados, default=0) + 1, convidado)


def _conferir_assunto(pasta: Path, opcoes: Opcoes) -> None:
    """Com os cortes já escolhidos, só vale o assunto com que eles foram pedidos: é o mesmo comando, rodado de novo."""
    if opcoes.sobre is None:
        return
    opcoes.sobre = assunto.limpar(opcoes.sobre)
    if len(opcoes.sobre) > assunto.LIMITE:
        raise Parado(f"O assunto precisa caber em {assunto.LIMITE} letras. Diga só do que você quer os cortes.")
    if not (pasta / "aprovados.json").is_file():
        return
    if opcoes.sobre and opcoes.sobre != ((ler_andamento(pasta) or {}).get("opcoes") or {}).get("sobre"):
        raise Parado("Este episódio já tem os cortes escolhidos, e eles ficam como estão. O assunto só vale antes dessa "
                     "escolha.")
    opcoes.sobre = None


# --- os passos --------------------------------------------------------------------------------------------------


def _alertas(resultado: str) -> list[str]:
    prefixo = "ok com alertas: "
    return [a for a in resultado.removeprefix(prefixo).split("; ") if a] if resultado.startswith(prefixo) else []


@dataclass
class Rodada:
    pasta: Path
    video: Path
    motor: Motor
    deps: Dependencias
    andamento: Andamento
    opcoes: Opcoes
    pedidos: list[Pendente] = field(default_factory=list)

    def destino(self, corte: Corte) -> Path:
        return pasta_do_corte(self.pasta, corte)

    def pessoas(self) -> list[str]:
        """Sem glossário, a trava de pessoa real não tem lista: aí nenhuma imagem de IA é aceita (ver `_aceita_ia`)."""
        glossario = caminhos.CONTEXTO / "glossario.md"
        return pessoas_do_glossario(glossario) if glossario.is_file() else []

    def cortes_aprovados(self) -> list[Corte]:
        return ler_aprovados(self.pasta)

    def marcar(self, corte: Corte, *nomes: str) -> None:
        autoria.registrar(self.destino(corte), *nomes, base=self.pasta)


def _transcricao(r: Rodada) -> None:
    if not (r.pasta / "transcricao" / "palavras.json").is_file():
        r.andamento.passo("transcricao", "é a parte mais demorada")
        r.deps.transcrever(r.video, r.pasta)
    if not (r.pasta / "transcricao" / "vozes.json").is_file() and not (r.pasta / "aprovados.json").is_file():
        from esteira.vozes import ErroVozes

        r.andamento.passo("vozes")
        try:
            r.deps.vozes(r.video, r.pasta, r.opcoes.pessoas)
        except (ErroVozes, ImportError) as erro:
            r.andamento.aviso(f"{SEM_VOZES}. Motivo: {erro}")


def _escolher_cortes(r: Rodada) -> None:
    if (r.pasta / "aprovados.json").is_file():
        return
    r.andamento.passo("cortes")
    minimo, maximo = config.atual().duracao_minima, config.atual().duracao_maxima
    palavras = ler_palavras(r.pasta)
    if not palavras:
        raise Parado("A transcrição saiu vazia: não achei fala neste vídeo.")
    quantos = r.opcoes.quantos
    r.deps.resultados(r.pasta.parent, config.atual().auto_canais, r.deps.agora())
    sobre = r.opcoes.sobre or ""
    pedido = escolha.Pedido(minimo, maximo, quantos, sobre)
    pergunta = julgamento.pergunta_cortes(r.pasta, minimo, maximo, quantos, sobre=sobre)
    dados = r.motor.perguntar(r.pasta, pergunta, lambda d: escolha.conferir(d, palavras, pedido))
    if escolha.nada_achado(dados, pedido):
        raise Parado(f"{assunto.frase_do_que_faltou(assunto.faltaram(dados))} Nenhum corte foi feito. Peça outro assunto, ou "
                     "peça sem assunto (no terminal, --sobre \"\") para receber os melhores trechos.")
    escolhidos, _ = escolha.montar(dados, palavras, pedido)
    origem = {"modelo": r.motor.rotulo, "data": r.deps.agora().isoformat(timespec="minutes"),
              "regras": diagnostico.hash_das_regras(), "skill": "escolher-cortes",
              "observacao": "escolhido sozinho pelo clipline fazer" + (f", sobre: {sobre}" if sobre else "")}
    candidatos = caminhos.garantir_escrita(r.pasta / "candidatos.md", base_extra=r.pasta)
    if not candidatos.exists():
        cabeca = assunto.cabeca_dos_candidatos(sobre, dados) if sobre else ""
        caminhos.gravar_atomico(candidatos, cabeca + julgamento.texto_dos_candidatos(escolhidos), newline="\n")
    texto = json.dumps({"origem": origem, "cortes": escolhidos.cortes}, ensure_ascii=False, indent=2) + "\n"
    caminhos.gravar_atomico(caminhos.garantir_escrita(r.pasta / "aprovados.json", base_extra=r.pasta), texto, newline="\n")
    if sobre and (faltou := assunto.faltaram(dados)):
        r.andamento.dados["opcoes"]["sem_assunto"] = faltou  # a tela inicial mostra
        r.andamento.aviso(assunto.frase_do_que_faltou(faltou))


def _preparar_cortes(r: Rodada, cortes: list[Corte]) -> list[Corte]:
    """Enquadramento e receita de cada corte que ainda não tem; devolve os que podem seguir."""
    faltam = [c for c in cortes if not (r.destino(c) / MONTAGEM).is_file()]
    if faltam:
        r.andamento.passo("preparar")
    sem_planos = [c for c in faltam if not (r.destino(c) / ENQUADRAMENTO).is_file()]
    if sem_planos:
        planos = r.deps.planejar(r.pasta, {c.numero for c in sem_planos})
        if planos.get(0, "").startswith("erro"):
            r.andamento.aviso(f"Enquadramento automático falhou, os cortes ficam no centro: {planos[0]}")
        for c in sem_planos:
            if (r.destino(c) / ENQUADRAMENTO).is_file():
                r.marcar(c, ENQUADRAMENTO)
            r.andamento.corte(c, FAZENDO, _alertas(planos.get(c.numero, "")))
    seguem = [c for c in cortes if c not in faltam]
    for posicao, c in enumerate(faltam, 1):
        r.andamento.passo("preparar", f"corte {posicao} de {len(faltam)}")
        try:
            resultado = r.deps.preparar(r.pasta, c.numero)
        except ERROS_DE_UM_CORTE as erro:
            resultado = f"erro: {erro}"
        if resultado.startswith("erro"):
            r.andamento.corte(c, ERRO, [f"não deu para preparar ({resultado.removeprefix('erro: ')})"])
            continue
        r.marcar(c, MONTAGEM)
        r.andamento.corte(c, FAZENDO, _alertas(resultado))
        seguem.append(c)
    return sorted(seguem, key=lambda c: c.numero)


def _em_lote(r: Rodada, tarefas: list[tuple[Corte, Callable[[], None]]], perda: str) -> None:
    """Faz as perguntas de vários cortes, algumas ao mesmo tempo. A falha de um não para os outros."""
    def uma(tarefa: tuple[Corte, Callable[[], None]]) -> Exception | None:
        try:
            tarefa[1]()
        except (Pendente, *ERROS_DE_UM_CORTE) as erro:
            return erro
        return None

    juntas = 1 if r.motor.nome == "sessao" else PERGUNTAS_JUNTAS
    with ThreadPoolExecutor(max_workers=juntas) as grupo:
        for (corte, _), erro in zip(tarefas, grupo.map(uma, tarefas)):
            if isinstance(erro, Pendente):
                r.pedidos.append(erro)
            elif erro is not None:
                r.andamento.corte(corte, FAZENDO, [f"{perda}: {erro}"])


def _aceita_ia(r: Rodada) -> bool:
    return config.atual().auto_imagens_ia and bool(r.pessoas())


def _imagens_e_textos(r: Rodada, corte: Corte) -> None:
    destino = r.destino(corte)
    falta_pedidos, falta_post = not (destino / MOMENTOS).is_file(), not (destino / "post.md").is_file()
    if not falta_pedidos and not falta_post:
        return
    receita = ler_receita(destino / TRABALHO)
    dados_do_corte = julgamento.DadosDoCorte(
        corte.numero, corte.titulo, (destino / TRABALHO / "legenda.srt").read_text("utf-8"), duracao_principal(receita),
        receita.musica, r.pessoas(), _aceita_ia(r), config.atual().auto_recomecos)
    dados = r.motor.perguntar(
        r.pasta, julgamento.pergunta_corte(dados_do_corte), lambda d: julgamento.conferir_corte(d, dados_do_corte))
    if dados_do_corte.recomecos:
        recomecos.guardar(destino / TRABALHO, dados, r.pasta)
    if falta_pedidos:
        gravar_pedidos(destino / TRABALHO, julgamento.montar_momentos(dados))
        r.marcar(corte, MOMENTOS)
    if falta_post:
        textos = julgamento.montar_textos(dados, dados_do_corte.credito)
        caminhos.gravar_atomico(caminhos.garantir_escrita(destino / "post.md", base_extra=r.pasta),
                                julgamento.texto_do_post(textos, receita.musica), newline="\n")
        r.marcar(corte, "post.md")
    suspeitos = [" ".join(n.split()) for n in dados.get("nomes_suspeitos") or [] if isinstance(n, str) and n.strip()]
    if suspeitos:
        r.andamento.corte(corte, FAZENDO, [f"nome para conferir na legenda: {n}" for n in suspeitos])


def _tirar_recomecos(r: Rodada, corte: Corte) -> None:
    """Tira os recomeços que o agente apontou neste corte. Só antes de montar, e só no que ninguém tocou."""
    from esteira import tirar

    destino = r.destino(corte)
    if not recomecos.guardados(destino / TRABALHO) or (destino / CORTE_MP4).is_file() or not autoria.e_nosso(destino, MONTAGEM):
        return
    nossos = [nome for nome in (MONTAGEM, MOMENTOS) if autoria.e_nosso(destino, nome)]
    try:
        glossario = caminhos.CONTEXTO / "glossario.md"
        avisos = tirar.tirar_recomecos(r, corte, carregar_glossario(glossario) if glossario.is_file() else [], r.deps.pasta_musicas)
    except ERROS_DE_UM_CORTE as erro:
        avisos = [f"um recomeço de frase ficou no corte: {erro}"]
    r.marcar(corte, *nossos)
    if avisos:
        r.andamento.corte(corte, FAZENDO, avisos)


def _buscar_fotos(r: Rodada, corte: Corte) -> None:
    trabalho = r.destino(corte) / TRABALHO
    momentos = ler_pedidos(trabalho)
    if not any(m.tipo == "foto" and not m.descartar and not m.candidatas for m in momentos):
        return
    resultado = r.deps.buscar(r.pasta, corte.numero, r.pessoas())
    if resultado.startswith("erro"):
        raise ErroBusca(resultado.removeprefix("erro: "))
    momentos = ler_pedidos(trabalho)
    for m in momentos:
        if m.tipo == "foto" and not m.descartar and not m.candidatas:
            m.descartar, m.motivo = True, "nenhuma foto livre encontrada"
    gravar_pedidos(trabalho, momentos)
    r.marcar(corte, MOMENTOS)


def _escolher_fotos(r: Rodada, corte: Corte) -> None:
    trabalho = r.destino(corte) / TRABALHO
    momentos = ler_pedidos(trabalho)
    posicoes = julgamento.fotos_por_escolher(momentos)
    if not posicoes:
        return
    folhas = {p: trabalho / "candidatas" / f"{corte.numero:02d}-{p}.jpg" for p in posicoes}
    pergunta = julgamento.pergunta_fotos(corte.numero, corte.titulo, momentos, folhas)
    dados = r.motor.perguntar(r.pasta, pergunta, lambda d: julgamento.conferir_fotos(d, momentos))
    gravar_pedidos(trabalho, julgamento.aplicar_fotos(dados, momentos))
    r.marcar(corte, MOMENTOS)


def fotos_por_baixar(destino: Path) -> list:
    """Os momentos do corte que já têm foto escolhida e ainda não têm o arquivo."""
    trabalho, imagens = destino / TRABALHO, destino / IMAGENS_SUGERIDAS
    sugeridas, creditos = set(_ler_sugeridas(trabalho)), ler_creditos(trabalho)
    return [m for m in ler_pedidos(trabalho) if m.tipo == "foto" and not m.descartar and m.escolhas
            and not fotos_prontas(m, chave_momento(m), imagens, sugeridas, creditos)]


def fotos_esperando(pasta: Path) -> int:
    """Quantas fotos escolhidas esperam o ok da pessoa, nos cortes que o `fazer` ainda pode mudar."""
    total = 0
    for corte in ler_aprovados(pasta):
        destino = pasta_do_corte(pasta, corte)
        if (destino / TRABALHO / PEDIDOS).is_file() and autoria.por_que_nao_refazer(destino, corte.numero) is None:
            total += len(fotos_por_baixar(destino))
    return total


def _trazer_fotos(r: Rodada, corte: Corte) -> None:
    """Baixa as fotos escolhidas, se a pessoa liberou (no clipline.toml ou nesta rodada); senão só avisa quantas esperam."""
    faltam = fotos_por_baixar(r.destino(corte))
    if not faltam:
        return
    if not (config.atual().auto_fotos_livres or r.opcoes.fotos_livres):
        plural = "foto escolhida espera" if len(faltam) == 1 else "fotos escolhidas esperam"
        r.andamento.corte(corte, FAZENDO, [f"{len(faltam)} {plural} o seu ok para baixar (um botão no painel)"])
        return
    resultado = r.deps.baixar_fotos(r.pasta, corte.numero, r.pessoas())
    r.marcar(corte, MOMENTOS)
    if resultado.startswith("erro"):
        raise ErroBusca(resultado.removeprefix("erro: "))
    r.andamento.corte(corte, FAZENDO, _alertas(resultado))


def _gasto_ia(pasta: Path) -> int:
    """Quantas imagens de IA o episódio já tem (cada uma foi paga)."""
    return sum(1 for _ in Path(pasta).glob("*/imagens-sugeridas/*-ia-*.jpg"))


def _gerar_ia(r: Rodada, corte: Corte) -> None:
    if not _aceita_ia(r):
        return
    destino = r.destino(corte)
    momentos = ler_pedidos(destino / TRABALHO)
    pasta_imagens = destino / "imagens-sugeridas"
    faltam = [m for m in momentos if m.tipo == "ia" and not m.descartar and m.prompt
              and not list(pasta_imagens.glob(f"{chave_momento(m)}-ia-*.jpg"))]
    if not faltam:
        return
    preco, teto = r.deps.preco_ia(), config.atual().auto_teto_ia_usd
    if preco <= 0:
        raise ErroAgente("não sei o preço da imagem de IA (preco_usd em imagens-ia.json), então não gerei nenhuma")
    cabem = max(0, int((teto + 1e-9) / preco) - _gasto_ia(r.pasta))
    if len(faltam) > cabem:
        r.andamento.aviso(f"O teto de US$ {teto:g} por episódio para imagens de IA foi atingido; parte ficou de fora.")
    escolhidos = faltam[:cabem]
    if not escolhidos:
        return
    for m in escolhidos:
        m.aprovado = True  # a autorização é a do dono, no clipline.toml: teto, classificador e só o que cabe
    gravar_pedidos(destino / TRABALHO, momentos)
    avisos = r.deps.gerar_ia(destino, r.pessoas(), {chave_momento(m) for m in escolhidos})
    r.marcar(corte, MOMENTOS)
    r.andamento.corte(corte, FAZENDO, [f"imagem de IA não gerada: {a}" for a in avisos])


def completar_imagens(r: Rodada, corte: Corte) -> None:
    """Busca, escolha e download das fotos que faltam num corte só (o `refazer` usa depois de trocar uma busca)."""
    _buscar_fotos(r, corte)
    _escolher_fotos(r, corte)
    _trazer_fotos(r, corte)


def _imagens(r: Rodada, cortes: list[Corte]) -> None:
    r.andamento.passo("imagens")
    _em_lote(r, [(c, lambda c=c: _imagens_e_textos(r, c)) for c in cortes], "ficou sem imagens e textos automáticos")
    for c in cortes:
        _tirar_recomecos(r, c)
    nossos = [c for c in cortes if autoria.e_nosso(r.destino(c), MOMENTOS)]  # os que a pessoa mudou ficam como estão
    for c in nossos:
        try:
            _buscar_fotos(r, c)
        except ERROS_DE_UM_CORTE as erro:
            r.andamento.corte(c, FAZENDO, [f"fotos não encontradas: {erro}"])
    _em_lote(r, [(c, lambda c=c: _escolher_fotos(r, c)) for c in nossos], "fotos não escolhidas")
    for c in nossos:
        for trazer, perda in ((_trazer_fotos, "fotos não baixadas"), (_gerar_ia, "imagem de IA não gerada")):
            try:
                trazer(r, c)
            except ERROS_DE_UM_CORTE as erro:
                r.andamento.corte(c, FAZENDO, [f"{perda}: {erro}"])


def _montar_cortes(r: Rodada, cortes: list[Corte]) -> None:
    for posicao, c in enumerate(cortes, 1):
        destino = r.destino(c)
        existe = (destino / CORTE_MP4).is_file()
        if existe and autoria.por_que_nao_refazer(destino, c.numero) is not None:
            r.andamento.corte(c, PRONTO, ["você já mexeu ou aprovou: não mudei nada"])
            continue
        if not existe or montagem_desatualizada(destino):
            r.andamento.passo("montar", f"corte {posicao} de {len(cortes)}")
            try:
                resultado = (r.deps.remontar if existe else r.deps.montar)(r.pasta, c.numero)
            except ERROS_DE_UM_CORTE as erro:
                resultado = f"erro: {erro}"
            if resultado.startswith("erro"):
                r.andamento.corte(c, ERRO, [f"não deu para montar ({resultado.removeprefix('erro: ')})"])
                continue
            r.marcar(c, CORTE_MP4)
            r.andamento.corte(c, FAZENDO, _alertas(resultado))
        if r.deps.conferir is not None:
            r.andamento.passo("conferir", f"corte {posicao} de {len(cortes)}")
            try:
                relatorio = conferir_e_consertar(r, c)
                r.andamento.corte(c, FAZENDO, relatorio.avisos)
                r.andamento.conferencia(c, relatorio.aprovado)
            except ERROS_DE_UM_CORTE as erro:
                r.andamento.corte(c, FAZENDO, [f"não deu para conferir: {erro}"])
        r.andamento.corte(c, PRONTO)


def _olhar_cortes(r: Rodada, cortes: list[Corte]) -> None:
    """O agente vê cada corte pronto e tira a imagem que não combina com a fala (ver `olhar.py`). As perguntas vão
    juntas; montar de novo, um corte por vez."""
    from esteira import olhar

    if not olhar.ligado(r):
        return
    vivos = [c for c in cortes if (r.destino(c) / CORTE_MP4).is_file() and montagem_desatualizada(r.destino(c)) is False
             and autoria.por_que_nao_refazer(r.destino(c), c.numero) is None]
    novos = [c for c in vivos if olhar.ler(r.destino(c)) is None]
    if not novos:
        return
    r.andamento.passo("olhar")
    vistos: dict[int, olhar.Olhada] = {}

    def ver(corte: Corte) -> None:
        olhada = olhar.olhar(r, corte)
        if olhada is not None:
            vistos[corte.numero] = olhada

    _em_lote(r, [(c, lambda c=c: ver(c)) for c in novos], "o agente não conseguiu olhar o corte pronto")
    for c in novos:
        if c.numero not in vistos:
            r.andamento.corte(c, PRONTO)  # quem falhou foi o olhar: o vídeo continua pronto
            continue
        if vistos[c.numero].tirar:
            r.andamento.passo("olhar", f"tirando imagem do corte {c.numero}")
        try:
            r.andamento.corte(c, PRONTO, olhar.aplicar(r, c, vistos[c.numero]))
        except ERROS_DE_UM_CORTE as erro:
            r.andamento.corte(c, PRONTO, [f"não deu para tirar uma imagem reprovada: {erro}"])


def _rodar(r: Rodada) -> Resultado:
    _transcricao(r)
    _escolher_cortes(r)
    todos = ler_aprovados(r.pasta)
    # Corte que já tem vídeo e não veio do automático é trabalho da pessoa: nem os arquivos que faltam são criados.
    cortes = [c for c in todos if not (r.destino(c) / CORTE_MP4).is_file() or autoria.ler(r.destino(c)) is not None]
    for c in todos:
        r.andamento.corte(c, FAZENDO if c in cortes else PRONTO, [] if c in cortes else ["já existia: não mexi"])
    cortes = _preparar_cortes(r, cortes)
    _imagens(r, cortes)
    if r.pedidos:
        raise r.pedidos[0]
    _montar_cortes(r, cortes)
    _olhar_cortes(r, cortes)
    if r.pedidos:
        raise r.pedidos[0]
    try:
        r.deps.revisar(r.pasta)
    except ERROS_DE_UM_CORTE as erro:
        r.andamento.aviso(f"revisao.md não foi escrito: {erro}")
    estados = [c["estado"] for c in r.andamento.dados["cortes"].values()]
    prontos, erros = estados.count(PRONTO), estados.count(ERRO)
    mensagem = f"{prontos} {'corte pronto' if prontos == 1 else 'cortes prontos'} para você ver no painel"
    olhar_antes = sum(1 for c in r.andamento.dados["cortes"].values() if c.get("conferencia") == "não passou")
    if olhar_antes:
        mensagem += f"; {olhar_antes} não {'passou' if olhar_antes == 1 else 'passaram'} na conferência (o motivo está em cada um)"
    mensagem += f"; {erros} com erro" if erros else ""
    return Resultado(PRONTO if prontos else ERRO, mensagem, r.pasta)


def fazer(
    alvo: str, motor: Motor, opcoes: Opcoes | None = None, deps: Dependencias | None = None,
    avisar: Callable[[str], None] = lambda _: None,
) -> Resultado:
    """Leva o alvo até os cortes prontos. Só levanta erro de programação: o resto vira estado e mensagem."""
    opcoes, deps = opcoes or Opcoes(), deps or Dependencias()
    andamento = Andamento(avisar, deps.agora)
    pedidos: list[Pendente] = []
    try:
        faltas = deps.faltas()
        if faltas:
            raise Parado("Falta preparar o computador:\n- " + "\n- ".join(faltas) + "\nRode clipline doctor para conferir.")
        pasta = Path(alvo)
        if e_link(alvo) or not pasta.is_dir():
            andamento.passo("video")
            video = _baixar(alvo.strip(), deps) if e_link(alvo) else pasta
            if not video.is_file():
                raise Parado(f"Não achei o vídeo: {video}")
            pasta = _abrir_episodio(video, opcoes, deps)
        elif not (pasta / "episodio.json").is_file():
            raise Parado(f"Esta pasta não é um episódio do clipline: {pasta}")
        pasta = pasta.resolve()
        video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
        with trava(caminhos.garantir_escrita(pasta / TRAVA, base_extra=deps.pasta_cortes), IDADE_DA_TRAVA):
            _conferir_assunto(pasta, opcoes)
            if opcoes.quantos:
                andamento.dados["opcoes"]["quantos"] = opcoes.quantos
            if opcoes.sobre is not None:
                andamento.dados["opcoes"]["sobre"] = opcoes.sobre
            andamento.abrir(pasta)
            opcoes.quantos = andamento.dados["opcoes"].get("quantos")  # rodar de novo sem a opção não muda a pergunta
            opcoes.sobre = andamento.dados["opcoes"].get("sobre")
            rodada = Rodada(pasta, video, motor, deps, andamento, opcoes, pedidos)
            resultado = _concluir(rodada)
    except Exception as erro:  # fronteira do comando: a pessoa lê a frase, o fazer.json guarda o estado
        resultado = _falha(erro, andamento.pasta)
        andamento.fim(resultado.estado, resultado.mensagem)
    resultado.cortes = {int(n): dados for n, dados in andamento.dados["cortes"].items()}
    return resultado


def _concluir(r: Rodada) -> Resultado:
    try:
        resultado = _rodar(r)
    except Pendente as espera:
        pedidos = r.pedidos or [espera]
        quantos = "1 pergunta espera" if len(pedidos) == 1 else f"{len(pedidos)} perguntas esperam"
        resultado = Resultado(ESPERANDO, f"{quantos} a resposta do agente", r.pasta, pedidos=pedidos)
    r.andamento.fim(resultado.estado, resultado.mensagem)
    return resultado


def _falha(erro: Exception, pasta: Path | None) -> Resultado:
    from esteira.publicar.fila import Ocupado

    if isinstance(erro, Parado):
        return Resultado(PARADO, str(erro), pasta)
    if isinstance(erro, Ocupado):
        return Resultado(PARADO, "Este vídeo já está sendo feito em outra janela. Espere terminar.", None)
    if isinstance(erro, motores.ErroAgente | entrada.ErroEntrada | ErroMidia | caminhos.EscritaProibida):
        return Resultado(ERRO, str(erro), pasta)
    return Resultado(ERRO, f"{type(erro).__name__}: {erro}", pasta)
