# As imagens do README

## As que já estão lá

| Arquivo | O que é | Como foi feito |
|---|---|---|
| `estudio.webp`, `estudio.en.webp` | Quatro vídeos do Estúdio lado a lado: narração sem rosto, antes e depois, tipografia e cinema | Trechos do `video.mp4` de cada projeto, como saíram. Só fotos paradas e texto. Sem som |
| `formatos.webp`, `formatos.en.webp` | Dois projetos do Estúdio, cada um nos quatro formatos | Um quadro da montagem de cada projeto, como o Estúdio desenha. Só o canto arredondado foi posto depois |
| `painel-criar*.webp`, `painel-ajustar*.webp` | O painel de verdade, em cada idioma, claro e escuro | Captura da tela com projetos de exemplo |

As fotos são do [StockSnap](https://stocksnap.io), CC0. Mudou a tela ou a montagem? Refaça a imagem: ela mostra o programa, e não uma
ideia dele. Cada animação fica abaixo de 4 MB.

## As que faltam

O topo dos dois READMEs tem lugar para uma animação de antes e depois e três cortes de podcast prontos. Enquanto os arquivos não
existem, o bloco fica dentro de um comentário, entre `<!-- pendente: midia -->` e `<!-- /pendente -->`.

### Os arquivos

| Arquivo | O que mostra | Tamanho | Peso |
|---|---|---|---|
| `demo.webp` | O mesmo momento duas vezes: à esquerda a gravação larga, à direita o corte vertical pronto | 1224x640, 6 a 8 segundos, 12 quadros por segundo, sem fim | até 4 MB |
| `corte-1.webp`, `corte-2.webp`, `corte-3.webp` | O começo de três cortes, com legenda | 360x640, 5 segundos, 12 quadros por segundo, sem fim | até 1,5 MB cada |

Os três cortes devem ser diferentes entre si: outra pessoa falando, outro plano, um com foto na tela. Nada de montagem que
o Clipline não faz: o que aparece ali é o `corte.mp4` como saiu.

### Como fazer

1. Faça o episódio com a versão que vai ser publicada, com o `clipline.toml` padrão, e aprove três cortes no painel.
2. Anote onde o corte começa no episódio: é o `inicio` dele em `aprovados.json`, em segundos.
3. Gere os arquivos. No primeiro comando, troque `724` pelo `inicio`:

```bash
ffmpeg -ss 724 -t 7 -i episodio.mp4 -ss 0 -t 7 -i corte.mp4 -filter_complex "[0:v]fps=12,scale=840:-2,format=yuva420p,pad=864:640:0:(oh-ih)/2:color=black@0[a];[1:v]fps=12,scale=360:640,format=yuva420p[b];[a][b]hstack" -c:v libwebp_anim -q:v 60 -compression_level 4 -loop 0 -an docs/midia/demo.webp

ffmpeg -ss 0 -t 5 -i corte.mp4 -vf "fps=12,scale=360:-2:flags=lanczos" -c:v libwebp_anim -q:v 60 -compression_level 4 -loop 0 -an docs/midia/corte-1.webp
```

   O fundo em volta da gravação larga é transparente, para servir ao tema claro e ao escuro. Passou do peso? Baixe o
   `-q:v` para 50 ou corte um segundo.

4. Nos dois READMEs, apague o `<!--` e o `-->` de dentro do bloco `pendente: midia` e troque `CLIP-1`, `CLIP-2`, `CLIP-3`
   (`CORTE-1`, `CORTE-2`, `CORTE-3` em português) por uma descrição de verdade: quem fala e sobre o quê. É o que o leitor
   de tela lê.
5. Rode `python -m pytest tests/test_links_da_documentacao.py`: ele falha se faltar um dos quatro arquivos.

### Com som

Imagem animada não tem som. Para quem quiser ouvir, há dois jeitos:

- **Anexo do GitHub.** Edite o README pelo site, arraste o `corte.mp4` para o texto e o GitHub devolve um endereço
  `https://github.com/user-attachments/assets/...`. Ponha a imagem dentro de `<a href="esse endereço">`. No plano gratuito,
  o limite é de 10 MB por vídeo. Um corte de 60 segundos em 1080x1920 costuma passar disso: mande uma cópia em 720x1280
  (`ffmpeg -i corte.mp4 -vf scale=720:1280 -c:v libx264 -crf 26 -c:a aac -b:a 128k corte-1-web.mp4`).
- **Anexo da versão.** Suba os três `.mp4` junto com a versão publicada e aponte para eles.

O vídeo inteiro não entra no git.

### O episódio da demonstração

A demonstração usa um podcast da NASA. Nos Estados Unidos, o material da NASA em geral não tem direito autoral, mas há
regras ([orientação da NASA](https://www.nasa.gov/nasa-brand-center/images-and-media/)):

- Diga que a fonte é a NASA e que ela não endossa o projeto. A linha já está no bloco do README; não tire.
- Não use a insígnia nem os logotipos da NASA como enfeite. Se aparecem na gravação, prefira um trecho em que não estejam em
  destaque.
- Material de terceiros dentro do vídeo (música, imagem de arquivo, foto de agência) não entra nessa regra. Escolha trechos
  sem ele.
- **Pessoas.** A NASA pede que nome e imagem de astronautas e funcionários atuais não sejam usados em promoção comercial. O
  Clipline é gratuito, mas o README e os posts são divulgação. Na dúvida, escolha um episódio com um convidado de fora ou
  peça autorização, e nunca escreva uma frase que pareça elogio da pessoa ao projeto.
- As fotos que o Clipline pôs no corte seguem a licença delas. Se um dos três cortes tem foto, copie o crédito do `guia.md`
  para baixo do bloco.
- A música é de Kevin MacLeod, CC BY 4.0. O crédito está no fim do README; num vídeo com som, repita no texto do post.
