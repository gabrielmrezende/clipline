"""Refazer um corte pronto: outro começo ou fim, outra música, outra imagem, outra aparência, outros textos.

É o que está atrás do botão "Refazer" do painel, do `clipline refazer` e das correções automáticas da conferência. O
pedido em texto livre ("mais curto e sem a foto do porto") vira um `Ajuste` pelo motor, e o `Ajuste` é conferido aqui
antes de mudar qualquer arquivo. Cada troca usa as mesmas funções do painel, que voltam ao corte de antes se falharem.

Fora do painel, só o que o automático fez e ninguém tocou pode ser refeito (`autoria.por_que_nao_refazer`).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from esteira import autoria, caminhos, config, fala, julgamento, mudar_visual, pedidos_visuais, tiradas, tirar, versao_anterior
from esteira.aparencia import ESTILOS, LEGENDAS, QUEIMADAS, TAMANHO_MAXIMO, TAMANHO_MINIMO, resolver
from esteira.agente import ErroAgente
from esteira.cartao import GANCHO_MAXIMO
from esteira.cortar import CORTE_MP4, TRABALHO, ler_aprovados, pasta_do_corte
from esteira.creditos import atualizar as atualizar_creditos
from esteira.falantes import palavras_do_intervalo
from esteira.fazer import (
    ENQUADRAMENTO, IDADE_DA_TRAVA, TRAVA, Andamento, Dependencias, Opcoes, Rodada, anotar_conferencia, completar_imagens, separar_capas,
)
from esteira.fluxo_imagens import chave_momento
from esteira.imagens_no_video import no_corte
from esteira.midia import ErroMidia
from esteira.modelos import Corte
from esteira.motor import Motor, Pendente, Pergunta, quantas_esperam
from esteira.musica import CLIMAS_VALIDOS, MUSICAS, Faixa, escolher_musica, ler_catalogo, ler_uso, no_idioma
from esteira.painel.troca_musica import trocar_musica
from esteira.painel.troca_trecho import trocar_trecho
from esteira.pedidos import ARQUIVO as PEDIDOS, gravar_pedidos, ler_pedidos, nova_busca
from esteira.planos import ler_planos
from esteira.publicar.fila import Ocupado, trava
from esteira.publicar.post import conferir_textos, gravar_textos, ler_post, versao_dos_bytes
from esteira.receita import VOLUME_MAXIMO, VOLUME_MINIMO, duracao_principal, gravar_receita, ler_receita
from esteira.tela import DESCRICOES, FORMATOS
from esteira.textos import fala_da_legenda, problemas_com_a_fala
from esteira.transcrever import carregar_glossario, ler_palavras

CAMPOS_DE_TEXTO = ("youtube_titulo", "youtube_descricao", "instagram", "tiktok")
CONTEXTO_DO_PEDIDO = 45.0  # segundos antes e depois do corte que o motor lê para mudar o começo ou o fim
TIRADA = "tirada a pedido"
FRASES = """
"tirar_frases": ["a frase inteira, copiada da fala"] corta do meio só frase inteira, ou o começo que a pessoa repetiu em
seguida; negação e ressalva não saem. "devolver_frases": ["a frase"] traz de volta uma já tirada."""


class ErroAjuste(ValueError):
    pass


@dataclass(frozen=True)
class Ajuste:
    inicio: float | None = None  # segundos do episódio
    fim: float | None = None
    clima: str = ""  # outra música, deste clima
    volume_db: float | None = None
    sem_imagens: bool = False
    tirar_imagens: tuple[str, ...] = ()  # chaves dos momentos (MMSS-nome)
    trocar_fotos: dict[str, str] = field(default_factory=dict)  # chave do momento -> nova busca
    textos: dict[str, str] = field(default_factory=dict)
    visual: dict = field(default_factory=dict)  # legenda, estilo e gancho na tela: os campos de aparencia.CAMPOS_DO_CORTE
    tirar_frases: tuple[tirar.Alvo, ...] = ()  # a frase como foi dita, ou o começo e o fim dela no episódio
    devolver_frases: tuple[tirar.Alvo, ...] = ()

    @property
    def muda_o_video(self) -> bool:
        return self != replace(Ajuste(), textos=self.textos)

    @property
    def vazio(self) -> bool:
        return self == Ajuste()


@dataclass
class Resultado:
    estado: str  # "pronto", "esperando" ou "erro"
    mensagem: str
    avisos: list[str] = field(default_factory=list)
    pedidos: list[Pendente] = field(default_factory=list)


def _numero(dados: dict, campo: str) -> float | None:
    valor = dados.get(campo)
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErroAjuste(f"{campo} precisa ser um número")
    return float(valor)


def _frases(dados: dict, campo: str) -> tuple[str, ...]:
    lista = dados.get(campo) or []
    if not isinstance(lista, list) or not all(isinstance(f, str) and f.strip() for f in lista):
        raise ErroAjuste(f"{campo} precisa ser uma lista de frases")
    return tuple(lista)


def ler_ajuste(dados: dict, chaves: set[str]) -> Ajuste:
    """O ajuste a partir de JSON, conferido. `chaves`: os momentos de imagem que o corte tem."""
    if dados.get("nao_da"):
        raise ErroAjuste(str(dados["nao_da"])[:300])
    clima = dados.get("clima") or ""
    if clima and clima not in CLIMAS_VALIDOS:
        raise ErroAjuste(f"clima precisa ser um destes: {', '.join(CLIMAS_VALIDOS)}")
    volume = _numero(dados, "volume_db")
    if volume is not None and not VOLUME_MINIMO <= volume <= VOLUME_MAXIMO:
        raise ErroAjuste(f"volume_db precisa ficar entre {VOLUME_MINIMO:g} e {VOLUME_MAXIMO:g}")
    tirar, fotos, textos = dados.get("tirar_imagens") or [], dados.get("trocar_fotos") or {}, dados.get("textos") or {}
    if not isinstance(tirar, list) or not isinstance(fotos, dict) or not isinstance(textos, dict):
        raise ErroAjuste("tirar_imagens precisa ser uma lista; trocar_fotos e textos, objetos")
    desconhecidas = sorted({*map(str, tirar), *fotos} - chaves)
    if desconhecidas:
        raise ErroAjuste(f"imagem desconhecida: {desconhecidas[0]}. As deste corte: {', '.join(sorted(chaves)) or 'nenhuma'}")
    if any(not isinstance(b, str) or not b.strip() for b in fotos.values()):
        raise ErroAjuste("cada foto trocada precisa de um termo de busca")
    if any(c not in CAMPOS_DE_TEXTO or not isinstance(t, str) or not t.strip() for c, t in textos.items()):
        raise ErroAjuste(f"textos aceita só {', '.join(CAMPOS_DE_TEXTO)}, sem nenhum vazio")
    visual = dados.get("visual") or {}
    if problemas := mudar_visual.problemas(visual):
        raise ErroAjuste("; ".join(problemas))
    return Ajuste(_numero(dados, "inicio"), _numero(dados, "fim"), clima, volume, dados.get("sem_imagens") is True,
                  tuple(map(str, tirar)), {k: " ".join(b.split()) for k, b in fotos.items()}, dict(textos), dict(visual),
                  _frases(dados, "tirar_frases"), _frases(dados, "devolver_frases"))


# --- do texto livre para o ajuste -------------------------------------------------------------------------------


def sem_agente(pasta: Path, numero: int, pedido: str) -> Ajuste | None:
    """O pedido que é só de aparência ("legenda maior", "no hook"), entendido aqui mesmo. None: precisa do motor."""
    visual = pedidos_visuais.entender(pedido, mudar_visual.visual_do_corte(Path(pasta), numero))
    return Ajuste(visual=visual) if visual else None


def _estado_do_corte(pasta: Path, corte: Corte) -> str:
    destino = pasta_do_corte(pasta, corte)
    partes = [f"Corte {corte.numero}: {corte.titulo}", f"Trecho no episódio: {corte.inicio:g} a {corte.fim:g} s",
              f"Clima da música: {corte.clima}"]
    receita = ler_receita(destino / TRABALHO)
    musica = receita.musica
    partes += mudar_visual.descrever(resolver(config.atual(), receita.visual), receita.visual.get("gancho_texto") or receita.gancho)
    if musica:
        partes.append(f"Volume da música: {musica.volume_db:g} dB (de {VOLUME_MINIMO:g} a {VOLUME_MAXIMO:g})")
    for m in _momentos(destino):
        if not m.descartar:
            partes.append(f"Imagem {chave_momento(m)}: {m.tipo}, {m.nome}, busca \"{m.busca}\", fala \"{m.fala}\"")
    if (destino / "post.md").is_file():
        textos = ler_post(destino / "post.md")
        partes += [f"{campo}:\n{getattr(textos, campo)}" for campo in CAMPOS_DE_TEXTO]
    trecho = palavras_do_intervalo(ler_palavras(pasta), corte.inicio - CONTEXTO_DO_PEDIDO, corte.fim + CONTEXTO_DO_PEDIDO)
    fala = " ".join(p.texto if i % 8 else f"[{p.inicio:.1f}] {p.texto}" for i, (_, p) in enumerate(trecho))
    partes += [f"Frase já tirada do meio: “{t.texto}”" for t in tiradas.valendo(destino / TRABALHO)]
    return "\n".join(partes) + f"\n\nFala, com os segundos do episódio entre colchetes:\n{fala}"


@fala.no_idioma_do_episodio
def pergunta_ajuste(pasta: Path, corte: Corte, pedido: str, contexto: Path | None = None) -> Pergunta:
    minimo, maximo = config.atual().duracao_minima, config.atual().duracao_maxima
    tela = mudar_visual.visual_do_corte(pasta, corte.numero).tela
    tarefa = f"""O dono do canal viu o corte pronto e pediu, com as palavras dele:

