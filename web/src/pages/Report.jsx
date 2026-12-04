import { useState } from "react";
import { useScout } from "../App.jsx";
import { api } from "../api.js";
import { download, isClientItem, runLabel } from "../lib.js";
import { Async, Empty, ErrorBanner, PageHead, StatTile } from "../components/ui.jsx";
import { IconDownload, IconReport } from "../components/icons.jsx";

const FORMATS = [
  ["pptx", "PowerPoint", "Slides for the meeting: facts, sources and why it matters."],
  ["pdf", "PDF", "The same brief as a document to send or print."],
];

export default function Report() {
  const { envelope, runId } = useScout();
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);

  const build = async (fmt) => {
    setBusy(fmt);
    setError(null);
    try {
      download(await api.report(runId, fmt), `brief_${runId}.${fmt}`);
    } catch (e) { setError(e); }
    setBusy(null);
  };

  return (
    <Async state={envelope} loading="Loading the run...">
      {(env) => {
        if (!env) return <><PageHead kicker="The brief" title="Report" /><Empty>No results yet.</Empty></>;
        const kept = env.items.filter((i) => !isClientItem(i));
        return (
          <>
            <PageHead kicker={`The brief · run of ${runLabel(env.run_id)}`} title="Report">
              One document with three parts: the facts, the sources, and why it matters for Atlas Copco. Facts marked
              Not important are left out.
            </PageHead>
            <div className="stat-grid">
              <StatTile label="Items in the brief" value={kept.length} />
              <StatTile label="Sources with items" value={new Set(kept.map((i) => i.source_id)).size} />
              <StatTile label="Stories" value={(env.stories || []).length} />
            </div>
            {error && <ErrorBanner error={error} />}
            <div className="grid-2">
              {FORMATS.map(([fmt, name, text], n) => (
                <section key={fmt} className="card file-card">
                  <div className="file-head">
                    <div className="file-icon"><IconReport /></div>
                    <div><h3>{name}</h3><p className="card-sub">{text}</p></div>
                  </div>
                  <button className={`btn ${n === 0 ? "btn-accent" : "btn-secondary"}`} disabled={!!busy} onClick={() => build(fmt)}>
                    {busy === fmt ? <><span className="spinner small" /> Building...</> : <><IconDownload /> Download {name}</>}
                  </button>
                </section>
              ))}
            </div>
            <p className="note">The file is built on the server, stored on Databricks and handed to your browser. The app saves nothing on this laptop.</p>
          </>
        );
      }}
    </Async>
  );
}
