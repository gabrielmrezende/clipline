"""A busca conferida contra um servidor de mentira com a busca em texto ocupada para sempre, como aconteceu de verdade."""

import dataclasses
import io

import numpy as np
import pytest
from PIL import Image

from esteira import acervos, config, fluxo_imagens, identidade, servicos
from esteira.fluxo_imagens import buscar_episodio
from esteira.pedidos import Momento, ler_pedidos
from tests import auxiliares_fotos
from tests.auxiliares_fotos import OCUPADA, pagina, servidor_de_fotos
from tests.auxiliares_identidade import responder
from tests.test_fluxo_imagens import _episodio
from tests.test_servicos import rapido  # noqa: F401 (as esperas em décimos de segundo)

UM_ROSTO = ((180.0, 60.0, 90.0, 120.0), 0.9, [])


@pytest.fixture(autouse=True)
def conferida(monkeypatch):
    ajustes = dataclasses.replace(config.Config(), imagens_busca="conferida", imagens_recorte="assunto")
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    monkeypatch.setattr(fluxo_imagens, "detector_de_rostos", lambda: lambda quadro: [UM_ROSTO])
    monkeypatch.setattr(identidade, "WIKIPEDIAS", [dataclasses.replace(w, intervalo=0.0) for w in servicos.WIKIPEDIAS])
    for modulo in (identidade, acervos):
        monkeypatch.setattr(modulo, "WIKIDATA", dataclasses.replace(servicos.WIKIDATA, intervalo=0.0))
    monkeypatch.setattr(acervos, "NASA", dataclasses.replace(servicos.NASA, intervalo=0.0))
    feitas = []

    def foto(*_):
        """Cada miniatura é uma cena diferente; a mesma cor em todas viraria "repetida"."""
        feitas.append(1)
        cena = np.random.default_rng(len(feitas)).integers(20, 230, (6, 8, 3), dtype=np.uint8)
        saida = io.BytesIO()
        Image.fromarray(cena).resize((500, 320), Image.Resampling.BICUBIC).save(saida, "JPEG", quality=92)
        return saida.getvalue()

    monkeypatch.setattr(auxiliares_fotos, "foto_jpeg", foto)


def _momento(**extra):
    return Momento(10.0, 13.0, "fala", "foto", "Momento", **extra)


def _regra(servidor, texto=OCUPADA, categorias=None, titulos=None):
    """Wikidata e Wikipédia gravados; no Commons, o título, a categoria e a imagem principal respondem, e o texto não."""
    def regra(p, vez):
        def paginas(*nomes, **info):
            return {"query": {"pages": [pagina(servidor[0].url, n, i, **info) for i, n in enumerate(nomes, 1)]}}

        if "q" in p:
            return {"collection": {"items": []}}
        if p.get("generator") == "search":
            if p["gsrsearch"].startswith("intitle:"):
                return paginas(*(titulos or {}).get(p["gsrsearch"].removesuffix(" filetype:bitmap"), ()))
            return {"query": {"pages": []}} if "haswbstatement" in p["gsrsearch"] else texto
        if p.get("generator") == "categorymembers":
            nome = p["gcmtitle"].split(":", 1)[1]
            return paginas(f"{nome} em 2024", "Evento com Beltrano da Silva", f"{nome} logo")
        if p.get("srnamespace") == "14":
            return {"query": {"search": [{"title": f"Category:{c}"} for c in categorias or []]}}
        if p["action"] == "wbgetentities" and p["ids"].startswith("M"):
            return {"entities": {}}
        if p["action"] == "query" and "titles" in p and p.get("prop") != "pageprops":
            return paginas(p["titles"].removeprefix("File:").removesuffix(".jpg"))
        return responder(p)
    return regra


def _buscar(tmp_path, momentos, prazo=3.0, **opcoes):
    ep, corte = _episodio(tmp_path, momentos)
    servidor = []
    with servidor_de_fotos(lambda p, vez: _regra(servidor, **opcoes)(p, vez)) as s:
        servidor.append(s)
        resultado = buscar_episodio(ep, None, [], servicos=s.servicos(prazo))[1]
        return resultado, ler_pedidos(corte / "trabalho"), corte, s


def test_busca_ocupada_para_sempre_e_a_pessoa_ainda_tem_foto(tmp_path):
    _, [m], corte, s = _buscar(tmp_path, [_momento(quem="João Campos", contexto="prefeito do Recife, PSB")])
    assert len(m.candidatas) == 2 and all(c["prova"] for c in m.candidatas)
    assert "Beltrano" not in " ".join(c["titulo"] for c in m.candidatas)
    assert m.identidade.startswith("João Campos (") and "Recife" in m.identidade and not m.pendente
    # O texto e o título não provam quem é a pessoa: não são nem perguntados.
    assert not any(p.get("generator") == "search" and "haswbstatement" not in p["gsrsearch"] for p in s.pedidos)
    assert m.candidatas[0]["rostos"] == [[0.36, 0.1875, 0.18, 0.375]]
    assert (corte / "trabalho" / "candidatas" / "miniaturas" / "01-1-1.jpg").is_file()