"{' '.join(pedido.split())[:2000]}"

Traduza o pedido nas mudanças abaixo, só nas que ele pediu. O corte precisa continuar com {minimo:g} a {maximo:g} s, começar e
terminar em frase inteira e não mudar o sentido da fala. Se o pedido não couber nestas mudanças, responda só
{{"nao_da": "por que não dá e o que a pessoa pode fazer"}}."""
    resposta = f"""{{"inicio": 731.2, "fim": 790.0,
 "clima": "{'|'.join(CLIMAS_VALIDOS)}", "volume_db": -26,
 "sem_imagens": false, "tirar_imagens": ["0012-porto"], "trocar_fotos": {{"0012-porto": "novo termo de busca"}},
 "textos": {{"youtube_titulo": "...", "youtube_descricao": "...", "instagram": "...", "tiktok": "..."}},
 "visual": {{"estilo": "{'|'.join(ESTILOS)}", "legenda": "{'|'.join(LEGENDAS)}", "tamanho": 115, "altura": {tela.altura_da_legenda},
  "gancho": true, "gancho_texto": "até {GANCHO_MAXIMO} caracteres", "queimada": "{'|'.join(QUEIMADAS)}",
  "formato": "{'|'.join(FORMATOS)}"}}}}
Ponha só os campos que mudam. "inicio" e "fim" são segundos do episódio; "clima" troca a música por outra desse clima.
"visual" é a aparência: "tamanho" da legenda em por cento ({TAMANHO_MINIMO} a {TAMANHO_MAXIMO}), "altura" em pixels do topo ({tela.altura_minima} a
{tela.altura_maxima}; menor sobe) e "gancho" liga ou desliga a frase escrita nos primeiros segundos, que tem de ser fiel à fala.
"queimada" é o que fazer com a legenda que já vinha desenhada no vídeo: "cobrir" desfoca e põe a do canal no lugar, "desviar"
deixa as duas, "original" deixa só a que já vinha."""
    resposta += f"""
