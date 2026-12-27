# Vigiar: o episódio novo vira cortes sozinho

```powershell
.venv\Scripts\python.exe -m esteira vigiar --ligar
```

Com a vigia ligada, o seu computador olha o seu canal de hora em hora. Quando sai um episódio, ele faz o mesmo caminho do
[`fazer`](automatico.md): baixa, transcreve, escolhe os trechos e monta os cortes. **Nada é publicado.** Os cortes esperam
você no painel.

No Linux e no macOS, troque `.venv\Scripts\python.exe` por `.venv/bin/python`.

## Ligar

1. No `clipline.toml`, ponha o ID do seu canal em `[automatico] canais` ([como achar](automatico.md)). A vigia olha só esses
   canais, e o `fazer` recusa vídeo de qualquer outro.
2. Rode `vigiar --ligar`. Ele mostra o que vai criar no seu computador e não muda nada.
3. Rode `vigiar --ligar --confirmar`. Agora está ligada.

Para desligar: `vigiar --desligar --confirmar`. Os cortes já feitos ficam. A fila é esquecida, e ligar de novo recomeça do
dia em que você ligou.

Só você liga e desliga. O Claude e o Codex são barrados pelas [travas](../travas/LEIA.md).

`vigiar`, sem nada depois, faz uma rodada agora e mostra o andamento. A primeira rodada de um canal só marca o que já existe.

## O que ela faz e o que deixa de fora

| Entra | Não entra |
|---|---|
| Vídeo publicado depois de ligar | O que já estava no canal |
| Com 10 minutos ou mais (`minimo_minutos`) | Shorts, vídeo curto e vídeo em pé |
| Transmissão que terminou e estreia que já foi ao ar | Transmissão no ar e estreia marcada: ela espera |
| De um canal liberado | Vídeo de outro canal que aparece na sua lista, e vídeo só para membros |

- **Um episódio por vez, um por dia.** Cada episódio gasta do limite da sua assinatura do Claude ou do ChatGPT. Saíram dois
  no mesmo dia? O segundo fica na fila para o dia seguinte. Para mudar, `[vigia] por_dia = 2`.
- **O computador ficou desligado?** Quando voltar, ela acha tudo o que saiu e faz do mais antigo para o mais novo. O que tem
  mais de 15 dias fica de fora: faça com um link no painel, se quiser.
- **O computador desligou no meio?** Ela continua o mesmo episódio de onde parou.
- **Você já colou aquele link no painel?** Então o episódio é seu, e ela não mexe.
- **Outro vídeo está sendo feito agora?** Ela espera a próxima hora.

## Quem escolhe os trechos

Sem conversa aberta, só servem o Claude Code ou o Codex instalados, com a sua conta. Vale o de `[automatico] motor`, ou o que
estiver instalado. Sem nenhum dos dois, a vigia baixa e transcreve, deixa a pergunta pronta na pasta do episódio e avisa.
Depois, abra uma conversa com o agente nesta pasta, ou instale um dos dois e clique em `Continuar` no painel.

Para a vigia nunca usar a sua conta sozinha, escreva `motor = "sessao"` em `[automatico]`: ela só baixa, transcreve e avisa.

## Quando algo dá errado

| O que houve | O que ela faz |
|---|---|
| Sem internet | Tenta na próxima hora, sem avisar |
| O vídeo saiu do ar antes do download | Anota e passa para o próximo, sem gastar a vaga do dia |
| O vídeo falhou | Tenta de novo depois de 1 hora e depois de 6 horas. Na terceira falha, para e avisa |
| O `fazer` precisa de uma decisão sua | Para na hora e avisa |
| Pouco espaço no disco (menos de uns 6 GB para um episódio de 1 hora) | Não começa, avisa uma vez e continua sozinha quando houver espaço |
| Não consegue ler o canal por 6 rodadas seguidas | Avisa uma vez. Se o yt-dlp daqui for velho, mostra o comando para atualizar |

O YouTube muda, e o yt-dlp antigo para de funcionar. A vigia não atualiza nada sozinha: ela diz o comando e você roda.

O que ela viu, a fila e o que fez ficam em `2 - Cortes/vigia.json`. O registro fica em `logs/vigiar.log`. Se o `vigia.json`
se perder, ela recomeça de agora e não refaz o que já saiu.

## Aviso no celular

Desligado até você ligar. Usa o [ntfy](https://ntfy.sh), que é gratuito e de código aberto.

```powershell
.venv\Scripts\python.exe -m esteira aviso
```

O comando sugere um nome de tópico e mostra os passos: instalar o aplicativo ntfy, assinar o tópico e pôr o nome no
`clipline.toml`:

```toml
[aviso]
ntfy = "o-nome-que-o-comando-sugeriu"
```

Para conferir: `aviso --testar`.

- **O nome do tópico vale como senha.** Quem souber o nome lê os seus avisos e pode mandar outros. Não use o nome do canal,
  não mostre em vídeo e não mande em print. O Clipline não escreve o nome em log nem em mensagem de erro.
- A mensagem diz só "3 cortes prontos para ver", "Um corte precisa de você", "Um episódio precisa de você" ou "A vigia
  precisa de você". Não leva o nome do episódio, do canal nem do computador. Para levar o nome do episódio,
  `mostrar_nome = true`.
- A mensagem passa pelo servidor do ntfy, que também vê o endereço da sua internet. Quem tem um servidor próprio, sem senha,
  põe o endereço em `servidor`.
- O aviso vale também para o `fazer` comum, no terminal e no painel. Se ele falhar no primeiro minuto não há aviso: você
  ainda está olhando para a tela.
- Sem internet, o aviso se perde e o trabalho segue.

## O que é criado no computador

| Sistema | O que é | Onde ver |
|---|---|---|
| Windows | Tarefa `Meu Canal - vigiar`, de 60 em 60 minutos, sem abrir janela | Agendador de Tarefas |
| Linux com systemd | `meu-canal-vigiar.service` e `.timer`, do seu usuário | `systemctl --user list-timers` |
| Linux sem systemd | Duas linhas no `crontab` | `crontab -l` |
| macOS | `clipline.meu-canal.vigiar.plist` em `~/Library/LaunchAgents` | `launchctl list` |

- O nome vem de `[canal] nome`. Vai trocar o nome do canal? Desligue a vigia antes e ligue depois.
- Ela roda com a sua sessão aberta. No Windows, por padrão, o Agendador não começa a tarefa com o notebook fora da tomada.
- No Linux e no macOS, a tarefa guarda o `PATH` do terminal em que você ligou, para achar o ffmpeg e o agente. Instalou o
  Claude Code depois? Rode `vigiar --ligar --confirmar` de novo: a fila não se perde.

O painel mostra tudo isso em **Configurações**, na parte **Episódio novo**: se está ligada, quando olhou e o que fez. O
`doctor` também diz.