def test_nome_errado_na_transcricao_vira_o_certo_com_aviso(tmp_path):
    resultado, [m], *_ = _buscar(tmp_path, [_momento(quem="Chell Lindgren", contexto="NASA astronaut")])
    assert "Kjell Lindgren" in m.identidade and "Chell Lindgren" in m.aviso and m.aviso in resultado
    assert m.candidatas and all("Kjell" in c["prova"] for c in m.candidatas)


def test_xara_sem_prova_fica_sem_foto_e_diz_por_que(tmp_path):
    resultado, [m], *_ = _buscar(tmp_path, [_momento(quem="Marcos Pereira", contexto="vereador de Campinas")])
    assert m.candidatas == [] and not m.pendente  # não é para tentar de novo: não existe confirmação
    assert m.motivo.startswith("sem imagem: ") and "Marcos Pereira" in m.motivo and "sem candidata" in resultado


def test_coisa_sem_verbete_vem_das_categorias_parecidas(tmp_path):
    momento = _momento(buscas=["plataforma de petróleo", "oil platform"])
    _, [m], *_ = _buscar(tmp_path, [momento], categorias=["Oil platforms"])
    # A categoria traz de tudo: "Evento com Beltrano da Silva" não cita o que foi pedido e fica de fora.
    assert [c["titulo"] for c in m.candidatas] == ["File:Oil platforms em 2024.jpg"]
    assert not m.faltou and not m.pendente


def test_a_coisa_pedida_vem_do_titulo_com_a_busca_em_texto_ocupada(tmp_path):
    achadas = {"intitle:students intitle:classroom": [f"Students in classroom {i}" for i in range(12)]}
    _, [m], _, s = _buscar(tmp_path, [_momento(buscas=["students classroom laptops"])], titulos=achadas)
    assert len(m.candidatas) == 9 and all("classroom" in c["titulo"] for c in m.candidatas) and not m.pendente
    assert not any(p.get("srnamespace") == "14" for p in s.pedidos)  # já há o bastante: as categorias não são precisas


def test_o_nome_da_coisa_sozinho_nao_poe_uma_foto_na_frente(tmp_path):
    achadas = {"intitle:Recife intitle:street": ["Recife street market"]}
    _, [m], *_ = _buscar(tmp_path, [_momento(o_que="Recife", contexto="cidade", buscas=["Recife street"])], titulos=achadas)
    assert m.candidatas[0]["titulo"] == "File:Recife street market.jpg"


def test_nada_no_titulo_e_resposta_e_nao_servico_ocupado(tmp_path):
    """A busca em texto vive ocupada: esperar por ela era "rode de novo" para sempre."""
    _, [m], *_ = _buscar(tmp_path, [_momento(buscas=["buraco na rua"])], prazo=1.5)
    assert m.motivo == "sem imagem: nenhuma foto livre encontrada" and not m.pendente


def test_o_wikimedia_fora_do_ar_fica_para_depois_e_nao_sem_imagem(tmp_path):
    ep, corte = _episodio(tmp_path, [_momento(buscas=["buraco na rua"])])
    with servidor_de_fotos(lambda p, vez: OCUPADA) as s:
        buscar_episodio(ep, None, [], servicos=s.servicos(1.5))
    [m] = ler_pedidos(corte / "trabalho")
    assert "ocupado" in m.pendente and not m.motivo and not m.descartar


def test_a_foto_recusada_nao_volta(tmp_path):
    achadas = {"intitle:oil intitle:platform": ["Oil platform A", "Oil platform B"]}
    recusada = "https://commons.wikimedia.org/wiki/File:Oil_platform_A.jpg"
    _, [m], *_ = _buscar(tmp_path, [_momento(buscas=["oil platform"], recusadas=[recusada])], titulos=achadas)
    assert [c["titulo"] for c in m.candidatas] == ["File:Oil platform B.jpg"]


def test_sem_o_detector_so_vale_a_imagem_principal(tmp_path, monkeypatch):
    monkeypatch.setattr(fluxo_imagens, "detector_de_rostos", lambda: None)
    _, [m], *_ = _buscar(tmp_path, [_momento(quem="João Campos", contexto="prefeito do Recife, PSB")])
    assert [c["fonte"] for c in m.candidatas] == ["principal"]


def test_foto_de_grupo_nao_serve_para_uma_pessoa(tmp_path, monkeypatch):
    outro = ((20.0, 60.0, 88.0, 118.0), 0.9, [])
    monkeypatch.setattr(fluxo_imagens, "detector_de_rostos", lambda: lambda quadro: [UM_ROSTO, outro])
    _, [m], *_ = _buscar(tmp_path, [_momento(quem="João Campos", contexto="prefeito do Recife, PSB")])
    assert m.candidatas == [] and "mostra só João Campos" in m.motivo


def test_termo_escrito_no_painel_que_e_nome_de_gente_segue_a_regra_de_pessoa(tmp_path):
    _, [m], *_ = _buscar(tmp_path, [_momento(busca="Reid Wiseman")])
    assert "Wiseman" in m.identidade and m.candidatas and all(c["prova"] for c in m.candidatas)
