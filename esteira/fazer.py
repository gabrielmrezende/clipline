"""`clipline fazer <link, arquivo ou pasta>`: do vídeo aos cortes prontos, sem perguntar nada no caminho.

O que é mecânico, este módulo chama na ordem; o que é julgamento vira pergunta para o motor (`motor.py`), com a
resposta conferida (`julgamento.py`) antes de virar arquivo. Nada aqui publica, aprova, gasta fora do teto nem mexe no
que a pessoa já mudou.

Cada passo olha o que já está pronto no disco: rodar de novo continua de onde parou. Um corte com problema não para os
outros. O andamento fica em `<episódio>/fazer.json`, que o painel e o `status` leem.
"""

import dataclasses
import json
import os
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from esteira import (
    aparencia, assunto, autoria, caminhos, certeza, config, correcoes, diagnostico, entrada, escolha, escolha_dos_cortes, escutas,
    fala, julgamento, julgar_escuta, mais_cortes, motor as motores, nomes, preparar, recomecos, tela,
    versao_anterior,
)
from esteira.agente import ErroAgente
from esteira.citacoes import ASPAS_DUPLAS
from esteira.conferencia import ROTULOS, Relatorio
from esteira.consertos import conferir_e_consertar
from esteira.contrato import LIMITE_DO_GANCHO
from esteira.cortar import CORTE_MP4, IMAGENS_SUGERIDAS, TRABALHO, ler_aprovados, pasta_do_corte
from esteira.creditos import atualizar as atualizar_creditos
from esteira.fluxo_imagens import (
    ErroBusca, _ler_sugeridas, chave_momento, falta_buscar, ler_creditos, montar_ultimo_olhar,
)
from esteira.imagens_no_video import fotos_prontas, montagem_desatualizada, no_corte
from esteira.midia import ErroMidia
from esteira.modelos import Corte, Palavra
from esteira.motor import Motor, Pendente
from esteira.pedidos import (
    ARQUIVO as PEDIDOS, Momento, gravar_pedidos, ler_pedidos, pessoas_do_glossario, tempo_texto,
)
from esteira.publicar.fila import trava
from esteira.receita import NOME_ARQUIVO, Receita, duracao_principal, ler_receita
from esteira.revisao import juntar_nomes_suspeitos
from esteira.textos import conferir_post_do_corte
from esteira.transcrever import carregar_glossario, como_ouvidas, ler_palavras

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
    "ouvir": "Ouvir os trechos de novo para acertar a legenda",
    "preparar": "Enquadrar, tirar as pausas e legendar",
    "imagens": "Escolher as imagens e escrever os textos",
    "montar": "Montar os vídeos",
    "conferir": "Conferir cada corte",
    "olhar": "Olhar o corte pronto",
}
FAZENDO, ESPERANDO, PRONTO, PARADO, ERRO = "fazendo", "esperando", "pronto", "parado", "erro"
_GUARDAR = threading.Lock()
ERROS_DE_UM_CORTE = (ErroMidia, ErroAgente, ErroBusca, OSError, ValueError, KeyError, TypeError)
OUTRA_JANELA = "Este vídeo já está sendo feito em outra janela. Espere terminar."
FALTA_PREPARAR = "Falta preparar o computador"
FOTOS_LIBERADAS = ("Fotos: entram no vídeo sozinhas quando combinam com a fala, só de licença livre e com o crédito do autor "
                   "no texto do post.")
FOTOS_ESPERAM = ("Fotos: vou escolher as que combinam, e elas esperam o seu ok: o botão “Colocar nos cortes”, no painel. "
                 "Para entrarem sempre sozinhas, escreva fotos_livres = true em [automatico], no clipline.toml.")
FOTO_PARA_DEPOIS = "a foto nova ficou para depois: o serviço de fotos não respondeu agora. Peça a troca de novo daqui a pouco"
SEM_ESCUTA = ("Não deu para ouvir os trechos de novo: a legenda ficou só com a primeira escuta. "
              "Confira as palavras marcadas")
SEM_VOZES = "Sem separar quem fala: o enquadramento segue o rosto que aparece"


class Parado(Exception):
    """Falta uma decisão ou um conserto que só a pessoa pode fazer. A mensagem diz o quê."""


@dataclass
class Opcoes:
    quadro: str = ""
    numero: int | None = None
    convidado: str = ""
    quantos: int | None = None
    pessoas: int | None = None  # None: a esteira conta
    fotos_livres: bool = False  # a pessoa autorizou, só nesta rodada, baixar as fotos escolhidas
    sobre: str | None = None  # o assunto dos cortes; "" tira o de uma rodada anterior, None deixa como estava
    mais: int | None = None  # quantos cortes a mais, num episódio que já tem os dele
    estilo: str = ""  # a aparência dos cortes deste episódio; vazio é a do canal
    formato: str = ""  # o tamanho do vídeo dos cortes deste episódio (tela.FORMATOS); vazio é o do canal


@dataclass
class Resultado:
    estado: str
    mensagem: str
    pasta: Path | None = None
    cortes: dict[int, dict] = field(default_factory=dict)
    pedidos: list[Pendente] = field(default_factory=list)


# --- o que toca em rede, modelo e ffmpeg (os testes trocam por falsos) ------------------------------------------


def _o_que_impede() -> list[str]:
    essenciais = ("ffmpeg", "ffprobe", "faster-whisper", "modelos/", "pasta de contexto", "clipline.toml")
    return [f"{i.nome}: {i.detalhe}" for i in diagnostico.doctor() if i.estado == "falta" and i.nome.startswith(essenciais)]


def _faltas() -> list[str]:
    """O que impede qualquer episódio. Num terminal, oferece baixar ali mesmo antes de desistir."""
    faltas = _o_que_impede()
    if any(diagnostico.COM_O_PREPARAR in f for f in faltas) and preparar.oferecer():
        faltas = _o_que_impede()
    return faltas


def _exigir_espaco(alvo: str, deps: "Dependencias") -> None:
    """O disco aguenta? Só olha: descobrir no meio da transcrição ou da montagem custa horas."""
    baixa = e_link(alvo) and entrada.ja_baixado(alvo.strip(), deps.pasta_entrada) is None
    transcrito = (Path(alvo) / "transcricao" / "palavras.json").is_file() if not e_link(alvo) else False
    if problema := preparar.falta_espaco_para(deps.pasta_entrada if baixa else deps.pasta_cortes, baixa, not transcrito):
        raise Parado(problema)


def _criar(video: Path, quadro: str, numero: int, convidado: str) -> Path:
    from esteira.episodio import criar_episodio

    return criar_episodio(video, quadro, numero, convidado)


def _transcrever(video: Path, pasta: Path, progresso: Callable[[float], None]) -> None:
    from esteira.transcrever import carregar_glossario, escolher_modos, transcrever

    glossario = caminhos.CONTEXTO / "glossario.md"
    nomes = carregar_glossario(glossario) if glossario.is_file() else []
    transcrever(video, pasta, nomes, modos=escolher_modos("auto"), idioma=config.atual().transcricao_idioma, progresso=progresso)


