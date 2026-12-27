# Clipline Estúdio: relatório técnico

O que já existia, o que entrou, o que ficou de fora e por quê. Para usar o Estúdio, veja [`estudio.md`](estudio.md).

## 1. O que foi reaproveitado

| Necessidade | O que já existia e continua sendo usado |
|---|---|
| Fala com o tempo de cada palavra | `transcrever.py` (faster-whisper), `tempos_da_voz.py` |
| Onde alguém fala | `voz_no_som.py` (Silero) |
| Rosto e quem fala | `rostos.py`, `quem_fala.py` (YuNet, SFace) |
| Perguntar a um agente e conferir a resposta | `motor.py`: Claude Code, Codex ou a conversa aberta |
| Gravar sem perder o trabalho da pessoa | `caminhos.py` (`garantir_escrita`, `gravar_atomico`) |
| Foto com licença conferida | `wikimedia.py` |
| Música com crédito | `musica.py` |
| Fila, andamento e código de acesso do painel | `painel/` |

## 2. O que entrou

| Etapa | Módulos em `esteira/estudio/` |
|---|---|
| Receber e medir | `projeto.py`, `quadros.py`, `analise.py`, `ritmo.py`, `sincronia.py` |
| Decidir | `registro.py`, `meus.py`, `proposta.py`, `preferencias.py`, `montagens/` |
| Editar | `linha.py`, `operacoes.py`, `conferir_linha.py` |
| Desenhar | `compor.py`, `movimento.py`, `letreiro.py`, `cor.py` |
| Soar | `som.py`, `sons.py`, `voz.py`, `voz_natural.py`, `voz_natural_motor.py`, `por_extenso.py`, `numeros.py`, `linguas.py` |
| Entregar | `renderizar.py`, `entrega.py`, `copia.py`, `intercambio.py` |

Em `montagens/`, há um módulo por tipo de vídeo (`fala.py`, `anuncio.py`, `vitrine.py`, `cinema.py`, `comparacao.py`, `cenas.py`,
`tipografia.py`, `dividida.py`) e os que servem a eles: `pecas.py`, `extras.py`, `desvio.py`, `locucao.py`, `ficha.py`,
`foto_de_produto.py` e `fotos_livres.py`. O que cada módulo faz está em [`arquitetura.md`](arquitetura.md).

As dez Skills são pastas em `estudio/skills/`. O formato da linha do tempo está em
[`esquemas/linha.schema.json`](esquemas/linha.schema.json), com número de versão.

```mermaid
flowchart LR
    A[Arquivos] --> B[Medir uma vez]
    B --> C{{Uma pergunta ao agente<br/>ou regras simples}}
    C --> D[Conferir a resposta]
    D --> E[Linha do tempo]
    E --> F[Mudanças da pessoa]
    F --> G[Conferir a linha]
    G --> H[Montar só o que mudou]
    H --> I[Conferir o arquivo]
    I --> J([video.mp4])
```

## 3. Decisões

| Assunto | Decisão | Motivo |
|---|---|---|
| Tempo | Quadros inteiros na linha, microssegundos inteiros no arquivo de origem | Segundo quebrado afasta imagem e som em vídeo longo |
| Agentes | Uma pergunta por proposta, com a resposta conferida por código | Vários agentes conversando gastam o plano da pessoa e erram mais |
| Relações entre arquivos | Cada item guarda o arquivo, o trecho e o motivo; `clipline procurar` acha uma fala | Um banco de grafos não se paga num computador só |
| Outros editores | OpenTimelineIO escrito sem biblioteca | Formato aberto. Letreiro, cor e transição não têm equivalente nele |
| Qualidade do arquivo | Volume, pico, tela preta, duração e formato, medidos no vídeo pronto | VMAF e SSIM medem compressão, não se o vídeo ficou bom |
| Versões | No máximo três prévias, com a diferença escrita | Nenhuma promete desempenho em rede social: não há dado para isso |
| Preferências | Só do que a pessoa exportou, e só depois de repetir; dá para ver e apagar | Uma escolha isolada não é um gosto |

## 4. O que sai do computador

