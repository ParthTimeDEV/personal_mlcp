"""The labelling page and its label-file checker. The page's logic section is run in Node when Node is installed."""
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent / "tools" / "label"
HTML = (TOOL / "index.html").read_text(encoding="utf-8")
POOL = json.loads((TOOL / "sample_pool.json").read_text(encoding="utf-8"))
LABELS = json.loads((TOOL / "sample_labels.json").read_text(encoding="utf-8"))

spec = importlib.util.spec_from_file_location("validate_labels", TOOL / "validate_labels.py")
vl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vl)

REASONS = ["question", "how_to_advice", "advertising", "vague_reference", "cut_off", "page_text", "off_topic", "no_detail"]


def copy(obj):
    return json.loads(json.dumps(obj))


# ---------- the checker ----------

def test_the_sample_labels_are_valid_and_complete():
    assert vl.validate(POOL, LABELS, require_complete=True) == []


def test_an_incomplete_file_is_only_a_problem_when_completeness_is_required():
    labels = copy(LABELS)
    labels["labels"].pop()
    assert vl.validate(POOL, labels) == []
    assert "not labelled" in vl.validate(POOL, labels, require_complete=True)[0]


@pytest.mark.parametrize("change,expected", [
    (lambda l: l["labels"].append(dict(l["labels"][0])), "appears twice"),
    (lambda l: l["labels"][0].update(id="r_9999"), "not one of"),
    (lambda l: l["labels"][0].update(id="r_0003"), "not one of"),           # Nikhil's sentence, not Parth's
    (lambda l: l["labels"][0].update(label="great"), "invalid label"),
    (lambda l: l["labels"][1].update(bad_reason="rude"), "eight reasons"),
    (lambda l: l["labels"][1].update(bad_reason=None), "eight reasons"),
    (lambda l: l["labels"][0].update(bad_reason="question"), "must be empty"),
    (lambda l: l.update(pool_id="other"), "does not match"),
    (lambda l: l.update(labeller="Someone"), "unknown labeller"),
])
def test_problems_are_found(change, expected):
    labels = copy(LABELS)
    change(labels)
    assert any(expected in p for p in vl.validate(POOL, labels))


def test_a_file_that_is_not_a_labels_file_is_rejected():
    assert vl.validate(POOL, {"hello": 1}) == ["not a labels file (no labels list)"]


def test_the_command_line_exit_codes(tmp_path):
    good, bad = tmp_path / "g.json", tmp_path / "b.json"
    good.write_text(json.dumps(LABELS), encoding="utf-8")
    broken = copy(LABELS)
    broken["labels"][0]["label"] = "great"
    bad.write_text(json.dumps(broken), encoding="utf-8")
    pool = str(TOOL / "sample_pool.json")
    assert vl.main([pool, str(good)]) == 0
    assert vl.main([pool, str(bad)]) == 1
    assert vl.main([]) == 2


# ---------- the page ----------

def test_the_page_is_self_contained_and_hides_the_group():
    assert re.findall(r"<script[^>]+src=\"([^\"]+)\"", HTML) == ["pool.js"]   # only the local sentences file
    assert not re.search(r"<link[^>]+href=|@import|url\(http", HTML)
    assert "fetch(" not in HTML and "XMLHttpRequest" not in HTML
    script = HTML.split("<script>", 1)[1]
    assert ".group" not in script and "kept_by_rules" not in script and "rank_by_rules" not in script


def test_the_page_offers_the_four_names_and_exactly_the_eight_reasons():
    for name in ("Nikhil", "Ragini", "Sachi", "Parth"):
        assert f'"{name}"' in HTML
    found = re.findall(r'\{code: "([a-z_]+)"', HTML)
    assert found == REASONS and set(found) == vl.REASONS


def test_every_sample_item_has_the_fields_the_page_needs():
    assert len(POOL["items"]) == 14
    for item in POOL["items"]:
        assert {"id", "text", "assigned_to"} <= set(item) and len(item["text"]) <= 200


# ---------- the page's logic, run in Node ----------

node = shutil.which("node")