def _vozes(video: Path, pasta: Path, pessoas: int | None) -> None:
    from esteira.cli import _gravar_texto_com_falantes
    from esteira.vozes import separar_vozes

    separar_vozes(video, pasta, pessoas)
    _gravar_texto_com_falantes(pasta)


def _escutar(video: Path, inicio: float, fim: float) -> list[list[Palavra]]:
    from esteira.segunda_escuta import ouvir

    return ouvir(video, inicio, fim, fala.idioma())


def _planejar(pasta: Path, numeros: set[int]) -> dict[int, str]:
    from esteira.fluxo_planos import planejar_episodio

    return planejar_episodio(pasta, numeros, sem_vozes=True)


def _duvida_de_voz(pasta: Path):
    from esteira.quem_e_quem import procurar

    return procurar(pasta)


def _preparar(pasta: Path, numero: int) -> str:
    from esteira.cortar import preparar_episodio

    return preparar_episodio(pasta, {numero}).get(numero, "erro: corte não preparado")


def _montar(pasta: Path, numero: int) -> str:
    from esteira.montar import montar_episodio

    return montar_episodio(pasta, {numero}, aceita_sem_musica=True).get(numero, "erro: corte não montado")


def _refazer_video(pasta: Path, numero: int) -> str:
    """Monta por cima. Quem chama já guardou o corte de antes (ver `_remontar`)."""
    from esteira.montar import montar_episodio

    return montar_episodio(pasta, {numero}, forcar=True).get(numero, "erro: corte não montado")


def _montar_por_cima(pasta: Path, numero: int) -> str:
    """Como `_refazer_video`, mas sem trocar a música: se o arquivo dela sumiu, o corte sai sem."""
    from esteira.montar import montar_episodio

    return montar_episodio(pasta, {numero}, forcar=True, aceita_sem_musica=True).get(numero, "erro: corte não montado")


def _remontar(pasta: Path, numero: int, montar: Callable[[Path, int], str] = _montar_por_cima) -> str:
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

    return buscar_episodio(pasta, {numero}, pessoas, so_faltam=True).get(numero, "ok")


def _baixar_fotos(pasta: Path, numero: int, pessoas: list[str]) -> str:
    from esteira.fluxo_imagens import resumir_episodio, sugerir_episodio
    from esteira.servicos import PRAZO_DOS_DOWNLOADS, do_corte

    meus = do_corte(PRAZO_DOS_DOWNLOADS)
    resumo = resumir_episodio(pasta, {numero}, meus.commons, pessoas=pessoas)[2].get(numero, "ok")
    if resumo.startswith("erro"):
        return resumo
    return sugerir_episodio(pasta, {numero}, pessoas, meus.commons, meus.baixar).get(numero, "ok")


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


def _wikipedia(idioma: str, parametros: dict) -> dict:
    from esteira.servicos import Servico
    from esteira.wikimedia import consultar

    return consultar(parametros, Servico("a Wikipédia", f"https://{idioma}.wikipedia.org/w/api.php"))


def _capas(destino: Path) -> None:
    from esteira.capa import garantir

    garantir(destino)


def _revisao(pasta: Path) -> None:
    from esteira.revisao import escrever_revisao

    escrever_revisao(pasta)


@dataclass
class Dependencias:
    faltas: Callable[[], list[str]] = _faltas
    baixar: Callable[..., tuple[Path, entrada.Origem]] = entrada.baixar
    criar: Callable[[Path, str, int, str], Path] = _criar
    transcrever: Callable[[Path, Path, Callable[[float], None]], None] = _transcrever
    vozes: Callable[[Path, Path, int | None], None] = _vozes
    duvida_de_voz: Callable[[Path], object] = _duvida_de_voz
    escutar: Callable[[Path, float, float], list[list[Palavra]]] | None = _escutar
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
    wikipedia: nomes.Consulta = _wikipedia
    capas: Callable[[Path], object] | None = _capas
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
        self._vez = threading.RLock()  # vários cortes avisam ao mesmo tempo, e o arquivo é um só
        self.pasta: Path | None = None
        self._passo: tuple[str, float] | None = None
        self.dados: dict = {"versao": 1, "passo": "", "estado": FAZENDO, "mensagem": "", "opcoes": {}, "avisos": [], "cortes": {}}

    def abrir(self, pasta: Path) -> None:
        self.pasta = pasta
        anteriores = ler_andamento(pasta) or {}
        self.dados["opcoes"] = {**anteriores.get("opcoes", {}), **self.dados["opcoes"]}
        self.dados["tempos"] = dict(anteriores.get("tempos") or {})
        self.dados["avisos"] = []
        self.dados["pedido"] = os.environ.get(PEDIDO_DO_PAINEL, "")
        self.gravar()

    def _contar_o_tempo(self, chave: str) -> None:
        """Quanto cada passo levou, somado: mostra onde o tempo foi gasto. Quem retoma continua a conta."""
        antes, self._passo = self._passo, (chave, time.monotonic())
        if antes and self.pasta:
            tempos = self.dados.setdefault("tempos", {})
            tempos[antes[0]] = round(tempos.get(antes[0], 0.0) + self._passo[1] - antes[1], 1)

    def passo(self, chave: str, detalhe: str = "") -> None:
        self._contar_o_tempo(chave)
        self.dados.update(passo=chave, estado=FAZENDO, mensagem=PASSOS[chave] + (f": {detalhe}" if detalhe else ""))
        self._avisar(self.dados["mensagem"])
        self.gravar()

    def dizer(self, texto: str) -> None:
        """Só para quem acompanha: não é aviso, não pede nada."""
        self._avisar(texto)

    def aviso(self, texto: str) -> None:
        with self._vez:
            if texto not in self.dados["avisos"]:
                self.dados["avisos"].append(texto)
                self._avisar(f"Aviso: {texto}")
                self.gravar()

    def corte(self, corte: Corte, estado: str, avisos: list[str] | None = None) -> None:
        with self._vez:
            atual = self.dados["cortes"].setdefault(str(corte.numero), {"titulo": corte.titulo, "estado": estado, "avisos": []})
            atual.update(titulo=corte.titulo, estado=estado)
            atual["avisos"] += [a for a in avisos or [] if a not in atual["avisos"]]
            self.gravar()

    def trocar_avisos(self, corte: Corte, velhos: list[str], novos: list[str]) -> None:
        """Os avisos da montagem que foi descartada saem; entram os da que ficou."""
        with self._vez:
            atual = self.dados["cortes"].get(str(corte.numero))
            if atual is not None:
                atual["avisos"] = [a for a in atual["avisos"] if a not in velhos or a in novos]
        self.corte(corte, FAZENDO, novos)

    def conferencia(self, corte: Corte, relatorio: Relatorio) -> None:
        """`revisao`: por que a pessoa precisa rever o corte, numa frase; vazio se ele passou."""
        with self._vez:
            self.dados["cortes"][str(corte.numero)].update(
                conferencia="passou" if relatorio.aprovado else "não passou", revisao=relatorio.revisao)
            self.gravar()

    def fotos_para_depois(self, corte: Corte, quantas: int) -> None:
        """Fotos que faltam porque um serviço estava ocupado, e não porque não existe foto boa."""
        self.dados["cortes"][str(corte.numero)]["fotos_para_depois"] = quantas
        self.gravar()

    def fim(self, estado: str, mensagem: str) -> None:
        self._contar_o_tempo("")
        self._passo = None
        self.dados.update(estado=estado, mensagem=mensagem)
        self.gravar()

    def gravar(self) -> None:
        if self.pasta is None:
            return
        with self._vez:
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


