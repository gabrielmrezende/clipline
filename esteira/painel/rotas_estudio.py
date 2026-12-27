"""As rotas da página Criar: escolher a Skill, enviar os arquivos, ver e mudar a proposta, prévia e exportação.

Tudo aqui é da pessoa que está no painel. Nada publica, e apagar um vídeo só o leva para a lixeira do Estúdio."""

import hashlib
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from esteira import caminhos, config, motor
from esteira.agente import ErroAgente
from esteira.aparencia import ESTILOS
from esteira.estudio import conferir_linha, cor, entrega, letreiro, linha as modelo, meus, operacoes, preferencias
from esteira.estudio import projeto as projetos, proposta, registro, renderizar, voz, voz_natural
from esteira.estudio.linha import ErroLinha, como_dict
from esteira.estudio_comandos import como_dict as skill_em_dict
from esteira.midia import ErroMidia, executar_ffmpeg
from esteira.painel.estudio import ATIVOS, Ocupado, Trabalhos

roteador = APIRouter(prefix="/api/estudio")

LIXEIRA = ".lixeira"
RECEBENDO = ".recebendo"
FOLGA_NO_DISCO = 2 * 1024**3
SERVIDOS = re.compile(r"midias/[^/\\]+|versoes/[a-z0-9_-]+\.mp4|previa\.mp4|video\.mp4|video-menor\.mp4|capa\.jpg|creditos\.txt")
MAIOR_QUADRO = 1080
AMOSTRA = ".amostra.jpg"
VOZES = ".vozes"  # a frase curta de cada voz, guardada depois da primeira vez que alguém a ouve
FRASE_DA_AMOSTRA = {
    "pt": "Oi! É assim que eu conto a sua história, do começo ao fim.",
    "en": "Hi! This is how I tell your story, from beginning to end.",
    "es": "¡Hola! Así cuento tu historia, de principio a fin.",
    "fr": "Bonjour ! Voici comment je raconte votre histoire, du début à la fin.",
}
_TRAVAS: dict[str, threading.Lock] = {}
_TRAVA_DAS_TRAVAS = threading.Lock()


def _trava(projeto: str) -> threading.Lock:
    """Uma mudança de cada vez em cada vídeo: duas abas não gravam uma por cima da outra."""
    with _TRAVA_DAS_TRAVAS:
        return _TRAVAS.setdefault(projeto, threading.Lock())


def _trabalhos(requisicao: Request) -> Trabalhos:
    return requisicao.app.state.estudio


def _projeto(identificador: str) -> projetos.Projeto:
    try:
        return projetos.achar(identificador)
    except projetos.ErroProjeto as erro:
        raise HTTPException(404, str(erro)) from None


def _recusar(erro: Exception) -> HTTPException:
    frase = str(erro)
    if "." not in frase.split(" ", 1)[0]:  # o nome de um arquivo fica como é
        frase = frase[:1].upper() + frase[1:]
    return HTTPException(422, frase + ("" if frase.endswith((".", "!", "?", ")")) else "."))


def _parado(requisicao: Request, projeto: projetos.Projeto) -> None:
    trabalho = _trabalhos(requisicao).ver(projeto.id)
    if trabalho and trabalho.estado in ATIVOS:
        raise HTTPException(409, "Este vídeo está sendo feito. Espere terminar ou pare antes de mudar.")


# --- o que a tela oferece --------------------------------------------------------------------------------------------------


@roteador.get("/opcoes")
def opcoes() -> dict:
    """O que dá para escolher num item da linha do tempo, e quem decide as propostas neste computador."""
    try:
        agente = motor.sem_conversa(config.atual().auto_motor)
    except ErroAgente:
        agente = ""
    return {
        "agente": agente, "estilos": [{"id": nome, "descricao": e.descricao} for nome, e in letreiro.ESTILOS.items()],
        "cores": [{"id": t.nome, "descricao": t.descricao} for t in cor.TRATAMENTOS.values()],
        "movimentos": list(modelo.MOVIMENTOS), "encaixes": list(modelo.ENCAIXES), "modos": list(modelo.MODOS_DO_TEXTO),
        "animacoes": list(modelo.ANIMACOES_DO_TEXTO), "transicoes": list(modelo.TRANSICOES),
        "areas_livres": conferir_linha.AREAS_LIVRES, "versoes": entrega.MAXIMO_DE_VERSOES}


