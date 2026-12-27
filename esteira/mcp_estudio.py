"""As ferramentas do Clipline Estúdio no servidor MCP: `tipos_de_video`, `criar_video`, `mudar_video`, `ver_video` e
`exportar_video`.

O agente da conversa escolhe a Skill, manda os arquivos da pessoa, responde à pergunta da proposta, olha os quadros e
ajusta. Acompanhar e responder é com as mesmas ferramentas dos cortes (`andamento`, `ler_pergunta`, `responder`). Nada
aqui publica, apaga ou gasta."""

import json
import tempfile
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from esteira.estudio.quadros import IMAGENS
from esteira.mcp_base import ErroFerramenta, dados, protegida
from esteira.mcp_producao import VIDEOS, imagens_para_conversa

QUADROS = 12
SONS = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac")
Projeto = Annotated[str, Field(description="O nome do vídeo no Estúdio, como veio em criar_video ou andamento.")]
Mudanca = Annotated[list[dict[str, Any]] | None, Field(description=(
    'Mudanças na linha do tempo, na ordem. Exemplos: {"faz":"mudar","id":"legenda-003","campos":{"texto":"..."}}, '
    '{"faz":"tirar","id":"efeito-001"}, {"faz":"tirar_trecho","de":90,"ate":150} (em quadros). Os ids e campos estão em ver_video.'))]
Ajustes = Annotated[dict[str, Any] | None, Field(description="Ajustes da Skill e seus valores (veja tipos_de_video com o nome dela).")]


