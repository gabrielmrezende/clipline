"""`clipline vigiar`: olha os canais liberados, acha o episódio novo e roda o mesmo caminho do `fazer`, um por vez.

Só entra vídeo publicado depois que a vigia conheceu o canal. Na primeira vez que ela olha um canal, tudo o que já está lá
vira "visto" e nada é feito; daí em diante, só o que não estava. A data do vídeo é a segunda conferência: segura o vídeo
velho que volta para a lista quando outro é apagado.

O que ela viu, a fila e o que fez hoje ficam em `<pasta de cortes>/vigia.json`. Cada rodada começa e termina ali, então
desligar o computador no meio não perde nem repete episódio. Nada aqui publica, aprova nem gasta fora do que o dono
escreveu no clipline.toml.
"""

import errno
import json
import os
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta
from pathlib import Path

from esteira import aviso, caminhos, config, entrada, fazer, motor as motores, novidades
from esteira.agente import ErroAgente
from esteira.entrada import ErroEntrada
from esteira.fazer import Resultado
from esteira.motor import Motor
from esteira.novidades import Ficha, NaLista
from esteira.publicar.fila import Ocupado, travada

ARQUIVO, TRAVA = "vigia.json", ".vigia.trava"
FILA, FAZENDO, PRONTO, ESCOLHER, PAROU, SUMIU, SEU = "na fila", "fazendo", "pronto", "escolher", "parou", "sumiu", "seu"
TERMINADOS = (PRONTO, ESCOLHER, PAROU, SUMIU, SEU)
FOLGA = timedelta(hours=24)  # relógio ou fuso errado neste computador; vale só quando a lista do primeiro dia existe
ATRASO = timedelta(days=15)  # mais velho que isto não é novidade: o computador ficou semanas desligado
ESPERAS = (timedelta(hours=1), timedelta(hours=6))  # depois da 1ª e da 2ª falha; na 3ª para. Cobre o limite de 5 h do agente
TENTATIVAS = len(ESPERAS) + 1
QUEDAS = 6  # desligar no meio não é falha do vídeo, mas um vídeo que derruba o programa não pode voltar para sempre
TROPECOS = 6  # rodadas seguidas sem conseguir abrir um vídeo ou ler um canal, até chamar a pessoa
FALHAS_POR_RODADA = 2  # vídeos que não abrem, por aba: se o yt-dlp quebrou, os outros também não abririam
GB = 1024**3
GUARDAR = 100  # vídeos terminados na memória
SEM_ESPACO = "espaco"
SEM_PREPARO = "computador"


class ErroVigia(Exception):
    pass


@dataclass
class Canal:
    desde: str  # ISO com fuso: quando a vigia conheceu este canal
    base: bool = False  # a lista daquele dia foi lida: o que não estava nela é novo
    vistos: list[str] = field(default_factory=list)  # não viram corte: já estavam lá, curtos, de outro canal
    tropecos: dict[str, int] = field(default_factory=dict)  # vídeo: rodadas seguidas sem abrir
    falhas: int = 0
    erro: str = ""


@dataclass
class Video:
    id: str
    canal: str
    titulo: str
    publicado: str
    duracao: float = 0.0
    estado: str = FILA
    tentativas: int = 0
    quedas: int = 0
    depois_de: str = ""  # antes disto não tenta de novo
    motivo: str = ""
    pasta: str = ""  # a pasta do episódio, depois de criada
    prontos: int = 0
    precisam: int = 0
    quando: str = ""


@dataclass
class Estado:
    olhou: str = ""
    mensagem: str = ""
    canais: dict[str, Canal] = field(default_factory=dict)
    videos: dict[str, Video] = field(default_factory=dict)
    dias: dict[str, list[str]] = field(default_factory=dict)  # dia: vídeos começados nele
    avisados: list[str] = field(default_factory=list)  # problemas que a pessoa já soube


# --- o arquivo ---------------------------------------------------------------------------------------------------


def _montar(tipo, dados: dict):
    nomes = {f.name for f in fields(tipo)}
    return tipo(**{k: v for k, v in dados.items() if k in nomes})


