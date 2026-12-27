---
name: gancho-e-ritmo
description: Fixes a weak opening or a slow clip, choosing where it starts, which pauses and repetitions go, and when the screen changes. Melhora a abertura e o ritmo de um corte. Use when the user says "the intro is boring", "this clip drags", "better hook", "o começo está fraco", "está lento", "está arrastado", "melhora o gancho", or when a clip scores low on hook.
---

# Gancho e ritmo

Num corte de entrevista ninguém escreve o gancho: ele **já foi dito**. O trabalho é achar a frase e começar nela.

## Abertura

1. Leia o trecho e os 30 s antes e depois: `esteira trecho "<pasta>" --de A --ate B`.
2. Procure, dentro do corte, a frase que mais prende. Os tipos e as armadilhas estão em
   [references/ganchos.md](references/ganchos.md).
3. **Leia só as três primeiras palavras.** Se elas não dizem nada ("Então, eu acho"), comece mais adiante.
4. Confira que a frase se entende sozinha: sem "isso", "ele" ou "como eu falei" que ninguém apresentou.
5. Refaça: `esteira refazer "<pasta>" --numero N --inicio <segundo>`. A ponta encaixa na frase inteira.

Não corte o contexto que muda o sentido. Se a frase forte só é honesta com a ressalva de antes, a ressalva fica.

## Ritmo

Frase que não faz falta sai com `esteira refazer "<pasta>" --numero N --tirar "a frase como foi dita"`. Leia a emenda que o
comando mostra; se o sentido mudou, `--devolver` traz a frase de volta.

A esteira já tira silêncio, hesitação e repetição, e lista tudo em `edicoes.md`. O que sobra para julgar está em
[references/ritmo.md](references/ritmo.md): recomeço, frase dita duas vezes, pergunta longa do entrevistador.

`esteira conferir-corte "<pasta>" --numero N` mede o resto: quando a fala começa, quantas palavras há em 3 s, a maior
pausa e o maior tempo sem nada mudar na tela. Com o `aprender-estilo` rodado, esse limite é o do próprio canal.

- Plano parado por muito tempo: uma imagem naquele ponto (skill `momentos-de-imagem`), não um zoom à toa.
- Diálogo rápido entre duas pessoas: `[enquadramento] tela_dividida = true`, que o dono liga no `clipline.toml`.
- Fala emocionada ou resposta difícil: a pausa **é** o conteúdo. Deixe.
