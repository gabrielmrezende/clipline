# Divulgar o Clipline

Tudo aqui é para o dono do repositório usar à mão. Nada foi publicado.

| Arquivo | Para quê |
|---|---|
| Este | O que ajustar na página do GitHub, na ordem |
| [`notas-da-versao.md`](notas-da-versao.md) | O texto da primeira versão publicada |
| [`posts.md`](posts.md) | Onde contar, as regras de cada lugar e o texto |
| `previa-social.png` e `previa-social.svg` | A imagem que aparece quando alguém cola o link do repositório |

## Antes de contar para alguém

Quem chega olha dez segundos e decide. Só divulgue quando estas quatro coisas estiverem prontas:

1. os vídeos do topo do README ([`docs/midia/LEIA.md`](../midia/LEIA.md));
2. os trechos `pendente` e `TODO-MEDIR` do README resolvidos. Para achar: `git grep -n "pendente:\|TODO-MEDIR" -- "*.md"`;
3. uma instalação do zero, num computador que nunca viu o projeto, seguindo só o README;
4. a primeira versão publicada, com as notas.

## Na página do GitHub

Só quem é administrador do repositório consegue.

**1. Descrição.** Na página inicial do repositório, a engrenagem ao lado de *About*. Cole em *Description*:

```text
Paste a podcast link and get finished vertical clips for Shorts, Reels and TikTok. Claude Code or Codex picks the moments; framing, captions, music, photos and checks run on your computer. Nothing is posted without your OK.
```

**2. Tópicos.** Na mesma janela, em *Topics*. São 20, o máximo que o GitHub aceita:

```text
claude-code codex agent-skills claude-skills claude-code-plugin mcp-server podcast podcast-clips video-editing ai-video-editor video-clipping youtube-shorts tiktok instagram-reels short-form-video opus-clip-alternative subtitles whisper ffmpeg local-first
```

Cada um diz algo que o projeto é ou usa. Em 27/12/2026, a busca do GitHub mostrava de 42 repositórios em `podcast-clips` e
66 em `opus-clip-alternative` até mais de 160 mil em `claude-code`: os pequenos são onde dá para ser achado, os grandes
são onde muita gente procura. Ficaram de fora `brazil` e `viral-clips`: um não diz nada do programa, o outro promete o que
ninguém pode prometer.

**3. Imagem.** *Settings*, *General*, *Social preview*, *Edit*, *Upload an image...*, e escolha `previa-social.png`
(1280x640, menos de 1 MB). O SVG é a fonte: as letras já viraram desenho, então abre igual em qualquer programa. Mudou o
SVG? Exporte de novo em 1280x640.

**4. Relato de segurança.** *Settings*, *Advanced Security*, *Private vulnerability reporting*, *Enable*. Hoje está desligado, e
o `SECURITY.md` manda as pessoas para lá.

**5. Discussions.** *Settings*, *General*, *Features*, marque *Discussions*. Deixe três categorias: *Announcements*,
*Q&A* e *Show and tell* (para as pessoas mostrarem cortes que fizeram). Fixe um post de boas-vindas em inglês e português.

**6. Etiqueta.** Em *Issues*, *Labels*, crie `bad-clip`. O modelo "A clip that came out wrong" usa essa etiqueta, e o GitHub
ignora a que não existe.

**7. Versão.** *Releases*, *Draft a new release*, com o texto de [`notas-da-versao.md`](notas-da-versao.md).

## O que não fazer

- Comprar, trocar ou pedir estrelas e votos. O Hacker News e o Product Hunt punem, e o GitHub proíbe.
- Inventar número, depoimento ou usuário. Se ninguém usou ainda, diga que é novo.
- Postar em cinco lugares no mesmo dia e sumir. Cada lugar pede resposta nas primeiras horas.
- Dizer que é o único que confere os cortes, ou que garante visualização.