# --- Skills ---------------------------------------------------------------------------------------------------------------


@roteador.get("/skills")
def skills() -> list[dict]:
    aprende = preferencias.ligado()
    return [skill_em_dict(s) | {"miniatura": _miniatura(s.id) is not None,
                               "retratos": [p.id for p in s.presets if _retrato(s, p.id)],
                               "momentos": next((n for n in range(9, 0, -1) if _miniatura(s.id, n)), 0), "costume": preferencias.costume(s.id), "aprende": aprende}
            | ({"estilos_dos_cortes": _estilos_dos_cortes(s)} if s.porta == "cortes" else {}) for s in registro.todas()]


def _estilos_dos_cortes(skill: registro.Skill) -> dict[str, str]:
    """{preset: estilo do `fazer --estilo`}: a Skill de cortes não abre projeto, o preset dela vira a aparência dos cortes."""
    pares = ((p.id, str(p.valores.get("estilo") or p.id)) for p in skill.presets)
    return {preset: estilo for preset, estilo in pares if estilo in ESTILOS}


def _miniatura(skill: str, momento: int = 1, idioma: str = "pt") -> Path | None:
    """O retrato da Skill num dos três momentos. Sem o do idioma pedido, o que houver."""
    achada = next((s for s in registro.todas() if s.id == skill), None)
    if achada is None:
        return None
    base = f"miniatura-{momento}" if momento > 1 else "miniatura"
    nomes = ([f"{base}.en.webp"] if idioma == "en" else []) + [f"{base}.webp"]
    return next((achada.pasta / n for n in nomes if (achada.pasta / n).is_file()), None)


@roteador.get("/skills/{skill}/miniatura.webp")
def miniatura(skill: str, momento: Annotated[int, Query(ge=1, le=9)] = 1, idioma: Literal["pt", "en"] = "pt") -> FileResponse:
    achada = _miniatura(skill, momento, idioma)
    if achada is None:
        raise HTTPException(404, "Esta Skill não tem miniatura.")
    return FileResponse(achada, media_type="image/webp", headers={"Cache-Control": "max-age=3600"})


def _retrato(skill: registro.Skill, estilo: str, idioma: str = "pt") -> Path | None:
    """Um quadro de um vídeo montado naquele estilo. Sem o do idioma pedido, o outro."""
    nomes = ([f"{estilo}.en.webp"] if idioma == "en" else []) + [f"{estilo}.webp"]
    return next((skill.pasta / "estilos" / n for n in nomes if (skill.pasta / "estilos" / n).is_file()), None)


@roteador.get("/skills/{skill}/estilos/{estilo}.webp")
def retrato(skill: str, estilo: str, idioma: Literal["pt", "en"] = "pt") -> FileResponse:
    dela = next((s for s in registro.todas() if s.id == skill), None)
    # Só um estilo que a Skill tem: o nome vem de fora e não pode virar caminho.
    achado = _retrato(dela, estilo, idioma) if dela and any(p.id == estilo for p in dela.presets) else None
    if achado is None:
        raise HTTPException(404, "Este estilo não tem imagem.")
    return FileResponse(achado, media_type="image/webp", headers={"Cache-Control": "max-age=3600"})


@roteador.delete("/skills/{skill}/estilos/{estilo}", status_code=204)
def tirar_estilo(skill: str, estilo: str) -> None:
    try:
        meus.tirar_estilo(skill, estilo)
    except meus.ErroMeu as erro:
        raise _recusar(erro) from None


class Aprender(BaseModel):
    ligado: bool


@roteador.put("/aprender", status_code=204)
def aprender(pedido: Aprender) -> None:
    preferencias.ligar(pedido.ligado)


@roteador.delete("/skills/{skill}/costume", status_code=204)
def esquecer(skill: str) -> None:
    preferencias.esquecer(skill)


# --- as vozes da narração -------------------------------------------------------------------------------------------------


@roteador.get("/vozes")
def vozes(idioma: str = "pt") -> dict:
    """As vozes do computador numa língua, a sugerida primeiro. Vazia: a narração não fala essa língua."""
    return {"vozes": [{"id": v.id, "nome": v.nome, "tom": v.tom, "idioma": v.idioma} for v in voz.vozes(idioma or "pt")],
            "regras": voz.REGRAS_DE_USO, "instalar": "" if voz_natural.disponivel() else voz.comando_de_baixar(natural=True)}


