// Cria os episódios falsos dos testes em e2e/.cortes/.
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const aqui = dirname(fileURLToPath(import.meta.url));
const raiz = join(aqui, ".cortes");
const post = join(aqui, "..", "..", "tests", "dados_post_corte1.md");
const musicasReais = join(aqui, "..", "..", "musicas");
const musicas = join(aqui, ".musicas");
const ICE_FLOW = "tenso/Ice Flow.mp3";
const NO_EPISODIO = ["tenso/Pyro Flow.mp3", "tenso/Jerry Five.mp3"];

const gravar = (caminho, dados) => writeFileSync(caminho, JSON.stringify(dados, null, 2), "utf-8");

// Biblioteca de músicas de teste: cópia do catálogo real + mp3 vazios (o uso.json real não é tocado).
rmSync(musicas, { recursive: true, force: true });
mkdirSync(join(musicas, "tenso"), { recursive: true });
copyFileSync(join(musicasReais, "catalogo.json"), join(musicas, "catalogo.json"));
const catalogo = JSON.parse(readFileSync(join(musicas, "catalogo.json"), "utf-8"));
const iceFlow = catalogo.find((f) => f.arquivo === ICE_FLOW);
for (const arquivo of [ICE_FLOW, ...NO_EPISODIO]) {
  if (!catalogo.some((f) => f.arquivo === arquivo)) throw new Error(`faixa fora do catálogo: ${arquivo}`);
  writeFileSync(join(musicas, arquivo), "");
}
const credito = iceFlow.credito;

rmSync(raiz, { recursive: true, force: true });
const episodio = join(raiz, "Meu Podcast 99 - Convidado (teste)");
mkdirSync(join(episodio, "transcricao"), { recursive: true });

const palavras = Array.from({ length: 30 }, (_, i) => ({ texto: `p${i}`, inicio: i - 0.4, fim: i + 0.4 }));
gravar(join(episodio, "transcricao", "palavras.json"), palavras);
// O que o transcrever grava; o vídeo não existe (a montagem e a prévia de música são falsas no e2e).
gravar(join(episodio, "episodio.json"), {
  video: join(raiz, "episodio-falso.mp4"),
  quadro: "Meu Podcast",
  numero: 99,
  convidado: "Convidado (teste)",
  duracao: 30,
  tamanho: 0,
  modificado: 0,
});

// Imagem minúscula embutida: o navegador não busca nada na internet para as candidatas.
const PIXEL =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";
const candidata = (i) => ({
  titulo: `File:Foto ${i}.jpg`,
  pagina: `https://commons.wikimedia.org/wiki/File:Foto_${i}.jpg`,
  miniatura: PIXEL,
  largura: 4000,
  altura: 3000,
  autor: `Autor ${i}`,
  licenca: "CC BY 4.0",
});
// Corte 3: usado só pelo teste das imagens (a música e a fumaça usam os cortes 1 e 2).
const pedidosDoCorte3 = {
  momentos: [
    {
      inicio: 6.0, fim: 9.0, fala: "o país parou", tipo: "ia", nome: "País parado",
      prompt: "Ruas vazias ao amanhecer, estilo documental", aprovado: false,
    },
    {
      inicio: 10.0, fim: 13.0, fala: "o ministro disse", tipo: "foto", nome: "Ministro",
      busca: "ministro da fazenda", candidatas: [candidata(1), candidata(2)], escolhas: [],
    },
  ],
};

const cortes = [
  { numero: 1, titulo: "Um", inicio: 10, fim: 20, clima: "tenso", instagram: false, data: "" },
  { numero: 2, titulo: "Dois", inicio: 20, fim: 28, clima: "tenso", instagram: false, data: "" },
  { numero: 3, titulo: "Tres", inicio: 5, fim: 15, clima: "tenso", instagram: false, data: "" },
];
gravar(join(episodio, "aprovados.json"), { cortes });
gravar(join(episodio, "musicas-do-episodio.json"), {
  faixas: NO_EPISODIO.map((arquivo) => ({ arquivo, motivo: "teste" })),
});

for (const corte of cortes) {
  const pasta = join(episodio, `${String(corte.numero).padStart(2, "0")}-${corte.titulo.toLowerCase()}`);
  mkdirSync(join(pasta, "trabalho"), { recursive: true });
  if (corte.numero === 1) writeFileSync(join(pasta, "corte.mp4"), "");
  gravar(join(pasta, "trabalho", "registro.json"), { resultado: "ok", alertas: [] });
  gravar(join(pasta, "trabalho", "montagem.json"), {
    faixas: [[corte.inicio, corte.fim]],
    planos: [],
    legenda: [
      { inicio: 0, fim: 1.5, linhas: ["olá Brazil"], destaque: null, palavras: [[0, 0.6], [0.7, 1.5]] },
      { inicio: 1.5, fim: 3, linhas: ["tudo bem"], destaque: null, palavras: null },
    ],
    musica: { arquivo: join(musicas, ICE_FLOW), volume_db: -26.0, titulo: "Ice Flow", credito },
    encerramento: true,
    versao: 1,
  });
  copyFileSync(post, join(pasta, "post.md"));
  if (corte.numero === 3) gravar(join(pasta, "trabalho", "pedidos.json"), pedidosDoCorte3);
}

