---
name: conferir-corte
description: Checks a finished clip before anyone sees it (format, loudness, black frames, face, captions, sentence boundaries, credits) and says how to fix each problem. Confere um corte pronto e diz como consertar. Use when the user says "check this clip", "is it ready to post?", "confere esse corte", "está pronto para postar?", "o vídeo ficou bom?", or before showing a clip you just made.
---

# Conferir o corte

```
esteira conferir-corte "<pasta do episódio>" --numero 3
```

O `fazer` já roda isto em cada corte e conserta o que sabe. Use a skill para conferir de novo ou explicar um aviso.

1. **Rode o comando.** Cada linha traz o problema, o segundo e o conserto.
2. **Abra `trabalho/conferencia.jpg`** e olhe os oito quadros: a imagem combina com a fala daquele momento? O rosto está
   bem enquadrado? A legenda se lê? Isso o número não vê.
3. **Leia a primeira frase da legenda.** Ela prende? Se não, skill `gancho-e-ritmo`.
4. **Leia o corte inteiro no `trabalho/legenda.srt`.** Ele diz o mesmo que a pessoa disse no episódio? Na dúvida, compare
   com `esteira trecho`, 30 s antes e 30 s depois.

## Responder

- Falhou: o que é, em que segundo, e o conserto. Se o conserto é `refazer`, faça; se é decisão do dono, diga qual.
- Passou: diga que passou e cite os avisos, se houver. **Não conferido não é aprovado**: diga o que não deu para medir.
- Quem aprova é o dono, no painel. Você nunca diz que publicou nem marca um corte como aprovado.

Limites e números: `docs/conferencia.md`.
