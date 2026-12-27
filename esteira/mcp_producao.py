"""As ferramentas do servidor MCP que levam um vídeo até os cortes prontos: `fazer`, `andamento`, `ler_pergunta`,
`responder`, `refazer`, `traduzir`, `kit`, `procurar`, `pacote` e `ver_corte`.

Com elas a conversa inteira cabe num aplicativo sem terminal: o agente pede, acompanha, vê as folhas de fotos e de
quadros (elas chegam como imagem) e responde. Quem julga é o próprio agente da conversa (motor `sessao`).

O trabalho demorado roda num processo à parte, um por vez, porque transcrever leva muito mais do que um aplicativo
espera por uma resposta. A trava é a mesma do resto do servidor: a linha de comando é montada aqui, com o valor sempre
colado na opção (`--quadro=...`) e sem nenhum caminho para `--confirmar`, `--forcar` ou `--fotos-livres`.
"""

import io
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from esteira import caminhos, conferencia, motor
from esteira.aparencia import ESTILOS, TAMANHO_MAXIMO, TAMANHO_MINIMO
from esteira.cartao import GANCHO_MAXIMO
from esteira.cortar import CORTE_MP4, TRABALHO
from esteira.estudio.projeto import ARQUIVO as ARQUIVO_DO_PROJETO
from esteira.fazer import ERRO, ESPERANDO, FAZENDO, PASSOS, PRONTO, e_link, ler_andamento
from esteira.imagens_no_video import no_corte
from esteira.mcp_base import ErroFerramenta, dados, protegida
from esteira.musica import CLIMAS_VALIDOS
from esteira.olhar import desenhar_folha, escolher_quadros
from esteira.painel.estudio import PASSO as PASSO_DO_ESTUDIO
from esteira.painel.producao import BAIXANDO, ambiente_do_processo, executar_no_computador, frase_do_erro, ler_saida
from esteira.receita import duracao_principal, ler_receita
from esteira.tela import FORMATOS

VIDEOS = (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".ts")
ESPERA = 40.0  # segundos que uma chamada pode segurar: o Codex desiste em 60
ESPERA_MAXIMA = 170.0
PRAZO_DE_ABRIR, PRAZO_DA_FERRAMENTA = 60, 1800  # segundos, no config.toml do Codex
NOME_DE_PERGUNTA = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
LIMITE_DAS_IMAGENS = 640_000  # bytes por resposta: em base64 cabe no 1 MB que os aplicativos aceitam
LADO_MAXIMO = 1600
ALTURAS = "; ".join(f"em {t.nome}, de {t.altura_minima} a {t.altura_maxima}" for t in FORMATOS.values())
QUE_FAZER = {
    FAZENDO: "Ainda trabalhando. Chame andamento de novo; o que já ficou pronto está guardado.",
    ESPERANDO: "Leia cada uma das perguntas com ler_pergunta e responda com responder. O trabalho continua sozinho depois da última.",
    PRONTO: "Pronto. Use ver_corte para olhar cada corte e diga ao dono onde estão os vídeos. Aprovar e publicar é com ele, no painel.",
}
DO_ESTUDIO = {
    "previa": "A prévia está pronta. Olhe com ver_video, ajuste com mudar_video se precisar, e termine com exportar_video.",
    PRONTO: "O vídeo final está pronto e conferido. Diga à pessoa onde ele está. Publicar é com ela.",
}

Alvo = Annotated[str, Field(description=(
    "Link do vídeo, caminho de um arquivo de vídeo neste computador, ou o nome de um episódio já começado, para continuar."))]
Pergunta = Annotated[str, Field(description="O nome da pergunta, como veio em andamento (ex.: \"cortes\", \"01-fotos\").")]


class Ocupado(Exception):
    pass


