import json
import re
import unicodedata
from pathlib import Path

from esteira import fonte
from esteira.caminhos import CORTES, garantir_escrita
from esteira.entrada import ler_origem
from esteira.midia import ErroMidia, sondar


def slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def original(dados: dict) -> str:
    """O arquivo que a pessoa entregou. `video` pode ser a cópia de trabalho (ver `fonte.py`)."""
    return dados.get("original") or dados["video"]


def video_do_episodio(pasta: Path) -> Path:
    """O arquivo que as etapas leem."""
    return Path(json.loads((Path(pasta) / "episodio.json").read_text("utf-8"))["video"])


def criar_episodio(video: Path, quadro: str, numero: int, convidado: str, base: Path = CORTES) -> Path:
    fonte.examinar(video)  # sem som ou ilegível: recusa antes de criar a pasta
    pasta = garantir_escrita(Path(base) / f"{quadro} {numero:02d} - {convidado}", base_extra=base)
    arquivo = pasta / "episodio.json"
    origem = str(Path(video).resolve())
    if arquivo.exists():
        if original(json.loads(arquivo.read_text("utf-8"))) != origem:
            raise ErroMidia(f"Esta pasta já pertence a outro vídeo: {pasta}")
        return pasta

    pasta.mkdir(parents=True, exist_ok=True)
    info = Path(video).stat()
    de_trabalho, motivos = fonte.preparar(Path(video), pasta, quadro)
    midia = sondar(de_trabalho)
    dados = {
        "video": str(de_trabalho),
        "quadro": quadro,
        "numero": numero,
        "convidado": convidado,
        "duracao": midia.duracao,
        "tamanho": info.st_size,
        "modificado": info.st_mtime,
    }
    if motivos:
        dados |= {"original": origem, "ajustes_da_fonte": motivos}
    baixado = ler_origem(Path(video))  # vídeo de `esteira baixar`: de onde veio (link, canal, licença)
    if baixado is not None:
        dados["baixado_de"] = baixado
    arquivo.write_text(
        json.dumps(
            dados,
            ensure_ascii=False,
            indent=2,
        ),
        "utf-8",
    )
    return pasta
