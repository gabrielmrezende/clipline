# Clipline Estúdio

O Estúdio faz um vídeo curto a partir do que você envia. Você escolhe uma Skill, que é um tipo de vídeo pronto, manda os
arquivos e recebe uma edição completa numa linha do tempo que dá para mudar. Nada sai do seu computador, e nada é
publicado.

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
| `previa.mp4`, `video.mp4` | A prévia e o vídeo final |

## Uma Skill nova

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
- Falta de material não derruba: a montagem usa o que há e avisa.