def ler(base: Path) -> Estado:
    """O que a vigia sabe. Sem arquivo, um estado vazio; ErroVigia se ele estiver ilegível."""
    arquivo = Path(base) / ARQUIVO
    try:
        dados = json.loads(arquivo.read_text("utf-8"))
        estado = _montar(Estado, dados)
        estado.canais = {c: _montar(Canal, d) for c, d in estado.canais.items()}
        estado.videos = {v: _montar(Video, d) for v, d in estado.videos.items()}
    except FileNotFoundError:
        return Estado()
    except (ValueError, TypeError, AttributeError) as erro:  # OSError sobe: arquivo preso por outro programa não é vazio
        raise ErroVigia(f"{ARQUIVO} ilegível: {erro}") from None
    return estado


def gravar(base: Path, estado: Estado) -> None:
    texto = json.dumps({"versao": 1, **asdict(estado)}, ensure_ascii=False, indent=1) + "\n"
    caminhos.gravar_atomico(caminhos.garantir_escrita(Path(base) / ARQUIVO, base_extra=base), texto, newline="\n")


def _ler_ou_recomecar(base: Path, dizer: Callable[[str], None]) -> Estado:
    try:
        return ler(base)
    except ErroVigia as erro:
        guardado = caminhos.garantir_escrita(Path(base) / "vigia.ilegivel.json", base_extra=base)
        os.replace(Path(base) / ARQUIVO, guardado)
        dizer(f"{erro}. Guardei uma cópia em {guardado.name} e a vigia recomeça de agora, sem mexer no que já saiu.")
        return Estado()