class Estudio:
    """Métodos de `Ferramentas` (mcp_servidor.py), que dá `_comecar` e `trabalhos`."""

    @staticmethod
    def _do_estudio(nome: str):
        from esteira.estudio import projeto as projetos

        try:
            return projetos.achar((nome or "").strip())
        except projetos.ErroProjeto as erro:
            raise ErroFerramenta(f"não achei esse vídeo no Estúdio: {erro}") from None

    @protegida
    def tipos_de_video(
        self, skill: Annotated[str, Field(description="Só esta, com as entradas, os presets e todos os ajustes.")] = "",
    ) -> Any:
        """Os tipos de vídeo (Skills) que o Estúdio faz a partir dos arquivos da pessoa: fala com legenda, anúncio, tela dividida,
        antes e depois e outros. Comece por aqui quando ela tem material próprio e quer um vídeo pronto."""
        from esteira.estudio import registro
        from esteira.estudio_comandos import como_dict

        if skill:
            try:
                return como_dict(registro.achar(skill.strip()))
            except registro.ErroSkill as erro:
                raise ErroFerramenta(str(erro)) from None
        return [{"id": s.id, "nome": s.nome["pt"], "faz": s.descricao["pt"],
                 "recebe": [f"{e.papel}: {e.minimo} a {e.maximo} ({' ou '.join(e.tipos)})" for e in s.entradas]} for s in registro.todas()]

    @protegida
    def criar_video(
        self,
        skill: Annotated[str, Field(description="O id da Skill, como veio em tipos_de_video.")],
        arquivos: Annotated[list[str] | None, Field(description="Caminhos completos dos vídeos, fotos e sons da pessoa.")] = None,
        papeis: Annotated[dict[str, str] | None, Field(
            description='Quando o tipo do arquivo não basta: {"logo": "C:/fotos/logo.png"}.')] = None,
        textos: Annotated[dict[str, str] | None, Field(description='Texto digitado, por papel: {"roteiro": "..."}. Só o que a pessoa disse.')] = None,
        nome: Annotated[str, Field(description="Nome do vídeo.")] = "",
        preset: Annotated[str, Field(description="O estilo pronto; vazio usa o primeiro.")] = "",
        formato: Annotated[str, Field(description="9:16, 1:1, 16:9 ou 4:5.")] = "",
        ajustes: Ajustes = None,
        pedido: Annotated[str, Field(description="O que a pessoa pediu, nas palavras dela.")] = "",
        a_partir_de: Annotated[str, Field(description="Outro vídeo do Estúdio: este começa com o que ele tem. O outro não muda.")] = "",
        usar: Annotated[str, Field(description='Com a_partir_de: "material" (os mesmos arquivos) ou "video" (o vídeo pronto dele).')] = "material",
    ) -> dict:
        """Começa um vídeo novo com os arquivos da pessoa: mede o material, faz a proposta e monta uma prévia. Costuma parar
        com uma pergunta para você (veja andamento). Os arquivos dela não são alterados."""
        from esteira.estudio import registro

        try:
            escolhida = registro.achar(skill.strip())
        except registro.ErroSkill as erro:
            raise ErroFerramenta(f"{erro}. Veja tipos_de_video") from None
        if escolhida.porta:
            raise ErroFerramenta("este tipo de vídeo sai do vídeo longo: use a ferramenta fazer")
        if a_partir_de:
            if usar not in ("material", "video"):
                raise ErroFerramenta('usar é "material" ou "video"')
            if arquivos:
                raise ErroFerramenta("com a_partir_de, mande os arquivos a mais em papeis")
            argumentos = ["criar", f"--projeto={self._do_estudio(a_partir_de).id}", f"--em={escolhida.id}", f"--usar={usar}"]
        else:
            argumentos = ["criar", escolhida.id]
        for caminho in arquivos or []:
            argumentos.append(self._arquivo(caminho))
        argumentos += [f"--papel={papel}={self._arquivo(caminho)}" for papel, caminho in (papeis or {}).items()]
        argumentos += [f"--texto={papel}={texto}" for papel, texto in (textos or {}).items() if texto.strip()]
        argumentos += self._campos(nome=nome, preset=preset, formato=formato, pedido=pedido, ajustes=ajustes)
        return self._comecar([*argumentos, "--previa", "--motor=sessao", "--json"])

    @staticmethod
    def _arquivo(caminho: str) -> str:
        """Só vídeo, foto e som. Texto vem em `textos`: assim esta porta não lê um arquivo qualquer do computador."""
        arquivo = Path(caminho.strip().strip('"'))
        if not arquivo.is_absolute() or arquivo.suffix.lower() not in {*VIDEOS, *IMAGENS, *SONS} or not arquivo.is_file():
            raise ErroFerramenta(f"não achei vídeo, foto ou som em {caminho}: mande o caminho completo. Texto vai em textos")
        return str(arquivo)

    @staticmethod
    def _campos(ajustes: dict | None = None, **textos: str) -> list[str]:
        saida = [f"--{nome}={valor.strip()}" for nome, valor in textos.items() if valor and valor.strip()]
        for nome, valor in (ajustes or {}).items():
            saida.append(f"--ajuste={nome}={valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)}")
        return saida

    @protegida
    def mudar_video(
        self,
        projeto: Projeto,
        mudancas: Mudanca = None,
        preset: Annotated[str, Field(description="Troca o estilo pronto.")] = "",
        formato: Annotated[str, Field(description="Troca o formato.")] = "",
        ajustes: Ajustes = None,
        pedido: Annotated[str, Field(description="Um pedido novo, nas palavras da pessoa: a proposta é refeita.")] = "",
        outra: Annotated[bool, Field(description="Pede outra proposta, diferente das que ela já recusou.")] = False,
        desfazer: Annotated[int, Field(description="Desfaz as últimas mudanças, tantas quantas.", ge=0, le=50)] = 0,
    ) -> dict:
        """Muda um vídeo do Estúdio e refaz a prévia. O que a pessoa já tinha mudado continua. Só o pedaço que mudou é montado
        de novo."""
        p = self._do_estudio(projeto)
        campos = self._campos(preset=preset, formato=formato, pedido=pedido, ajustes=ajustes)
        campos += [f"--mudar={json.dumps(mudancas, ensure_ascii=False)}"] if mudancas else []
        campos += ["--outra"] if outra else []
        campos += [f"--desfazer={int(desfazer)}"] if desfazer else []
        if not campos:
            raise ErroFerramenta("diga o que mudar: um item da linha do tempo, um ajuste, o estilo, o formato ou o pedido")
        return self._comecar(["criar", f"--projeto={p.id}", *campos, "--previa", "--motor=sessao", "--json"])

    @protegida
    def ver_video(self, projeto: Projeto) -> list:
        """Olha um vídeo do Estúdio como ele está agora: doze quadros, cada item da linha do tempo com o motivo, os avisos e os
        problemas. Olhe antes de dizer que ficou bom."""
        from esteira.estudio import projeto as projetos, proposta

        p = self._do_estudio(projeto)
        try:
            linha, perdidas = proposta.atual(p)
        except (projetos.ErroProjeto, ValueError) as erro:
            raise ErroFerramenta(str(erro)) from None
        plano = proposta.ler_plano(p)
        itens = []
        for trilha, item in linha.itens():
            visto = {"id": item.id, "tipo": trilha.papel, "de": item.inicio, "ate": item.fim}
            visto |= {c: getattr(item, c) for c in ("texto", "estilo", "arquivo", "zoom", "cor", "volume_db", "motivo") if getattr(item, c, None)}
            itens.append(visto)
        ficha = {
            "projeto": p.id, "skill": p.skill, "preset": p.preset, "formato": p.formato, "segundos": round(linha.segundos, 1), "fps": linha.fps,
            "decidido_por": plano.get("origem", ""), "avisos": plano.get("avisos", []), "mudancas_que_nao_couberam": perdidas,
            "problemas": [str(x) for x in proposta.problemas(linha, p.pasta)], "itens": itens[:400],
        }
        return [dados(ficha), *self._folha(p, linha)]

    @staticmethod
    def _folha(p, linha) -> list[bytes]:
        import cv2
        import numpy as np

        from esteira.estudio import renderizar

        largura = 240 if linha.largura <= linha.altura else 400
        altura = round(largura * linha.altura / linha.largura) // 2 * 2
        quadros = []
        for n in range(QUADROS):
            numero = min(linha.duracao - 1, round((n + 0.5) * linha.duracao / QUADROS))
            imagem = np.ascontiguousarray(renderizar.desenhar(linha, p.pasta, numero, largura, altura, p.idioma or "pt"))
            cv2.putText(imagem, f"{numero / linha.fps:.1f}s", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(imagem, f"{numero / linha.fps:.1f}s", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            quadros.append(imagem)
        por_linha = 6 if largura <= 240 else 4
        folha = np.concatenate([np.concatenate(quadros[k:k + por_linha], 1) for k in range(0, QUADROS, por_linha)], 0)
        with tempfile.TemporaryDirectory(prefix="ver-video-") as pasta:
            arquivo = Path(pasta) / "folha.jpg"
            arquivo.write_bytes(cv2.imencode(".jpg", folha, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes())
            return imagens_para_conversa([arquivo])

    @protegida
    def exportar_video(self, projeto: Projeto) -> dict:
        """Monta o vídeo final, em qualidade cheia, e confere o arquivo pronto. Nada é publicado."""
        return self._comecar(["criar", f"--projeto={self._do_estudio(projeto).id}", "--motor=sessao", "--json"])

    @protegida
    def separar(self, arquivo: Annotated[str, Field(description="O caminho completo do vídeo ou do som.")]) -> dict:
        """Separa a voz da música de um som já misturado, em dois arquivos novos. O original não muda. Leva de um a poucos minutos."""
        from esteira import caminhos, separar
        from esteira.midia import ErroMidia
        from esteira.vozes import ErroVozes

        origem = Path(self._arquivo(arquivo))
        pasta = caminhos.PASTAS.estudio / "sons-separados"
        voz, fundo = (pasta / f"{origem.stem}-{nome}.wav" for nome in ("voz", "fundo"))
        if voz.exists() or fundo.exists():
            return dados({"voz": str(voz), "fundo": str(fundo), "aviso": "já existiam: nada foi refeito"})
        pasta.mkdir(parents=True, exist_ok=True)
        try:
            db = separar.separar(origem, voz, fundo)
        except (ErroVozes, ErroMidia) as erro:
            raise ErroFerramenta(str(erro)) from None
        return dados({"voz": str(voz), "fundo": str(fundo), "fundo_db": round(db, 1)})

    @protegida
    def parecidas(
        self,
        alvo: Annotated[str, Field(description="Palavras que descrevem a imagem, ou o caminho completo de uma foto ou vídeo.")],
        pasta: Annotated[str, Field(description="O caminho completo da pasta onde procurar, ou de um vídeo, para achar os momentos dele.")],
        quantas: Annotated[int, Field(description="Quantas devolver.", ge=1, le=50)] = 10,
    ) -> dict:
        """Procura numa pasta as fotos e os vídeos mais parecidos com uma imagem ou com uma descrição; num vídeo, os momentos em que
        aquilo aparece (de, ate). Nada sai deste computador."""
        from dataclasses import asdict

        from esteira import parecidas
        from esteira.midia import ErroMidia

        if not Path(pasta).is_absolute() or not Path(pasta).exists():
            raise ErroFerramenta(f"não achei a pasta ou o vídeo {pasta}: mande o caminho completo")
        if not parecidas.pronto():
            raise ErroFerramenta('falta o modelo de imagens (410 MB). Peça à pessoa que rode uma vez: clipline parecidas "rua" "<a pasta>"')
        try:
            return dados({"achadas": [asdict(a) for a in parecidas.procurar(alvo, Path(pasta), quantas)]})
        except ErroMidia as erro:
            raise ErroFerramenta(str(erro)) from None

    @protegida
    def sons(self, arquivo: Annotated[str, Field(description="O caminho completo do vídeo ou do som.")]) -> dict:
        """Onde há risada, aplauso, grito e música no arquivo, com a hora de cada um. Nada sai deste computador."""
        from dataclasses import asdict

        from esteira import eventos
        from esteira.midia import ErroMidia

        origem = Path(self._arquivo(arquivo))
        if not eventos.pronto():
            raise ErroFerramenta('falta o modelo que ouve os sons (27 MB). Peça à pessoa que rode uma vez: clipline sons "<o vídeo>"')
        try:
            return dados({"sons": [asdict(e) for e in eventos.ouvir(origem)]})
        except ErroMidia as erro:
            raise ErroFerramenta(str(erro)) from None


FERRAMENTAS_DO_ESTUDIO = (
    ("tipos_de_video", True, False),
    ("criar_video", False, False),
    ("mudar_video", False, True),
    ("ver_video", True, False),
    ("exportar_video", False, True),
    ("separar", False, False),  # o que já existe não é refeito
    ("parecidas", True, False),
    ("sons", True, False),
)