def run_core(js: str):
    core = HTML.split("// ==CORE==", 1)[1].split("// ==/CORE==", 1)[0]
    core = core.partition(chr(10))[2]  # drop the rest of the marker line
    program = core + "\n" + js
    done = subprocess.run([node, "-e", program], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(node is None, reason="Node is not installed")
def test_each_person_sees_their_own_sentences_plus_the_shared_ones_in_a_stable_order():
    pool = json.dumps(POOL)
    out = run_core(f"const pool={pool};"
                   "const r={};"
                   "NAMES.forEach(n=>r[n]=itemsFor(pool,n).map(i=>i.id));"
                   "r.again=itemsFor(pool,'Parth').map(i=>i.id);"
                   "console.log(JSON.stringify(r));")
    shared = {"r_0001", "r_0002"}
    assert set(out["Nikhil"]) == shared | {"r_0003", "r_0004", "r_0005"}
    assert set(out["Parth"]) == shared | {"r_0012", "r_0013", "r_0014"}
    assert out["Parth"] == out["again"]                      # the same order every time
    assert len({tuple(v) for k, v in out.items() if k != "again"}) == 4
    assert sorted(out["Parth"]) != out["Parth"] or sorted(out["Nikhil"]) != out["Nikhil"]  # not simply the file order


@pytest.mark.skipif(node is None, reason="Node is not installed")
def test_the_exported_file_passes_the_checker_and_restores_cleanly():
    pool = json.dumps(POOL)
    out = run_core(f"""const pool={pool};
      const items=itemsFor(pool,'Parth'); const labels={{}};
      labels[items[0].id]={{label:'good',bad_reason:null,labelled_at:'t1'}};
      labels[items[1].id]={{label:'bad',bad_reason:'question',labelled_at:'t2'}};
      labels[items[2].id]={{label:'unsure',bad_reason:'question',labelled_at:'t3'}};
      const file=buildLabelsFile(pool,'Parth',items,labels,'now');
      const back=mergeLabels(pool,'Parth',items,{{}},file);
      const wrongPool=mergeLabels({{pool_id:'x',items:[]}},'Parth',items,{{}},file);
      const wrongPerson=mergeLabels(pool,'Sachi',itemsFor(pool,'Sachi'),{{}},file);
      console.log(JSON.stringify({{file,restored:Object.keys(back.labels).length,wrongPool:wrongPool.warning,wrongPerson:wrongPerson.warning,
        counts:counts(items,labels),next:nextUnlabelled(items,labels,0)}}));""")
    assert vl.validate(POOL, out["file"]) == []
    assert out["file"]["labeller"] == "parth" and len(out["file"]["labels"]) == 3
    assert [l["bad_reason"] for l in out["file"]["labels"]] == [None, "question", None]   # only a bad label keeps a reason
    assert out["restored"] == 3
    assert "another sentences file" in out["wrongPool"] and "not Sachi" in out["wrongPerson"]
    assert out["counts"] == {"done": 3, "total": 5} and out["next"] == 3


@pytest.mark.skipif(node is None, reason="Node is not installed")
def test_bad_files_are_refused_with_a_plain_message():
    out = run_core("""console.log(JSON.stringify([checkPool({}), checkPool({pool_id:'p',items:[{id:'a'}]}),
      checkPool({pool_id:'p',items:[]}), isHttpUrl('javascript:alert(1)'), isHttpUrl('https://example.com/x')]));""")
    assert "not a sentences file" in out[0] and "missing" in out[1] and out[2] is None
    assert out[3] is False and out[4] is True


def test_the_page_loads_the_sentences_by_itself_and_pool_js_matches_the_sample():
    assert 'type="file"' in HTML and 'id="poolFile"' not in HTML          # no sentences-file picker any more
    js = (TOOL / "pool.js").read_text(encoding="utf-8")
    assert js.startswith("//") and json.loads(js.split("window.POOL = ", 1)[1].rstrip().rstrip(";"))["items"]
    assert 'id="submit"' in HTML and "showDirectoryPicker" in HTML
