import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useScout } from "../App.jsx";
import { countBy, isClientItem, nice, runLabel, searchItems, shortDate } from "../lib.js";
import { Async, Badge, Empty, PageHead, SourceLink } from "../components/ui.jsx";
import { IconSearch } from "../components/icons.jsx";

const LIMIT = 50;
const SUGGESTIONS = ["compressor", "vacuum", "blower", "acquisition", "hydrogen", "dryer"];

function Result({ item }) {
  const meta = [shortDate(item.published_at) || "Date not stated", item.source_name, item.company, item.product].filter(Boolean);
  return (
    <article className="panel-row">
      <div className="row-body">
        <div className="badges">
          {item.label === "fact" ? <Badge tone="success">Fact</Badge> : <Badge>Claim</Badge>}
          {item.event_type && <Badge tone="primary">{nice(item.event_type)}</Badge>}
          {item.technology && <Badge tone="primary">{nice(item.technology)}</Badge>}
          {item.region && <Badge>{item.region}</Badge>}
          {item.via_fallback && <Badge tone="warning">via fallback for {item.fallback_for}</Badge>}
        </div>
        <div className="row-title">{item.title || "(no title)"}</div>
        <div className="row-meta">{meta.map((m, n) => <span key={n}>{n > 0 && <span className="sep" aria-hidden>· </span>}{m}</span>)}</div>
        {item.key_facts?.length > 0 && <ul className="row-facts">{item.key_facts.slice(0, 2).map((f, n) => <li key={n}>{f}</li>)}</ul>}
      </div>
      <div className="row-side"><SourceLink url={item.source_url}>Source</SourceLink></div>
    </article>
  );
}

export default function Search() {
  const { envelope } = useScout();
  const [params, setParams] = useSearchParams();
  const event = params.get("event") || "";
  const label = params.get("label") || "";
  // The box keeps its own text, so typing never waits on the page address; the address follows after a short pause.
  const [q, setQ] = useState(params.get("q") || "");
  const paramsRef = useRef(params);
  paramsRef.current = params;
  useEffect(() => {
    const t = setTimeout(() => {
      const next = new URLSearchParams(paramsRef.current);
      q ? next.set("q", q) : next.delete("q");
      if (next.toString() !== paramsRef.current.toString()) setParams(next, { replace: true });
    }, 300);
    return () => clearTimeout(t);
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (key, value) => {
    if (key === "q") { setQ(value); return; }
    const next = new URLSearchParams(paramsRef.current);
    value ? next.set(key, value) : next.delete(key);
    setParams(next, { replace: true });
  };

  return (
    <>
      <PageHead kicker="Find anything in this run" title="Search">
        Every word must match somewhere: title, company, product, technology, type of news, source or key facts.
      </PageHead>
      <div className="search-box">
        <IconSearch />
        <input id="search-input" className="input" type="search" autoFocus placeholder="Search, for example: rotary screw compressor"
               value={q} onChange={(e) => set("q", e.target.value)} aria-label="Search" />
      </div>
      <Async state={envelope} loading="Loading facts...">
        {(env) => <Results env={env} q={q} event={event} label={label} set={set} />}
      </Async>
    </>
  );
}

function Results({ env, q, event, label, set }) {
  const items = useMemo(() => (env ? env.items.filter((i) => !isClientItem(i)) : []), [env]);
  const events = useMemo(() => countBy(items, "event_type", 12).filter((e) => e.name !== "not stated"), [items]);
  const results = useMemo(() => searchItems(items, q, { event: event || null, label: label || null }), [items, q, event, label]);
  if (!env) return <Empty>No results yet.</Empty>;
  return (
    <>
      <div className="toolbar-split">
        <div className="chips" role="group" aria-label="Type of news">
          <button className={`chip ${!event ? "on" : ""}`} aria-pressed={!event} onClick={() => set("event", "")}>All news</button>
          {events.map((e) => {
            const raw = e.name.replaceAll(" ", "_");
            return (
              <button key={raw} className={`chip ${event === raw ? "on" : ""}`} aria-pressed={event === raw} onClick={() => set("event", event === raw ? "" : raw)}>
                {e.name} <span className="muted">{e.value}</span>
              </button>
            );
          })}
        </div>
        <select className="input" value={label} onChange={(e) => set("label", e.target.value)} aria-label="Facts or claims">
          <option value="">Facts and claims</option><option value="fact">Facts only</option><option value="claim">Claims only</option>
        </select>
      </div>
      <p className="result-count" aria-live="polite">
        {results.length} result{results.length === 1 ? "" : "s"}{results.length > LIMIT ? `, showing the newest ${LIMIT}` : ""}
        {" "}from {items.length} items in the run of {runLabel(env.run_id)}
        {items.length < 20 && <strong> · a small run: choose another in the top bar</strong>}
      </p>
      {results.length ? (
        <div className="panel">{results.slice(0, LIMIT).map((i) => <Result key={i.id} item={i} />)}</div>
      ) : (
        <Empty>
          Nothing matches. Try one broader word:{" "}
          <span className="chips inline">
            {SUGGESTIONS.map((s) => <button key={s} className="chip" onClick={() => set("q", s)}>{s}</button>)}
          </span>
        </Empty>
      )}
    </>
  );
}
