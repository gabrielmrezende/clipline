"""A prova de que a foto mostra a pessoa, e o que fica de fora de cada acervo."""

from dataclasses import replace

import pytest

from esteira.acervos import LICENCA_NASA, Acervos, com_prova
from esteira.identidade import Identidade
from esteira.servicos import Ocupado
from esteira.wikimedia import Candidata, candidata_da_pagina

ACEITAS = ("cc0", "dominio-publico", "cc-by", "cc-by-sa")
RONALDO = Identidade("Q529207", "Ronaldo Nazário", "futebolista brasileiro", True, "File:R.jpg", "Ronaldo Nazário",
                     ("Ronaldo Nazário", "Ronaldo Luís Nazário de Lima", "Ronaldo"))
KJELL = Identidade("Q3197699", "Kjell Lindgren", "American astronaut", True, "", "Kjell Lindgren",
                   ("Kjell Lindgren", "Kjell N. Lindgren"), fatos="American astronaut NASA")


def _foto(titulo: str, fonte: str, **extra) -> Candidata:
    base = Candidata(titulo, f"https://c/{titulo}", "https://c/m.jpg", 2000, 1500, "Fulano", "CC BY 4.0")
    return replace(base, fonte=fonte, **extra)


@pytest.mark.parametrize("candidata", [
    _foto("File:Ronaldo Nazário 2019.jpg", "texto"),  # o nome no resultado da busca não prova: pode ser um xará
    _foto("File:Museu CR7 Funchal.jpg", "marcada", categorias="CR7 Museum"),  # marca errada, que existe de verdade
    _foto("File:Estádio.jpg", "categoria"),
    _foto("File:Ronaldo Nazário e Zinedine Zidane.jpg", "categoria"),
    _foto("File:Ronaldo Nazário 2002.jpg", "marcada", retrata="Ronaldo Nazário, Oliver Kahn"),
    _foto("Ronaldo Nazário visits", "nasa"),  # quem não tem a ver com o espaço não é provado pela NASA
])
def test_foto_sem_prova_nao_entra(candidata):
    assert com_prova([candidata], RONALDO) == []


@pytest.mark.parametrize("candidata, prova", [
    (_foto("File:R.jpg", "principal"), "imagem principal"),
    (_foto("File:Ronaldo Nazário 2019.jpg", "marcada"), "marca Ronaldo Nazário"),
    (_foto("File:DSC 0001.jpg", "marcada", categorias="Ronaldo Nazário | 2019"), "marca Ronaldo Nazário"),
    (_foto("File:Ronaldo Nazário 2019.jpg", "categoria"), "categoria"),
])
def test_a_prova_vai_junto_da_foto(candidata, prova):
    [provada] = com_prova([candidata], RONALDO)
    assert prova in provada.prova


def test_quem_aparece_so_no_fim_da_descricao_tambem_conta():
    """Caso de verdade: a sabatina de Edson Fachin, marcada com o nome dele, mostra outros dois senadores."""
    fachin = Identidade("Q1", "Edson Fachin", "ministro do STF", True, "", "Edson Fachin",
                        ("Edson Fachin", "Luiz Edson Fachin"))
    assunto = "Sala de comissões do Senado durante a sabatina de Luiz Edson Fachin " + "para o cargo de ministro " * 8
    quem_aparece = "E/D: senador Fulano Amaral (PT-MS); senadora Beltrana Dias (PT-PR)."
    pagina = {"title": "File:CCJ (17569305311).jpg", "imageinfo": [{
        "thumburl": "https://u/m.jpg", "mime": "image/jpeg", "width": 2000, "height": 1300, "extmetadata": {
            "LicenseShortName": {"value": "CC BY 2.0"}, "Categories": {"value": "Edson Fachin"},
            "ImageDescription": {"value": assunto + quem_aparece}}}]}
    c = replace(candidata_da_pagina(pagina, ACEITAS), fonte="marcada", retrata="Edson Fachin")
    assert "Amaral" not in c.descricao and com_prova([c], fachin) == []


def test_legenda_da_nasa_prova_o_astronauta():
    [c] = com_prova([_foto("Kjell Lindgren training", "nasa")], KJELL)
    assert "NASA" in c.prova


def _item_da_nasa(**dados) -> dict:
    link = "http://images-assets.nasa.gov/image/x/x~{}.jpg"
    return {"data": [{"nasa_id": "x", "title": "Training", "date_created": "2022-04-01T00:00:00Z", **dados}],
            "links": [{"href": link.format("orig"), "width": 4000, "height": 3000},
                      {"href": link.format("large"), "width": 1920, "height": 1440},
                      {"href": link.format("small"), "width": 640, "height": 480}]}


class _Responde:
    def __init__(self, *itens):
        self.itens, self.pedidos = itens, []

    def perguntar(self, servico, params, porta=""):
        self.pedidos.append(params)
        return {"collection": {"items": list(self.itens)}}


def test_nasa_tira_foto_de_terceiros_e_credita_a_nasa():
    servicos = _Responde(_item_da_nasa(photographer="Bill Stafford"), _item_da_nasa(description="Photo: SpaceX"),
                         _item_da_nasa(secondary_creator="ESA"))
    [c] = Acervos(servicos, ACEITAS).da_nasa("training")
    assert (c.autor, c.licenca, c.data) == ("NASA/Bill Stafford", LICENCA_NASA, "2022-04-01")
    assert c.miniatura.startswith("https://") and c.grande.endswith("~large.jpg")


def test_nasa_respeita_a_lista_de_licencas_do_canal():
    servicos = _Responde(_item_da_nasa())
    assert Acervos(servicos, ("cc-by",)).da_nasa("training") == [] and servicos.pedidos == []


def test_ocupado_passa_adiante():
    class Cheio:
        def commons(self, params):
            raise Ocupado("o Wikimedia")

    with pytest.raises(Ocupado):
        Acervos(Cheio(), ACEITAS).pelo_texto("gripen")
