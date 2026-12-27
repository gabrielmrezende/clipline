import time
import urllib.parse
from datetime import datetime
from pathlib import Path

from esteira.publicar import credenciais
from esteira.publicar.credenciais import ErroConexao, pedir_segredo
from esteira.publicar.http import ErroIncerto, ErroRede, Resultado, json_de, pedir
from esteira.publicar.post import Textos

REDE = "instagram"
# A Meta tira cada versão do ar cerca de dois anos depois: https://developers.facebook.com/docs/graph-api/changelog/versions
VERSAO_GRAPH = "v27.0"
# A Meta documenta o envio direto do arquivo (upload_type=resumable) só para quem entra pelo Facebook. Quem entrou pelo
# Instagram continua pelo caminho de sempre, e uma recusa diz como trocar.
BASE = "https://graph.instagram.com"
BASE_DO_FACEBOOK = "https://graph.facebook.com"
DO_FACEBOOK = "EAA"  # como começa um token emitido pelo Facebook; o do Instagram começa com IG
MAIOR_ARQUIVO = 300 * 1024 * 1024  # limites do Reels pela API
MENOR_DURACAO, MAIOR_DURACAO = 3.0, 15 * 60.0
SEM_ENVIO_DIRETO = (
    "instagram: a Meta não aceitou o envio direto do arquivo por esta conexão. Conecte com um token do Facebook "
    "(docs/operacao.md, etapa 10) ou poste este vídeo pelo aplicativo"
)
UM_DIA = 86400
ESPERA = 10
CONSULTAS = 60  # 10 min
FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def _chamar(metodo: str, url: str, campos: dict | None = None, cabecalhos: dict | None = None, corpo: bytes | None = None) -> dict:
    if campos is not None:
        corpo, cabecalhos = urllib.parse.urlencode(campos).encode(), FORM
    try:
        _, _, resposta = pedir(metodo, url, corpo, cabecalhos)
    except ErroRede as erro:
        detalhe = erro.dados.get("error")
        if isinstance(detalhe, dict) and detalhe.get("code") == 190:
            raise ErroConexao("token vencido ou revogado", REDE) from None
        raise ErroRede(f"instagram: {erro}", erro.temporario, erro.codigo) from None
    return json_de(resposta)


def _base(token: str) -> str:
    return BASE_DO_FACEBOOK if token.startswith(DO_FACEBOOK) else BASE


def problemas_do_video(duracao: float, tamanho: int) -> list[str]:
    """O que o Instagram recusaria depois de receber o arquivo inteiro."""
    problemas = []
    if not MENOR_DURACAO <= duracao <= MAIOR_DURACAO:
        problemas.append(f"instagram: vídeo com {duracao:.0f} s; o Reels aceita de 3 s a 15 min")
    if tamanho > MAIOR_ARQUIVO:
        problemas.append(f"instagram: vídeo com {tamanho / 1024 / 1024:.0f} MB; o Reels aceita até 300 MB")
    return problemas


def _token() -> tuple[str, str]:
    token = credenciais.ler(REDE, "token")
    usuario = credenciais.ler(REDE, "user_id")
    if not token or not usuario:
        raise ErroConexao("conta não conectada", REDE)
    renovado = float(credenciais.ler(REDE, "renovado_em") or 0)
    if _base(token) == BASE and time.time() - renovado > UM_DIA:  # o token de Página, do Facebook, não se renova assim
        consulta = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
        novo = _chamar("GET", f"{BASE}/refresh_access_token?{consulta}").get("access_token")
        if not novo:
            raise ErroConexao("a Meta não renovou o token", REDE)
        token = novo
        credenciais.gravar(REDE, "token", token)
        credenciais.gravar(REDE, "renovado_em", str(time.time()))
    return token, usuario


