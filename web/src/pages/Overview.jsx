import { useMemo } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useScout } from "../App.jsx";
import { byNewest, countBy, isClientItem, nice, runLabel, shortDate } from "../lib.js";
import { Async, Badge, Empty, PageHead, SectionHead, SourceLink } from "../components/ui.jsx";
import { IconArrow } from "../components/icons.jsx";

// The main places to go from here, as a numbered list (one row per area, the whole row is the link).
const NEXT = [
  ["/search", "Search the findings", "Find any company, product, technology or type of news in this run."],
  ["/companies", "Check each company", "News, confirmed facts, contacts and a one-page report per company."],
  ["/facts", "Review facts and sources", "Mark facts Important or Not important, and confirm the sources you trust."],
  ["/report", "Take the brief", "Build the PowerPoint or PDF for the meeting from the facts you kept."],
];

/** The companies with the most items in the run, with their types of news. */
function topCompanies(items, limit) {
  const by = new Map();
  for (const i of items) {
    if (!i.company) continue;
    const c = by.get(i.company) || { name: i.company, count: 0, types: new Set() };
    c.count += 1;
    if (i.event_type) c.types.add(nice(i.event_type));
    by.set(i.company, c);
  }
  return [...by.values()].map((c) => ({ ...c, types: [...c.types].slice(0, 3) }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)).slice(0, limit);
}

function useChartColors(theme) {
  return useMemo(() => {
    const css = getComputedStyle(document.documentElement);
    const v = (n) => css.getPropertyValue(n).trim();
    return { bar: v("--chart-1"), grid: v("--chart-grid"), text: v("--color-text-muted"), cursor: v("--color-primary-soft") };
  }, [theme]); // eslint-disable-line react-hooks/exhaustive-deps
}

const Tip = ({ active, payload }) =>
  active && payload?.length ? (
    <div className="chart-tip"><strong>{payload[0].payload.name}</strong>: {payload[0].value} fact{payload[0].value === 1 ? "" : "s"}</div>
  ) : null;

