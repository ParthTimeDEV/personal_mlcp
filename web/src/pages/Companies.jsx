import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useScout } from "../App.jsx";
import { api } from "../api.js";
import { download, nice, safeUrl, shortDate, useAsync } from "../lib.js";
import { Async, Badge, Drawer, Empty, ErrorBanner, PageHead, SourceLink, StatTile } from "../components/ui.jsx";
import { IconDownload, IconExternal } from "../components/icons.jsx";

const STATUS = { confirmed: ["success", "Confirmed"], not_confirmed: ["warning", "Not confirmed"] };

function Status({ v }) {
  if (!v) return <Badge>Not checked</Badge>;
  const [tone, label] = STATUS[v.status] || ["neutral", v.status];
  return <Badge tone={tone}>{label}</Badge>;
}

function Logo({ logo, name, size = 40 }) {
  const [ok, setOk] = useState(true);
  const src = safeUrl(logo?.url);
  const style = { width: size, height: size };
  if (!src || !ok) return <div className="company-logo placeholder" style={style} aria-hidden>{name.slice(0, 1)}</div>;
  return <img className="company-logo" style={style} src={src} alt="" onError={() => setOk(false)} />;
}

const viewUrl = (runId, id) => `/view/${encodeURIComponent(runId)}/${encodeURIComponent(id)}`;
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function CompanyRow({ profile, runId, onOpen }) {
  const website = safeUrl(profile.website);
  const confirmed = profile.confirmed_item_ids.length;
  return (
    <article className="company-row">
      <Logo logo={profile.logo} name={profile.name} />
      <div className="company-main">
        <button className="company-name" onClick={onOpen}>{profile.name}</button>
        <div className="company-meta">
          {website ? <a href={website} target="_blank" rel="noopener noreferrer">{website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")}</a>
                   : <span className="muted">No website on file</span>}
          <span className="sep" aria-hidden>·</span>
          <span>{plural(profile.item_ids.length, "item")}</span>
          <span className="sep" aria-hidden>·</span>
          <span>{plural(profile.source_ids.length, "source")}</span>
        </div>
        <div className="badges">
          <Badge tone={confirmed ? "success" : "neutral"}>{confirmed} confirmed</Badge>
          {Object.keys(profile.event_types).slice(0, 3).map((e) => <Badge key={e}>{nice(e)}</Badge>)}
        </div>
      </div>
      <div className="company-actions">
        <a className="btn btn-secondary btn-sm" href={viewUrl(runId, profile.company_id)} target="_blank" rel="noopener noreferrer">
          View report <IconExternal />
        </a>
        <button className="btn btn-secondary btn-sm" onClick={onOpen}>Details</button>
      </div>
    </article>
  );
}

function CompanyDetails({ profile, items, runId }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const mine = profile.item_ids.map((id) => items[id]).filter(Boolean);

  const report = async (fmt) => {
    setBusy(fmt);
    setError(null);
    try { download(await api.companyReport(runId, profile.company_id, fmt), `${profile.company_id}_${runId}.${fmt}`); }
    catch (e) { setError(e); }
    setBusy(null);
  };

  return (
    <>
      <div className="drawer-actions">
        <a className="btn btn-primary btn-sm" href={viewUrl(runId, profile.company_id)} target="_blank" rel="noopener noreferrer">View report <IconExternal /></a>
        <button className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => report("pdf")}><IconDownload />{busy === "pdf" ? "Building..." : "PDF"}</button>
        <button className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => report("pptx")}><IconDownload />{busy === "pptx" ? "Building..." : "PowerPoint"}</button>
      </div>
      {error && <ErrorBanner error={error} />}

      <div className="stat-grid compact">
        <StatTile label="Items" value={profile.item_ids.length} />
        <StatTile label="Confirmed" value={profile.confirmed_item_ids.length} />
        <StatTile label="Sources" value={profile.source_ids.length} />
      </div>

      <section className="drawer-section">
        <h3>Contact details</h3>
        {profile.contacts.length === 0 && <p className="small">None yet. Company website: {profile.profile_status}.</p>}
        <ul className="plain">
          {profile.contacts.map((c) => (
            <li key={`${c.kind}-${c.value}`}>
              <div className="kv"><span className="k">{c.kind}</span><span className="v">{c.value}</span><Status v={c.validation} /></div>
              {c.found_on?.[0] && <SourceLink url={c.found_on[0]}>Where found</SourceLink>}
            </li>
          ))}
        </ul>
      </section>

      <section className="drawer-section">
        <h3>News and facts</h3>
        <ul className="plain timeline">
          {mine.map((i) => (
            <li key={i.id}>
              <div className="tl-meta">
                <span>{shortDate(i.published_at) || "No date"}</span>
                <span className="sep" aria-hidden>·</span>
                <span>{nice(i.event_type) || "other"}</span>
                <Status v={i.validation} />
              </div>
              <div className="tl-title">{i.title}</div>
              {i.key_facts?.[0] && <p className="small">{i.key_facts[0]}</p>}
              <div className="tl-foot">
                <span className="small muted">
                  {(i.validation?.status === "confirmed" ? i.validation.criteria_met : i.validation?.reasons || []).join("; ")}
                </span>
                <SourceLink url={i.source_url}>Source</SourceLink>
              </div>
            </li>
          ))}
        </ul>
      </section>

      {profile.images.length > 0 && (
        <section className="drawer-section">
          <h3>Images (links only)</h3>
          <ul className="plain">
            {profile.images.map((img) => <li key={img.url}><SourceLink url={img.url}>{img.alt || "Image"}</SourceLink></li>)}
          </ul>
        </section>
      )}
    </>
  );
}