class Trabalhos:
    """Um `clipline ...` por vez, num processo à parte. O resultado é o JSON que o comando imprime no fim."""

    def __init__(self, executar: Callable = executar_no_computador) -> None:
        self._executar = executar
        self._mudou = threading.Condition()
        self._parar = threading.Event()
        self._argumentos: list[str] = []
        self._estado, self._mensagem = "", ""
        self._resultado: dict | None = None

    @property
    def argumentos(self) -> list[str]:
        return list(self._argumentos)

    def comecar(self, argumentos: list[str]) -> None:
        with self._mudou:
            if self._estado == FAZENDO:
                raise Ocupado("Já há um trabalho em andamento. Veja com andamento e espere terminar.")
            self._argumentos, self._estado, self._mensagem, self._resultado = list(argumentos), FAZENDO, "Começando", None
            self._parar.clear()
        threading.Thread(target=self._rodar, args=(list(argumentos),), name="clipline-mcp", daemon=True).start()

    def _rodar(self, argumentos: list[str]) -> None:
        linhas: list[str] = []

        def ouvir(linha: str) -> None:
            linhas.append(linha)
            baixado = BAIXANDO.search(linha)
            if baixado:
                self._dizer(f"{PASSOS['video']}: {float(baixado.group(1)):.0f}%")
            elif linha.startswith(tuple(PASSOS.values())) or PASSO_DO_ESTUDIO.match(linha):
                self._dizer(linha.strip())

        try:
            self._executar(argumentos, ouvir, self._parar, ambiente_do_processo("mcp"))
            fim = ler_saida(linhas) or {"estado": ERRO, "mensagem": frase_do_erro(linhas)}
        except Exception as erro:  # fronteira da thread: o agente lê a frase em andamento
            fim = {"estado": ERRO, "mensagem": f"{type(erro).__name__}: {erro}"}
        with self._mudou:
            self._resultado, self._estado, self._mensagem = fim, fim["estado"], str(fim.get("mensagem") or "")
            self._mudou.notify_all()

    def _dizer(self, texto: str) -> None:
        with self._mudou:
            self._mensagem = texto

    def esperar(self, segundos: float) -> dict:
        """O estado de agora ou o de quando terminar, o que vier primeiro dentro do prazo."""
        with self._mudou:
            self._mudou.wait_for(lambda: self._estado != FAZENDO, timeout=max(0.0, segundos))
            return {**(self._resultado or {}), "estado": self._estado, "mensagem": self._mensagem}

    def parar(self, prazo: float = 10.0) -> None:
        """Encerra o processo e espera ele sair. O que já ficou pronto está no disco: `fazer` de novo continua dali."""
        self._parar.set()
        self.esperar(prazo)


def imagens_para_conversa(arquivos: list[Path], limite: int = LIMITE_DAS_IMAGENS) -> list[bytes]:
    """As folhas em JPEG, menores se for preciso para caberem juntas numa resposta."""
    from PIL import Image

    for lado, qualidade in ((LADO_MAXIMO, 85), (1400, 75), (1200, 65), (960, 60), (720, 50)):
        prontas = []
        for arquivo in arquivos:
            with Image.open(arquivo) as aberta:
                imagem = aberta.convert("RGB")
            imagem.thumbnail((lado, lado))
            saida = io.BytesIO()
            imagem.save(saida, "JPEG", quality=qualidade)
            prontas.append(saida.getvalue())
        if sum(map(len, prontas)) <= limite:
            break
    return prontas


