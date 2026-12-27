# Notas da versão 0.4.0

O texto publicado em [Releases](https://github.com/gabrielmrezende/clipline/releases). É a primeira versão com tag: o que havia antes está
no [CHANGELOG](../../CHANGELOG.md).

Título:

```text
Clipline 0.4.0: clips from a podcast link, and short videos from your own files
```

Texto (o inglês vem primeiro porque é o que a maioria lê):

```markdown
The first public release. Give Claude Code or Codex the link of a podcast or an interview and get vertical clips ready to post, with
the speaker in frame, captions, music, photos and post texts. Or give it your own photos, videos or text, and Clipline Studio edits a
short video on a timeline you can change.

![Four vertical videos made with Clipline Studio from still photos and text](https://raw.githubusercontent.com/gabrielmrezende/clipline/v0.4.0/docs/midia/estudio.en.webp)

**Clips from a long recording**

- One command, `clipline fazer <link>`, from the link to the finished clips. If it stops, running it again continues from the same place.
- Every finished clip is checked: sound level, black or frozen picture, face, captions, sentence ends, lost words and credits. Clipline
  repairs what it can and lists the rest with the second it happens.
- A panel in the browser to watch, approve, download, or ask for a change in plain words, on the computer or on the phone.
- A folder per clip ready to post by hand, a kit for the full episode, and search by what was said.

**Clipline Studio, new**

- Ten Skills: talking video, clips, product showcase, creator-style ad, cinematic montage, faceless narration, kinetic typography, split
  screen, story, and before and after. Each has ready styles, and the panel shows a real frame of each one.
- Every decision says its reason. What you change stays when a new proposal is made.
- Eight natural narration voices made on your computer, in Portuguese, English, Spanish and French.
- Your own styles, fonts and Skills, saved outside the repository.

**For agents**

- Ten skills for Claude Code and Codex, from one source, a guard against publishing, spending and deleting, and an MCP server.

**Before you install**

- It needs Claude Code or Codex on your computer. It does not run in the ordinary website chats.
- The Studio is new. It has been rendered with still photos and text, but not yet with real video footage, and the full automated test
  suite has not been run since the last changes of this version. If something breaks, please tell us.
- It runs on Windows and Linux. The macOS installer exists, but nobody has run it on a real Mac yet.
- Without an NVIDIA card, transcribing a long episode can take hours, and narration uses a voice that sounds artificial.
- Captions work in Latin, Cyrillic and Greek letters only.
- Nothing is published, paid for or deleted without your yes. Use only videos you have the right to edit.

[Make your first clip](https://github.com/gabrielmrezende/clipline#make-your-first-clip) ·
[Everything that changed](https://github.com/gabrielmrezende/clipline/blob/v0.4.0/CHANGELOG.md) ·
[Report a bad clip](https://github.com/gabrielmrezende/clipline/issues/new?template=corte-ruim.yml)

---

**Em português.** A primeira versão pública. Cole o link de um podcast ou de uma entrevista no Claude Code ou no Codex e receba cortes
verticais prontos para postar, com quem fala no quadro, legenda, música, fotos e os textos do post. Ou mande as suas fotos, vídeos ou
texto, e o Clipline Estúdio monta um vídeo curto numa linha do tempo que você pode mudar, com dez Skills e oito vozes naturais feitas no
seu computador. Nada é publicado sem você mandar.

O Estúdio é novo: já montou vídeos com fotos paradas e texto, mas ainda não com gravação de verdade, e a suíte inteira de testes não rodou
depois das últimas mudanças desta versão.

[Comece por aqui](https://github.com/gabrielmrezende/clipline/blob/master/README.pt-BR.md)
```

## Quem já usava

Esta versão muda um padrão: sem `clipline.toml`, o Clipline não assume mais a identidade de nenhum canal. Quem usava os valores antigos
precisa gravar o arquivo antes de montar ou publicar. O [CHANGELOG](../../CHANGELOG.md) traz as linhas prontas.
