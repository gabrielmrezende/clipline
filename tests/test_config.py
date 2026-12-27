import shutil
from pathlib import Path

import pytest

from esteira import config


def test_sem_arquivo_valem_os_padroes_de_sempre(tmp_path):
    c = config.ler(tmp_path / "nao-existe.toml")
    assert (c.duracao_minima, c.duracao_maxima, c.legenda_estilo, c.normalizar_voz) == (60.0, 120.0, "fixa", False)


def test_exemplo_do_repositorio_e_igual_aos_padroes(tmp_path):
    exemplo = Path(__file__).resolve().parent.parent / "clipline.exemplo.toml"
    lida = config.ler(exemplo)
    assert lida == config.Config()
    assert lida.extras == {}


def test_secoes_e_tipos(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text('[duracao]\nminima = 45\nmaxima = 90\n[legenda]\nestilo = "palavra"\n[voz]\nnormalizar = true\n', "utf-8")
    c = config.ler(arquivo)
    assert (c.duracao_minima, c.duracao_maxima, c.legenda_estilo, c.normalizar_voz) == (45.0, 90.0, "palavra", True)


@pytest.mark.parametrize("texto", ['[legenda]\nestilo = "neon"\n', '[duracao]\nminima = "dez"\n', "isto não é toml = ="])
def test_erros_claros(tmp_path, texto):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text(texto, "utf-8")
    with pytest.raises(config.ErroConfig, match="clipline.toml"):
        config.ler(arquivo)


def test_idioma_e_licencas(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text('[transcricao]\nidioma = "es"\n[imagens]\nlicencas = ["cc0", "cc-by"]\n', "utf-8")
    c = config.ler(arquivo)
    assert (c.transcricao_idioma, c.imagens_licencas) == ("es", ("cc0", "cc-by"))


def test_padrao_de_idioma_e_licencas(tmp_path):
    c = config.ler(tmp_path / "nao-existe.toml")
    assert c.transcricao_idioma == "auto"  # num canal em português a descoberta dá "pt", como sempre foi
    assert c.imagens_licencas == ("cc0", "dominio-publico", "cc-by", "cc-by-sa")


@pytest.mark.parametrize("texto", [
    '[transcricao]\nidioma = "pt-BR"\n', '[transcricao]\nidioma = 1\n', '[imagens]\nlicencas = ["cc-by-nc"]\n',
    '[imagens]\nlicencas = []\n', '[imagens]\nlicencas = "cc0"\n',
])
def test_idioma_e_licencas_invalidos(tmp_path, texto):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text(texto, "utf-8")
    with pytest.raises(config.ErroConfig, match="clipline.toml"):
        config.ler(arquivo)


def test_secao_enquadramento(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text("[enquadramento]\nsuave = true\ntela_dividida = true\n", "utf-8")
    c = config.ler(arquivo)
    assert (c.enquadramento_suave, c.enquadramento_tela_dividida) == (True, True)
    assert c.extras == {}
    padrao = config.Config()
    assert (padrao.enquadramento_suave, padrao.enquadramento_tela_dividida) == (False, False)


def test_corrigir_nomes_fica_desligado_ate_o_dono_ligar(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text('[legenda]\nestilo = "palavra"\n', "utf-8")
    assert config.ler(arquivo).legenda_corrigir_nomes is False
    arquivo.write_text("[legenda]\ncorrigir_nomes = true\n", "utf-8")
    c = config.ler(arquivo)
    assert c.legenda_corrigir_nomes is True and c.extras == {}


def test_enquadramento_com_tipo_errado(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text('[enquadramento]\nsuave = "sim"\n', "utf-8")
    with pytest.raises(config.ErroConfig, match="enquadramento_suave"):
        config.ler(arquivo)


def test_vigia(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text("[vigia]\npor_dia = 3\nminimo_minutos = 20\n", "utf-8")
    c = config.ler(arquivo)
    assert (c.vigia_por_dia, c.vigia_minimo_minutos, c.extras) == (3, 20, {})


@pytest.mark.parametrize("texto, frase", [
    ("[vigia]\npor_dia = 0\n", r"por_dia vai de 1 a 24.*--desligar"),
    ("[vigia]\npor_dia = 25\n", "por_dia vai de 1 a 24"),
    ("[vigia]\nminimo_minutos = 0\n", "minimo_minutos"),
    ("[vigia]\npor_dias = 5\n", r"chave desconhecida em \[vigia\]: por_dias"),  # sem isto o limite seria outro, calado
    ("[automatico]\ncanal = \"UC\"\n", r"chave desconhecida em \[automatico\]: canal")])
def test_vigia_e_automatico_mal_escritos(tmp_path, texto, frase):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text(texto, "utf-8")
    with pytest.raises(config.ErroConfig, match=frase):
        config.ler(arquivo)


def test_busca_e_recorte_das_fotos_desligados_quando_a_chave_falta(tmp_path):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text("", "utf-8")
    assert (config.ler(arquivo).imagens_busca, config.ler(arquivo).imagens_recorte) == ("simples", "inteira")
    arquivo.write_text('[imagens]\nbusca = "conferida"\nrecorte = "assunto"\n', "utf-8")
    assert (config.ler(arquivo).imagens_busca, config.ler(arquivo).imagens_recorte) == ("conferida", "assunto")
    arquivo.write_text('[imagens]\nbusca = "melhor"\n', "utf-8")
    with pytest.raises(config.ErroConfig, match="busca deve ser um destes: simples, conferida"):
        config.ler(arquivo)
