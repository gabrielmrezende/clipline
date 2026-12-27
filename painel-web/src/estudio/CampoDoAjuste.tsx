import { Cor, Deslizante, Escolha, Escrita, Icone, Lista, SimNao } from "./campos";
import { iguais, padraoDe } from "./formulario";
import { no, textosDoEstudio } from "./textos";
import type { Ajuste, Valor } from "./tipos";

interface Props {
  ajuste: Ajuste;
  valor: Valor;
  /** O valor do estilo pronto: é para ele que o botão volta. */
  doEstilo: Valor;
  desligado?: boolean;
  aoMudar: (valor: Valor) => void;
}

/** De 0 a 1 é uma parte de alguma coisa: para a pessoa, de 0 a 100%. */
export const emPorcento = ({ minimo = 0, maximo = 0, passo = 1, unidade }: Ajuste) =>
  !unidade && minimo >= 0 && maximo > 0 && maximo <= 1 && passo < 1;

/** O controle de um ajuste da Skill, escolhido só pelo tipo que veio no JSON. */
export function CampoDoAjuste({ ajuste, valor, doEstilo, desligado, aoMudar }: Props) {
  const t = textosDoEstudio().preparo;
  const nome = no(ajuste.nome);
  const mudado = !iguais(valor, doEstilo);
  const base = {
    nome,
    ajuda: no(ajuste.ajuda),
    desligado,
    acao: mudado ? (
      <button type="button" className="controle-voltar" aria-label={t.voltar(nome)} title={t.voltar(nome)} disabled={desligado} onClick={() => aoMudar(doEstilo)}>
        <Icone nome="reverter" tamanho={16} />
      </button>
    ) : null,
  };
  switch (ajuste.tipo) {
    case "numero": {
      const { minimo = 0, maximo = 100, passo = 1, unidade = "" } = ajuste;
      const fator = emPorcento(ajuste) ? 100 : 1;
      const limpo = (n: number) => Number(n.toFixed(6));
      return (
        <Deslizante
          {...base}
          valor={limpo(Number(valor) * fator)}
          minimo={limpo(minimo * fator)}
          maximo={limpo(maximo * fator)}
          passo={limpo(passo * fator)}
          unidade={fator === 100 ? "%" : unidade}
          aoMudar={(n) => aoMudar(limpo(n / fator))}
        />
      );
    }
    case "escolha":
      return (
        <Escolha {...base} valor={String(valor)} opcoes={(ajuste.opcoes ?? []).map((o) => ({ id: o.id, nome: no(o.nome) }))} aoMudar={aoMudar} />
      );
    case "sim_nao":
      return <SimNao {...base} valor={Boolean(valor)} aoMudar={aoMudar} />;
    case "cor":
      return <Cor {...base} valor={String(valor)} vazia={padraoDe(ajuste) === "" || valor === ""} aoMudar={aoMudar} />;
    case "lista":
      return <Lista {...base} valor={Array.isArray(valor) ? valor : []} aoMudar={aoMudar} />;
    default:
      return <Escrita {...base} valor={String(valor)} aoMudar={aoMudar} />;
  }
}
