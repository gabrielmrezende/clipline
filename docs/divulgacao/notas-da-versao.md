# Notas da primeira versão

**Qual número?** O `pyproject.toml`, o `CITATION.cff` e os plugins dizem **0.3.0**. Mas o `CHANGELOG.md` já tem uma seção
0.3.0, de 15/11/2026, e tudo o que este texto conta (`fazer`, o painel novo, as skills) está em *Não lançado*, acima dela.
Publicar como 0.3.0 contradiz o próprio histórico. O caminho limpo: fechar *Não lançado* como **0.4.0**, trocar o número nos
quatro lugares e criar a tag `v0.4.0`. O número só aparece no título; o texto serve aos dois casos.

Título da versão:

```text
Clipline 0.4.0: from a podcast link to finished clips
```

Texto (o GitHub mostra em Markdown; o inglês vem primeiro porque é o que a maioria lê):

```markdown
The first public release. Paste the link of a podcast or an interview into Claude Code or Codex, and get vertical clips
ready to post, with the speaker in frame, captions, music, photos and post texts.

**What is in it**

- One command, `clipline fazer <link>`, from the link to the finished clips. If it stops, running it again continues from
  the same place.
- A check of every finished clip: sound level, black or frozen picture, face, captions, sentence ends, lost words and
  credits. It repairs what it can and lists the rest with the second it happens.
- A panel in the browser, on the computer or on the phone over the same Wi-Fi, to watch, approve, download, or ask for a
  change in plain words. In English and Portuguese.
- Nine skills for Claude Code and Codex, from one source, and an MCP server.
- Settings per channel: name, language, clip length, captions, end screens.

**What to know before you install**

- It needs Claude Code or Codex on your computer. It does not run in the ordinary website chats.
- Tested on Windows and Linux. The macOS installer exists, but nobody has run it on a real Mac yet.
- Without an NVIDIA card, transcribing a long episode can take hours.
- Captions work in Latin, Cyrillic and Greek letters only.
- Nothing is published, paid for or deleted without your yes. Use only videos you have the right to edit.

Start here: https://github.com/gabrielmrezende/clipline#make-your-first-clip

Found a bad clip? Tell us which one and which second:
https://github.com/gabrielmrezende/clipline/issues/new?template=corte-ruim.yml

---

**Em português.** A primeira versão pública. Cole o link de um podcast ou de uma entrevista no Claude Code ou no Codex e
receba cortes verticais prontos para postar, com quem fala no quadro, legenda, música, fotos e os textos do post. Cada corte
é conferido antes de você ver, e nada é publicado sem você mandar. Funciona no Windows e no Linux; no macOS ainda é
experimental. Comece por aqui:
https://github.com/gabrielmrezende/clipline/blob/master/README.pt-BR.md
```

Se os ramos abaixo já tiverem entrado, acrescente a linha em *What is in it*:

| Ramo | Linha |
|---|---|
| `feat/quadro-cheio` | `- The speaker can fill the whole vertical frame.` |
| `feat/legenda-e-gancho` | `- Three more caption styles and an optional hook on screen.` |
| `feat/som-e-ritmo` | `- Telling voices apart without an account or a token.` |
| `feat/imagens-certas` | `- Photos from more free archives, and no photo when none fits.` |
| `feat/instalar-sem-travar` | `- The installer also brings ffmpeg, the models and the music.` |
| `feat/olhar-o-corte` | `- Your agent looks at each finished clip and removes a picture that does not match.` |

## Quem já usava

Esta versão muda um padrão: sem `clipline.toml`, o Clipline não assume mais a identidade de nenhum canal. Quem usava os
valores antigos precisa gravar o arquivo antes de montar ou publicar. O `CHANGELOG.md` traz as linhas prontas; ponha um link
para ele no fim das notas.
