# Conferir o corte antes de mostrar

```powershell
.venv\Scripts\python.exe -m esteira conferir-corte "..\2 - Cortes\Meu Podcast 12 - Nome" --numero 3
```

Mede o `corte.mp4` pronto e diz o que está errado, em que segundo e o que fazer. O `fazer` roda isto em cada corte,
sozinho. Sai com código 0 se tudo passou e 1 se algo falhou. Só lê o corte: grava `trabalho/conferencia.json` e uma
folha com 8 quadros, `trabalho/conferencia.jpg`, com os pontos ruins marcados em vermelho e o rosto em verde.

| Item | Falha | Aviso |
|---|---|---|
| Formato | não é 1080x1920 a 30 quadros, sem som, fim cortado | passa do limite dos Shorts |
| Som | mudo, pico acima de +0,5 dBTP, ou mais de 1 LU longe do alvo (7 abaixo ou 4 acima num canal que não nivela a voz) | pico acima de -1 dBTP (-0,5 sem nivelar), volume que varia mais de 10 LU; sem nivelar, 4 LU abaixo ou 2 acima |
| Imagem | tela preta de 0,4 s ou mais, parada por 10 s | parada por 3 s |
| Rosto | sai pela borda em mais de 20% dos quadros com rosto | aparece em menos da metade do tempo em que o episódio mostra alguém |
| Quem fala | está na tela em menos de 90% da fala, ou some por mais de 1,5 s seguidos com a câmera do episódio mostrando essa pessoa | não dá para saber quem fala |
| Enquadramento | o rosto de quem o plano mostra, ou de quem fala, cortado pela borda em mais de 5% dos momentos ou por mais de 1 s seguido; recorte que anda mais de 0,7 tela por segundo; rosto borrado num plano que a esteira pode afastar | rosto de quem está ao lado pela metade na borda; rosto borrado porque o episódio tem pouca definição |
| Legenda | encosta na borda da tela ou cobre mais de 3% do rosto | fica atrás do nome e do texto que os aplicativos mostram |
| Texto sobre texto | a legenda fica por cima de uma legenda, uma tarja ou um logotipo que já vem na imagem | |
| Contraste | uma tela com contraste abaixo de 3 entre a letra e o que está em volta | abaixo de 4,5 |
| Fala sem legenda | qualquer trecho de 0,25 s ou mais | só a foto esconde a legenda e o canal não pediu `sobre_imagens` |
| Hora da legenda | 3 ou mais palavras a mais de 0,35 s da fala | 1 ou 2 |
| Leitura | | tela com menos de 0,35 s, na quebra equilibrada (a frase que só muda de altura com o plano é uma tela só) |
| Gancho na tela | o cartão passa por cima de um rosto ou tapa um texto da imagem | há frase de gancho e o cartão não apareceu |
| Pontas | começa ou termina no meio de uma frase, ou parte uma palavra | |
| Palavras | três ou mais palavras seguidas da legenda não se ouvem, ou se ouvem e faltam nela; "não" ou número diferente do que se ouve; mais de 15% diferente | mais de 8% diferente; as escutas não combinam num "não" ou num número |
| Começo | | fala depois de 0,6 s, menos de 5 palavras em 3 s, abre com muleta ("então", "bom") |
| Ritmo | pausa acima de 2,5 s, sem voz nenhuma | pausa acima de 1,5 s, mais de 25 s sem trocar de plano nem mostrar imagem |
| Créditos | foto sem origem ou licença, texto de uma rede sem o crédito da música (título, autor e licença, em qualquer idioma) | |

"Contraste" procura cada tela de legenda nos quadros do vídeo pronto e compara a cor da letra com a dos pixels em volta
dela, então acusa também a legenda que não foi desenhada. Interjeição que a legenda pula ("hum") não conta como fala.

Rosto, quem fala e enquadramento só valem quando há alguém na imagem. Num episódio só de áudio, a esteira nem procura rosto;
numa imagem parada (a capa do programa) ou numa foto com um enfeite que se mexe, ela não reclama de não saber quem fala.

"Palavras" transcreve o corte pronto de novo e compara com a legenda, nos dois sentidos; `--sem-ouvir` pula essa parte.
Essa escuta também erra. Antes de acusar um ponto, a esteira ouve de novo só ele, no corte e no vídeo original, sem a
música: se as palavras estão lá, não há defeito; se só se ouvem no original, é a música que cobre; se não estão em nenhum
dos dois, a legenda está errada, e baixar a música não resolve. As trocas de uma ou duas palavras vão na mensagem, para
você conferir. O que não pôde ser medido (falta o Whisper ou os modelos de rosto) sai como **não conferido**, nunca como
aprovado.

