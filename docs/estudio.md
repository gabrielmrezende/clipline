# Clipline Estúdio

O Estúdio faz um vídeo curto a partir do que você envia. Você escolhe uma Skill, que é um tipo de vídeo pronto, manda os
arquivos e recebe uma edição completa numa linha do tempo que dá para mudar. Nada sai do seu computador, e nada é
publicado.

O que foi testado, o que não foi e os limites estão no [relatório técnico](estudio-relatorio.md).

## As dez Skills

| Skill | O que você manda | O que sai | Presets |
|---|---|---|---|
| `fala-com-legenda` | um vídeo de alguém falando | a fala sem pausas, com zoom nas palavras fortes e legenda viva | 4 |
| `cortes-de-podcast` | um vídeo longo | vários cortes prontos, pela mesma esteira do `clipline fazer` | 4 |
| `vitrine-de-produto` | fotos, preço, nome, chamada | a peça do produto, com o fundo tirado da foto | 4 |
| `anuncio-de-criador` | vídeos de quem usa, e imagens de apoio | gancho, problema, solução, prova e chamada, só com frases ditas | 4 |
| `cinematografico` | vídeos, fotos e música | os melhores trechos numa ordem com intenção, cortados na batida | 4 |
| `sem-rosto` | a sua narração ou um roteiro, e imagens | uma cena por frase, com legenda no tempo | 4 |
| `tipografia-animada` | um texto ou uma fala | as palavras enormes, no tempo da fala ou da música | 4 |
| `tela-dividida` | dois vídeos | os dois juntos, no mesmo instante, com quem fala na frente | 4 |
| `historia` | a história contada ou escrita, e imagens | ritmo que aperta, silêncio, revelação e, se houver, a próxima parte | 4 |
| `antes-e-depois` | as duas imagens, de 1 a 6 pares | as duas alinhadas, a revelação na batida e o lado a lado | 4 |

`clipline skills` mostra todas, e `clipline skills <nome>` mostra o que cada uma recebe e os ajustes.

