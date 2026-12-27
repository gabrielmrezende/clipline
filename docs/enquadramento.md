# Enquadramento: quadro cheio, quem fala, imagem dividida, suave e tela dividida

| Recurso | O que faz | Chave |
|---|---|---|
| Quadro cheio | A pessoa ocupa a tela inteira, e cada plano ganha a disposição que combina com ele | `quadro = "cheio"` |
| Quem fala | Acha quem está falando pela boca e pela voz, e mostra essa pessoa | `achar_quem_fala = true` |
| Imagem dividida | A foto fica em cima e quem fala continua embaixo | `[imagens] disposicao = "dividida"` |
| Acompanhamento suave | Na faixa, o centro do recorte segue o rosto de quem fala, sem tremer | `suave = true` |
| Tela dividida | Na faixa, diálogo rápido entre duas pessoas da mesma cena sai empilhado | `tela_dividida = true` |

Sem as chaves no `clipline.toml`, tudo fica **desligado**: o `planos` grava o mesmo `enquadramento.json` de sempre e o
`montar` gera a mesma imagem. O `clipline.toml` que o `init` cria para um canal novo já vem com o quadro cheio e a imagem
dividida.

## Como ligar

```toml
[enquadramento]
quadro = "cheio"           # "faixa" é a de sempre: uma faixa no meio, sobre o desfoque
achar_quem_fala = true     # para quem fica na "faixa"; no "cheio", vale sempre

[imagens]
disposicao = "dividida"    # "cheia" é a de sempre: a foto cobre a tela
```

O enquadramento é decidido no `planos`; o `montar` só segue o que está no `enquadramento.json`. Já a
disposição da imagem é decidida no `montar`.

- **Episódio novo:** rode `planos` normalmente.
- **Episódio já enquadrado:** o `planos` não sobrescreve `enquadramento.json` existente. Para aplicar, o dono roda
  `planos --forcar` (refaz a detecção de rostos e o enquadramento, preserva a ligação e os nomes de `pessoas.json`) e
  depois `montar --forcar`. Não é preciso rodar `preparar` de novo. Como todo `--forcar`, quem decide é o dono.

## Os quatro formatos

| Formato | Tamanho | Para onde |
|---|---|---|
| `9:16` | 1080x1920 | Shorts, Reels e TikTok. É o padrão |
| `16:9` | 1920x1080 | O YouTube de sempre. Não vira Short |
| `1:1` | 1080x1080 | O feed. No YouTube, até 3 minutos, vira Short |
| `4:5` | 1080x1350 | O feed do Instagram. No YouTube, até 3 minutos, vira Short |

Escolha no `fazer --formato 16:9`, na chave `[video] formato` ou, num corte pronto, com `refazer --formato 1:1`.

A chave `quadro` só vale no 9:16. Nos outros três, quem fala ocupa sempre a tela toda:

- **16:9.** A gravação deitada enche a tela, sem faixa nem desfoque. O quadro se aproxima de quem fala e muda na pausa ou na
  troca de voz. Duas pessoas na mesma imagem continuam na mesma imagem quando cabem; em imagens separadas, ficam lado a lado,
  com 960x1080 cada uma. Uma gravação de tela com a câmera num canto aparece inteira. O vídeo em pé entra inteiro no meio, sobre
  uma cópia escura e desfocada dele. O gancho fica ao lado de quem fala, e a foto entra na metade do lado ou na tela cheia.
- **1:1.** Duas pessoas ficam lado a lado. A foto dividida entra em cima, e quem fala, embaixo.
- **4:5.** Duas pessoas ficam uma em cima da outra, como no 9:16.

A letra da legenda é menor que a do 9:16 (72% no 16:9, 78% no 1:1 e 88% no 4:5) e a frase vai mais longe na linha. São no máximo
duas linhas. Se a frase atravessa a troca de um plano para outro, a legenda muda de lugar junto com ele, para não ficar sobre um
rosto.

