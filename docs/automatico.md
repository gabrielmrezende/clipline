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
| Olhar cada corte pronto e tirar a imagem que não combina com a fala | Claude ou Codex |

- **Rodar de novo continua de onde parou.** Cada passo olha o que já está pronto.
- **Um corte com problema não para os outros.** O motivo aparece no fim e em `fazer.json`.
- **O que você mudou fica como está.** Se você editou a legenda, trocou uma foto, aprovou ou agendou, a esteira não
  mexe mais naquele corte.
- **Alguém olha antes de você.** O agente recebe doze quadros do vídeo pronto, com a fala de cada um. A imagem que ele
  reprova sai e o corte é montado de novo; o resto do que ele estranhou vira aviso com o minuto. Ele só tira: não põe
  imagem, não muda texto nem trecho. É uma pergunta a mais por corte; para desligar, `olhar = false`.
- Sem token do pyannote, o enquadramento segue o rosto que aparece, sem separar as vozes.

Opções: `--quantos 5`, `--sobre "impostos e pão"`, `--quadro "Meu Podcast"`, `--numero 12`, `--convidado "Nome"`,
`--pessoas 2`, `--motor claude|codex|sessao`, `--modelo`, `--json`.

## Cortes sobre um assunto

```powershell
.venv\Scripts\python.exe -m esteira fazer "<link>" --sobre "impostos e pão"
```

No painel é o campo **Sobre o quê?**, logo abaixo do link. Só entram trechos em que o assunto é de fato tratado; citar a
palavra de passagem não conta. Com vários assuntos no pedido, cada corte trata de pelo menos um.

- O agente copia, para cada corte, a frase que mostra o assunto, e a esteira confere que ela está no trecho. Sem essa
  frase, o corte fica de fora e o motivo vai para o `candidatos.md`.
- O que não apareceu na conversa vira aviso: "Não achei trecho sobre “reforma” neste episódio". Se nada apareceu, o
  comando para com essa frase e **não faz corte nenhum**.
- `--quantos` vira o máximo: a conta não é completada com outro assunto.
- Mudou de ideia antes de os cortes serem escolhidos? Rode com outro `--sobre`, ou com `--sobre ""` para voltar aos
  melhores trechos. Depois de escolhidos, eles ficam como estão.

A esteira confere que a frase foi dita, não se ela responde ao que você queria: isso você vê ao assistir.

## O que você libera uma vez só

Sem a seção `[automatico]` no `clipline.toml`, o `fazer` funciona com um arquivo seu, sem baixar nada nem gastar: as
fotos ficam escolhidas, esperando o seu clique no painel (`Colocar nos cortes`, um para o episódio todo). Para ele ir
até o fim sozinho, abra o `clipline.toml` e escreva o que você autoriza:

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

Com o canal liberado, o `fazer` também lê, a cada 3 dias, quantas visualizações os cortes já publicados tiveram, e usa isso
como indício na próxima escolha ([como](resultados.md)).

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
grava **só o JSON pedido** em `<nome>.resposta.json` e roda o `fazer` de novo. São quatro paradas: os cortes, as imagens
e textos de cada corte, as fotos (olhando as folhas de miniaturas) e o olhar final (a folha do corte pronto). Resposta que não passa na conferência volta com o
motivo no fim do pedido.

Códigos de saída: `0` pronto, `3` esperando respostas, `1` parado ou com erro (a mensagem diz o que fazer).

## Refazer um corte

```powershell
.venv\Scripts\python.exe -m esteira refazer "..\2 - Cortes\Meu Podcast 12 - Nome" --numero 3 "mais curto e sem a foto do Senado"
```

O texto livre vira uma mudança conferida: começo e fim (sempre em frase inteira), música, imagens e textos. Também dá
para dizer direto: `--inicio`, `--fim`, `--clima tenso`, `--volume -24`, `--tirar-imagem 0012-senado`,
`--foto "0012-senado=plenário vazio"`, `--sem-imagens`. Se a montagem falhar, o corte volta ao que era.

### Tirar uma frase

```powershell
.venv\Scripts\python.exe -m esteira refazer "..\2 - Cortes\Meu Podcast 12 - Nome" --numero 3 --tirar "deixa eu beber uma água"
```

Escreva a frase como foi dita. Maiúscula, acento e pontuação não importam, e `--tirar` pode repetir. O vídeo é emendado no
silêncio mais próximo, a legenda sai junto e a imagem que ficava em cima da frase também. O comando mostra como a fala
ficou na emenda: leia antes de aprovar.

- Só sai **frase inteira** ou **recomeço** (a pessoa começa, para e começa de novo a mesma frase).
- Frase com negação ou ressalva ("não", "mas", "só", "se") fica. Pergunta e resposta saem juntas ou não saem. Essa
  conferência olha as palavras, não o sentido: quem confere o sentido é você.
- Se a frase aparece mais de uma vez, o comando pede qual: `--tirar "eu acho que #1"`.
- Se ela não aparece, ele recusa e mostra as mais parecidas.
- Para desfazer: `--devolver "deixa eu beber uma água"`, ou `--devolver tudo`.

Com `recomecos = true` em `[automatico]`, o `fazer` tira os recomeços sozinho. O agente aponta, e o código só aceita quando
as mesmas palavras voltam logo em seguida, ditas pela mesma pessoa. O que saiu aparece no aviso do corte e em
`edicoes.md`, e volta do mesmo jeito.

Pelo terminal, `refazer` só mexe no que o automático fez e ninguém tocou. No painel, o clique é seu, então vale para
qualquer corte.
