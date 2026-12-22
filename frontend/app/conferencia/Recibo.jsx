"use client";
import { useEffect, useRef, useState } from "react";
import { fmt } from "../lib";
import { Fechar, Chevron, Olho } from "../ui/Icones";
import { chaveMarca, valorCerto } from "./numero";
import VisorPdf from "./VisorPdf";

const SITUACAO = { ok: "Certo", erro: "Errado", conferir: "Conferir", info: "Informativo", sem_regra: "Sem regra" };
const CAMPO = { salario: "salário", plano_odonto: "plano odontológico", plano_saude: "plano de saúde" };

const semAcento = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(/\s+/)
  .filter((w) => w && !["da", "de", "do", "das", "dos", "e"].includes(w)).join(" ");

function refTexto(e) {
  if (e?.referencia == null) return "";
  return e.referencia.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

// Tabela "no PDF × esperado". Vale o que o sistema conferiu; se ela discordar de uma linha, muda ali mesmo.
// Ao marcar como errada, digita o valor certo e ele vai para o texto da contadora.
function Tabela({ f, marcas, aoMarcar, aoDigitar, aoAtualizarCadastro }) {
  const r = f.recibo;
  const eventoDe = (c) => r.eventos.find((e) => e.codigo === c.codigo && e.descricao === c.item);
  return (
    <div className="tabela-rolo"><table className="tabela cf-tabela">
      <thead><tr><th>Evento</th><th className="d">Ref.</th><th className="d">No PDF</th><th className="d">Esperado</th><th>Situação</th></tr></thead>
      <tbody>{f.checagens.map((c, i) => {
        const m = marcas[chaveMarca(f.codigo, c)];
        const st = m?.tipo === "erro" ? "erro" : m?.tipo === "certo" ? "ok" : c.status;
        const esperado = c.esperado ?? c.sugestao;
        const certo = valorCerto(c, m);
        return (
          <tr key={i} className={"cf-" + st}>
            <td><span className="cf-ev">{c.codigo && <code>{c.codigo}</code>}{c.item}</span>
              {c.como && <small className="cf-como">{c.como}</small>}</td>
            <td className="d num">{refTexto(eventoDe(c))}</td>
            <td className="d num">{c.no_pdf == null ? <span className="mudo">falta</span> : fmt(c.no_pdf)}</td>
            <td className="d num">{esperado == null ? "—" : <>{fmt(esperado)}{c.esperado == null && <small className="mudo"> sugestão</small>}</>}</td>
            <td>
              <span className={"selo " + st}>{m ? (m.tipo === "erro" ? "Marcado como erro" : "Marcado como certo") : SITUACAO[c.status]}</span>
              <div className="cf-acoes">
                {/* o que o sistema diz vale; só muda se ela discordar. "Conferir" é o único que pede uma escolha */}
                {!m && c.status === "conferir" && <>
                  <button type="button" className="btn mini" onClick={() => aoMarcar(f, c, "certo")}>Está certo</button>
                  <button type="button" className="btn mini" onClick={() => aoMarcar(f, c, "erro")}>Está errado</button></>}
                {!m && c.status !== "conferir" && (
                  <button type="button" className="link-mini" onClick={() => aoMarcar(f, c, c.status === "erro" ? "certo" : "erro")}>
                    {c.status === "erro" ? "Na verdade está certo" : "Está errado?"}</button>)}
                {m && <button type="button" className="link-mini" onClick={() => aoMarcar(f, c, m.tipo)}>Desfazer</button>}
                {c.campo && c.status !== "ok" && !m && f.funcionario_id && c.valor_pdf_cadastro != null && (
                  <button type="button" className="btn mini" title={`Grava ${fmt(c.valor_pdf_cadastro)} como ${CAMPO[c.campo]} no cadastro`}
                    onClick={() => aoAtualizarCadastro(f, c)}>PDF está certo: atualizar cadastro</button>)}
              </div>
              {m?.tipo === "erro" && (
                <label className="cf-certo">Valor certo
                  <input inputMode="decimal" value={m.valor} placeholder="ex.: 1.234,56" aria-invalid={!Number.isFinite(certo)} autoFocus
                    onChange={(e) => aoDigitar(f, c, e.target.value)} /></label>)}
            </td>
          </tr>);
      })}</tbody>
    </table></div>
  );
}

// Tela cheia: o recibo grande à esquerda e a conta à direita, com Anterior/Próximo, para conferir sem imprimir.
function Grande({ f, url, alvo, aoVerPagina, posicao, aoAndar, onClose, ...tabela }) {
  const acoes = useRef({}); // as funções mudam a cada render; o atalho de teclado lê sempre a atual
  acoes.current = { aoAndar, onClose };
  useEffect(() => {
    const tecla = (e) => {
      if (e.key === "Escape") acoes.current.onClose();
      if (e.target.tagName === "INPUT") return;
      if (e.key === "ArrowRight" || e.key === "PageDown") acoes.current.aoAndar(1);
      if (e.key === "ArrowLeft" || e.key === "PageUp") acoes.current.aoAndar(-1);
    };
    document.addEventListener("keydown", tecla);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", tecla); document.body.style.overflow = ""; };
  }, []);
  return (
    <div className="cf-grande" role="dialog" aria-modal="true" aria-label={`Recibo de ${f.nome}`}>
      <header>
        <div><b>{f.nome}</b><span className="mudo"> · líquido R$ {fmt(f.recibo.liquido)} · {posicao}</span></div>
        <div className="cf-grande-nav">
          <button type="button" className="btn" onClick={() => aoAndar(-1)}><Chevron style={{ transform: "rotate(180deg)" }} />Anterior</button>
          <button type="button" className="btn" onClick={() => aoAndar(1)}>Próximo<Chevron /></button>
          <button type="button" className="icone" onClick={onClose} aria-label="Fechar"><Fechar /></button>
        </div>
      </header>
      <div className="cf-grande-corpo">
        <VisorPdf url={url} alvo={alvo} aoVerPagina={aoVerPagina} titulo="Recibos em tamanho grande" />
        <div className="cf-grande-conta"><Tabela f={f} {...tabela} /></div>
      </div>
    </div>
  );
}

// Um funcionário: a conta de cada evento (no PDF × esperado) e, ao lado, a página dele no PDF.
export default function Recibo({ f, url, alvo, aoVerPagina, substituido, funcs, marcas, aoMarcar, aoDigitar, aoAtualizarCadastro, aoVincular, aoMarcarAprendiz, aoAndar, posicao }) {
  const [vinculo, setVinculo] = useState("");
  const [grande, setGrande] = useState(false);
  const r = f.recibo;
  const cadastro = funcs.find((x) => x.id === f.funcionario_id);
  const livres = funcs.filter((x) => !x.codigo_folha && !x.fora_da_folha);
  const tabela = { marcas, aoMarcar, aoDigitar, aoAtualizarCadastro };

  return (
    <div className="cf-recibo">
      <div className="cf-recibo-cab">
        <div><h3>{f.nome}</h3>
          <p className="mudo">{r.cargo} · {r.departamento} · código {f.codigo}{f.situacao !== "ATIVO" && <> · <b>{f.situacao.toLowerCase()}</b></>}</p>
          {semAcento(r.nome) !== semAcento(f.nome) && f.funcionario_id && (
            <p className="cf-obs">No PDF: <b>{r.nome}</b>. Confira se é a mesma pessoa do cadastro (a conta e o CPF dela vão para a planilha).</p>)}
          {r.obs && <p className="cf-obs">{r.obs}</p>}
          {cadastro && (
            <label className="marca"><input type="checkbox" checked={!!cadastro.aprendiz} onChange={(e) => aoMarcarAprendiz(f, e.target.checked)} />
              Jovem aprendiz</label>)}</div>
        <div className="cf-liq"><span>Líquido</span><b>R$ {fmt(r.liquido)}</b>
          {url && <button type="button" className="btn primario" onClick={() => setGrande(true)}><Olho />Ver recibo grande</button>}</div>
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
        <Tabela f={f} {...tabela} />
        {url && (
          <div className="cf-pdf">
            {substituido && <p className="cf-obs">Este recibo foi trocado pelo PDF corrigido; aqui aparece o PDF que você está olhando.</p>}
            <VisorPdf url={url} alvo={alvo} aoVerPagina={aoVerPagina} titulo="Recibos" />
            <a className="link-mini" href={url} target="_blank" rel="noreferrer">Abrir o PDF em outra aba</a>
          </div>)}
      </div>
      {grande && url && <Grande f={f} url={url} alvo={alvo} aoVerPagina={aoVerPagina} posicao={posicao} aoAndar={aoAndar}
        onClose={() => setGrande(false)} {...tabela} />}
    </div>
  );
}