class Producao:
    """Métodos de `Ferramentas` (mcp_servidor.py), que dá `_pasta`, `_corte`, `cortes` e `trabalhos`."""

    def _alvo(self, alvo: str) -> str:
        alvo = (alvo or "").strip().strip('"')
        if e_link(alvo):
            return alvo
        if (Path(self.cortes) / alvo / "episodio.json").is_file() and not any(c in alvo for c in "/\\:"):
            return str(self._pasta(alvo))
        arquivo = Path(alvo)
        if not (arquivo.is_absolute() and arquivo.suffix.lower() in VIDEOS and arquivo.is_file()):
            raise ErroFerramenta("não achei esse vídeo. Mande o link, o caminho completo de um arquivo de vídeo ou o nome de um "
                             "episódio (listar_episodios)")
        return str(arquivo)

    def _comecar(self, argumentos: list[str]) -> dict:
        try:
            self.trabalhos.comecar(argumentos)
        except Ocupado as erro:
            raise ErroFerramenta(str(erro)) from None
        return self._como_esta(ESPERA)

    def _perguntas(self, visto: dict) -> list[str]:
        return [Path(p["pedido"]).name.removesuffix(".pedido.md") for p in visto.get("perguntas") or []]

    def _como_esta(self, segundos: float) -> dict:
        visto = self.trabalhos.esperar(segundos)
        resposta: dict[str, Any] = {"estado": visto["estado"], "mensagem": visto["mensagem"]}
        if visto.get("pasta"):
            resposta["episodio"] = Path(visto["pasta"]).name
        if visto["estado"] == ESPERANDO:
            resposta["perguntas"] = self._perguntas(visto)
        for campo in ("cortes", "arquivos", "avisos"):
            if visto.get(campo):
                resposta[campo] = visto[campo]
        if visto.get("projeto"):
            resposta |= {c: visto[c] for c in ("projeto", "arquivo", "segundos", "origem", "creditos", "achados") if visto.get(c)}
        guia = QUE_FAZER | DO_ESTUDIO if visto.get("projeto") else QUE_FAZER
        resposta["proximo"] = guia.get(visto["estado"], "Leia a mensagem: ela diz o que falta e de quem é a decisão.")
        return resposta

    @protegida
    def fazer(
        self,
        alvo: Alvo,
        quantos: Annotated[int | None, Field(description="Quantos cortes, no máximo. Vazio: os que forem bons.", ge=1, le=20)] = None,
        convidado: Annotated[str, Field(description="Nome do convidado, para a pasta do episódio.")] = "",
        quadro: Annotated[str, Field(description="Nome do quadro ou do podcast.")] = "",
        sobre: Annotated[str, Field(description="Só trechos sobre isto, nas palavras da pessoa: \"impostos e pão\".")] = "",
        mais: Annotated[int | None, Field(
            description="Num episódio que já tem cortes: quantos fazer além deles, que não mudam.", ge=1, le=20)] = None,
        estilo: Annotated[str, Field(
            description="Aparência dos cortes: impacto, podcast, sobrio, gigante, karaoke ou placa. Vazio: a do canal.")] = "",
        formato: Annotated[str, Field(
            description="9:16 (em pé), 16:9 (deitado), 1:1 (quadrado) ou 4:5. Só quando a pessoa pedir. Vazio: o do canal.")] = "",
    ) -> dict:
        """Do vídeo aos cortes prontos: transcreve, escolhe os trechos, enquadra, legenda, monta e confere. Começa (ou
        continua) o trabalho e volta logo; acompanhe com andamento. Baixa só de canal que o dono liberou no clipline.toml."""
        argumentos = ["fazer", self._alvo(alvo), "--motor=sessao", "--json"]
        if quantos and mais:
            raise ErroFerramenta("use quantos num episódio novo, ou mais num que já tem cortes")
        argumentos += [f"--{nome}={int(valor)}" for nome, valor in (("quantos", quantos), ("mais", mais)) if valor]
        argumentos += [f"--{nome}={valor.strip()}" for nome, valor in (
            ("convidado", convidado), ("quadro", quadro), ("sobre", sobre), ("estilo", estilo), ("formato", formato)) if valor.strip()]
        return self._comecar(argumentos)

    @protegida
    def andamento(
        self,
        episodio: Annotated[str, Field(description="Só para ver um episódio que não é o que está sendo feito agora.")] = "",
        esperar: Annotated[float, Field(
            description="Segundos para esperar uma novidade antes de responder. Acima de 50, o Codex pode desistir antes.",
            ge=0, le=ESPERA_MAXIMA)] = ESPERA,
    ) -> dict:
        """Como está o trabalho: o passo, o que falta responder ou o que ficou pronto. Pode segurar a resposta alguns segundos."""
        if self.trabalhos.argumentos and not episodio:
            return self._como_esta(min(float(esperar), ESPERA_MAXIMA))
        if not episodio:
            return {"estado": "parado", "mensagem": "Nada em andamento.", "proximo": "Comece com fazer."}
        visto = ler_andamento(self._pasta(episodio))
        if visto is None:
            raise ErroFerramenta("este episódio não foi feito pelo fazer: veja status")
        resposta = {c: visto[c] for c in ("estado", "mensagem", "cortes", "avisos", "atualizado") if visto.get(c)}
        if visto.get("estado") == ESPERANDO:
            resposta["perguntas"] = visto.get("perguntas") or []
        return resposta

    def _pasta_da_pergunta(self, nome: str) -> Path:
        """Um episódio ou, com o mesmo nome dado em andamento, um vídeo do Estúdio."""
        from esteira.estudio import projeto as projetos

        try:
            return self._pasta(nome)
        except ErroFerramenta:
            try:
                return projetos.achar(nome).pasta
            except projetos.ErroProjeto:
                pass
            raise

    def _arquivos_da_pergunta(self, episodio: str, pergunta: str) -> tuple[Path, Path]:
        nome = (pergunta or "").strip().removesuffix(".pedido.md")
        if not NOME_DE_PERGUNTA.fullmatch(nome):
            raise ErroFerramenta("pergunta inválida: use o nome que veio em andamento")
        pasta = self._pasta_da_pergunta(episodio) / motor.PASTA
        pedido = pasta / f"{nome}.pedido.md"
        if not pedido.is_file():
            raise ErroFerramenta(f"não há pergunta {nome} neste episódio: veja andamento")
        return pedido, pasta / f"{nome}.resposta.json"

    @protegida
    def ler_pergunta(self, episodio: Annotated[str, Field(description="O episódio, como veio em andamento.")], pergunta: Pergunta) -> list:
        """Uma pergunta que o trabalho espera: a tarefa, os dados e o formato da resposta. As folhas de fotos e de quadros vêm
        junto, como imagem: olhe antes de responder."""
        pedido, _ = self._arquivos_da_pergunta(episodio, pergunta)
        return [pedido.read_text("utf-8"), *imagens_para_conversa(motor.imagens_do_pedido(pedido))]

    @protegida
    def responder(
        self,
        episodio: Annotated[str, Field(description="O episódio, como veio em andamento.")],
        pergunta: Pergunta,
        resposta: Annotated[dict[str, Any], Field(description="O objeto JSON no formato que a pergunta pede.")],
    ) -> dict:
        """Guarda a resposta de uma pergunta. Depois da última, o trabalho continua sozinho. Resposta fora do formato volta a
        aparecer em andamento, com o motivo no começo do texto da pergunta."""
        pedido, arquivo = self._arquivos_da_pergunta(episodio, pergunta)
        texto = json.dumps(resposta, ensure_ascii=False, indent=2) + "\n"
        pasta = pedido.parent
        do_estudio = (pasta.parent / ARQUIVO_DO_PROJETO).is_file()
        destino = caminhos.garantir_escrita(arquivo, base_extra=pasta.parent) if do_estudio else self._escrita(arquivo)
        caminhos.gravar_atomico(destino, texto, newline="\n")
        do_trabalho = self.trabalhos.esperar(0) if self.trabalhos.argumentos else {}
        if do_trabalho.get("estado") == FAZENDO:
            return {"guardada": True, "mensagem": "Guardada. Há outro trabalho em andamento; esta entra quando ele terminar."}
        nomes = self._perguntas(do_trabalho)
        deste = bool(nomes) and pedido.name.removesuffix(".pedido.md") in nomes and self._e_deste(do_trabalho, pasta.parent)
        if not deste:  # o servidor reabriu no meio: quem sabe o que falta é o fazer.json
            nomes = (ler_andamento(pasta.parent) or {}).get("perguntas") or []
        faltam = [n for n in nomes if NOME_DE_PERGUNTA.fullmatch(n) and not (pasta / f"{n}.resposta.json").is_file()]
        if faltam:
            return {"guardada": True, "faltam": faltam}
        if do_estudio:  # os arquivos e ajustes já estão no projeto: repetir o pedido inteiro criaria outro vídeo
            so_a_previa = ["--previa"] if not deste or "--previa" in self.trabalhos.argumentos else []
            argumentos = ["criar", f"--projeto={pasta.parent.name}", *so_a_previa, "--motor=sessao", "--json"]
        else:
            argumentos = self.trabalhos.argumentos if deste else ["fazer", str(pasta.parent), "--motor=sessao", "--json"]
        return {"guardada": True, **self._comecar(argumentos)}

    @staticmethod
    def _e_deste(visto: dict, episodio: Path) -> bool:
        return any(Path(p["pedido"]).resolve().is_relative_to(episodio.resolve()) for p in visto.get("perguntas") or [])

    @protegida
    def refazer(
        self,
        episodio: Annotated[str, Field(description="Nome da pasta do episódio.")],
        numero: Annotated[int, Field(description="Número do corte.", ge=1)],
        inicio: Annotated[float | None, Field(description="Novo começo, em segundos do episódio (vai para a frase mais próxima).")] = None,
        fim: Annotated[float | None, Field(description="Novo fim, em segundos do episódio.")] = None,
        clima: Annotated[str, Field(description=f"Outra música, deste clima: {', '.join(sorted(CLIMAS_VALIDOS))}.")] = "",
        volume_db: Annotated[float | None, Field(description="Volume da música, de -30 a -18.")] = None,
        sem_imagens: Annotated[bool, Field(description="Tira todas as imagens do corte.")] = False,
        tirar_imagens: Annotated[list[str] | None, Field(description="Chaves das imagens que saem (ex.: 0012-porto; veja ver_corte).")] = None,
        trocar_fotos: Annotated[dict[str, str] | None, Field(description="Chave da imagem e a nova busca de foto.")] = None,
        tirar_frases: Annotated[list[str] | None, Field(description="Frases que saem do meio, inteiras e como foram ditas.")] = None,
        devolver_frases: Annotated[list[str] | None, Field(description="Frases tiradas que voltam, ou \"tudo\".")] = None,
        estilo: Annotated[str, Field(description=f"Aparência da legenda: {', '.join(ESTILOS)}.")] = "",
        legenda_tamanho: Annotated[int | None, Field(description=f"Em por cento, de {TAMANHO_MINIMO} a {TAMANHO_MAXIMO}.")] = None,
        legenda_altura: Annotated[
            int | None, Field(description=f"Onde começa, em pixels do topo; menor sobe. Vai com o formato do corte: {ALTURAS}.")] = None,
        gancho: Annotated[
            str, Field(description=f"Frase escrita na tela no começo, fiel à fala, até {GANCHO_MAXIMO} letras.")] = "",
        sem_gancho: Annotated[bool, Field(description="Tira a frase escrita no começo.")] = False,
        formato: Annotated[str, Field(description="Refaz o corte em 9:16, 16:9, 1:1 ou 4:5.")] = "",
    ) -> dict:
        """Muda um corte que ficou pronto: começo e fim, uma frase do meio, música, imagens, aparência da legenda ou formato. Só mexe no que o automático fez: corte que o dono
        mudou, aprovou ou agendou é recusado. Os textos das redes mudam com gravar_post."""
        pasta = self._escrita(self._pasta(episodio))
        self._corte(pasta, numero)
        argumentos = ["refazer", str(pasta), f"--numero={int(numero)}", "--motor=sessao", "--json"]
        numeros = (("inicio", inicio), ("fim", fim), ("volume", volume_db))
        argumentos += [f"--{nome}={float(valor)}" for nome, valor in numeros if valor is not None]
        argumentos += [f"--{nome}={int(valor)}" for nome, valor in (
            ("legenda-tamanho", legenda_tamanho), ("legenda-altura", legenda_altura)) if valor is not None]
        argumentos += [f"--{nome}={valor.strip()}" for nome, valor in (
            ("clima", clima), ("estilo", estilo), ("gancho", gancho), ("formato", formato)) if valor.strip()]
        argumentos += [f"--{nome}" for nome, ligado in (("sem-imagens", sem_imagens), ("sem-gancho", sem_gancho)) if ligado]
        argumentos += [f"--tirar={' '.join(frase.split())}" for frase in tirar_frases or [] if frase.strip()]
        argumentos += [f"--devolver={' '.join(frase.split())}" for frase in devolver_frases or [] if frase.strip()]
        argumentos += [f"--tirar-imagem={chave}" for chave in tirar_imagens or []]
        argumentos += [f"--foto={chave}={busca}" for chave, busca in (trocar_fotos or {}).items()]
        if len(argumentos) == 5:
            raise ErroFerramenta("diga o que mudar: começo, fim, frase, música, imagens, aparência ou formato")
        return self._comecar(argumentos)

    @protegida
    def traduzir(
        self,
        episodio: Annotated[str, Field(description="Nome da pasta do episódio.")],
        para: Annotated[str, Field(description="O idioma da legenda nova, pelo código: en, es, fr, it, de...")],
        numero: Annotated[int | None, Field(description="Só este corte. Vazio: todos os que estão prontos.", ge=1)] = None,
        video: Annotated[bool, Field(description="Monta também o vídeo com a legenda nova na tela. Sem isso, só o .srt.")] = False,
    ) -> dict:
        """A legenda dos cortes prontos em outro idioma: um .srt para subir na rede e, com video, um segundo arquivo de vídeo.
        O corte de sempre não muda e a voz continua a da pessoa. Quem traduz é você, nas perguntas que vêm em andamento."""
        pasta = self._escrita(self._pasta(episodio))
        if numero is not None:
            self._corte(pasta, numero)
        argumentos = ["traduzir", str(pasta), f"--para={para.strip()}", "--motor=sessao", "--json"]
        argumentos += [f"--numero={int(numero)}"] if numero is not None else []
        return self._comecar(argumentos + (["--video"] if video else []))

    @protegida
    def kit(self, episodio: Annotated[str, Field(description="Nome da pasta do episódio.")]) -> dict:
        """O material de publicação do episódio inteiro, num arquivo de texto: títulos, descrição, capítulos com o tempo, frases
        para citar, perguntas e carrossel. Quem escreve é você, nas perguntas que vêm em andamento. Nada é publicado."""
        return self._comecar(["kit", str(self._escrita(self._pasta(episodio))), "--motor=sessao", "--json"])

    @protegida
    def procurar(self, texto: Annotated[str, Field(description='As palavras, na ordem em que foram ditas. "impost*" vale para as variações.')],
                 episodio: Annotated[str, Field(description="Só nos episódios com isto no nome.")] = "") -> dict:
        """Em que episódio e segundo alguém disse isso, e se já virou corte. Só lê as transcrições deste computador."""
        from dataclasses import asdict

        from esteira import procurar

        achados = procurar.procurar(texto, episodio)
        return dados({"total": len(achados), "achados": [asdict(a) for a in achados[:procurar.MAXIMO]]})

    @protegida
    def pacote(self, episodio: Annotated[str, Field(description="Nome da pasta do episódio.")]) -> dict:
        """Uma pasta por corte, com o vídeo, a capa e o texto de cada rede, para a pessoa postar à mão. Nada é publicado."""
        from esteira import pacote

        pasta = self._escrita(self._pasta(episodio))
        return dados({"pasta": str(pasta / pacote.PASTA), "cortes": [
            {"numero": f.numero, "titulo": f.titulo, "pronto": f.pasta is not None, "avisos": f.avisos} for f in pacote.montar(pasta)]})

    @protegida
    def ver_corte(self, episodio: Annotated[str, Field(description="Nome da pasta do episódio.")],
                  numero: Annotated[int, Field(description="Número do corte.", ge=1)]) -> list:
        """Olha um corte pronto: doze quadros do vídeo com a fala de cada um, as imagens que estão nele e o que a conferência
        achou. É como o agente vê o resultado antes de dizer que ficou bom."""
        corte, destino = self._corte(self._pasta(episodio), numero)
        video = destino / CORTE_MP4
        if not video.is_file():
            raise ErroFerramenta(f"o corte {numero} ainda não foi montado")
        receita = ler_receita(destino / TRABALHO)
        imagens, relatorio = no_corte(destino), conferencia.ler_relatorio(destino)
        quadros = escolher_quadros(receita.legenda, imagens, duracao_principal(receita))
        with tempfile.TemporaryDirectory(prefix="ver-corte-") as pasta:
            folha = Path(pasta) / "folha.jpg"
            desenhar_folha(video, quadros, folha)
            vista = imagens_para_conversa([folha])
        ficha = {
            "corte": corte.numero, "titulo": corte.titulo, "arquivo": str(video), "segundos": round(duracao_principal(receita), 1),
            "quadros": [{"quadro": q.numero, "em": round(q.tempo, 1), "fala": q.fala, **({"imagem": q.imagem} if q.chave else {})}
                        for q in quadros],
            "imagens": [{"chave": i.get("momento"), "inicio": i.get("inicio"), "fim": i.get("fim")} for i in imagens],
            "conferencia": relatorio.avisos or ["passou em tudo"] if relatorio else ["ainda não foi conferido"],
        }
        return [dados(ficha), *vista]