@roteador.get("/vozes/{id}/amostra")
def amostra_da_voz(id: str, idioma: str = "") -> FileResponse:
    """Uma frase curta nesta voz. `idioma`: a língua do vídeo; a mesma voz é ouvida nela, quando fala essa língua."""
    try:
        escolhida = voz.achar(id)
    except voz.ErroVoz as erro:
        raise HTTPException(404, _recusar(erro).detail) from None
    tipo = escolhida.id.partition("-")[2]
    escolhida = next((v for v in voz.vozes(idioma) if v.id.partition("-")[2] == tipo), escolhida)
    frase = FRASE_DA_AMOSTRA[escolhida.idioma]
    marca = hashlib.sha256(f"{frase}|{voz.PASTA}".encode()).hexdigest()[:8]  # outra frase ou outro modelo: outra amostra
    base = projetos.base()
    guardada = caminhos.garantir_escrita(base / VOZES / f"{escolhida.id}-{marca}.wav", base_extra=base)
    with _trava(VOZES):  # uma de cada vez: cada modelo aberto ocupa uns 300 MB
        if not guardada.is_file():
            try:
                voz.narrar(frase, escolhida, guardada)
            except voz.ErroVoz as erro:  # o modelo ou o pacote que falta: a frase diz o que fazer e acaba no comando
                raise HTTPException(409, _recusar(erro).detail.removesuffix(".")) from None
            except (OSError, RuntimeError) as erro:
                raise HTTPException(500, f"Não consegui gerar a amostra desta voz: {erro}") from None
    return FileResponse(guardada, media_type="audio/wav", headers={"Cache-Control": "max-age=3600"})


# --- projetos -------------------------------------------------------------------------------------------------------------


class Novo(BaseModel):
    skill: str
    nome: str = Field("", max_length=120)
    preset: str = ""
    formato: str = ""
    idioma: str = Field("", max_length=12)
    pedido: str = Field("", max_length=2000)
    ajustes: dict[str, object] = {}


class Mudado(BaseModel):
    nome: str | None = Field(None, max_length=120)
    preset: str | None = None
    formato: str | None = None
    idioma: str | None = Field(None, max_length=12)
    pedido: str | None = Field(None, max_length=2000)
    ajustes: dict[str, object] | None = None


class Aproveitado(BaseModel):
    skill: str
    usar: Literal["material", "video"] = "material"
    nome: str = Field("", max_length=120)
    preset: str = ""


class Digitado(BaseModel):
    papel: str = Field(pattern=r"[a-z_]{2,30}")
    texto: str = Field(max_length=50_000)


class Arrumado(BaseModel):
    papel: str = Field("", max_length=30)
    posicao: int | None = Field(None, ge=0, le=500)


class Pedido(BaseModel):
    faz: Literal["proposta", "outra", "previa", "video", "versoes"]
    presets: list[str] = Field([], max_length=entrega.MAXIMO_DE_VERSOES)
    qualidade: Literal["leve", "normal", "maxima"] = "normal"
    ate_mb: float = Field(0, ge=0, le=4000)  # só com "video": faz também a cópia que cabe nisto


class EstiloNovo(BaseModel):
    nome: str = Field(min_length=1, max_length=60)



class Mudancas(BaseModel):
    mudancas: list[dict] = Field(min_length=1, max_length=50)


def _marca(p: projetos.Projeto, nome: str) -> str | None:
    """O endereço de um arquivo do projeto, com a hora dele: quando ele muda, o navegador busca de novo."""
    try:
        return f"/api/estudio/projetos/{p.id}/arquivo/{nome}?v={(p.pasta / nome).stat().st_mtime_ns // 1_000_000}"
    except OSError:
        return None


def _resumo(requisicao: Request, p: projetos.Projeto) -> dict:
    trabalho = _trabalhos(requisicao).ver(p.id)
    return {
        "id": p.id, "nome": p.nome, "skill": p.skill, "preset": p.preset, "formato": p.formato, "criado": p.criado,
        "capa": _marca(p, entrega.CAPA), "video": _marca(p, projetos.FINAL),
        "amostra": (_marca(p, projetos.PREVIA) or "").replace(f"arquivo/{projetos.PREVIA}", "amostra.jpg") or None,
        "etapa": _etapa(p), "trabalho": _trabalho(trabalho)}