@contextmanager
def so_uma(base: Path) -> Iterator[None]:
    """Uma vigia por vez, pela trava de arquivo do sistema: ela some sozinha quando o processo morre e continua valendo
    com o computador suspenso por dias, o que uma trava com prazo não faz."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    with open(caminhos.garantir_escrita(base / TRAVA, base_extra=base), "a+b") as arquivo:
        try:
            if os.name == "nt":
                import msvcrt

                arquivo.seek(0)
                msvcrt.locking(arquivo.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as erro:
            if erro.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise Ocupado("a vigia já está trabalhando em outro processo") from None
        yield


# --- o que toca em rede, modelo e disco (os testes trocam por falsos) ---------------------------------------------


def _fazer(alvo: str, motor: Motor, dizer: Callable[[str], None]) -> Resultado:
    return fazer.fazer(alvo, motor, avisar=dizer)


def escolher_motor() -> Motor:
    """O Claude Code ou o Codex, com a conta da pessoa. Sem nenhum, a `sessao`: ela baixa, transcreve e deixa a pergunta
    escrita na pasta do episódio, para quem abrir depois. `[automatico] motor = "sessao"` pede isso de propósito: a vigia
    não gasta da conta sozinha."""
    ajustes = config.atual()
    if ajustes.auto_motor == "sessao":
        return Motor("sessao")
    try:
        return Motor(motores.sem_conversa(ajustes.auto_motor), ajustes.auto_modelo)
    except ErroAgente:
        return Motor("sessao")


def espaco_livre(pasta: Path) -> int:
    existente = next(p for p in (Path(pasta), *Path(pasta).parents) if p.exists())
    return shutil.disk_usage(existente).free


@dataclass
class Dependencias:
    listar: Callable[[str], list[list[NaLista]]] = novidades.listar
    consultar: Callable[[str], Ficha] = novidades.consultar
    fazer: Callable[[str, Motor, Callable[[str], None]], Resultado] = _fazer
    motor: Callable[[], Motor] = escolher_motor
    livre: Callable[[Path], int] = espaco_livre
    chamar: Callable[..., object] = aviso.enviar  # (mensagem, nome do episódio): o aviso no celular, se o dono ligou
    passos: Callable[[str], None] = lambda _: None  # o andamento do `fazer`: só para quem olha o terminal
    base: Path = field(default_factory=lambda: caminhos.CORTES)
    pasta_entrada: Path = field(default_factory=lambda: entrada.PASTA)
    agora: Callable[[], datetime] = lambda: datetime.now().astimezone()


@dataclass
class Ronda:
    estado: Estado
    deps: Dependencias
    dizer: Callable[[str], None]
    recados: list[tuple[str, str]] = field(default_factory=list)

    def gravar(self) -> None:
        """Guarda e só então avisa: o contrário avisaria duas vezes se o processo caísse no meio."""
        gravar(self.deps.base, self.estado)
        recados, self.recados = self.recados, []
        for mensagem, nome in recados:
            self.deps.chamar(mensagem, nome)

    def agora(self) -> datetime:
        return self.deps.agora()

    def problema(self, chave: str, texto: str, chamar: bool = True) -> None:
        """Um problema que não é de um vídeo só. Fica na tela; a pessoa é chamada uma vez, até ele passar."""
        self.estado.mensagem = texto
        self.dizer(texto)
        if chamar and chave not in self.estado.avisados:
            self.estado.avisados.append(chave)
            self.recados.append((aviso.A_VIGIA, ""))

    def resolvido(self, chave: str) -> None:
        if chave in self.estado.avisados:
            self.estado.avisados.remove(chave)


# --- olhar os canais ----------------------------------------------------------------------------------------------


def _iso(quando: datetime) -> str:
    return quando.isoformat(timespec="seconds")


def _conhecer(canal: Canal, abas: list[list[NaLista]]) -> None:
    """O acervo do canal, no dia em que a vigia chegou. A estreia marcada e a transmissão no ar ficam de fora: vão ao ar
    depois, e aí são novidade."""
    canal.vistos = [v.id for aba in abas for v in aba if not v.esperar and v.duracao is not None]
    canal.base = True


def _tropecar(r: Ronda, id_canal: str, canal: Canal, v: NaLista, erro: ErroEntrada) -> None:
    canal.erro = _frase(r, erro)
    r.dizer(f"Não consegui abrir {v.titulo or v.id}: {canal.erro}")
    if not canal.base:
        return  # pode ser um vídeo do acervo: quem conta é a falha do canal
    canal.tropecos[v.id] = canal.tropecos.get(v.id, 0) + 1
    if canal.tropecos[v.id] >= TROPECOS:
        r.estado.videos[v.id] = Video(v.id, id_canal, v.titulo, _iso(r.agora()), v.duracao or 0.0)
        _terminar(r, r.estado.videos[v.id], PAROU, canal.erro)


def _olhar_aba(r: Ronda, id_canal: str, canal: Canal, aba: list[NaLista]) -> bool:
    """Põe na fila o que é novo nesta aba. Falso se algum vídeo não abriu."""
    minimo = config.atual().vigia_minimo_minutos * 60
    desde = datetime.fromisoformat(canal.desde)
    limite, falhas = desde - FOLGA if canal.base else desde, 0
    for posicao, v in enumerate(aba):
        if v.esperar or v.id in canal.vistos or v.id in r.estado.videos:
            continue
        if v.duracao is not None and v.duracao < minimo:
            canal.vistos.append(v.id)
            continue
        try:
            ficha = r.deps.consultar(v.id)
            if not ficha.canal_id:
                raise ErroEntrada("o yt-dlp falhou: o YouTube não disse de que canal é este vídeo")
        except ErroEntrada as erro:
            if novidades.sem_rede(erro):
                raise
            if novidades.sumiu(erro):
                canal.vistos.append(v.id)
            elif not novidades.ainda_nao(erro):
                _tropecar(r, id_canal, canal, v, erro)
                falhas += 1
                if falhas >= FALHAS_POR_RODADA:
                    return False
            continue
        canal.tropecos.pop(v.id, None)
        duracao = ficha.duracao or v.duracao
        if ficha.esperar or duracao is None:
            continue
        if ficha.canal_id != id_canal or ficha.em_pe or duracao < minimo:
            canal.vistos.append(v.id)
            continue
        publicado = ficha.publicado or (r.agora() if canal.base else desde - FOLGA)
        if publicado < limite or r.agora() - publicado > ATRASO:
            canal.vistos.append(v.id)
            if not canal.base:  # a lista vem do mais novo para o mais antigo: daqui para baixo é tudo acervo
                canal.vistos += [a.id for a in aba[posicao + 1:] if not a.esperar and a.duracao is not None]
                break
            continue
        r.estado.videos[v.id] = Video(v.id, id_canal, v.titulo, _iso(publicado), duracao, quando=_iso(r.agora()))
        r.dizer(f"Episódio novo: {v.titulo or v.id}")
    return not falhas


def _olhar_canal(r: Ronda, id_canal: str) -> None:
    novo = id_canal not in r.estado.canais
    canal = r.estado.canais.setdefault(id_canal, Canal(_iso(r.agora())))
    abas = r.deps.listar(id_canal)
    if novo:
        _conhecer(canal, abas)
        r.dizer(f"Conheci o canal {id_canal}. Só o que ele publicar a partir de agora vira corte.")
        return
    abriu = all([_olhar_aba(r, id_canal, canal, aba) for aba in abas])
    presentes = {v.id for aba in abas for v in aba}
    canal.vistos = [v for v in dict.fromkeys(canal.vistos) if v in presentes]
    canal.tropecos = {v: n for v, n in canal.tropecos.items() if v in presentes and v not in r.estado.videos}
    if abriu:
        canal.base, canal.erro = True, ""
    elif not canal.base:
        raise ErroEntrada(canal.erro)


def _olhar(r: Ronda) -> bool:
    """Olha cada canal de `[automatico] canais`. Falso sem internet: aí a fila também espera."""
    canais = config.atual().auto_canais
    if not canais:
        r.estado.mensagem = SEM_CANAL
        r.dizer(SEM_CANAL)
        return False
    # Canal que saiu do clipline.toml é esquecido: se voltar, recomeça do dia em que voltou.
    r.estado.canais = {c: d for c, d in r.estado.canais.items() if c in canais}
    r.estado.videos = {i: v for i, v in r.estado.videos.items() if v.canal in canais or v.estado in TERMINADOS}
    antes = sum(v.estado == FILA for v in r.estado.videos.values())
    lidos, falhou = 0, ""
    for id_canal in canais:
        chave = f"canal {id_canal}"
        try:
            _olhar_canal(r, id_canal)
        except ErroEntrada as erro:
            if novidades.sem_rede(erro):
                r.estado.mensagem = SEM_REDE
                r.dizer(SEM_REDE)
                return False
            canal = r.estado.canais[id_canal]
            canal.falhas, canal.erro = canal.falhas + 1, _frase(r, erro)
            falhou = f"Não consegui ler o canal {id_canal}. {canal.erro}"
            r.problema(chave, falhou, chamar=canal.falhas >= TROPECOS)
            continue
        r.estado.canais[id_canal].falhas = 0
        r.resolvido(chave)
        lidos += 1
    if lidos:
        r.estado.olhou = _iso(r.agora())
        novos = sum(v.estado == FILA for v in r.estado.videos.values()) - antes
        novidade = "Nada novo." if novos <= 0 else "1 episódio novo." if novos == 1 else f"{novos} episódios novos."
        r.estado.mensagem = falhou or novidade
    return True


SEM_CANAL = "Nenhum canal liberado. Ponha o ID do seu canal em [automatico] canais, no clipline.toml."
SEM_REDE = "Sem internet. A vigia tenta de novo na próxima vez."


# --- fazer ----------------------------------------------------------------------------------------------------------


def _frase(r: Ronda, erro: object) -> str:
    texto = " ".join(str(erro).split())[:300]
    ajuda = novidades.dica(texto, r.agora(), os.name)
    return f"{texto} {ajuda}".strip()


def _terminar(r: Ronda, video: Video, estado: str, motivo: str = "") -> None:
    video.estado, video.motivo, video.quando, video.depois_de = estado, motivo, _iso(r.agora()), ""
    r.dizer(f"{video.titulo or video.id}: {estado}" + (f" ({motivo})" if motivo else ""))
    recado = {PRONTO: aviso.frase(video.prontos, video.precisam), ESCOLHER: aviso.UM_EPISODIO, PAROU: aviso.UM_EPISODIO}
    if recado.get(estado):
        r.recados.append((recado[estado], video.titulo))


def _levantar_caidos(r: Ronda) -> None:
    """Quem estava sendo feito quando o processo morreu (computador desligado, janela fechada) volta para a fila."""
    for video in r.estado.videos.values():
        if video.estado != FAZENDO:
            continue
        video.quedas += 1
        if video.quedas >= QUEDAS:
            _terminar(r, video, PAROU, f"foi interrompido {QUEDAS} vezes no meio")
        else:
            video.estado, video.tentativas = FILA, max(0, video.tentativas - 1)


def _hoje(r: Ronda) -> list[str]:
    """Os vídeos começados hoje, no dia deste computador."""
    dia = r.agora().date().isoformat()
    dias = r.estado.dias
    for velho in sorted(set(dias) - {dia})[:-6]:
        del dias[velho]
    return dias.setdefault(dia, [])


def _pode_tentar(r: Ronda, video: Video) -> bool:
    if video.estado != FILA:
        return False
    if not video.depois_de:
        return True
    falta = datetime.fromisoformat(video.depois_de) - r.agora()
    return falta <= timedelta(0) or falta > ESPERAS[-1]  # muito longe: o relógio do computador foi acertado para trás


def _proximo(r: Ronda, ja_foram: set[str]) -> Video | None:
    """O mais antigo da fila que cabe no limite do dia. Quem já começou hoje pode tentar de novo sem gastar outra vaga."""
    hoje, por_dia = _hoje(r), config.atual().vigia_por_dia
    podem = [v for v in r.estado.videos.values()
             if v.id not in ja_foram and _pode_tentar(r, v) and (v.id in hoje or len(hoje) < por_dia)]
    return min(podem, key=lambda v: datetime.fromisoformat(v.publicado), default=None)


def _feito_pela_pessoa(r: Ronda, video: Video) -> bool:
    """Ela colou o link antes da vigia chegar: o episódio é dela, pronto ou não."""
    if video.tentativas or video.quedas or video.pasta:
        return False  # foi a própria vigia que começou
    return any(isinstance(d.get("baixado_de"), dict) and d["baixado_de"].get("id") == video.id
               for _, d in fazer._episodios(r.deps.base))


def espaco_preciso(duracao: float) -> int:
    """O vídeo em 1080p, a junção de imagem e som (que ocupa o dobro por um momento) e os cortes montados."""
    return int((4 + 2.5 * duracao / 3600) * GB)


def _cabe_no_disco(r: Ronda, video: Video) -> bool:
    livre = min(r.deps.livre(r.deps.base), r.deps.livre(r.deps.pasta_entrada))
    preciso = espaco_preciso(video.duracao)
    if livre >= preciso:
        r.resolvido(SEM_ESPACO)
        return True
    r.problema(SEM_ESPACO, f"Pouco espaço no disco: há {livre / GB:.0f} GB livres e este episódio pede {preciso / GB:.0f} GB. "
                           "Libere espaço e a vigia continua sozinha.")
    return False


def _devolver(r: Ronda, video: Video) -> None:
    """Não foi culpa do vídeo: volta para a fila sem gastar a tentativa nem a vaga do dia."""
    video.estado, video.tentativas = FILA, max(0, video.tentativas - 1)
    if video.id in _hoje(r):
        _hoje(r).remove(video.id)


def _anotar(r: Ronda, video: Video, feito: Resultado) -> bool:
    """Guarda como terminou. Falso se não adianta tentar o próximo agora."""
    if feito.pasta is not None:
        video.pasta = Path(feito.pasta).name
    if feito.estado == fazer.PRONTO:
        video.prontos, video.precisam = aviso.contar(feito.cortes)
        _terminar(r, video, PRONTO, feito.mensagem)
        return True
    if feito.estado == fazer.ESPERANDO:
        motivo = "o clipline.toml deixa essa parte para a conversa" if config.atual().auto_motor == "sessao" \
            else "não achei o Claude Code nem o Codex neste computador"
        _terminar(r, video, ESCOLHER, f"Baixado e transcrito. Falta escolher os trechos: {motivo}")
        return True
    if feito.mensagem.startswith(fazer.FALTA_PREPARAR):
        _devolver(r, video)
        r.problema(SEM_PREPARO, feito.mensagem)
        return False
    if feito.mensagem == fazer.OUTRA_JANELA or (
            feito.estado == fazer.PARADO and feito.pasta is None
            and entrada.ja_baixado(novidades.link(video.id), r.deps.pasta_entrada)):
        _devolver(r, video)
        r.dizer(f"{video.titulo}: já está sendo feito em outra janela")
        return True
    if feito.pasta is None and novidades.sumiu(feito.mensagem):
        _devolver(r, video)
        _terminar(r, video, SUMIU, "saiu do ar antes de ser baixado")
        return True
    if r.deps.livre(r.deps.base) < GB or r.deps.livre(r.deps.pasta_entrada) < GB:
        _devolver(r, video)
        _cabe_no_disco(r, video)
        return False
    motivo = _frase(r, feito.mensagem)
    if feito.pasta is None and video.id in _hoje(r):
        _hoje(r).remove(video.id)  # não chegou ao agente: a vaga do dia fica para outro
    if feito.estado == fazer.PARADO or video.tentativas >= TENTATIVAS:
        _terminar(r, video, PAROU, motivo)
        return True
    video.estado, video.motivo, video.quando = FILA, motivo, _iso(r.agora())
    video.depois_de = _iso(r.agora() + ESPERAS[video.tentativas - 1])
    r.dizer(f"{video.titulo}: não deu certo, tento de novo depois ({motivo})")
    return True


def _fazer_a_fila(r: Ronda) -> None:
    ja_foram: set[str] = set()
    while (video := _proximo(r, ja_foram)) is not None:
        ja_foram.add(video.id)
        if _feito_pela_pessoa(r, video):
            _terminar(r, video, SEU, "você já tinha pedido este")
            r.gravar()
            continue
        if any(travada(t, fazer.IDADE_DA_TRAVA) for t in Path(r.deps.base).glob(f"*/{fazer.TRAVA}")):
            r.estado.mensagem = "Outro vídeo está sendo feito agora. A vigia espera a próxima vez."
            r.dizer(r.estado.mensagem)
            break
        if not _cabe_no_disco(r, video):
            break
        video.estado, video.tentativas, video.quando = FAZENDO, video.tentativas + 1, _iso(r.agora())
        if video.id not in _hoje(r):
            _hoje(r).append(video.id)
        r.gravar()  # antes de começar: se não der para gravar, o próximo processo repetiria o vídeo sem saber
        r.dizer(f"Fazendo: {video.titulo or video.id}")
        segue = _anotar(r, video, r.deps.fazer(novidades.link(video.id), r.deps.motor(), r.deps.passos))
        if segue:
            r.resolvido(SEM_PREPARO)
            r.estado.mensagem = f"{video.titulo or video.id}: {video.motivo or video.estado}"
        r.gravar()
        if not segue:
            break


def _limpar(r: Ronda) -> None:
    """Esquece os terminados mais antigos que já saíram da lista do canal."""
    terminados = sorted((v for v in r.estado.videos.values() if v.estado in TERMINADOS), key=lambda v: v.quando)
    for velho in terminados[:-GUARDAR]:
        del r.estado.videos[velho.id]


def rodar(deps: Dependencias | None = None, dizer: Callable[[str], None] = lambda _: None, so_olhar: bool = False) -> Estado:
    """Uma rodada: olha os canais e faz a fila até o limite do dia. Levanta Ocupado se outra vigia está trabalhando."""
    deps = deps or Dependencias()
    with so_uma(deps.base):
        r = Ronda(_ler_ou_recomecar(deps.base, dizer), deps, dizer)
        _levantar_caidos(r)
        em_condicao = _olhar(r)
        _limpar(r)
        r.gravar()
        if em_condicao and not so_olhar:
            _fazer_a_fila(r)
            r.gravar()
        return r.estado


def esquecer(base: Path | None = None) -> None:
    """Ao desligar, e antes de ligar: a fila e a data de cada canal saem. A vigia vale do dia em que foi ligada."""
    base = Path(base or caminhos.CORTES)
    with so_uma(base):
        estado = _ler_ou_recomecar(base, lambda _: None)
        estado.canais, estado.avisados, estado.mensagem = {}, [], ""
        estado.videos = {i: v for i, v in estado.videos.items() if v.estado in TERMINADOS}
        gravar(base, estado)
