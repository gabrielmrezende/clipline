# O que os cortes publicados renderam

```powershell
.venv\Scripts\python.exe -m esteira resultados "https://www.youtube.com/@seucanal"
```

Lê a lista pública do canal, sem baixar vídeo e sem entrar em conta nenhuma, e liga cada Short ao corte que saiu daqui. Com
um canal em `[automatico] canais`, o link é dispensável, e o `fazer` atualiza sozinho a cada 3 dias.

- **Como liga.** Pelo envio que a esteira fez ou, se você postou à mão, pelo título do `post.md`. Dois vídeos com o mesmo
  título não são ligados a ninguém: seria um palpite.
- **Como compara.** Cada corte vira "quantas vezes a mediana do canal". Só entra quem está no ar há 7 dias ou mais.
- **O que muda.** Com 8 cortes medidos, a pergunta que escolhe os trechos passa a levar os que mais e os que menos renderam,
  com a frase de abertura, a duração e o clima. Vai como indício, junto da transcrição, nunca como regra: as regras do canal
  continuam em `Contexto/`, que só você muda.
- **Com 12 cortes**, o comando mostra o que separa o terço mais visto do menos visto, só quando a diferença é clara. Assunto
  e dia pesam mais do que edição.

Tudo fica em `2 - Cortes/resultados.json`. Dentro de um episódio, o que entrou na pergunta fica em `agente/resultados.md`:
apagar esse arquivo antes de escolher os cortes tira o efeito naquele episódio.

Hoje só o YouTube é lido. TikTok e Instagram não têm lista pública com contagem que se possa ler sem conta.
