import json
from dataclasses import replace
from pathlib import Path

from esteira import autoria, montar
from esteira.midia import ErroMidia, sondar
from esteira.montar import montar_episodio
from esteira.publicar.post import ler_post
from esteira.receita import NOME_ARQUIVO, Musica, gravar_receita, ler_receita
from tests.auxiliares import preparar_episodio_teste, preparar_teste

BOM = {"numero": 1, "titulo": "Bom corte", "inicio": 1.0, "fim": 62.9, "clima": "leve"}
OUTRO = {**BOM, "numero": 2, "titulo": "Outro"}


def _preparado(tmp_path, cortes=(BOM,)):
    pasta, cartao = preparar_episodio_teste(tmp_path, list(cortes))
    preparar_teste(pasta)
    return pasta, cartao


def test_montar_gera_corte_mp4(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    uniao = "sem enquadramento.json: rode planos; sem música para o clima leve"
    assert montar_episodio(pasta, cartao=cartao) == {1: f"ok com alertas: {uniao}"}
    corte = pasta / "01-bom-corte"
    assert sondar(corte / "corte.mp4").duracao > 62
    assert not (corte / "final.mp4").exists()
    assert (corte / "imagens-sugeridas").is_dir() and (corte / "video-final").is_dir()
    registro = json.loads((corte / "trabalho" / "registro.json").read_text("utf-8"))
    assert registro["resultado"] == f"ok com alertas: {uniao}"
    assert registro["alertas"] == ["sem enquadramento.json: rode planos", "sem música para o clima leve"]
    assert registro["faixas"] and registro["corte"]["numero"] == 1


def test_receita_invalida_nao_para_os_outros(tmp_path):
    pasta, cartao = _preparado(tmp_path, [BOM, OUTRO])
    corte = pasta / "01-bom-corte"
    receita = ler_receita(corte / "trabalho")
    receita.musica = Musica(str(tmp_path / "nao-existe.mp3"), -20.0)
    gravar_receita(corte / "trabalho", receita)
    r = montar_episodio(pasta, cartao=cartao)
    assert r[1].startswith("erro: ") and "não encontrada" in r[1]
    assert r[2].startswith("ok")
    assert not (corte / "corte.mp4").exists()
    assert json.loads((corte / "trabalho" / "registro.json").read_text("utf-8"))["resultado"] == r[1]


def _corte_com_musica_que_sumiu(tmp_path):
    from esteira.julgamento import texto_do_post
    from esteira.musica import credito
    from esteira.publicar.post import Textos

    pasta, cartao = _preparado(tmp_path)
    corte = pasta / "01-bom-corte"
    musica = Musica(str(tmp_path / "nao-existe.mp3"), -20.0, "Ice Flow", credito("Ice Flow"))
    gravar_receita(corte / "trabalho", replace(ler_receita(corte / "trabalho"), musica=musica))
    textos = Textos("Um título", f"Descrição.\n\n{musica.credito}", f"Insta.\n\n{musica.credito}\n\n#f1", f"Tik. {musica.credito}. #f1")
    (corte / "post.md").write_text(texto_do_post(textos, musica), "utf-8")
    return pasta, cartao, corte


def test_musica_que_sumiu_monta_sem_ela_e_tira_o_credito(tmp_path):
    pasta, cartao, corte = _corte_com_musica_que_sumiu(tmp_path)
    autoria.registrar(corte, *autoria.VIGIADOS, base=pasta)
    resultado = montar_episodio(pasta, cartao=cartao, aceita_sem_musica=True)[1]
    assert resultado.startswith("ok com alertas: ") and "sem música: o arquivo de Ice Flow não está neste computador" in resultado
    assert resultado.count("sem música") == 2  # o do preparar, de antes de existir a receita com música, e este
    assert sondar(corte / "corte.mp4").tem_audio
    assert ler_receita(corte / "trabalho").musica is None
    texto = (corte / "post.md").read_text("utf-8")
    assert "Ice Flow" not in texto and "MacLeod" not in texto and "## Música\nSem música.\n" in texto
    lido = ler_post(corte / "post.md")
    assert (lido.youtube_descricao, lido.instagram, lido.tiktok) == ("Descrição.", "Insta.\n\n#f1", "Tik. #f1")
    autoria.registrar(corte, "corte.mp4", base=pasta)
    assert autoria.por_que_nao_refazer(corte, 1) is None  # segue sendo da esteira: o próximo fazer pode refazer


def test_musica_que_sumiu_nao_apaga_o_que_a_pessoa_escreveu(tmp_path, monkeypatch):
    pasta, cartao, corte = _corte_com_musica_que_sumiu(tmp_path)
    autoria.registrar(corte, *autoria.VIGIADOS, base=pasta)
    post = corte / "post.md"
    post.write_text(post.read_text("utf-8").replace("Um título", "O meu título"), "utf-8")
    monkeypatch.setattr(montar, "renderizar_final", lambda *args, **kwargs: ["sem música"])
    assert montar_episodio(pasta, cartao=cartao, aceita_sem_musica=True)[1].startswith("ok")
    assert "O meu título" in post.read_text("utf-8") and "Ice Flow" not in post.read_text("utf-8")
    assert "post.md" in autoria.por_que_nao_refazer(corte, 1)  # a mudança dela continua valendo como dela


def test_montagem_que_falha_nao_mexe_no_texto(tmp_path, monkeypatch):
    pasta, cartao, corte = _corte_com_musica_que_sumiu(tmp_path)

    def quebra(*args, **kwargs):
        raise ErroMidia("ffmpeg falhou")

    monkeypatch.setattr(montar, "renderizar_final", quebra)
    assert montar_episodio(pasta, cartao=cartao, aceita_sem_musica=True)[1] == "erro: ffmpeg falhou"
    assert "Ice Flow" in (corte / "post.md").read_text("utf-8") and ler_receita(corte / "trabalho").musica is not None


def test_corte_sem_receita(tmp_path):
    pasta, cartao = preparar_episodio_teste(tmp_path, [BOM])
    assert montar_episodio(pasta, cartao=cartao) == {1: "erro: montagem.json não encontrado, rode preparar"}


def test_montar_nao_sobrescreve_corte_sem_forcar(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    montar_episodio(pasta, cartao=cartao)
    assert montar_episodio(pasta, cartao=cartao)[1] == "erro: corte.mp4 já existe, use --forcar"
    assert montar_episodio(pasta, forcar=True, cartao=cartao)[1].startswith("ok")


def test_montar_forcar_preserva_video_final(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    montar_episodio(pasta, cartao=cartao)
    meu = pasta / "01-bom-corte" / "video-final" / "meu.mp4"
    meu.write_bytes(b"meu video editado 123")
    assert montar_episodio(pasta, forcar=True, cartao=cartao)[1].startswith("ok")
    assert meu.read_bytes() == b"meu video editado 123"


def test_forcar_com_falha_nao_deixa_corte_antigo(tmp_path, monkeypatch):
    pasta, cartao = _preparado(tmp_path)
    montar_episodio(pasta, cartao=cartao)

    def falhar(*args, **kwargs):
        raise ErroMidia("falhou")

    monkeypatch.setattr(montar, "renderizar_final", falhar)
    assert montar_episodio(pasta, forcar=True, cartao=cartao)[1] == "erro: falhou"
    assert not (pasta / "01-bom-corte" / "corte.mp4").exists()


def test_erro_de_sistema_nao_para_os_outros(tmp_path, monkeypatch):
    pasta, cartao = _preparado(tmp_path, [BOM, OUTRO])
    original = montar.renderizar_final

    def falhar_no_primeiro(receita, video, cartao, pasta_corte, saida, sobreposicao=None, imagens=(), vozes=()):
        if "01-" in str(saida):
            raise PermissionError("arquivo aberto")
        return original(receita, video, cartao, pasta_corte, saida, sobreposicao, imagens=imagens)

    monkeypatch.setattr(montar, "renderizar_final", falhar_no_primeiro)
    r = montar_episodio(pasta, cartao=cartao)
    assert r[1].startswith("erro") and r[2].startswith("ok")


def test_filtra_por_numero(tmp_path):
    pasta, cartao = _preparado(tmp_path, [BOM, OUTRO])
    assert list(montar_episodio(pasta, {2}, cartao=cartao)) == [2]


def test_corte_travado_com_forcar_nao_derruba_os_outros(tmp_path, monkeypatch):
    pasta, cartao = _preparado(tmp_path, [BOM, OUTRO])
    for nome in ("01-bom-corte", "02-outro"):
        (pasta / nome / "corte.mp4").write_bytes(b"")
    unlink = Path.unlink

    def travar(self, *args, **kwargs):
        if self.name == "corte.mp4" and "01-" in str(self):
            raise PermissionError("em uso por outro processo")
        return unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", travar)
    monkeypatch.setattr(montar, "renderizar_final", lambda *args, **kwargs: [])
    r = montar_episodio(pasta, forcar=True, cartao=cartao)
    assert r[1].startswith("erro: ") and "em uso" in r[1]
    assert r[2].startswith("ok")
    registro = json.loads((pasta / "01-bom-corte" / "trabalho" / "registro.json").read_text("utf-8"))
    assert registro["resultado"] == r[1]


def test_ler_receita_ignora_imagens_antigas(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    trabalho = pasta / "01-bom-corte" / "trabalho"
    dados = json.loads((trabalho / NOME_ARQUIVO).read_text("utf-8"))
    dados["imagens"] = [{"inicio": 1.0, "fim": 3.0, "arquivo": "imagens/a.jpg", "licenca": ""}]
    (trabalho / NOME_ARQUIVO).write_text(json.dumps(dados), "utf-8")
    assert ler_receita(trabalho).faixas


def _gravar_alerta_do_preparar(corte: Path) -> None:
    arquivo = corte / "trabalho" / "registro.json"
    registro = json.loads(arquivo.read_text("utf-8")) if arquivo.exists() else {}
    registro["alertas"] = registro["alertas_preparar"] = ["00:05 voz V3 sem pessoa"]
    arquivo.write_text(json.dumps(registro), "utf-8")


def test_montar_preserva_alertas_do_preparar(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    corte = pasta / "01-bom-corte"
    _gravar_alerta_do_preparar(corte)
    resultado = montar_episodio(pasta, cartao=cartao)[1]
    registro = json.loads((corte / "trabalho" / "registro.json").read_text("utf-8"))
    assert registro["alertas"] == ["00:05 voz V3 sem pessoa", "sem música"]
    assert "00:05 voz V3 sem pessoa" in resultado and "sem música" in resultado
    montar_episodio(pasta, forcar=True, cartao=cartao)
    registro = json.loads((corte / "trabalho" / "registro.json").read_text("utf-8"))
    assert registro["alertas"] == ["00:05 voz V3 sem pessoa", "sem música"]


def test_montar_ignora_registro_ilegivel(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    (pasta / "01-bom-corte" / "trabalho" / "registro.json").write_text("{quebrado", "utf-8")
    assert montar_episodio(pasta, cartao=cartao) == {1: "ok com alertas: sem música"}


def test_revisao_mostra_alertas_de_quem_fala(tmp_path):
    from esteira.revisao import escrever_revisao

    pasta, cartao = _preparado(tmp_path)
    _gravar_alerta_do_preparar(pasta / "01-bom-corte")
    montar_episodio(pasta, cartao=cartao)
    texto = escrever_revisao(pasta).read_text("utf-8")
    assert "Alertas: 00:05 voz V3 sem pessoa; sem música" in texto


def test_remontar_tira_alerta_de_render_antigo(tmp_path, monkeypatch):
    pasta, cartao = _preparado(tmp_path)
    montar_episodio(pasta, cartao=cartao)
    arquivo = pasta / "01-bom-corte" / "trabalho" / "registro.json"
    registro = json.loads(arquivo.read_text("utf-8"))
    registro["alertas_preparar"] = ["00:05 voz V3 sem pessoa"]
    registro["alertas"] = ["00:05 voz V3 sem pessoa", "áudio perto de saturar: -0.2 dB"]
    arquivo.write_text(json.dumps(registro), "utf-8")
    monkeypatch.setattr(montar, "renderizar_final", lambda *args, **kwargs: [])
    montar_episodio(pasta, forcar=True, cartao=cartao)
    registro = json.loads(arquivo.read_text("utf-8"))
    assert registro["alertas"] == ["00:05 voz V3 sem pessoa"]
    assert registro["alertas_preparar"] == ["00:05 voz V3 sem pessoa"]


def _render_falso(capturados):
    def renderizar(receita, *args, **kwargs):
        capturados.append(list(receita.planos))
        return []

    return renderizar


def test_montar_usa_enquadramento_editado_depois_do_preparar(tmp_path, monkeypatch):
    from esteira.planos import Plano, gravar_planos

    pasta, cartao = preparar_episodio_teste(tmp_path, [BOM])
    trabalho = pasta / "01-bom-corte" / "trabalho"
    trabalho.mkdir(parents=True)
    gravar_planos(trabalho, [Plano(1.0, 62.9, x=0.3, zoom=1.5)])
    preparar_teste(pasta)
    editados = [Plano(1.0, 30.0, x=0.7, zoom=2.0), Plano(30.0, 62.9, x=0.2, zoom=1.0)]
    gravar_planos(trabalho, editados)
    capturados = []
    monkeypatch.setattr(montar, "renderizar_final", _render_falso(capturados))
    assert montar_episodio(pasta, cartao=cartao)[1].startswith("ok")
    assert capturados == [editados]
    assert ler_receita(trabalho).planos == [Plano(1.0, 62.9, x=0.3, zoom=1.5)]


def test_montar_recusa_zoom_fora_da_faixa(tmp_path, monkeypatch):
    from esteira.planos import Plano, gravar_planos

    pasta, cartao = _preparado(tmp_path)
    trabalho = pasta / "01-bom-corte" / "trabalho"
    capturados = []
    monkeypatch.setattr(montar, "renderizar_final", _render_falso(capturados))
    for zoom in (2.5, 0.8):
        gravar_planos(trabalho, [Plano(1.0, 30.0), Plano(30.0, 62.9, zoom=zoom)])
        resultado = montar_episodio(pasta, forcar=True, cartao=cartao)[1]
        assert resultado == "erro: enquadramento.json: zoom fora de 1,0 a 2,0 no plano 2"
    assert capturados == []


def _com_foto_pronta(pasta, *outros):
    """Um momento de foto de 1 a 3 s com o arquivo vermelho já baixado pela esteira (como o sugerir deixa)."""
    from PIL import Image

    from esteira.pedidos import Momento, gravar_pedidos

    corte = pasta / "01-bom-corte"
    candidata = {"titulo": "File:A1.jpg", "pagina": "https://c/A1", "autor": "Fulano", "licenca": "CC BY-SA 4.0"}
    foto = Momento(1.0, 3.0, "a placa", "foto", "Placa", busca="placa", candidatas=[candidata], escolhas=[1])
    gravar_pedidos(corte / "trabalho", [foto, *outros])
    (corte / "imagens-sugeridas").mkdir(exist_ok=True)
    Image.new("RGB", (1080, 1920), (255, 0, 0)).save(corte / "imagens-sugeridas" / "0001-placa-1.jpg")
    (corte / "trabalho" / "sugeridas.json").write_text(json.dumps(["0001-placa-1.jpg"]), "utf-8")
    (corte / "trabalho" / "creditos.json").write_text(json.dumps({"0001-placa-1.jpg": candidata}), "utf-8")
    return corte


def _vermelho_em(video, segundo, destino):
    from PIL import Image

    from esteira.midia import executar_ffmpeg

    executar_ffmpeg(["-y", "-ss", f"{segundo}", "-i", str(video), "-frames:v", "1", str(destino)])
    r, g, b = Image.open(destino).convert("RGB").getpixel((540, 960))
    return r > 200 and g < 70 and b < 70


def test_montar_poe_as_imagens_prontas_e_registra(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    corte = _com_foto_pronta(pasta)
    assert montar_episodio(pasta, cartao=cartao)[1].startswith("ok")
    registro = json.loads((corte / "trabalho" / "registro.json").read_text("utf-8"))
    mtime = (corte / "imagens-sugeridas" / "0001-placa-1.jpg").stat().st_mtime_ns
    assert registro["imagens"] == [{
        "inicio": 1.0, "fim": 3.0, "arquivo": "imagens-sugeridas/0001-placa-1.jpg", "tipo": "foto",
        "disposicao": "", "momento": "0001-placa", "modificado_ns": mtime, "original": "", "onde": None, "pedido": None,
        "credito": {"autor": "Fulano", "licenca": "CC BY-SA 4.0", "pagina": "https://c/A1", "titulo": "File:A1.jpg"},
    }]
    assert _vermelho_em(corte / "corte.mp4", 2.0, tmp_path / "q.png")
    assert not _vermelho_em(corte / "corte.mp4", 4.0, tmp_path / "q2.png")


def test_montar_alerta_momento_sem_imagem(tmp_path):
    from esteira.pedidos import Momento

    pasta, cartao = _preparado(tmp_path)
    corte = _com_foto_pronta(pasta, Momento(10.0, 13.0, "chovia", "ia", "Chuva", prompt="chuva", aprovado=True))
    resultado = montar_episodio(pasta, cartao=cartao)[1]
    assert "imagem 0:10 Chuva fora do vídeo: IA ainda não gerada" in resultado
    registro = json.loads((corte / "trabalho" / "registro.json").read_text("utf-8"))
    assert "imagem 0:10 Chuva fora do vídeo: IA ainda não gerada" in registro["alertas"]
    assert [i["momento"] for i in registro["imagens"]] == ["0001-placa"]


def test_montar_sem_imagens(tmp_path):
    pasta, cartao = _preparado(tmp_path)
    corte = _com_foto_pronta(pasta)
    assert montar_episodio(pasta, cartao=cartao, sem_imagens=True)[1].startswith("ok")
    registro = json.loads((corte / "trabalho" / "registro.json").read_text("utf-8"))
    assert registro["imagens"] == []
    assert not _vermelho_em(corte / "corte.mp4", 2.0, tmp_path / "q.png")


# --- identidade configurável: encerramentos e sobreposição ---------------------------------------------------


def _render_que_guarda(chamadas):
    def renderizar(receita, video, cartao, pasta, saida, sobreposicao=None, imagens=(), vozes=()):
        chamadas.append((receita.encerramento, cartao, sobreposicao))
        return []

    return renderizar


def test_sem_videos_de_encerramento_o_corte_sai_sem_encerramento(tmp_path, monkeypatch):
    from esteira import cortar

    pasta, _ = _preparado(tmp_path)
    chamadas = []
    monkeypatch.setattr(cortar, "ENCERRAMENTOS", [])
    monkeypatch.setattr(montar, "renderizar_final", _render_que_guarda(chamadas))
    monkeypatch.setattr(montar, "_sobreposicao", lambda tela: (_ for _ in ()).throw(AssertionError("não precisava")))
    assert montar_episodio(pasta)[1].startswith("ok")
    assert chamadas == [(False, None, None)]
    assert ler_receita(pasta / "01-bom-corte" / "trabalho").encerramento is True  # a receita gravada não muda


def test_com_encerramentos_o_rodizio_e_a_sobreposicao_seguem_como_antes(tmp_path, monkeypatch):
    from esteira import cortar

    pasta, _ = _preparado(tmp_path, [BOM, OUTRO])
    chamadas = []
    videos = [tmp_path / "fim-a.mp4", tmp_path / "fim-b.mp4"]
    monkeypatch.setattr(cortar, "ENCERRAMENTOS", videos)
    monkeypatch.setattr(montar, "renderizar_final", _render_que_guarda(chamadas))
    monkeypatch.setattr(montar, "_sobreposicao", lambda tela: tmp_path / "por-cima.png")
    assert all(r.startswith("ok") for r in montar_episodio(pasta).values())
    assert chamadas == [(True, videos[0], tmp_path / "por-cima.png"), (True, videos[1], tmp_path / "por-cima.png")]


def _assets_falsos(tmp_path, monkeypatch, arroba):
    from esteira import caminhos, config

    padrao = tmp_path / "assets" / "encerramento.png"
    monkeypatch.setattr(caminhos, "AUTOMACAO", tmp_path)
    monkeypatch.setattr(caminhos, "SOBREPOSICAO_PADRAO", padrao)
    monkeypatch.setattr(caminhos, "SOBREPOSICAO", padrao)
    monkeypatch.setattr(config, "atual", lambda: config.Config(arroba=arroba))
    geradas = []

    def gerar(saida):
        geradas.append(saida)
        saida.parent.mkdir(parents=True, exist_ok=True)
        saida.write_bytes(b"png")
        return saida

    monkeypatch.setattr(montar, "gerar_sobreposicao", gerar)
    return padrao, geradas


def test_sobreposicao_gerada_uma_vez_e_de_novo_se_a_logo_mudar(tmp_path, monkeypatch):
    import os

    from esteira import caminhos

    _, geradas = _assets_falsos(tmp_path, monkeypatch, "@Meu.Canal")
    logo = tmp_path / "logo.png"
    monkeypatch.setattr(caminhos, "LOGO", logo)
    esperada = tmp_path / "assets" / "encerramento-meu-canal-1e50dc.png"
    assert montar._sobreposicao() == esperada and geradas == [esperada]
    assert montar._sobreposicao() == esperada and geradas == [esperada]  # já existe: não gera de novo
    logo.write_bytes(b"png")
    os.utime(logo, (esperada.stat().st_mtime + 60,) * 2)
    assert montar._sobreposicao() == esperada and geradas == [esperada, esperada]


def test_sem_logo_nem_arroba_nada_por_cima(tmp_path, monkeypatch):
    from esteira import caminhos

    _, geradas = _assets_falsos(tmp_path, monkeypatch, "")
    monkeypatch.setattr(caminhos, "LOGO", tmp_path / "nao-tem.png")
    assert montar._sobreposicao() is None and geradas == []


def test_sobreposicao_configurada_que_falta_e_erro_e_nada_e_gravado(tmp_path, monkeypatch):
    import pytest

    from esteira import caminhos

    _, geradas = _assets_falsos(tmp_path, monkeypatch, "@outro")
    monkeypatch.setattr(caminhos, "SOBREPOSICAO", tmp_path / "3 - Identidade" / "por-cima.png")
    with pytest.raises(ErroMidia, match="sobreposição não encontrada"):
        montar._sobreposicao()
    monkeypatch.setattr(caminhos, "SOBREPOSICAO", None)
    assert montar._sobreposicao() is None
    assert geradas == []


def test_canal_novo_nivela_a_voz_baixa_ja_na_primeira_montagem(tmp_path, monkeypatch):
    """Gravação baixa (-27,5 LUFS) num canal recém-criado: o corte sai no volume das redes, sem montar duas vezes."""
    from esteira import canal, caminhos, config
    from esteira.conferencia import julgar_som, medir_som
    from esteira.midia import executar_ffmpeg

    pasta, cartao = _preparado(tmp_path)
    baixo = tmp_path / "baixo.mp4"
    fala = "aevalsrc=0.11*sin(2*PI*220*t)*(0.35+0.65*abs(sin(3*t))):s=44100:d=80"  # sobe e desce como uma fala
    executar_ffmpeg(["-y", "-i", str(tmp_path / "v.mp4"), "-f", "lavfi", "-i", fala, "-map", "0:v", "-map", "1:a",
                     "-c:v", "copy", "-c:a", "aac", str(baixo)])
    baixo.replace(tmp_path / "v.mp4")
    novo = canal.Canal("Meu Canal", "@meucanal", "")
    (tmp_path / "clipline.toml").write_text(canal.texto_do_toml(novo, None, [], caminhos.LOGO_PADRAO), "utf-8")

    ajustes = config.ler(tmp_path / "clipline.toml")
    monkeypatch.setattr(config, "atual", lambda: ajustes)

    gravado = medir_som(tmp_path / "v.mp4", 61.0)
    assert -30 < gravado["lufs"] < -25 and julgar_som(gravado)[0].acao == "voz"  # como veio, pediria outra montagem
    assert montar_episodio(pasta, cartao=cartao)[1].startswith("ok")
    corte = medir_som(pasta / "01-bom-corte" / "corte.mp4", 61.0)
    assert abs(corte["lufs"] + 14) < 1.5 and "voz" not in [i.acao for i in julgar_som(corte, ajustes.voz_lufs)]