O relatório traz também a lista do que a segunda escuta corrigiu na legenda (`fala`, no `conferencia.json`): o segundo, o
que a transcrição tinha ouvido, o que ficou e por quê. Ver [Fala que a transcrição errou](automatico.md#fala-que-a-transcrição-errou).

### Por que cinco escutas, e quais

Medido em nove cortes de seis vídeos (espanhol, português, inglês e francês), com 34 erros conhecidos da transcrição:

| O que se ouve de novo | Erros apontados | Outros pontos apontados |
|---|---|---|
| Uma vez, igual à transcrição | 15 de 34 | 55 |
| Uma vez, com o volume nivelado | 23 de 34 | 63 |
| Três vezes, sem sorteio | 22 de 34 | 57 |
| Quatro vezes, com sorteio de palavras (0,5) | 29 de 34 | 61 |
| **Uma nivelada e quatro com sorteio; pergunta onde duas discordam** | **31 de 34** | **72** |

Repetir a mesma busca repete o mesmo erro. Com sorteio, o modelo se divide justo nas palavras que não entendeu. "Outros
pontos" não são todos à toa: há palavras pequenas que a transcrição perdeu de verdade. Os números saíram das mesmas
gravações usadas para escolher, e uma diferença de dois ou três acertos cabe no acaso.

O que não ajudou: ouvir só os segundos em volta do ponto ou com a fala mais devagar (sem a frase em volta, o modelo
inventa), limpar o ruído antes, e usar um modelo menor.

Se a frase de abertura é forte e se a imagem combina com a fala são julgamento: quem responde é a nota de gancho da
escolha e a folha de quadros, que o agente e você olham.

## Texto que já vem na imagem

Muito vídeo chega com texto desenhado: a legenda de outra pessoa, a tarja com o nome de quem fala, o logotipo do programa.
Antes de montar, a esteira olha um quadro por segundo do trecho e separa os três pelo comportamento: a legenda muda junto
com a fala e fica centrada na mesma faixa; a tarja aparece por um tempo; o logotipo não sai do lugar.

- **Legenda que já vinha.** A regra é uma legenda só, inteira, na área livre dos aplicativos e na hora da fala, perdendo o
  mínimo da imagem. Por isso a original fica desfocada, numa faixa do tamanho dela, e a do canal entra no mesmo lugar. Pôr a
  nova em outra altura deixaria duas dizendo a mesma coisa; ficar só com a original não serve quando o zoom corta as pontas
  dela. O corte sai com um aviso. Para mudar todos, `[legenda] queimada`; para mudar um, "deixa a legenda original" em
  Refazer.
- **Tarja.** A legenda sai de cima dela enquanto ela está na tela e volta depois. Se não há lugar livre, a parte da imagem
  atrás da legenda é desfocada.
- **Logotipo.** O cartão do gancho e a legenda ficam longe dele.

"Texto sobre texto" é medido de novo no corte pronto, num quadro por segundo. O modelo que acha o texto vem com o `clipline
preparar`; sem ele, o corte sai como antes e esse item fica **não conferido**.

## O que ele conserta sozinho

No `fazer`, uma falha com conserto conhecido é refeita e conferida de novo, no máximo duas vezes:

- tela preta, formato errado ou fim cortado: monta de novo;
- voz fora do volume: monta de novo com a voz daquele corte nivelada, no `[voz] lufs` do canal (-14);
- fala coberta pela música: baixa a música 4 dB;
- ponta no meio da frase: encaixa na frase inteira;
- quem fala fora da tela, rosto cortado, borrado ou debaixo da legenda, recorte que corre: só naquele plano, volta à faixa em
  cima de quem mais fala nele ou, se nem assim a pessoa cabe, mostra a imagem inteira. Só com `quadro = "cheio"` ou `achar_quem_fala =
  true`, e nunca num enquadramento que você mudou à mão.

Todo conserto é uma tentativa. Antes de mexer, a esteira guarda o corte inteiro (vídeo, planos, receita, legenda, imagens e
post); depois, confere a versão nova e fica com a melhor. Decide o primeiro ponto em que as duas são diferentes:

1. menos falhas que estragam o corte: formato, tela preta, som, ponta no meio da frase, quem fala fora da tela, fala sem
   legenda;
2. menos falhas das outras;
3. menos segundos sem mostrar direito quem fala;
4. menos avisos;
5. o rosto de quem fala maior na tela.

Se nada muda, fica a de antes. O que uma das duas não conseguiu medir não conta em nenhuma. A versão descartada não deixa
arquivo nem aviso. Se a luz cai no meio, o corte volta ao que era na próxima vez que o episódio, ou o painel, é aberto.

O que sobrar aparece nos avisos do corte, com o que você pode pedir em Refazer. Aviso não gera montagem nova.

## O que o agente vê

A medida não sabe quem é a pessoa na tela nem se a legenda diz o que foi dito. Por isso, no fim, o agente olha doze quadros
do corte pronto (`[automatico] olhar`) e escolhe um tipo para cada problema. Estes são graves:

| Tipo | O que a esteira tenta, uma vez |
|---|---|
| Pessoa errada na tela, ou tela vazia | naquele plano, vai para quem mais fala; se a medida já dizia que era essa pessoa, mostra a imagem inteira |
| Legenda que não se lê | põe um fundo atrás da letra (legenda `caixa`) |
| Fala cortada | leva o começo ou o fim até a frase inteira |
| Legenda errada | nada: a esteira não escreve fala. Você corrige na aba da legenda |

Vale a mesma regra: se a versão nova estraga outra coisa, a de antes volta. Se ficou a nova, o agente olha de novo. O que
continua grave vira **precisa de revisão**, com o motivo em uma frase: no terminal, no `revisao.md`, no `fazer.json`
(`revisao`), no `trabalho/conferencia.json` e no painel. O corte continua lá para você ver, mudar ou aprovar assim mesmo.

## A legenda e a área dos aplicativos

O padrão da esteira põe a legenda em 1530 px do topo, embaixo do vídeo. O nome da conta e o texto do post cobrem a tela a
partir de uns 1500 px nos Shorts e nos Reels e de 1440 no TikTok, então a legenda pode ficar atrás deles. O padrão não
mudou, para não alterar o visual de um canal que já publica. Para subir a legenda de todos os cortes:

```toml
[legenda]
altura = 1240
```

Os outros estilos de `[visual]` já ficam nessa altura. Para um corte só, peça "legenda mais para
cima" em Refazer.
