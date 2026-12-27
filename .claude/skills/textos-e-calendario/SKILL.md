---
name: textos-e-calendario
description: Writes the title, description and captions of each clip for YouTube Shorts, Instagram and TikTok, plus the posting calendar. Escreve os textos das redes (post.md) e o calendário do episódio (etapa 9 do clipline). Use when the user says "write the post", "title and description", "when should I post", "escreve a legenda do post", "faz o título", "monta o calendário".
---

# Textos e calendário

## post.md

Um subagente por corte, em paralelo. Cada um recebe: título do corte, `trabalho/legenda.srt`, a seção do
`candidatos.md` desse corte, `../Contexto/redes-e-publicacao.md` e o crédito da música (`credito` em
`trabalho/montagem.json`).

Formato exato (o painel e o `publicar` leem por estas seções):

```markdown
# Textos do corte

## YouTube
Título: <até 100 caracteres, sem < nem >, uma linha>

Descrição:
<texto>

<crédito da música, exato>

## Instagram
<até 2.200 caracteres e até 30 hashtags; termina com o crédito da música>

## TikTok
<até 2.200 caracteres; termina com o crédito da música>

## Música
Faixa: <título>
Crédito: <crédito exato>

## Publicação sugerida
<redes e data>
```

- Opcional, só se `../Contexto/redes-e-publicacao.md` pedir: na seção `## YouTube`, entre `Título:` e
  `Descrição:`, as linhas `Tags: a, b, c` (até 500 caracteres no total) e `Playlist: <ID ou link>`. Não escreva
  `Miniatura:`: a imagem é escolha do dono. Formato e limites em `docs/publicacao.md`.
- Nenhuma linha dos textos começa com `## `.
- Sem aviso de IA e sem crédito de foto: os dois entram na publicação, a partir do vídeo aprovado. O `agendar`
  e o painel cobram o que faltar.
- Não prometa o que o corte não mostra. Título em forma de pergunta funciona bem, mas não é regra.

## calendario.md

Siga `docs/operacao.md`, etapa 9: TikTok e Shorts com todos os cortes (1 a 2 por dia), Instagram só com
`instagram: true`, tudo antes do próximo episódio, começando pelos cortes mais amplos. Diga de onde vêm as
métricas, se usar alguma, e nunca afirme que um horário é garantidamente o melhor.

Grave a data de cada corte no campo `data` do `aprovados.json` e rode `esteira validar "<pasta>"`.
