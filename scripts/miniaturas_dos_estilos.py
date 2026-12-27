"""Desenha a imagem de cada estilo pronto do Estúdio, para a pessoa escolher vendo.

Cada estilo passa pela montagem de verdade: um projeto com as mesmas fotos, a mesma fala e o mesmo texto, e só o estilo muda.
A imagem é um quadro desse vídeo e fica em `estudio/skills/<skill>/estilos/<estilo>.webp`, com `.en` antes do `.webp` no inglês.
As fotos são as de `miniaturas_do_estudio.py` (CC0). A fala vem da voz do computador, que precisa estar instalada; nenhuma foto
de pessoa recebe fala. Nada do que é baixado ou montado fica no repositório.
Uso: python scripts/miniaturas_dos_estilos.py [skill ...]"""

import shutil
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from miniaturas_do_estudio import PASTA, baixar  # noqa: E402

from esteira.estudio import projeto as projetos, proposta, registro, renderizar, voz  # noqa: E402
from esteira.midia import executar_ffmpeg  # noqa: E402

LARGURA, ALTURA = 270, 480
IDIOMAS = ("pt", "en")
FALA = {"pt": "Três coisas mudaram o meu jeito de gravar. A primeira foi o microfone certo. A segunda foi falar mais perto dele.",
        "en": "Three things changed the way I record. The first was the right microphone. The second was speaking closer to it."}
OUTRA = {"pt": "Eu demorei anos para descobrir isso sozinho.", "en": "It took me years to find that out on my own."}
CONTO = {"pt": "Existe uma estrada que ninguém usa à noite. Ela corta a montanha e termina num lago. Quem mora perto conta que o céu ali muda de cor.",
         "en": "There is a road nobody takes at night. It cuts through the mountain and ends at a lake. People nearby say the sky there changes color."}
LETRA = {"pt": "Ideia boa não espera. Escreve agora. Corta depois. O resto é ritmo.", "en": "Good ideas do not wait. Write now. Cut later. The rest is rhythm."}
PRODUTO = {"pt": "Nome: Microfone Aurora\nPreço: R$ 349\nDestaques:\n- Som de estúdio\n- Liga direto no USB\nChamada: Peça o seu",
           "en": "Name: Aurora Microphone\nPrice: $69\nHighlights:\n- Studio sound\n- Plugs straight into USB\nCall: Order yours"}
AJUSTES = {"cinematografico": {"pt": {"titulo": "Longe de tudo"}, "en": {"titulo": "Far from it all"}}}
QUANDO = {  # que parte do vídeo vira a imagem
    "antes-e-depois": 0.36, "cinematografico": 0.14, "fala-com-legenda": 0.62, "anuncio-de-criador": 0.62, "sem-rosto": 0.3, "historia": 0.3,
    "tela-dividida": 0.6, "tipografia-animada": 0.5, "vitrine-de-produto": 0.12,
}


