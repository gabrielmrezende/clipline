import { useEffect, useRef, useState } from "react";
import { Cor, Deslizante, Escolha, Escrita, Icone, SimNao } from "./campos";
import { doServidor } from "./frases";
import { Achado, caixaDe, campo, espaco, fimDe, presoNaTrilha, tempo, nomeDaTrilha } from "./linha";
import { textosDoEstudio } from "./textos";
import type { Campos, Decisao, Linha, Opcoes } from "./tipos";

interface Props {
  achado: Achado;
  linha: Linha;
  opcoes: Opcoes | null;
  decisao: Decisao | undefined;
  desligado: boolean;
  aoAjustar: (campos: Campos, logo?: boolean) => void;
  aoFechar?: () => void;
}

const lista = (ids: string[], nomes: Record<string, string>) => ids.map((id) => ({ id, nome: nomes[id] ?? id }));

/** O que dá para mudar no item escolhido. Primeiro o que mais se muda; o resto fica em "Mais ajustes". */
export function CamposDoItem({ achado, linha, opcoes, decisao, desligado, aoAjustar, aoFechar }: Props) {
  const t = textosDoEstudio();
  const { trilha, item } = achado;
  const { tipo } = trilha;
  const v = t.geral.virgula;
  const travado = campo<boolean>(tipo, item, "trava");
  const parado = desligado || travado;
  const props = { achado, linha, opcoes, parado, aoAjustar };
  return (
    <div className="campos-do-item">
      <div className="campos-topo">
        <h2 tabIndex={-1}>
          {nomeDaTrilha(trilha)}{" "}
          <span>
            {tempo(item.inicio / linha.fps, v)} – {tempo(fimDe(item) / linha.fps, v)}
          </span>
        </h2>
        {aoFechar ? (
          <button type="button" className="discreto" onClick={aoFechar}>
            {t.item.voltar}
          </button>
        ) : null}
      </div>
      {decisao ? <Motivo decisao={decisao} /> : null}
      {tipo === "texto" ? <DoTexto {...props} /> : tipo === "visual" ? <DaImagem {...props} /> : <DoSom {...props} />}
      <SimNao nome={t.item.trava} ajuda={t.item.travaTexto} valor={travado} desligado={desligado} aoMudar={(trava) => aoAjustar({ trava }, true)} />
    </div>
  );
}

export function Motivo({ decisao }: { decisao: Decisao }) {
  const t = textosDoEstudio().escolhas;
  // "mudado por você" é a frase do servidor quando não há motivo: aqui ela já sai no idioma do painel.
  const semMotivo = decisao.quem === "pessoa" && decisao.motivo === "mudado por você";
  return (
    <div className="motivo">
      <p>{semMotivo ? `${t.suas}.` : maiuscula(doServidor(decisao.motivo))}</p>
      {decisao.origem?.trecho ? <blockquote>{decisao.origem.trecho}</blockquote> : null}
    </div>
  );
}

const maiuscula = (frase: string) => frase.charAt(0).toUpperCase() + frase.slice(1);

type PropsDosCampos = Pick<Props, "achado" | "linha" | "opcoes" | "aoAjustar"> & { parado: boolean };

function Mais({ children }: { children: React.ReactNode }) {
  return (
    <details className="mais-ajustes">
      <summary>{textosDoEstudio().item.mais}</summary>
      <div className="ajustes-corpo">{children}</div>
    </details>
  );
}

/** Começo e duração, em segundos, sem passar por cima do vizinho. */
function Tempo({ achado, linha, parado, aoAjustar }: PropsDosCampos) {
  const t = textosDoEstudio().item;
  const { trilha, item } = achado;
  const { fps } = linha;
  if (presoNaTrilha(trilha)) return null; // o vídeo principal muda dividindo e tirando trecho
  const [de, ate] = espaco(achado, linha.duracao);
  const s = (quadros: number) => Number((quadros / fps).toFixed(2));
  return (
    <>
      <Deslizante
        nome={t.duracao} unidade="s" desligado={parado} passo={0.1} minimo={0.1} maximo={Math.max(0.2, s(ate - item.inicio))} valor={s(item.duracao)}
        aoMudar={(n) => aoAjustar({ duracao: Math.max(3, Math.min(ate - item.inicio, Math.round(n * fps))) })}
      />
      <Deslizante
        nome={t.comeca} unidade="s" desligado={parado || ate - item.duracao <= de} passo={0.1} minimo={s(de)} maximo={Math.max(s(de) + 0.1, s(ate - item.duracao))}
        valor={s(item.inicio)} aoMudar={(n) => aoAjustar({ inicio: Math.max(de, Math.min(ate - item.duracao, Math.round(n * fps))) })}
      />
    </>
  );
}

