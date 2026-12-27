import time
import urllib.parse

import pytest

from esteira.publicar import credenciais, http, instagram
from esteira.publicar.credenciais import ErroConexao
from esteira.publicar.http import ErroRede, Resultado
from esteira.publicar.instagram import Instagram, conectar, problemas_do_video
from tests.auxiliares_publicar import DATA, TEXTOS, Cofre, Resposta, Servidor, erro_http


@pytest.fixture
def video(tmp_path):
    caminho = tmp_path / "Corte 1.mp4"
    caminho.write_bytes(b"VIDEO")
    return caminho


def _preparar(monkeypatch, respostas, renovado_ha=60.0):
    servidor = Servidor(respostas)
    cofre = Cofre({
        "instagram:token": "TK",
        "instagram:user_id": "U1",
        "instagram:renovado_em": str(time.time() - renovado_ha),
    })
    monkeypatch.setattr(http, "_urlopen", servidor)
    monkeypatch.setattr(credenciais, "ler", cofre.ler)
    monkeypatch.setattr(credenciais, "gravar", cofre.gravar)
    return servidor, cofre


def _sequencia(status_final="FINISHED"):
    return [
        Resposta(200, {"id": "C1", "uri": "https://rupload.facebook.com/ig-api-upload/v27.0/C1"}),
        Resposta(200, {"success": True}),
        Resposta(200, {"status_code": "IN_PROGRESS"}),
        Resposta(200, {"status_code": status_final}),
        Resposta(200, {"id": "M1"}),
        Resposta(200, {"permalink": "https://www.instagram.com/reel/X/"}),
    ]


def test_reels_publicado(monkeypatch, video):
    servidor, _ = _preparar(monkeypatch, _sequencia())
    esperas = []
    r = Instagram(esperar=esperas.append).publicar(video, TEXTOS, DATA, "")
    assert r == Resultado("publicado", "https://www.instagram.com/reel/X/", "M1")
    criar = urllib.parse.parse_qs(servidor.pedidos[0].data.decode())
    assert servidor.pedidos[0].full_url == "https://graph.instagram.com/v27.0/U1/media"
    assert criar["media_type"] == ["REELS"] and criar["upload_type"] == ["resumable"]
    assert "Ice Flow" in criar["caption"][0]
    envio = servidor.pedidos[1]
    assert envio.get_header("Authorization") == "OAuth TK"
    assert envio.get_header("File_size") == "5"
    assert envio.data == b"VIDEO"
    assert urllib.parse.parse_qs(servidor.pedidos[4].data.decode())["creation_id"] == ["C1"]
    assert esperas == [10]


def test_a_capa_vai_em_milissegundos_e_o_resto_do_envio_nao_muda(monkeypatch, video):
    corpos = []
    for extras in ({"capa_ms": 2200}, {}):
        servidor, _ = _preparar(monkeypatch, _sequencia())
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "", **extras)
        corpos.append(urllib.parse.parse_qs(servidor.pedidos[0].data.decode()))
    assert corpos[0].pop("thumb_offset") == ["2200"] and corpos[0] == corpos[1]


def test_status_error_nao_e_temporario(monkeypatch, video):
    _preparar(monkeypatch, _sequencia("ERROR")[:4])
    with pytest.raises(ErroRede) as erro:
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")
    assert not erro.value.temporario


def test_tempo_de_processamento_esgotado(monkeypatch, video):
    respostas = _sequencia()[:2] + [Resposta(200, {"status_code": "IN_PROGRESS"}) for _ in range(60)]
    _preparar(monkeypatch, respostas)
    with pytest.raises(ErroRede, match="processamento"):
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")


def test_erro_190_pede_reconexao(monkeypatch, video):
    _preparar(monkeypatch, [erro_http(400, {"error": {"message": "token expirado", "code": 190}})])
    with pytest.raises(ErroConexao, match="reconecte com publicar conectar instagram$"):
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")


def test_renova_token_depois_de_um_dia(monkeypatch, video):
    respostas = [Resposta(200, {"access_token": "TK2", "expires_in": 5183944})] + _sequencia()
    servidor, cofre = _preparar(monkeypatch, respostas, renovado_ha=90000)
    Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")
    assert "refresh_access_token" in servidor.pedidos[0].full_url
    assert cofre.dados["instagram:token"] == "TK2"
    assert servidor.pedidos[2].get_header("Authorization") == "OAuth TK2"


