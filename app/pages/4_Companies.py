"""Companies: everything grouped by company, with confirmed / not confirmed, contacts, and a scout for one company."""
from __future__ import annotations

import streamlit as st

from app.lib.data import latest_run_id, list_run_ids, load_envelope
from app.lib.simple import run_tool, status_label
from atlas import review, storage
from atlas.companies import build_index, company_id

st.set_page_config(page_title="Companies", layout="wide")
st.title("Companies")
st.caption("Facts grouped by company. Scout a company to gather what the allowed channels know about it.")

# ---------- scout one company ----------
with st.form("scout"):
    name = st.text_input("Scout a company", placeholder="for example Ingersoll Rand")
    go = st.form_submit_button("Scout", type="primary")
if go:
    if not name.strip() or name.strip().startswith("-"):
        st.warning("Type a company name.")
    else:
        with st.spinner(f"Scouting {name.strip()} (about a minute; 3 seconds between requests)..."):
            code, output = run_tool("atlas.company_scout", [name.strip()])
        if code != 0:
            st.error("The scout stopped with an error.")
            st.code(output[-2000:])
        else:
            st.session_state["scouted"] = name.strip()

scouted = st.session_state.get("scouted")
if scouted:
    from atlas.clean import load_aliases, match_company
    cid = company_id(match_company(scouted, load_aliases()) or scouted)
    result = storage.read_json_or_none(f"companies/scout/{cid}.json")
    if result:
        st.subheader(f"Scout result: {result['company']}")
        for note in result["notes"]:
            st.caption(note)
        rows = [{"Status": "Confirmed" if (i.get("validation") or {}).get("status") == "confirmed" else "Not confirmed",
                 "Date": i["published_at"] or "", "Fact": (i["key_facts"] or [i["title"]])[0],
                 "From": i["source_name"], "Source": i["source_url"]} for i in result["items"]]
        if rows:
            st.dataframe(rows, use_container_width=True, hide_index=True,
                         column_config={"Source": st.column_config.LinkColumn("Source", display_text="open")})
        else:
            st.info("No facts found in the stored runs or official channels.")
        if result["mentions"]["hits"]:
            st.markdown("**News mentions (links only, not read)**")
            for h in result["mentions"]["hits"]:
                st.markdown(f"- {h['date'] or ''} [{h['title']}]({h['url']}) ({h['domain']})")
        for c in result["profile"]["contacts"]:
            st.markdown(f"- {c['kind']}: {c['value']}")

# ---------- companies in a run ----------
st.divider()
st.subheader("Companies in a run")
runs = list_run_ids()
if not runs:
    st.info("No results yet. Run the pipeline from the Dashboard.")
    st.stop()
run_id = st.selectbox("Run", runs, index=runs.index(latest_run_id()) if latest_run_id() in runs else 0)
envelope = load_envelope(run_id)
index, items = build_index(envelope, review.load_fact_decisions())
by_id = {i.id: i for i in items}
st.dataframe([{"Company": p.name, "Facts": len(p.item_ids), "Confirmed": len(p.confirmed_item_ids),
               "Sources": len(p.source_ids), "Latest": p.last_published or ""} for p in index.companies],
             use_container_width=True, hide_index=True)
st.caption(f"{len(index.unattributed_item_ids)} fact(s) have no company.")
if not index.companies:
    st.stop()
picked = st.selectbox("Company", [p.name for p in index.companies])
profile = next(p for p in index.companies if p.name == picked)
stored = storage.read_json_or_none(f"companies/{run_id}/{profile.company_id}.json")
st.dataframe([{"Status": status_label(by_id[i]), "Date": by_id[i].published_at or "",
               "Fact": (by_id[i].key_facts or [by_id[i].title])[0],
               "Why": "; ".join(by_id[i].validation.criteria_met or by_id[i].validation.reasons),
               "Source": by_id[i].source_url} for i in profile.item_ids],
             use_container_width=True, hide_index=True,
             column_config={"Source": st.column_config.LinkColumn("Source", display_text="open")})
saved = (stored or {}).get("profile") or {}
if saved.get("contacts") or saved.get("images"):
    st.markdown(f"**Website:** {saved.get('website') or 'not on file'} · {saved.get('profile_status')}")
    for c in saved.get("contacts", []):
        st.markdown(f"- {c['kind']}: {c['value']} ({c['validation']['status'].replace('_', ' ')})")
    for img in saved.get("images", []):
        st.markdown(f"- image: [{img.get('alt') or 'open'}]({img['url']})")
else:
    st.caption("Contacts and images appear after: python -m atlas.companies --fetch-profiles")