const ESPERA_DA_ESCRITA_MS = 450;

/** O texto espera a pessoa parar de escrever: cada letra não é uma mudança para desfazer. */
function TextoDoItem({ achado, parado, aoAjustar }: PropsDosCampos) {
  const t = textosDoEstudio().item;
  const gravado = campo<string>("texto", achado.item, "texto");
  const [escrito, setEscrito] = useState<string | null>(null);
  const agora = useRef<string | null>(null);
  const relogio = useRef<ReturnType<typeof setTimeout>>();
  const mandar = useRef(() => {});
  mandar.current = () => {
    clearTimeout(relogio.current);
    const novo = agora.current;
    agora.current = null;
    setEscrito(null);
    if (novo !== null && novo.trim() && novo !== gravado) aoAjustar({ texto: novo }, true);
  };
  useEffect(() => () => mandar.current(), []);
  return (
    <Escrita
      nome={t.campos.texto}
      valor={escrito ?? gravado}
      linhas={2}
      limite={600}
      desligado={parado}
      aoMudar={(novo) => {
        agora.current = novo;
        setEscrito(novo);
        clearTimeout(relogio.current);
        relogio.current = setTimeout(() => mandar.current(), ESPERA_DA_ESCRITA_MS);
      }}
    />
  );
}

/** Três lugares prontos, dentro da parte da tela que os aplicativos não cobrem. O fino é arrastando no vídeo. */
function Lugar({ achado, linha, opcoes, parado, aoAjustar }: PropsDosCampos) {
  const t = textosDoEstudio().item;
  const caixa = caixaDe(achado.trilha.tipo, achado.item);
  // Os mesmos limites de `orientacao`, em esteira/estudio/conferir_linha.py.
  const razao = linha.largura / linha.altura;
  const orientacao = razao < 0.7 ? "em pé" : razao < 0.9 ? "retrato" : razao > 1.1 ? "deitado" : "quadrado";
  const [, cima, , baixo] = opcoes?.areas_livres[orientacao] ?? [0.05, 0.08, 0.95, 0.9];
  const lugares = { cima, meio: (1 - caixa.h) / 2, baixo: Math.max(cima, baixo - caixa.h) };
  const atual = (Object.keys(lugares) as (keyof typeof lugares)[]).find((l) => Math.abs(lugares[l] - caixa.y) < 0.02) ?? "";
  return (
    <Escolha
      nome={t.campos.lugar}
      desligado={parado}
      valor={atual}
      opcoes={(["cima", "meio", "baixo"] as const).map((id) => ({ id, nome: t.lugares[id] }))}
      aoMudar={(l) => aoAjustar({ caixa: { ...caixa, y: Number(lugares[l as keyof typeof lugares].toFixed(4)) } }, true)}
    />
  );
}

