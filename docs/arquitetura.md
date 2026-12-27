# Arquitetura

Onde está cada coisa no código, e por onde os dados passam. Para usar o Clipline, comece pelo
[README](../README.pt-BR.md); para mexer no código, leia antes [`desenvolvimento.md`](desenvolvimento.md).

## Em um minuto

O Clipline tem dois caminhos sobre a mesma base. Os **cortes** saem de um vídeo longo (`fazer.py`). O **Estúdio** faz um vídeo
novo com os arquivos da pessoa (`estudio/`). Os dois transcrevem, enquadram, buscam foto livre, conferem e perguntam ao agente
com o mesmo código.

```mermaid
flowchart LR
    L[Link ou vídeo longo] --> O[Ouvir]
    A[Arquivos da pessoa] --> M[Medir]
    O --> E{{Escolher<br/>agente}}
    E --> Q[Enquadrar<br/>limpar<br/>legendar]
    Q --> I[Imagens<br/>e música]
    I --> C[Montar e conferir]
    M --> P{{Proposta<br/>agente ou regras}}
    P --> T[Linha do tempo]
    T --> C
    C --> D([A pessoa vê e aprova])
```

| Pasta | O que tem |
|---|---|
| [`esteira/`](../esteira) | O programa em Python: os comandos, os cortes e a base comum |
| [`esteira/estudio/`](../esteira/estudio) | O Estúdio: linha do tempo, montagens, som, cor e entrega |
| [`esteira/painel/`](../esteira/painel) | A API do painel: uma rota por assunto (`rotas_*.py`), a fila e o código de acesso |
| [`esteira/publicar/`](../esteira/publicar) | YouTube, Instagram, TikTok, fila e tarefa agendada |
| [`esteira/imagens_ia/`](../esteira/imagens_ia) | Os provedores de imagem de IA, desligados por padrão |
| [`painel-web/`](../painel-web) | A tela do painel, em React |
| [`estudio/skills/`](../estudio/skills) | As dez Skills do Estúdio, declaradas em arquivo |
| [`skills/`](../skills) | As instruções que o Claude Code e o Codex seguem |

Os módulos de `esteira/` ficam numa pasta só. A divisão por etapa está nas tabelas abaixo.

## Os módulos de `esteira/`

### Comandos e base

O ponto de entrada, os caminhos, a configuração e o contrato dos arquivos.

