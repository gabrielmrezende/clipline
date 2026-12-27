---
description: Muda um corte já montado (trecho, imagem, música, textos, legenda ou enquadramento).
argument-hint: "<pasta do episódio> <número do corte> <o que mudar>"
---

Mude o corte: $ARGUMENTS

1. Trecho, música, imagens e textos: `esteira refazer "<pasta>" --numero N "<o que o dono disse>"` (skill `editar-video`).
2. Legenda, nomes e volume da voz: skill `legenda-e-som`. Enquadramento: "Corrigir um corte" em `docs/operacao.md`.
3. Se o `refazer` recusar porque o corte já foi mexido ou aprovado, diga ao dono que o mesmo pedido funciona no painel, em
   **Refazer**. Remontar com `--forcar` só ele roda: dê o comando exato.
4. Se a correção vale para os próximos cortes, proponha a regra para `../Contexto/` e espere a aprovação.