function DoTexto(p: PropsDosCampos) {
  const t = textosDoEstudio().item;
  const { achado: { item }, opcoes, parado, aoAjustar } = p;
  const de = <T,>(nome: string) => campo<T>("texto", item, nome);
  const falada = Array.isArray(item.palavras) && item.palavras.length > 0;
  return (
    <>
      <TextoDoItem key={item.id} {...p} />
      <Escolha nome={t.campos.estilo} desligado={parado} valor={de("estilo")} opcoes={lista(opcoes?.estilos.map((e) => e.id) ?? [], t.estilos)} aoMudar={(estilo) => aoAjustar({ estilo }, true)} />
      <Cor nome={t.campos.cor} vazia desligado={parado} valor={de("cor")} aoMudar={(cor) => aoAjustar({ cor })} />
      {falada ? <Cor nome={t.campos.cor_de_destaque} vazia desligado={parado} valor={de("cor_de_destaque")} aoMudar={(cor) => aoAjustar({ cor_de_destaque: cor })} /> : null}
      <Lugar {...p} />
      <Tempo {...p} />
      <Mais>
        <Deslizante
          nome={t.campos.tamanho} desligado={parado} minimo={0} maximo={30} passo={0.5} unidade="%" valor={Number((de<number>("tamanho") * 100).toFixed(1))}
          dizer={(n) => (n === 0 ? t.automatico : null)} aoMudar={(n) => aoAjustar({ tamanho: Number((n / 100).toFixed(4)) })}
        />
        {falada ? <Escolha nome={t.campos.modo} desligado={parado} valor={de("modo")} opcoes={lista(opcoes?.modos ?? [], t.modos)} aoMudar={(modo) => aoAjustar({ modo }, true)} /> : null}
        <Escolha nome={t.campos.alinhar} desligado={parado} valor={de("alinhar")} opcoes={lista(["esquerda", "centro", "direita"], t.alinhamentos)} aoMudar={(alinhar) => aoAjustar({ alinhar }, true)} />
        <Cor nome={t.campos.fundo} vazia desligado={parado} valor={de("fundo")} aoMudar={(fundo) => aoAjustar({ fundo })} />
        <Escolha nome={t.campos.entrada} desligado={parado} valor={de("entrada")} opcoes={lista(opcoes?.animacoes ?? [], t.animacoes)} aoMudar={(entrada) => aoAjustar({ entrada }, true)} />
        <Escolha nome={t.campos.saida} desligado={parado} valor={de("saida")} opcoes={lista(opcoes?.animacoes ?? [], t.animacoes)} aoMudar={(saida) => aoAjustar({ saida }, true)} />
      </Mais>
    </>
  );
}

const porcento = (n: number) => Math.round(n * 100);

function DaImagem(p: PropsDosCampos) {
  const t = textosDoEstudio().item;
  const { achado: { trilha, item }, linha, opcoes, parado, aoAjustar } = p;
  const de = <T,>(nome: string) => campo<T>("visual", item, nome);
  const arquivo = de<string>("arquivo");
  const video = /\.(mp4|mov|mkv|webm|avi|m4v|mts|m2ts|3gp|wmv|ts)$/i.test(arquivo);
  if (!arquivo) {
    return (
      <>
        <Cor nome={t.campos.cor_lisa} desligado={parado} valor={de("cor_lisa")} aoMudar={(cor_lisa) => aoAjustar({ cor_lisa })} />
        <Tempo {...p} />
      </>
    );
  }
  const foco = de<[number, number, number][]>("foco");
  const mover = (eixo: 1 | 2, n: number) =>
    // Quem escolhe o centro à mão quer ele parado: o caminho que seguia o rosto sai.
    aoAjustar({ foco: [[0, eixo === 1 ? n / 100 : foco[0][1], eixo === 2 ? n / 100 : foco[0][2]]] });
  const entrada = de<{ tipo: string }>("entrada").tipo;
  const comTransicao = (nome: "entrada" | "saida") => (tipo: string) =>
    aoAjustar({ [`${nome}.tipo`]: tipo, [`${nome}.duracao`]: tipo === "corte" ? 0 : Math.max(de<number>(`${nome}.duracao`), Math.round(linha.fps / 3)) }, true);
  return (
    <>
      <Deslizante
        nome={t.campos.zoom} desligado={parado} minimo={1} maximo={3} passo={0.05} valor={Math.max(1, de("zoom"))} dizer={(n) => (n === 1 ? t.normal : null)}
        aoMudar={(zoom) => aoAjustar({ zoom })}
      />
      <Escolha nome={t.campos.tratamento} desligado={parado} valor={de("cor")} opcoes={lista(["", ...(opcoes?.cores.map((c) => c.id) ?? [])], t.cores)} aoMudar={(cor) => aoAjustar({ cor }, true)} />
      <Escolha
        nome={t.campos.movimento} desligado={parado} valor={de("movimento.tipo")} opcoes={lista(opcoes?.movimentos ?? [], t.movimentos)}
        aoMudar={(tipo) => aoAjustar({ "movimento.tipo": tipo }, true)}
      />
      {video ? <Volume valor={de("volume_db")} parado={parado} podeCalar aoMudar={(volume_db) => aoAjustar({ volume_db })} /> : null}
      <Tempo {...p} />
      <Mais>
        <Deslizante nome={t.campos.foco_x} unidade="%" desligado={parado} minimo={0} maximo={100} valor={porcento(foco[0][1])} aoMudar={(n) => mover(1, n)} />
        <Deslizante nome={t.campos.foco_y} unidade="%" desligado={parado} minimo={0} maximo={100} valor={porcento(foco[0][2])} aoMudar={(n) => mover(2, n)} />
        <Escolha nome={t.campos.encaixe} desligado={parado} valor={de("encaixe")} opcoes={lista(opcoes?.encaixes ?? [], t.encaixes)} aoMudar={(encaixe) => aoAjustar({ encaixe }, true)} />
        {de<string>("movimento.tipo") !== "parado" ? (
          <Deslizante nome={t.campos.forca} unidade="%" desligado={parado} minimo={0} maximo={50} valor={porcento(de("movimento.forca"))} aoMudar={(n) => aoAjustar({ "movimento.forca": n / 100 })} />
        ) : null}
        {de<string>("cor") ? (
          <Deslizante nome={t.campos.forca_da_cor} unidade="%" desligado={parado} minimo={0} maximo={100} passo={5} valor={porcento(de("forca_da_cor"))} aoMudar={(n) => aoAjustar({ forca_da_cor: n / 100 })} />
        ) : null}
        {trilha.papel === "principal" ? null : (
          <Deslizante nome={t.campos.opacidade} unidade="%" desligado={parado} minimo={0} maximo={90} passo={5} valor={100 - porcento(de("opacidade"))} aoMudar={(n) => aoAjustar({ opacidade: Number((1 - n / 100).toFixed(2)) })} />
        )}
        <Escolha nome={t.campos.entrada} desligado={parado} valor={entrada} opcoes={lista(opcoes?.transicoes ?? [], t.transicoes)} aoMudar={comTransicao("entrada")} />
        <Escolha nome={t.campos.saida} desligado={parado} valor={de<{ tipo: string }>("saida").tipo} opcoes={lista(opcoes?.transicoes ?? [], t.transicoes)} aoMudar={comTransicao("saida")} />
      </Mais>
    </>
  );
}