def momento(linha, onde: float) -> int:
    """O quadro mais perto dali em que a frase da legenda já está inteira na tela."""
    alvo = round(linha.duracao * onde)
    frases = [i for t in linha.trilhas if t.id.startswith("legenda") for i in t.itens if len(i.palavras) > 1 or i.modo == "uma_a_uma"]
    if not frases:
        return alvo
    perto = min(frases, key=lambda i: abs((i.inicio + i.fim) / 2 - alvo) - 6 * len(i.palavras))
    return perto.fim - max(2, (perto.fim - perto.palavras[-1].quadro - perto.inicio) // 2) if perto.palavras else perto.fim - 3


def foto(nome: str, cor: str = "") -> Path:
    origem = PASTA / baixar(nome)
    if not cor:
        return origem
    apagada = PASTA / f"{origem.stem}-antes.jpg"
    if not apagada.is_file():
        imagem = cv2.imread(str(origem))
        cinza = cv2.cvtColor(cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        cv2.imwrite(str(apagada), cv2.convertScaleAbs(cv2.addWeighted(imagem, 0.25, cinza, 0.75, 0), alpha=0.7, beta=45))
    return apagada


ONDE_CORTAR = {"microfone_de_estudio": (0.29, 0.5), "ciclista": (0.5, 0.95)}  # de 0 (esquerda, alto) a 1, quando o assunto não está no meio


def gravacao(nome: str, texto: str, quem: str, idioma: str, deitada: bool = False) -> Path:
    """Um vídeo parado na foto, com a fala lida pelo computador: serve de gravação para os estilos que partem da fala."""
    pronto = PASTA / f"{nome}-{idioma}-{quem}{'-deitada' if deitada else ''}.mp4"
    tela = "1920:1080" if deitada else "1080:1920"
    x, y = ONDE_CORTAR.get(nome, (0.5, 0.5))
    if not pronto.is_file():
        som = PASTA / f"{nome}-{idioma}-{quem}.wav"
        if not som.is_file():
            voz.narrar(texto, f"{idioma}-{quem}", som)
        executar_ffmpeg(["-y", "-loop", "1", "-framerate", "30", "-i", str(foto(nome)), "-i", str(som), "-vf",
                         f"scale={tela}:force_original_aspect_ratio=increase,crop={tela}:(iw-ow)*{x}:(ih-oh)*{y},format=yuv420p", "-c:v", "libx264", "-c:a", "aac",
                         "-shortest", str(pronto)])
    return pronto


def materiais(skill: str, idioma: str) -> tuple[list[tuple[str, Path]], dict[str, str]]:
    """Os arquivos, cada um com o papel dele, e os textos."""
    paisagens = lambda *nomes: [("imagens", foto(n)) for n in nomes]  # noqa: E731
    fala = lambda nome="microfone_de_estudio", texto=FALA, quem="helena", deitada=False: gravacao(nome, texto[idioma], quem, idioma, deitada)  # noqa: E731
    return {
        "antes-e-depois": lambda: ([("antes", foto("costa", "antes")), ("depois", foto("costa"))], {}),
        "cinematografico": lambda: ([("principal", foto(n)) for n in ("montanha", "lago", "costa", "noite")], {}),
        "fala-com-legenda": lambda: ([("principal", fala())], {}),
        "anuncio-de-criador": lambda: ([("principal", fala()), ("apoio", foto("microfone_dourado"))], {"dados": PRODUTO[idioma]}),
        "sem-rosto": lambda: (paisagens("montanha", "costa", "noite"), {"roteiro": CONTO[idioma]}),
        "historia": lambda: (paisagens("lago", "noite", "montanha"), {"roteiro": CONTO[idioma]}),
        "tela-dividida": lambda: ([("principal", fala(deitada=True)), ("segundo", fala("ciclista", OUTRA, "otavio", True))], {}),
        "tipografia-animada": lambda: ([], {"roteiro": LETRA[idioma]}),
        "vitrine-de-produto": lambda: ([("produto", foto("microfone_dourado"))], {"dados": PRODUTO[idioma]}),
    }[skill]()


def desenhar(skill: registro.Skill, estilo: str, idioma: str) -> int:
    onde = PASTA / "estilos"
    nome = f"{skill.id[:20]} {estilo} {idioma}"
    for velho in onde.glob(f"{projetos._apelido(nome)}*"):
        shutil.rmtree(velho)
    projeto = projetos.criar(skill.id, nome, (), estilo, "9:16", idioma, ajustes=AJUSTES.get(skill.id, {}).get(idioma), onde=onde)
    arquivos, textos = materiais(skill.id, idioma)
    for papel, arquivo in arquivos:
        projeto = projetos.adicionar(projeto, arquivo, papel)
    for papel, texto in textos.items():
        projeto = projetos.escrever_texto(projeto, papel, texto)
    linha = proposta.propor(projeto).linha
    grande = renderizar.desenhar(linha, projeto.pasta, momento(linha, QUANDO[skill.id]), LARGURA * 4, ALTURA * 4, idioma)
    certo, dados = cv2.imencode(".webp", cv2.resize(grande, (LARGURA, ALTURA), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_WEBP_QUALITY, 70])
    if not certo:
        raise SystemExit(f"não consegui gravar {skill.id}/{estilo}")
    destino = registro.PASTA / skill.id / "estilos" / f"{estilo}{'.en' if idioma == 'en' else ''}.webp"
    destino.parent.mkdir(exist_ok=True)
    destino.write_bytes(dados.tobytes())
    return len(dados)


def main(pedidas: list[str]) -> None:
    for skill in registro.todas():
        if skill.id not in (pedidas or QUANDO) or skill.id not in QUANDO:
            continue
        total = 0
        for estilo in (p.id for p in skill.presets if not p.id.startswith("meu-")):
            for idioma in IDIOMAS:
                total += desenhar(skill, estilo, idioma)
        print(f"{skill.id}: {total // 1024} KB", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