Em `sem-rosto` e `historia`, a sua gravação é o melhor caminho. Sem ela, [uma voz do computador](#a-voz-da-narração) lê. O roteiro nunca é
encurtado nem reescrito. Em `historia`, uma linha que começa com um nome e dois-pontos (`Ana: Quem está aí?`) ganha outra
voz.

Em `historia`, a frase da virada aparece grande, no meio da tela, depois de um silêncio. Ela sai do roteiro, palavra por palavra. Quem
acha a virada é o agente: sem ele, a história sai sem essa parada. Uma frase com mais de 70 letras continua na legenda.

Também em `sem-rosto` e `historia`, o ajuste "Buscar fotos livres" procura no Wikimedia Commons uma foto para a frase sem imagem sua.
Ela só procura coisa e lugar, nunca pessoa. O crédito vai para `creditos.txt`, e a proposta pede que você confira cada foto. Pelo
terminal, o download só acontece com `[automatico] fotos_livres = true`.

"Buscar vídeos livres" faz o mesmo com vídeo de apoio, e usa a foto quando não acha um que sirva. Procura no Wikimedia Commons. Se
você tiver uma chave gratuita do Pexels, guarde-a uma vez com `clipline imagens conectar pexels`, e ele também entra na busca. Pelo
terminal, pede `[automatico] videos_livres = true`. Com o modelo do comando `parecidas` já baixado, a ordem dos achados passa a ser
decidida pela imagem, e não só pelo título.

Nas Skills com legenda, "Emoji na legenda" põe um desenho pequeno quando a fala cita uma coisa concreta. Em fala com legenda, anúncio
e tela dividida, "Tirar a música da gravação" deixa só a voz de um vídeo que já veio com trilha.

Em `cinematografico`, a câmera lenta só entra em vídeo gravado com 50 quadros por segundo ou mais. Em `antes-e-depois`, as
fotos só são alinhadas quando o programa tem certeza de que mostram o mesmo ângulo; senão, ele avisa. Quando a linha passa de lado, cada
rótulo fica do lado da sua imagem: o depois à esquerda e o antes à direita. No fim, com as duas juntas, cada uma leva o seu.

Se a gravação já tem legenda, nome na tela ou slide, a legenda nova muda de altura para não cobrir. Dá para desligar em "Desviar do
texto que já está na imagem".

## O formato

| Formato | Para onde | Onde o texto pode ficar |
|---|---|---|
| 9:16, em pé | Shorts, Reels e TikTok | Longe do alto, do pé e das bordas, onde o aplicativo põe os botões |
| 16:9, deitado | YouTube e televisão | Quase a tela toda |
| 1:1, quadrado | Feed e anúncio | Quase a tela toda |
| 4:5, retrato | Feed do Instagram | Quase a tela toda: no feed, os botões ficam embaixo do vídeo, e não em cima dele. Por isso a legenda desce mais que no 9:16 |

Cada formato tem composição própria; não é o vídeo em pé cortado:

- **Vitrine de produto.** No 16:9, o texto fica numa margem e o produto ao lado. Nome longo quebra em linhas.
- **Antes e depois.** Foto em pé num vídeo deitado aparece inteira, num cartão. No fim, as duas ficam no arranjo em que aparecem maiores.
- **Cinematográfico.** A imagem enche a tela, o enquadramento segue a cabeça inteira, e as faixas do 16:9 não cobrem ninguém. Se faltar
  trecho bom para a duração pedida, a proposta avisa em vez de esticar.
- **Fala com legenda.** Em 9:16, duas pessoas que não cabem juntas ficam uma em cima da outra, com a legenda na emenda.
- **Tela dividida.** Quando nenhum canto fica livre do rosto e do cabelo, os dois vídeos dividem a tela, e a proposta diz o motivo.

Em todos, a legenda sai de cima do rosto e do texto que já vem na imagem, e as pausas são achadas pela voz, mesmo com barulho de fundo.

Dá para trocar o formato de um vídeo já montado, em Arquivos e estilo. O vídeo só muda depois de "Montar de novo"; até lá, a tela diz em
que formato ele ainda está. Pelo terminal, é `--formato 16:9`. As imagens dos estilos prontos são sempre de vídeos em 9:16, e o painel avisa
isso quando você escolhe outro formato.

## Experimente sem arquivo nenhum

`clipline exemplo` monta um vídeo de verdade com um texto nosso, em cerca de um minuto, sem agente e sem placa de vídeo. Ele aparece na
página Criar como qualquer outro, e dá para mexer nele.

## O que fica com a sua cara

Tudo isto mora em `4 - Estudio/`, fora do repositório: o `git pull` não mexe em nada.

- **Letra.** A legenda tem a opção "Letra de revista", com serifa, alta e fina. Nos cartões e no título de cinema, ela se chama
  "Revista". Para usar a sua, ponha um arquivo `.ttf` ou `.otf` em `fontes/`: ela aparece no ajuste "Letra do vídeo" de todas as Skills
  montadas no Estúdio. Use só letra que você tem o direito de usar.
- **Estilo.** Chegou no ponto? "Guardar como meu estilo", em Arquivos e estilo, ou `clipline criar --projeto "meu-video" --guardar-preset "Meu
  canal"`. Ele vira mais um preset daquela Skill.
- **Skill.** `clipline skills --nova "Minha aula" --de fala-com-legenda` cria `skills/minha-aula/skill.toml`. Você edita o texto do arquivo, e
  ela aparece no painel, no terminal e no MCP. Um erro no arquivo é dito em uma frase e não atrapalha as outras.
- **Gosto.** O Estúdio repara no que você escolhe várias vezes nos vídeos que exporta, e passa a sugerir. Dá para ver, apagar e desligar na
  página Criar ou com `clipline skills --aprender nao`.

## Como funciona

O caminho é sempre o mesmo:

1. **Projeto.** Uma pasta em `4 - Estudio/`, com uma cópia de trabalho dos seus arquivos. O original não é tocado.
2. **Análise.** Cada arquivo é medido uma vez: fala, silêncios, trocas de cena, rostos, batida e volume. O que uma Skill
   não usa não é medido.
3. **Proposta.** O Claude Code ou o Codex decide o que é de gosto (trechos, frases, ordem). A esteira confere a resposta e
   monta a linha do tempo. Sem agente, valem regras simples, e a tela diz isso.
4. **Ajustes.** O que você muda fica guardado à parte da proposta. Refazer a proposta não apaga a sua mudança, e o que
   estiver travado não sai do lugar.
5. **Prévia e exportação.** O vídeo é desenhado em pedaços de dois segundos. Depois de um ajuste, só os pedaços que
   mudaram são refeitos.

## Um vídeo a partir de outro

As Skills se combinam. Com um vídeo já começado, `clipline criar --projeto "meu-video" --em anuncio-de-criador` faz outro,
noutra Skill, com os mesmos arquivos. Com `--usar video`, o arquivo de partida é o vídeo pronto. O primeiro não muda. Se o
vídeo pronto já tem legenda, o novo começa sem outra por cima. No painel, é o botão "Usar em outro tipo de vídeo".

## Trilhas

Em Ajustar, cada trilha tem três botões: calar o som, esconder a imagem e trancar. O que está trancado não sai do lugar, nem quando a
proposta é refeita. Calar e esconder valem para a prévia e para o vídeo final.

## Uma cópia que cabe na conversa

`--ate-mb 16` faz, ao lado do `video.mp4`, um `video-menor.mp4` dentro do tamanho pedido. No painel, é a escolha "Cópia menor", em
Exportar. Se nem assim couber com imagem boa, o programa diz isso em vez de entregar um vídeo ruim.

## Continuar em outro editor

`clipline criar --projeto "meu-video" --otio` grava `linha.otio` (OpenTimelineIO) e `legenda.srt` na pasta do projeto. Vão os
cortes, as trilhas, a velocidade e de que segundo de cada arquivo saiu o pedaço. Letreiro, cor, movimento e transição não têm
equivalente nesse formato e ficam só no `video.mp4`.

`--qualidade leve` faz um vídeo final menor, e `--qualidade maxima`, um para editar de novo. O tamanho da imagem é o mesmo.

## A voz da narração

A narração é feita no seu computador, sem conta e sem internet depois de instalada. Há dois motores, e a escolha da voz já
escolhe o motor:

| | Natural | Comum |
|---|---|---|
| Como soa | Como gente | Artificial: é experimental |
| Precisa de | Placa NVIDIA com 8 GB ou mais | Qualquer computador |
| Instalar | `python -m esteira.estudio.voz baixar --natural` | `python -m esteira.estudio.voz baixar` |
| Download | 11,5 GB, uma vez. Depois de pronta, a pasta ocupa uns 10 GB | 145 MB, uma vez |
| Modelo e licença | Qwen3-TTS, Apache 2.0 | Supertonic 3, OpenRAIL-M |

As vozes naturais são Helena, Otávio, Bia, Rafael, Ana, Caio, Clara e Miguel (`pt-helena`, `pt-otavio`...). As mesmas falam
inglês, espanhol e francês (`en-helena`, `es-helena`, `fr-helena`). Elas não são de ninguém: cada uma foi inventada pelo
modelo a partir de uma descrição de idade e tom, na instalação, e o som guardado ali mantém a voz igual em todos os
vídeos. Em outro computador a mesma descrição pode dar uma voz um pouco diferente.

Os ajustes `voz` e `voz_dos_personagens` começam em `auto`, que no painel é "A melhor deste computador": a voz natural onde ela está
instalada, e a comum nos outros. Uma voz escolhida em outro computador, e que não existe neste, também vira `auto`.

Tudo fica em `.voz-natural/`, na pasta do canal e fora do git. Para desinstalar, apague essa pasta: o Estúdio volta para a
voz comum. Não há como dar uma gravação para imitar.

## Os arquivos de um projeto

| Arquivo | O que é |
|---|---|
| `projeto.json` | A Skill, o preset, o formato, os ajustes e a lista de materiais |
| `midias/` | Os arquivos enviados |
| `analise/` | As medidas de cada arquivo. Pode apagar: são refeitas |
| `plano.json` | O que foi decidido na última proposta, por quem, com os avisos e os créditos |
| `proposta.json` | A linha do tempo proposta. O formato está em [`esquemas/linha.schema.json`](esquemas/linha.schema.json), gerado por `python scripts/esquema_da_linha.py` |
| `mudancas.json` | As suas mudanças, que se aplicam sobre a proposta. É daqui que sai o desfazer |
| `.pedacos/` | Os pedaços já desenhados. Pode apagar: o próximo vídeo só demora mais |
| `previa.mp4`, `video.mp4`, `video-menor.mp4` | A prévia, o vídeo final e a cópia menor, quando você pede |
| `video.json` | A conferência do vídeo final e quanto tempo cada etapa levou |

## Uma Skill nova

A miniatura da biblioteca são três momentos, `miniatura.webp`, `miniatura-2.webp` e `miniatura-3.webp`, de 540×960, na pasta da Skill, e os
mesmos em inglês com `.en` antes de `.webp`. As dez de hoje usam fotos de domínio público e são montadas por
`python scripts/miniaturas_do_estudio.py`. Sem elas, a tela mostra os presets com as cores deles.

Cada estilo pronto também mostra no painel uma imagem de como fica: um quadro de um vídeo montado naquele estilo, em
`estilos/<estilo>.webp`, de 270×480, e `estilos/<estilo>.en.webp` em inglês. Só `cortes-de-podcast` não tem, porque não usa montagem do
Estúdio. Para uma Skill nova, ponha o id dela em `QUANDO` (que parte do vídeo vira a imagem) e em `materiais` (as fotos e os textos),
dentro de `scripts/miniaturas_dos_estilos.py`, e rode `python scripts/miniaturas_dos_estilos.py <id>`. A voz do computador precisa
estar instalada. Sem a imagem, o estilo continua lá, só com o nome e a descrição.

Uma Skill é uma pasta em `estudio/skills/` com um `skill.toml`. Ele diz o que a pessoa envia, o que ela pode ajustar, os
quatro presets e qual montagem usar. A tela, o terminal e o MCP leem esse arquivo: uma Skill nova aparece nos três sem
mudar código.

```toml
id = "fala-com-legenda"
versao = 1
categoria = "conversa"                 # conversa, venda, cinema, narracao, texto ou comparacao
montagem = "fala"                      # esteira/estudio/montagens/fala.py
formatos = ["9:16", "1:1", "16:9", "4:5"]
nome = { pt = "Fala com legenda viva", en = "Talking video with live captions" }
descricao = { pt = "...", en = "..." }
resultado = { pt = "...", en = "..." }
regras = "O que o agente precisa respeitar neste tipo de vídeo."
comuns = ["duracao_maxima", "legenda"] # ajustes de estudio/skills/comuns.toml

[[entradas]]
papel = "principal"
tipos = ["video"]                      # video, imagem, audio, texto
minimo = 1
maximo = 1
medir = ["fala", "silencios", "rostos", "volume"]
nome = { pt = "Vídeo com fala", en = "Video with speech" }

[parametros.zoom]
tipo = "numero"                        # numero, escolha, sim_nao, texto, cor, lista
minimo = 0
maximo = 0.4
padrao = 0.16
nome = { pt = "Aproximação", en = "Zoom" }

[presets.energia]
nome = { pt = "Energia", en = "Energy" }
valores = { zoom = 0.22 }
```

A montagem é um módulo Python com quatro funções:

| Função | O que faz |
|---|---|
| `perguntar(c) -> str` | O texto que vai para o agente, com o formato da resposta. Vazio: a Skill não precisa de agente |
| `conferir(plano, c) -> list[str]` | Os erros da resposta, escritos para o agente corrigir. Lista vazia: a resposta vale |
| `sem_agente(c) -> dict` | O mesmo plano, por regras simples |
| `montar(c, plano) -> Linha` | O plano vira linha do tempo. A mesma entrada dá sempre o mesmo resultado |

O `c` é o `Contexto`: `c.do_papel("principal")` devolve os arquivos já medidos, `c["zoom"]` o valor de um ajuste,
`c.q(segundos)` o quadro, `c.tamanho` e `c.orientacao` a tela. O que a pessoa precisa saber vai em `c.avisos`; crédito de
música e foto, em `c.creditos`.

As peças prontas ficam em `esteira/estudio/montagens/pecas.py`: lugar dos textos em cada formato, foco no rosto, legenda
no tempo da fala, música com volume certo, efeitos no ponto forte, melhor trecho de um vídeo e barra de andamento.

Regras que toda montagem segue:

- O tempo da linha é em quadros inteiros, e o da gravação em microssegundos inteiros. Os itens de uma trilha não se
  cruzam, a não ser pela duração da transição.
- Todo item tem `motivo`, em uma frase que a pessoa entende, e `prova` quando veio de um trecho da gravação.
- Texto que afirma algo (preço, resultado, depoimento) sai do que a pessoa enviou. A montagem não inventa.
- Texto fica na área que os aplicativos não cobrem. `conferir_linha.py` recusa o que sai dela.
- Um ajuste de voz usa `opcoes_de = "vozes"`, e a lista sai de `voz.py`.
- Uma Skill com `porta = "cortes"` não tem montagem: os ajustes dela viram as opções do `clipline fazer`.
- Falta de material não derruba: a montagem usa o que há e avisa.
