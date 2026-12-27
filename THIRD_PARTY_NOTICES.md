# Third-party notices

Clipline is MIT licensed. The parts below were adapted from other open projects. Avisos de terceiros: o Clipline é MIT;
as partes abaixo foram adaptadas de outros projetos abertos.

## contentskills (Blotato)

- Source: https://github.com/blotato/contentskills, commit `59438e4`.
- Used in: `esteira/conferencia.py` (loudness, true peak, black frame, caption-over-face and re-transcription limits,
  and the idea that every finding carries its fix, from `pipeline/qa.py` and `skills/quality-check`);
  `skills/gancho-e-ritmo/references/ganchos.md` (hook categories and the first-words test, from `skills/viral-hooks`);
  `skills/textos-e-calendario/references/textos.md` (hook first, first three words, one idea and one ask per post, weak asks
  and filler to avoid, from `skills/post-writer`);
  `esteira/capa.py` (sharpness, stillness, contrast and face measures, their weights and the spacing between picks, from
  `pipeline/thumbnails.py` and `pipeline/thumbnails.mjs`).
- Changes: rewritten in Portuguese for a horizontal episode cut into a middle band with captions below; new checks for
  phrase boundaries, lost words, credits and pacing; examples rewritten. In the cover picker: face size compared with the
  biggest faces of the clip, the profile grid crop, an eye-openness measure, and photos and end card left out.

```
MIT License

Copyright (c) 2026 Blotato

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## video-agent-skills (Melvyn Malherbe)

- Source: https://github.com/Melvynx/video-agent-skills, commit `537c354`.
- Used in: `esteira/estilo.py` and `skills/aprender-estilo` (measuring a style from the videos instead of describing it:
  scene threshold, contact sheets, each value next to its measurement, from `skills/steal`);
  `skills/gancho-e-ritmo/references/ganchos.md` (hook formulas, from `skills/studio-script`);
  `skills/textos-e-calendario/references/textos.md` (what shows before "more", title lengths, few topic hashtags, every name and
  number from the video, from `skills/publish`).
- Changes: turned into a command that measures many videos at once and compares them; rewritten in Portuguese.

```
MIT License

Copyright (c) 2026 Melvyn Malherbe

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## herk-edit-kit (Nate Herk)

- Source: https://github.com/nateherkai/herk-edit-kit, commit `10511e5`.
- Used in: `skills/gancho-e-ritmo/references/ritmo.md` (which mistakes to look for in a talking-head cut: stutter,
  retake, false start, from `skills/cut-mistakes`); `esteira/legenda_animada.py` and `esteira/quebra.py` (the spoken
  word that grows and settles, one to three words at a time, a new group at each pause, from
  `video-projects/may-shorts-19/compositions/captions.html` and `docs/EDITING-PLAYBOOK.md`). No brand asset or sample
  media was copied.
- Changes: rewritten in Portuguese for interviews, where a retake is usually another person's answer; the captions
  were written again as libass events, with each word at a measured position and a split that looks at the whole speech.

