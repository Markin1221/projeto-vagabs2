"use client";
import { useEffect, useState } from "react";
import Modal from "../ui/Modal";
import Soltar from "../ui/Soltar";
import { Lapis, Lixo, Mais } from "../ui/Icones";
import { API, api, autFetch, fmt, mensagemDeErro } from "../lib";

const FORMAS = { conta: "Conta", dinheiro: "Dinheiro", pix: "PIX", cheque: "Cheque", transferencia: "Transferência" };
const VAZIO = { nome: "", codigo_folha: "", cargo: "", salario: "", status: "ATIVO", forma_pagamento: "conta", conta: "", cpf: "", chave_pix: "",
  agencia: "", banco_obs: "", insalubridade: false, periculosidade: false, quebra_caixa: false, tem_passagem: false, aprendiz: false,
  plano_odonto: 0, plano_saude: 0, fora_da_folha: false, valor_fixo: "", ordem: 1000 };
const MARCAS = [["insalubridade", "Insalubridade"], ["periculosidade", "Periculosidade"], ["quebra_caixa", "Quebra de caixa"],
  ["tem_passagem", "Tem passagem"], ["aprendiz", "Jovem aprendiz (FGTS 2%)"], ["fora_da_folha", "Recebe sem recibo (diretoria, conselho…)"]];
const PARAMS = [["salario_minimo", "Salário mínimo"], ["quebra_caixa_valor", "Quebra de caixa (R$)"], ["insalubridade_pct", "Insalubridade (fração do mínimo)"],
  ["periculosidade_pct", "Periculosidade (fração)"], ["adicional_noturno_pct", "Adicional noturno (fração)"], ["passagem_pct", "Passagem (fração)"],
  ["adiantamento_pct", "Adiantamento (fração)"], ["fgts_pct", "FGTS"], ["fgts_aprendiz_pct", "FGTS aprendiz"], ["tolerancia", "Tolerância (R$)"]];

const num = (v) => (v === "" || v == null ? null : Number(String(v).replace(",", ".")));

