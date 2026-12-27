"""A procura das fotos de cada momento de um corte.

Um serviço ocupado nunca derruba o corte: os momentos são procurados em rodadas, o que esbarrou num serviço ocupado
volta para o fim da fila, e o que não der dentro do prazo fica `pendente`, para a próxima vez que o `fazer` rodar.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from esteira import triagem, wikimedia
from esteira.acervos import Acervos, assunto_da_nasa, com_prova, so_fala_de
from esteira.identidade import Identidade, Identificador
from esteira.pedidos import Momento
from esteira.servicos import Ocupado, Servicos
from esteira.wikimedia import Candidata, Consulta

Baixar = Callable[[str, Path], None]


@dataclass
class Achado:
    candidatas: list[Candidata] = field(default_factory=list)
    miniaturas: list[Path | None] = field(default_factory=list)  # paralela a candidatas
    ocupados: list[Ocupado] = field(default_factory=list)  # quem não respondeu: a procura ficou incompleta
    motivo: str = ""  # por que não há candidata, quando todos responderam
    identidade: Identidade | None = None

    @property
    def pendente(self) -> str:
        """Por que a procura fica para depois; vazio se já dá para decidir com o que veio."""
        return self.incompleta if not self.candidatas else ""

    @property
    def incompleta(self) -> str:
        """Quem não respondeu, mesmo que outras fontes tenham trazido candidatas."""
        return str(self.ocupados[0]) if self.ocupados else ""


def baixar_miniaturas(candidatas: list[Candidata], baixar: Baixar, pasta: Path, prefixo: str) -> Achado:
    """Só ficam as candidatas com miniatura: quem escolhe olha a imagem, não o título."""
    achado = Achado()
    for i, c in enumerate(candidatas, 1):
        caminho = Path(pasta) / f"{prefixo}-{i}.jpg"
        try:
            baixar(c.miniatura, caminho)
        except Ocupado as erro:
            achado.ocupados.append(erro)
        except Exception:  # fronteira de um item: a miniatura que falha não tira as outras
            continue
        else:
            achado.candidatas.append(c)
            achado.miniaturas.append(caminho)
    if candidatas and not achado.candidatas and not achado.ocupados:
        achado.ocupados.append(Ocupado("o servidor de fotos", "não entregou as miniaturas"))
    return achado


def procurar_pelo_texto(m: Momento, prefixo: str, consultar: Consulta, baixar: Baixar, pasta: Path) -> Achado:
    """A busca simples: o termo do momento no Wikimedia Commons, na ordem em que ele responde."""
    try:
        candidatas = wikimedia.buscar_candidatas(m.busca, consultar)
    except Ocupado as erro:
        return Achado(ocupados=[erro])
    except (OSError, ValueError) as erro:  # sem resposta não dá para dizer que a foto não existe
        return Achado(ocupados=[Ocupado("o Wikimedia", f"não respondeu direito ({erro})")])
    return baixar_miniaturas(candidatas, baixar, pasta, prefixo) if candidatas else Achado(motivo="nenhuma foto livre encontrada")


def em_rodadas(posicoes: list[int], procurar: Callable[[int], Achado], servicos: Servicos | None) -> dict[int, Achado]:
    """Procura cada momento; os que ficaram pendentes voltam quando a porta que os barrou abrir, se couber no prazo."""
    achados: dict[int, Achado] = {}
    faltam = list(posicoes)
    while faltam:
        achados.update({p: procurar(p) for p in faltam})
        faltam = [p for p in faltam if achados[p].pendente]
        portas = {o.porta for p in faltam for o in achados[p].ocupados if o.porta}
        if servicos is None or not portas or not servicos.esperar(portas):
            break
    return achados


def detector_de_rostos():
    """O YuNet, só para achar rostos (não diz de quem são). None sem o modelo instalado."""
    from esteira.rostos import _detector_opencv
    try:
        return _detector_opencv(reconhecer=False)
    except Exception:  # sem o arquivo do modelo ou sem o OpenCV: a busca segue mais rigorosa
        return None


class ProcuraConferida:
    """A busca de um corte com `[imagens] busca = "conferida"`: identidade, várias fontes, prova e triagem.

    Cada fonte falha sozinha. O que depende da busca em texto, que vive ocupada, é só uma parte: a imagem principal, a
    categoria e as marcas de "retrata" respondem por outros caminhos."""

    def __init__(self, servicos: Servicos, aceitas: tuple[str, ...], detector=None, em_pe: bool = True) -> None:
        self._em_pe = em_pe
        self._servicos, self._detector = servicos, detector
        self._acervos, self._identificador = Acervos(servicos, aceitas), Identificador(servicos)

    def preparar(self, momentos: list[Momento]) -> None:
        """Os nomes de todos os momentos num pedido só. Ocupado aqui não é problema: cada momento pergunta de novo."""
        try:
            self._identificador.preparar([n for m in momentos for n in (m.quem, m.o_que, *m.buscas)])
        except (Ocupado, ValueError):
            pass

    def __call__(self, m: Momento, prefixo: str, pasta: Path) -> Achado:
        achado = Achado()
        try:
            quem = self._pessoa_do_termo(m)
            if quem:
                m = replace(m, quem=quem.nome)
            listas = self._da_pessoa(m, achado, quem) if m.quem else self._da_coisa(m, achado)
        except Ocupado as erro:  # sem saber quem é, não há o que procurar
            return Achado(ocupados=[erro])
        if m.quem:
            pedido, contexto = " ".join([m.contexto, *m.buscas]), ""
        else:  # o nome sozinho está em toda foto da coisa: não diz qual delas mostra a cena
            pedido, contexto = "\n".join(m.buscas or [m.o_que]), m.contexto
        ordenadas = triagem.ordenar(listas, pedido, self._epoca(m, achado.identidade), contexto, self._em_pe)
        ordenadas = triagem.variar([c for c in ordenadas if c.pagina not in m.recusadas])
        if not ordenadas:
            achado.motivo = achado.motivo or (self._sem_foto_de(achado.identidade) if m.quem and achado.identidade
                                              else "nenhuma foto livre encontrada")
            return achado
        baixadas = baixar_miniaturas(ordenadas[:triagem.POR_BAIXAR], self._servicos.baixar, pasta, prefixo)
        achado.ocupados += baixadas.ocupados
        boas = triagem.sem_repetidas(baixadas.candidatas, baixadas.miniaturas)
        boas = self._com_retratos(self._com_rostos(boas, m))
        if m.quem and achado.identidade:  # só agora se sabe quem mais está marcado em cada foto
            boas = [(c, mini) for c, mini in boas if so_fala_de(achado.identidade, c)]
        boas = boas[:triagem.NA_FOLHA]
        achado.candidatas, achado.miniaturas = [c for c, _ in boas], [mini for _, mini in boas]
        if not achado.candidatas and not achado.ocupados:
            achado.motivo = (self._sem_foto_de(achado.identidade) if m.quem and achado.identidade
                             else "as fotos encontradas não serviam (logotipo, mapa, documento ou repetida)")
        return achado

    @staticmethod
    def _sem_foto_de(quem: Identidade) -> str:
        return f"nenhuma foto livre, grande o bastante e com a fonte confirmando, mostra só {quem.nome}"

    def _tentar(self, achado: Achado, buscar: Callable[[], list[Candidata]]) -> list[Candidata]:
        try:
            return buscar()
        except Ocupado as erro:
            achado.ocupados.append(erro)
        except ValueError:  # esta fonte recusou o pedido (categoria apagada, por exemplo); as outras seguem
            pass
        return []

    @staticmethod
    def _se_der(buscar: Callable[[], list[Candidata]]) -> list[Candidata]:
        """Um caminho a mais: ocupado ou recusado, a procura segue com o que os outros já responderam."""
        try:
            return buscar()
        except (Ocupado, ValueError):
            return []

    def _pessoa_do_termo(self, m: Momento) -> Identidade | None:
        """Quem troca a foto escreve só um termo. Se ele é o nome de uma única pessoa, vale a regra de pessoa."""
        so_um_termo = not m.quem and not m.o_que and not m.contexto and len(m.buscas) == 1
        return self._identificador.unica_pessoa(m.buscas[0]) if so_um_termo else None

    def _da_pessoa(self, m: Momento, achado: Achado, quem: Identidade | None) -> list[list[Candidata]]:
        if quem is None:
            resposta = self._identificador.pessoa(m.quem, m.contexto)
            quem, achado.motivo = resposta.identidade, resposta.motivo
        achado.identidade = quem
        if quem is None:
            return []
        listas = self._do_item(quem, achado)
        if assunto_da_nasa(m.contexto, quem.descricao):
            listas.append(self._tentar(achado, lambda: self._acervos.da_nasa(_nome_curto(quem, m.quem))))
        return [com_prova(lista, quem) for lista in listas]

    def _da_coisa(self, m: Momento, achado: Achado) -> list[list[Candidata]]:
        for nome in filter(None, (m.o_que, *m.buscas)):
            resposta = self._tentar_coisa(nome, m.contexto, achado, so_o_titulo=nome != m.o_que)
            if resposta:
                achado.identidade = resposta
                break
        buscas = m.buscas or [m.o_que or m.busca]
        nomes = [*buscas, *(achado.identidade.nomes if achado.identidade else ())]
        listas = self._do_item(achado.identidade, achado) if achado.identidade else []
        # Há marca errada no Commons: um memorial de naufrágio está marcado como Wikidata.
        listas = [[c for c in lista if c.fonte != "marcada" or triagem.cita(c, nomes)] for lista in listas]
        for busca in buscas:
            listas.append(self._tentar(achado, lambda b=busca: self._acervos.pelo_titulo(b)))
        # Achando pouco, os caminhos mais largos, de onde só serve a foto que cita o que foi pedido.
        for caminho in (self._acervos.pelo_texto, self._acervos.das_categorias_parecidas):
            for busca in buscas:
                if len({c.pagina for lista in listas for c in lista}) < triagem.NA_FOLHA:
                    listas.append([c for c in self._se_der(lambda b=busca: caminho(b)) if triagem.cita(c, buscas)])
        if assunto_da_nasa(m.contexto, m.o_que, *m.buscas):
            for busca in m.buscas or [m.o_que]:
                listas.append(self._tentar(achado, lambda b=busca: self._acervos.da_nasa(b)))
        return listas

    def _tentar_coisa(self, nome: str, contexto: str, achado: Achado, so_o_titulo: bool) -> Identidade | None:
        try:
            return self._identificador.coisa(nome, contexto, so_o_titulo).identidade
        except Ocupado as erro:
            achado.ocupados.append(erro)
        except ValueError:
            pass
        return None

    def _do_item(self, item: Identidade, achado: Achado) -> list[list[Candidata]]:
        listas = []
        if item.foto:
            listas.append(self._tentar(achado, lambda: self._acervos.arquivo(item.foto)))
        listas.append(self._tentar(achado, lambda: self._acervos.marcadas(item.id)))
        if item.categoria:
            listas.append(self._tentar(achado, lambda: self._acervos.da_categoria(item.categoria)))
        return listas

    def _com_rostos(self, boas: list[tuple[Candidata, Path]], m: Momento) -> list[tuple[Candidata, Path]]:
        """Guarda onde estão os rostos. De uma pessoa, só fica a foto em que ela é a única em destaque."""
        if self._detector is None:
            return [(c, mini) for c, mini in boas if not m.quem or c.fonte == "principal"]
        ficam = []
        for c, mini in boas:
            rostos = triagem.rostos_da_foto(mini, self._detector)
            if m.quem and not triagem.uma_pessoa_so(rostos):
                continue
            caixas = [[round(v, 4) for v in r] for r in rostos[:triagem.ROSTOS_GUARDADOS]]
            ficam.append((replace(c, rostos=caixas), mini))
        if m.quem:  # de costas, de capacete ou longe demais: só depois das que mostram o rosto
            ficam.sort(key=lambda f: not f[0].rostos or f[0].rostos[0][3] < triagem.ROSTO_VISIVEL)
        return ficam

    def _com_retratos(self, boas: list[tuple[Candidata, Path]]) -> list[tuple[Candidata, Path]]:
        try:
            return list(zip(self._acervos.retratos([c for c, _ in boas]), [mini for _, mini in boas]))
        except (Ocupado, ValueError):  # é só mais uma informação para quem escolhe
            return boas

    @staticmethod
    def _epoca(m: Momento, item: Identidade | None) -> int | None:
        """O ano de que a fala trata; sem ano, uma pessoa viva é mostrada como está hoje."""
        anos = re.findall(r"\b(?:19|20)\d\d\b", " ".join([m.fala, m.contexto, m.o_que, *m.buscas]))
        if anos:
            return int(anos[-1])
        return date.today().year if m.quem and item and not item.morreu else None


def _nome_curto(quem: Identidade, pedido: str) -> str:
    """O nome que a NASA usa na legenda: o do pedido, ou o corrigido quando a transcrição errou."""
    return quem.nome if quem.aviso and len(quem.nome.split()) >= 2 else pedido
