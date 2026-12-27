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
| Som | mais de 7 LU abaixo ou 4 acima do alvo, mudo, pico acima de +0,5 dBTP | 4 LU abaixo ou 2 acima, pico acima de -0,5, volume que varia mais de 10 LU |
| Imagem | tela preta de 0,4 s ou mais, parada por 10 s | parada por 3 s |
| Rosto | sai pela borda em mais de 20% dos quadros com rosto | aparece em menos da metade do vídeo |
| Quem fala | está na tela em menos de 90% da fala, ou some por mais de 1,5 s seguidos com a câmera do episódio mostrando essa pessoa | não dá para saber quem fala |
| Enquadramento | rosto cortado pela borda em mais de 5% dos momentos ou por mais de 1 s seguido; recorte que anda mais de 0,7 tela por segundo; rosto borrado num plano que a esteira pode afastar | rosto borrado porque o episódio tem pouca definição |
| Legenda | encosta na borda da tela ou cobre mais de 3% do rosto | fica atrás do nome e do texto que os aplicativos mostram |
| Texto sobre texto | a legenda fica por cima de uma legenda, uma tarja ou um logotipo que já vem na imagem | |
| Contraste | uma tela com contraste abaixo de 3 entre a letra e o que está em volta | abaixo de 4,5 |
| Fala sem legenda | qualquer trecho de 0,25 s ou mais | só a foto esconde a legenda e o canal não pediu `sobre_imagens` |
| Hora da legenda | 3 ou mais palavras a mais de 0,35 s da fala | 1 ou 2 |
| Leitura | | tela com menos de 0,35 s, na quebra equilibrada |
| Gancho na tela | o cartão passa por cima de um rosto ou tapa um texto da imagem | há frase de gancho e o cartão não apareceu |
| Pontas | começa ou termina no meio de uma frase, ou parte uma palavra | |
| Palavras | três ou mais palavras seguidas da legenda não se ouvem; mais de 15% diferente | mais de 8% diferente |
| Começo | | fala depois de 0,6 s, menos de 5 palavras em 3 s, abre com muleta ("então", "bom") |
| Ritmo | pausa acima de 2,5 s | pausa acima de 1,5 s, mais de 25 s sem trocar de plano nem mostrar imagem |
| Créditos | foto sem origem ou licença, post sem o crédito da música | |

"Contraste" procura cada tela de legenda nos quadros do vídeo pronto e compara a cor da letra com a dos pixels em volta
dela, então acusa também a legenda que não foi desenhada. Interjeição que a legenda pula ("hum") não conta como fala.

"Palavras" transcreve o corte pronto de novo e compara com a legenda; `--sem-ouvir` pula essa parte. O que não pôde ser
medido (falta o Whisper ou os modelos de rosto) sai como **não conferido**, nunca como aprovado.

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
- voz fora do volume: nivela a voz só daquele corte;
- fala coberta pela música: baixa a música 4 dB;
- ponta no meio da frase: encaixa na frase inteira;
- quem fala fora da tela, rosto cortado, borrado ou debaixo da legenda, recorte que corre: só naquele plano, volta à faixa em
  cima da pessoa certa ou, se nem assim ela cabe, mostra a imagem inteira. Só com `quadro = "cheio"` ou `achar_quem_fala =
  true`, e nunca num enquadramento que você mudou à mão.

O que sobrar aparece nos avisos do corte, com o que você pode pedir em Refazer. Aviso não gera montagem nova.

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