def test_sem_token_pede_reconexao(monkeypatch, video):
    _, cofre = _preparar(monkeypatch, [])
    cofre.dados.pop("instagram:token")
    with pytest.raises(ErroConexao, match="conectar instagram$"):
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")


def test_permalink_falha_mas_reels_saiu(monkeypatch, video):
    _preparar(monkeypatch, _sequencia()[:5] + [erro_http(503)])
    r = Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")
    assert r == Resultado("publicado", "", "M1")


def test_media_publish_falha_e_incerto(monkeypatch, video):
    from esteira.publicar.http import ErroIncerto
    _preparar(monkeypatch, _sequencia()[:4] + [erro_http(503)])
    with pytest.raises(ErroIncerto):
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")


def test_a_imagem_de_ia_vai_com_o_rotulo_do_instagram(monkeypatch, video):
    for ia, esperado in ((True, ["true"]), (False, None)):
        servidor, _ = _preparar(monkeypatch, _sequencia())
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "", ia=ia)
        assert urllib.parse.parse_qs(servidor.pedidos[0].data.decode()).get("is_ai_generated") == esperado


def test_com_a_conta_do_facebook_vai_pelo_caminho_que_a_meta_documenta(monkeypatch, video):
    servidor, cofre = _preparar(monkeypatch, _sequencia(), renovado_ha=90000)
    cofre.dados["instagram:token"] = "EAAtoken"
    assert Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "").estado == "publicado"
    assert servidor.pedidos[0].full_url == "https://graph.facebook.com/v27.0/U1/media"  # e o token de Página não é renovado
    assert servidor.pedidos[1].get_header("Authorization") == "OAuth EAAtoken"


@pytest.mark.parametrize("resposta", [
    erro_http(400, {"error": {"message": "Param upload_type must be one of {}", "code": 100}}), Resposta(200, {"id": "C1"})])
def test_a_recusa_do_envio_direto_diz_como_trocar_e_nao_se_repete(monkeypatch, video, resposta):
    _preparar(monkeypatch, [resposta])
    with pytest.raises(ErroRede, match="token do Facebook") as erro:
        Instagram(esperar=lambda s: None).publicar(video, TEXTOS, DATA, "")
    assert not erro.value.temporario


def _pagina(nome, conta):
    return {"name": nome, "access_token": f"EAA-{nome}", **({"instagram_business_account": {"id": conta, "username": nome.lower()}} if conta else {})}


def test_conectar_com_o_token_do_facebook_guarda_o_da_pagina(monkeypatch, capsys):
    servidor, cofre = _preparar(monkeypatch, [Resposta(200, {"data": [_pagina("Loja", ""), _pagina("Canal", "I7"), _pagina("Outro", "I8")]})])
    monkeypatch.setattr(instagram, "pedir_segredo", lambda rotulo: "EAAusuario")
    monkeypatch.setattr("builtins.input", lambda pergunta: "2")
    conectar()
    assert servidor.pedidos[0].full_url.startswith("https://graph.facebook.com/v27.0/me/accounts?")
    assert (cofre.dados["instagram:token"], cofre.dados["instagram:user_id"]) == ("EAA-Outro", "I8")
    assert "EAA" not in capsys.readouterr().out


def test_pagina_sem_instagram_diz_o_que_falta_e_nao_troca_a_conta(monkeypatch):
    _, cofre = _preparar(monkeypatch, [Resposta(200, {"data": [_pagina("Loja", "")]})])
    monkeypatch.setattr(instagram, "pedir_segredo", lambda rotulo: "EAAusuario")
    with pytest.raises(ErroConexao, match="Instagram profissional"):
        conectar()
    assert cofre.dados["instagram:token"] == "TK"


def test_video_fora_dos_limites_e_avisado_antes_de_enviar():
    assert problemas_do_video(60, 20_000_000) == []
    assert "3 s a 15 min" in problemas_do_video(2, 1)[0] and "300 MB" in problemas_do_video(60, 400 * 1024 * 1024)[0]
