# `estudio/`: as Skills do Estúdio

Uma Skill é um tipo de vídeo pronto. Cada uma é uma pasta em [`skills/`](skills), e o painel, o terminal e o MCP leem essa pasta.
Como usar cada uma está em [`docs/estudio.md`](../docs/estudio.md).

Estas não são as Skills do agente. As instruções que o Claude Code e o Codex seguem ficam em [`skills/`](../skills), na raiz.

## O que há em cada pasta

| Arquivo | O que é |
|---|---|
| `skill.toml` | O que a pessoa envia, os ajustes, os quatro estilos prontos e qual montagem usar |
| `miniatura.webp`, `miniatura-2.webp`, `miniatura-3.webp` | Os três momentos que a biblioteca do painel mostra |
| `estilos/<estilo>.webp` | Um quadro real de cada estilo pronto, saído da montagem |
| Os mesmos nomes com `.en` antes de `.webp` | As imagens com os textos em inglês |

`cortes-de-podcast` não tem `estilos/`: ela não usa montagem do Estúdio.

[`skills/comuns.toml`](skills/comuns.toml) guarda os ajustes que várias Skills usam, como legenda, voz, cor e música. Cada
`skill.toml` diz em `comuns` quais quer.

## As dez Skills

A montagem é o módulo em [`esteira/estudio/montagens/`](../esteira/estudio/montagens) que transforma o material em linha do tempo.

| Id | Nome no painel | Montagem | Arquivo |
|---|---|---|---|
| `fala-com-legenda` | Fala com legenda viva | `fala.py` | [`skill.toml`](skills/fala-com-legenda/skill.toml) |
| `cortes-de-podcast` | Cortes de um vídeo longo | Nenhuma: usa o `clipline fazer` | [`skill.toml`](skills/cortes-de-podcast/skill.toml) |
| `vitrine-de-produto` | Vitrine de produto | `vitrine.py` | [`skill.toml`](skills/vitrine-de-produto/skill.toml) |
| `anuncio-de-criador` | Anúncio de criador | `anuncio.py` | [`skill.toml`](skills/anuncio-de-criador/skill.toml) |
| `cinematografico` | Montagem de cinema | `cinema.py` | [`skill.toml`](skills/cinematografico/skill.toml) |
| `sem-rosto` | Narração sem rosto | `cenas.py` | [`skill.toml`](skills/sem-rosto/skill.toml) |
| `tipografia-animada` | Tipografia animada | `tipografia.py` | [`skill.toml`](skills/tipografia-animada/skill.toml) |
| `tela-dividida` | Tela dividida | `dividida.py` | [`skill.toml`](skills/tela-dividida/skill.toml) |
| `historia` | História com virada | `cenas.py` | [`skill.toml`](skills/historia/skill.toml) |
| `antes-e-depois` | Antes e depois | `comparacao.py` | [`skill.toml`](skills/antes-e-depois/skill.toml) |

## Criar uma Skill

- **Só para você:** `clipline skills --nova "Minha aula" --de fala-com-legenda`. Ela fica na sua pasta do Estúdio, fora do
  repositório.
- **Para o repositório:** uma pasta nova em `skills/` com um `skill.toml`. O formato, as regras das montagens e como gerar as
  imagens estão em [Uma Skill nova](../docs/estudio.md#uma-skill-nova).