As imagens de `imagens-sugeridas/` são sempre 9:16. Nos outros formatos, o vídeo é montado com a foto como ela veio, guardada em
`trabalho/fotos/` ou, a de IA, em `trabalho/ia/`.

## Quadro cheio

As medidas daqui são as do 9:16.

Cada plano ganha uma destas disposições, gravada em `divisao[0].quadro` no `enquadramento.json`:

| Disposição | Quando | Como fica |
|---|---|---|
| `cheio` | uma pessoa falando | recorte 9:16, olhos a um terço do topo, queixo sempre acima da legenda |
| `medio` | a fonte não tem definição para o cheio, ou o rosto está baixo ou perto demais | recorte 4:5, com as bordas dissolvidas no desfoque |
| `dupla` | duas pessoas conversando na mesma cena, ou não se sabe qual das duas fala | uma em cima da outra, com a legenda na emenda; quem mais fala fica embaixo, na metade maior |
| `conteudo` | slide ou tela gravada com a câmera de quem fala num canto | o slide em cima e a pessoa embaixo, cada um do tamanho da metade dele |
| `inteiro` | grupo, slide, tela, desenho, cena sem rosto | a imagem sem cortar ninguém nem o texto; slide e desenho ganham fundo liso |
| `cartao` | o corte inteiro é uma imagem parada (a capa de um programa em áudio) | a imagem toda num cartão, com movimento lento e a onda da voz embaixo |

- **Pelo corte, não por cena.** A mesma pessoa falando fica do mesmo jeito no corte inteiro. A tela só muda quando muda a voz
  ou o que está sendo mostrado. Um instante sem saber quem fala, no meio da fala de alguém, não troca nada.
- **Tarjas.** As laterais lisas de um vídeo em pé postado deitado, e as faixas pretas de cima e de baixo, saem antes de tudo.
  Só conta a tarja de uma cor só, com borda reta e presente em todos os momentos olhados da cena: um palco escuro não é tarja.
- **Chamada dividida.** Cada pessoa é recortada dentro da janela dela, sem um pedaço da vizinha nem da moldura.
- **Tarja de nome.** O nome que já vem escrito na gravação ("@fulano | Nome", no alto ou no pé da imagem) aparece inteiro ou fica
  fora do quadro, sempre que dá para fazer isso sem estragar o rosto. O recorte fecha um pouco, até a tarja sair, ou, no 16:9,
  abre até ela caber. A legenda desce um pouco se o queixo desceu. Num mosaico em pé, a imagem abre para os lados até os nomes
  caberem. O `planos` usa o mesmo modelo de texto da legenda, e o que ele achou fica em `trabalho/texto-no-enquadramento.json`.
  Sem o modelo, ou sem tarja, o enquadramento é o mesmo de antes.
- **Definição.** O `planos` mede a largura das bordas do rosto na fonte e calcula quanto cada contorno vai ocupar na tela.
  Até 11 pixels, o rosto passa por nítido. Num estúdio em 720p, deu de 6 a 8; a mesma imagem em 240p deu 12, já borrada a
  olho nu. Passou do limite, o plano usa a disposição que amplia menos.
- **Movimento.** O recorte fica parado enquanto a pessoa cabe nele. Quando ela muda de lugar, ele anda uma vez, devagar,
  e para de novo.
- **Câmera parada.** Uma pessoa sozinha no mesmo plano por mais de 8 s ganha um corte seco de zoom de 12% no fim de uma
  frase, e volta ao normal no fim de outra, de 5 a 9 s depois. Sem ponto final por perto, vale a maior pausa da fala. Os olhos
  ficam na mesma altura. Se a fonte não tem definição para aproximar, ele afasta; se nada disso dá, porque o rosto já enche o
  quadro, a imagem aproxima e afasta 5%, bem devagar.