function HBar({ data, colors, rows }) {
  const height = Math.max(150, (rows || data.length) * 32 + 28);
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 4 }}>
        <CartesianGrid horizontal={false} stroke={colors.grid} />
        <XAxis type="number" allowDecimals={false} tick={{ fill: colors.text, fontSize: 12 }} axisLine={{ stroke: colors.grid }} tickLine={false} />
        <YAxis type="category" dataKey="name" width={140} tick={{ fill: colors.text, fontSize: 12 }} axisLine={false} tickLine={false} />
        <Tooltip content={<Tip />} cursor={{ fill: colors.cursor }} />
        <Bar dataKey="value" fill={colors.bar} radius={[0, 4, 4, 0]} maxBarSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function Overview() {
  const { envelope, theme } = useScout();
  const colors = useChartColors(theme);
  return (
    <Async state={envelope} loading="Loading the latest run...">
      {(env) => {
        if (!env) {
          return (
            <>
              <PageHead kicker="Compressor market scout" title="Overview" />
              <Empty>No results yet. Open <Link to="/filters">Filters</Link> and press Save and run.</Empty>
            </>
          );
        }
        const items = env.items.filter((i) => !isClientItem(i));
        const read = env.sources.filter((s) => s.kind !== "fallback" && s.items_collected > 0).length;
        const refused = env.sources.filter((s) => s.status !== "working").length;
        const facts = items.filter((i) => i.label === "fact").length;
        const latest = [...items].sort(byNewest).slice(0, 8);
        const bySource = countBy(items, "source_name");
        const byType = countBy(items, "event_type");
        const rows = Math.max(bySource.length, byType.length);
        const active = topCompanies(items, 5);
        return (
          <>
            <header className="blueprint-head">
              <div className="kicker">Run of {runLabel(env.run_id)}</div>
              <h1 className="two-tone">
                <span className="tone">Compressor market intelligence.</span>{" "}
                What moved in North American compression this run, with a source for every item.
              </h1>
              <div className="head-actions">
                <Link to="/report" className="btn btn-accent">Get the brief <IconArrow /></Link>
                <Link to="/search" className="btn btn-secondary">Search the findings</Link>
              </div>
            </header>

            <div className="kpi-band" role="group" aria-label="Key figures for this run">
              {[
                ["Items kept", items.length, `${facts} fact${facts === 1 ? "" : "s"}, ${items.length - facts} claim${items.length - facts === 1 ? "" : "s"}`],
                ["Sources read", read, "with at least one item"],
                ["Sources refused", refused, "by robots.txt, terms or errors"],
                ["Stories", (env.stories || []).length, "same news from several sources"],
              ].map(([k, v, n]) => (
                <div key={k} className="kpi"><div className="k">{k}</div><div className="v">{v}</div><div className="n">{n}</div></div>
              ))}
            </div>

            <section className="stack">
              <SectionHead no="01" title="Most active companies"
                           right={<Link to="/companies" className="btn btn-ghost btn-sm">All companies <IconArrow /></Link>}>
                Companies with the most news in this run.
              </SectionHead>
              {active.length ? (
                <ol className="ranked">
                  {active.map((c, n) => (
                    <li key={c.name}>
                      <Link to={`/companies?name=${encodeURIComponent(c.name)}`} className="ranked-row">
                        <span className="rank" aria-hidden>{String(n + 1).padStart(2, "0")}</span>
                        <span className="ranked-main">
                          <span className="ranked-name">{c.name}</span>
                          <span className="ranked-meta">{c.types.join(", ")}</span>
                        </span>
                        <span className="ranked-bar" aria-hidden><span style={{ width: `${(c.count / active[0].count) * 100}%` }} /></span>
                        <span className="ranked-count">{c.count} item{c.count === 1 ? "" : "s"}</span>
                        <span className="step-arrow" aria-hidden><IconArrow /></span>
                      </Link>
                    </li>
                  ))}
                </ol>
              ) : <Empty>No company was named in this run.</Empty>}
            </section>

            <section className="stack">
              <SectionHead no="02" title="Where the items came from" />
              <div className="grid-2">
                <div className="card">
                  <h3>Items per source</h3>
                  <p className="card-sub">Where this run's items came from.</p>
                  <div className="chart">{items.length ? <HBar data={bySource} colors={colors} rows={rows} /> : <Empty>No items.</Empty>}</div>
                </div>
                <div className="card">
                  <h3>Types of news</h3>
                  <p className="card-sub">What each item is about.</p>
                  <div className="chart">{items.length ? <HBar data={byType} colors={colors} rows={rows} /> : <Empty>No items.</Empty>}</div>
                </div>
              </div>
            </section>

            <section className="stack">
              <SectionHead no="03" title="Latest items" right={<Link to="/search" className="btn btn-ghost btn-sm">See all {items.length} <IconArrow /></Link>}>
                Newest first. Every row links to the original article.
              </SectionHead>
              {latest.length ? (
                <div className="table-wrap">
                  <table className="data">
                    <thead><tr><th>Date</th><th>Company</th><th className="hide-md">News</th><th>Key fact</th><th>Label</th><th><span className="sr-only">Source</span></th></tr></thead>
                    <tbody>
                      {latest.map((i) => (
                        <tr key={i.id}>
                          <td className="nowrap muted">{shortDate(i.published_at) || "not stated"}</td>
                          <td className="nowrap strong">{i.company || <span className="muted">unknown</span>}</td>
                          <td className="nowrap hide-md">{nice(i.event_type) || "other"}</td>
                          <td className="fact">{i.key_facts?.[0] || i.title}</td>
                          <td>{i.label === "fact" ? <Badge tone="success">Fact</Badge> : <Badge>Claim</Badge>}</td>
                          <td className="nowrap"><SourceLink url={i.source_url}>Source</SourceLink></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <Empty>This run kept no items. Try widening the filters.</Empty>}
            </section>

            <section className="stack">
              <SectionHead no="04" title="Next steps" />
              <ol className="steps">
                {NEXT.map(([to, title, text], n) => (
                  <li key={to}>
                    <Link to={to} className="step">
                      <span className="step-no">({String(n + 1).padStart(2, "0")})</span>
                      <span className="step-title">{title}</span>
                      <span className="step-text">{text}</span>
                      <span className="step-arrow" aria-hidden><IconArrow /></span>
                    </Link>
                  </li>
                ))}
              </ol>
            </section>
          </>
        );
      }}
    </Async>
  );
}