| Módulo | O que faz |
|---|---|
| `cli.py` | Ponto de entrada (`python -m esteira <comando>`). Traduz argumentos, chama o fluxo e imprime o resultado por corte. Erros conhecidos viram `Erro: ...` com código 1. |
| `argumentos.py` | O leitor de opções de todos os comandos: só a palavra inteira vale. |
| `config.py` | Configuração do canal: `clipline.toml` na raiz do repositório (ao lado de pyproject.toml). |
| `caminhos.py` | Todos os caminhos do projeto e a trava `garantir_escrita`. |
| `modelos.py` | Tipos básicos: `Palavra`, `Corte`, `Edicao`, `Cue`. |
| `midia.py` | Chamadas ao ffmpeg/ffprobe: sondar vídeo, medir duração e pico de áudio. |
| `rede.py` | HTTP com User-Agent próprio e nova tentativa em 429 (respeita `Retry-After`). |
| `downloads.py` | Arquivo grande de endereço fixo: continua de onde parou, confere tamanho e SHA-256 e só então põe no lugar. |
| `pesos.py` | Onde estão os pesos do Whisper e o download deles, com progresso. |
| `contrato.py` | Contrato dos arquivos que o Claude Code (ou uma pessoa) escreve para a esteira. |
| `canal.py` | `clipline init`: cria o layout de um canal novo. |
| `diagnostico.py` | `esteira doctor` (o ambiente está pronto?) e `esteira status` (em que etapa está cada corte?). |
| `preparar.py` | O que falta no computador, a pergunta única e as instalações (`esteira preparar` sem pasta). |
| `espaco.py` | Comando `limpar`: quanto ocupam os arquivos que o Clipline refaz sozinho, e como liberar. |
| `exemplo.py` | Comando `exemplo`: um vídeo de verdade em cerca de um minuto, sem arquivo, sem agente e sem placa. |
| `fuso.py` | O fuso horário do canal ([canal] fuso no clipline.toml) e as contas com hora de relógio. |
| `aviso.py` | O aviso no celular pelo ntfy (https://ntfy.sh, Apache-2.0): uma frase curta quando os cortes ficam prontos. |

### Entrada

Trazer o vídeo e saber de onde ele veio.

| Módulo | O que faz |
|---|---|
| `episodio.py` | Cria a pasta do episódio e o `episodio.json`; recusa vídeo sem som e pasta que já pertence a outro vídeo. |
| `entrada.py` | Entrada por link: baixa um vídeo com o yt-dlp para a pasta de entrada do canal e grava de onde ele veio. |
| `fonte.py` | Qualquer arquivo de fala vira uma fonte que a esteira sabe cortar. |
| `audiograma.py` | Programa só em áudio ou imagem parada: a onda da voz e o título do corte na tela. |
| `moldura.py` | Onde está a imagem de verdade: sem as tarjas lisas em volta e, na chamada dividida ou gravação de tela, o quadrinho de cada pessoa. |
| `novidades.py` | O que um canal do YouTube publicou, lido da lista pública pelo yt-dlp: sem conta, sem chave e sem baixar vídeo. |
| `vigia.py` | `clipline vigiar`: olha os canais liberados, acha o episódio novo e roda o mesmo caminho do `fazer`, um por vez. |
| `vigia_comandos.py` | `clipline vigiar` (uma rodada agora, ou ligar e desligar a tarefa que roda sozinha de hora em hora) e `clipline aviso`. |

### Ouvir

O que foi dito, por quem e com que certeza.

| Módulo | O que faz |
|---|---|
| `som.py` | O som do vídeo para as máquinas ouvirem: 16 kHz, um canal só, sem estourar e sem um canal anular o outro. |
| `microfones.py` | Voz gravada num canal só: mede os dois lados e junta. Estéreo de verdade não muda. |
| `transcrever.py` | Whisper na GPU, com recuo em falta de memória. Lê nomes do glossário. |
| `pedacos.py` | Junta os pedaços que o Whisper entrega separados (`d` + `'eau`, `10` + `%`), também em transcrição antiga. |
| `voz_no_som.py` | Onde alguém fala, pelo detector de voz do faster-whisper (Silero, na CPU). Guarda em `transcricao/voz.npz`. |
| `tempos_da_voz.py` | Põe na voz o começo e o fim das palavras ao lado de uma pausa, e as pontas do corte. |
| `fala.py` | O idioma que se fala em cada episódio. |
| `idiomas.py` | Listas que dependem do idioma falado no canal. |
| `certeza.py` | O que a transcrição ouviu na dúvida: o Whisper diz quanto confia em cada palavra, e palavra errada vira legenda errada. |
| `ouvir_de_novo.py` | A segunda escuta, só do trecho suspeito: fala que sumiu, palavra partida e bloco sem pontuação. |
| `segunda_escuta.py` / `escutas.py` | Ouve de novo só o trecho de cada corte, de outros jeitos, e guarda em `trabalho/escuta.json` os pontos em que as escutas não combinam. |
| `julgar_escuta.py` / `pronuncia.py` | A pergunta sobre esses pontos e o que vale da resposta: o que alguma escuta ouviu ou o que soa parecido no idioma. |
| `correcoes.py` | A fala corrigida (`transcricao/correcoes.json`): entra em `ler_palavras` e aparece no relatório e no `edicoes.md`. |
| `nomes.py` | Nome próprio que a transcrição escreveu errado: sai certo na legenda, e nenhuma outra palavra muda. |
| `vozes.py` | O comando `vozes`: escolhe o caminho (pyannote ou local) e grava `vozes.json`. |
| `vozes_locais.py` | Diarização na CPU, sem conta: turnos, assinatura de voz e agrupamento. Baixa e confere os modelos. |
| `falantes.py` | Quem fala cada palavra: junta a transcrição (palavras.json) com a diarização (vozes.json). |
| `quem_e_quem.py` | De quem é cada voz, quando a boca não decide: uma pergunta por episódio ao agente. |
| `eventos.py` | Comando `sons` e `[transcricao] sons`: onde há risada, aplauso, grito e música, para contar a quem escolhe os cortes. |
| `palavrao.py` | Palavrão, só com `[legenda] palavrao`: asteriscos na legenda e, se o dono quiser, a voz calada naquele instante. |
| `procurar.py` | Comando `procurar`: onde uma frase foi dita, nos episódios e nos projetos do Estúdio. |

### Escolher

As perguntas ao agente e a conferência de cada resposta.

| Módulo | O que faz |
|---|---|
| `fazer.py` | `clipline fazer <link, arquivo ou pasta>`: do vídeo aos cortes prontos, sem perguntar nada no caminho. |
| `motor.py` | Quem faz o julgamento (escolher trechos, imagens e textos) no `clipline fazer`. |
| `julgamento.py` | As perguntas do `clipline fazer` e a conferência das respostas. |
| `agente.py` | O Claude fora da sessão interativa: propor cortes em lote e medir o que o dono mudou. |
| `assunto.py` / `escolha_dos_cortes.py` / `frases.py` | A escolha sobre um assunto (`--sobre`) e a comparação de frases com a fala. |
| `mais_cortes.py` | `fazer --mais`: cortes novos num episódio pronto, sem repetir trecho nem mudar os que existem. |
| `validar.py` | Confere os cortes de `aprovados.json`. |
| `citacoes.py` | Achar na transcrição o que um texto diz que foi dito. |
| `sentido.py` / `recomecos.py` | O que não pode sair (negação, ressalva, resposta sem pergunta) e o que é mesmo recomeço. |
| `estilo.py` | Aprender o estilo do canal pelos vídeos publicados: mede, em vez de descrever de cabeça. |
| `resultados.py` | Quanto cada corte publicado rendeu, e o que isso ensina para a próxima escolha. |

### Enquadrar

Quem aparece, em que tamanho e em que lugar da tela.

| Módulo | O que faz |
|---|---|
| `leitura.py` | O que se vê e se ouve em cada corte: cortes de câmera, rostos, bocas e silêncios. E, disso, quem fala em cada momento. |
| `rostos.py` | Detecta rostos e agrupa em pessoas. |
| `pessoas.py` | Liga voz a pessoa e gera `pessoas.jpg`. |
| `quem_fala.py` | Quem está falando em cada momento do corte, para o enquadramento mostrar essa pessoa e não quem ouve. |
| `enquadrar.py` | Lógica pura do zoom: divide a cena por quem fala e calcula `x`, `y`, `zoom`. |
| `planos.py` | Tipo `Plano`, detecção de cena, cálculo do recorte e folha `planos.jpg`. |
| `fluxo_planos.py` | Orquestra o comando `planos`. |
| `acompanhar.py` | Acompanhamento suave: dentro de um plano, o centro do recorte segue o rosto de quem fala. |
| `dividida.py` | Tela dividida: quando duas pessoas visíveis na mesma cena trocam a fala rápido, o trecho sai empilhado (uma pessoa em cima, a outra embaixo, cada uma recortada no rosto). |
| `tela.py` | O tamanho do vídeo pronto (9:16, 16:9, 1:1 ou 4:5) e as medidas de cada um: as metades, a área da legenda, o lugar do gancho. A `Tela` anda dentro da `Fonte` e do `Visual`, e o formato fica gravado no corte. |
| `quadro.py` | Quadro cheio: qual disposição cada plano usa em cada formato e onde fica o recorte (`[enquadramento] quadro = "cheio"`). |
| `quadro_filtros.py` | Os filtros do ffmpeg das disposições do quadro cheio (`quadro.py`). O `render.py` chama só `filtro_do_quadro`. |
| `nitidez.py` | Olha os quadros de uma cena para o quadro cheio: a definição do rosto, se é desenho ou tela, e onde há conteúdo. |
| `ritmo.py` | O ritmo com a câmera parada: aproxima no fim de uma frase, afasta na seguinte; no vídeo em pé, alterna o quadro inteiro e quem fala. |
| `na_tela.py` | Onde um rosto da imagem do episódio vai parar na tela do corte, para cada disposição de plano. |

### Limpar e legendar

O que sai da fala e como ela aparece escrita.

| Módulo | O que faz |
|---|---|
| `limpeza.py` | Decide o que remover (pausas, hesitações, repetições) e remapeia tempos. |
| `soltas.py` | A muleta e a palavra repetida que podem sair sozinhas, sem mudar a fala. |
| `tirar.py` / `tiradas.py` | Tira uma frase do meio do corte e traz de volta; a lista fica em `trabalho/tiradas.json`. |
| `emenda.py` | Acha no áudio o silêncio mais próximo para a emenda. |
| `legenda.py` | Monta as telas de legenda, aplica glossário e caixa, escreve SRT e ASS. |
| `quebra.py` | Divide a fala em telas e linhas, sem palavra sozinha nem fim de linha em artigo ou preposição. |
| `legenda_animada.py` / `letras.py` | As legendas `impacto`, `caixa`, `limpa`, `gigante`, `karaoke` e `placa`, com cada palavra no seu lugar, e as medidas das fontes. |
| `aparencia.py` | Os estilos de `[visual]`, qual chave manda e as contas de cor. |
| `enfase.py` | Mede no áudio a palavra dita com mais força. |
| `emojis.py` | Emoji na legenda, só com `[legenda] emoji` ou o ajuste da Skill: escolhe o desenho pela palavra e o põe acima do texto. |
| `gancho.py` | O cartão do gancho: lugar livre de rosto e de texto, entrada e saída. |
| `texto_na_imagem.py` | Acha o texto que já vem na imagem e diz se é legenda, tarja ou logotipo. `areas_em(areas, tempo)` responde o que está na tela num instante, em frações do quadro. |
| `lugar_da_legenda.py` | A altura de cada tela de legenda, longe do texto da imagem e do rosto, e a faixa desfocada sobre a legenda que já vinha. |
| `traduzir.py` | Comando `traduzir`: a legenda de um corte pronto em outro idioma, frase por frase, no `.srt` ou na tela. |

### Som e música

Volume, barulho, voz separada e trilha.

| Módulo | O que faz |
|---|---|
| `volume.py` | Volume por pessoa: mede cada voz do corte e sobe quem fala mais baixo. |
| `ruido.py` | Barulho de fundo: mede cada corte e, só quando atrapalha a fala, deixa rua e chiado 14 dB mais baixos. |
| `separar.py` | Comando `separar` e `[voz] tirar_musica`: a voz e a música de um som misturado, com o Spleeter, neste computador. |
| `musica.py` | Biblioteca de música: proposta, download, normalização, escolha por clima. |

### Imagens

Achar, provar, escolher e pôr na tela.

| Módulo | O que faz |
|---|---|
| `fluxo_imagens.py` | Orquestra `imagens buscar / resumo / sugerir` e escreve o `guia.md`. |
| `pedidos.py` | Formato e validação do `pedidos.json` (momentos de imagem). |
| `procura.py` | A procura das fotos de cada momento de um corte. |
| `acervos.py` | De onde vêm as fotos da busca conferida, e a prova de que cada uma mostra a pessoa. |
| `identidade.py` | Quem é a pessoa (ou o que é a coisa) citada na fala, pelo Wikidata. |
| `servicos.py` | Os pedidos aos serviços de fotos: um por vez em cada servidor, com prazo, espera quando ele está ocupado e resposta guardada em disco. |
| `wikimedia.py` | Busca na API do Commons, filtro de licença, link final e tamanho. |
| `videos_livres.py` | Vídeo de apoio de licença livre: Wikimedia Commons e, com a chave do dono, Pexels. |
| `triagem.py` | O que sobra das fotos antes de alguém olhar: sem logotipo, mapa e documento, sem repetida, as melhores na frente. |
| `parecidas.py` | Comando `parecidas`: busca por imagem ou por descrição numa pasta, com o SigLIP 2, neste computador. |
| `folhas.py` | Folha de contato das fotos candidatas. |
| `escolha.py` | A pergunta das fotos: monta as folhas com as candidatas de cada momento e confere a escolha do agente. |
| `imagens.py` | Preparo da foto em 1080x1920 e prefixo `MMSS`. |
| `imagens_no_video.py` | Qual imagem de cada momento entra no corte.mp4, e em que tempo de tela. |
| `foto_em_cima.py` | A imagem na parte de cima da tela e quem fala embaixo (`[imagens] disposicao = "dividida"`). |
| `cartao.py` | Cartão de notícia do canal e a sobreposição do encerramento. |
| `creditos.py` | O crédito das fotos que estão no vídeo, escrito nos três textos do post.md. |
| `classificador.py` | Classificador de pessoa real: uma segunda trava, por modelo, antes de gerar imagem de IA. |

### Montar e mudar

A receita, o vídeo e tudo o que muda um corte pronto.

| Módulo | O que faz |
|---|---|
| `receita.py` | O `montagem.json`: tudo o que o render precisa. |
| `cortar.py` | Comando `preparar`, mais utilidades de pasta de corte. |
| `montar.py` / `render.py` | Comando `montar`: monta o filtro do ffmpeg e codifica `corte.mp4`. |
| `ajustes.py` | Refazer um corte pronto: outro começo ou fim, outra música, outra imagem, outra aparência, outros textos. |
| `pedidos_visuais.py` / `mudar_visual.py` | Os pedidos de aparência do `refazer`: entender e gravar no corte. |
| `previa_visual.py` | A abertura do corte em cada aparência, num quadro parado, para o painel mostrar antes de montar. |
| `amostra.py` | Comando `estilos`: a folha e os vídeos de 4 segundos. |
| `autoria.py` | O que a esteira fez sozinha num corte, para saber se pode refazer. |
| `capa.py` | Os melhores quadros do corte para servir de capa: nítidos, parados, com um rosto grande no meio da tela. |

### Conferir e entregar

O corte medido, consertado, aprovado e publicado.

| Módulo | O que faz |
|---|---|
| `conferencia.py` | Conferência do corte pronto: o que dá para medir no corte.mp4 antes de a pessoa abrir. |
| `conferencia_visual.py` | Contraste, lugar, hora e falta de legenda, texto sobre texto e o cartão do gancho, medidos no corte pronto. |
| `conferir_quadro.py` | O enquadramento do corte pronto: rosto inteiro na tela, recorte que anda devagar e rosto nítido. |
| `consertos.py` | O laço de conferir e consertar: no máximo duas rodadas por corte, só com o que a esteira sabe fazer sem julgar. Compara as duas versões e fica com a melhor. |
| `versao_anterior.py` | A cópia inteira do corte antes de um conserto, para voltar atrás sem sobras, também depois de uma queda. |
| `olhar.py` | O último olhar: o agente vê o corte pronto, quadro a quadro com a fala, antes da pessoa. |
| `revisao_visual.py` | Revisão visual por IA: alguns quadros de cada corte.mp4 vistos por um modelo de visão antes do dono. |
| `revisao.py` | Gera o `revisao.md`. |
| `textos.py` | Confere os textos das redes contra a fala do corte: citação que ninguém disse, isca e idioma errado. |
| `aprovacao.py` | Aprovar o corte pelo painel: copia o corte.mp4 para video-final/. |
| `kit.py` | Comando `kit`: títulos, descrição, capítulos, frases e carrossel do episódio inteiro; confere tempos e citações. |
| `pacote.py` | Comando `pacote`: uma pasta por corte com vídeo, capa e textos, para postar à mão. |
| `publicar/` | Comando `publicar`: `post.py` (textos), `fila.py` (`postagens.json` e trava), `agendar.py` (resumo e confirmação), `rodar.py` (publica o que venceu), `lote.py` e `programar.py` (uma data para cada corte aprovado), `envio.py`, `youtube.py`, `instagram.py`, `tiktok.py`, `credenciais.py` (Gerenciador de Credenciais do Windows), `http.py` (os pedidos às redes), `tarefa.py` e `agendador.py` (a tarefa agendada de cada sistema). |

### Agente sem shell

O servidor MCP.

| Módulo | O que faz |
|---|---|
| `mcp_servidor.py` | Servidor MCP (`clipline mcp`, stdio): a esteira como ferramentas tipadas para o agente, no lugar do shell. |
| `mcp_base.py` | O que todas as ferramentas do servidor MCP usam: o aviso de dado de terceiros, o erro que vira frase e a trava. |
| `mcp_producao.py` | As ferramentas do servidor MCP que levam um vídeo até os cortes prontos: `fazer`, `andamento`, `ler_pergunta`, `responder`, `refazer` e `ver_corte`. |
| `mcp_estudio.py` | As ferramentas do Estúdio no servidor MCP: `tipos_de_video`, `criar_video`, `mudar_video`, `ver_video` e `exportar_video`. |

### Estúdio pelo terminal

O pacote está logo abaixo.

| Módulo | O que faz |
|---|---|
| `estudio_comandos.py` | `skills` e `criar`: o Clipline Estúdio pelo terminal. O pacote `estudio/` está em [`estudio.md`](estudio.md) |

## O pacote `esteira/estudio/`

O formato de uma Skill e as regras das montagens estão em [`estudio.md`](estudio.md).

### Projeto e medidas

| Módulo | O que faz |
|---|---|
| `projeto.py` | A pasta de um vídeo: o pedido, os arquivos, a proposta, as mudanças e o resultado. |
| `analise.py` | O que se mede de cada arquivo, uma vez só: fala, silêncio, cenas, rostos, batida, texto na imagem e qualidade de cada trecho. |
| `quadros.py` | Os quadros de cada arquivo no tempo da linha, já no tamanho e na cor certos. |
| `ritmo.py` | A batida e o andamento de uma música. |
| `sincronia.py` | Dois arquivos do mesmo momento: em que ponto de um está o som do outro. |

### Decidir

| Módulo | O que faz |
|---|---|
| `registro.py` | As Skills lidas de `skill.toml`, as do repositório e as da pessoa. |
| `meus.py` | Letras, estilos guardados e Skills da pessoa, na pasta do Estúdio, longe do `git pull`. |
| `proposta.py` | Mede uma vez, pergunta ao agente uma vez, confere a resposta e monta a linha. |
| `preferencias.py` | O que a pessoa costuma escolher, aprendido só do que ela exportou. Dá para ver, desligar e apagar. |

### Montagens (`montagens/`)

| Módulo | O que faz |
|---|---|
| `fala.py` | Fala com legenda. |
| `anuncio.py` | Anúncio de criador. |
| `vitrine.py` | Vitrine de produto, com `ficha.py` (o que a pessoa informou) e `foto_de_produto.py` (recorte e fundo). |
| `cinema.py` | Montagem de cinema. |
| `comparacao.py` | Antes e depois. |
| `cenas.py` | Sem rosto e história, com `locucao.py` (frases e tempos da narração). |
| `tipografia.py` | Tipografia animada. |
| `dividida.py` | Tela dividida e reação. |
| `fotos_livres.py` | Foto ou vídeo livre para a frase sem imagem, com crédito e autorização. |
| `desvio.py` | A legenda longe do texto que já está na imagem. |
| `conversa.py` | O que há em comum entre as montagens com gente falando: a pausa achada pela voz, a frase inteira, o volume de cada frase, as trocas de câmera, duas pessoas empilhadas na tela em pé e o título longe do rosto. |
| `extras.py` | O que vale para várias Skills: desvio, emoji e voz sem música. |
| `pecas.py` | As peças comuns: lugar dos textos, foco no rosto, legenda, música, efeitos e barra. |

### Editar

| Módulo | O que faz |
|---|---|
| `linha.py` | A linha do tempo (`linha.json`), com trilhas que calam, somem e trancam. |
| `operacoes.py` | Cada mudança da pessoa, guardada à parte: desfazer, refazer e valer de novo numa proposta nova. |
| `conferir_linha.py` | O que está errado na linha antes de gastar tempo montando. |

### Desenhar e soar

| Módulo | O que faz |
|---|---|
| `compor.py` | Um quadro: imagens, foco, movimento, transição, máscara e texto. |
| `movimento.py` | Curvas de tempo e movimento. |
| `letreiro.py` | O texto na tela, palavra por palavra. |
| `cor.py` | Os tratamentos de cor, iguais em foto e vídeo. |
| `som.py` | A mistura, com a música baixando sob a fala. |
| `sons.py` | Os efeitos de som, feitos por conta. |
| `voz.py` | A narração feita no computador: as vozes dos dois motores, uma frase por vez, com o tempo de cada uma, e o volume final. |
| `voz_natural.py`, `voz_natural_motor.py` | O motor de voz natural, opcional: instala o ambiente próprio, cria as vozes e chama o modelo como programa à parte. |
| `por_extenso.py` | O texto como se diz em voz alta, com `numeros.py` e `linguas.py`. |

### Entregar

| Módulo | O que faz |
|---|---|
| `renderizar.py` | A linha vira vídeo em pedaços de dois segundos; só refaz o que mudou. |
| `entrega.py` | A prévia, as versões e o vídeo final conferido, com o tempo de cada etapa. |
| `copia.py` | A cópia que cabe num limite de tamanho. |
| `intercambio.py` | A edição em OpenTimelineIO e a legenda em `.srt`. |

## Os arquivos que ligam as etapas

| Arquivo | Quem grava | Quem lê | Conteúdo |
|---|---|---|---|
| `episodio.json` | `transcrever` | todos | Caminho do vídeo, quadro, número, convidado, duração. |
| `transcricao/palavras.json` | `transcrever` | `validar`, `preparar`, `planos`, `revisao` | `[{texto, inicio, fim}]` |
| `transcricao/vozes.json` | `vozes` | `planos` | `{"trechos": [{inicio, fim, voz}]}` |
| `transcricao/pessoas.json` | `planos` (e correção manual) | `planos` | `ligacao` `{V1: P2}`, `assinaturas` SFace, `nomes` `{P2: "Ana"}` |
| `aprovados.json` | agente | quase todos | `{numero, titulo, inicio, fim, clima, instagram, data}` |
| `trabalho/rostos.json` | `planos` | `planos` (cache) | Limites de cena e detecções; vale só se `inicio/fim` do corte não mudaram. |
| `trabalho/enquadramento.json` | `planos` (ou à mão) | `preparar`, `montar` | `{"planos": [{inicio, fim, x, y, zoom}]}` |
| `trabalho/alertas-planos.json` | `planos` | `preparar` | Alertas de quem fala, tempo relativo ao corte. |
| `trabalho/montagem.json` | `preparar` / `musica` | `montar`, `imagens` | A **receita**: faixas mantidas, planos, legenda, música, encerramento. |
| `trabalho/legenda.srt` | `preparar` | agente (momentos), CapCut | Legenda editável. |
| `trabalho/edicoes.md` | `preparar` | humano | Lista de cada pausa, hesitação ou repetição removida. |
| `trabalho/registro.json` | `preparar` / `montar` | `revisao` | Resultado, alertas, versão do ffmpeg, data. |
| `trabalho/pedidos.json` | agente, depois `imagens` | `imagens` | Momentos, candidatas, escolhas, URLs, tamanhos. |
| `trabalho/sugeridas.json` | `imagens sugerir` | `imagens sugerir` | Arquivos que a própria esteira gravou (só esses podem ser apagados). |
| `trabalho/creditos.json` | `imagens sugerir` | `montar`, `imagens` | Autor, licença e página de cada foto; na tela dividida, também a foto baixada e a caixa do que precisa aparecer. |
| `trabalho/fotos/` | `imagens sugerir` | `montar` | Com `disposicao = "dividida"`, as fotos como foram baixadas: a parte de cima é cortada delas. |
| `musicas/catalogo.json` | `musicas baixar` | `preparar`, `musica` | Faixas aprovadas, clima, duração, crédito. |
| `musicas/uso.json` | `preparar`, `musica` | idem | Última faixa usada por corte, para não repetir. |

**Duas linhas do tempo.** Os tempos de `aprovados.json`, `vozes.json` e
`enquadramento.json` estão na linha do **episódio**. Os da legenda, dos
alertas finais e do `pedidos.json` estão na linha do **`corte.mp4`**, depois
da remoção das pausas. A conversão é feita por `limpeza.remapear()`, a partir
das *faixas mantidas* do corte.

## Regras que o código segue

- **Etapas por arquivo.** Cada etapa grava em disco e pode ser refeita sozinha.
- **Conta separada de leitura.** Enquadramento, limpeza, legenda e linha do tempo recebem dados e devolvem dados.
- **Resposta do agente é conferida.** Nada do que ele escreve chega ao vídeo sem passar por `julgamento.py`, `contrato.py` ou
  pela função `conferir` da montagem.
- **Gravação cercada.** Só `caminhos.garantir_escrita` decide onde se pode gravar.
- **O que publica, gasta ou apaga pede o dono.** As travas estão em [`seguranca-do-agente.md`](seguranca-do-agente.md).