- **Vídeo que já é vertical** (9:16, 3:4, 4:5) entra inteiro e, com a câmera parada, alterna com uma aproximação em quem fala.
  Quem ouve aparece inteiro ou não aparece. Vídeo deitado com faixas pretas dentro de um em pé é tratado como deitado.
- **Só áudio, sem capa.** O título do corte fica grande no meio da tela, com a onda da voz embaixo. O `fazer` avisa no começo
  que faltou a capa.

`suave` e `tela_dividida` não mudam nada no quadro cheio: ele já acompanha o rosto e já empilha duas pessoas, do jeito dele.

## Quem fala

Com `achar_quem_fala = true` (ou no quadro cheio), o `planos` não depende da separação de vozes para saber quem mostrar:

1. Acha os rostos num quadro maior e segue cada um pela posição. A mesma pessoa no close e no plano aberto conta como uma
   só. Os rostos só são comparados dentro do episódio: a esteira nunca diz o nome de ninguém.
2. Mede o movimento da boca de cada rosto e compara com os momentos de fala e de silêncio.
3. Se existe `transcricao/vozes.json`, liga cada voz à boca que se mexe junto com ela. Uma separação de vozes ruim, em que
   a maior parte das vozes não combina com boca nenhuma, é deixada de lado.
4. Se uma voz que fala bastante continua sem pessoa (máscara, rosto longe, microfone na frente da boca), o `fazer` pergunta
   ao agente **uma vez por episódio** de quem ela é, com a folha dos rostos e três quadros de cada momento
   (`transcricao/pessoas.jpg` e `transcricao/quem-fala.jpg`). "Não dá para saber" é uma resposta boa. O que ele responde entra
   na `ligacao` do `pessoas.json`, onde você pode corrigir; o que você já corrigiu não muda.
5. Sem certeza, ou numa troca rápida de falas, a tela mostra todos. O `planos` avisa em `alertas-planos.json`.

Medido contra rótulos feitos à mão, em 157 s de um programa em português e 312 s de um podcast em inglês com três pessoas:

| Quem fala na tela, do tempo de fala | Antes | Com `vozes.json` | Sem `vozes.json` |
|---|---|---|---|
| Podcast em inglês | 81,8% | 98,8% | 98,9% |
| O pior corte dele | 47,7% | 98,5% | 98,5% |
| Programa em português | 90,8% | 96,3% | 96,3% |

O maior trecho só com alguém calado caiu de 22,7 s para 1,0 s. As regras foram acertadas olhando estes mesmos trechos, então
em outro programa o número pode ser menor. Nos 3,7% que faltam no programa em português, a câmera do episódio não mostrava
quem falava.

A primeira vez demora mais que antes, porque os rostos são procurados num quadro maior e a boca é medida: de 50 a 60 s por
corte de cerca de um minuto, com o computador ocupado. O resultado fica em `trabalho/rostos.json` e `trabalho/falas.json`.

## Imagem dividida

Com `disposicao = "dividida"`, a imagem ocupa a parte de cima (no 9:16, de 0 a 884 px) e quem fala fica embaixo, seguido do
mesmo jeito. No 16:9, a imagem fica do lado esquerdo. A legenda vai para a emenda e continua aparecendo.

- A foto cobre a parte de cima, cortada em volta do que precisa aparecer: a caixa que o agente marcou ao olhar a foto (o
  rosto, o objeto, a placa com o texto todo), com os rostos perto dela.
- Quando isso não cabe no corte, entra o menor pedaço da foto que tem o assunto inteiro, sobre ele mesmo desfocado.
- Sem a caixa, valem os rostos. Sem rosto, a foto que perderia mais de 35% entra inteira.
- O corte é feito na foto como foi baixada, guardada em `trabalho/fotos/`. Se você trocar o arquivo em
  `imagens-sugeridas/`, vale o seu.
