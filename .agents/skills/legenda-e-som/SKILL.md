---
name: legenda-e-som
description: Fixes captions (style, position, misspelled names) and sound (music, volume, uneven voice) of a clip. Corrige legenda, nomes próprios, música e volume de um corte. Use when the user says "the captions are wrong", "captions are covered", "music is too loud", "legenda errada", "escreveu o nome errado", "a legenda está atrás do texto", "música alta", "não dá para ouvir", "legenda palavra por palavra", "legenda maior", "bigger captions", "muda o estilo", "sem gancho", "no hook", "legenda em inglês", "translate the captions".
---

# Legenda e som

Primeiro meça: `esteira conferir-corte "<pasta>" --numero N`. Ele diz se a legenda cobre rosto ou some atrás do
aplicativo, se a voz está baixa e o que não se ouve.

## Legenda

| Problema | Conserto |
|---|---|
| Nome próprio errado | Escreva a forma certa em `../Contexto/glossario.md`: vale para as próximas transcrições. No corte pronto, corrija o texto no painel, em Edição avançada |
| Palavra errada num corte | Veja no `trabalho/edicoes.md` se a segunda escuta já mexeu ali. Painel, Edição avançada, Legenda. Só o texto muda; os tempos ficam |
| Atrás do nome da conta e do texto do post | Num corte: `esteira refazer "<pasta>" --numero N "legenda mais para cima"`. Em todos: `[legenda] altura = 1240` no `clipline.toml` (quem aplica é o dono) |
| Pequena, grande, outro estilo ou sem gancho, num corte | `esteira refazer "<pasta>" --numero N` com `"legenda maior"`, `"muda o estilo para impacto"` ou `"sem gancho"` |
| O vídeo já vinha com legenda, e ele prefere a original | `esteira refazer "<pasta>" --numero N "deixa a legenda original"`; o contrário é `"cobre a legenda original"`. Em todos: `[legenda] queimada`, quem aplica é o dono |
| Outra cara em todos os cortes | `esteira estilos --amostra "<pasta>"` mostra todos no vídeo dele. O dono escolhe e cola `[visual] estilo` no `clipline.toml` |
| Some enquanto há foto na tela | `[legenda] sobre_imagens = true`, idem. Nos estilos novos já é assim |

Em outro idioma: `esteira traduzir "<pasta>" --para en` grava o `.srt`, e `--video` escreve na tela, noutro arquivo. Ele para
com o código 3 e uma pergunta por corte em `agente/`: responda e rode de novo. Leia os avisos do fim: são trechos para ouvir.

A legenda diz o que a pessoa disse. Não melhore a frase, não troque palavrão, não complete o que ficou no ar.

### A pergunta `NN-escuta`

O `fazer` ouve cada trecho de novo e pergunta o que a pessoa falou onde as escutas não combinam. Para responder bem:

- Leia a fala inteira e escolha a versão que cabe na frase. O número de votos ajuda, mas o mesmo erro se repete.
- Procure em "outras" a palavra que não existe ou não cabe, mesmo sem ponto marcado: às vezes todas as escutas erram igual.
- "Não" e número: na dúvida, fique com o que está escrito e ponha em "duvidas". A pessoa ouve e decide.
- Resposta recusada volta com o motivo no fim do pedido. Não force: quem não ouviu não inventa.

## Som

| Problema | Conserto |
|---|---|
| Música alta | `esteira refazer "<pasta>" --numero N --volume -28` (o padrão é -26; mais negativo, mais baixo; vai de -30 a -18) |
| Música não combina | `--clima leve`, `tenso`, `inspirador` ou `reflexivo` |
| Voz baixa ou volumes diferentes entre cortes | `[voz] normalizar = true` no `clipline.toml` |
| Uma pessoa bem mais baixa que a outra | `[voz] por_pessoa = true`, idem (precisa do `vozes.json`, do comando `vozes`) |
| Voz só num lado do fone | `[voz] juntar_lados = true`, idem |
| O episódio já veio com música por baixo | `[voz] tirar_musica = true`, idem. Fica só a voz; ouça o resultado antes de aprovar |
| Faixa sem crédito | Não use. A biblioteca (`esteira musicas baixar`) traz o crédito, que vai exato para os textos |

Em fala tensa ou emocionada, menos música é melhor. Se ela disputa a atenção com a voz, está alta.