```
MIT License

Copyright (c) 2026 Nate Herk

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## rea-video (JuneYaooo)

- Source: https://github.com/JuneYaooo/rea-video, commit `ca688a7`. Copyright 2026 JuneYaooo, Apache License 2.0
  (full text in `docs/licencas/rea-video-apache-2.0.txt`).
- Used in: `esteira/vozes_locais.py` (who speaks when, from `rea_video/speakers.py`).
- Changes: rewritten in Portuguese; faster grouping and pieces of 1.5 s up to 2 h of speech; wider segmentation step;
  merge limits that depend on how much audio a voice has, measured on people in the same studio; a given number of
  people is a maximum, not a forced split; no per-speaker tracks, pitch or names.

## Speaker models / Modelos de voz

Downloaded on first use from the sherpa-onnx releases, never stored in this repository: **pyannote segmentation 3.0**
(MIT, Copyright 2022 CNRS), **3D-Speaker CAM++ zh-en** (Apache License 2.0) and **DPDFNet 48 kHz**, which lowers
background noise (Ceva, https://github.com/ceva-ip/DPDFNet, Apache License 2.0). They run on **sherpa-onnx** (Apache
License 2.0), the optional extra `vozes-locais`.

## Text detection model / Modelo de texto na imagem

Downloaded by `clipline preparar` from the OpenCV Zoo (commit `48b10fa`), never stored in this repository: **PP-OCRv3
text detection** (Apache License 2.0, Copyright (c) 2016 PaddlePaddle Authors), used in `esteira/texto_na_imagem.py` to
find where there is text in the picture. It does not read the words.

## Emoji / Emoji

The pictures in `assets/emoji/` come from **Noto Emoji** (Google, https://github.com/googlefonts/noto-emoji, commit `3f09871`, 128 px
PNG files, Apache License 2.0). They were not changed.

## Voice and music separation / Separação de voz e música

Downloaded on first use from the sherpa-onnx releases, never stored in this repository: **Spleeter 2 stems** (Deezer, MIT License), in
the version converted by sherpa-onnx. Used in `esteira/separar.py`.

## Image search model / Modelo de busca por imagem

Downloaded on first use from Hugging Face (`onnx-community/siglip2-base-patch16-224-ONNX`, commit `dedd1e3`), never stored in this
repository: **SigLIP 2** (Google, Apache License 2.0). Used in `esteira/parecidas.py`.

## Sound event model / Modelo de sons

Downloaded on first use from Hugging Face (`k2-fsa/sherpa-onnx-zipformer-small-audio-tagging-2024-04-15`, commit `c24f9d0`), never
stored in this repository: **Zipformer audio tagging** (k2-fsa, Apache License 2.0). Used in `esteira/eventos.py`.

## Studio thumbnails / Miniaturas do Estúdio

The pictures in `estudio/skills/*/miniatura*.webp` are made by `scripts/miniaturas_do_estudio.py` from photos published on
[StockSnap](https://stocksnap.io) under **CC0 1.0**. The script lists the code of each photo; the originals are not stored here. The people in
them do not endorse this project, and the texts on screen are invented examples, not their words.

## Narration voice / Voz da narração

Downloaded only when the owner asks for a narration, never stored in this repository: **Supertonic 3** (Copyright 2025
Supertone Inc.), in the int8 version converted by sherpa-onnx. The model weights are under the **BigScience Open RAIL-M
License** (full text in `docs/licencas/supertonic-3-openrail-m.txt`) and the original code under MIT. It runs on
**sherpa-onnx** 2.x, which no longer carries espeak-ng (GPL).

- The license allows commercial use and claims no rights over the audio. Its use restrictions (Attachment A) go with the
  model: no deceiving, no defaming, no impersonating someone, no medical advice, and the video must say that the narration
  was made by a computer. `esteira/estudio/voz.py` carries the notice shown in the video and has no way to receive a
  recording to imitate.
- Only generic voices that come with the model are used.

Optional, installed by the owner in its own environment and never stored in this repository: **Qwen3-TTS 12Hz 1.7B**, Base
and VoiceDesign (Copyright 2026 Alibaba Qwen team, https://github.com/QwenLM/Qwen3-TTS), code and weights under the
**Apache License 2.0**, called as a separate program by `esteira/estudio/voz_natural.py`. It runs on **PyTorch** (BSD-3-Clause),
**transformers** and **accelerate** (Apache License 2.0).

- The voices are invented by the VoiceDesign model from a written description of age and tone. No recording of a person is
  used, and there is no way to provide one.

## Tools called, not copied / Ferramentas chamadas, não copiadas

- **rea-video**: also optional as a tool, installed by the owner in its own environment and called from the command line.
  Its BandIt v2 weights are CC BY-SA 4.0.
- **Montserrat** (Bold and ExtraBold), **Anton**, **Inter** (SemiBold) and **Instrument Serif** (Regular and Italic): caption
  and title fonts in `assets/fonts/`, under the SIL Open Font License 1.1 (`assets/fonts/OFL.txt`). Montserrat ExtraBold
  and Inter SemiBold are fixed-weight instances made from the variable fonts with fontTools; the letter shapes were not
  changed.

## Read for ideas only / Só lidos

`onetake` (PolyForm Noncommercial) and `video-edit-skill` (no license) were read, and nothing was copied from them.
