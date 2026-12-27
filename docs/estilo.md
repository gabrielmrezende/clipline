# Aprender o estilo do canal

```powershell
.venv\Scripts\python.exe -m esteira aprender-estilo "https://www.youtube.com/@seucanal/shorts" --cortes "..\2 - Cortes\Entre Assuntos 12 - Nome"
```

Mede os Shorts que o canal já publicou, um por um, e compara com o que a esteira faz hoje. O link só funciona com o canal
liberado em `[automatico] canais`, no `clipline.toml` ([como](automatico.md)). Sem liberar, passe uma pasta com os vídeos
no lugar do link.

| Medida | Como |
|---|---|
| Duração, volume e pico | ffprobe e `ebur128` |
| Trocas de plano por minuto e maior plano | `scdet` do ffmpeg, limiar 12 |
| Altura e tamanho da legenda, palavra em cor | letra clara com contorno escuro, no centro, em um quadro por segundo |
| Tamanho do rosto e tela dividida | os modelos de rosto da esteira |
| Primeira fala, palavras nos 3 primeiros segundos, palavras por minuto, muleta na abertura | Whisper, se instalado |

Rodar de novo só mede o que é novo. `--quantos 40` limita aos mais recentes; `--cortes` pode repetir.

## O que sai

- `Contexto/estilo-medido.md`: a faixa em que o canal costuma ficar, a comparação com a esteira e a proposta de
  `clipline.toml`. O `fazer` lê este arquivo ao escolher trechos e imagens.
- `Contexto/estilo-medido.json`: as faixas, para a [conferência](conferencia.md) usar o ritmo do canal.
- `0 - Entrada/estilo/videos-medidos.md`: os números de cada vídeo.

**A proposta não se aplica sozinha.** Ela só traz o que as medidas sustentam (duração, por exemplo, pede 8 vídeos), com o
motivo ao lado de cada linha. Você escreve no `clipline.toml`.

**"Costuma fazer" não é "funciona melhor".** Com 12 vídeos ou mais, o comando mostra o que separa os mais vistos dos menos
vistos, só quando a diferença é clara. É pista: assunto e dia pesam mais do que edição.

## Análise completa de alguns vídeos

Os marcados com `*` em `videos-medidos.md` (mais vistos, do meio e menos vistos) valem um olhar plano a plano com o
[rea-video](https://github.com/JuneYaooo/rea-video) (Apache-2.0). Instale num ambiente só dele: ele usa outra versão do
OpenCV, que quebraria a da esteira.

```powershell
py -3.13 -m venv ..\rea-video-venv
```
```powershell
..\rea-video-venv\Scripts\python.exe -m pip install "git+https://github.com/JuneYaooo/rea-video@ca688a7"
```

No PyPI, o nome `rea-video` é de outro projeto: use sempre o endereço acima. Os modelos baixam uns 220 MB na primeira vez.

## Limites

- Legenda sem contorno escuro, em caixa colorida ou fora do centro não é reconhecida: sai como não medida.
- Troca de plano entre duas cenas muito parecidas pode não contar, e uma imagem que entra na tela conta como troca.
