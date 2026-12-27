# Travas do agente

`travas.py` é o hook que impede o Claude Code e o Codex de publicar, gastar, apagar trabalho seu ou mudar a
configuração do canal. Ele roda antes de cada ferramenta e nega o que é decisão do dono.

O Claude Code usa a cópia que está em `.claude/hooks/travas.py`. O agente não consegue mudar essa cópia (é uma das
travas), então atualizar é com você. Na pasta do projeto, no PowerShell:

```powershell
Copy-Item travas\travas.py .claude\hooks\travas.py
```

No Linux e no macOS: `cp travas/travas.py .claude/hooks/travas.py`. O `clipline doctor` avisa quando a cópia está
diferente desta fonte.

## O que mudou em relação à versão de novembro

A versão antiga barrava o `clipline.toml` e as próprias travas só nas ferramentas de editar arquivo. Pelo terminal
passava: `echo x >> clipline.toml` ou `sed -i ... .claude/hooks/travas.py`. Com a seção `[automatico]`, que diz o que
a esteira pode baixar e gastar sozinha, isso deixou de ser detalhe. A versão nova:

- nega escrever pelo terminal (Bash e PowerShell) no `clipline.toml`, nas travas, na fila de publicação, no registro
  de aprovação, no modo de publicação e em `.env`, inclusive com `tee`, `sed -i`, `Add-Content` e `python -c`;
- continua deixando ler esses arquivos (`cat clipline.toml`, `grep x clipline.toml > saida.txt`);
- entende o `apply_patch`, a ferramenta de escrita do Codex;
- nega `vigiar --ligar` e `vigiar --desligar`, que mexem no agendador do seu computador, e escrever no `vigia.json`, que
  guarda desde quando a vigia vale e quantos episódios ela já fez hoje. Rodar `vigiar` sozinho continua livre.

Continua sendo uma lista de padrões: um script que monta o comando em partes passa. Por isso publicar, gastar e
aprovar só acontecem de verdade no painel. Ver [`docs/seguranca-do-agente.md`](../docs/seguranca-do-agente.md).
