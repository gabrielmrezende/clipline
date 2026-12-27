# `scripts/`: instalação e apoio

Rode a partir da raiz do repositório. Os comandos do Clipline não estão aqui: eles ficam em [`docs/comandos.md`](../docs/comandos.md).

## Para quem usa

| Script | O que faz |
|---|---|
| [`instalar.ps1`](instalar.ps1) | Instala tudo com um comando no Windows. Pode rodar de novo: não apaga nada |
| [`instalar.sh`](instalar.sh) | O mesmo no Linux e no macOS |
| [`criar_atalho.py`](criar_atalho.py) | Põe um atalho do painel na área de trabalho (Windows e macOS) |
| [`abrir_painel.py`](abrir_painel.py) | Abre o painel e o navegador nele. É o que o atalho chama |
| [`sem_janela.pyw`](sem_janela.pyw) | Roda um comando sem abrir janela no Windows. É o que a tarefa agendada chama |

As opções do instalador estão em [`docs/instalacao.md`](../docs/instalacao.md).

## Para quem mexe no código

| Script | O que faz |
|---|---|
| [`painel_web.py`](painel_web.py) | Faz o build do painel. `--conferir` diz se o que existe ainda vale |
| [`copiar_skills.py`](copiar_skills.py) | Copia `skills/` para `.claude/skills` e `.agents/skills`. `--conferir` diz se as cópias estão iguais |
| [`esquema_da_linha.py`](esquema_da_linha.py) | Gera `docs/esquemas/linha.schema.json` a partir do código. `--conferir` diz se está em dia |
| [`miniaturas_do_estudio.py`](miniaturas_do_estudio.py) | Monta as miniaturas da biblioteca: três momentos de cada Skill do Estúdio, em português e em inglês |
| [`miniaturas_dos_estilos.py`](miniaturas_dos_estilos.py) | Desenha a imagem de cada estilo pronto do Estúdio, pela montagem de verdade. Precisa da voz do computador instalada |
| [`medir_imagens.py`](medir_imagens.py) | Mede se as fotos que a busca acha são as certas, nos momentos de referência dos testes |
| [`gerar_zip.py`](gerar_zip.py) | Gera o zip de uma versão, com o painel já pronto, a partir do último commit |
| [`requisitos_cpu.py`](requisitos_cpu.py) | Imprime as dependências para uma instalação sem placa NVIDIA. A imagem Docker usa |
| [`painel_conteiner.py`](painel_conteiner.py) | Abre o painel dentro do contêiner Docker. Fora de um contêiner, se recusa a rodar |

Os dois scripts de miniaturas baixam fotos de domínio público para `.cache/miniaturas` e aceitam o id de uma ou mais Skills.
