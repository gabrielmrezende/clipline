"""Emoji na legenda: um desenho pequeno, acima da tela em que a coisa é dita. Desligado por padrão.

Só entra emoji de coisa concreta (dinheiro, café, avião). Carinha e gesto ficam de fora de propósito: dizem o que achar da
fala, e o corte não muda o sentido do que a pessoa disse. Num corte sobre morte, violência ou doença não entra nenhum.

Os desenhos são do Noto Emoji (Google, Apache-2.0), em assets/emoji/; ver THIRD_PARTY_NOTICES.md."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from esteira.caminhos import AUTOMACAO
from esteira.tela import VERTICAL, Tela

PASTA = AUTOMACAO / "assets" / "emoji"
IDIOMAS = ("pt", "en", "es")
ENTRE = 4.0  # segundos de um emoji ao próximo
MINIMO_NA_TELA = 0.7
POR_VIDEO = 12
SEM_REPETIR = 20.0  # segundos até o mesmo desenho poder voltar

# desenho: (português, inglês, espanhol). As palavras vão sem acento e em minúscula; o asterisco vale para as variações.
_COISAS: dict[str, tuple[str, str, str]] = {
    "1f4b0": ("dinheiro grana salario* reais", "money cash salary salaries", "dinero plata salario* sueldo*"),
    "1f4b8": ("prejuizo* gasto gastos divida dividas imposto impostos", "debt debts expense* tax taxes", "deuda* gasto gastos impuesto*"),
    "1f4b3": ("cartao cartoes", "card cards", "tarjeta*"),
    "1f3e6": ("banco bancos", "bank banks", "banco bancos"),
    "1f4c8": ("crescimento lucro lucros", "growth profit profits", "crecimiento ganancia*"),
    "1f4c9": ("inflacao", "inflation recession", "inflacion recesion"),
    "1f4ca": ("pesquisa* estatistica* grafico*", "survey* statistic* chart charts", "encuesta* estadistica* grafico*"),
    "1f3e0": ("casa casas", "houses home", "casa casas hogar"),
    "1f3e2": ("empresa empresas escritorio*", "company companies office*", "empresa empresas oficina*"),
    "1f3ed": ("fabrica* industria*", "factory factories industry", "fabrica* industria*"),
    "1f3eb": ("escola* colegio*", "school schools", "escuela* colegio*"),
    "1f393": ("faculdade* universidade* formatura", "college university universities graduation", "universidad* graduacion"),
    "2708": ("aviao avioes voo voos", "airplane* flight flights", "avion aviones vuelo vuelos"),
    "1f697": ("carro carros", "car cars", "coche coches carro carros auto autos"),
    "1f68c": ("onibus", "bus buses", "autobus colectivo*"),
    "1f69a": ("caminhao caminhoes", "truck trucks", "camion camiones"),
    "1f6b2": ("bicicleta* bike bikes", "bicycle* bike bikes", "bicicleta* bici"),
    "1f3cd": ("moto motos motocicleta*", "motorcycle*", "moto motos motocicleta*"),
    "1f682": ("trem trens", "train trains", "tren trenes"),
    "1f680": ("foguete*", "rocket rockets", "cohete*"),
    "1f6a2": ("navio navios", "ship ships", "barco barcos"),
    "26fd": ("gasolina combustivel combustiveis", "gasoline fuel", "gasolina combustible*"),
    "1f5fa": ("mapa mapas", "map maps", "mapa mapas"),
    "1f9f3": ("viagem viagens mala malas", "trip trips travel suitcase*", "viaje viajes maleta*"),
    "1f3d6": ("praia praias", "beach beaches", "playa playas"),
    "26f0": ("montanha*", "mountain*", "montana montanas"),
    "1f333": ("arvore* floresta*", "tree trees forest*", "arbol arboles bosque*"),
    "1f33d": ("milho", "corn", "maiz"),
    "1f33e": ("colheita* safra* lavoura* agricultura", "harvest* crop crops farming", "cosecha* cultivo*"),
    "1f69c": ("trator tratores fazenda fazendas", "tractor tractors farm farms", "tractor tractores granja*"),
    "1f404": ("vaca vacas gado", "cow cows cattle", "vaca vacas ganado"),
    "1f415": ("cachorro* cao caes", "dog dogs", "perro perros"),
    "1f408": ("gato gatos", "cat cats", "gato gatos"),
    "1f40e": ("cavalo cavalos", "horse horses", "caballo caballos"),
    "1f41f": ("peixe peixes", "fish", "pescado pez peces"),
    "1f414": ("galinha* frango*", "chicken chickens", "gallina* pollo pollos"),
    "1f41d": ("abelha*", "bee bees", "abeja*"),
    "2600": ("sol", "sun", "sol"),
    "1f319": ("lua", "moon", "luna"),
    "1f327": ("chuva chuvas", "rain", "lluvia lluvias"),
    "2744": ("neve gelo", "snow", "nieve hielo"),
    "1f321": ("calor temperatura*", "temperature*", "calor temperatura*"),
    "1f30a": ("mar oceano*", "ocean oceans", "mar oceano*"),
    "1f30e": ("planeta planetas", "planet planets", "planeta planetas"),
    "1f4a7": ("agua", "water", "agua"),
    "1f525": ("fogo fogueira*", "campfire*", "fogata*"),
    "26a1": ("energia eletricidade", "electricity", "electricidad"),
    "1f4a1": ("ideia ideias", "idea ideas", "idea ideas"),
    "1f9e0": ("cerebro*", "brain brains", "cerebro*"),
    "1f4aa": ("academia musculacao treino treinos", "gym workout*", "gimnasio entrenamiento*"),
    "1f3c3": ("corrida corridas maratona*", "marathon*", "maraton maratones"),
    "26bd": ("futebol gol gols", "soccer", "futbol gol goles"),
    "1f3c0": ("basquete", "basketball", "baloncesto"),
    "1f3d0": ("volei", "volleyball", "voleibol"),
    "1f94b": ("luta-livre judo karate jiu-jitsu", "judo karate jiu-jitsu", "judo karate jiu-jitsu"),
    "1f3c6": ("campeonato* trofeu* campeao campeoes", "trophy trophies championship* champion*", "campeonato* trofeo* campeon campeones"),
    "1f947": ("medalha*", "medal medals", "medalla*"),
    "1f3ae": ("videogame* game games", "videogame* gaming", "videojuego*"),
    "1f3ac": ("filme filmes cinema", "movie movies film films cinema", "pelicula* cine"),
    "1f4fa": ("televisao tv novela novelas", "television tv", "television tv telenovela*"),
    "1f4f0": ("jornal jornais", "newspaper*", "periodico periodicos"),
    "1f4fb": ("radio radios", "radio radios", "radio radios"),
    "1f399": ("podcast podcasts microfone*", "podcast podcasts microphone*", "podcast podcasts microfono*"),
    "1f3b5": ("musica musicas cancao cancoes", "music song songs", "musica cancion canciones"),
    "1f3b8": ("guitarra* violao violoes", "guitar guitars", "guitarra*"),
    "1f3b9": ("piano pianos teclado", "piano pianos", "piano pianos"),
    "1f4f7": ("foto fotos camera cameras", "photo photos camera cameras", "foto fotos camara camaras"),
    "1f3a8": ("pintura* desenho desenhos", "painting paintings drawing*", "pintura* dibujo dibujos"),
    "1f4da": ("livro livros leitura", "book books", "libro libros lectura"),
    "270f": ("lapis", "pencil*", "lapiz lapices"),
    "1f4f1": ("celular celulares telefone*", "phone phones smartphone*", "celular celulares telefono* movil moviles"),
    "1f4bb": ("computador* notebook*", "computer* laptop*", "ordenador* computadora*"),
    "1f916": ("robo robos inteligencia-artificial", "robot robots chatbot*", "robot robots"),
    "1f310": ("internet site sites", "internet website*", "internet"),
    "1f4e7": ("email emails e-mail e-mails", "email emails e-mail e-mails", "email correo correos"),
    "1f50b": ("bateria baterias", "battery batteries", "bateria baterias"),
    "1f6f0": ("satelite*", "satellite*", "satelite*"),
    "1f52d": ("telescopio*", "telescope*", "telescopio*"),
    "1f52c": ("ciencia laboratorio* microscopio*", "science laboratory laboratories microscope*", "ciencia laboratorio* microscopio*"),
    "1f527": ("ferramenta* oficina oficinas", "tool tools", "herramienta* taller talleres"),
    "1f3d7": ("obra obras construcao", "construction", "construccion"),
    "1f511": ("chave chaves", "keys", "llave llaves"),
    "1f512": ("senha senhas seguranca", "password passwords", "contrasena*"),
    "2696": ("justica tribunal tribunais juiz juiza juizes", "court courts judge judges", "justicia tribunal tribunales juez jueces"),
    "1f4dc": ("lei leis constituicao", "law laws constitution", "ley leyes constitucion"),
    "1f5f3": ("eleicao eleicoes voto votos", "election elections vote votes ballot*", "eleccion elecciones voto votos"),
    "1f4c4": ("contrato* documento*", "contract contracts document documents", "contrato* documento*"),
    "1f91d": ("parceria*", "partnership* handshake", "alianza alianzas"),
    "1f4c5": ("calendario*", "calendar", "calendario*"),
    "23f0": ("despertador* relogio*", "alarm clock clocks", "despertador* reloj relojes"),
    "1f381": ("presente-de-natal presentes", "gift gifts", "regalo regalos"),
    "1f382": ("aniversario*", "birthday*", "cumpleanos"),
    "1f384": ("natal", "christmas", "navidad"),
    "1f389": ("festa festas", "", "fiesta fiestas"),
    "1f48d": ("casamento* noivado", "wedding* marriage", "boda bodas matrimonio*"),
    "1f476": ("bebe bebes", "baby babies", "bebe bebes"),
    "26ea": ("igreja igrejas", "church churches", "iglesia iglesias"),
    "1f355": ("pizza pizzas", "pizza pizzas", "pizza pizzas"),
    "1f354": ("hamburguer*", "burger burgers hamburger*", "hamburguesa*"),
    "1f356": ("churrasco* carne carnes", "barbecue meat", "asado carne carnes"),
    "1f35e": ("pao paes padaria*", "bread bakery", "pan panaderia*"),
    "1f35a": ("arroz", "rice", "arroz"),
    "1f957": ("salada* dieta dietas", "salad salads diet diets", "ensalada* dieta dietas"),
    "1f34e": ("fruta frutas maca macas", "fruit fruits apple apples", "fruta frutas manzana*"),
    "1f34c": ("banana bananas", "banana bananas", "banana bananas platano*"),
    "1f95a": ("ovo ovos", "egg eggs", "huevo huevos"),
    "1f9c0": ("queijo queijos", "cheese", "queso quesos"),
    "1f95b": ("leite", "milk", "leche"),
    "1f36b": ("chocolate chocolates", "chocolate chocolates", "chocolate chocolates"),
    "1f370": ("bolo bolos", "cake cakes", "pastel pasteles torta tortas"),
    "1f373": ("cozinha cozinhas", "kitchen cooking recipe*", "cocina receta*"),
    "2615": ("cafe cafes", "coffee", "cafe cafes"),
    "1f37a": ("cerveja*", "beer beers", "cerveza*"),
    "1f377": ("vinho vinhos", "wine wines", "vino vinos"),
    "1f6d2": ("supermercado* compras", "supermarket* groceries", "supermercado* compras"),
    "1f455": ("camisa* camiseta* roupa roupas", "shirt shirts clothes", "camisa* camiseta* ropa"),
    "1f45f": ("tenis sapato*", "sneaker* shoe shoes", "zapatilla* zapato*"),
    "1f451": ("rei reis rainha*", "king kings queen queens", "rey reyes reina*"),
    "1f48e": ("diamante*", "diamond diamonds", "diamante*"),
    "1f4a4": ("sono", "sleep", "sueno"),
    "1f56f": ("vela velas", "candle candles", "vela velas"),
}
_PESADO = (
    "morte* morreu morreram morrer morto morta mortos mortas matou mataram assassin* homicid* suicid* estupr* abus* violenc* "
    "agred* tiro tiros tiroteio guerra guerras terroris* genocid* holocausto tortur* sequestr* luto velorio enterro cancer "
    "tumor* doenca* hospital* uti overdose racis* aborto* tragedia* vitima* acidente* incendio* enchente* "
    "death* died die dying dead kill* murder* rape* abuse* violen* shooting* war wars terror* funeral* disease* illness "
    "racism abortion* tragedy tragedies victim* accident* wildfire* "
    "muerte* murio murieron morir muerto muerta muertos muertas asesin* violacion* violencia guerra tortura enfermedad* "
    "accidente* incendio* victima* tragedia*"
)


@dataclass(frozen=True)
class NaTela:
    """Um emoji no tempo do vídeo."""

    codigo: str
    inicio: float
    fim: float
    palavra: str

    @property
    def arquivo(self) -> Path:
        return PASTA / f"{self.codigo}.png"


def _limpa(palavra: str) -> str:
    solta = palavra.casefold().strip("\"'“”‘’.,;:!?¡¿…()[]«»*")
    return "".join(c for c in unicodedata.normalize("NFD", solta) if unicodedata.category(c) != "Mn")


def _padrao(lista: str) -> re.Pattern:
    return re.compile("|".join(re.escape(p.rstrip("*")) + (r"\w*" if p.endswith("*") else "") for p in lista.split()) or r"(?!)")


_PADROES = {
    idioma: [(codigo, _padrao(palavras[n])) for codigo, palavras in _COISAS.items() if palavras[n]]
    for n, idioma in enumerate(IDIOMAS)
}
_TEMA_PESADO = _padrao(_PESADO)


def da_palavra(palavra: str, idioma: str) -> str:
    """O código do desenho desta palavra; vazio quando não há um que diga exatamente isso."""
    limpa = _limpa(palavra)
    return next((codigo for codigo, padrao in _PADROES.get(idioma.split("-")[0].lower(), ()) if padrao.fullmatch(limpa)), "")


def assunto_pesado(palavras: Sequence[str]) -> bool:
    return any(_TEMA_PESADO.fullmatch(_limpa(p)) for p in palavras)


def escolher(telas: Sequence[tuple[float, float, Sequence[str]]], idioma: str) -> list[NaTela]:
    """`telas`: (início, fim, palavras) de cada tela da legenda. Poucos e espaçados: um emoji por palavra vira enfeite."""
    if assunto_pesado([p for _, _, palavras in telas for p in palavras]):
        return []
    saida: list[NaTela] = []
    ultima_vez: dict[str, float] = {}
    for inicio, fim, palavras in telas:
        if len(saida) >= POR_VIDEO:
            break
        if fim - inicio < MINIMO_NA_TELA or (saida and inicio - saida[-1].inicio < ENTRE):
            continue
        for palavra in palavras:
            codigo = da_palavra(palavra, idioma)
            if codigo and inicio - ultima_vez.get(codigo, -SEM_REPETIR) >= SEM_REPETIR and (PASTA / f"{codigo}.png").is_file():
                saida.append(NaTela(codigo, inicio, fim, palavra))
                ultima_vez[codigo] = inicio
                break
    return saida


# --- nos cortes ----------------------------------------------------------------------------------------------------------

LADO = 150  # pixels, na tela de 1080x1920
FOLGA = 26  # entre o desenho e a legenda
SURGE = 0.12


def filtros(
    entrada: int, rotulo: str, saida: str, emoji: NaTela, altura_da_legenda: int, ordem: int, tela: Tela = VERTICAL,
) -> list[str]:
    """O desenho acima da legenda, subindo um pouco ao aparecer."""
    lado = round(LADO * tela.letra / 2) * 2
    y = max(0, altura_da_legenda - lado - FOLGA)
    some = max(0.0, emoji.fim - emoji.inicio - SURGE)
    return [
        f"[{entrada}:v]scale={lado}:{lado}:flags=lanczos,format=rgba,fade=t=in:st=0:d={SURGE}:alpha=1,"
        f"fade=t=out:st={some:.3f}:d={SURGE}:alpha=1,setpts=PTS-STARTPTS+{emoji.inicio:.3f}/TB[emoji{ordem}]",
        f"[{rotulo}][emoji{ordem}]overlay=x=(W-w)/2:y='{y}+24*pow(max(0,1-(t-{emoji.inicio:.3f})/0.2),2)':"
        f"enable='between(t,{emoji.inicio:.3f},{emoji.fim:.3f})':eof_action=pass[{saida}]",
    ]