| Serviço | Quando | O que vai |
|---|---|---|
| Claude Code ou Codex | Em cada proposta, se houver um dos dois | O texto da fala ou do roteiro, as medidas e folhas de miniaturas |
| Wikimedia Commons | Com "Buscar fotos livres" ou "Buscar vídeos livres" e a autorização | As palavras da busca |
| Pexels | Só com a sua chave guardada e "Buscar vídeos livres" ligado | As palavras da busca e a chave |
| Hugging Face e GitHub; na voz natural, também PyTorch e PyPI | Ao instalar um modelo | O pedido do arquivo |

Nenhuma variável de ambiente nova é obrigatória. As chaves de conta continuam no cofre do sistema.

## 5. Situação dos testes

Escrito em 27/12/2026. O dono do projeto pediu para terminar o código antes de testar. **A suíte de testes não rodou depois das
últimas mudanças, feitas nesse mesmo dia.**

| Parte | Situação |
|---|---|
| Base (linha, montagem, sons, letreiros) e as cinco primeiras Skills: fala com legenda, tipografia animada, tela dividida, vitrine de produto e anúncio de criador | Têm testes automáticos. Fala com legenda, tela dividida e anúncio de criador já foram montados do começo ao fim com gravação de verdade; vitrine e tipografia, só com fotos e texto |
| Cinematográfico | Montado do começo ao fim com gravação de verdade. O corte na batida ainda precisa ser ouvido com música. Sem testes automáticos |
| Antes e depois, sem rosto e história | Montadas do começo ao fim com fotos paradas. **Não foram experimentadas com gravação de vídeo de verdade nem com música na batida.** Sem testes automáticos |
| Voz natural | Uma narração sem rosto foi montada do começo ao fim com ela. Sem testes automáticos |
| `--otio`, `--qualidade leve`, `--ate-mb` | Usados uma vez num projeto de fotos. O `.otio` não foi aberto em outro editor. Sem testes automáticos |
| Fotos livres, `procurar`, `kit`, `pacote` | Só a sintaxe foi conferida |
| `[legenda] palavrao`, `[imagens] entrada`, `[enquadramento] aproximacao`, `[musica] na_batida` e `efeitos` | Só a sintaxe foi conferida. Desligados em canal já configurado |
| Emoji na legenda, `separar`, `parecidas`, vídeos livres | Uma execução curta de cada peça, fora de um vídeo completo. Sem testes automáticos |
| Páginas do Estúdio no painel (Criar, Arquivos e estilo, Ajustar, Exportar) | Vistas no navegador com projetos em 9:16, 16:9, 1:1 e 4:5, em 1280, 1024, 375 e 320 pontos de largura, claro e escuro. Sem testes automáticos depois da última mudança |
| Mais cortes e Traduzir a legenda | Compilam. Não foram vistas no navegador depois da última mudança |

## 6. Limites conhecidos

- A voz do computador soa pior que uma gravação sua. O programa recomenda a gravação e avisa quando a voz é sintética.
- As fontes da legenda não têm letras árabes, hebraicas, hindis, tailandesas, chinesas, japonesas nem coreanas.
- A voz separada da música perde um pouco do brilho: por isso o ajuste nasce desligado e pede para você ouvir antes.
- O emoji da legenda existe em português, inglês e espanhol; nos outros idiomas, nenhum aparece.
- Sequência dentro de sequência não existe na linha do tempo.
- Sem agente instalado, a proposta sai por regras simples, e a tela diz isso.
- Tudo é desenhado no processador. A placa de vídeo acelera a transcrição e, nos cortes, a gravação do vídeo.

## 7. O que não será feito aqui

Contas de vários usuários, permissão por pessoa, fila distribuída, rastreamento distribuído e entrega por rede de servidores são de
uma plataforma na nuvem. O Clipline roda no computador de uma pessoa, sem servidor, e continua assim.

## 8. Próximos passos

1. Montar antes e depois, sem rosto e história com gravação de verdade, e ouvir os cortes na batida com música, olhar e corrigir.
2. Rodar as suítes de Python, do painel e do navegador, e escrever os testes das partes da seção 5 que não têm.
3. Medir o tempo de cada etapa com vídeos de tamanhos diferentes e publicar aqui.
4. Gravar os vídeos de demonstração do README.
