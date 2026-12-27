> **Documento histórico.** Descreve a esteira de 05/11/2026, antes do painel, das imagens no vídeo e da publicação.
> O estado atual está no [README](../README.md), em [`operacao.md`](operacao.md) e no [CHANGELOG](../CHANGELOG.md).

# Esteira de cortes: como funciona

Relatório de arquitetura. Data: 2026-11-05. Base: código em `Automacao/esteira/`
(28 módulos, cerca de 3.800 linhas), `docs/operacao.md`, specs em
`docs/superpowers/specs/`.

---

## 1. Visão geral

A esteira transforma um episódio horizontal gravado (por exemplo, *Entre
Assuntos #03*) em 8 a 10 cortes verticais (1080x1920, 30 fps) prontos para
TikTok, Shorts e Instagram. Cada corte sai com legenda queimada, pausas
removidas, música de fundo, zoom em quem fala e encerramento do canal. As
imagens ilustrativas **não** entram no vídeo: a esteira deixa uma pasta com
fotos sugeridas e um guia, e o dono do canal as insere no CapCut.

O sistema tem **duas metades** que trabalham juntas:

| Quem | Faz o quê |
|---|---|
| **Scripts Python** (`esteira`) | Trabalho mecânico e determinístico: transcrever, separar vozes, detectar rostos, calcular zoom, limpar pausas, montar legenda, escolher música, renderizar com ffmpeg, buscar e preparar fotos. |
| **Claude Code** (sessão interativa) | Trabalho de julgamento: escolher os trechos, escolher os momentos e as fotos, escrever os textos de post e o calendário, conferir as folhas de contato, corrigir nomes. |

Não há chave de API nem servidor. Tudo roda localmente no notebook do dono do
canal (Windows 11, RTX 4060 8 GB). O Claude Code chama a CLI pelo terminal e
lê/escreve os arquivos JSON e Markdown que ligam uma etapa à outra.

```mermaid
flowchart LR
    V[Episódio .mp4<br/>1 - Programas/] --> T[transcrever<br/>Whisper]
    V --> VZ[vozes<br/>pyannote]
    T --> E{{Claude escolhe<br/>os cortes}}
    E --> VAL[validar]
    VAL --> P[planos<br/>rostos + zoom]
    VZ --> P
    P --> PR[preparar<br/>pausas, legenda, música]
    PR --> M[montar<br/>ffmpeg]
    M --> C[corte.mp4]
    PR --> I{{Claude escolhe<br/>momentos e fotos}}
    I --> IMG[imagens buscar/resumo/sugerir<br/>Wikimedia]
    IMG --> S[imagens-sugeridas/<br/>guia.md]
    C --> R[revisao]
    S --> R
    R --> D[[Dono do canal<br/>no CapCut]]
    D --> F[video-final/]
```

Hexágonos = decisão do Claude. Retângulos = comandos da CLI.

---

## 2. Princípios de projeto

1. **Regras editoriais fora do código.** O estilo do canal fica em
   `Contexto/*.md` (canal, estilo dos cortes, legenda, imagens, redes,
   glossário). O código só lê o `glossario.md`; o resto orienta o Claude.
2. **Cada etapa grava em disco e pode ser refeita sozinha.** As etapas se
   comunicam por arquivos (`palavras.json`, `vozes.json`,
   `enquadramento.json`, `montagem.json`...). Nada fica só em memória.
3. **Não sobrescreve sem `--forcar`.** Se o resultado já existe, o comando
   para com erro. Isso protege edições manuais.
4. **Um corte com erro não derruba os outros.** Todos os comandos por corte
   devolvem `{número: "ok" | "ok com alertas: ..." | "erro: ..."}`.
5. **Escrita confinada.** `caminhos.garantir_escrita()` recusa qualquer
   gravação fora de `2 - Cortes/` e `Automacao/`. `1 - Programas/` é
   somente leitura.
6. **Humano no fim.** A aprovação é o vídeo salvo em `video-final/`, que a
   esteira nunca toca. Nada é publicado.
7. **Lógica pura separada de I/O.** Partes centrais (`enquadrar.py`,
   `limpeza.py`, `legenda.py`, `pessoas.ligar`) recebem dados e devolvem
   dados, sem modelo nem ffmpeg, para serem testadas sozinhas. Funções com
   efeito externo recebem dependências injetáveis (`detectar=`, `consultar=`,
   `baixar=`, `criar_modelo=`), trocadas por falsos nos testes.

---

## 3. Tecnologias

| Peça | Uso | Onde |
|---|---|---|
| Python 3.12 (`.venv` próprio) | Linguagem da esteira | `pyproject.toml` |
| **ffmpeg / ffprobe** próprios | Corte, filtros, render, medição de áudio, detecção de cena | `Automacao/bin/` |
| **faster-whisper** `large-v3` (CUDA) | Transcrição com tempo por palavra | `transcrever.py` |
| **sherpa-onnx** (CPU, sem conta) | Quem fala e quando (diarização) | `vozes_locais.py` (extra `vozes-locais`) |
| **pyannote** `speaker-diarization-3.1` (CUDA, com `HF_TOKEN`) | O mesmo, para quem já o usa | `vozes.py` (extra `vozes`) |
| **OpenCV YuNet** | Detecção de rostos | `rostos.py`, `modelos/*.onnx` |
| **OpenCV SFace** | Assinatura de rosto (mesma pessoa entre cenas) | `rostos.py` |
| **Pillow** | Folhas de contato, cartões de notícia, preparo de fotos, sobreposição do encerramento | `planos.py`, `pessoas.py`, `folhas.py`, `cartao.py`, `imagens.py` |
| **NVENC** (`h264_nvenc`), com recuo para `libx264` | Codificação do vídeo | `render.py` |
| **Wikimedia Commons API** | Busca de fotos com licença livre | `wikimedia.py` |
| **Incompetech** (Kevin MacLeod, CC BY 4.0) | Biblioteca de música | `musica.py` |
| pytest | 321 testes em 27 arquivos | `tests/` |

O token do Hugging Face (para o pyannote) vem só da variável `HF_TOKEN` e é
mascarado em qualquer mensagem de erro (`vozes._sem_token`).

---

## 4. Estrutura de pastas

```text
Meu Canal/
  1 - Programas/                 episódios gravados (somente leitura)
  2 - Cortes/                    saída da esteira
    <Quadro NN - Convidado>/
      episodio.json              vídeo de origem, duração, tamanho
      transcricao/
        texto.md                 transcrição legível com [hh:mm:ss]
        palavras.json            cada palavra com início e fim
        vozes.json               trechos de voz V1, V2, V3...
        pessoas.json             ligação voz→pessoa, assinaturas, nomes
        pessoas.jpg              folha: rosto, voz e tempo de fala
      aprovados.json             cortes escolhidos (Claude)
      candidatos.md              escolhidos e descartados, com motivo
      calendario.md              datas de publicação (Claude)
      revisao.md                 resumo para o dono do canal
      NN-titulo/
        corte.mp4                entrega
        post.md                  textos das redes (Claude)
        imagens-sugeridas/       guia.md + MMSS-nome-K.jpg + MMSS-nome.png
        video-final/             do dono do canal; a esteira nunca grava aqui
        trabalho/                arquivos intermediários (ver seção 6)
  3 - Identidade/                logo e vídeos de encerramento
  Contexto/                      regras do canal
  Automacao/                     código (repositório git, 109 commits)
    esteira/                     pacote Python
    tests/                       testes automáticos
    bin/                         ffmpeg.exe, ffprobe.exe
    modelos/                     YuNet e SFace (.onnx)
    musicas/                     faixas por clima + catalogo.json, uso.json
    assets/                      fonte Montserrat Bold
    docs/                        operação, specs e planos
```

Vídeos, músicas, modelos, `bin/` e `.venv/` ficam fora do git (`.gitignore`).

---

## 5. Mapa dos módulos

```mermaid
flowchart TB
    cli[cli.py<br/>argparse, um subcomando por etapa]
    subgraph Entrada
        episodio[episodio.py]
        transcrever[transcrever.py]
        vozes[vozes.py]
        validar[validar.py]
    end
    subgraph Enquadramento
        fluxo_planos[fluxo_planos.py]
        rostos[rostos.py]
        pessoas[pessoas.py]
        enquadrar[enquadrar.py]
        planos[planos.py]
    end
    subgraph Montagem
        cortar[cortar.py]
        limpeza[limpeza.py]
        legenda[legenda.py]
        receita[receita.py]
        musica[musica.py]
        montar[montar.py]
        render[render.py]
    end
    subgraph Imagens
        fluxo_imagens[fluxo_imagens.py]
        pedidos[pedidos.py]
        wikimedia[wikimedia.py]
        folhas[folhas.py]
        imagens[imagens.py]
        cartao[cartao.py]
    end
    subgraph Base
        caminhos[caminhos.py]
        midia[midia.py]
        modelos[modelos.py]
        rede[rede.py]
    end
    revisao[revisao.py]
    cli --> Entrada & Enquadramento & Montagem & Imagens & revisao
    fluxo_planos --> rostos & pessoas & enquadrar & planos
    cortar --> limpeza & legenda & receita & musica
    montar --> render & cartao
    fluxo_imagens --> pedidos & wikimedia & folhas & imagens & cartao
```

| Módulo | Responsabilidade |
|---|---|
| `cli.py` | Ponto de entrada (`python -m esteira <comando>`). Traduz argumentos, chama o fluxo e imprime o resultado por corte. Erros conhecidos viram `Erro: ...` com código 1. |
| `caminhos.py` | Todos os caminhos do projeto e a trava `garantir_escrita`. |
| `modelos.py` | Tipos básicos: `Palavra`, `Corte`, `Edicao`, `Cue`. |
| `midia.py` | Chamadas ao ffmpeg/ffprobe: sondar vídeo, medir duração e pico de áudio. |
| `rede.py` | HTTP com User-Agent próprio e nova tentativa em 429 (respeita `Retry-After`). |
| `downloads.py` | Arquivo grande de endereço fixo: continua de onde parou, confere tamanho e SHA-256 e só então põe no lugar. |
| `pesos.py` | Onde estão os pesos do Whisper e o download deles, com progresso. |
| `preparar.py` | O que falta no computador, a pergunta única e as instalações (`esteira preparar` sem pasta). |
| `episodio.py` | Cria a pasta do episódio e o `episodio.json`; recusa vídeo sem som e pasta que já pertence a outro vídeo. |
| `transcrever.py` | Whisper na GPU, com recuo em falta de memória. Lê nomes do glossário. |
| `pedacos.py` | Junta os pedaços que o Whisper entrega separados (`d` + `'eau`, `10` + `%`), também em transcrição antiga. |
| `voz_no_som.py` | Onde alguém fala, pelo detector de voz do faster-whisper (Silero, na CPU). Guarda em `transcricao/voz.npz`. |
| `ouvir_de_novo.py` | A segunda escuta, só do trecho suspeito: fala que sumiu, palavra partida e bloco sem pontuação. |
| `tempos_da_voz.py` | Põe na voz o começo e o fim das palavras ao lado de uma pausa, e as pontas do corte. |
| `vozes.py` | O comando `vozes`: escolhe o caminho (pyannote ou local) e grava `vozes.json`. |
| `traduzir.py` | Comando `traduzir`: a legenda de um corte pronto em outro idioma, frase por frase, no `.srt` ou na tela. |
| `palavrao.py` | Palavrão, só com `[legenda] palavrao`: asteriscos na legenda e, se o dono quiser, a voz calada naquele instante. |
| `procurar.py` | Comando `procurar`: onde uma frase foi dita, nos episódios e nos projetos do Estúdio. |
| `estudio/intercambio.py` | A linha do tempo em OpenTimelineIO e a legenda em `.srt`, para abrir em outro editor. |
| `pacote.py` | Comando `pacote`: uma pasta por corte com vídeo, capa e textos, para postar à mão. |
| `emojis.py` | Emoji na legenda, só com `[legenda] emoji` ou o ajuste da Skill: escolhe o desenho pela palavra e o põe acima do texto. |
| `separar.py` | Comando `separar` e `[voz] tirar_musica`: a voz e a música de um som misturado, com o Spleeter, neste computador. |
| `parecidas.py` | Comando `parecidas`: busca por imagem ou por descrição numa pasta, com o SigLIP 2, neste computador. |
| `videos_livres.py` | Vídeo de apoio de licença livre: Wikimedia Commons e, com a chave do dono, Pexels. |
| `estudio/montagens/extras.py` | O que vale para várias Skills depois da montagem: emoji acima da legenda e a voz sem a música da gravação. |
| `kit.py` | Comando `kit`: títulos, descrição, capítulos, frases e carrossel do episódio inteiro; confere tempos e citações. |
| `volume.py` | Volume por pessoa: mede cada voz do corte e sobe quem fala mais baixo. |
| `ruido.py` | Barulho de fundo: mede cada corte e, só quando atrapalha a fala, deixa rua e chiado 14 dB mais baixos. |
| `microfones.py` | Voz gravada num canal só: mede os dois lados e junta. Estéreo de verdade não muda. |
| `vozes_locais.py` | Diarização na CPU, sem conta: turnos, assinatura de voz e agrupamento. Baixa e confere os modelos. |
| `estudio/montagens/fotos_livres.py` | Foto ou vídeo livre de coisa ou lugar para a frase sem imagem, com o crédito; só com autorização. |
| `estudio/montagens/cinema.py`, `comparacao.py` | As Skills cinematográfico (planos com papel, corte na batida) e antes e depois (alinhamento e revelação). |
| `estudio/montagens/cenas.py`, `locucao.py` | As Skills sem rosto e história: a narração em frases com tempo, e uma cena para cada uma. |
| `estudio/voz.py` | A narração do Estúdio, por computador e na CPU: vozes genéricas, download do modelo, uma frase por vez no WAV, com o tempo de cada uma. |
| `estudio/por_extenso.py` | O texto como é dito em voz alta (número, moeda, data, hora, sigla), em português, inglês, espanhol e francês. |
| `estudio/linguas.py`, `estudio/numeros.py` | As palavras de cada língua (moedas, unidades, letras, siglas) e o número por extenso, usados por `por_extenso.py`. |
| `validar.py` | Confere os cortes de `aprovados.json`. |
| `rostos.py` | Detecta rostos e agrupa em pessoas. |
| `pessoas.py` | Liga voz a pessoa e gera `pessoas.jpg`. |
| `enquadrar.py` | Lógica pura do zoom: divide a cena por quem fala e calcula `x`, `y`, `zoom`. |
| `planos.py` | Tipo `Plano`, detecção de cena, cálculo do recorte e folha `planos.jpg`. |
| `fluxo_planos.py` | Orquestra o comando `planos`. |
| `limpeza.py` | Decide o que remover (pausas, hesitações, repetições) e remapeia tempos. |
| `tirar.py` / `tiradas.py` | Tira uma frase do meio do corte e traz de volta; a lista fica em `trabalho/tiradas.json`. |
| `sentido.py` / `recomecos.py` | O que não pode sair (negação, ressalva, resposta sem pergunta) e o que é mesmo recomeço. |
| `soltas.py` | A muleta e a palavra repetida que podem sair sozinhas, sem mudar a fala. |
| `segunda_escuta.py` / `escutas.py` | Ouve de novo só o trecho de cada corte, de outros jeitos, e guarda em `trabalho/escuta.json` os pontos em que as escutas não combinam. |
| `julgar_escuta.py` / `pronuncia.py` | A pergunta sobre esses pontos e o que vale da resposta: o que alguma escuta ouviu ou o que soa parecido no idioma. |
| `correcoes.py` | A fala corrigida (`transcricao/correcoes.json`): entra em `ler_palavras` e aparece no relatório e no `edicoes.md`. |
| `emenda.py` | Acha no áudio o silêncio mais próximo para a emenda. |
| `mais_cortes.py` | `fazer --mais`: cortes novos num episódio pronto, sem repetir trecho nem mudar os que existem. |
| `assunto.py` / `escolha_dos_cortes.py` / `frases.py` | A escolha sobre um assunto (`--sobre`) e a comparação de frases com a fala. |
| `legenda.py` | Monta as telas de legenda, aplica glossário e caixa, escreve SRT e ASS. |
| `quebra.py` | Divide a fala em telas e linhas, sem palavra sozinha nem fim de linha em artigo ou preposição. |
| `aparencia.py` | Os estilos de `[visual]`, qual chave manda e as contas de cor. |
| `legenda_animada.py` / `letras.py` | As legendas `impacto`, `caixa`, `limpa`, `gigante`, `karaoke` e `placa`, com cada palavra no seu lugar, e as medidas das fontes. |
| `texto_na_imagem.py` | Acha o texto que já vem na imagem e diz se é legenda, tarja ou logotipo. `areas_em(areas, tempo)` responde o que está na tela num instante, em frações do quadro. |
| `lugar_da_legenda.py` | A altura de cada tela de legenda, longe do texto da imagem e do rosto, e a faixa desfocada sobre a legenda que já vinha. |
| `enfase.py` | Mede no áudio a palavra dita com mais força. |
| `gancho.py` | O cartão do gancho: lugar livre de rosto e de texto, entrada e saída. |
| `pedidos_visuais.py` / `mudar_visual.py` | Os pedidos de aparência do `refazer`: entender e gravar no corte. |
| `amostra.py` | Comando `estilos`: a folha e os vídeos de 4 segundos. |
| `previa_visual.py` | A abertura do corte em cada aparência, num quadro parado, para o painel mostrar antes de montar. |
| `conferencia_visual.py` | Contraste, lugar, hora e falta de legenda, texto sobre texto e o cartão do gancho, medidos no corte pronto. |
| `receita.py` | O `montagem.json`: tudo o que o render precisa. |
| `musica.py` | Biblioteca de música: proposta, download, normalização, escolha por clima. |
| `cortar.py` | Comando `preparar`, mais utilidades de pasta de corte. |
| `montar.py` / `render.py` | Comando `montar`: monta o filtro do ffmpeg e codifica `corte.mp4`. |
| `pedidos.py` | Formato e validação do `pedidos.json` (momentos de imagem). |
| `publicar/` | Comando `publicar`: `post.py` (textos), `fila.py` (`postagens.json` e trava), `agendar.py` (resumo e confirmação), `rodar.py` (publica o que venceu), `envio.py`, `youtube.py`, `instagram.py`, `tiktok.py`, `credenciais.py` (Gerenciador de Credenciais do Windows), `tarefa.py` (Agendador). |
| `audiograma.py` | Programa só em áudio ou imagem parada: a onda da voz e o título do corte na tela. |
| `moldura.py` | Onde está a imagem de verdade: sem as tarjas lisas em volta e, na chamada dividida ou gravação de tela, o quadrinho de cada pessoa. |
| `quem_e_quem.py` | De quem é cada voz, quando a boca não decide: uma pergunta por episódio ao agente. |
| `ritmo.py` | O ritmo com a câmera parada: aproxima no fim de uma frase, afasta na seguinte; no vídeo em pé, alterna o quadro inteiro e quem fala. |
| `wikimedia.py` | Busca na API do Commons, filtro de licença, link final e tamanho. |
| `folhas.py` | Folha de contato das fotos candidatas. |
| `imagens.py` | Preparo da foto em 1080x1920 e prefixo `MMSS`. |
| `cartao.py` | Cartão de notícia do canal e a sobreposição do encerramento. |
| `fluxo_imagens.py` | Orquestra `imagens buscar / resumo / sugerir` e escreve o `guia.md`. |
| `revisao.py` | Gera o `revisao.md`. |
| `acervos.py` | De onde vêm as fotos da busca conferida, e a prova de que cada uma mostra a pessoa. |
| `acompanhar.py` | Acompanhamento suave: dentro de um plano, o centro do recorte segue o rosto de quem fala. |
| `agente.py` | O Claude fora da sessão interativa: propor cortes em lote e medir o que o dono mudou. |
| `ajustes.py` | Refazer um corte pronto: outro começo ou fim, outra música, outra imagem, outra aparência, outros textos. |
| `aprovacao.py` | Aprovar o corte pelo painel: copia o corte.mp4 para video-final/. |
| `argumentos.py` | O leitor de opções de todos os comandos: só a palavra inteira vale. |
| `autoria.py` | O que a esteira fez sozinha num corte, para saber se pode refazer. |
| `aviso.py` | O aviso no celular pelo ntfy (https://ntfy.sh, Apache-2.0): uma frase curta quando os cortes ficam prontos. |
| `canal.py` | `clipline init`: cria o layout de um canal novo. |
| `capa.py` | Os melhores quadros do corte para servir de capa: nítidos, parados, com um rosto grande no meio da tela. |
| `certeza.py` | O que a transcrição ouviu na dúvida: o Whisper diz quanto confia em cada palavra, e palavra errada vira legenda errada. |
| `citacoes.py` | Achar na transcrição o que um texto diz que foi dito. |
| `classificador.py` | Classificador de pessoa real: uma segunda trava, por modelo, antes de gerar imagem de IA. |
| `conferencia.py` | Conferência do corte pronto: o que dá para medir no corte.mp4 antes de a pessoa abrir. |
| `conferir_quadro.py` | O enquadramento do corte pronto: rosto inteiro na tela, recorte que anda devagar e rosto nítido. |
| `config.py` | Configuração do canal: `clipline.toml` na raiz do repositório (ao lado de pyproject.toml). |
| `consertos.py` | O laço de conferir e consertar: no máximo duas rodadas por corte, só com o que a esteira sabe fazer sem julgar. Compara as duas versões e fica com a melhor. |
| `versao_anterior.py` | A cópia inteira do corte antes de um conserto, para voltar atrás sem sobras, também depois de uma queda. |
| `contrato.py` | Contrato dos arquivos que o Claude Code (ou uma pessoa) escreve para a esteira. |
| `creditos.py` | O crédito das fotos que estão no vídeo, escrito nos três textos do post.md. |
| `diagnostico.py` | `esteira doctor` (o ambiente está pronto?) e `esteira status` (em que etapa está cada corte?). |
| `dividida.py` | Tela dividida: quando duas pessoas visíveis na mesma cena trocam a fala rápido, o trecho sai empilhado (uma pessoa em cima, a outra embaixo, cada uma recortada no rosto). |
| `entrada.py` | Entrada por link: baixa um vídeo com o yt-dlp para a pasta de entrada do canal e grava de onde ele veio. |
| `escolha.py` | A pergunta das fotos: monta as folhas com as candidatas de cada momento e confere a escolha do agente. |
| `estilo.py` | Aprender o estilo do canal pelos vídeos publicados: mede, em vez de descrever de cabeça. |
| `fala.py` | O idioma que se fala em cada episódio. |
| `falantes.py` | Quem fala cada palavra: junta a transcrição (palavras.json) com a diarização (vozes.json). |
| `fazer.py` | `clipline fazer <link, arquivo ou pasta>`: do vídeo aos cortes prontos, sem perguntar nada no caminho. |
| `fonte.py` | Qualquer arquivo de fala vira uma fonte que a esteira sabe cortar. |
| `foto_em_cima.py` | A imagem na parte de cima da tela e quem fala embaixo (`[imagens] disposicao = "dividida"`). |
| `fuso.py` | O fuso horário do canal ([canal] fuso no clipline.toml) e as contas com hora de relógio. |
| `identidade.py` | Quem é a pessoa (ou o que é a coisa) citada na fala, pelo Wikidata. |
| `idiomas.py` | Listas que dependem do idioma falado no canal. |
| `imagens_no_video.py` | Qual imagem de cada momento entra no corte.mp4, e em que tempo de tela. |
| `julgamento.py` | As perguntas do `clipline fazer` e a conferência das respostas. |
| `leitura.py` | O que se vê e se ouve em cada corte: cortes de câmera, rostos, bocas e silêncios. E, disso, quem fala em cada momento. |
| `mcp_base.py` | O que todas as ferramentas do servidor MCP usam: o aviso de dado de terceiros, o erro que vira frase e a trava. |
| `mcp_estudio.py` | As ferramentas do Estúdio no servidor MCP: `tipos_de_video`, `criar_video`, `mudar_video`, `ver_video` e `exportar_video`. |
| `mcp_producao.py` | As ferramentas do servidor MCP que levam um vídeo até os cortes prontos: `fazer`, `andamento`, `ler_pergunta`, `responder`, `refazer` e `ver_corte`. |
| `mcp_servidor.py` | Servidor MCP (`clipline mcp`, stdio): a esteira como ferramentas tipadas para o agente, no lugar do shell. |
| `motor.py` | Quem faz o julgamento (escolher trechos, imagens e textos) no `clipline fazer`. |
| `na_tela.py` | Onde um rosto da imagem do episódio vai parar na tela 1080x1920, para cada disposição de plano. |
| `nitidez.py` | Olha os quadros de uma cena para o quadro cheio: a definição do rosto, se é desenho ou tela, e onde há conteúdo. |
| `nomes.py` | Nome próprio que a transcrição escreveu errado: sai certo na legenda, e nenhuma outra palavra muda. |
| `novidades.py` | O que um canal do YouTube publicou, lido da lista pública pelo yt-dlp: sem conta, sem chave e sem baixar vídeo. |
| `olhar.py` | O último olhar: o agente vê o corte pronto, quadro a quadro com a fala, antes da pessoa. |
| `procura.py` | A procura das fotos de cada momento de um corte. |
| `quadro.py` | Quadro cheio: qual disposição cada plano usa na tela 9:16 e onde fica o recorte (`[enquadramento] quadro = "cheio"`). |
| `quadro_filtros.py` | Os filtros do ffmpeg das disposições do quadro cheio (`quadro.py`). O `render.py` chama só `filtro_do_quadro`. |
| `quem_fala.py` | Quem está falando em cada momento do corte, para o enquadramento mostrar essa pessoa e não quem ouve. |
| `resultados.py` | Quanto cada corte publicado rendeu, e o que isso ensina para a próxima escolha. |
| `revisao_visual.py` | Revisão visual por IA: alguns quadros de cada corte.mp4 vistos por um modelo de visão antes do dono. |
| `som.py` | O som do vídeo para as máquinas ouvirem: 16 kHz, um canal só, sem estourar e sem um canal anular o outro. |
| `triagem.py` | O que sobra das fotos antes de alguém olhar: sem logotipo, mapa e documento, sem repetida, as melhores na frente. |
| `vigia.py` | `clipline vigiar`: olha os canais liberados, acha o episódio novo e roda o mesmo caminho do `fazer`, um por vez. |
| `vigia_comandos.py` | `clipline vigiar` (uma rodada agora, ou ligar e desligar a tarefa que roda sozinha de hora em hora) e `clipline aviso`. |
| `estudio_comandos.py` | `skills` e `criar`: o Clipline Estúdio pelo terminal. O pacote `estudio/` está em [`estudio.md`](estudio.md) |

---

## 6. Os arquivos que ligam as etapas

| Arquivo | Quem grava | Quem lê | Conteúdo |
|---|---|---|---|
| `episodio.json` | `transcrever` | todos | Caminho do vídeo, quadro, número, convidado, duração. |
| `transcricao/palavras.json` | `transcrever` | `validar`, `preparar`, `planos`, `revisao` | `[{texto, inicio, fim}]` |
| `transcricao/vozes.json` | `vozes` | `planos` | `{"trechos": [{inicio, fim, voz}]}` |
| `transcricao/pessoas.json` | `planos` (e correção manual) | `planos` | `ligacao` `{V1: P2}`, `assinaturas` SFace, `nomes` `{P2: "Ana"}` |
| `aprovados.json` | Claude | quase todos | `{numero, titulo, inicio, fim, clima, instagram, data}` |
| `trabalho/rostos.json` | `planos` | `planos` (cache) | Limites de cena e detecções; vale só se `inicio/fim` do corte não mudaram. |
| `trabalho/enquadramento.json` | `planos` (ou à mão) | `preparar`, `montar` | `{"planos": [{inicio, fim, x, y, zoom}]}` |
| `trabalho/alertas-planos.json` | `planos` | `preparar` | Alertas de quem fala, tempo relativo ao corte. |
| `trabalho/montagem.json` | `preparar` / `musica` | `montar`, `imagens` | A **receita**: faixas mantidas, planos, legenda, música, encerramento. |
| `trabalho/legenda.srt` | `preparar` | Claude (momentos), CapCut | Legenda editável. |
| `trabalho/edicoes.md` | `preparar` | humano | Lista de cada pausa, hesitação ou repetição removida. |
| `trabalho/registro.json` | `preparar` / `montar` | `revisao` | Resultado, alertas, versão do ffmpeg, data. |
| `trabalho/pedidos.json` | Claude, depois `imagens` | `imagens` | Momentos, candidatas, escolhas, URLs, tamanhos. |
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

---

## 7. O fluxo, etapa por etapa

### 7.1 `transcrever`

```
python -m esteira transcrever "<video>" --quadro "Meu Podcast" --numero 3 --convidado "Ana Souza"
```

1. `episodio.criar_episodio` sonda o vídeo com ffprobe, exige som, prepara uma cópia de trabalho quando o formato pede
   (`fonte.py`), cria `2 - Cortes/Meu Podcast 03 - Ana Souza/` e grava
   `episodio.json`. Se a pasta já existe para outro vídeo, para.
2. `transcrever.transcrever` roda faster-whisper no idioma do canal, em lotes, com tempo por palavra e filtro de voz
   (VAD). Cada pedaço é ouvido sozinho: em sequência, o texto do pedaço anterior fazia o modelo inventar frases na
   emenda. `sem_inventadas` ainda tira as palavras que ninguém conseguiria falar no tempo que elas têm, e
   `sem_etiquetas`, o nome de quem fala que o modelo às vezes escreve na frente da frase ("MARTIN SPLITT-").
3. **Segunda escuta do que saiu suspeito (`ouvir_de_novo.py`).** `voz_no_som.medir` marca onde há voz no episódio inteiro.
   Pausa com voz e sem palavra, e emenda de dois pedaços sem silêncio no meio, são ouvidas de novo com 4 segundos de fala
   conhecida de cada lado. O que aparece só entra se essa fala voltou igual e se outra escuta, em uma de duas janelas
   diferentes, ouviu as mesmas palavras com no máximo 15% delas na dúvida. Bloco com menos de um ponto a cada 40
   palavras é ouvido com um exemplo pontuado, e dele só se copiam os pontos e as maiúsculas das palavras iguais: com o
   exemplo, o modelo pula fala. Na CPU só se ouve de novo a pausa com mais de 1,5 segundo de voz.
4. **Tempos conferidos na voz (`tempos_da_voz.acertar`).** Ao lado de uma pausa, o modelo dá a palavra por acabada até
   meio segundo antes da hora, põe a primeira da frase no silêncio ou estica uma palavra por cima da pausa inteira. O
   começo e o fim dessas palavras vão para a voz. O `preparar` faz a mesma conta nas transcrições antigas.
5. **Nomes do glossário:** na GPU, uma segunda escuta recebe a lista de nomes e só pode trocar a grafia de uma palavra
   parecida, no mesmo instante. Ela nunca apaga nem acrescenta fala (`aplicar_nomes`): com a lista, o modelo escreve
   melhor os nomes, mas pula frases inteiras.
6. **Recuo em falta de memória:** ouve menos pedaços por vez e depois tenta `large-v3 float16` → `large-v3
   int8_float16` → `medium int8_float16`. Outro erro qualquer é repassado.
7. Grava `texto.md`, `voz.npz` e `palavras.json` de forma atômica (arquivo `.tmp` e
   depois `replace`), para não deixar transcrição parcial.

As bibliotecas CUDA (cuBLAS, cuDNN) vêm de pacotes pip da NVIDIA (extra `gpu`) e são registradas
em tempo de execução (`_registrar_dlls_nvidia`).

### 7.2 `vozes`

```
python -m esteira vozes "<video>" "<pasta do episódio>"
```

Extrai o áudio em WAV mono 16 kHz, separa as vozes e renomeia os rótulos para
`V1, V2, V3` na ordem em que aparecem. Grava `vozes.json`, igual nos dois caminhos:

- **Local** (extra `vozes-locais`): na CPU, sem conta nem token. É o padrão quando falta o `HF_TOKEN` ou o
  pyannote. Conta as pessoas sozinho; `--pessoas N` é o máximo. Baixa 35 MB de modelos no primeiro uso, com
  o SHA-256 conferido.
- **pyannote** (extra `vozes` e `HF_TOKEN`): continua sendo o usado por quem já tem os dois. Separa sempre no
  número de `--pessoas` (3 quando ninguém diz).

Sem nenhum dos dois, ou com falha do modelo, para com mensagem clara (o token nunca aparece).

Medido com o pyannote na GPU: 127 s para 45 min de episódio, 3 vozes, 492 trechos.
O caminho local foi medido em dois programas, sem dizer quantas pessoas eram:

| | Podcast da NASA, 58 min, inglês | NBR Entrevista, 24 min, português |
|---|---|---|
| Papel | os limites de junção foram **ajustados nele** | só conferência: nada foi ajustado para ele |
| Referência | transcrição oficial com nomes | nomes postos à mão, pelo texto e pela imagem |
| Tempo de fala na pessoa certa | 98% | 97,5% |
| Vozes achadas | 4 de 4 | 7 de 8 |
| Turnos de 3 s ou mais certos | 144 de 144 | 56 de 58 |
| Tempo na CPU (4 núcleos) | 2 min 30 s | 2 min 6 s |

Dois programas são pouco: num estúdio diferente o número pode ser outro. O que já se viu errar:

- **Quem fala muito pouco pode ser juntado a outra pessoa.** No programa em português, dois homens com 9 s e 6 s de
  fala viraram uma voz só. Num corte com os dois, a fala de um conta como do outro. Com gente assim no corte, confira o
  enquadramento.
- **Interjeição de menos de 0,5 s** ("yeah") quase sempre fica com quem falava em volta (7 de 40 certas na NASA). Não
  troca o enquadramento, mas aparece no nome errado em `texto-falantes.md`.

### 7.3 Escolha dos cortes (Claude)

O Claude lê `texto.md` e as regras de `Contexto/` e grava `aprovados.json`
(até 8 a 10 cortes, `clima` entre `leve`, `tenso`, `inspirador`, `reflexivo`,
`instagram: true` nos 4 mais fortes) e `candidatos.md` (inclusive os
descartados e o motivo).

### 7.4 `validar`

`validar.validar_trecho` confere, para cada corte:

- tempos dentro da duração do vídeo;
- duração entre 60 e 120 s;
- clima válido;
- início e fim batem com uma palavra real (tolerância de 0,25 s);
- **não começa nem termina no meio da frase**: a palavra anterior ao início
  (ou a última do corte) precisa terminar em `.`, `?` ou `!`, ou haver uma
  pausa de mais de 0,7 s.

O `preparar` repete essa validação e recusa corte inválido.

### 7.5 `planos`: quem fala e onde dar zoom

É a parte mais elaborada. Orquestrada por `fluxo_planos.planejar_episodio`.

```mermaid
flowchart TB
    A[Para cada corte de aprovados.json] --> B[limites_de_cena<br/>ffmpeg scene > 0,1]
    A --> C[rostos.detectar<br/>1 quadro a cada 0,5 s, 640 px<br/>YuNet + SFace]
    B & C --> D[(trabalho/rostos.json<br/>cache)]
    D --> E[rostos.agrupar<br/>assinaturas parecidas = mesma pessoa P1, P2...]
    E --> F[cenas_com_rostos<br/>rosto médio por pessoa e cena]
    F --> G[pessoas.ligar<br/>voz ↔ pessoa nos planos com 1 rosto]
    VZ[(vozes.json)] --> G
    G --> H[(pessoas.json + pessoas.jpg)]
    F & H --> I[enquadrar.enquadrar_cena<br/>divide por quem fala, calcula zoom]
    I --> J[(enquadramento.json<br/>alertas-planos.json<br/>planos.jpg)]
```

**Cenas.** O filtro `select='gt(scene,0.1)'` do ffmpeg acha as trocas de
câmera; cenas com menos de 0,25 s são ignoradas.

**Rostos (`rostos.py`).** O ffmpeg extrai um quadro a cada 0,5 s, em 640 px de
largura. YuNet detecta rostos (score ≥ 0,8, altura ≥ 6% do quadro). Cada
rosto recebe uma assinatura SFace (vetor). Os modelos são carregados por
buffer, porque o OpenCV no Windows não abre caminho com acento ("Tudo é
Política").

**Agrupamento.** Cada detecção vai para a pessoa conhecida de maior cosseno,
se ≥ 0,363 (limiar do SFace); senão cria `Pn` nova. A assinatura da pessoa é a
média normalizada. Assinaturas de um `pessoas.json` anterior entram como
ponto de partida, então os códigos `P1, P2...` se mantêm entre rodadas.

**Rosto por cena.** Uma pessoa só conta numa cena se aparece em pelo menos
metade das amostras. O rosto da cena é a média das caixas.

**Ligação voz→pessoa (`pessoas.ligar`).** Só usa cenas com **exatamente um
rosto** (close): quem fala ali é quem se vê. Soma o tempo de cada par
(voz, pessoa), atende os pares do maior para o menor e nunca liga duas vozes à
mesma pessoa. Um par só vale com ≥ 2 s e ≥ 10% da fala total da voz, para um
"vazamento" curto não ligar errado. Gera `pessoas.jpg` com o melhor recorte de
cada pessoa e a legenda `P2 = V3 · Ana · 312 s de fala`.

`pessoas.json` existente manda: a ligação e os nomes ficam como estão
(inclusive correções manuais). `--forcar` só acrescenta vozes ainda sem
pessoa; `--religar` recalcula a ligação do zero, mantendo os nomes.

**Convidado.** É a pessoa ligada à voz que mais fala no episódio
(`convidado_do_episodio`).

**Enquadramento (`enquadrar.py`, lógica pura).** Para cada cena:

1. Pega os turnos de voz da cena; turnos com menos de 2 s ("uhum", "é") são
   ignorados.
2. Divide a cena nos pontos de troca de voz. Silêncio continua com quem
   falava antes.
3. Fala sobreposta por mais de 1 s: mantém o enquadramento anterior e alerta.
4. Junta trechos com menos de 2 s ao vizinho.
5. Escolhe o rosto de cada trecho:
   - quem fala aparece → o rosto dele;
   - quem fala não aparece e há um rosto só → esse rosto;
   - vários rostos → o convidado (reação); sem convidado → zoom 1,0 no
     centro do grupo;
   - nenhum rosto → centro, zoom 1,0, alerta.
6. Trechos vizinhos com o mesmo enquadramento se fundem. A troca é corte seco.

**Nível de zoom.** `zoom = 0,28 / altura do rosto`, limitado a 2,0 e
arredondado para o nível mais próximo de **1,0 / 1,35 / 1,7 / 2,0**. Close já
grande dá 1,0 sozinho. O `x` centraliza o rosto; o `y` põe os olhos
(`centro do rosto − 10% da altura`) no terço superior do recorte
(`y = olhos + 1/(6·zoom)`).

**Folha `planos.jpg`.** Um quadro por plano, com a caixa amarela do rosto
escolhido, o nome de quem fala e as primeiras 6 palavras. Serve para o Claude
conferir sem assistir ao vídeo.

`enquadramento.json` existente não é sobrescrito sem `--forcar`: a edição
manual vence. `--numero N` limita o enquadramento a um corte, mas a ligação
usa sempre todos os cortes do episódio.

### 7.6 `preparar`: a receita do corte

`cortar.preparar_episodio`, para cada corte:

**1. Limpeza (`limpeza.planejar_limpeza`).** Percorre as palavras do trecho e
marca para remover:

- **hesitações**: `hum`, `hã`, `ahn`, `éé`, `hmm`, `ãh`, `eh`;
- **repetições**: a mesma palavra duas vezes seguidas com menos de 0,5 s
  entre elas (exceto `né`, `tá`, `não` e palavras que fecham frase);
- **pausas** de mais de 0,5 s, que encolhem para 0,15 s. Quem diz o que é pausa é o detector de voz (`voz_no_som.py`), e
  não o volume: na rua ou com música no fundo, a pausa é quase tão alta quanto a fala. Sai só a parte vazia; o resto da
  palavra, uma risada ou uma voz que a transcrição não entendeu ficam. Sem o faster-whisper instalado, vale o volume.

O corte começa um instante antes da voz e acaba quando ela acaba, sempre longe da palavra vizinha (`tempos_da_voz.py`).
Se a câmera do episódio muda nesse último instante, a imagem para no quadro de antes, para não piscar outra cena.

O resultado são as **faixas mantidas**: lista de intervalos `(de, até)` na
linha do episódio. Cada remoção vai para `edicoes.md`, para revisão humana.

**2. Legenda (`legenda.py`).**

- `corrigir_palavras`: troca grafias erradas pelos nomes do glossário,
  comparando sem acento e sem caixa, nomes compostos primeiro.
- Remapeia cada palavra para a linha do `corte.mp4`; palavra cujo meio caiu
  numa parte removida some.
- Tudo em minúsculas, exceto nomes do glossário e siglas.
- Telas de 3 a 6 palavras, até 2 linhas de 28 caracteres, quebrando em
  pontuação natural e equilibrando as duas linhas. Sem pontuação no fim.
- Grava `legenda.srt`. No render vira ASS: Montserrat 90, branca, contorno
  preto 3, posição `(540, 1530)`, cerca de 80% da altura.
- Isso é a quebra simples, da `fixa` e da `palavra`. Na equilibrada
  (`[legenda] quebra`, ou um estilo novo), `quebra.py` divide a fala inteira
  de uma vez e a tela guarda a maiúscula e a pontuação (`originais`). Nos
  estilos novos, `legenda_animada.py` desenha palavra por palavra no render.
- No render, `texto_na_imagem.py` olha um quadro por segundo do trecho e guarda
  o que achou em `trabalho/texto-na-imagem.json`. Com isso, `lugar_da_legenda.py`
  escolhe a altura de cada tela e onde a imagem é desfocada.

**3. Receita (`montagem.json`).** Junta faixas, planos do
`enquadramento.json`, telas de legenda, música e `encerramento: true`.

**4. Música (`musica.atualizar_musica`).** Escolhe uma faixa do clima do
corte em `catalogo.json`:

- evita as 10 faixas usadas mais recentemente em outros cortes (`uso.json`,
  compartilhado entre episódios);
- prefere faixa com duração ≥ a do corte;
- entre as restantes, a usada há mais tempo.

Volume fixo de −20 dB. Sem faixa para o clima, o corte sai sem música e com
alerta.

**5. Alertas.** Os de `alertas-planos.json` são convertidos para o tempo do
`corte.mp4` (`_no_tempo_do_corte`). Corte sem `enquadramento.json` sai no
centro, zoom 1,0, com alerta. Tudo vai para `registro.json`.

O `preparar` é rápido (cerca de 1 s para 10 cortes).

### 7.7 `montar`: o render

`montar.montar_episodio` lê a receita. Se o `enquadramento.json` existe, ele
manda (editar o zoom depois do `preparar` vale direto no `montar`). Valida
zoom entre 1,0 e 2,0, música existente e volume entre −30 e −18 dB (padrão −26 dB).

`render.renderizar_final` monta **um único `filter_complex` do ffmpeg**:

```mermaid
flowchart LR
    subgraph Segmentos
        S1[trim faixa 1 ∩ plano A] --> F1[crop do plano<br/>→ fundo desfocado<br/>+ faixa central]
        S2[trim faixa 1 ∩ plano B] --> F2[...]
        S3[trim faixa 2 ∩ plano B] --> F3[...]
    end
    F1 & F2 & F3 --> CC[concat<br/>vídeo + áudio]
    CC --> ASS[ass: legenda queimada]
    MU[música em loop<br/>volume, fade in/out] --> DK[sidechaincompress<br/>abaixa a música quando há voz]
    CC -->|áudio| DK
    DK --> MIX[amix voz + música]
    ASS --> XF[xfade 0,5 s]
    FC[encerramento .mp4<br/>+ logo e SIGA @meucanal] --> XF
    MIX --> AX[acrossfade 0,5 s]
    FC -->|áudio| AX
    XF & AX --> OUT[corte.mp4]
```

- **Segmentos.** `planos.dividir_em_segmentos` cruza as faixas mantidas com
  os planos: cada pedaço tem um intervalo e um enquadramento. Cada um vira
  `trim` + `atrim`, e depois tudo é unido com `concat`. É assim que as pausas
  somem e o zoom troca em corte seco.
- **Sem deriva nas emendas.** Os quadros de cada pedaço são contados no acumulado (30 por segundo, constantes) e o
  som tem o mesmo tamanho exato. Com 45 emendas, som e imagem ficam a no máximo 1 quadro da legenda (antes, 0,32 s
  numa fonte de 25 quadros). Onde o tempo pula, o som desce e sobe em 8 ms, para não estalar.
- **Layout 9:16 (`filtro_9x16`).** O recorte do plano (`planos.recorte`) tem
  a proporção da faixa (1080:1036) e altura `altura do vídeo / zoom`, sem
  nunca sair da imagem. Ele é usado duas vezes: ampliado para 1080x1920 com
  desfoque forte (`gblur sigma=40`) como **fundo**, e redimensionado para
  1080x1036 como **faixa central**, sobreposta em `y = 442` (23% a 77% da
  altura).
- **Busca rápida.** O vídeo de entrada é aberto com `-ss` 1 s antes da
  primeira faixa, para não decodificar o episódio inteiro.
- **Música.** Toca em loop (`-stream_loop -1`), com fade de entrada de 0,5 s
  e de saída de 1,5 s, e passa por um *sidechain compressor* controlado pela
  voz (ducking): abaixa sozinha quando alguém fala.
- **Encerramento.** Um dos vídeos de `[identidade] encerramentos`, em rodízio pelo número do
  corte. Por cima, `assets/encerramento-<arroba>.png` (logo + "SIGA
  @meucanal", gerada por `cartao.gerar_sobreposicao`) entra com fade de
  0,4 s. A passagem é um `xfade` de 0,5 s no vídeo e `acrossfade` no áudio.
- **Codificação.** Tenta `h264_nvenc` (GPU, `cq 19`); se falhar, `libx264
  crf 18`. Saída yuv420p, AAC 192 kbps, 44,1 kHz, estéreo.
- **Verificações.** Grava em `.tmp.mp4`, confere que a duração real bate com a
  esperada (±0,5 s), mede o pico de áudio (alerta acima de −0,5 dB) e só
  então renomeia para `corte.mp4`.

No fim, cria `imagens-sugeridas/` e `video-final/` vazias. No teste real:
360 s para 10 cortes.

### 7.8 Imagens sugeridas

O Claude lê `legenda.srt` e grava `trabalho/pedidos.json` com 4 a 6
**momentos** por corte. Três tipos:

| Tipo | Campos | O que a esteira faz |
|---|---|---|
| `foto` | `busca` | Busca no Wikimedia Commons, baixa e prepara. |
| `noticia` | `titulo`, `veiculo`, `data` | Gera um cartão do canal (fundo preto, logo, manchete, "Fonte: veículo, data"). Nunca imita a página do veículo. |
| `ia` | `prompt` | Só escreve o prompt no `guia.md`. Não gera nada. |

`pedidos.validar_pedidos` recusa, entre outras coisas, **prompt de IA que
cita uma pessoa do glossário** (seções Apresentadores, Convidados, Pessoas):
nunca se gera imagem de IA de pessoa real.

Os três passos, com a única pausa do fluxo no meio:

```mermaid
sequenceDiagram
    participant C as Claude
    participant E as Esteira
    participant W as Wikimedia
    participant D as Dono do canal
    C->>E: imagens buscar
    E->>W: busca (até 20 resultados, filtra licença)
    E-->>C: trabalho/candidatas/NN-M.jpg (folhas com até 6 opções)
    C->>C: olha as folhas e grava "escolhas": [N, M]
    C->>E: imagens resumo
    E->>W: link final 1920 px + HEAD (tamanho)
    E-->>C: "39 fotos, 21,8 MB, origem Wikimedia Commons"
    C->>D: pede confirmação do download
    D-->>C: sim
    C->>E: imagens sugerir
    E->>W: baixa as fotos escolhidas
    E-->>C: imagens-sugeridas/ + guia.md
```

- **Busca (`wikimedia.py`).** Só aceita JPEG, PNG ou WebP com lado menor ≥ 800
  px e licença **CC0, domínio público, CC BY ou CC BY-SA** (recusa NC e ND). "Attribution", a das fotos da Agência
  Senado e do STF, vale como CC BY: uso livre com crédito, e sem autor na página a foto não entra.
  Hoje os pedidos passam por `servicos.py` (prazo por corte e memória em disco), e a busca conferida está em
  [`operacao.md`](operacao.md#busca-conferida).
- **Folhas (`folhas.py`).** Grade de 3 colunas com miniatura, orientação, autor e
  licença, para escolher **olhando a foto, não o título**.
- **Resumo.** Resolve o link final e soma os tamanhos **sem baixar**. Grava em
  `pedidos.json` quais escolhas foram resumidas (`resumidas`).
- **Sugerir.** Só roda se as escolhas atuais forem as mesmas do último resumo,
  ou seja, o download que o dono confirmou. Antes, apaga apenas os arquivos
  que a própria esteira gravou (`sugeridas.json`); um arquivo com o mesmo nome
  que não está nessa lista é mantido ("arquivo do dono mantido").
- **Preparo (`imagens.preparar_foto`).** Foto vertical (altura ≥ 1,5 x
  largura) cobre a tela 1080x1920. Horizontal ou quadrada fica inteira na
  faixa central, sobre ela mesma ampliada e desfocada.
- **Tempos.** `ajustar_tempos` leva cada momento para 2 a 5 s na tela, numa
  cópia (o `pedidos.json` não muda).
- **Nomes.** `MMSS-nome-K.jpg` (fotos, K de 1 a 3) e `MMSS-nome.png`
  (notícia), em que `MMSS` é o início no `corte.mp4`. Assim os arquivos ficam
  na ordem do vídeo ao importar no CapCut.
- **`guia.md`.** Lembretes de estilo no topo e um bloco por momento: tempo,
  fala, arquivos, créditos (autor, licença, link) ou o prompt de IA. Falha de
  download vira "Sem imagem: motivo".

### 7.9 Textos e calendário (Claude)

O Claude escreve `post.md` (YouTube, Instagram, TikTok, com o crédito exato
da música vindo do `montagem.json`) e `calendario.md` (TikTok e Shorts todos
os cortes, Instagram só os 4 marcados, tudo antes do próximo episódio). A data
de cada corte vai para o campo `data` de `aprovados.json`.

### 7.10 `revisao`

`revisao.escrever_revisao` gera `revisao.md` com um bloco por corte: link do
`corte.mp4` e do `guia.md`, redes, data, música, as 15 palavras antes e depois
do trecho (para checar se o sentido não mudou), se `video-final/` está vazia e
os alertas do `registro.json`. O Claude acrescenta os nomes duvidosos da
legenda e para. O dono do canal coloca as imagens no CapCut e salva o vídeo em
`video-final/`.

---

## 8. Biblioteca de música

Fluxo separado, feito uma vez:

1. `musicas propor`: baixa o catálogo JSON do Incompetech e classifica cada
   faixa por clima a partir das marcações (`feel`):
   `leve` = bright, bouncy, humorous; `tenso` = suspenseful, driving,
   intense; `inspirador` = uplifting, epic; `reflexivo` = calming, relaxed,
   somber. Exclui faixas sombrias ou agressivas (eerie, dark, aggressive...),
   com voz ou coro, e fora de 90 a 360 s. Pontua instrumentos leves (piano,
   cordas, violão) acima de pesados (bateria, metais). Grava `proposta.md` e
   `aprovadas.json` (10 por clima).
2. O dono do canal ouve e aprova.
3. `musicas baixar`: baixa só as aprovadas, normaliza a loudness
   (`loudnorm I=-16`), grava em `musicas/<clima>/` e atualiza
   `catalogo.json` com o crédito pronto. Faixa já baixada não é baixada de
   novo.

Hoje há 40 faixas (10 por clima).

---

## 9. Segurança e proteções

| Proteção | Como é aplicada |
|---|---|
| Não escrever em `1 - Programas/` | `garantir_escrita` em todo comando que grava. |
| Não sobrescrever trabalho | `FileExistsError` / "use --forcar" em transcrição, vozes, receita, `corte.mp4`, proposta de música. |
| Edição manual vence | `enquadramento.json` e `pessoas.json` existentes são mantidos. |
| `video-final/` intocável | Nenhum código grava, apaga ou lista para apagar nela. |
| Só apagar o que a esteira criou | `sugeridas.json` lista as fotos geradas. |
| Download só com confirmação | `resumo` mede sem baixar; `sugerir` exige que as escolhas batam com o resumo. |
| Sem IA de pessoa real | Prompt com nome do glossário é recusado. |
| Sem imitar veículo | O cartão de notícia é sempre o layout do canal. |
| Licença livre | Filtro de licença na busca; créditos no `guia.md`. |
| Token protegido | Só por `HF_TOKEN`, mascarado nos erros. |
| Arquivo pela metade | Gravação atômica (`.tmp` + `replace`) na transcrição, vozes, pessoas e no `corte.mp4`. |

---

## 10. Testes

27 arquivos em `tests/`, 321 funções de teste (o último resultado registrado
é "331 passando", contando casos parametrizados). Cada módulo tem o seu
arquivo. Os modelos (Whisper, pyannote, YuNet/SFace) e a rede são trocados
por falsos via injeção de dependência; os testes de render usam vídeos curtos
gerados com o próprio ffmpeg (`tests/auxiliares.py`).

```bash
.venv\Scripts\python.exe -m pytest
```

---

## 11. Estado atual e pontos de atenção

Resultado do último teste real da época (10 cortes): todos os `corte.mp4` saíram ok; 39 fotos sugeridas (21,8 MB).

Pontos conhecidos:

1. **Ligação voz→pessoa depende de closes sozinhos.** Num episódio, os
   apresentadores nunca aparecem sozinhos em close, então só o convidado foi
   ligado automaticamente. A correção foi feita à mão em `pessoas.json`. A
   ligação por eliminação nos planos com dois rostos está pendente.
2. **O agrupamento pode dividir uma pessoa em duas** (perfil e frente viraram
   P3 e P5). Não afetou o enquadramento no teste, mas pode afetar em outro
   episódio.
3. **Nomes dos apresentadores** em `pessoas.json` ainda são descrições
   ("camisa verde", "camisa escura").
4. **Áudio perto de saturar** em um corte (−0,1 dB). A esteira só alerta, não
   corrige.
5. **Documentação antiga.** A spec de 2026-11-01 descreve a primeira versão
   (recorte central fixo, `corte-sem-legenda.mp4`, sem detecção de rosto). O
   que vale hoje é `docs/operacao.md` e a spec de 2026-11-05.
6. **Código remanescente.** `legenda.py` e `receita.py` ainda suportam
   `destaque` (palavra em amarelo). Na legenda `fixa` o `preparar` nunca
   preenche esse campo; com `[legenda] enfase` ele marca a palavra dita com
   mais força.
7. **`musicas/uso.json` é compartilhado** entre episódios e é gravado pelo
   `preparar`. Refazer o `preparar` de um corte antigo muda a ordem de
   rodízio das músicas dos próximos.
8. **Scripts soltos em `Automacao/.superpowers/`** (`achar.py`,
   `calendario.py`, `textos.py`...) são rascunhos de sessões anteriores, fora
   do git e fora do pacote.

---

## 12. Referência rápida de comandos

Todos a partir de `Automacao/`, com `.venv\Scripts\python.exe -m esteira`.

| Comando | Faz | Opções |
|---|---|---|
| `transcrever <video> --quadro --numero --convidado` | Cria o episódio e transcreve | `--forcar` |
| `vozes <video> <pasta>` | Separa as vozes | `--pessoas N`, `--forcar` |
| `validar <pasta>` | Confere `aprovados.json` | |
| `planos <pasta>` | Rostos, ligação, enquadramento, folhas | `--numero N`, `--forcar`, `--religar` |
| `preparar <pasta>` | Pausas, legenda, música, receita | `--numero N`, `--forcar` |
| `musica <pasta>` | Recalcula a música da receita | `--numero N` |
| `montar <pasta>` | Renderiza `corte.mp4` | `--numero N`, `--forcar` |
| `imagens buscar\|resumo\|sugerir <pasta>` | Fluxo das fotos | `--numero N` |
| `revisao <pasta>` | Gera `revisao.md` | |
| `cartao --manchete --veiculo --data --saida` | Gera um cartão de notícia avulso | |
| `musicas propor\|baixar` | Biblioteca de música | `--forcar` (propor) |
| `vigiar` | Acha o episódio novo dos canais liberados e faz os cortes ([`vigiar.md`](vigiar.md)) | `--ligar`, `--desligar`, `--confirmar` |
| `aviso` | Aviso no celular quando os cortes ficam prontos: como ligar | `--testar` |
| `publicar agendar <pasta> --numero N --data` | Resumo; com `--confirmar`, agenda | `--redes`, `--confirmar` |
| `publicar fila\|rodar\|cancelar\|marcar\|conectar\|instalar-tarefa` | Fila e contas das redes | ver `operacao.md`, etapa 11 |
