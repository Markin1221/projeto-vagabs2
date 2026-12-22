"use client";
import { useEffect, useState } from "react";
import { api, mensagemDeErro } from "../lib";
import { numeroBR } from "../conferencia/numero";
import "../conferencia/conferencia.css";

const PCTS = [["fgts_pct", "FGTS %"], ["passagem_pct", "Passagem %"], ["periculosidade_pct", "Periculosidade %"], ["insalubridade_pct", "Insalubridade %"]];
const texto = (v, vezes = 1) => (v == null ? "" : (v * vezes).toLocaleString("pt-BR", { maximumFractionDigits: 2, useGrouping: false }));

function Linha({ f, regras, aoSalvar }) {
  const inicial = () => ({ salario: texto(f.salario), aprendiz: f.aprendiz, ...Object.fromEntries(PCTS.map(([k]) => [k, texto(f[k], 100)])) });
  const [d, setD] = useState(inicial);
  const [salvando, setSalvando] = useState(false);
  const antes = inicial();
  const mudou = Object.keys(d).some((k) => d[k] !== antes[k]);
  const salario = numeroBR(d.salario);
  const pcts = Object.fromEntries(PCTS.map(([k]) => { const n = numeroBR(d[k]); return [k, n === null ? null : n / 100]; }));
  const ruim = (v, max) => v !== null && !(v >= 0 && v <= max);
  const invalido = ruim(salario, Infinity) || Object.values(pcts).some((v) => ruim(v, 1));
  const geral = (k) => texto(regras?.[k === "fgts_pct" && d.aprendiz ? "fgts_aprendiz_pct" : k], 100);
  async function salvar(e) {
    e.preventDefault();
    if (!mudou || invalido) return;
    setSalvando(true);
    await aoSalvar({ ...f, ...pcts, salario, aprendiz: d.aprendiz });
    setSalvando(false);
  }
  const id = `func-${f.id}`;
  return (
    <tr>
      <td>{f.nome}{f.cargo && <small className="cf-como">{f.cargo}</small>}<form id={id} onSubmit={salvar} /></td>
      <td><input form={id} style={{ width: 110 }} inputMode="decimal" aria-label={`Salário base de ${f.nome}`} value={d.salario} onChange={(e) => setD({ ...d, salario: e.target.value })} /></td>
      {PCTS.map(([k, t]) => (
        <td key={k}><input form={id} style={{ width: 80 }} inputMode="decimal" aria-label={`${t} de ${f.nome}`} aria-invalid={ruim(pcts[k], 1)}
          placeholder={geral(k)} value={d[k]} onChange={(e) => setD({ ...d, [k]: e.target.value })} /></td>))}
      <td><input type="checkbox" aria-label={`${f.nome} é jovem aprendiz`} checked={d.aprendiz} onChange={(e) => setD({ ...d, aprendiz: e.target.checked })} /></td>
      <td><button type="submit" form={id} className="btn mini" disabled={!mudou || invalido || salvando}>Salvar</button></td>
    </tr>
  );
}

export default function Funcionarios() {
  const [funcs, setFuncs] = useState(null);
  const [regras, setRegras] = useState(null);
  const [busca, setBusca] = useState("");
  const [msg, setMsg] = useState("");
  const [erro, setErro] = useState("");

  useEffect(() => {
    api("/conferencia-folha/funcionarios").then(setFuncs).catch((x) => setErro(mensagemDeErro(x)));
    api("/conferencia-folha/parametros").then(setRegras).catch((x) => setErro(mensagemDeErro(x)));
  }, []);

  async function salvar(dados) {
    setErro(""); setMsg("");
    try {
      const novo = await api(`/conferencia-folha/funcionarios/${dados.id}`, { method: "PUT", body: JSON.stringify(dados) });
      setFuncs((l) => l.map((x) => (x.id === novo.id ? novo : x)));
      setMsg(`${novo.nome}: salvo.`);
    } catch (x) { setErro(mensagemDeErro(x)); }
  }
  const lista = (funcs || []).filter((f) => f.nome.toLowerCase().includes(busca.toLowerCase()));

  return (
    <section className="painel">
      <div className="cf-cab">
        <div><h2>Funcionários</h2><p>Porcentagem em branco usa a regra geral (o número em cinza). O adiantamento é 40% para todos.</p></div>
        <input type="search" placeholder="Buscar pelo nome" aria-label="Buscar pelo nome" value={busca} onChange={(e) => setBusca(e.target.value)} style={{ maxWidth: 280 }} />
      </div>
      {erro && <div className="faixa-erro" role="alert">{erro}</div>}
      {msg && <p className="msg" role="status">{msg}</p>}
      {!funcs ? !erro && <p className="mudo">Carregando…</p> : funcs.length === 0
        ? <p className="mudo">Nenhum funcionário ainda. Envie o PDF na Conferência e use “Criar todos”.</p>
        : (
          <div className="tabela-rolo"><table className="tabela">
            <thead><tr><th>Nome</th><th>Salário base</th>{PCTS.map(([k, t]) => <th key={k}>{t}</th>)}<th>Jovem</th><th /></tr></thead>
            <tbody>{lista.map((f) => <Linha key={f.id} f={f} regras={regras} aoSalvar={salvar} />)}</tbody>
          </table></div>)}
    </section>
  );
}