// Outro episódio, só do programar.spec.ts: o vídeo é de verdade (1 s, tela lisa), porque aprovar e programar o conferem.
const doProjeto = join(aqui, "..", "..", "bin", "ffmpeg.exe");
const ffmpeg = existsSync(doProjeto) ? doProjeto : "ffmpeg";
const paraProgramar = join(raiz, "Meu Podcast 98 - Programar (teste)");
mkdirSync(join(paraProgramar, "transcricao"), { recursive: true });
gravar(join(paraProgramar, "transcricao", "palavras.json"), palavras);
gravar(join(paraProgramar, "episodio.json"), {
  video: join(raiz, "outro-falso.mp4"), quadro: "Meu Podcast", numero: 98, convidado: "Programar (teste)",
  duracao: 40, tamanho: 0, modificado: 0,
});
const prontos = [
  { numero: 1, titulo: "Primeiro pronto", inicio: 2, fim: 10, clima: "tenso", instagram: false, data: "" },
  { numero: 2, titulo: "Segundo pronto", inicio: 12, fim: 20, clima: "tenso", instagram: false, data: "" },
];
gravar(join(paraProgramar, "aprovados.json"), { cortes: prontos });
for (const corte of prontos) {
  const pasta = join(paraProgramar, `0${corte.numero}-${corte.titulo.toLowerCase().replace(" ", "-")}`);
  mkdirSync(join(pasta, "trabalho"), { recursive: true });
  execFileSync(ffmpeg, [
    "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0a1f44:s=1080x1920:r=30:d=1", "-f", "lavfi", "-i", "anullsrc=r=48000:d=1",
    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", join(pasta, "corte.mp4"),
  ]);
  gravar(join(pasta, "trabalho", "registro.json"), { resultado: "ok", alertas: [] });
  gravar(join(pasta, "trabalho", "montagem.json"), {
    faixas: [[corte.inicio, corte.fim]], planos: [], legenda: [], encerramento: false, versao: 1,
    musica: { arquivo: join(musicas, ICE_FLOW), volume_db: -26.0, titulo: "Ice Flow", credito },
  });
  copyFileSync(post, join(pasta, "post.md"));
}

// Outro episódio, só do corte.spec.ts: o vídeo do episódio também é de verdade (imagem de teste), porque o
// enquadramento, a aparência e a capa leem quadros dele.
const daTela = join(raiz, "Meu Podcast 97 - Tela do corte (teste)");
const pastaDoCorte = join(daTela, "01-o-preco-do-pao");
mkdirSync(join(daTela, "transcricao"), { recursive: true });
mkdirSync(join(pastaDoCorte, "trabalho"), { recursive: true });
const doEpisodio = join(raiz, "episodio-de-teste.mp4");
const filmar = (tamanho, segundos, quadros, saida) =>
  execFileSync(ffmpeg, [
    "-v", "error", "-y", "-f", "lavfi", "-i", `testsrc2=s=${tamanho}:r=${quadros}:d=${segundos}`, "-f", "lavfi", "-i", `anullsrc=r=48000:d=${segundos}`,
    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", saida,
  ]);
filmar("640x360", 80, 10, doEpisodio);
filmar("1080x1920", 6, 30, join(pastaDoCorte, "corte.mp4"));
gravar(join(daTela, "episodio.json"), {
  video: doEpisodio, quadro: "Meu Podcast", numero: 97, convidado: "Tela do corte (teste)", duracao: 80, tamanho: 0, modificado: 0, idioma: "pt",
});
const dias = ["segunda", "terça", "quarta", "quinta", "sexta"].flatMap((dia) => [`Na ${dia} a fila cresce.`, `O padeiro de ${dia} acorda cedo.`, `${dia} vende bastante.`]);
const falas = ["O pão, né, subiu de preço. A farinha vem de fora. O dólar também subiu.", ...dias, ...dias.map((d) => `Aqui: ${d}`)].join(" ").split(" ").slice(0, 156);
gravar(join(daTela, "transcricao", "palavras.json"), falas.map((texto, i) => ({ texto, inicio: 0.5 + i * 0.5, fim: 0.9 + i * 0.5 })));
gravar(join(daTela, "aprovados.json"), {
  cortes: [{
    numero: 1, titulo: "O preço do pão", inicio: 0.3, fim: 77, clima: "tenso", instagram: true, data: "",
    gancho: "O pão subiu",
  }],
});
gravar(join(pastaDoCorte, "trabalho", "registro.json"), { resultado: "ok", alertas: [] });
gravar(join(pastaDoCorte, "trabalho", "nomes.json"), {
  versao: 1, trocas: [{ ouvido: "Farina", certo: "farinha", tempos: [3.4], fonte: "confere com o glossário" }], recusadas: [],
});
gravar(join(pastaDoCorte, "trabalho", "montagem.json"), {
  faixas: [[0.3, 77]], planos: [], encerramento: false, versao: 1, gancho: "O pão subiu",
  legenda: [
    { inicio: 0.2, fim: 1.8, linhas: ["o pão, né, subiu"], destaque: null, palavras: [[0.2, 0.5], [0.6, 0.9], [1, 1.3], [1.4, 1.7]] },
    { inicio: 2.6, fim: 3.3, linhas: ["a farinha"], destaque: null, palavras: [[2.6, 2.9], [3, 3.3]] },
  ],
  musica: { arquivo: join(musicas, ICE_FLOW), volume_db: -26.0, titulo: "Ice Flow", credito },
});
gravar(join(pastaDoCorte, "trabalho", "pedidos.json"), {
  momentos: [{
    inicio: 3, fim: 5, fala: "a farinha vem de fora", tipo: "foto", nome: "Farinha", busca: "farinha", candidatas: [], escolhas: [],
    descartar: true, motivo: "só havia logotipos",
  }],
});
copyFileSync(post, join(pastaDoCorte, "post.md"));