/** True when the window is at least `px` wide; follows resizes. */
function useWide(px) {
  const query = `(min-width: ${px}px)`;
  const [wide, setWide] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const m = window.matchMedia(query);
    const on = () => setWide(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, [query]);
  return wide;
}

/** Wide screens: company index on the left, the chosen company's details on the right. */
function SplitView({ companies, items, runId, selectedId, onSelect }) {
  const open = companies.find((p) => p.company_id === selectedId) || companies[0];
  const website = safeUrl(open.website);
  return (
    <div className="split">
      <nav className="split-index" aria-label="Companies in this run">
        <div className="split-index-head">
          <span>Company</span><span>Items</span>
        </div>
        <ol>
          {companies.map((p) => (
            <li key={p.company_id}>
              <button className={`split-item ${p.company_id === open.company_id ? "on" : ""}`}
                      aria-current={p.company_id === open.company_id ? "true" : undefined}
                      onClick={() => onSelect(p.company_id)}>
                <span className="split-name">{p.name}</span>
                <span className="split-meta">{Object.keys(p.event_types).slice(0, 2).map(nice).join(", ") || "other"}</span>
                <span className="split-count">{p.item_ids.length}</span>
              </button>
            </li>
          ))}
        </ol>
      </nav>
      <section className="split-detail" aria-live="polite">
        <header className="split-detail-head">
          <Logo logo={open.logo} name={open.name} size={48} />
          <div className="split-title">
            <h2>{open.name}</h2>
            <div className="company-meta">
              {website ? <a href={website} target="_blank" rel="noopener noreferrer">{website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")}</a>
                       : <span>No website on file</span>}
            </div>
          </div>
        </header>
        <div className="split-detail-body">
          <CompanyDetails key={open.company_id} profile={open} items={items} runId={runId} />
        </div>
      </section>
    </div>
  );
}

export default function Companies() {
  const { runId } = useScout();
  const state = useAsync(() => (runId ? api.companies(runId) : Promise.resolve(null)), [runId]);
  const [params, setParams] = useSearchParams();
  const [openId, setOpenId] = useState(null);
  const opened = useRef(null); // the company a link already opened, so closing it does not reopen it
  const wide = useWide(1100);
  // closing the drawer also clears ?name= / ?id=, so a link from the Overview opens it only once
  const close = useCallback(() => { setOpenId(null); setParams({}, { replace: true }); }, [setParams]);
  return (
    <>
      <PageHead kicker="Company-wise" title="Companies">
        Every company found in this run with its news, which facts are confirmed and why, its contact details and a
        one-page report.
      </PageHead>
      <Async state={state} loading="Grouping the run by company...">
        {(data) => {
          if (!data) return <Empty>No results yet.</Empty>;
          const { index, items } = data;
          const confirmed = Object.values(items).filter((i) => i.validation?.status === "confirmed").length;
          // ?name= comes from the Overview's "Most active companies"; ?id= keeps the choice when the page reloads
          const fromUrl = index.companies.find((p) => p.company_id === params.get("id") || p.name === params.get("name"));
          const select = (id) => setParams({ id }, { replace: true });
          const open = index.companies.find((p) => p.company_id === openId);
          return (
            <>
              <div className="stat-grid">
                <StatTile label="Companies" value={index.companies.length} />
                <StatTile label="Items" value={Object.keys(items).length} />
                <StatTile label="Confirmed" value={confirmed} />
                <StatTile label="No company found" value={index.unattributed_item_ids.length} />
              </div>
              {index.companies.length === 0 ? <Empty>No company was found in this run.</Empty> : wide ? (
                <SplitView companies={index.companies} items={items} runId={runId}
                           selectedId={fromUrl?.company_id} onSelect={select} />
              ) : (
                <div className="company-list">
                  {index.companies.map((p) => (
                    <CompanyRow key={p.company_id} profile={p} runId={runId} onOpen={() => setOpenId(p.company_id)} />
                  ))}
                </div>
              )}
              <details className="disclosure">
                <summary>How Confirmed and Not confirmed are decided</summary>
                <ul>{index.criteria.map((c) => <li key={c}>{c}</li>)}</ul>
              </details>
              <p className="small muted">
                Contacts and logos appear after <span className="mono">python -m atlas.companies --fetch-profiles</span>.
              </p>
              {!wide && (
                <Drawer open={!!open} onClose={close} title={open?.name}
                        subtitle={open && (safeUrl(open.website)
                          ? <a href={safeUrl(open.website)} target="_blank" rel="noopener noreferrer">{open.website}</a>
                          : "No website on file")}>
                  {open && <CompanyDetails profile={open} items={items} runId={runId} />}
                </Drawer>
              )}
              {!wide && fromUrl && <OpenOnce id={fromUrl.company_id} opened={opened} onOpen={setOpenId} />}
            </>
          );
        }}
      </Async>
    </>
  );
}

/** On narrow screens, a link from the Overview opens that company's drawer once. */
function OpenOnce({ id, opened, onOpen }) {
  useEffect(() => {
    if (opened.current !== id) { opened.current = id; onOpen(id); }
  }, [id, opened, onOpen]);
  return null;
}
