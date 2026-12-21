"use client";
import { useState } from "react";
import { fmt } from "../lib";

const SITUACAO = { ok: "Certo", erro: "Errado", conferir: "Conferir", info: "Informativo", sem_regra: "Sem regra" };
const CAMPO = { salario: "salário", plano_odonto: "plano odontológico", plano_saude: "plano de saúde" };

const semAcento = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(/\s+/)
  .filter((w) => w && !["da", "de", "do", "das", "dos", "e"].includes(w)).join(" ");

export const chaveMarca = (codigo, c) => `${codigo}|${c.codigo || ""}|${c.item}`;

function refTexto(e) {
  if (e?.referencia == null) return "";
  return e.referencia.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

// Um funcionário: a conta de cada evento (no PDF × esperado) e, ao lado, a página dele no PDF.
export default function Recibo({ f, url, funcs, marcas, aoMarcar, aoAtualizarCadastro, aoVincular }) {
  const [vinculo, setVinculo] = useState("");
  const r = f.recibo;
  const eventoDe = (c) => r.eventos.find((e) => e.codigo === c.codigo && e.descricao === c.item);
  const livres = funcs.filter((x) => !x.codigo_folha && !x.fora_da_folha);
  const pagina = (r.pagina ?? 0) + 1;

  return (
    <div className="cf-recibo">
      <div className="cf-recibo-cab">
        <div><h3>{f.nome}</h3>
          <p className="mudo">{r.cargo} · {r.departamento} · código {f.codigo}{f.situacao !== "ATIVO" && <> · <b>{f.situacao.toLowerCase()}</b></>}</p>
          {semAcento(r.nome) !== semAcento(f.nome) && f.funcionario_id && (
            <p className="cf-obs">No PDF: <b>{r.nome}</b>. Confira se é a mesma pessoa do cadastro (a conta e o CPF dela vão para a planilha).</p>)}
          {r.obs && <p className="cf-obs">{r.obs}</p>}</div>
        <div className="cf-liq"><span>Líquido</span><b>R$ {fmt(r.liquido)}</b></div>
      </div>

      {!f.funcionario_id && (
        <div className="cf-aviso">
          <span>Não achei este funcionário no cadastro.</span>
          <select aria-label="Funcionário do cadastro" value={vinculo} onChange={(e) => setVinculo(e.target.value)}>
            <option value="">Criar cadastro novo a partir do recibo</option>
            {livres.map((x) => <option key={x.id} value={x.id}>É o(a) {x.nome}</option>)}</select>
          <button type="button" className="btn primario" onClick={() => aoVincular(f, vinculo ? Number(vinculo) : null)}>{vinculo ? "Vincular" : "Criar"}</button>
        </div>)}

      <div className="cf-duas">
        <div className="tabela-rolo"><table className="tabela cf-tabela">
          <thead><tr><th>Evento</th><th className="d">Ref.</th><th className="d">No PDF</th><th className="d">Esperado</th><th>Situação</th></tr></thead>
          <tbody>{f.checagens.map((c, i) => {
            const m = marcas[chaveMarca(f.codigo, c)];
            const st = m === "erro" ? "erro" : m === "certo" ? "ok" : c.status;
            const esperado = c.esperado ?? c.sugestao;
            return (
              <tr key={i} className={"cf-" + st}>
                <td><span className="cf-ev">{c.codigo && <code>{c.codigo}</code>}{c.item}</span>
                  {c.como && <small className="cf-como">{c.como}</small>}</td>
                <td className="d num">{refTexto(eventoDe(c))}</td>
                <td className="d num">{c.no_pdf == null ? <span className="mudo">falta</span> : fmt(c.no_pdf)}</td>
                <td className="d num">{esperado == null ? "—" : <>{fmt(esperado)}{c.esperado == null && <small className="mudo"> sugestão</small>}</>}</td>
                <td>
                  <span className={"selo " + st}>{m ? (m === "erro" ? "Marcado como erro" : "Marcado como certo") : SITUACAO[c.status]}</span>
                  <div className="cf-acoes">
                    {(c.status === "conferir" || m) && <>
                      <button type="button" className={"btn mini" + (m === "certo" ? " sel" : "")} onClick={() => aoMarcar(f, c, "certo")}>Está certo</button>
                      <button type="button" className={"btn mini" + (m === "erro" ? " sel" : "")} disabled={esperado == null}
                        title={esperado == null ? "Sem valor sugerido para mandar à contadora" : ""} onClick={() => aoMarcar(f, c, "erro")}>É erro</button></>}
                    {c.campo && c.status !== "ok" && f.funcionario_id && c.valor_pdf_cadastro != null && (
                      <button type="button" className="btn mini" title={`Grava ${fmt(c.valor_pdf_cadastro)} como ${CAMPO[c.campo]} no cadastro`}
                        onClick={() => aoAtualizarCadastro(f, c)}>PDF está certo: atualizar cadastro</button>)}
                  </div>
                </td>
              </tr>);
          })}</tbody>
        </table></div>
        {url && (
          <div className="cf-pdf">
            <iframe title={`Recibo de ${f.nome}`} src={`${url}#page=${pagina}&view=FitH`} key={url + pagina} />
            <a className="btn" href={`${url}#page=${pagina}`} target="_blank" rel="noreferrer">Abrir recibo (página {pagina})</a>
          </div>)}
      </div>
    </div>
  );
}