def _etapa(p: projetos.Projeto) -> str:
    """Até onde este vídeo já foi: é o que a lista mostra e onde a pessoa continua."""
    if (p.pasta / projetos.FINAL).is_file():
        return "exportado"
    if (p.pasta / projetos.PROPOSTA).is_file():
        return "proposta"
    try:
        return "arquivos" if projetos.faltas(p) else "montar"
    except registro.ErroSkill:  # a Skill saiu do programa: o projeto continua na lista, para ver e apagar
        return "sem skill"


def _trabalho(trabalho) -> dict | None:
    return None if trabalho is None else {
        "faz": trabalho.faz, "estado": trabalho.estado, "etapa": trabalho.etapa, "quanto": trabalho.quanto, "mensagem": trabalho.mensagem}


def _inteiro(requisicao: Request, p: projetos.Projeto) -> dict:
    plano = proposta.ler_plano(p)
    try:
        faltas, em_dia = projetos.faltas(p), proposta.em_dia(p)
    except registro.ErroSkill:  # a Skill saiu do programa: o vídeo ainda abre, para ver, baixar e apagar
        faltas, em_dia = [], True
    saida = _resumo(requisicao, p) | {
        "idioma": p.idioma, "pedido": p.pedido, "ajustes": dict(p.ajustes), "faltas": faltas,
        "materiais": [{"papel": m.papel, "arquivo": m.arquivo, "nome": m.nome, "tipo": m.tipo, "url": _marca(p, m.arquivo),
                       "texto": _texto(p, m) if m.tipo == "texto" else None} for m in p.materiais],
        "em_dia": em_dia, "origem": plano.get("origem", ""), "avisos": plano.get("avisos", []), "creditos": plano.get("creditos", []),
        "linha": None, "decisoes": [], "problemas": [], "perdidas": [], "pode_desfazer": False, "pode_refazer": False,
        "previa": None, "pronto": None, "versoes": [
            {"preset": f.stem, "url": _marca(p, f"{entrega.VERSOES}/{f.name}")} for f in sorted((p.pasta / entrega.VERSOES).glob("*.mp4"))]}
    try:
        linha, perdidas = proposta.atual(p)
        historico = operacoes.ler(p.pasta / operacoes.ARQUIVO)
    except (projetos.ErroProjeto, ErroLinha, operacoes.ErroMudanca):
        return saida
    previa = _marca(p, projetos.PREVIA)
    return saida | {
        "linha": como_dict(linha), "perdidas": perdidas, "decisoes": proposta.explicar(linha),
        "problemas": [{"nivel": x.nivel, "mensagem": str(x)} for x in proposta.problemas(linha, p.pasta)],
        "pode_desfazer": bool(historico.feitas), "pode_refazer": bool(historico.desfeitas),
        "previa": {"url": previa, "atual": entrega.previa_em_dia(p, linha)} if previa else None, "pronto": entrega.pronto(p)}


def _texto(p: projetos.Projeto, m: projetos.Material) -> str:
    try:
        return (p.pasta / m.arquivo).read_text("utf-8-sig", errors="replace")
    except OSError:
        return ""


@roteador.get("/projetos")
def listar(requisicao: Request) -> list[dict]:
    return [_resumo(requisicao, p) for p in projetos.todos()]


@roteador.post("/projetos", status_code=201)
def criar(requisicao: Request, novo: Novo) -> dict:
    try:
        p = projetos.criar(novo.skill, novo.nome, (), novo.preset, novo.formato, novo.idioma, novo.pedido, novo.ajustes)
    except (projetos.ErroProjeto, registro.ErroSkill) as erro:
        raise _recusar(erro) from None
    return _inteiro(requisicao, p)


@roteador.get("/projetos/{id}")
def ver(requisicao: Request, id: str) -> dict:
    return _inteiro(requisicao, _projeto(id))


@roteador.post("/projetos/{id}/aproveitar", status_code=201)
def aproveitar(requisicao: Request, id: str, novo: Aproveitado) -> dict:
    """Outro vídeo, noutra Skill, com os mesmos arquivos ou com o vídeo pronto deste. Este não muda."""
    try:
        p, sobraram = projetos.aproveitar(_projeto(id), novo.skill, novo.usar, novo.nome, preset=novo.preset)
    except (projetos.ErroProjeto, registro.ErroSkill) as erro:
        raise _recusar(erro) from None
    return _inteiro(requisicao, p) | {"sobraram": sobraram}


