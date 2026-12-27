"""`esteira doctor` (o ambiente está pronto?) e `esteira status` (em que etapa está cada corte?).

Os dois servem ao dono, ao painel e ao Claude Code: dizem o que falta e qual o próximo comando.
Nenhum deles mostra um segredo; no máximo diz se ele existe.
"""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from esteira import caminhos

COM_O_PREPARAR = "rode clipline preparar"


@dataclass
class Item:
    nome: str
    estado: str  # "ok" | "aviso" | "falta"
    detalhe: str = ""

    def como_dict(self) -> dict:
        return asdict(self)


def _tem_modulo(nome: str) -> bool:
    try:
        return importlib.util.find_spec(nome) is not None
    except (ImportError, ValueError):
        return False


def _perguntar_ao_ffmpeg(*argumentos: str, nome: str = "ffmpeg") -> str:
    """A saída do programa, ou "" se ele não existe, falhou ou travou."""
    from esteira.midia import binario

    try:
        saida = subprocess.run([binario(nome), *argumentos], capture_output=True, text=True, errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return saida.stdout if saida.returncode == 0 else ""


def _ffmpeg() -> list[Item]:
    itens = []
    for nome in ("ffmpeg", "ffprobe"):
        versao = _perguntar_ao_ffmpeg("-version", nome=nome).split("\n")[0]
        itens.append(Item(nome, "ok" if versao else "falta", versao or f"não encontrado: {COM_O_PREPARAR}, ou coloque {nome} "
                          "em bin/ ou no PATH"))
    if itens[0].estado != "ok":
        return itens
    if any(linha.split()[1:2] == ["ass"] for linha in _perguntar_ao_ffmpeg("-hide_banner", "-filters").splitlines()):
        itens.append(Item("ffmpeg com legenda", "ok", "filtro ass (libass)"))
    else:
        itens.append(Item("ffmpeg com legenda", "falta", "este ffmpeg veio sem o filtro ass (libass), e a legenda não sai: "
                          f"{COM_O_PREPARAR}. No macOS, a fórmula é ffmpeg-full"))
    encoders = _perguntar_ao_ffmpeg("-hide_banner", "-encoders")
    if "h264_nvenc" in encoders:
        itens.append(Item("NVENC", "ok", "ffmpeg com h264_nvenc (sem GPU NVIDIA, o render recua para libx264)"))
    elif "libx264" in encoders:
        itens.append(Item("NVENC", "aviso", "sem h264_nvenc: o render usa libx264 (mais lento)"))
    else:
        itens.append(Item("ffmpeg com H.264", "falta", "este ffmpeg não grava H.264 (libx264): instale o ffmpeg completo"))
    return itens


def ffmpeg_serve() -> bool:
    """Existe, põe legenda e grava H.264?"""
    return all(i.estado != "falta" for i in _ffmpeg())


def tem_placa_nvidia() -> bool:
    """O driver da NVIDIA responde e lista uma placa? Não diz se as bibliotecas do CUDA estão instaladas."""
    programa = shutil.which("nvidia-smi")
    if programa is None:
        return False
    try:
        saida = subprocess.run([programa, "-L"], capture_output=True, text=True, errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return saida.returncode == 0 and "GPU 0" in saida.stdout


def _gpu(tem_cuda: Callable[[], bool] | None = None, tem_placa: Callable[[], bool] = tem_placa_nvidia) -> list[Item]:
    tem_whisper = _tem_modulo("faster_whisper")
    itens = [Item("faster-whisper", "ok" if tem_whisper else "falta",
                  "transcrição" if tem_whisper else "não instalado, e sem ele não há transcrição: rode o instalador de novo")]
    if tem_whisper:
        if tem_cuda is None:
            from esteira.transcrever import cuda_disponivel as tem_cuda
        if tem_cuda():
            itens.append(Item("GPU da transcrição", "ok", "GPU NVIDIA com cuBLAS: large-v3 na GPU"))
        elif tem_placa():
            itens.append(Item("GPU da transcrição", "aviso", "há uma placa NVIDIA, mas faltam as bibliotecas do CUDA 12: "
                              f'{COM_O_PREPARAR}, ou pip install -e ".[gpu]" (1,3 GB). Sem elas, a transcrição usa a CPU, '
                              "bem mais lenta"))
        else:
            itens.append(Item("GPU da transcrição", "aviso", "sem GPU NVIDIA com o driver instalado: o "
                              "transcrever usa a CPU (medium, bem mais lento)"))
    if _tem_modulo("torch"):
        try:
            import torch

            itens.append(Item("CUDA", "ok" if torch.cuda.is_available() else "aviso",
                              torch.cuda.get_device_name(0) if torch.cuda.is_available() else "torch sem GPU: vozes vai ser lento"))
        except Exception as erro:  # torch quebrado por DLL faltando, por exemplo
            itens.append(Item("CUDA", "aviso", f"torch não carregou: {type(erro).__name__}"))
    return itens + [_quem_fala()]


def _quem_fala() -> Item:
    from esteira import vozes_locais

    nome = "separar quem fala"
    if _tem_modulo("pyannote.audio") and os.environ.get("HF_TOKEN"):
        return Item(nome, "ok", "com o pyannote e o HF_TOKEN")
    if vozes_locais.disponivel() and not vozes_locais.faltando():
        return Item(nome, "ok", "neste computador, sem conta")
    return Item(nome, "aviso", f"sem isso, o quadro segue o rosto que aparece, e não quem está falando: {COM_O_PREPARAR} (55 MB)")


ORIGEM_DA_RAIZ = {
    "padrão": "padrão: a pasta acima do repositório",
    "clipline.toml": "[pastas] raiz do clipline.toml",
    "CLIPLINE_RAIZ": "variável de ambiente CLIPLINE_RAIZ",
}


def _configuracao() -> tuple[list[Item], object | None]:
    """O clipline.toml e a Config lida dele (None se estiver quebrado)."""
    from esteira import config

    erro = caminhos.ERRO_CONFIG
    ajustes = None
    if not erro:
        try:
            ajustes = config.atual()
        except config.ErroConfig as falha:
            erro = str(falha)
    if erro:
        return [Item("clipline.toml", "falta", f"{erro} (nada é gravado até corrigir)")], None
    if config.ARQUIVO.is_file():
        return [Item("clipline.toml", "ok", str(config.ARQUIVO))], ajustes
    return [Item("clipline.toml", "ok", "ausente: valem os padrões (modelo em clipline.exemplo.toml)")], ajustes


def _glossario(arquivo: Path) -> Item:
    from esteira.transcrever import carregar_glossario

    papel = "nomes da transcrição e pessoas reais (glossario.md na pasta de contexto)"
    if not arquivo.is_file():
        return Item("glossário", "falta", papel)
    try:
        tem_nomes = bool(carregar_glossario(arquivo))
    except (OSError, ValueError) as erro:
        return Item("glossário", "aviso", f"não deu para ler {arquivo}: {erro}")
    return Item("glossário", "ok", papel) if tem_nomes else Item(
        "glossário", "aviso", f"ainda sem nomes: escreva em {arquivo} quem apresenta, para a legenda acertar a grafia")


def _pastas() -> list[Item]:
    """As pastas em uso, de onde vieram e se existem."""
    origem = ORIGEM_DA_RAIZ.get(caminhos.PASTAS.origem_raiz, caminhos.PASTAS.origem_raiz)
    raiz = caminhos.RAIZ
    itens = [Item("pasta raiz", "ok" if raiz.is_dir() else "falta",
                  f"{raiz} ({origem})" if raiz.is_dir() else f"{raiz} não existe ({origem}); rode clipline init")]
    contexto = caminhos.CONTEXTO
    itens.append(Item("pasta de contexto", "ok" if contexto.is_dir() else "falta",
                      str(contexto) if contexto.is_dir() else f"{contexto} não existe; rode clipline init "
                      "ou copie Contexto.exemplo/ para lá"))
    itens.append(_glossario(contexto / "glossario.md"))
    for nome, pasta, papel in (
        ("pasta de programas", caminhos.PROGRAMAS, "episódios gravados, só leitura"),
        ("pasta de cortes", caminhos.CORTES, "saída da esteira"),
        ("pasta de identidade", caminhos.IDENTIDADE, "logo e encerramentos"),
    ):
        itens.append(Item(nome, "ok" if pasta.is_dir() else "aviso",
                          f"{pasta} ({papel})" if pasta.is_dir() else f"{pasta} não existe ({papel})"))
    if caminhos.ENTRADA.is_dir():  # opcional: só aparece para quem já baixou por link
        itens.append(Item("pasta de entrada", "ok", f"{caminhos.ENTRADA} (vídeos baixados com baixar)"))
    return itens


def _identidade(ajustes) -> list[Item]:
    """Nome, arroba, encerramentos, logo e sobreposição em uso; avisa quando falta dizer quais são."""
    from esteira import canal, config

    itens = []
    if ajustes is not None:
        if ajustes.canal == config.Config().canal or not ajustes.arroba:
            itens.append(Item("identidade do canal", "aviso",
                              f"{ajustes.canal} ({ajustes.arroba or 'sem arroba'}): rode clipline init para pôr o nome e a "
                              "arroba do seu canal"))
        else:
            itens.append(Item("identidade do canal", "ok", f"{ajustes.canal} ({ajustes.arroba})"))
    encerramentos = caminhos.ENCERRAMENTOS
    faltando = [e.name for e in encerramentos if not e.is_file()]
    guardados = [] if encerramentos else canal.encerramentos_encontrados(caminhos.IDENTIDADE)
    if guardados:
        itens.append(Item("encerramentos", "aviso", f"há {len(guardados)} vídeos em Encerramentos/ que nenhum corte usa: "
                          "liste-os em [identidade] encerramentos, no clipline.toml"))
    elif not encerramentos:
        itens.append(Item("encerramentos", "ok", "nenhum: os cortes terminam sem vídeo de encerramento"))
    else:
        itens.append(Item("encerramentos", "ok" if not faltando else "aviso",
                          f"{len(encerramentos)} vídeos, todos presentes" if not faltando
                          else f"faltam: {', '.join(faltando)}"))
    logo = caminhos.LOGO
    itens.append(Item("logo", "ok" if logo.is_file() else "aviso",
                      str(logo) if logo.is_file() else f"não encontrada: {logo} (cartão de notícia e sobreposição)"))
    if ajustes is not None:
        sobreposicao = caminhos.sobreposicao_do_canal(ajustes.arroba, ajustes.cor)
        if sobreposicao is None:
            detalhe, estado = "nenhuma: nada por cima do encerramento", "ok"
        elif sobreposicao.is_file():
            detalhe, estado = str(sobreposicao), "ok"
        elif sobreposicao.parent == caminhos.AUTOMACAO / "assets":
            detalhe, estado = f"{sobreposicao} (gerada da logo e da arroba na primeira montagem)", "ok"
        else:
            detalhe, estado = f"não encontrada: {sobreposicao} ([identidade] sobreposicao)", "aviso"
        itens.append(Item("sobreposição", estado, detalhe))
        prefixo = ajustes.credenciais_prefixo
        padrao = " (padrão)" if prefixo == config.Config().credenciais_prefixo else ""
        itens.append(Item("credenciais", "ok", f"prefixo {prefixo}{padrao} no Gerenciador de Credenciais"))
    return itens


def _musicas(pasta: Path) -> list[Item]:
    """O catálogo vem do git; os .mp3, não. Sem eles, os cortes saem sem música."""
    from esteira.musica import ler_catalogo

    if not (pasta / "catalogo.json").is_file():
        return [Item("musicas/catalogo.json", "aviso", "biblioteca de música: musicas propor e musicas baixar")]
    try:
        faixas = ler_catalogo(pasta)
    except (OSError, ValueError, TypeError) as erro:
        return [Item("musicas/catalogo.json", "falta", f"ilegível: {erro}")]
    no_disco = sum((pasta / f.arquivo).is_file() for f in faixas)
    if faixas and no_disco == len(faixas):
        return [Item("músicas", "ok", f"{len(faixas)} faixas no disco")]
    faltam = len(faixas) - no_disco
    return [Item("músicas", "aviso", f"{faltam} de {len(faixas)} faixas do catálogo sem o .mp3: {COM_O_PREPARAR}. Sem "
                 "elas, os cortes saem sem música")]


def modelo_inteiro(arquivo: Path, minimo: int) -> bool:
    """Um .onnx de verdade, e não a página do GitHub, o ponteiro do git-lfs ou um download pela metade."""
    try:
        with Path(arquivo).open("rb") as conteudo:
            return conteudo.read(1) == b"\x08" and Path(arquivo).stat().st_size >= minimo
    except OSError:
        return False


def _arquivos() -> list[Item]:
    from esteira.preparar import ROSTOS, TEXTO

    itens = []
    for arquivo, _ in ROSTOS:
        nome = f"modelos/{arquivo.destino.name}"
        if modelo_inteiro(arquivo.destino, arquivo.bytes):
            itens.append(Item(nome, "ok", "acha os rostos (modelos/LEIA.md)"))
        else:
            motivo = "chegou incompleto ou não é o modelo" if arquivo.destino.exists() else "não está no computador"
            itens.append(Item(nome, "falta", f"{motivo}: {COM_O_PREPARAR} (modelos/LEIA.md)"))
    texto = TEXTO[0].destino
    itens.append(Item(f"modelos/{texto.name}", "ok", "acha o texto que já vem na imagem (modelos/LEIA.md)")
                 if modelo_inteiro(texto, TEXTO[0].bytes) else
                 Item(f"modelos/{texto.name}", "aviso", f"sem ele a legenda pode cair em cima de um texto da imagem: {COM_O_PREPARAR}"))
    itens += _musicas(caminhos.MUSICAS)
    estatico = Path(__file__).parent / "painel" / "estatico" / "index.html"
    itens.append(Item("build do painel", "ok", "pronto") if estatico.is_file() else
                 Item("build do painel", "aviso", "rode o instalador de novo, ou npm run build em painel-web/"))
    itens.append(Item("fastapi e uvicorn", "ok" if _tem_modulo("fastapi") and _tem_modulo("uvicorn") else "aviso", "painel"))
    return itens + _opcionais()


# Extras do pyproject.toml que só alguns usam: faltar não é erro, mas o doctor diz o que fica sem funcionar.
OPCIONAIS = (
    ("yt_dlp", "entrada", "baixar <url>"),
    ("mcp", "mcp", "servidor MCP (esteira mcp)"),
    ("anthropic", "ia", "revisão visual e classificador de pessoa real"),
)  # o pyannote (extra vozes) já tem item próprio, junto da GPU


def _travas(raiz: Path | None = None) -> list[Item]:
    """As travas que o Claude Code usa são uma cópia que só o dono atualiza (travas/LEIA.md)."""
    raiz = raiz or caminhos.AUTOMACAO
    fonte, copia = raiz / "travas" / "travas.py", raiz / ".claude" / "hooks" / "travas.py"
    if not fonte.is_file():
        return []
    try:
        iguais = fonte.read_bytes().replace(b"\r\n", b"\n") == copia.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        iguais = False
    if iguais:
        return [Item("travas do agente", "ok", "a cópia do Claude Code está em dia")]
    return [Item("travas do agente", "aviso", "a cópia do Claude Code é antiga ou falta. Rode você mesmo: "
                 "Copy-Item travas\\travas.py .claude\\hooks\\travas.py (explicação em travas/LEIA.md)")]


def _opcionais() -> list[Item]:
    itens = []
    for modulo, extra, uso in OPCIONAIS:
        if _tem_modulo(modulo):
            itens.append(Item(f"extra {extra}", "ok", uso))
        else:
            como = f"{COM_O_PREPARAR}, ou " if extra == "entrada" else ""
            itens.append(Item(f"extra {extra}", "aviso", f'{uso}: {como}pip install -e ".[{extra}]"'))
    return itens


def _credenciais(ler=None) -> list[Item]:
    """Só diz se existe; nunca o valor."""
    if not _tem_modulo("keyring"):
        return [Item("keyring", "aviso", "sem o pacote keyring: chaves de IA e redes indisponíveis")]
    if ler is None:
        import keyring

        def ler(servico, campo):
            try:
                return keyring.get_password(servico, campo)
            except Exception:
                return None
    from esteira.imagens_ia.chaves import servico as servico_ia
    from esteira.publicar.credenciais import servico as servico_redes

    try:
        SERVICO_IA, SERVICO_REDES = servico_ia(), servico_redes()
    except ValueError:  # clipline.toml quebrado: o item clipline.toml já diz o que corrigir
        return []
    itens = []
    for provedor in ("openai", "google"):
        itens.append(Item(f"chave {provedor}", "ok" if ler(SERVICO_IA, f"{provedor}:chave") else "aviso", "imagens de IA"))
    itens.append(Item("chave anthropic", "ok" if ler(SERVICO_IA, "anthropic:chave") else "aviso",
                      "revisão visual e classificador (imagens conectar anthropic)"))
    for rede, campo in (("youtube", "refresh_token"), ("instagram", "token"), ("tiktok", "refresh_token")):
        itens.append(Item(f"conta {rede}", "ok" if ler(SERVICO_REDES, f"{rede}:{campo}") else "aviso", f"publicar conectar {rede}"))
    return itens


def _fuso(ajustes) -> list[Item]:
    """O horário em que as publicações são marcadas."""
    from esteira import fuso

    if ajustes is None:  # clipline.toml quebrado: o item dele já diz o que corrigir
        return []
    try:
        fuso.zona(ajustes.fuso)
    except fuso.ErroFuso as erro:
        return [Item("fuso do canal", "falta", str(erro))]
    return [Item("fuso do canal", "ok", f"{fuso.cidade(ajustes.fuso)} ({ajustes.fuso})")]


def _tarefa_publicacao(executar=None) -> list[Item]:
    """A tarefa agendada de publicação: instalada? É a antiga, que grava o log pelo cmd? Só consulta."""
    from esteira import config
    from esteira.publicar import agendador

    try:
        feito = agendador.situacao(agendador.sistema_atual(), config.ler().canal, Path.home(),
                                   executar or agendador.executar_no_sistema)
    except Exception as erro:  # o doctor nunca para por causa de um item
        return [Item("tarefa de publicação", "aviso", f"não deu para conferir ({type(erro).__name__})")]
    return [Item("tarefa de publicação", feito.estado, feito.detalhe)]


TOPICO_CURTO = 12  # quem souber o nome do tópico lê os avisos


def _vigia(executar=None) -> list[Item]:
    """A vigia e o aviso no celular. Os dois são opcionais: desligado não é problema. O tópico nunca aparece."""
    from esteira import config, vigia
    from esteira.publicar import agendador
    from esteira.publicar.tarefa import VIGIAR

    try:
        ajustes = config.ler()
        onde = agendador.onde_esta(agendador.sistema_atual(), ajustes.canal, Path.home(),
                                   executar or agendador.executar_no_sistema, VIGIAR)
        item = Item("vigia", "ok", "desligada (opcional, ver docs/vigiar.md)")
        if onde and not ajustes.auto_canais:
            item = Item("vigia", "aviso", f"ligada, mas sem canal para olhar. {vigia.SEM_CANAL}")
        elif onde:
            estado = vigia.ler(caminhos.CORTES)
            quando = f"olhou por último em {estado.olhou[:16].replace('T', ' ')}" if estado.olhou else "ainda não olhou"
            item = Item("vigia", "aviso" if estado.avisados else "ok", f"ligada, {quando}. {estado.mensagem}".strip())
    except Exception as erro:  # o doctor nunca para por causa de um item
        return [Item("vigia", "aviso", f"não deu para conferir ({type(erro).__name__})")]
    if not ajustes.aviso_ntfy:
        return [item]
    curto = len(ajustes.aviso_ntfy) < TOPICO_CURTO
    return [item, Item("aviso no celular", "aviso" if curto else "ok",
                       "ligado, mas o nome do tópico é curto e fácil de adivinhar. Rode clipline aviso para receber outro"
                       if curto else "ligado")]


def doctor(ler_credencial=None, executar_tarefa=None) -> list[Item]:
    versao = f"{sys.version_info.major}.{sys.version_info.minor}"
    testado = sys.version_info[:2] in ((3, 12), (3, 13))
    itens = [Item("Python", "ok" if testado else "aviso", f"{versao} (o projeto é testado no 3.12 e no 3.13)")]
    configuracao, ajustes = _configuracao()
    return (itens + _ffmpeg() + _gpu() + configuracao + _travas() + _pastas() + _identidade(ajustes) + _arquivos()
            + _credenciais(ler_credencial) + _fuso(ajustes) + _tarefa_publicacao(executar_tarefa) + _vigia(executar_tarefa))


def hash_das_regras(contexto: Path | None = None) -> str:
    """Marca curta do conteúdo de Contexto/: muda quando qualquer regra muda (vai na `origem` do agente)."""
    contexto = Path(contexto or caminhos.CONTEXTO)
    marca = hashlib.sha256()
    if contexto.is_dir():
        for arquivo in sorted(contexto.rglob("*.md")):
            marca.update(arquivo.relative_to(contexto).as_posix().encode("utf-8"))
            marca.update(arquivo.read_bytes())
    return marca.hexdigest()[:12]


# --- status ---------------------------------------------------------------------------------------------


def _video_final(destino: Path) -> bool:
    pasta = destino / "video-final"
    return pasta.is_dir() and any(a.suffix.lower() in (".mp4", ".mov") for a in pasta.iterdir() if a.is_file())


def status_episodio(pasta: Path) -> dict:
    """Etapa de cada corte e o próximo passo. Nunca levanta por arquivo ilegível: põe no `erro`."""
    from esteira.cortar import ler_aprovados, pasta_do_corte

    pasta = Path(pasta)
    transcricao = pasta / "transcricao"
    episodio = {
        "pasta": pasta.name,
        "transcricao": (transcricao / "palavras.json").is_file(),
        "vozes": (transcricao / "vozes.json").is_file(),
        "pessoas": (transcricao / "pessoas.json").is_file(),
        "aprovados": (pasta / "aprovados.json").is_file(),
        "calendario": (pasta / "calendario.md").is_file(),
        "revisao": (pasta / "revisao.md").is_file(),
        "cortes": [],
        "erro": None,
        "proximo": None,
    }
    if not episodio["transcricao"]:
        episodio["proximo"] = "transcrever"
        return episodio
    if not episodio["aprovados"]:
        episodio["proximo"] = "vozes" if not episodio["vozes"] else "escolher os cortes (skill escolher-cortes)"
        return episodio
    try:
        cortes = ler_aprovados(pasta)
    except (OSError, ValueError) as erro:
        episodio["erro"] = str(erro)
        episodio["proximo"] = "corrigir aprovados.json (esteira validar)"
        return episodio
    fila = {}
    try:
        dados = json.loads((pasta / "postagens.json").read_text("utf-8"))
        for item in dados.get("itens", []):
            if item.get("estado") != "cancelado":
                fila.setdefault(item.get("numero"), []).append(f"{item.get('rede')}: {item.get('estado')}")
    except (OSError, ValueError, AttributeError):
        pass
    for corte in cortes:
        destino = pasta_do_corte(pasta, corte)
        trabalho = destino / "trabalho"
        etapas = {
            "planos": (trabalho / "enquadramento.json").is_file(),
            "preparar": (trabalho / "montagem.json").is_file(),
            "imagens": (trabalho / "pedidos.json").is_file(),
            "montar": (destino / "corte.mp4").is_file(),
            "post": (destino / "post.md").is_file(),
            "aprovado": _video_final(destino),
        }
        ordem = [
            ("planos", "planos"), ("preparar", "preparar"), ("imagens", "momentos de imagem (skill momentos-de-imagem)"),
            ("montar", "montar"), ("post", "textos (skill textos-e-calendario)"), ("aprovado", "aprovar no painel"),
        ]
        proximo = next((passo for etapa, passo in ordem if not etapas[etapa]), None)
        publicacao = fila.get(corte.numero, [])
        if proximo is None:
            proximo = "agendar (publicar agendar)" if not publicacao else "acompanhar (publicar fila)"
        episodio["cortes"].append({
            "numero": corte.numero, "titulo": corte.titulo, "pasta": destino.name, "etapas": etapas,
            "publicacao": publicacao, "data": corte.data, "proximo": proximo,
        })
    pendentes = [c["proximo"] for c in episodio["cortes"] if c["proximo"] not in ("acompanhar (publicar fila)",)]
    episodio["proximo"] = pendentes[0] if pendentes else "nada: tudo publicado ou agendado"
    return episodio


def texto_do_status(status: dict) -> str:
    sim = lambda v: "✓" if v else "·"  # noqa: E731
    linhas = [
        status["pasta"],
        f"  transcrição {sim(status['transcricao'])}  vozes {sim(status['vozes'])}  pessoas {sim(status['pessoas'])}  "
        f"aprovados {sim(status['aprovados'])}  calendário {sim(status['calendario'])}  revisão {sim(status['revisao'])}",
    ]
    if status["erro"]:
        linhas.append(f"  erro: {status['erro']}")
    for c in status["cortes"]:
        e = c["etapas"]
        marcas = "  ".join(f"{nome} {sim(valor)}" for nome, valor in e.items())
        linhas.append(f"  {c['numero']:02d} {marcas}  →  {c['proximo']}")
        if c["publicacao"]:
            linhas.append(f"     publicação: {', '.join(c['publicacao'])}")
    linhas.append(f"Próximo passo: {status['proximo']}")
    return "\n".join(linhas)