- No último olhar, o agente vê a foto nessa mesma tela, com o lugar da legenda e de quem fala.
- Cartão de notícia mostra a manchete e a fonte inteiras.
- A imagem aproxima ou afasta 6%, devagar, do começo ao fim.
- Ela entra e sai na troca de tela da legenda mais próxima (até 1,5 s do tempo pedido), porque a legenda muda de lugar junto.
  Sem troca por perto, vale o tempo pedido.

A chave é lida a cada `montar`. Se você mudar a chave, os cortes já montados que têm imagem aparecem como desatualizados, e a
próxima montagem usa a disposição nova.

## Acompanhamento suave

Na faixa, cada plano tem um centro e um zoom fixos. Com `suave = true`, o `planos` olha as detecções do rosto enquadrado
ao longo do plano (as mesmas que ele já faz, uma a cada 0,5 s, guardadas em `trabalho/rostos.json`) e calcula o
trajeto do centro do recorte:

1. **Detecções espúrias saem.** Rosto com altura fora de ±40% da mediana do plano (outro rosto, detecção ruim) e
   amostra isolada que pula para longe da mediana das vizinhas. Um movimento de verdade fica, porque as vizinhas
   acompanham. Só valem as detecções da mesma cena (outra câmera depois de um corte não conta).
2. **Zona morta.** Enquanto o rosto anda menos de 8% do recorte, o recorte fica parado. Quando sai da zona, o recorte
   persegue o rosto até alcançá-lo e para de novo ali.
3. **Mola criticamente amortecida** com limite de velocidade (0,6 recorte por segundo, tempo de mola de 0,5 s): o
   recorte acelera e freia sem tranco e não passa do ponto. Ela olha o rosto 0,2 s à frente para não chegar atrasada
   (o vídeo é gravado, então dá para antecipar).
4. **Sempre dentro do quadro.** O centro fica preso de forma que o recorte inteiro caiba na imagem original.
5. **Poucos pontos-chave.** O trajeto, simulado quadro a quadro, é reduzido (Douglas-Peucker) a pontos tais que a reta
   entre dois deles erra menos de 0,15% do quadro. No máximo 2,5 pontos por segundo.

O zoom continua constante dentro do plano. Plano de grupo (zoom 1,0 com vários rostos), plano sem rosto, rosto com
poucas detecções (menos de 3, ou menos da metade das esperadas) e rosto que não se mexe ficam fixos, como sempre.

No `enquadramento.json`, o plano ganha `trajeto`: `[[tempo, x, y], ...]`, com o tempo em segundos do episódio e `x`, `y`
de 0 a 1, como os do plano. O `x` e o `y` do plano continuam lá (a média), mas o trajeto manda.

```json
{"inicio": 732.4, "fim": 741.0, "x": 0.36, "y": 0.47, "zoom": 1.35,
 "trajeto": [[732.4, 0.302, 0.47], [734.1, 0.304, 0.47], [735.0, 0.37, 0.471], [741.0, 0.398, 0.471]]}
```

No render, o `crop` do ffmpeg recebe uma expressão de `t` que interpola os pontos-chave em linha reta, sem `if`
aninhado: o valor inicial mais uma rampa `clip((t-t0)/d,0,1)` por trecho. O crop avalia a expressão a cada quadro;
o resto do filtro (fundo desfocado, faixa, legenda) não muda. Quando o filtro inteiro passa de 20.000 caracteres
(corte longo com muitos trechos suaves), ele vai num arquivo (`-/filter_complex`, ou `-filter_complex_script` no
ffmpeg anterior ao 7), porque a linha de comando do Windows aceita só 32.767.

## Tela dividida

Com `tela_dividida = true`, o `planos` procura, em cada cena (entre dois cortes de câmera), diálogo rápido entre as
duas pessoas que estão na tela e mais falam ali. As duas precisam aparecer na cena (em pelo menos metade das
amostras, como sempre) e estar ligadas a uma voz em `pessoas.json`.

