# `esteira/`: o programa

O pacote Python do Clipline. `python -m esteira <comando>` e `clipline <comando>` chamam `cli.py`.

Os módulos ficam numa pasta só. Este mapa diz por onde começar; o que cada um faz está em
[`docs/arquitetura.md`](../docs/arquitetura.md).

| Se você procura | Olhe em |
|---|---|
| **Comandos e base.** O ponto de entrada, os caminhos, a configuração e o contrato dos arquivos. | [`cli.py`](cli.py), [`argumentos.py`](argumentos.py), [`config.py`](config.py), [`caminhos.py`](caminhos.py), [`modelos.py`](modelos.py), [`midia.py`](midia.py), [`rede.py`](rede.py), [`downloads.py`](downloads.py), [`pesos.py`](pesos.py), [`contrato.py`](contrato.py), [`canal.py`](canal.py), [`diagnostico.py`](diagnostico.py), [`preparar.py`](preparar.py), [`espaco.py`](espaco.py), [`exemplo.py`](exemplo.py), [`fuso.py`](fuso.py), [`aviso.py`](aviso.py) |
| **Entrada.** Trazer o vídeo e saber de onde ele veio. | [`episodio.py`](episodio.py), [`entrada.py`](entrada.py), [`fonte.py`](fonte.py), [`audiograma.py`](audiograma.py), [`moldura.py`](moldura.py), [`novidades.py`](novidades.py), [`vigia.py`](vigia.py), [`vigia_comandos.py`](vigia_comandos.py) |
| **Ouvir.** O que foi dito, por quem e com que certeza. | [`som.py`](som.py), [`microfones.py`](microfones.py), [`transcrever.py`](transcrever.py), [`pedacos.py`](pedacos.py), [`voz_no_som.py`](voz_no_som.py), [`tempos_da_voz.py`](tempos_da_voz.py), [`fala.py`](fala.py), [`idiomas.py`](idiomas.py), [`certeza.py`](certeza.py), [`ouvir_de_novo.py`](ouvir_de_novo.py), [`segunda_escuta.py`](segunda_escuta.py), [`escutas.py`](escutas.py), [`julgar_escuta.py`](julgar_escuta.py), [`pronuncia.py`](pronuncia.py), [`correcoes.py`](correcoes.py), [`nomes.py`](nomes.py), [`vozes.py`](vozes.py), [`vozes_locais.py`](vozes_locais.py), [`falantes.py`](falantes.py), [`quem_e_quem.py`](quem_e_quem.py), [`eventos.py`](eventos.py), [`palavrao.py`](palavrao.py), [`procurar.py`](procurar.py) |
| **Escolher.** As perguntas ao agente e a conferência de cada resposta. | [`fazer.py`](fazer.py), [`motor.py`](motor.py), [`julgamento.py`](julgamento.py), [`agente.py`](agente.py), [`assunto.py`](assunto.py), [`escolha_dos_cortes.py`](escolha_dos_cortes.py), [`frases.py`](frases.py), [`mais_cortes.py`](mais_cortes.py), [`validar.py`](validar.py), [`citacoes.py`](citacoes.py), [`sentido.py`](sentido.py), [`recomecos.py`](recomecos.py), [`estilo.py`](estilo.py), [`resultados.py`](resultados.py) |
| **Enquadrar.** Quem aparece, em que tamanho e em que lugar da tela. | [`leitura.py`](leitura.py), [`rostos.py`](rostos.py), [`pessoas.py`](pessoas.py), [`quem_fala.py`](quem_fala.py), [`enquadrar.py`](enquadrar.py), [`planos.py`](planos.py), [`fluxo_planos.py`](fluxo_planos.py), [`acompanhar.py`](acompanhar.py), [`dividida.py`](dividida.py), [`quadro.py`](quadro.py), [`quadro_filtros.py`](quadro_filtros.py), [`nitidez.py`](nitidez.py), [`ritmo.py`](ritmo.py), [`na_tela.py`](na_tela.py) |
| **Limpar e legendar.** O que sai da fala e como ela aparece escrita. | [`limpeza.py`](limpeza.py), [`soltas.py`](soltas.py), [`tirar.py`](tirar.py), [`tiradas.py`](tiradas.py), [`emenda.py`](emenda.py), [`legenda.py`](legenda.py), [`quebra.py`](quebra.py), [`legenda_animada.py`](legenda_animada.py), [`letras.py`](letras.py), [`aparencia.py`](aparencia.py), [`enfase.py`](enfase.py), [`emojis.py`](emojis.py), [`gancho.py`](gancho.py), [`texto_na_imagem.py`](texto_na_imagem.py), [`lugar_da_legenda.py`](lugar_da_legenda.py), [`traduzir.py`](traduzir.py) |
| **Som e música.** Volume, barulho, voz separada e trilha. | [`volume.py`](volume.py), [`ruido.py`](ruido.py), [`separar.py`](separar.py), [`musica.py`](musica.py) |
| **Imagens.** Achar, provar, escolher e pôr na tela. | [`fluxo_imagens.py`](fluxo_imagens.py), [`pedidos.py`](pedidos.py), [`procura.py`](procura.py), [`acervos.py`](acervos.py), [`identidade.py`](identidade.py), [`servicos.py`](servicos.py), [`wikimedia.py`](wikimedia.py), [`videos_livres.py`](videos_livres.py), [`triagem.py`](triagem.py), [`parecidas.py`](parecidas.py), [`folhas.py`](folhas.py), [`escolha.py`](escolha.py), [`imagens.py`](imagens.py), [`imagens_no_video.py`](imagens_no_video.py), [`foto_em_cima.py`](foto_em_cima.py), [`cartao.py`](cartao.py), [`creditos.py`](creditos.py), [`classificador.py`](classificador.py) |
| **Montar e mudar.** A receita, o vídeo e tudo o que muda um corte pronto. | [`receita.py`](receita.py), [`cortar.py`](cortar.py), [`montar.py`](montar.py), [`render.py`](render.py), [`ajustes.py`](ajustes.py), [`pedidos_visuais.py`](pedidos_visuais.py), [`mudar_visual.py`](mudar_visual.py), [`previa_visual.py`](previa_visual.py), [`amostra.py`](amostra.py), [`autoria.py`](autoria.py), [`capa.py`](capa.py) |
| **Conferir e entregar.** O corte medido, consertado, aprovado e publicado. | [`conferencia.py`](conferencia.py), [`conferencia_visual.py`](conferencia_visual.py), [`conferir_quadro.py`](conferir_quadro.py), [`consertos.py`](consertos.py), [`versao_anterior.py`](versao_anterior.py), [`olhar.py`](olhar.py), [`revisao_visual.py`](revisao_visual.py), [`revisao.py`](revisao.py), [`textos.py`](textos.py), [`aprovacao.py`](aprovacao.py), [`kit.py`](kit.py), [`pacote.py`](pacote.py), [`publicar/`](publicar/) |
| **Agente sem shell.** O servidor MCP. | [`mcp_servidor.py`](mcp_servidor.py), [`mcp_base.py`](mcp_base.py), [`mcp_producao.py`](mcp_producao.py), [`mcp_estudio.py`](mcp_estudio.py) |
| **Estúdio pelo terminal.** O pacote está logo abaixo. | [`estudio_comandos.py`](estudio_comandos.py) |

| Pacote | O que tem |
|---|---|
| [`estudio/`](estudio) | O Clipline Estúdio: linha do tempo, montagens, som, cor e entrega |
| [`painel/`](painel) | A API do painel. A tela está em [`painel-web/`](../painel-web) |
| [`publicar/`](publicar) | YouTube, Instagram, TikTok, fila e tarefa agendada |
| [`imagens_ia/`](imagens_ia) | Provedores de imagem de IA, desligados por padrão |

Módulo novo entra também na tabela de `docs/arquitetura.md`: um teste confere.