@roteador.get("/projetos/{id}/andamento")
def andamento(requisicao: Request, id: str) -> dict | None:
    return _trabalho(_trabalhos(requisicao).ver(_projeto(id).id))


@roteador.patch("/projetos/{id}")
def mudar(requisicao: Request, id: str, mudado: Mudado) -> dict:
    with _trava(id):
        p = _projeto(id)
        _parado(requisicao, p)
        campos = {k: v for k, v in mudado.model_dump(exclude_unset=True).items() if v is not None}
        try:
            p = projetos.mudar(p, **campos)
        except (projetos.ErroProjeto, registro.ErroSkill) as erro:
            raise _recusar(erro) from None
        return _inteiro(requisicao, p)


@roteador.delete("/projetos/{id}")
def apagar(requisicao: Request, id: str) -> dict:
    """Vai para a lixeira do Estúdio, de onde dá para voltar. Nada é apagado de verdade daqui."""
    with _trava(id):
        p = _projeto(id)
        _parado(requisicao, p)
        lixeira = caminhos.garantir_escrita(p.pasta.parent / LIXEIRA, base_extra=p.pasta.parent)
        lixeira.mkdir(exist_ok=True)
        destino = lixeira / f"{p.id}--{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            p.pasta.rename(destino)
        except OSError:
            raise HTTPException(409, "Um arquivo deste vídeo está aberto em outro programa. Feche e tente de novo.") from None
        return {"lixeira": str(destino), "voltar": destino.name}


@roteador.post("/lixeira/{nome}/voltar")
def voltar_da_lixeira(requisicao: Request, nome: str) -> dict:
    if not re.fullmatch(r"[a-z0-9-]{1,60}--\d{8}-\d{6}", nome):
        raise HTTPException(404, "Não achei este vídeo na lixeira.")
    base = projetos.base()
    origem, destino = base / LIXEIRA / nome, base / nome.rsplit("--", 1)[0]
    if not origem.is_dir():
        raise HTTPException(404, "Não achei este vídeo na lixeira.")
    if destino.exists():
        raise HTTPException(409, "Já existe outro vídeo com este nome.")
    origem.rename(destino)
    return _inteiro(requisicao, _projeto(destino.name))


# --- arquivos -------------------------------------------------------------------------------------------------------------


@roteador.put("/projetos/{id}/midias", status_code=201)
async def enviar(requisicao: Request, id: str, nome: str, papel: str = "", no_lugar_de: str = "") -> dict:
    """O arquivo vem no corpo do pedido, em pedaços: um vídeo de vários gigas não passa pela memória. `no_lugar_de` é o
    arquivo que ele substitui; o antigo só sai se o novo for aceito."""
    p = _projeto(id)
    _parado(requisicao, p)
    curto = re.split(r"[/\\]", nome)[-1].strip()[:150]
    if not curto or curto.startswith("."):
        raise HTTPException(422, "O arquivo precisa de um nome.")
    try:
        tamanho = int(requisicao.headers.get("content-length") or 0)
    except ValueError:
        tamanho = 0
    if tamanho and tamanho + FOLGA_NO_DISCO > shutil.disk_usage(p.pasta).free:
        raise HTTPException(413, "Não há espaço em disco para este arquivo.")
    pasta = caminhos.garantir_escrita(p.pasta / RECEBENDO, base_extra=p.pasta)
    pasta.mkdir(exist_ok=True)
    provisorio = pasta / f"{secrets.token_hex(6)}{Path(curto).suffix.lower()}"
    try:
        with provisorio.open("wb") as destino:
            async for parte in requisicao.stream():
                await run_in_threadpool(destino.write, parte)

        def guardar() -> projetos.Projeto:
            with _trava(id):
                return projetos.adicionar(_projeto(id), provisorio, papel, curto, no_lugar_de and f"{projetos.MIDIAS}/{no_lugar_de}")

        p = await run_in_threadpool(guardar)
    except projetos.ErroProjeto as erro:
        raise _recusar(ValueError(str(erro).replace(provisorio.name, curto))) from None
    except OSError as erro:
        raise HTTPException(507, f"Não consegui guardar o arquivo: {erro.strerror or erro}.") from None
    finally:
        provisorio.unlink(missing_ok=True)
        if pasta.is_dir() and not any(pasta.iterdir()):
            pasta.rmdir()
    return await run_in_threadpool(_inteiro, requisicao, p)