"formato" é o tamanho do vídeo: {'; '.join(f'{nome}, {o_que}' for nome, o_que in DESCRICOES.items())}. O deste corte é {tela.nome}."""
    resposta += FRASES
    return Pergunta(f"{corte.numero:02d}-refazer", julgamento._pedido(tarefa, resposta, (), _estado_do_corte(pasta, corte), contexto))


def interpretar(pasta: Path, numero: int, pedido: str, motor: Motor) -> Ajuste:
    corte = _corte(pasta, numero)
    chaves = {chave_momento(m) for m in _momentos(pasta_do_corte(pasta, corte))}

    def conferir(dados: dict) -> list[str]:
        if dados.get("nao_da"):
            return []
        try:
            ajuste = ler_ajuste(dados, chaves)
        except ErroAjuste as erro:
            return [str(erro)]
        if ajuste.vazio:
            return ["nenhuma mudança: preencha ao menos um campo, ou nao_da"]
        return mudar_visual.problemas_no_corte(pasta, numero, ajuste.visual)

    return ler_ajuste(motor.perguntar(pasta, pergunta_ajuste(pasta, corte, pedido), conferir), chaves)


# --- aplicar ----------------------------------------------------------------------------------------------------


def _corte(pasta: Path, numero: int) -> Corte:
    corte = next((c for c in ler_aprovados(pasta) if c.numero == numero), None)
    if corte is None:
        raise ErroAjuste(f"corte {numero} não encontrado")
    return corte


def _momentos(destino: Path) -> list:
    return ler_pedidos(destino / TRABALHO) if (destino / TRABALHO / PEDIDOS).is_file() else []


def _exigir(resultado) -> list[str]:
    if resultado.estado != "pronto":
        raise ErroAjuste(resultado.mensagem)
    return list(resultado.avisos)


def _nomes() -> list[str]:
    glossario = caminhos.CONTEXTO / "glossario.md"
    return carregar_glossario(glossario) if glossario.is_file() else []


def _trocar_o_trecho(r: Rodada, corte: Corte, ajuste: Ajuste, pasta_musicas: Path) -> list[str]:
    minimo, maximo = config.atual().duracao_minima, config.atual().duracao_maxima
    inicio = corte.inicio if ajuste.inicio is None else ajuste.inicio
    fim = corte.fim if ajuste.fim is None else ajuste.fim
    trecho = julgamento.encaixar(ler_palavras(r.pasta), inicio, fim, minimo, maximo)
    if trecho is None:
        raise ErroAjuste(f"não há frase inteira perto de {inicio:g} a {fim:g} s com {minimo:g} a {maximo:g} s de duração")
    if trecho == (corte.inicio, corte.fim):
        return ["o começo e o fim já estavam na frase mais próxima do pedido"]
    trabalho = r.destino(corte) / TRABALHO
    do_enquadramento = [trabalho / n for n in ("enquadramento.json", "rostos.json", "alertas-planos.json")]
    # O enquadramento só é refeito se ninguém o ajustou à mão; senão a troca avisa quais segundos ficam no centro.
    replanejar = autoria.e_nosso(r.destino(corte), ENQUADRAMENTO)
    guardados = {a: a.read_bytes() for a in do_enquadramento if a.is_file()}

    def preparar(pasta: Path, numero: int, nomes: list[str]) -> str:
        if replanejar:
            planos = r.deps.replanejar(pasta, {numero})
            if planos.get(numero, "").startswith("erro"):
                return planos[numero]
        return r.deps.repreparar(pasta, numero, nomes)

    versao = versao_dos_bytes((r.pasta / "aprovados.json").read_bytes())
    resultado = trocar_trecho(r.pasta, corte.numero, *trecho, versao, preparar, r.deps.refazer_video, _nomes,
                              base=r.pasta.parent, pasta_musicas=pasta_musicas)
    if resultado.estado != "pronto":
        for arquivo, conteudo in guardados.items():
            arquivo.write_bytes(conteudo)
    return _exigir(resultado)


def _refazer_os_planos(r: Rodada, corte: Corte, antes: dict[Path, bytes]) -> list[str]:
    """O enquadramento do corte para o formato que o montagem.json acabou de ganhar. Os rostos já medidos valem. O arquivo de
    antes entra em `antes`, com as marcas da autoria, para a mudança poder ser desfeita: sem as marcas de antes, o
    enquadramento devolvido passaria por mexido à mão."""
    destino = r.destino(corte)
    arquivo = caminhos.garantir_escrita(destino / ENQUADRAMENTO, base_extra=r.pasta)
    da_esteira = not arquivo.is_file() or autoria.e_nosso(destino, ENQUADRAMENTO)
    if arquivo.is_file():
        antes[arquivo] = arquivo.read_bytes()
        arquivo.unlink()
    alertas = destino / TRABALHO / "alertas-planos.json"
    if alertas.is_file():
        antes[alertas] = alertas.read_bytes()
    resultado = r.deps.planejar(r.pasta, {corte.numero}).get(corte.numero, "erro: o enquadramento não foi refeito")
    if resultado.startswith("erro"):
        raise ErroAjuste(resultado.removeprefix("erro: "))
    gravar_receita(destino / TRABALHO, replace(ler_receita(destino / TRABALHO), planos=ler_planos(destino / TRABALHO)))
    if da_esteira:
        marcas = caminhos.garantir_escrita(destino / TRABALHO / autoria.ARQUIVO, base_extra=r.pasta)
        if marcas.is_file():
            antes[marcas] = marcas.read_bytes()
        autoria.registrar(destino, ENQUADRAMENTO, base=r.pasta)
        return []
    return ["o enquadramento que você tinha ajustado foi refeito para o formato novo: confira as cenas"]


def _outra_faixa(corte: Corte, clima: str, atual: str, chave: str, duracao: float, pasta_musicas: Path) -> Faixa:
    catalogo = [f for f in ler_catalogo(pasta_musicas) if Path(f.arquivo).name != Path(atual).name
                and (pasta_musicas / f.arquivo).is_file()]
    faixa = escolher_musica(clima, catalogo, ler_uso(pasta_musicas), duracao, chave)
    if faixa is None:
        raise ErroAjuste(f"não há outra música baixada para o clima {clima}")
    return faixa


def _trocar_a_musica(r: Rodada, corte: Corte, ajuste: Ajuste, pasta_musicas: Path) -> list[str]:
    destino = r.destino(corte)
    receita = ler_receita(destino / TRABALHO)
    musica = receita.musica
    if musica is None and not ajuste.clima:
        raise ErroAjuste("este corte está sem música: peça uma pelo clima")
    volume = ajuste.volume_db if ajuste.volume_db is not None else musica.volume_db if musica else -26.0
    if ajuste.clima:
        chave = f"{r.pasta.name}/{destino.name}"
        faixa = _outra_faixa(corte, ajuste.clima, musica.arquivo if musica else "", chave, duracao_principal(receita), pasta_musicas)
    elif Path(musica.arquivo).is_file():  # só o volume: a faixa e o crédito são os da receita, mesmo fora do catálogo
        faixa = Faixa(musica.titulo, corte.clima, 0.0, musica.arquivo, musica.credito)
    else:
        nome = Path(musica.arquivo).name
        faixa = next((f for f in ler_catalogo(pasta_musicas) if Path(f.arquivo).name == nome), None)
        if faixa is None:
            raise ErroAjuste(f"a música {musica.titulo or nome} não está mais no catálogo")
    avisos = _exigir(trocar_musica(r.pasta, corte.numero, faixa, volume, r.deps.refazer_video, base=r.pasta.parent,
                                   pasta_musicas=pasta_musicas))
    if ajuste.clima and ajuste.clima != corte.clima:
        aprovados = caminhos.garantir_escrita(r.pasta / "aprovados.json", base_extra=r.pasta)
        dados = json.loads(aprovados.read_text("utf-8"))
        for c in dados["cortes"]:
            if c.get("numero") == corte.numero:
                c["clima"] = ajuste.clima
        caminhos.gravar_atomico(aprovados, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    return avisos


def _mudar_as_imagens(r: Rodada, corte: Corte, ajuste: Ajuste) -> None:
    trabalho = r.destino(corte) / TRABALHO
    momentos = _momentos(r.destino(corte))
    for m in momentos:
        chave = chave_momento(m)
        if ajuste.sem_imagens or chave in ajuste.tirar_imagens:
            m.descartar, m.motivo = True, TIRADA
        elif chave in ajuste.trocar_fotos and m.busca != ajuste.trocar_fotos[chave]:
            m.tipo, m.descartar = "foto", False
            nova_busca(m, ajuste.trocar_fotos[chave])
    gravar_pedidos(trabalho, momentos)
    r.marcar(corte, f"{TRABALHO}/{PEDIDOS}")
    if ajuste.trocar_fotos:
        completar_imagens(r, corte)


def _mudar_os_textos(r: Rodada, corte: Corte, ajuste: Ajuste) -> list[str]:
    arquivo = r.destino(corte) / "post.md"
    musica = ler_receita(r.destino(corte) / TRABALHO).musica
    credito = no_idioma(musica.credito, fala.idioma()) if musica else ""
    novos = {c: t if c == "youtube_titulo" else julgamento._com_credito(t, credito) for c, t in ajuste.textos.items()}
    textos = replace(ler_post(arquivo), **novos)
    problemas = conferir_textos(textos, credito or None, julgamento.REDES)
    problemas += problemas_com_a_fala(novos, fala_da_legenda((r.destino(corte) / TRABALHO / "legenda.srt").read_text("utf-8")), credito=credito)
    if problemas:
        raise ErroAjuste("; ".join(problemas))
    with autoria.mantendo(r.destino(corte), "post.md", r.pasta):
        gravar_textos(arquivo, textos, base=r.pasta.parent)
    return atualizar_creditos(r.destino(corte), corte.numero, no_corte(r.destino(corte)), r.pasta)


@fala.no_idioma_do_episodio
def aplicar(
    pasta: Path, numero: int, ajuste: Ajuste | str, motor: Motor, deps: Dependencias | None = None, dono: bool = False,
    pasta_musicas: Path = MUSICAS, avisar: Callable[[str], None] = lambda _: None,
) -> Resultado:
    """Muda um corte pronto. `ajuste` em texto passa antes pelo motor. `dono`: o pedido veio de um clique no painel;
    sem ele, só mexe no que o automático fez e ninguém tocou."""
    deps, pasta = deps or Dependencias(), Path(pasta).resolve()
    andamento = Andamento(avisar, deps.agora)  # sem abrir(): o fazer.json continua contando a rodada do episódio
    try:
        corte = _corte(pasta, numero)
        destino = pasta_do_corte(pasta, corte)
        with trava(caminhos.garantir_escrita(pasta / TRAVA, base_extra=pasta), IDADE_DA_TRAVA):
            versao_anterior.recuperar(pasta)
            motivo = autoria.por_que_nao_refazer(destino, numero)
            if motivo and not dono:
                raise ErroAjuste(f"o corte {numero} {motivo}. Para mudar assim mesmo, use o painel")
            if isinstance(ajuste, str):
                avisar("Entendendo o pedido")
                ajuste = sem_agente(pasta, numero, ajuste) or interpretar(pasta, numero, ajuste, motor)
            if ajuste.vazio:
                raise ErroAjuste("nada para mudar")
            video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"])
            r = Rodada(pasta, video, motor, deps, andamento, Opcoes(fotos_livres=dono))  # pedir outra foto já é o ok para baixá-la
            avisos = _aplicar(r, corte, ajuste, Path(pasta_musicas), avisar)
            if motivo is None:
                autoria.registrar(destino, *autoria.VIGIADOS, CORTE_MP4, base=pasta)
            if ajuste.muda_o_video and deps.conferir is not None:
                avisar("Conferindo o corte")
                avisos += _conferir_de_novo(r, numero)
            if ajuste.muda_o_video:
                avisar("Separando os quadros da capa")
                separar_capas(r, corte)
    except Pendente as espera:
        return Resultado("esperando", quantas_esperam([espera]), pedidos=[espera])
    except Ocupado:
        return Resultado("erro", "Este episódio está sendo feito agora. Espere terminar.")
    except (ErroAjuste, ErroAgente, caminhos.EscritaProibida, OSError, ValueError, KeyError, TypeError) as erro:
        return Resultado("erro", str(erro) or type(erro).__name__)
    avisos += [a for c in andamento.dados["cortes"].values() for a in c["avisos"]]
    return Resultado("pronto", f"Corte {numero} refeito", list(dict.fromkeys(avisos)))


def _conferir_de_novo(r: Rodada, numero: int) -> list[str]:
    """Só avisa: consertar sozinho aqui poderia desfazer o que a pessoa acabou de pedir."""
    try:
        relatorio = r.deps.conferir(r.pasta, numero)
        anotar_conferencia(r.pasta, relatorio)
        return relatorio.avisos
    except (ErroMidia, OSError, ValueError, KeyError, TypeError, RuntimeError) as erro:
        return [f"não deu para conferir: {erro}"]


def _aplicar(r: Rodada, corte: Corte, ajuste: Ajuste, pasta_musicas: Path, avisar) -> list[str]:
    avisos: list[str] = []
    if ajuste.textos:
        avisar("Mudando os textos")
        avisos += _mudar_os_textos(r, corte, ajuste)
    if ajuste.sem_imagens or ajuste.tirar_imagens or ajuste.trocar_fotos:
        avisar("Mudando as imagens")
        _mudar_as_imagens(r, corte, ajuste)
    aparencia_de_antes: dict = {}
    enquadramento = r.destino(corte) / ENQUADRAMENTO
    tinha_enquadramento = enquadramento.is_file()
    if ajuste.visual:
        avisar("Mudando a aparência")
        tela_de_antes = mudar_visual.visual_do_corte(r.pasta, corte.numero).tela
        aparencia_de_antes = mudar_visual.mudar(r.pasta, corte, ajuste.visual, r.video, _nomes())
    muda_trecho = ajuste.inicio is not None or ajuste.fim is not None
    muda_frase = bool(ajuste.tirar_frases or ajuste.devolver_frases)
    muda_musica = bool(ajuste.clima) or ajuste.volume_db is not None
    try:
        if ajuste.visual and mudar_visual.visual_do_corte(r.pasta, corte.numero).tela != tela_de_antes:
            avisar("Enquadrando para o formato novo")
            avisos += _refazer_os_planos(r, corte, aparencia_de_antes)
        if muda_trecho:
            avisar("Mudando o começo e o fim")
            avisos += _trocar_o_trecho(r, corte, ajuste, pasta_musicas)
            aparencia_de_antes = {}  # a receita já é a do trecho novo: não há como voltar só a aparência
        if muda_frase:
            avisar("Mudando as frases")
            avisos += tirar.mudar(r, _corte(r.pasta, corte.numero), ajuste.tirar_frases, ajuste.devolver_frases, _nomes(),
                                  pasta_musicas)
            aparencia_de_antes = {}
        if muda_musica:
            avisar("Trocando a música")
            avisos += _trocar_a_musica(r, corte, ajuste, pasta_musicas)
        if ajuste.muda_o_video and not (muda_musica or muda_trecho or muda_frase):
            avisar("Montando o corte de novo")
            resultado = r.deps.remontar(r.pasta, corte.numero)
            if resultado.startswith("erro"):
                raise ErroAjuste(resultado.removeprefix("erro: "))
    except Exception:
        if aparencia_de_antes and not tinha_enquadramento:
            caminhos.garantir_escrita(enquadramento, base_extra=r.pasta).unlink(missing_ok=True)
        mudar_visual.desfazer(aparencia_de_antes)
        raise
    return avisos
