---
name: textos-e-calendario
description: Writes the title, description and captions of each clip for YouTube Shorts, Instagram and TikTok, plus the posting calendar. Escreve os textos das redes (post.md) e o calendário do episódio (etapa 9 do clipline). Use when the user says "write the post", "title and description", "when should I post", "escreve a legenda do post", "faz o título", "monta o calendário".
---

# Textos e calendário

No automático (`fazer`), a esteira pergunta só os textos e monta o arquivo. Esta skill é para escrever ou corrigir à mão.

## post.md

Para cada corte, leia: o título, `trabalho/legenda.srt`, a seção dele no `candidatos.md`,
`../Contexto/redes-e-publicacao.md` e o crédito da música (`credito` em `trabalho/montagem.json`). Com muitos cortes e
subagentes disponíveis, um por corte, em paralelo.

Escreva como manda [references/textos.md](references/textos.md): é o mesmo guia do automático.

Formato exato (o painel e o `publicar` leem por estas seções):

```markdown
# Textos do corte

## YouTube
Título: <até 100 caracteres, sem < nem >, uma linha>

Descrição:
<texto>

<crédito da música, exato>

## Instagram
<até 2.200 caracteres e até 5 hashtags; termina com o crédito da música>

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
- Corte em 16:9 (`visual.formato` no `montagem.json`): no YouTube é um vídeo comum. Não o chame de Short nem ponha `#Shorts`.
- Nenhuma linha dos textos começa com `## `.
- O crédito da música é copiado como está em `montagem.json`. Aqui é você quem escreve; no automático, a esteira põe.
- Sem aviso de IA: ele entra na publicação, a partir do vídeo aprovado. O `agendar` e o painel cobram.
- Crédito de foto: a esteira põe sozinha no `post.md` do automático. No que você escreve, rode `esteira validar` depois
  de montar e copie a linha que ele pedir (autor, licença e link) no fim dos três textos.
- Depois de gravar, rode `esteira validar "<pasta>"`. Ele diz o que está entre aspas e não foi dito, e o que vale rever.

## O episódio inteiro e a postagem à mão

- `esteira kit "<pasta>"`: títulos, descrição, capítulos, frases para citar e carrossel do episódio, em `kit-do-episodio.md`.
- `esteira pacote "<pasta>"`: uma pasta por corte, com o vídeo, a capa e o texto de cada rede, para quem posta pelo celular.
- `esteira procurar "a frase"`: em que episódio e segundo ela foi dita. Use antes de citar um episódio antigo.

## calendario.md

Siga `docs/operacao.md`, etapa 9: TikTok e Shorts com todos os cortes (1 a 2 por dia), Instagram só com
`instagram: true`, tudo antes do próximo episódio, começando pelos cortes mais amplos. Diga de onde vêm as
métricas, se usar alguma, e nunca afirme que um horário é garantidamente o melhor.

Grave a data de cada corte no campo `data` do `aprovados.json` e rode `esteira validar "<pasta>"`.