def anotar_conferencia(pasta: Path, relatorio: Relatorio) -> None:
    """O corte mudou fora daqui (Refazer): o que o fazer.json dizia da conferência dele não vale mais."""
    dados = ler_andamento(pasta) or {}
    corte = (dados.get("cortes") or {}).get(str(relatorio.numero))
    if corte is None:
        return
    da_conferencia = tuple(f"{p}: " for p in ROTULOS.values())
    corte["avisos"] = [a for a in corte.get("avisos") or [] if not a.startswith(da_conferencia)] + relatorio.avisos
    corte.update(conferencia="passou" if relatorio.aprovado else "não passou", revisao=relatorio.revisao)
    destino = caminhos.garantir_escrita(Path(pasta) / ARQUIVO, base_extra=pasta)
    try:
        caminhos.gravar_atomico(destino, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    except PermissionError:
        pass  # aberto noutro programa: é só o andamento


# --- achar o vídeo e o episódio ---------------------------------------------------------------------------------


def e_link(alvo: str) -> bool:
    return bool(re.match(r"https?://", alvo.strip(), re.I))


def _sem_autorizacao(origem: entrada.Origem) -> str:
    linhas = [f"O vídeo é de um canal que você ainda não liberou: {origem.canal or 'canal desconhecido'}.",
              entrada.AVISO_DIREITOS,
              "Se o canal é seu, ou se você tem autorização, faça pelo painel: cole o link e clique em \"Sim, fazer os "
              f"cortes\". Para abrir o painel, rode: {preparar.comando('painel')}"]
    if origem.site.casefold() == "youtube" and origem.canal_id:
        linhas += ["", "Para não perguntar mais deste canal, ponha estas linhas no clipline.toml:", "",
                   "[automatico]", f'canais = ["{origem.canal_id}"]  # {origem.canal}']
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


def _abrir_episodio(video: Path, opcoes: Opcoes, deps: Dependencias, andamento: Andamento) -> Path:
    """A pasta do episódio deste vídeo: a que já existe ou uma nova, com o próximo número do quadro."""
    video = video.resolve()
    existentes = _episodios(deps.pasta_cortes)
    for pasta, dados in existentes:
        if str(video) in (dados.get("video"), dados.get("original")):
            return pasta
    quadro = _nome_de_pasta(opcoes.quadro or config.atual().auto_quadro)
    usados = [d["numero"] for _, d in existentes if d.get("quadro") == quadro and isinstance(d.get("numero"), int)]
    origem = entrada.ler_origem(video) or {}
    convidado = _nome_de_pasta(opcoes.convidado or str(origem.get("titulo") or "") or video.stem)
    andamento.passo("video", "conferir o formato do arquivo")
    return deps.criar(video, quadro, opcoes.numero or max(usados, default=0) + 1, convidado)


def _conferir_assunto(pasta: Path, opcoes: Opcoes) -> None:
    """Com os cortes já escolhidos, só vale o assunto com que eles foram pedidos: é o mesmo comando, rodado de novo."""
    if opcoes.sobre is None:
        return
    opcoes.sobre = assunto.limpar(opcoes.sobre)
    if len(opcoes.sobre) > assunto.LIMITE:
        raise Parado(f"O assunto precisa caber em {assunto.LIMITE} letras. Diga só do que você quer os cortes.")
    if not (pasta / "aprovados.json").is_file() or opcoes.mais:
        return
    if opcoes.sobre and opcoes.sobre != ((ler_andamento(pasta) or {}).get("opcoes") or {}).get("sobre"):
        raise Parado("Este episódio já tem os cortes escolhidos, e eles ficam como estão. O assunto só vale antes dessa "
                     "escolha.")
    opcoes.sobre = None


def _conferir_formato(pasta: Path, opcoes: Opcoes, andamento: Andamento) -> None:
    """Grava o tamanho dos cortes no fazer.json: é de lá que o planos e o preparar leem (tela.do_episodio). Um episódio que já
    começou segue no dele, mesmo que o canal mude depois."""
    anterior = ler_andamento(pasta)
    if not opcoes.formato:
        do_canal = tela.por_nome(config.atual().video_formato)
        if anterior is None and not do_canal.em_pe:
            andamento.dados["opcoes"]["formato"] = do_canal.nome
        return
    try:
        pedida = tela.por_nome(opcoes.formato)
    except ValueError as erro:
        raise Parado(f"{erro}.") from erro
    andamento.dados["opcoes"]["formato"] = opcoes.formato = pedida.nome
    prontos = [c.numero for c in ler_aprovados(pasta)
               if any((pasta_do_corte(pasta, c) / nome).is_file() for nome in (MONTAGEM, ENQUADRAMENTO))  # o tamanho já está gravado
               and tela.do_corte(pasta_do_corte(pasta, c)) != pedida] if (pasta / "aprovados.json").is_file() else []
    if prontos:
        andamento.dizer(f"O formato {pedida.nome} vale para os cortes novos. Os que já existem ficam como estão; para mudar um: "
                        f"esteira refazer \"{pasta}\" --numero {prontos[0]} --formato {pedida.nome}")


def _pedido_de_mais(pasta: Path, opcoes: Opcoes, anterior: dict | None) -> dict | None:
    """O que foi pedido além dos cortes que o episódio tem, novo ou de uma rodada que parou no meio."""
    if opcoes.mais:
        if not (pasta / "aprovados.json").is_file():
            raise Parado("Este episódio ainda não tem cortes. Rode sem --mais; para dizer quantos, use --quantos.")
        if opcoes.mais > mais_cortes.LIMITE:
            raise Parado(f"Peça até {mais_cortes.LIMITE} cortes por vez.")
    return mais_cortes.pedido(pasta, opcoes.mais, opcoes.sobre or "", anterior, PRONTO)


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
    mais: dict | None = None  # o pedido de mais cortes desta rodada (ver mais_cortes.py)
    nomes_certos: dict[int, list[nomes.Par]] = field(default_factory=dict)  # os trocados na legenda, por corte
    suspeitos: dict[int, list[str]] = field(default_factory=dict)  # os que ficam para a pessoa conferir
    da_montagem: dict[int, list[str]] = field(default_factory=dict)  # os alertas do vídeo que está na pasta, por corte

    def destino(self, corte: Corte) -> Path:
        return pasta_do_corte(self.pasta, corte)

    def fotos_liberadas(self) -> bool:
        """A pessoa autorizou baixar as fotos: para sempre, no clipline.toml, ou só nesta rodada."""
        return config.atual().auto_fotos_livres or self.opcoes.fotos_livres

    def pessoas(self) -> list[str]:
        """Sem glossário, a trava de pessoa real não tem lista: aí nenhuma imagem de IA é aceita (ver `_aceita_ia`)."""
        glossario = caminhos.CONTEXTO / "glossario.md"
        return pessoas_do_glossario(glossario) if glossario.is_file() else []

    def cortes_aprovados(self) -> list[Corte]:
        return ler_aprovados(self.pasta)

    def trocar_alertas(self, corte: Corte, alertas: list[str]) -> None:
        """Há um vídeo novo na pasta: os alertas da montagem anterior deixam de valer."""
        self.andamento.trocar_avisos(corte, self.da_montagem.get(corte.numero, []), alertas)
        self.da_montagem[corte.numero] = list(alertas)

    def marcar(self, corte: Corte, *nomes: str) -> None:
        autoria.registrar(self.destino(corte), *nomes, base=self.pasta)


def _transcricao(r: Rodada) -> None:
    if not (r.pasta / "transcricao" / "palavras.json").is_file():
        r.andamento.passo("transcricao", "é a parte mais demorada")
        from esteira.transcrever import de_dez_em_dez

        r.deps.transcrever(r.video, r.pasta, de_dez_em_dez(lambda n: r.andamento.passo("transcricao", f"{n}%")))
        if aviso := certeza.aviso(ler_palavras(r.pasta)):
            r.andamento.aviso(aviso)
    if not (r.pasta / "transcricao" / "vozes.json").is_file() and not (r.pasta / "aprovados.json").is_file():
        from esteira.vozes import ErroVozes

        r.andamento.passo("vozes")
        try:
            r.deps.vozes(r.video, r.pasta, r.opcoes.pessoas)
        except (ErroVozes, ImportError) as erro:
            r.andamento.aviso(f"{SEM_VOZES}. Motivo: {erro}")


def _ouvir_sons(r: Rodada) -> None:
    """Risada, aplauso e grito ajudam a escolher; sem eles, a escolha segue só pela fala."""
    if not config.atual().transcricao_sons:
        return
    from esteira import eventos
    from esteira.vozes import ErroVozes

    r.andamento.passo("cortes", "ouvindo risadas e aplausos")
    try:
        eventos.do_episodio(r.video, r.pasta)
    except (ErroVozes, ErroMidia, ImportError, OSError) as erro:
        r.andamento.aviso(f"Não ouvi risadas e aplausos, e a escolha seguiu só pela fala. Motivo: {erro}")


def _escolher_cortes(r: Rodada) -> None:
    if (r.pasta / "aprovados.json").is_file() and not (r.mais and not r.mais["escolhido"]):
        return
    ja = tuple(mais_cortes.existentes(r.pasta)) if r.mais else ()
    _ouvir_sons(r)
    r.andamento.passo("cortes")
    minimo, maximo = config.atual().duracao_minima, config.atual().duracao_maxima
    palavras = ler_palavras(r.pasta)
    if not palavras:
        raise Parado("A transcrição saiu vazia: não achei fala neste vídeo.")
    quantos = r.mais["quantos"] if r.mais else r.opcoes.quantos
    r.deps.resultados(r.pasta.parent, config.atual().auto_canais, r.deps.agora())
    sobre = (r.mais["sobre"] if r.mais else r.opcoes.sobre) or ""
    pedido = escolha_dos_cortes.Pedido(minimo, maximo, quantos, sobre, ja)
    pergunta = julgamento.pergunta_cortes(r.pasta, minimo, maximo, quantos, sobre=sobre, ja=ja)
    dados = r.motor.perguntar(r.pasta, pergunta, lambda d: escolha_dos_cortes.conferir(d, palavras, pedido))
    if r.mais:
        _somar_cortes(r, dados, palavras, pedido)
        return
    if escolha_dos_cortes.nada_achado(dados, pedido):
        raise Parado(f"{assunto.frase_do_que_faltou(assunto.faltaram(dados))} Nenhum corte foi feito. Peça outro assunto, ou "
                     "peça sem assunto (no terminal, --sobre \"\") para receber os melhores trechos.")
    escolhidos, _ = escolha_dos_cortes.montar(dados, palavras, pedido)
    for aviso in escolhidos.avisos:
        r.andamento.aviso(aviso)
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


def _somar_cortes(r: Rodada, dados: dict, palavras: list, pedido: escolha_dos_cortes.Pedido) -> None:
    """Os cortes novos entram no fim do aprovados.json e do candidatos.md; o que já estava neles não muda."""
    if escolha_dos_cortes.nada_achado(dados, pedido):
        r.andamento.aviso(f"{assunto.frase_do_que_faltou(assunto.faltaram(dados))} Os cortes que já existem não mudaram.")
    elif motivo := mais_cortes.nada_novo(dados):
        r.andamento.aviso(f"Não há mais trecho bom neste episódio: {motivo}")
    else:
        escolhidos, _ = escolha_dos_cortes.montar(dados, palavras, pedido)
        for aviso in escolhidos.avisos:
            r.andamento.aviso(aviso)
        aprovados = r.pasta / "aprovados.json"
        soma = mais_cortes.somar(json.loads(aprovados.read_text("utf-8")), escolhidos.cortes)
        candidatos = r.pasta / "candidatos.md"
        antes = candidatos.read_text("utf-8").rstrip() + "\n\n" if candidatos.is_file() else ""
        for arquivo, texto in ((candidatos, antes + julgamento.texto_dos_candidatos(escolhidos)),
                               (aprovados, json.dumps(soma, ensure_ascii=False, indent=2) + "\n")):
            caminhos.gravar_atomico(caminhos.garantir_escrita(arquivo, base_extra=r.pasta), texto, newline="\n")
        if len(escolhidos.cortes) < pedido.quantos:
            r.andamento.aviso(f"Foram pedidos {pedido.quantos} cortes a mais e entraram {len(escolhidos.cortes)}: os outros "
                              "trechos não eram bons o bastante (os motivos estão no candidatos.md)")
    r.mais["escolhido"] = True
    r.andamento.gravar()


def _perguntar_quem_fala(r: Rodada) -> None:
    """Uma vez por episódio, e só se a boca não decidiu. Sem resposta, vale o que a medida achou."""
    from esteira import quem_e_quem

    try:
        for frase in quem_e_quem.resolver(r, r.deps.duvida_de_voz):
            r.andamento.dizer(frase)
    except ERROS_DE_UM_CORTE as erro:
        r.andamento.aviso(f"Não deu para saber de quem é cada voz: {erro}. Confira se quem fala está na tela.")


def _escutar_corte(r: Rodada, corte: Corte) -> julgar_escuta.Trecho | None:
    """O que as escutas deste corte acharam. Fica guardado: responder à pergunta e rodar de novo não ouve outra vez."""
    trabalho, idioma = r.destino(corte) / TRABALHO, fala.idioma()
    trecho = escutas.ler(trabalho, corte, como_ouvidas(r.pasta), idioma)
    if trecho is None:
        base = escutas.palavras_perto(como_ouvidas(r.pasta), corte)
        trecho = escutas.juntar(corte, base, r.deps.escutar(r.video, corte.inicio, corte.fim), idioma)
        escutas.guardar(trabalho, trecho, r.pasta)
    return trecho


def _corrigir_fala(r: Rodada, corte: Corte, trecho: julgar_escuta.Trecho) -> None:
    """Pergunta o que a pessoa disse onde as escutas não combinam e guarda as correções, que entram na legenda."""
    dados = r.motor.perguntar(
        r.pasta, julgamento.pergunta_escuta(trecho), lambda d: julgar_escuta.decidir(d, trecho)[1])
    decisoes = julgar_escuta.decidir(dados, trecho)[0]
    with _GUARDAR:  # vários cortes respondem ao mesmo tempo, e o arquivo é um só
        correcoes.guardar(r.pasta, decisoes.correcoes)
    escutas.concluir(r.destino(corte) / TRABALHO, r.pasta)
    mudou = [c for c in decisoes.correcoes if c.era != c.ficou]
    for c in mudou:
        r.andamento.dizer(f"Corte {corte.numero}: {c.texto}")
    avisos = []
    if mudou:
        quantos = "1 ponto" if len(mudou) == 1 else f"{len(mudou)} pontos"
        avisos.append(f"a legenda foi corrigida em {quantos} depois de ouvir de novo")
    avisos += [f"confira esta correção, que muda o sentido: {c.texto}" for c in mudou if c.muda_sentido]
    r.andamento.corte(corte, FAZENDO, avisos + [f"ouça e confira a legenda: {d}" for d in decisoes.duvidas])


def _ouvir_de_novo(r: Rodada, cortes: list[Corte]) -> None:
    """Antes de preparar: ouve só os trechos escolhidos, de outros jeitos, e acerta a fala que a transcrição errou."""
    from esteira.segunda_escuta import SemEscuta

    novos = [c for c in cortes if not (r.destino(c) / MONTAGEM).is_file()
             and not escutas.concluida(r.destino(c) / TRABALHO, c)]
    if r.deps.escutar is None or not config.atual().legenda_segunda_escuta or not novos:
        return
    r.andamento.passo("ouvir")
    trechos: list[tuple[Corte, julgar_escuta.Trecho]] = []
    for posicao, c in enumerate(novos, 1):
        r.andamento.passo("ouvir", f"corte {posicao} de {len(novos)}")
        try:
            with fala.no_episodio(r.pasta):  # sem isto, o episódio em outra língua é ouvido na do canal
                trecho = _escutar_corte(r, c)
        except SemEscuta as erro:  # vale para todos; a conferência marca as palavras de certeza baixa
            r.andamento.aviso(f"{SEM_ESCUTA}. Motivo: {erro}")
            break
        except ERROS_DE_UM_CORTE as erro:
            r.andamento.corte(c, FAZENDO, [f"não deu para ouvir este corte de novo: {erro}"])
            continue
        if trecho.lugares:
            trechos.append((c, trecho))
        else:
            escutas.concluir(r.destino(c) / TRABALHO, r.pasta)
    _em_lote(r, [(c, lambda c=c, t=t: _corrigir_fala(r, c, t)) for c, t in trechos],
             "a legenda ficou só com a primeira escuta")


def _fala_nos_ganchos(r: Rodada, cortes: list[Corte]) -> list[Corte]:
    """O gancho vai escrito na tela, e foi escolhido antes de alguém saber que a fala estava errada."""
    corrigidas, novos = correcoes.ler(r.pasta), {}
    for c in cortes:
        if (r.destino(c) / MONTAGEM).is_file():
            continue
        do_corte = [x for x in corrigidas if c.inicio <= x.inicio < c.fim]
        gancho, no_gancho = correcoes.no_texto(c.gancho, do_corte)
        if gancho != c.gancho:
            if len(gancho) <= LIMITE_DO_GANCHO and not any(aspas in gancho for aspas in ASPAS_DUPLAS):
                novos[c.numero] = gancho
            else:
                no_gancho = [*no_gancho, *(x for x in do_corte if x.era != x.ficou and x not in no_gancho)][:1]
        _, no_titulo = correcoes.no_texto(c.titulo, do_corte)
        avisos = [f"o gancho “{c.gancho}” usa uma fala corrigida: {x.texto}" for x in no_gancho]
        avisos += [f"o título do corte usa uma fala corrigida: {x.texto}" for x in no_titulo]
        if avisos:
            r.andamento.corte(c, FAZENDO, avisos)
    _gravar_ganchos(r, novos)
    return [dataclasses.replace(c, gancho=novos.get(c.numero, c.gancho)) for c in cortes]


def _preparar_cortes(r: Rodada, cortes: list[Corte]) -> list[Corte]:
    """Enquadramento e receita de cada corte que ainda não tem; devolve os que podem seguir."""
    faltam = [c for c in cortes if not (r.destino(c) / MONTAGEM).is_file()]
    if faltam:
        r.andamento.passo("preparar")
    sem_planos = [c for c in faltam if not (r.destino(c) / ENQUADRAMENTO).is_file()]
    if sem_planos:
        _perguntar_quem_fala(r)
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
            with fala.no_episodio(r.pasta):  # cada tarefa roda numa thread sua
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


def _fontes_dos_nomes(r: Rodada) -> list[tuple[str, str]]:
    """Onde o canal já escreve nomes: (como chamar no aviso, texto)."""
    from esteira.transcrever import carregar_glossario

    glossario = caminhos.CONTEXTO / "glossario.md"
    escritos = [*carregar_glossario(glossario), *r.pessoas()] if glossario.is_file() else []
    episodio = json.loads((r.pasta / "episodio.json").read_text("utf-8"))
    origem = entrada.ler_origem(r.video) or {}
    titulo = f"{episodio.get('convidado') or ''} / {origem.get('titulo') or ''}"
    return [*(("o glossário", nome) for nome in escritos), ("o título do vídeo", titulo),
            ("a descrição do vídeo", str(origem.get("descricao") or ""))]


def _conferente_dos_nomes(r: Rodada, corte: Corte, receita: Receita) -> nomes.Conferente:
    destino, parado = r.destino(corte), ""
    if not config.atual().legenda_corrigir_nomes:
        parado = "para a esteira trocar sozinha, ligue [legenda] corrigir_nomes no clipline.toml"
    elif (destino / CORTE_MP4).is_file() or not autoria.e_nosso(destino, MONTAGEM):
        parado = "a legenda já estava pronta ou você mexeu nela: não troquei"
    return nomes.Conferente(receita.legenda, ler_palavras(r.pasta), _fontes_dos_nomes(r), fala.idioma(),
                            r.deps.wikipedia, parado)


def _corrigir_nomes(r: Rodada, corte: Corte, receita: Receita, decisoes: list[nomes.Decisao], dados: dict) -> list[nomes.Par]:
    """Põe o nome certo na legenda e separa os que a pessoa precisa conferir."""
    trocados = nomes.corrigir(r.destino(corte) / TRABALHO, receita, decisoes, base=r.pasta)
    if trocados:
        r.marcar(corte, MONTAGEM)
        r.nomes_certos[corte.numero] = trocados
    duvidas = [" ".join(n.split()) for n in dados.get("nomes_suspeitos") or [] if isinstance(n, str) and n.strip()]
    apontados = [d.par.ouvido for d in decisoes]
    duvidas = [d for d in duvidas if d.partition(":")[0].strip() not in apontados]  # o mesmo nome nas duas listas
    r.suspeitos[corte.numero] = [d.suspeita for d in decisoes if not d.vale] + duvidas
    avisos = [d.texto for d in decisoes if not d.vale or d.par in trocados]
    avisos += [f"nome para conferir na legenda: {d}" for d in duvidas]
    if avisos:
        r.andamento.corte(corte, FAZENDO, avisos)
    return trocados


def _nomes_nos_ganchos(r: Rodada, cortes: list[Corte]) -> None:
    """O texto de gancho do aprovados.json foi escrito antes de alguém saber que o nome estava errado."""
    novos: dict[int, str] = {}
    for c in cortes:
        for par in r.nomes_certos.get(c.numero, []):
            if nomes.trocar_no_texto(c.titulo, [par]) != c.titulo:
                r.andamento.corte(c, FAZENDO, [f"o título do corte ainda diz “{par.ouvido}”; o certo é “{par.certo}”"])
        certo = nomes.trocar_no_texto(c.gancho, r.nomes_certos.get(c.numero, []))
        if certo == c.gancho:
            continue
        if len(certo) > LIMITE_DO_GANCHO or any(aspas in certo for aspas in ASPAS_DUPLAS):
            r.andamento.corte(c, FAZENDO, [f"o texto de gancho ficou com o nome errado: “{c.gancho}”; confira"])
        else:
            novos[c.numero] = certo
    _gravar_ganchos(r, novos)


def _gravar_ganchos(r: Rodada, novos: dict[int, str]) -> None:
    if not novos:
        return
    arquivo = caminhos.garantir_escrita(r.pasta / "aprovados.json", base_extra=r.pasta)
    dados = json.loads(arquivo.read_text("utf-8"))
    for item in dados["cortes"]:
        if item["numero"] in novos:
            item["gancho"] = novos[item["numero"]]
    caminhos.gravar_atomico(arquivo, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")


def _imagens_e_textos(r: Rodada, corte: Corte) -> None:
    destino = r.destino(corte)
    falta_pedidos, falta_post = not (destino / MOMENTOS).is_file(), not (destino / "post.md").is_file()
    if not falta_pedidos and not falta_post:
        return
    receita = ler_receita(destino / TRABALHO)
    dados_do_corte = julgamento.DadosDoCorte(
        corte.numero, corte.titulo, (destino / TRABALHO / "legenda.srt").read_text("utf-8"), duracao_principal(receita),
        receita.musica, r.pessoas(), _aceita_ia(r), config.atual().auto_recomecos)
    conferente, antes = _conferente_dos_nomes(r, corte, receita), nomes.ja_trocados(destino / TRABALHO)
    dados = r.motor.perguntar(r.pasta, julgamento.pergunta_corte(dados_do_corte),
                              lambda d: julgamento.conferir_corte(d, dados_do_corte, antes + conferente.trocas(d)))
    if dados_do_corte.recomecos:
        recomecos.guardar(destino / TRABALHO, dados, r.pasta)  # com as palavras da transcrição, antes de acertar os nomes
    trocados = _corrigir_nomes(r, corte, receita, conferente.decidir(dados), dados)
    dados = julgamento.com_nomes_certos(dados, antes + trocados)
    if falta_pedidos:
        gravar_pedidos(destino / TRABALHO, julgamento.montar_momentos(dados))
        r.marcar(corte, MOMENTOS)
    if falta_post:
        textos = julgamento.montar_textos(dados, dados_do_corte.credito)
        caminhos.gravar_atomico(caminhos.garantir_escrita(destino / "post.md", base_extra=r.pasta),
                                julgamento.texto_do_post(textos, receita.musica), newline="\n")
        r.marcar(corte, "post.md")
        avisos = atualizar_creditos(destino, corte.numero, no_corte(destino), r.pasta)  # o vídeo pode já estar montado
        _, conferir = conferir_post_do_corte(destino, dados_do_corte.credito)
        if avisos or conferir:
            r.andamento.corte(corte, FAZENDO, avisos + [f"texto para conferir: {a}" for a in conferir])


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
    if not any(falta_buscar(m) for m in momentos):
        return
    resultado = r.deps.buscar(r.pasta, corte.numero, r.pessoas())
    if resultado.startswith("erro"):
        raise ErroBusca(resultado.removeprefix("erro: "))
    momentos = ler_pedidos(trabalho)
    for m in momentos:
        if falta_buscar(m) and not m.pendente:
            m.descartar, m.motivo = True, m.motivo or "nenhuma foto livre encontrada"
    gravar_pedidos(trabalho, momentos)
    r.marcar(corte, MOMENTOS)


def _escolher_fotos(r: Rodada, corte: Corte) -> None:
    trabalho = r.destino(corte) / TRABALHO
    momentos = ler_pedidos(trabalho)
    posicoes = julgamento.fotos_por_escolher(momentos)
    if not posicoes:
        return
    folhas = {p: trabalho / "candidatas" / f"{corte.numero:02d}-{p}.jpg" for p in posicoes}
    segunda = r.fotos_liberadas()  # sem o ok da pessoa é só uma proposta, e outra procura pode ser trabalho jogado fora
    pergunta = julgamento.pergunta_fotos(corte.numero, corte.titulo, momentos, folhas, segunda=segunda,
                                          tela=tela.do_corte(r.destino(corte)))
    dados = r.motor.perguntar(r.pasta, pergunta, lambda d: julgamento.conferir_fotos(d, momentos))
    gravar_pedidos(trabalho, julgamento.aplicar_fotos(dados, momentos, segunda))
    r.marcar(corte, MOMENTOS)


def _olhar_quadros(r: Rodada, corte: Corte) -> None:
    """O último olhar da busca conferida: as fotos escolhidas já como vão aparecer na tela."""
    trabalho = r.destino(corte) / TRABALHO
    momentos = ler_pedidos(trabalho)
    ativos = escolha.por_olhar(momentos)
    if not ativos:
        return
    folhas = montar_ultimo_olhar(r.destino(corte), corte.numero, ativos)
    pergunta = julgamento.pergunta_quadros(corte.numero, corte.titulo, momentos, folhas, tela=tela.do_corte(r.destino(corte)))
    dados = r.motor.perguntar(r.pasta, pergunta, lambda d: escolha.conferir_quadros(d, ativos))
    escolha.aplicar_quadros(dados, ativos)
    gravar_pedidos(trabalho, momentos)
    r.marcar(corte, MOMENTOS)


def fotos_por_baixar(destino: Path) -> list[Momento]:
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
    if not r.fotos_liberadas():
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


def _avisar_fotos_para_depois(r: Rodada, corte: Corte) -> None:
    """O corte sai mesmo assim; rodar o `fazer` de novo procura só o que ficou faltando."""
    trabalho, pendentes = r.destino(corte) / TRABALHO, []
    if (trabalho / PEDIDOS).is_file():
        pendentes = [m.pendente for m in ler_pedidos(trabalho) if falta_buscar(m)]
        if config.atual().auto_fotos_livres:
            pendentes += ["o download não terminou" for _ in fotos_por_baixar(r.destino(corte))]
    if pendentes:
        quantas = "1 foto ficou" if len(pendentes) == 1 else f"{len(pendentes)} fotos ficaram"
        motivo = next((p for p in pendentes if p), "a busca não terminou")
        r.andamento.corte(corte, FAZENDO, [f"{quantas} para depois: {motivo}. Rode de novo para completar"])
    r.andamento.fotos_para_depois(corte, len(pendentes))


def completar_imagens(r: Rodada, corte: Corte) -> None:
    """Busca, escolha e download das fotos que faltam num corte só (o `refazer` usa depois de trocar uma busca)."""
    _buscar_fotos(r, corte)
    _escolher_fotos(r, corte)
    if config.atual().imagens_busca == "conferida":
        if _tem_busca_nova(r, corte):
            _buscar_fotos(r, corte)
            _escolher_fotos(r, corte)
        _olhar_quadros(r, corte)
    _avisar_do_que_saiu(r, corte)
    _trazer_fotos(r, corte)
    if any(m.pendente and falta_buscar(m) for m in ler_pedidos(r.destino(corte) / TRABALHO)):
        r.andamento.corte(corte, FAZENDO, [FOTO_PARA_DEPOIS])


def _achar_fotos(r: Rodada, cortes: list[Corte]) -> None:
    for c in cortes:
        try:
            _buscar_fotos(r, c)
        except ERROS_DE_UM_CORTE as erro:
            r.andamento.corte(c, FAZENDO, [f"fotos não encontradas: {erro}"])
    _em_lote(r, [(c, lambda c=c: _escolher_fotos(r, c)) for c in cortes], "fotos não escolhidas")


def _avisar_do_que_saiu(r: Rodada, corte: Corte) -> None:
    """Na busca conferida, o nome que a transcrição errou e o motivo de cada momento ter ficado sem foto."""
    momentos = ler_pedidos(r.destino(corte) / TRABALHO)
    avisos = [m.aviso for m in momentos if m.aviso and not m.descartar]
    avisos += [f"{tempo_texto(m.inicio)} {m.nome}: {m.motivo}" for m in momentos
               if m.descartar and m.motivo.startswith(escolha.SEM_IMAGEM)]
    r.andamento.corte(corte, FAZENDO, avisos)


def _tem_busca_nova(r: Rodada, corte: Corte) -> bool:
    return any(falta_buscar(m) and m.rodada for m in ler_pedidos(r.destino(corte) / TRABALHO))


def _imagens(r: Rodada, cortes: list[Corte]) -> None:
    r.andamento.passo("imagens")
    _em_lote(r, [(c, lambda c=c: _imagens_e_textos(r, c)) for c in cortes], "ficou sem imagens e textos automáticos")
    juntar_nomes_suspeitos(r.pasta, {n: lista for n, lista in r.suspeitos.items() if lista})
    _nomes_nos_ganchos(r, cortes)
    for c in cortes:
        _tirar_recomecos(r, c)
    nossos = [c for c in cortes if autoria.e_nosso(r.destino(c), MOMENTOS)]  # os que a pessoa mudou ficam como estão
    conferida = config.atual().imagens_busca == "conferida"
    _achar_fotos(r, nossos)
    if conferida:
        # O que não serviu é procurado mais uma vez, com termos novos.
        _achar_fotos(r, [c for c in nossos if _tem_busca_nova(r, c)])
        if r.fotos_liberadas():  # sem o ok, o último olhar espera por ele: a pessoa pode não querer as fotos
            _em_lote(r, [(c, lambda c=c: _olhar_quadros(r, c)) for c in nossos], "as fotos não passaram pelo último olhar")
            # Sem o último olhar, a foto não é baixada.
            nossos = [c for c in nossos if not escolha.por_olhar(ler_pedidos(r.destino(c) / TRABALHO))]
        for c in nossos:
            _avisar_do_que_saiu(r, c)
    for c in nossos:
        for trazer, perda in ((_trazer_fotos, "fotos não baixadas"), (_gerar_ia, "imagem de IA não gerada")):
            try:
                trazer(r, c)
            except ERROS_DE_UM_CORTE as erro:
                r.andamento.corte(c, FAZENDO, [f"{perda}: {erro}"])
        _avisar_fotos_para_depois(r, c)


def separar_capas(r: Rodada, corte: Corte) -> None:
    """Três quadros bons para a pessoa escolher a capa. Sem eles, o corte continua pronto."""
    if r.deps.capas is None:
        return
    try:
        r.deps.capas(r.destino(corte))
    except (*ERROS_DE_UM_CORTE, ImportError) as erro:
        r.andamento.corte(corte, FAZENDO, [f"não separei quadros para a capa: {erro}"])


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
            r.trocar_alertas(c, _alertas(resultado))
        if r.deps.conferir is not None:
            r.andamento.passo("conferir", f"corte {posicao} de {len(cortes)}")
            try:
                relatorio = conferir_e_consertar(r, c)
                r.andamento.corte(c, FAZENDO, relatorio.avisos)
                r.andamento.conferencia(c, relatorio)
            except ERROS_DE_UM_CORTE as erro:
                r.andamento.corte(c, FAZENDO, [f"não deu para conferir: {erro}"])
        separar_capas(r, c)
        r.andamento.corte(c, PRONTO)


def _olhar_cortes(r: Rodada, cortes: list[Corte]) -> None:
    """O agente vê cada corte pronto, tira a imagem que não combina com a fala e aponta o que está errado (ver `olhar.py`).
    O corte que mudou por causa disso é visto mais uma vez."""
    from esteira import olhar

    if not olhar.ligado(r):
        return
    mudaram = _ver_e_consertar(r, {c.numero for c in cortes})
    if mudaram:
        _ver_e_consertar(r, mudaram)


def _ver_e_consertar(r: Rodada, numeros: set[int]) -> set[int]:
    """As perguntas vão juntas; montar de novo, um corte por vez. Devolve os que o agente precisa ver de novo."""
    from esteira import olhar

    vivos = [c for c in r.cortes_aprovados() if c.numero in numeros and (r.destino(c) / CORTE_MP4).is_file()
             and montagem_desatualizada(r.destino(c)) is False and autoria.por_que_nao_refazer(r.destino(c), c.numero) is None]
    novos = [c for c in vivos if olhar.falta_olhar(r.destino(c))]
    if not novos:
        return set()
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
            r.andamento.corte(c, PRONTO, [f"não deu para terminar o último olhar: {erro}"])
    return {c.numero for c in novos if c.numero in vistos and olhar.falta_olhar(r.destino(c))}


def _rodar(r: Rodada) -> Resultado:
    for nome in versao_anterior.recuperar(r.pasta):
        r.andamento.dizer(f"O conserto de {nome} parou no meio da outra vez: voltei ao vídeo de antes")
    _transcricao(r)
    _escolher_cortes(r)
    todos = ler_aprovados(r.pasta)
    # Corte que já tem vídeo e não veio do automático é trabalho da pessoa: nem os arquivos que faltam são criados.
    cortes = [c for c in todos if not (r.destino(c) / CORTE_MP4).is_file() or autoria.ler(r.destino(c)) is not None]
    for c in todos:
        r.andamento.corte(c, FAZENDO if c in cortes else PRONTO, [] if c in cortes else ["já existia: não mexi"])
    _ouvir_de_novo(r, cortes)
    if r.pedidos:
        raise r.pedidos[0]
    cortes = _preparar_cortes(r, _fala_nos_ganchos(r, cortes))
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
    rever = [c["revisao"] for c in r.andamento.dados["cortes"].values() if c["estado"] == PRONTO and c.get("revisao")]
    prontos, erros = estados.count(PRONTO) - len(rever), estados.count(ERRO)
    mensagem = f"{prontos} {'corte pronto' if prontos == 1 else 'cortes prontos'} para você ver no painel"
    if rever:
        mensagem = f"{mensagem}; {len(rever)}" if prontos else f"{len(rever)} {'corte' if len(rever) == 1 else 'cortes'}"
        mensagem += f" precisa de revisão: {rever[0]}" if len(rever) == 1 else " precisam de revisão (o motivo está em cada um)"
    mensagem += f"; {erros} com erro" if erros else ""
    depois = sum(c.get("fotos_para_depois", 0) for c in r.andamento.dados["cortes"].values())
    mensagem += f"; {depois} {'foto ficou' if depois == 1 else 'fotos ficaram'} para depois, rode de novo para completar" if depois else ""
    if not r.fotos_liberadas() and (esperam := fotos_esperando(r.pasta)):
        mensagem += f"; {'1 foto espera' if esperam == 1 else f'{esperam} fotos esperam'} o seu ok: “Colocar nos cortes”, no painel"
    return Resultado(PRONTO if prontos or rever else ERRO, mensagem, r.pasta)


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
            resolver = "preparar" if any(diagnostico.COM_O_PREPARAR in f for f in faltas) else "doctor"
            raise Parado(f"{FALTA_PREPARAR}:\n- " + "\n- ".join(faltas) + "\nPara resolver, rode: " + preparar.comando(resolver))
        _exigir_espaco(alvo, deps)
        andamento.dizer(FOTOS_LIBERADAS if config.atual().auto_fotos_livres or opcoes.fotos_livres else FOTOS_ESPERAM)
        pasta = Path(alvo)
        if e_link(alvo) or not pasta.is_dir():
            andamento.passo("video")
            video = _baixar(alvo.strip(), deps) if e_link(alvo) else pasta
            if not video.is_file():
                raise Parado(f"Não achei o vídeo: {video}")
            pasta = _abrir_episodio(video, opcoes, deps, andamento)
        elif not (pasta / "episodio.json").is_file():
            raise Parado(f"Esta pasta não é um episódio do clipline: {pasta}")
        pasta = pasta.resolve()
        video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
        with trava(caminhos.garantir_escrita(pasta / TRAVA, base_extra=deps.pasta_cortes), IDADE_DA_TRAVA):
            _conferir_assunto(pasta, opcoes)
            andamento.dados["opcoes"][mais_cortes.OPCAO] = mais = _pedido_de_mais(pasta, opcoes, ler_andamento(pasta))
            if opcoes.quantos:
                andamento.dados["opcoes"]["quantos"] = opcoes.quantos
            if opcoes.sobre is not None and not mais:
                andamento.dados["opcoes"]["sobre"] = opcoes.sobre
            if opcoes.estilo:  # quem prepara o corte lê daqui (aparencia.do_episodio); o corte que já tem a dele não muda
                if opcoes.estilo not in aparencia.ESTILOS:
                    raise Parado(f"Não existe o estilo {opcoes.estilo}. Use um destes: {', '.join(aparencia.ESTILOS)}.")
                andamento.dados["opcoes"]["estilo"] = opcoes.estilo
            _conferir_formato(pasta, opcoes, andamento)
            andamento.abrir(pasta)
            if not mais:
                del andamento.dados["opcoes"][mais_cortes.OPCAO]
            for motivo in json.loads((pasta / "episodio.json").read_text("utf-8")).get("ajustes_da_fonte") or []:
                andamento.dizer(f"Usei uma cópia ajustada do arquivo: {motivo}")
            if sem_musicas := preparar.aviso_de_musicas(deps.pasta_musicas):
                andamento.aviso(sem_musicas)
            opcoes.quantos = andamento.dados["opcoes"].get("quantos")  # rodar de novo sem a opção não muda a pergunta
            opcoes.sobre = andamento.dados["opcoes"].get("sobre")
            rodada = Rodada(pasta, video, motor, deps, andamento, opcoes, pedidos, mais)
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
        resultado = Resultado(ESPERANDO, motores.quantas_esperam(pedidos), r.pasta, pedidos=pedidos)
    r.andamento.dados["perguntas"] = [p.chave for p in resultado.pedidos]
    r.andamento.fim(resultado.estado, resultado.mensagem)
    return resultado


def _falha(erro: Exception, pasta: Path | None) -> Resultado:
    from esteira.publicar.fila import Ocupado

    if isinstance(erro, Parado):
        return Resultado(PARADO, str(erro), pasta)
    if isinstance(erro, Ocupado):
        return Resultado(PARADO, OUTRA_JANELA, None)
    if isinstance(erro, motores.ErroAgente | entrada.ErroEntrada | ErroMidia | caminhos.EscritaProibida):
        return Resultado(ERRO, str(erro), pasta)
    return Resultado(ERRO, f"{type(erro).__name__}: {erro}", pasta)
