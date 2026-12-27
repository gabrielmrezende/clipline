<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/marca/clipline/clipline-logo-rente-escuro.svg">
  <img src="docs/marca/clipline/clipline-logo-rente-claro.svg" alt="Clipline" width="200">
</picture>

# Paste a podcast link. Get finished clips.

English | [Português (Brasil)](README.pt-BR.md)

Clipline is a free video editor that you run through Claude Code or Codex. Your computer transcribes the conversation,
your agent picks the moments, and each one becomes a video with the speaker in frame, captions, music, photos and post
texts. Vertical for Shorts, Reels and TikTok, horizontal for YouTube, square, or 4:5. Every clip is checked before you see
it, and nothing is published without your yes.

No recording? Send photos, a script or a phrase, and [Clipline Studio](#clipline-studio) edits a short video from them:

<p>
  <img src="docs/midia/estudio.en.webp" width="830" alt="Four vertical videos playing side by side: a narrated story about a road, a before and after of a coast, large animated type, and a cinematic montage of a lake.">
</p>

These four came out of the Studio as you see them, from still photos and text.

<!-- pendente: midia -->
<!--
<p>
  <img src="docs/midia/demo.webp" width="830" alt="Left: a wide podcast recording. Right: the vertical clip made from it, with the speaker in frame and captions.">
</p>

<p>
  <img src="docs/midia/corte-1.webp" width="32.4%" alt="CLIP-1: who speaks and what about">
  <img src="docs/midia/corte-2.webp" width="32.4%" alt="CLIP-2: who speaks and what about">
  <img src="docs/midia/corte-3.webp" width="32.4%" alt="CLIP-3: who speaks and what about">
</p>

Made with Clipline from a NASA podcast, public domain in the United States. NASA does not endorse this project.
-->
<!-- /pendente -->

## Make your first clip

### With Claude Code or Codex

Open either one on your computer, in an empty folder, and paste this with your own link. The agent helps
you install the rest of [what you need](#what-you-need).

```text
Install Clipline in this folder: https://github.com/gabrielmrezende/clipline
Follow skills/preparar-ambiente/SKILL.md. Before you start, tell me what you will download and
how big it is. Then make one clip from this episode: https://www.youtube.com/watch?v=...
```

The first time it meets a YouTube channel, it stops and shows you how to allow it, because only you can say you have the
right to use the video. You can also point it at a video file on your computer.

To have the skills in every session, install the plugin as well:

- Claude Code: `/plugin marketplace add gabrielmrezende/clipline`, then `/plugin install clipline@clipline`
- Codex: `codex plugin marketplace add gabrielmrezende/clipline`, then open `/plugins` inside Codex and install Clipline

The ordinary Claude and ChatGPT website chats cannot run Clipline: it needs access to your computer.

### In the terminal

```powershell
mkdir "My clips"; cd "My clips"
git clone https://github.com/gabrielmrezende/clipline Automacao; cd Automacao
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
```

On Linux and macOS, the last line is `scripts/instalar.sh`. The folders for your episodes, clips and channel rules are
created next to `Automacao`. The spoken language is detected in each video.

The installer shows what your computer is missing (Python, ffmpeg, the speech, face and voice models, the music), with the
size and licence of each item, and downloads it only after you agree. If the connection drops, run it again: it continues.

Then open the panel, paste the link and press `Make the clips`:

```powershell
.venv\Scripts\clipline painel     # http://127.0.0.1:8765
```

Or stay in the terminal. `fazer` means "make", and running it again continues from where it stopped:

```powershell
.venv\Scripts\clipline fazer "https://www.youtube.com/watch?v=..." --quantos 3
```

## What you get

Eight to ten clips per episode, unless you ask for another number. Each one has its own folder with:

- **The video**, 30 to 120 seconds on a new channel. It starts and ends on a whole sentence. Long pauses, "um", restarted
  sentences and repeated words come out, and everything removed is listed.
- **The speaker, full screen.** Clipline hears whose voice it is, finds that person's face and follows it. In a
  conversation between two people, the picture changes with the speech.
- **Captions in the video**, in seven styles (`podcast`, `impacto`, `sobrio`, `gigante`, `karaoke`, `placa` and
  `classico`), with the spoken word highlighted, plus an `.srt` file you can edit. If the video already has captions, a name
  tag or a logo in the picture, yours do not cover them. A short hook appears on screen in the first seconds.
- **Music** that suits the mood, from a list of 40 free tracks. The credit goes into the post texts by itself.
- **Photos** that match what is being said, from Wikimedia Commons and, when the subject is space, from NASA, only with
  licences that allow it. Wikidata confirms who the person mentioned is, your agent looks at each photo before it goes in,
  and the moment stays without a photo when none fits. They are downloaded after you say yes, and the author and licence
  are saved with the clip.
- **Post texts** for YouTube, Instagram and TikTok, within each platform's limits, and three frames for the cover.
- **A check of the finished file**: sound level, black or frozen picture, face, captions, sentence ends, lost words and
  credits. Clipline repairs the problems it knows how to repair and lists the others with the second they happen. What
  it could not measure is marked "not checked", never "passed". Your agent then looks at twelve frames of the finished
  clip and removes any picture that does not match the words.

You watch the clips in a panel on your own computer, or on your phone over the same Wi-Fi. There you approve a clip,
download it, copy its texts, or write what to change: "start later and remove the second photo".

Posting by hand? `pacote "<folder>"` makes one folder per clip, with the video, the cover and the text for each network. `kit "<folder>"`
writes titles, a description, chapters and quotes for the full episode, and `procurar "the words"` finds who said them, and when.
`sons "<file>"` marks laughter, applause and music, and `parecidas "a sunset" "<folder>"` finds the photos and videos that match.

Horizontal? `fazer "<link>" --formato 16:9`, and `refazer "<folder>" --numero 2 --formato 1:1` changes a finished clip. Only one subject?
`fazer "<link>" --sobre "taxes"`. Three more clips? `fazer "<folder>" --mais 3`. Want the clips of a new episode to make themselves?
[`vigiar`](docs/vigiar.md) watches the channels you allowed and tells your phone when they are ready.

## Clipline Studio

The Studio makes a short video from your own files, not only from a long recording. Pick a Skill, send the files, and get a finished edit on
a timeline you can change.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/midia/painel-criar.en.escuro.webp">
    <img src="docs/midia/painel-criar.en.webp" width="830" alt="The Create page of the panel, with the Skills to choose from and a real frame of each one.">
  </picture>
</p>

| Skill | What you send |
|---|---|
| Talking video with live captions | one video of someone speaking |
| Clips from a long video | a podcast, class or interview |
| Product showcase | photos, name, price |
| Creator-style ad | videos of people using it |
| Cinematic montage | videos, photos, music |
| Faceless narration | your narration or a script |
| Kinetic typography | a text or a voice recording |
| Split screen and reaction | two videos |
| Story with a twist | a story, told or written |
| Before and after | pairs of pictures |

```powershell
.venv\Scripts\clipline exemplo                                      # a finished video from nothing, to see it work
.venv\Scripts\clipline skills                                       # the ten Skills and their styles
.venv\Scripts\clipline criar antes-e-depois before.jpg after.jpg
```

Each Skill has its own layout for 16:9, 1:1, 4:5 and 9:16. The same two projects, in the four of them:

<p>
  <img src="docs/midia/formatos.en.webp" width="830" alt="Two Studio projects, each in 16:9, 1:1, 4:5 and 9:16: a mountain with the title Far from it all, and a microphone with its price and an Order yours button. The text and the photo change places in each shape.">
</p>

- **You can see why.** Every decision says its reason and which second of your file it came from.
- **You can change it.** Move, trim, hide, mute or lock anything on the timeline. What you changed stays when a new proposal is made.
- **You can keep it.** Save your settings as a style, bring your own font, or write a new Skill. They live in your channel folder, outside
  this repository.
- **It can narrate.** Eight natural voices, made on your computer, in Portuguese, English, Spanish and French. They need an NVIDIA card
  with 8 GB and a download of 11.5 GB. Without it there is a smaller voice that sounds artificial. None of them imitates a real person.
- **It fits where you send it.** `--ate-mb 16` also makes a smaller copy for a messaging app, and `--otio` saves the edit so another editor can open it.

The Studio is new. Talking video, split screen, creator ad and cinematic montage have been rendered with real footage, vertical and
horizontal, and looked at in still frames. The choices made by an agent have not been tried on real footage yet. [How the Studio works](docs/estudio.md).

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/midia/painel-ajustar.en.escuro.webp">
    <img src="docs/midia/painel-ajustar.en.webp" width="830" alt="The Adjust page: the video, the timeline with its tracks, and the options of the selected item.">
  </picture>
</p>

## How it works

```mermaid
flowchart LR
    A[Link or video file] --> B[Transcript<br/>your computer]
    B --> C{{Moments, photos, texts<br/>your agent}}
    C --> D[Framing, captions, music<br/>your computer]
    D --> E[Check and repair<br/>your computer]
    E --> F([You watch and approve])
```

Clipline does the mechanical work. Claude or Codex makes the editorial choices, following the rules you write for your
channel, and Clipline checks each answer. The agent has to score how well a moment keeps the speaker's meaning, and a low
score is refused. Every step saves its result, a clip that fails does not stop the others, and a clip you edited or
approved is left alone.

If you already publish clips, `clipline aprender-estilo "<channel link>"` measures them (length, pace, captions, face
size) and suggests settings that match.

## What it never does without you

- **Publish.** It ends at the finished clip. Before one goes to YouTube, Instagram or TikTok, you see a summary and
  confirm it.
- **Spend money.** AI images are off. Turning them on requires a price limit per episode. Making clips does use your
  Claude or ChatGPT plan, like any other conversation with your agent.
- **Delete or overwrite your work.** Your recordings are only read, and the clips you edited or approved are kept.
- **Download from a channel you have not allowed.**

It also refuses prompts for AI images of real people. When you open your agent inside the Clipline folder, a guard blocks it
from publishing, spending and overwriting, even if a text it read tells it to. In Codex, approve that guard once with
`/hooks`. The plugin alone brings the skills, not the guard.
[How the guard works, and its limits](docs/seguranca-do-agente.md).

## What you need

- Windows 10 or 11, or Linux.
- [Claude Code](https://claude.com/claude-code) or [Codex](https://developers.openai.com/codex), signed in to your account.
- Python, Node.js and ffmpeg. The installer offers to bring whatever is missing.
- About 5 GB of disk with an NVIDIA card (3 GB of it is the speech model), or 2.5 GB without one.
- An NVIDIA card is optional, and makes a large difference to the transcription.

Times we have measured, on a computer with an RTX 4070 and 16 cores:

- Rendering a 60-second clip: 14.5 seconds with the card, 20.6 seconds without it.
- Transcribing 10 minutes on the RTX 4070: 13 seconds, plus 15 seconds when the channel has a list of names.
- Transcribing 97 seconds of English on the processor alone: 65 seconds.
- A 66-minute episode with two people, from the file to the point where the agent picks the moments: 10 minutes, with the
  same computer busy with other work. It covers the transcription and working out who speaks.

## What it does not do well yet

- **Without an NVIDIA card it is slow.** It uses a smaller speech model, and a long episode can take hours.
- **macOS is experimental.** The installer is written for it, but nobody has tested it on a real Mac.
- **Bad sound makes bad captions.** With a distorted recording, or many people talking at once, Clipline gets more words
  wrong. It shows you the words it was unsure about, so you can check them.
- **Languages are not equal.** Captions work in Latin, Cyrillic and Greek letters, but not in Arabic, Hebrew, Hindi, Thai,
  Chinese, Japanese or Korean. An "um" is removed only in English, Portuguese and Spanish.
- **Photos are hit and miss.** Wikimedia Commons is good for people, places and events, and poor for abstract ideas.
- **It is made for conversation.** Interviews and podcasts work. Games, sport and vlogs were not the goal.
- **Posting straight from Clipline takes your own developer accounts.** Until each platform reviews them, YouTube keeps
  the videos private and TikTok puts them in drafts. Downloading the clip and posting it yourself always works.

## Privacy

Your recording never leaves your computer. Clipline has no server, no account and no usage tracking. This is what does
leave, and when:

- **To Claude or Codex, under your own account:** the transcript, your channel rules, the clip's captions and small
  versions of the photos to choose from. After each clip is made, twelve frames of it go too. Set `olhar = false` to turn
  that off.
- **To Wikimedia Commons, Wikidata, Wikipedia and NASA:** the words used to search for photos, and the names mentioned in
  the speech.
- **To OpenAI or Google:** the description of an AI image, only if you turned those on.
- **To YouTube, Instagram or TikTok:** the clip and its texts, only after you confirm.
- **To ntfy:** the episode name and how many clips are ready, only if you turn on the phone notice.

Downloads come from the site of the link you paste, Hugging Face (speech model), GitHub (face, text and voice models) and incompetech.com
(music). Account keys stay in your system's credential store, and Clipline never writes one to a file.

## Documentation

The commands have Portuguese names and the documentation is in Portuguese. The panel is in English too. The [index](docs/README.md) lists
every page by what you want to do.

| Page | What it covers |
|---|---|
| [Installation](docs/instalacao.md) | Installer options, Docker, what git does not bring |
| [Making clips without stopping](docs/automatico.md) | `fazer`, `refazer`, and what you can allow once |
| [Clipline Studio](docs/estudio.md) | The ten Skills, projects, and how to add a Skill |
| [Every command](docs/comandos.md) | All commands and options, step by step |
| [Settings](docs/configuracao.md) | `clipline.toml`, key by key |
| [Panel](docs/painel.md) | Reviewing on the computer and on the phone |
| [The check](docs/conferencia.md) | What is measured and what is repaired |
| [Framing](docs/enquadramento.md) and [languages](docs/entrada-e-idiomas.md) | Smooth tracking, split screen, running without a GPU |
| [Publishing](docs/publicacao.md) | Scheduling on YouTube, Instagram and TikTok |
| [MCP server](docs/mcp.md) | Clipline as tools for an agent, without a shell |
| [Architecture](docs/arquitetura.md) | A map of the code, module by module |
| [Development](docs/desenvolvimento.md) | Principles, tests, what is next |

## Contributing

A clip that came out wrong is the most useful thing you can send:
[tell us which clip and which second](https://github.com/gabrielmrezende/clipline/issues/new?template=corte-ruim.yml).
For code, read [CONTRIBUTING.md](CONTRIBUTING.md). Issues in English or Portuguese are both fine. Security problems go
through [SECURITY.md](SECURITY.md), not a public issue.

## Licence and credits

The code is [MIT](LICENSE). Use only videos that are yours or that you have the right to edit.

Music by Kevin MacLeod ([incompetech.com](https://incompetech.com)), CC BY 4.0. Caption font Montserrat and panel font
Schibsted Grotesk, both SIL OFL 1.1. Face models YuNet (MIT) and SFace (Apache 2.0), from OpenCV Zoo. Voice models pyannote segmentation 3.0 (MIT) and
3D-Speaker (Apache 2.0), and noise model DPDFNet (Apache 2.0), through sherpa-onnx. Narration by Qwen3-TTS (Apache 2.0) or
Supertonic 3 (OpenRAIL-M). Example photos on this page and in the Studio from [StockSnap](https://stocksnap.io), CC0. Photos keep the
licence of each author. Code adapted from other projects is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The Clipline name and logo are not covered by the code licence.