FERRAMENTAS_DE_PRODUCAO = (
    ("fazer", False, False),
    ("andamento", True, False),
    ("ler_pergunta", True, False),
    ("responder", False, False),  # a resposta recusada fica guardada ao lado
    ("refazer", False, True),
    ("traduzir", False, True),
    ("kit", False, False),  # o que já existe não é refeito
    ("procurar", True, False),
    ("pacote", False, True),
    ("ver_corte", True, False),
)


def configuracao(python: str) -> dict:
    """O bloco para o aplicativo do Claude ou o .mcp.json do Claude Code, com os caminhos deste computador. O aplicativo abre o
    servidor de uma pasta qualquer, por isso o PYTHONPATH."""
    return {"mcpServers": {"clipline": {
        "command": os.path.abspath(python), "args": ["-m", "esteira", "mcp"], "env": {"PYTHONPATH": str(caminhos.AUTOMACAO)}}}}


def configuracao_do_codex(python: str) -> str:
    """O mesmo para o config.toml do Codex. Sem os prazos, ele desiste do servidor em 10 s e de cada ferramenta em 60 s, e
    montar um corte leva minutos."""
    servidor = configuracao(python)["mcpServers"]["clipline"]

    def toml(valor) -> str:  # texto e lista de textos se escrevem igual em JSON e em TOML
        return json.dumps(valor, ensure_ascii=False)

    return "\n".join([
        "[mcp_servers.clipline]", f"command = {toml(servidor['command'])}", f"args = {toml(servidor['args'])}",
        f"startup_timeout_sec = {PRAZO_DE_ABRIR}", f"tool_timeout_sec = {PRAZO_DA_FERRAMENTA}", "",
        "[mcp_servers.clipline.env]", *(f"{nome} = {toml(valor)}" for nome, valor in servidor["env"].items())])