@roteador.put("/projetos/{id}/texto")
def digitar(requisicao: Request, id: str, digitado: Digitado) -> dict:
    with _trava(id):
        p = _projeto(id)
        _parado(requisicao, p)
        entrada = next((e for e in registro.achar(p.skill).entradas if e.papel == digitado.papel), None)
        if entrada is None or "texto" not in entrada.tipos:
            raise HTTPException(422, "Esta Skill não usa este texto.")
        if not digitado.texto.strip():
            for m in [m for m in p.do_papel(digitado.papel) if m.tipo == "texto"]:
                p = projetos.tirar(p, m.arquivo)
        else:
            p = projetos.escrever_texto(p, digitado.papel, digitado.texto)
        return _inteiro(requisicao, p)


@roteador.patch("/projetos/{id}/midias/{arquivo}")
def arrumar(requisicao: Request, id: str, arquivo: str, arrumado: Arrumado) -> dict:
    with _trava(id):
        p = _projeto(id)
        _parado(requisicao, p)
        try:
            return _inteiro(requisicao, projetos.arrumar(p, f"{projetos.MIDIAS}/{arquivo}", arrumado.papel, arrumado.posicao))
        except projetos.ErroProjeto as erro:
            raise _recusar(erro) from None


@roteador.delete("/projetos/{id}/midias/{arquivo}")
def tirar(requisicao: Request, id: str, arquivo: str) -> dict:
    with _trava(id):
        p = _projeto(id)
        _parado(requisicao, p)
        try:
            return _inteiro(requisicao, projetos.tirar(p, f"{projetos.MIDIAS}/{arquivo}"))
        except projetos.ErroProjeto as erro:
            raise HTTPException(404, str(erro)) from None
        except OSError:
            raise HTTPException(409, "O arquivo está em uso. Tente de novo em instantes.") from None


@roteador.get("/projetos/{id}/arquivo/{nome:path}")
def arquivo(id: str, nome: str, baixar: bool = False) -> FileResponse:
    p = _projeto(id)
    caminho = p.pasta / nome
    if not SERVIDOS.fullmatch(nome) or ".." in nome or not caminho.is_file():
        raise HTTPException(404, "Não encontrado.")
    if nome.startswith("midias/") and nome not in {m.arquivo for m in p.materiais}:
        raise HTTPException(404, "Não encontrado.")
    extra = {"filename": f"{p.id}{caminho.suffix}"} if baixar else {}
    return FileResponse(caminho, headers={"Cache-Control": "no-cache"}, **extra)