class Instagram:
    def __init__(self, esperar=time.sleep):
        self.esperar = esperar

    def publicar(self, video: Path, textos: Textos, data: datetime, modo: str, ia: bool = False,
                 capa_ms: int | None = None) -> Resultado:
        token, usuario = _token()
        base = f"{_base(token)}/{VERSAO_GRAPH}"
        pedido = {
            "media_type": "REELS", "upload_type": "resumable", "caption": textos.instagram, "access_token": token,
            # O rótulo do próprio Instagram. O aviso no texto continua exigido pelo painel e pelo agendar.
            **({"is_ai_generated": "true"} if ia else {}),
            # O quadro da capa, em milissegundos; sem ele, o primeiro. cover_url pediria a imagem num servidor público.
            # https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media
            **({"thumb_offset": capa_ms} if capa_ms is not None else {}),
        }
        try:
            conteiner = _chamar("POST", f"{base}/{usuario}/media", pedido)
        except ErroRede as erro:
            if _base(token) == BASE and erro.codigo == 400 and any(p in str(erro).lower() for p in ("upload_type", "video_url", "resumable")):
                raise ErroRede(f"{SEM_ENVIO_DIRETO} ({erro})", False, erro.codigo) from None
            raise
        if not conteiner.get("id") or not conteiner.get("uri"):
            raise ErroRede(SEM_ENVIO_DIRETO if _base(token) == BASE else "instagram: resposta sem contêiner de envio", False)
        conteudo = Path(video).read_bytes()
        _chamar("POST", conteiner["uri"], cabecalhos={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(conteudo)),
        }, corpo=conteudo)
        consulta = urllib.parse.urlencode({"fields": "status_code", "access_token": token})
        for _ in range(CONSULTAS):
            estado = _chamar("GET", f"{base}/{conteiner['id']}?{consulta}").get("status_code")
            if estado == "FINISHED":
                break
            if estado in ("ERROR", "EXPIRED"):
                raise ErroRede(f"instagram: o Instagram recusou o vídeo ({estado})", False)
            self.esperar(ESPERA)
        else:
            raise ErroRede("instagram: tempo de processamento esgotado (10 min)", False)
        try:
            midia = _chamar("POST", f"{base}/{usuario}/media_publish", {"creation_id": conteiner["id"], "access_token": token})
        except ErroRede as erro:
            raise ErroIncerto(f"instagram: a publicação pode ter saído ({erro})") from None
        id_midia = midia.get("id")
        if not id_midia:
            raise ErroIncerto("instagram: publicação sem id; confira no app")
        campos = urllib.parse.urlencode({"fields": "permalink", "access_token": token})
        try:
            link = _chamar("GET", f"{base}/{id_midia}?{campos}").get("permalink", "")
        except ErroRede:
            link = ""  # o Reels já saiu; só o link falhou
        return Resultado("publicado", link, id_midia)


def _conta_do_facebook(token: str) -> tuple[str, str, str]:
    """(token da Página, id do Instagram, usuário). O token da Página, tirado de um token longo, não vence sozinho."""
    consulta = urllib.parse.urlencode({"fields": "name,access_token,instagram_business_account{id,username}", "access_token": token})
    paginas = _chamar("GET", f"{BASE_DO_FACEBOOK}/{VERSAO_GRAPH}/me/accounts?{consulta}").get("data") or []
    contas = [p for p in paginas if (p.get("instagram_business_account") or {}).get("id") and p.get("access_token")]
    if not contas:
        raise ErroConexao("nenhuma Página deste token tem um Instagram profissional ligado a ela", REDE)
    escolhida = contas[0]
    if len(contas) > 1:
        for n, p in enumerate(contas, 1):
            print(f"  {n}. @{p['instagram_business_account'].get('username', '?')} (Página {p.get('name', '?')})")
        resposta = input("Qual conta? Número: ").strip()
        if not resposta.isdigit() or not 1 <= int(resposta) <= len(contas):
            raise ErroConexao("nenhuma conta escolhida", REDE)
        escolhida = contas[int(resposta) - 1]
    conta = escolhida["instagram_business_account"]
    return escolhida["access_token"], str(conta["id"]), str(conta.get("username", "?"))


def conectar() -> None:
    token = pedir_segredo("Token do Instagram ou do Facebook (painel da Meta, Gerar token)")
    if token.startswith(DO_FACEBOOK):
        token, conta, usuario = _conta_do_facebook(token)
        credenciais.gravar(REDE, "token", token)
        credenciais.gravar(REDE, "user_id", conta)
        credenciais.gravar(REDE, "renovado_em", str(time.time()))
        print(f"Instagram conectado pelo Facebook: @{usuario}")
        return
    consulta = urllib.parse.urlencode({"fields": "user_id,username", "access_token": token})
    dados = _chamar("GET", f"{BASE}/{VERSAO_GRAPH}/me?{consulta}")
    if not dados.get("user_id"):
        raise ErroConexao("token não reconhecido pela Meta", REDE)
    credenciais.gravar(REDE, "token", token)
    credenciais.gravar(REDE, "user_id", str(dados["user_id"]))
    credenciais.gravar(REDE, "renovado_em", str(time.time()))
    print(f"Instagram conectado: @{dados.get('username', '?')}")
