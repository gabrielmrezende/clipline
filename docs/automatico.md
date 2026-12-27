# Fazer sozinho: do link ao corte pronto

```powershell
.venv\Scripts\python.exe -m esteira fazer "https://www.youtube.com/watch?v=..."
```

Um comando, nenhuma pergunta no caminho. No fim, os cortes estão em `2 - Cortes/<episódio>/`, com legenda, música,
imagens e os textos das redes. **Nada é publicado**: você vê cada corte no painel e decide.

O alvo pode ser um link, um arquivo de vídeo ou a pasta de um episódio já começado.

## O que acontece

| Passo | Quem faz |
|---|---|
| Pegar o vídeo (só de canal que você liberou) | esteira |
| Transcrever e separar quem fala | esteira, no seu computador |
| Escolher os trechos, com nota e motivo | Claude ou Codex, com as regras de `Contexto/` |
| Ajustar cada ponta para a frase inteira e recusar trecho que muda o sentido | esteira |
| Enquadrar, tirar pausas, legendar, escolher a música | esteira |
| Escolher os momentos de imagem, as fotos (olhando cada uma) e escrever os textos | Claude ou Codex |
| Conferir limites das redes, crédito da música, formato | esteira |
| Montar | esteira |
| [Conferir cada corte](conferencia.md) e consertar o que der, no máximo duas vezes | esteira |

- **Rodar de novo continua de onde parou.** Cada passo olha o que já está pronto.
- **Um corte com problema não para os outros.** O motivo aparece no fim e em `fazer.json`.
- **O que você mudou fica como está.** Se você editou a legenda, trocou uma foto, aprovou ou agendou, a esteira não
  mexe mais naquele corte.
- Sem token do pyannote, o enquadramento segue o rosto que aparece, sem separar as vozes.

Opções: `--quantos 5`, `--quadro "Meu Podcast"`, `--numero 12`, `--convidado "Nome"`, `--pessoas 2`,
`--motor claude|codex|sessao`, `--modelo`, `--json`.

## O que você libera uma vez só

Sem a seção `[automatico]` no `clipline.toml`, o `fazer` funciona com um arquivo seu, sem baixar nada nem gastar: as
fotos ficam escolhidas, esperando o seu clique no painel. Para ele ir até o fim sozinho, abra o `clipline.toml` e
escreva o que você autoriza:

```toml
[automatico]
canais = ["UCxxxxxxxxxxxxxxxxxxxxxx"]  # de quais canais do YouTube pode baixar sem perguntar
fotos_livres = true                    # pode baixar as fotos do Wikimedia com licença aceita
quadro = "Meu Podcast"              # nome do quadro quando você não diz
```

- O canal vale pelo **ID**, não pelo nome: nome qualquer um copia. Rode o `fazer` com um link do seu canal e ele mostra
  a linha pronta para colar.
- Imagem de IA fica desligada. Para ligar são três chaves: `imagens_ia = true`, `teto_ia_usd = 0.50` (o máximo por
  episódio) e, em `[ia]`, `classificador = true`, a segunda trava contra retratar pessoa real.
- Só você muda esse arquivo. O Claude e o Codex são barrados pelas travas (`travas/LEIA.md`): eles mostram a mudança e
  você aplica.

Publicar não tem chave aqui, de propósito.

## Quem escolhe: o motor

| Motor | Quando |
|---|---|
| `claude` | O Claude Code instalado e com a sua conta. Roda sem ferramentas e sem servidores MCP: só lê e responde |
| `codex` | O Codex instalado e com a sua conta, em modo só leitura |
| `sessao` | O agente com quem você já está conversando responde (ver abaixo). Não abre outro agente nem gasta outra sessão |

Sem `--motor`, vale o de `[automatico] motor`; depois `sessao`, se o comando foi rodado de dentro do Claude Code ou do
Codex; depois o que estiver instalado.

### Dentro de uma conversa (`sessao`)

O comando para com código 3 e lista perguntas em `<episódio>/agente/`. Para cada uma, o agente lê `<nome>.pedido.md`,
grava **só o JSON pedido** em `<nome>.resposta.json` e roda o `fazer` de novo. São três paradas: os cortes, as imagens
e textos de cada corte, e as fotos (olhando as folhas de miniaturas). Com `[imagens] busca = "conferida"` há mais uma,
o último olhar nas fotos já montadas (`NN-quadros`), e outra quando nenhuma foto serviu na primeira procura
(`NN-fotos-2`). Resposta que não passa na conferência volta com o motivo no fim do pedido.

Códigos de saída: `0` pronto, `3` esperando respostas, `1` parado ou com erro (a mensagem diz o que fazer).

## Quando um serviço de fotos está ocupado

O Wikimedia às vezes responde que a busca está ocupada. A procura das fotos de um corte dura no máximo 60 segundos (120 na busca conferida), com
as esperas. O momento que não teve resposta fica marcado como `pendente` no `pedidos.json`; os outros seguem com as fotos
deles, e o corte sai pronto sem a que faltou. O aviso diz quantas ficaram para depois e por quê (`fotos_para_depois`, no
`fazer.json`).

As perguntas a cada serviço saem uma por vez. Se ele pede para diminuir o ritmo (resposta 429), nenhuma outra pergunta vai
para ele antes da hora que ele marcou. Se essa hora passa do prazo do corte, o corte sai sem essas fotos.

Rode `fazer` de novo na pasta do episódio: ele procura só o que faltou, pergunta só dessas fotos e monta de novo só os
cortes que mudaram. Isso é diferente de "nenhuma foto livre encontrada", que quer dizer que os serviços responderam e
nada serviu. As respostas ficam guardadas por 7 dias em `.cache/fotos`, dentro do repositório; pode apagar quando quiser.

## Refazer um corte

```powershell
.venv\Scripts\python.exe -m esteira refazer "..\2 - Cortes\Meu Podcast 12 - Nome" --numero 3 "mais curto e sem a foto do Senado"
```

O texto livre vira uma mudança conferida: começo e fim (sempre em frase inteira), música, imagens e textos. Também dá
para dizer direto: `--inicio`, `--fim`, `--clima tenso`, `--volume -24`, `--tirar-imagem 0012-senado`,
`--foto "0012-senado=plenário vazio"`, `--sem-imagens`. Se a montagem falhar, o corte volta ao que era.

Pelo terminal, `refazer` só mexe no que o automático fez e ninguém tocou. No painel, o clique é seu, então vale para
qualquer corte.