Regras de entrada e saída (histerese, para não piscar entre layouts):

- Não contam como turno a fala com menos de 0,6 s nem a que cabe inteira dentro da fala da outra pessoa (o "aham" de
  quem ouve). A mesma voz depois de uma pausa de até 1,5 s é o mesmo turno.
- **Entra** com 3 turnos curtos seguidos (menos de 4 s cada), alternando as duas vozes, sem pausa maior que 1,5 s
  entre eles. A tela dividida começa no início do primeiro desses turnos.
- **Fica** enquanto os turnos têm menos de 7 s. Um turno de 4 a 7 s não tira da tela dividida (e sozinho não põe).
- **Sai** no começo de um turno de 7 s ou mais, ou numa pausa maior que 1,5 s.
- Depois: tela cheia de menos de 3 s entre duas divididas vira dividida; tela dividida que começa ou termina a menos
  de 3 s da borda da cena vai até a borda; tela dividida com menos de 4 s não entra; pedaço de plano comum com menos
  de 2 s colado nela entra nela.

Layout: duas metades de 1080x960 empilhadas, sem o fundo desfocado. A pessoa da esquerda na imagem original vai em
cima. Cada metade recorta o rosto com o mesmo zoom de sempre (níveis 1,0 a 2,0, meta de 28% da altura): em cima, os
olhos ficam a 36% da altura da metade; embaixo, a 42%, para sobrar espaço na emenda. **A legenda, nesses trechos, vai
para a emenda das duas metades** (centro em y = 960), longe dos dois rostos; nos trechos de tela cheia continua onde
sempre esteve. Uma tela de legenda que atravessa a troca de layout é cortada ali (cada pedaço no seu lugar; pedaço
com menos de 0,2 s some, porque só piscaria).

No `enquadramento.json`, o plano dividido tem `divisao`: `[cima, baixo]`, cada um com `pessoa`, `x`, `y` e `zoom` (e
`trajeto`, se `suave` também estiver ligado: cada metade acompanha o seu rosto). O `x`, `y` e `zoom` do próprio plano
são o enquadramento de grupo, só para referência.

```json
{"inicio": 812.0, "fim": 826.5, "x": 0.5, "y": 0.5, "zoom": 1.0,
 "divisao": [{"pessoa": "P1", "x": 0.3, "y": 0.4, "zoom": 1.7}, {"pessoa": "P2", "x": 0.7, "y": 0.38, "zoom": 1.7}]}
```

## Como conferir

`trabalho/planos.jpg`, como sempre, um quadro por plano (o do meio do plano):

- **SUAVE** (canto de cima, à direita): o retângulo ciano é o recorte no meio do plano; a linha ciano é o caminho
  do centro do recorte, com um ponto onde ele termina.
- **DIVIDIDA**: o retângulo ciano é a metade de cima; o magenta, a de baixo. O rótulo traz os dois nomes
  (`3 Ana + P2 · ...`). **DIVIDIDA SUAVE** quando as metades também acompanham o rosto.

- **CHEIO**, **MEDIO**, **INTEIRO**, **CONTEUDO** e **CARTAO**: o retângulo é o que aparece na tela. **(segue)** quando o recorte acompanha o rosto.

Depois do `montar`, ver o `corte.mp4` nos trechos marcados: a legenda na emenda não pode cobrir rosto, e o recorte
suave não pode cortar a cabeça de quem se mexe.

## Como corrigir à mão

No `trabalho/enquadramento.json` (depois, `montar --forcar`; não precisa de `preparar`):

- Recorte suave que incomoda: apague o `trajeto` do plano. Ele volta a ser fixo no `x`, `y` e `zoom` do plano.
- Tela dividida que não devia estar ali: apague a `divisao`. O plano vira o enquadramento de grupo (`zoom` 1,0 no
  centro) ou o que você puser em `x`, `y` e `zoom`.