/** De −40 a +24 dB. Num vídeo, sem valor é sem som. */
function Volume({ valor, parado, podeCalar, aoMudar }: { valor: number | null; parado: boolean; podeCalar?: boolean; aoMudar: (valor: number | null) => void }) {
  const t = textosDoEstudio();
  const mudo = valor === null;
  return (
    <div className="controle-volume">
      <Deslizante
        nome={t.item.campos.volume} unidade="dB" desligado={parado || mudo} minimo={-40} maximo={24} passo={1} valor={Math.max(-40, Math.round(valor ?? 0))}
        dizer={() => (mudo ? t.item.mudo : null)} aoMudar={aoMudar}
      />
      {podeCalar ? (
        <button type="button" className="so-icone" aria-pressed={mudo} aria-label={mudo ? t.palco.comSom : t.palco.semSom} disabled={parado} onClick={() => aoMudar(mudo ? 0 : null)}>
          <Icone nome={mudo ? "mudo" : "som"} />
        </button>
      ) : null}
    </div>
  );
}

function DoSom(p: PropsDosCampos) {
  const t = textosDoEstudio().item;
  const { achado: { trilha, item }, linha, parado, aoAjustar } = p;
  const de = <T,>(nome: string) => campo<T>("som", item, nome);
  const s = (quadros: number) => Number((quadros / linha.fps).toFixed(1));
  return (
    <>
      <Volume valor={de("volume_db")} parado={parado} aoMudar={(volume_db) => aoAjustar({ volume_db: volume_db ?? -60 })} />
      {trilha.papel === "musica" ? (
        <Deslizante
          nome={t.campos.abaixa_na_fala} unidade="dB" desligado={parado} minimo={0} maximo={30} passo={1} valor={Math.round(de<number>("abaixa_na_fala"))}
          aoMudar={(abaixa_na_fala) => aoAjustar({ abaixa_na_fala })}
        />
      ) : null}
      <Tempo {...p} />
      <Mais>
        <Deslizante nome={t.campos.sobe} unidade="s" desligado={parado} minimo={0} maximo={5} passo={0.1} valor={Math.min(5, s(de("sobe")))} aoMudar={(n) => aoAjustar({ sobe: Math.min(item.duracao, Math.round(n * linha.fps)) })} />
        <Deslizante nome={t.campos.desce} unidade="s" desligado={parado} minimo={0} maximo={5} passo={0.1} valor={Math.min(5, s(de("desce")))} aoMudar={(n) => aoAjustar({ desce: Math.min(item.duracao, Math.round(n * linha.fps)) })} />
      </Mais>
    </>
  );
}

