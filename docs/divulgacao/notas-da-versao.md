# Notas da versão 0.5.0

O texto publicado em [Releases](https://github.com/gabrielmrezende/clipline/releases). A lista completa está no
[CHANGELOG](../../CHANGELOG.md).

Título:

```text
Clipline 0.5.0: vertical, horizontal, square and 4:5
```

Texto (o inglês vem primeiro porque é o que a maioria lê):

```markdown
Clips are no longer only vertical. Clipline now makes 9:16, 16:9, 1:1 and 4:5 videos, each with its own framing, captions and safe areas.

![The same two projects in 16:9, 1:1, 4:5 and 9:16](https://raw.githubusercontent.com/gabrielmrezende/clipline/v0.5.0/docs/midia/formatos.en.webp)

**Clips from a long recording**

- `clipline fazer <link> --formato 16:9`, or pick the shape in the panel. `refazer --formato 1:1` changes a finished clip.
- In 16:9 the recording fills the screen and the frame moves closer to whoever is talking. Two separate pictures go side by side.
- The shape stays with the clip: checks, covers, post texts and publishing use the right size. A 16:9 clip goes to YouTube as a normal
  video, not as a Short.
- Fixed: in some clips the picture ran slightly ahead of the captions, 0.37 s at the end of a 90-second clip. Render an old clip again to fix it.

**Clipline Studio**

- Its own layout for each shape in every Skill.
- Tuned on real footage: pauses are found by voice instead of volume, captions stay off faces and off text already in the picture, and two
  people who do not fit together are stacked.

**Claude Code and Codex**

- Both are found even when their command is not on the PATH, and `clipline mcp --configuracao codex` prints the ready block for Codex.

**If you already use it**

- Nothing changes unless you pick another shape: without the setting, clips stay 9:16.
- Studio projects made in 0.4.0 with talking video, split screen or creator ad show as out of date and get a new proposal if you open them
  from the command line. Finished videos do not change.
- If you use the watcher (`vigiar`) and Claude Code or Codex was not on your PATH, it can now pick clips with your account. To keep picking in the
  chat, set `motor = "sessao"` in `[automatico]`.

**What was not tested**

- The automated test suite has not been run since these changes. The videos were rendered and looked at in still frames, not listened to.
- Nobody has yet made a clip from start to end with the agent in the new shapes, and nothing was published to a social network.
- The macOS installer exists, but nobody has run it on a real Mac. If something breaks, please tell us.

[Make your first clip](https://github.com/gabrielmrezende/clipline#make-your-first-clip) ·
[Everything that changed](https://github.com/gabrielmrezende/clipline/blob/v0.5.0/CHANGELOG.md) ·
[Report a bad clip](https://github.com/gabrielmrezende/clipline/issues/new?template=corte-ruim.yml)

---

**Em português.** Os cortes não são mais só em pé. O Clipline agora faz vídeo 9:16, 16:9, 1:1 e 4:5, cada um com o próprio enquadramento,
legenda e área segura. Escolha no painel ou use `--formato 16:9`. No Estúdio, cada Skill tem uma composição para cada formato e foi ajustada
com gravação de verdade. Quem já usa não precisa mudar nada: sem escolher, o corte continua em pé.

A suíte de testes não rodou depois destas mudanças. Os vídeos foram montados e olhados em quadros parados, mas não ouvidos.

[Comece por aqui](https://github.com/gabrielmrezende/clipline/blob/master/README.pt-BR.md)
```
