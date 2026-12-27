<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/marca/clipline/clipline-logo-rente-escuro.svg">
  <img src="docs/marca/clipline/clipline-logo-rente-claro.svg" alt="Clipline" width="200">
</picture>

# Paste a podcast link. Get finished vertical clips.

English | [Português (Brasil)](README.pt-BR.md)

Clipline is a free video editor that you run through Claude Code or Codex. Your computer transcribes the conversation,
your agent picks the moments, and each one becomes a 1080x1920 video with the speaker in frame, captions, music, photos
and post texts. Every clip is checked before you see it, and nothing is published without your yes.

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

<!-- pendente: feat/instalar-sem-travar -->
<!-- In the block below, delete ", so run this before the installer:" and the line after it: the installer asks for the language. -->
<!-- /pendente -->

```text
Install Clipline in this folder: https://github.com/gabrielmrezende/clipline
Follow skills/preparar-ambiente/SKILL.md. Before you start, tell me what you will download and
how big it is. The people in my videos speak English, so run this before the installer:
python -m esteira init --sem-perguntas --idioma en
Then make one clip from this episode: https://www.youtube.com/watch?v=...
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
py -3.13 -m esteira init --sem-perguntas --idioma en
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
```

On Linux and macOS, the last two lines are `python3 -m esteira init --sem-perguntas --idioma en` and
`scripts/instalar.sh`. The folders for your episodes, clips and channel rules are created next to `Automacao`.

<!-- pendente: feat/instalar-sem-travar -->
<!-- Replace the paragraph below with: The installer shows what is missing (ffmpeg, the speech and face models, the music) with sizes and licences, and downloads it after you agree. -->
<!-- /pendente -->

