import { useCallback, useEffect, useRef, useState } from "react";
import { safeUrl } from "../lib.js";
import { Badge, Empty, ErrorBanner, Loading, PageHead } from "../components/ui.jsx";

// "Find more sources" (stage 4, C). Owner: Ragini. Parth adds the route and the menu entry.
// It shows the cost before the click, then up to 3 suggested websites with an Add button.

async function call(path, body) {
  const res = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.error || `Request failed (${res.status})`), { detail: data.detail || "" });
  return data;
}

const TIERS = { 1: "Government", 2: "Competitor", 3: "Trade magazine", 4: "Business news", 5: "Other website" };

export default function FindSources() {
  const [credits, setCredits] = useState(null);
  const [view, setView] = useState({ state: "idle", shortlist: null, error: null });
  const [error, setError] = useState(null);
  const [name, setName] = useState(() => localStorage.getItem("scout-name") || "");
  const [added, setAdded] = useState({});
  const [busy, setBusy] = useState(null);
  const timer = useRef(null);

  const load = useCallback(async () => {
    try {
      const [c, s] = await Promise.all([call("/api/search/credits"), call("/api/sources/shortlist")]);
      setCredits(c); setView(s); setError(null);
      return s.state;
    } catch (e) { setError(e); return "idle"; }
  }, []);

  useEffect(() => { load(); return () => clearTimeout(timer.current); }, [load]);

  const poll = useCallback(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => { if ((await load()) === "running") poll(); }, 3000);
  }, [load]);

  const start = async () => {
    setError(null);
    try {
      await call("/api/sources/find", { confirm: true });
      setView((v) => ({ ...v, state: "running", error: null }));
      poll();
    } catch (e) { setError(e); }
  };

  const add = async (candidate) => {
    if (!name.trim()) { setError(new Error("Enter your name first, so the team knows who added it.")); return; }
    localStorage.setItem("scout-name", name.trim());
    setBusy(candidate.candidate_id); setError(null);
    try {
      await call("/api/sources/add", { candidate_id: candidate.candidate_id, by: name.trim() });
      setAdded((a) => ({ ...a, [candidate.candidate_id]: true }));
    } catch (e) { setError(e); }
    setBusy(null);
  };

  const running = view.state === "running";
  const list = view.shortlist?.candidates || [];
  const notes = view.shortlist?.notes || [];
  const cost = credits?.find_cost;

  let why = null;
  if (credits && !credits.can_find && !running) {
    why = !credits.search_enabled ? "Searching is switched off in the settings."
      : !credits.key_set ? "No search key is set yet. Ask the team to add it."
      : "There are not enough credits left for this search.";
  }

  return (
    <>
      <PageHead kicker="Sources" title="Find more sources">
        Search for news websites we do not use yet. Each suggestion has been checked: it allows automated reading and its terms were read.
        Nothing is added until you click Add.
      </PageHead>
      {error && <ErrorBanner error={error} />}
      {!credits && !error && <Loading>Loading...</Loading>}
      {credits && (
        <div className="panel">
          <div className="panel-row">
            <div className="row-body">
              <div className="row-title">Search for new websites</div>
              <p className="small">
                This uses about <strong>{cost} search credits</strong>. {credits.left_this_month} are left this month.
                {" "}Searches already made are reused for free.
              </p>
              {why && <p className="small muted">{why}</p>}
              {running && <p className="small">Searching and checking websites. This can take a few minutes.</p>}
              {view.state === "failed" && <p className="small">{view.error}</p>}
            </div>
            <div className="row-side">
              <button className="btn btn-primary" disabled={running || !credits.can_find} onClick={start}>
                {running ? "Searching..." : "Find more sources"}
              </button>
            </div>
          </div>
        </div>
      )}

      {view.shortlist && !running && (
        <>
          <h2 className="section-title">Suggestions</h2>
          {list.length > 0 && (
            <label className="field small">Your name{" "}
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="For example Ragini" />
            </label>
          )}
          {list.length === 0 && <Empty>No new website passed every check this time. {notes.join(" ")}</Empty>}
          <div className="panel">
            {list.map((c) => {
              const url = safeUrl(c.url);
              return (
                <article key={c.candidate_id} className="panel-row">
                  <div className="row-body">
                    <div className="badges">
                      <Badge tone="primary">{TIERS[c.tier] || "Website"}</Badge>
                      <Badge tone="success">Allows automated reading</Badge>
                    </div>
                    <div className="row-title">{c.name}</div>
                    {url && <a className="link mono" href={url} target="_blank" rel="noopener noreferrer">{url}</a>}
                    <p className="small">Why: {c.why_wanted}.</p>
                    {c.sample_headline && <p className="small muted">Example headline: {c.sample_headline}</p>}
                  </div>
                  <div className="row-side">
                    {added[c.candidate_id]
                      ? <Badge tone="success">Added. Used from the next run.</Badge>
                      : <button className="btn btn-sm btn-primary" disabled={busy === c.candidate_id} onClick={() => add(c)}>
                          {busy === c.candidate_id ? "Adding..." : "Add"}
                        </button>}
                  </div>
                </article>
              );
            })}
          </div>
        </>
      )}
    </>
  );
}
