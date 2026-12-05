"""Sources: every source in three lists: confirmed, still to confirm, blocked. Confirming reruns the system."""
from __future__ import annotations

import streamlit as st

from app.lib.simple import classify_sources, run_tool
from app.lib.simple_ui import run_panel, trigger_rerun
from atlas import review, storage
from atlas.compliance import load_register
from atlas.scout import settings_store

st.set_page_config(page_title="Sources", layout="wide")
st.title("Sources")
st.caption("Where our facts come from. Confirm the ones you are happy with. Blocked ones are shown with the reason; "
           "we never read them.")
st.info("Confirming here records your team's decision. It is not an approval by Atlas Copco.")

try:
    confirmations = review.load_source_confirmations()
    candidates = settings_store.load_candidates()
    rejected = {d.candidate_id for d in settings_store.load_decisions() if d.decision == "rejected"}
    groups = classify_sources(load_register(), candidates, confirmations, rejected)
except Exception as exc:
    st.error(f"Could not read the sources: {exc}")
    st.stop()

run_panel()
tab_conf, tab_todo, tab_block = st.tabs([
    f"Confirmed ({len(groups['confirmed'])})", f"To confirm ({len(groups['to_confirm'])})",
    f"Blocked ({len(groups['blocked'])})"])


def show(rows: list[dict], button: str | None, new_value: str | None) -> None:
    if not rows:
        st.write("Nothing here.")
    for row in rows:
        c1, c2 = st.columns([5, 1])
        badge = "found by the scout" if row["kind"] == "discovered" else "on our list"
        score = f" · trust score {row['score']}" if row["score"] is not None else ""
        c1.markdown(f"**{row['name']}** · {row['type'].replace('_', ' ')} · {badge}{score}  \n{row['url']}")
        if row["detail"]:
            c1.caption(row["detail"][:260])
        if button and c2.button(button, key=f"{new_value}_{row['id']}"):
            updated = dict(confirmations)
            updated[row["id"]] = new_value
            review.save_source_confirmations(updated)
            st.success(f"Saved: {row['name']}")
            trigger_rerun("a source decision")
            st.rerun()


with tab_conf:
    show(groups["confirmed"], "Undo", "pending")
with tab_todo:
    show(groups["to_confirm"], "Confirm", "confirmed")
with tab_block:
    st.caption("The blocked-sites pipeline sorts each refusal, finds coverage from allowed places (other sources, "
               "SEC filings, news mentions) and drafts a permission request. It never contacts the blocked site.")
    if st.button("Run the blocked-sites pipeline", type="primary"):
        with st.spinner("Working through the blocked sites (a few minutes, 3 seconds between requests)..."):
            code, output = run_tool("atlas.blocked", [])
        if code != 0:
            st.error("The pipeline stopped with an error.")
            st.code(output[-2000:])
    reports = []
    try:
        reports = sorted(n for n in storage.list_dir("blocked") if n.endswith(".json"))
    except Exception as exc:
        st.info(f"No blocked-sites report yet ({type(exc).__name__}). Press the button above.")
    if reports:
        report = storage.read_json(f"blocked/{reports[-1]}")
        st.write(f"Report for run `{report['run_id']}`: {len(report['sources'])} blocked source(s).")
        for s in report["sources"]:
            found = sum(len(c["hits"]) for c in s["channels"])
            with st.expander(f"{s['name']} · {s['group_name']} · {len(s['coverage'])} from other sources, {found} official"):
                st.markdown(f"**Next step:** {s['next_step']}  \n**Check again after:** {s['recheck_after']}")
                for c in s["coverage"]:
                    st.markdown(f"- {c['title']} ([{c['source']}]({c['url']}))")
                for ch in s["channels"]:
                    st.markdown(f"**{ch['channel'].replace('_', ' ')}**: {ch['status'].replace('_', ' ')}")
                    for h in ch["hits"]:
                        st.markdown(f"- {h['date'] or ''} [{h['title']}]({h['url']}) ({h['label']})")
                if s["permission_request"]:
                    st.text_area("Draft permission request (nothing is sent)", s["permission_request"],
                                 height=220, key=f"perm_{s['source_id']}")
    st.divider()
    show(groups["blocked"], None, None)