function FormFuncionario({ edit, aoSalvar, onClose }) {
  const [d, setD] = useState({ ...VAZIO, ...edit, salario: edit.salario ?? "", valor_fixo: edit.valor_fixo ?? "", codigo_folha: edit.codigo_folha ?? "" });
  const [erro, setErro] = useState("");
  const muda = (k) => (e) => setD({ ...d, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  async function salvar() {
    setErro("");
    const corpo = { ...d, salario: num(d.salario), valor_fixo: num(d.valor_fixo), plano_odonto: num(d.plano_odonto) || 0,
      plano_saude: num(d.plano_saude) || 0, ordem: Number(d.ordem) || 1000, codigo_folha: d.codigo_folha.trim() || null };
    try {
      await api(edit.id ? `/conferencia-folha/funcionarios/${edit.id}` : "/conferencia-folha/funcionarios",
        { method: edit.id ? "PUT" : "POST", body: JSON.stringify(corpo) });
      aoSalvar();
    } catch (x) { setErro(mensagemDeErro(x)); }
  }
  const campo = (k, rotulo, extra = {}) => <label key={k}>{rotulo}<input value={d[k] ?? ""} onChange={muda(k)} {...extra} /></label>;
  return (
    <Modal titulo={edit.id ? "Editar funcionário" : "Novo funcionário"} onClose={onClose} largo
      rodape={<><button type="button" className="btn" onClick={onClose}>Cancelar</button>
        <button type="button" className="btn primario" disabled={!d.nome.trim()} onClick={salvar}>Salvar</button></>}>
      <div className="grade-form">
        <label className="duas">Nome<input value={d.nome} onChange={muda("nome")} /></label>
        {campo("cargo", "Cargo")}
        {campo("codigo_folha", "Código na folha", { placeholder: "ex.: 000147" })}
        {campo("salario", "Salário", { inputMode: "decimal" })}
        <label>Situação<select value={d.status} onChange={muda("status")}><option value="ATIVO">Ativo</option><option value="AFASTADO">Afastado</option></select></label>
        <label>Forma de pagamento<select value={d.forma_pagamento} onChange={muda("forma_pagamento")}>
          {Object.entries(FORMAS).map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>
        {campo("ordem", "Ordem na planilha", { inputMode: "numeric" })}
        {campo("conta", "Conta")}{campo("cpf", "CPF / CNPJ")}{campo("agencia", "Agência")}{campo("chave_pix", "Chave PIX")}
        {campo("banco_obs", "Banco / observação")}
        {campo("plano_odonto", "Plano odontológico (R$)", { inputMode: "decimal" })}{campo("plano_saude", "Plano de saúde (R$)", { inputMode: "decimal" })}
        {campo("valor_fixo", "Valor fixo (sem recibo)", { inputMode: "decimal" })}
        <div className="cf-marcas">{MARCAS.map(([k, t]) => <label key={k} className="marca"><input type="checkbox" checked={!!d[k]} onChange={muda(k)} />{t}</label>)}</div>
      </div>
      {erro && <p className="msg ruim">{erro}</p>}
    </Modal>
  );
}

function Regras() {
  const [p, setP] = useState(null);
  const [msg, setMsg] = useState("");
  useEffect(() => { api("/conferencia-folha/parametros").then(setP).catch((x) => setMsg(mensagemDeErro(x))); }, []);
  if (!p) return <p className="mudo">{msg || "Carregando…"}</p>;
  const muda = (k, v) => setP({ ...p, [k]: v });
  async function salvar() {
    setMsg("");
    const corpo = Object.fromEntries(PARAMS.map(([k]) => [k, num(p[k])]));
    corpo.inss_faixas = p.inss_faixas.map(([t, a]) => [num(t), num(a)]);
    corpo.feriados_extras = (Array.isArray(p.feriados_extras) ? p.feriados_extras : String(p.feriados_extras).split(","))
      .map((x) => x.trim()).filter(Boolean);
    corpo.irrf_bloqueia = !!p.irrf_bloqueia;
    try { setP(await api("/conferencia-folha/parametros", { method: "PUT", body: JSON.stringify(corpo) })); setMsg("Regras salvas."); }
    catch (x) { setMsg(mensagemDeErro(x)); }
  }
  return (
    <div className="cf-regras">
      <div className="grade-form">{PARAMS.map(([k, t]) => <label key={k}>{t}<input inputMode="decimal" value={p[k] ?? ""} onChange={(e) => muda(k, e.target.value)} /></label>)}</div>
      <h3 className="cf-h3">INSS (teto da faixa e alíquota)</h3>
      <div className="grade-form">{p.inss_faixas.map(([t, a], i) => (
        <label key={i}>Faixa {i + 1}<span className="cf-par">
          <input aria-label={`Teto da faixa ${i + 1}`} value={t} onChange={(e) => muda("inss_faixas", p.inss_faixas.map((f, j) => (j === i ? [e.target.value, f[1]] : f)))} />
          <input aria-label={`Alíquota da faixa ${i + 1}`} value={a} onChange={(e) => muda("inss_faixas", p.inss_faixas.map((f, j) => (j === i ? [f[0], e.target.value] : f)))} /></span></label>))}</div>
      <label style={{ marginTop: 14 }}>Feriados locais (AAAA-MM-DD ou MM-DD, separados por vírgula)
        <input value={Array.isArray(p.feriados_extras) ? p.feriados_extras.join(", ") : p.feriados_extras}
          onChange={(e) => muda("feriados_extras", e.target.value)} placeholder="ex.: 03-12, 2026-06-24" /></label>
      <label className="marca" style={{ marginTop: 10 }}><input type="checkbox" checked={!!p.irrf_bloqueia} onChange={(e) => muda("irrf_bloqueia", e.target.checked)} />
        Diferença no IRRF conta como erro (deixe desligado até a contadora confirmar a tabela de 2026)</label>
      <div className="form-rodape"><button type="button" className="btn primario" onClick={salvar}>Salvar regras</button>{msg && <span className="msg">{msg}</span>}</div>
    </div>
  );
}

// Cadastro de quem recebe (para conferir e montar a planilha) e as regras de cálculo.
export default function Cadastro({ onClose }) {
  const [aba, setAba] = useState("funcionarios");
  const [funcs, setFuncs] = useState([]);
  const [edit, setEdit] = useState(null);
  const [msg, setMsg] = useState("");
  const [busca, setBusca] = useState("");
  const carregar = () => api("/conferencia-folha/funcionarios").then(setFuncs).catch((x) => setMsg(mensagemDeErro(x)));
  useEffect(() => { carregar(); }, []);

  async function importar(arq) {
    setMsg("");
    const fd = new FormData(); fd.append("arquivo", arq);
    try {
      const r = await autFetch(API + "/conferencia-folha/funcionarios/importar", { method: "POST", body: fd });
      const c = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof c.detail === "string" ? c.detail : "Erro ao importar");
      setMsg(`${c.criados} novo(s), ${c.atualizados} atualizado(s).` + (c.nao_casados?.length ? ` Não achei no cadastro: ${c.nao_casados.join(", ")}.` : ""));
      carregar();
    } catch (x) { setMsg(mensagemDeErro(x)); }
  }
  async function apagar(f) {
    if (!window.confirm(`Apagar ${f.nome} do cadastro?`)) return;
    try { await api(`/conferencia-folha/funcionarios/${f.id}`, { method: "DELETE" }); carregar(); } catch (x) { setMsg(mensagemDeErro(x)); }
  }
  const lista = funcs.filter((f) => f.nome.toLowerCase().includes(busca.toLowerCase()));

  return (
    <Modal titulo="Funcionários e regras" subtitulo="Os dados ficam só no banco do sistema." onClose={onClose} largo>
      <div className="cf-filtro" role="tablist" style={{ marginBottom: 14 }}>
        <button type="button" role="tab" aria-selected={aba === "funcionarios"} className={aba === "funcionarios" ? "ativa" : ""} onClick={() => setAba("funcionarios")}>Funcionários ({funcs.length})</button>
        <button type="button" role="tab" aria-selected={aba === "regras"} className={aba === "regras" ? "ativa" : ""} onClick={() => setAba("regras")}>Regras</button>
      </div>
      {aba === "regras" ? <Regras /> : (
        <>
          <Soltar rotulo="Importar planilha" aceita=".xlsx" aoEscolher={importar} />
          <p className="mudo" style={{ margin: "8px 0 12px" }}>Importe primeiro a planilha FOLHA (quem recebe e como) e depois a CONFERENCIA DE FOLHA (adicionais, passagem e planos). O salário vem do PDF, na conferência.</p>
          {msg && <p className="msg">{msg}</p>}
          <div className="cf-cab" style={{ marginTop: 8 }}>
            <input type="search" placeholder="Buscar pelo nome" value={busca} onChange={(e) => setBusca(e.target.value)} style={{ maxWidth: 280 }} />
            <button type="button" className="btn" onClick={() => setEdit({})}><Mais />Novo</button>
          </div>
          <div className="tabela-rolo alto"><table className="tabela">
            <thead><tr><th>Nome</th><th>Código</th><th className="d">Salário</th><th>Pagamento</th><th>Marcas</th><th /></tr></thead>
            <tbody>{lista.map((f) => (
              <tr key={f.id}>
                <td>{f.nome}{f.status === "AFASTADO" && <span className="chip">afastado</span>}</td>
                <td className="num">{f.codigo_folha || <span className="mudo">—</span>}</td>
                <td className="d num">{f.salario == null ? <span className="mudo">vazio</span> : fmt(f.salario)}</td>
                <td>{FORMAS[f.forma_pagamento]}{f.fora_da_folha && <span className="chip">sem recibo{f.valor_fixo ? ` · ${fmt(f.valor_fixo)}` : ""}</span>}</td>
                <td className="cf-chips">{MARCAS.filter(([k]) => f[k] && k !== "fora_da_folha").map(([k, t]) => <span key={k} className="chip">{t.split(" (")[0]}</span>)}
                  {f.plano_odonto > 0 && <span className="chip">odonto {fmt(f.plano_odonto)}</span>}{f.plano_saude > 0 && <span className="chip">saúde {fmt(f.plano_saude)}</span>}</td>
                <td className="acoes"><button type="button" className="icone" aria-label={`Editar ${f.nome}`} onClick={() => setEdit(f)}><Lapis /></button>
                  <button type="button" className="icone" aria-label={`Apagar ${f.nome}`} onClick={() => apagar(f)}><Lixo /></button></td>
              </tr>))}</tbody>
          </table></div>
        </>)}
      {edit && <FormFuncionario edit={edit} onClose={() => setEdit(null)} aoSalvar={() => { setEdit(null); carregar(); }} />}
    </Modal>
  );
}