@roteador.get("/projetos/{id}/amostra.jpg")
def amostra(id: str) -> FileResponse:
    """A capa de um vídeo que ainda não foi exportado: um quadro da prévia, guardado até ela mudar. O celular não mostra
    quadro nenhum de um vídeo que ninguém tocou."""
    p = _projeto(id)
    previa, guardada = p.pasta / projetos.PREVIA, caminhos.garantir_escrita(p.pasta / AMOSTRA, base_extra=p.pasta)
    if not previa.is_file():
        raise HTTPException(404, "Este vídeo ainda não tem prévia.")
    with _trava(f"{id}/{AMOSTRA}"):
        if not guardada.is_file() or guardada.stat().st_mtime < previa.stat().st_mtime:
            try:
                # Um instante depois do começo: o primeiro quadro costuma ser o mais vazio.
                executar_ffmpeg(["-y", "-ss", "0.6", "-i", str(previa), "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "4", str(guardada)])
            except ErroMidia as erro:
                raise _recusar(erro) from None
    return FileResponse(guardada, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


# --- a edição -------------------------------------------------------------------------------------------------------------


@roteador.post("/projetos/{id}/mudar")
def mudar_a_linha(requisicao: Request, id: str, pedido: Mudancas) -> dict:
    with _trava(id):
        p = _projeto(id)
        _parado(requisicao, p)
        try:
            proposta.mudar(p, *(operacoes.de_pedido(m) for m in pedido.mudancas))
        except (operacoes.ErroMudanca, projetos.ErroProjeto, ErroLinha) as erro:
            raise _recusar(erro) from None
        return _inteiro(requisicao, p)


@roteador.post("/projetos/{id}/{sentido}")
def voltar(requisicao: Request, id: str, sentido: Literal["desfazer", "refazer"]) -> dict:
    with _trava(id):
        p = _projeto(id)
        _parado(requisicao, p)
        try:
            proposta.voltar(p, refazer=sentido == "refazer")
        except (operacoes.ErroMudanca, ErroLinha) as erro:
            raise _recusar(erro) from None
        return _inteiro(requisicao, p)


@roteador.get("/projetos/{id}/quadro/{numero}.jpg")
def quadro(id: str, numero: int, largura: int = 360) -> Response:
    """Um quadro da edição como ela está agora, sem montar a prévia: é o que mostra o efeito de um ajuste na hora."""
    import cv2

    p = _projeto(id)
    try:
        linha, _ = proposta.atual(p)
        if not 0 <= numero < linha.duracao:
            raise HTTPException(404, "Este quadro não existe.")
        w = max(90, min(MAIOR_QUADRO, largura)) // 2 * 2
        h = round(w * linha.altura / linha.largura) // 2 * 2
        imagem = renderizar.desenhar(linha, p.pasta, numero, w, h, p.idioma or "pt")
    except (projetos.ErroProjeto, ErroLinha, ErroMidia) as erro:
        raise _recusar(erro) from None
    _, dados = cv2.imencode(".jpg", imagem, [cv2.IMWRITE_JPEG_QUALITY, 86])
    return Response(dados.tobytes(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


# --- os trabalhos ---------------------------------------------------------------------------------------------------------


def _pedir(requisicao: Request, p: projetos.Projeto, faz: str, opcoes: tuple[str, ...] = ()) -> dict:
    if falta := projetos.faltas(p):
        raise HTTPException(422, "Antes, envie: " + "; ".join(falta) + ".")
    try:
        return _trabalho(_trabalhos(requisicao).pedir(p.id, faz, opcoes))
    except Ocupado as erro:
        raise HTTPException(409, str(erro)) from None


@roteador.post("/projetos/{id}/fazer/agora", status_code=202)
def fazer(requisicao: Request, id: str, pedido: Pedido) -> dict:
    p = _projeto(id)
    try:
        skill = registro.achar(p.skill)
    except registro.ErroSkill as erro:
        raise _recusar(erro) from None
    if estranhos := [x for x in pedido.presets if x not in {q.id for q in skill.presets}]:
        raise HTTPException(422, f"O preset {estranhos[0]} não existe nesta Skill.")
    opcoes = tuple(parte for x in pedido.presets for parte in ("--versao", x)) if pedido.faz == "versoes" else ()
    if pedido.faz == "versoes" and pedido.presets:
        opcoes = (*opcoes, "--versoes", str(max(2, len(pedido.presets))))
    if pedido.faz == "video":
        opcoes = ("--qualidade", pedido.qualidade, *(("--ate-mb", f"{pedido.ate_mb:g}") if pedido.ate_mb else ()))
    return _pedir(requisicao, p, pedido.faz, opcoes)


@roteador.post("/projetos/{id}/estilo/guardar", status_code=201)
def guardar_estilo(id: str, novo: EstiloNovo) -> dict:
    """O estilo e os ajustes deste vídeo, guardados com um nome para os próximos."""
    try:
        return {"id": projetos.guardar_estilo(_projeto(id), novo.nome)}
    except (meus.ErroMeu, registro.ErroSkill) as erro:
        raise _recusar(erro) from None


@roteador.post("/projetos/{id}/escolher/{preset}", status_code=202)
def escolher(requisicao: Request, id: str, preset: str) -> dict:
    """Fica com uma das versões: o preset dela, com o mesmo plano, sem perguntar de novo ao agente."""
    p = _projeto(id)
    _parado(requisicao, p)
    try:
        projetos.com(p, preset=preset)
    except registro.ErroSkill as erro:
        raise _recusar(erro) from None
    return _pedir(requisicao, p, "escolher", ("--preset", preset))


@roteador.post("/projetos/{id}/fazer/parar")
def parar(requisicao: Request, id: str) -> dict | None:
    p = _projeto(id)
    if not _trabalhos(requisicao).parar(p.id):
        raise HTTPException(409, "Nada está sendo feito neste vídeo.")
    return _trabalho(_trabalhos(requisicao).ver(p.id))
