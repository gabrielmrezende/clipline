---
name: legenda-e-som
description: Fixes captions (style, position, misspelled names) and sound (music, volume, uneven voice) of a clip. Corrige legenda, nomes próprios, música e volume de um corte. Use when the user says "the captions are wrong", "captions are covered", "music is too loud", "legenda errada", "escreveu o nome errado", "a legenda está atrás do texto", "música alta", "não dá para ouvir", "legenda palavra por palavra".
---

# Legenda e som

Primeiro meça: `esteira conferir-corte "<pasta>" --numero N`. Ele diz se a legenda cobre rosto ou some atrás do
aplicativo, se a voz está baixa e o que não se ouve.

## Legenda

| Problema | Conserto |
|---|---|
| Nome próprio errado | Escreva a forma certa em `../Contexto/glossario.md`: vale para as próximas transcrições. No corte pronto, corrija o texto no painel, em Edição avançada |
| Palavra errada num corte | Painel, Edição avançada, Legenda. Só o texto muda; os tempos ficam |
| Atrás do nome da conta e do texto do post | `[legenda] altura = 1250` no `clipline.toml` (quem aplica é o dono) |
| Quer a palavra falada acesa | `[legenda] estilo = "palavra"`, idem |

A legenda diz o que a pessoa disse. Não melhore a frase, não troque palavrão, não complete o que ficou no ar.

## Som

| Problema | Conserto |
|---|---|
| Música alta | `esteira refazer "<pasta>" --numero N --volume -24` (mais negativo, mais baixo) |
| Música não combina | `--clima leve`, `tenso`, `inspirador` ou `reflexivo` |
| Voz baixa ou volumes diferentes entre cortes | `[voz] normalizar = true` no `clipline.toml` |
| Faixa sem crédito | Não use. A biblioteca (`esteira musicas baixar`) traz o crédito, que vai exato para os textos |

Em fala tensa ou emocionada, menos música é melhor. Se ela disputa a atenção com a voz, está alta.