- Metade mal enquadrada: ajuste `x`, `y` e `zoom` dela. Com `trajeto` na metade, apague-o ou o trajeto manda.
- Quadro cheio que não ficou bom: apague a `divisao`, e o plano volta à faixa, com o `x`, o `y` e o `zoom` dele. Para mostrar a
  imagem inteira, use `"divisao": [{"quadro": "inteiro"}]`.
- Tela dividida e `dupla` precisam ter exatamente duas metades; senão o `montar` para aquele corte com um erro que diz isso.

## Custo de render

Medido em 15/11/2026 nesta máquina (RTX 4070, 16 núcleos, dividida com outros processos, então os números variam de
uma rodada para outra), num vídeo sintético 1920x1080 de 60 s (`testsrc2`): seis planos de 10 s com zoom 1,7, cinco
faixas (pausas removidas) e legenda, sem encerramento. Mediana de três rodadas do `renderizar_final` inteiro:

| Encoder | Fixo (hoje) | Suave | Tela dividida |
|---|---|---|---|
| NVENC (`h264_nvenc`, o padrão) | 14,5 s | 15,1 s (+5%) | 8,9 s (−38%) |
| libx264 (sem GPU NVIDIA) | 20,6 s | 21,3 s (+3%) | 18,0 s (−13%) |

Só o filtro (decodificar, recortar e compor, saída nula), tempo de CPU do `-benchmark` do ffmpeg, mediana de cinco:
fixo 46,1 s, suave 49,1 s (+6%), tela dividida 18,8 s (−59%).

O rosto do teste balança 6% do quadro a cada 6 s, sem parar, o que dá 22 pontos-chave por plano de 10 s (perto do
teto); rosto real, que mais para do que anda, dá menos. O crop com expressão custa pouco perto do desfoque do fundo
(`gblur`) e da codificação. A tela dividida sai mais barata porque não tem fundo desfocado: são dois recortes
redimensionados para 1080x960.

## Limites

- Chamada de vídeo: a janela de cada pessoa é achada pela divisa reta entre os vídeos. Uma janela sem borda nenhuma, sobre um
  fundo da mesma cor dela, pode não ser achada; aí o recorte é o de uma câmera comum.
- Tarja de nome: quando o rosto já é grande e está perto dela, tirar a tarja estragaria o rosto, e ela continua cortada. Acontece
  mais no 4:5 e no 1:1. A tarja no meio da imagem, a da faixa (`quadro = "faixa"`) e a do vídeo que já é vertical, no 9:16, também
  ficam como estão.
- Numa gravação de tela, o slide aparece inteiro. A esteira não lê o texto dele, então não aproxima da linha que está sendo
  falada.
- A conferência confere quem fala com os mesmos rostos e a mesma medida de boca que o `planos` usou. Se eles erraram os
  dois do mesmo jeito, ela não acusa.
- Boca tapada (microfone na frente, rosto de lado) por vários segundos conta como "não dá para saber".
- Sem as chaves daqui, um vídeo que já é vertical ou quadrado continua saindo achatado na faixa, como sempre saiu.
- O zoom não muda dentro de um plano; só o centro anda. A exceção é o movimento lento da imagem parada (`"lento": true`).
- O acompanhamento usa as detecções a cada 0,5 s; movimento muito rápido (levantar de repente) chega com um pouco de
  atraso, pela mola e pelo limite de velocidade.
- A tela dividida depende da ligação voz → pessoa, que o `planos` tira dos closes (cenas com um rosto só) de todos os
  cortes do episódio. Se uma das pessoas nunca aparece sozinha, a voz dela fica sem pessoa; nesse caso, preencha a
  `ligacao` em `pessoas.json` à mão e rode `planos --forcar`.
- Três ou mais pessoas na cena: a tela dividida usa as duas que mais falam ali.
- Em 16:9, um rosto que já ocupa a tela na gravação não tem para onde aproximar: o plano fica o mesmo, com o movimento lento.