The installer ends with a list of what is still missing. ffmpeg, two face models (38 MB), yt-dlp and the music come
separately: [the commands are here](docs/instalacao.md#o-que-o-git-não-traz).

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

- **The video**, 60 to 120 seconds by default. It starts and ends on a whole sentence. Long pauses, "um" and repeated
  words come out, and everything removed is listed. <!-- pendente: feat/instalar-sem-travar --><!--
  Change "60 to 120" to "30 to 120". --><!-- /pendente -->
- **The speaker in frame.** Clipline finds the faces, zooms in and follows whoever is on screen. <!-- pendente: feat/quadro-cheio --><!--
  The speaker can fill the whole vertical frame. --><!-- /pendente -->
- **Captions in the video**, plus an `.srt` file you can edit. The word being spoken can light up. <!-- pendente: feat/legenda-e-gancho --><!--
  There are three more caption styles (`impacto`, `caixa` and `limpa`), and a short hook can appear on screen in the first seconds. --><!-- /pendente -->
- **Music** that suits the mood, from a list of 40 free tracks. The credit goes into the post texts by itself.
- **Photos** that match what is being said, from Wikimedia Commons, only with licences that allow it. They are
  downloaded after you say yes, and the author and licence are saved with the clip. <!-- pendente: feat/imagens-certas --><!--
  Clipline also searches SOURCES, and leaves the moment without a photo when none of them fits. --><!-- /pendente -->
- **Post texts** for YouTube, Instagram and TikTok, within each platform's limits.
- **A check of the finished file**: sound level, black or frozen picture, face, captions, sentence ends, lost words and
  credits. Clipline repairs the problems it knows how to repair and lists the others with the second they happen. What
  it could not measure is marked "not checked", never "passed". <!-- pendente: feat/olhar-o-corte --><!--
  Your agent also looks at twelve frames of the finished clip and removes a picture that does not match the words. --><!-- /pendente -->

You watch the clips in a panel on your own computer, or on your phone over the same Wi-Fi. There you approve a clip,
download it, copy its texts, or write what to change: "start later and remove the second photo".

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
- Python 3.12 or 3.13, Node.js 22.12 or newer, and ffmpeg. <!-- pendente: feat/instalar-sem-travar --><!--
  Change to: Python, Node.js and ffmpeg, which the installer offers to bring if they are missing. --><!-- /pendente -->
- Disk space for the speech model: about 3 GB with an NVIDIA card, 1.5 GB without.
- An NVIDIA card is optional, and makes a large difference to the transcription.

Times we have measured, on a computer with an RTX 4070 and 16 cores:

- Rendering a 60-second clip: 14.5 seconds with the card, 20.6 seconds without it.
- Transcribing 97 seconds of English on the processor alone: 65 seconds.
<!-- TODO-MEDIR: uncomment each line when it has a real number.
- Installing everything on a new computer: TODO-MEDIR minutes, with an internet connection of TODO-MEDIR Mbps.
- A one-hour episode, from the link to TODO-MEDIR finished clips, with the card: TODO-MEDIR minutes.
- The same episode without the card: TODO-MEDIR hours.
-->
<!-- pendente: feat/transcricao-fiel -->
<!-- - Transcribing 10 minutes on the RTX 4070: 13 seconds, plus 15 seconds when the channel has a list of names. -->
<!-- /pendente -->

## What it does not do well yet

- **Without an NVIDIA card it is slow.** It uses a smaller speech model, and a long episode can take hours.
- **macOS is experimental.** The installer is written for it, but nobody has tested it on a real Mac.
- **The speaker does not fill the screen.** The picture sits in a band across the middle, over a blurred copy, with the
  captions below. <!-- pendente: feat/quadro-cheio --><!-- Delete this item. --><!-- /pendente -->
- **Telling voices apart takes a free Hugging Face account** and an extra install. Without it, the framing follows the
  face on screen, which in a wide shot may not be the person talking. <!-- pendente: feat/som-e-ritmo --><!-- Delete this item. --><!-- /pendente -->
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
  versions of the photos to choose from. If you ask the agent to look at a finished clip, it also sees frames from it. <!-- pendente: feat/olhar-o-corte --><!--
  After each clip is made, twelve frames of it go too. Set `olhar = false` to turn that off. --><!-- /pendente -->
- **To Wikimedia Commons:** the words used to search for photos. <!-- pendente: feat/imagens-certas --><!--
  The same words go to SOURCES. --><!-- /pendente -->
- **To OpenAI or Google:** the description of an AI image, only if you turned those on.
- **To YouTube, Instagram or TikTok:** the clip and its texts, only after you confirm.
<!-- pendente: feat/textos-e-capa -->
<!-- - **To Wikipedia:** names the transcription may have misheard, only if you turn on `corrigir_nomes`. -->
<!-- /pendente -->

Downloads come from the site of the link you paste, Hugging Face (speech model), GitHub (face models) and incompetech.com
(music). Account keys stay in your system's credential store, and Clipline never writes one to a file.

## Documentation

The commands have Portuguese names and the documentation is in Portuguese. The panel's main screens are in English too.

| Page | What it covers |
|---|---|
| [Installation](docs/instalacao.md) | Installer options, Docker, what git does not bring |
| [Making clips without stopping](docs/automatico.md) | `fazer`, `refazer`, and what you can allow once |
| [Every command](docs/comandos.md) | All commands and options, step by step |
| [Settings](docs/configuracao.md) | `clipline.toml`, key by key |
| [Panel](docs/painel.md) | Reviewing on the computer and on the phone |
| [The check](docs/conferencia.md) | What is measured and what is repaired |
| [Framing](docs/enquadramento.md) and [languages](docs/entrada-e-idiomas.md) | Smooth tracking, split screen, running without a GPU |
| [Publishing](docs/publicacao.md) | Scheduling on YouTube, Instagram and TikTok |
| [MCP server](docs/mcp.md) | Clipline as tools for an agent, without a shell |
| [Development](docs/desenvolvimento.md) | Code structure, principles, tests, what is next |

## Contributing

A clip that came out wrong is the most useful thing you can send:
[tell us which clip and which second](https://github.com/gabrielmrezende/clipline/issues/new?template=corte-ruim.yml).
For code, read [CONTRIBUTING.md](CONTRIBUTING.md). Issues in English or Portuguese are both fine. Security problems go
through [SECURITY.md](SECURITY.md), not a public issue.

## Licence and credits

The code is [MIT](LICENSE). Use only videos that are yours or that you have the right to edit.

Music by Kevin MacLeod ([incompetech.com](https://incompetech.com)), CC BY 4.0. Caption font Montserrat and panel font
Schibsted Grotesk, both SIL OFL 1.1. Face models YuNet (MIT) and SFace (Apache 2.0), from OpenCV Zoo. Photos keep the
licence of each author. Code adapted from other projects is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The Clipline name and logo are not covered by the code licence.
