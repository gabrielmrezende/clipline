"""A cara dos cortes: qual chave manda, o que um clipline.toml antigo continua dando e as cores que se leem."""

import tomllib

import pytest

from esteira import aparencia, canal, config, estilo
from esteira.aparencia import ESTILOS, Visual, contraste, cor_acesa, cor_do_texto, resolver
from esteira.config import Config


def _ler(tmp_path, texto):
    arquivo = tmp_path / "clipline.toml"
    arquivo.write_text(texto, "utf-8")
    return config.ler(arquivo)


def test_sem_a_chave_e_a_aparencia_de_sempre(tmp_path):
    antigo = _ler(tmp_path, '[canal]\ncor = "#7C3AED"\n[legenda]\nestilo = "palavra"\ncor_destaque = "&H0000FF00"\naltura = 1250\n')
    v = resolver(antigo)
    assert (v.legenda, v.altura, v.cor_ass, v.tamanho, v.quebra) == ("palavra", 1250, "&H0000FF00", 100, "simples")
    pediu = _ler(tmp_path, '[legenda]\nestilo = "palavra"\nquebra = "equilibrada"\n')
    assert resolver(pediu).quebra == "equilibrada" and not resolver(pediu).nova
    assert not (v.gancho or v.enfase or v.sobre_imagens or v.nova)
    padrao = resolver(Config())
    assert padrao == Visual() and padrao.quebra == "simples"


@pytest.mark.parametrize("nome", [e for e in ESTILOS if e != "classico"])
def test_cada_estilo_liga_o_conjunto_e_fica_na_area_livre(tmp_path, nome):
    v = resolver(_ler(tmp_path, f'[visual]\nestilo = "{nome}"\n'))
    assert v.legenda == ESTILOS[nome]["legenda"] and v.gancho and v.sobre_imagens and v.nova and v.quebra == "equilibrada"
    assert v.altura + 200 <= 1440  # duas linhas acabam antes do texto do post do TikTok


@pytest.mark.parametrize("legenda", aparencia.LEGENDAS_NOVAS)
@pytest.mark.parametrize("tamanho", [100, 115, 140])
def test_a_legenda_nova_termina_antes_do_texto_dos_aplicativos(tmp_path, legenda, tamanho):
    """Letra maior desce mais; e, sem altura escrita, a legenda escolhida para um corte não vai para o lugar da "fixa"."""
    from esteira import legenda_animada

    for texto, do_corte in ((f'[visual]\nestilo = "podcast"\n[legenda]\nestilo = "{legenda}"\n', {"tamanho": tamanho}),
                            ("", {"legenda": legenda, "tamanho": tamanho})):
        v = resolver(_ler(tmp_path, texto), do_corte)
        assert v.legenda == legenda and v.altura + legenda_animada.descida(v) <= 1440
        assert v.altura >= 1080
    escrita = resolver(_ler(tmp_path, "[legenda]\naltura = 1500\n"), {"legenda": legenda, "tamanho": tamanho})
    assert escrita.altura == 1500  # a pessoa pediu: fica, e a conferência avisa


def test_a_chave_escrita_vale_mais_que_o_estilo(tmp_path):
    v = resolver(_ler(tmp_path, '[visual]\nestilo = "impacto"\n[legenda]\ntamanho = 90\naltura = 1000\nsobre_imagens = false\n[gancho]\n'
                                'ligado = false\ncartao = "vidro"\n'))
    assert (v.legenda, v.tamanho, v.altura, v.gancho, v.cartao, v.sobre_imagens) == ("impacto", 90, 1000, False, "vidro", False)


def test_a_chave_do_exemplo_antigo_segura_o_estilo_e_a_esteira_avisa(tmp_path):
    ajustes = _ler(tmp_path, '[visual]\nestilo = "impacto"\n[legenda]\nestilo = "fixa"\naltura = 1530\n')
    assert resolver(ajustes).legenda == "fixa"
    assert aparencia.chaves_no_caminho(ajustes) == ["[legenda] estilo", "[legenda] altura"]
    assert aparencia.chaves_no_caminho(Config()) == []


def test_o_pedido_do_corte_vale_mais_que_tudo(tmp_path):
    ajustes = _ler(tmp_path, '[visual]\nestilo = "impacto"\n[legenda]\ntamanho = 90\naltura = 1000\n')
    v = resolver(ajustes, {"estilo": "sobrio", "tamanho": 120, "gancho": False})
    assert (v.estilo, v.legenda, v.tamanho, v.altura, v.gancho) == ("sobrio", "limpa", 120, 1000, False)
    assert resolver(ajustes, {"estilo": "classico"}).legenda == "fixa"
    assert resolver(ajustes, {"legenda": "caixa"}).estilo == "impacto"


def test_a_cor_vem_do_canal_e_o_texto_se_le_nela(tmp_path):
    v = resolver(_ler(tmp_path, '[canal]\ncor = "#1E50DC"\n[visual]\nestilo = "podcast"\n'))
    assert v.cor == "#1E50DC"
    sem_cor = resolver(_ler(tmp_path, '[visual]\nestilo = "podcast"\n'))
    assert sem_cor.cor == "#FFE500"  # sem a cor do canal, o amarelo das legendas
    propria = resolver(_ler(tmp_path, '[canal]\ncor = "#1E50DC"\n[visual]\nestilo = "podcast"\n[legenda]\ncor_destaque = "&H0000FF00"\n'))
    assert propria.cor == "#00FF00"
    for cor in ("#1E50DC", "#FFE500", "#7C3AED", "#EF4444", "#22C55E", "#808080", "#000000", "#FFFFFF", "#0A0A3A"):
        assert contraste(cor_do_texto(cor), cor) >= 4.5, cor
        assert contraste(cor_acesa(cor), "#0B0B0F") >= 6.0, cor


@pytest.mark.parametrize("texto", [
    '[visual]\nestilo = "neon"\n', '[legenda]\ntamanho = 300\n', '[legenda]\nquebra = "torta"\n', '[gancho]\ncartao = "roxo"\n',
])
def test_valor_errado_no_toml(tmp_path, texto):
    with pytest.raises(config.ErroConfig, match="clipline.toml"):
        _ler(tmp_path, texto)


def test_o_init_escreve_um_estilo_novo_fora_do_texto_dos_aplicativos(tmp_path):
    texto = canal.texto_do_toml(canal.Canal("Meu canal", "@meucanal", ""), None, [], "Logos/logo.png")
    dados = tomllib.loads(texto)
    assert dados["visual"] == {"estilo": "podcast"} and dados["legenda"] == {"altura": 1240, "corrigir_nomes": True}
    v = resolver(_ler(tmp_path, texto))
    assert (v.legenda, v.altura, v.gancho) == ("caixa", 1240, True)


def test_aprender_o_estilo_nao_troca_a_legenda_nova_pela_antiga(tmp_path):
    ajustes = _ler(tmp_path, '[visual]\nestilo = "podcast"\n')
    medidas = [estilo.Medidas(f"v{k}", 70.0, 5.0, 8.0, -14.0, -1.0, legenda_topo=1240 + estilo.TOPO_DA_LETRA, legenda_altura=60,
                              legenda_presenca=1.0, legenda_colorida=0.9) for k in range(6)]
    linhas = estilo.proposta(estilo.Estilo("@x", medidas), ajustes)
    assert not [linha for linha in linhas if linha[0] == "legenda"]
