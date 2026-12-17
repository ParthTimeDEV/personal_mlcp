"""atlas/v2/fields.py: one field for every question on the Atlas Copco template (sachi.md, Task 1)."""
import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from atlas.v2 import fields as F

# 00_PARENT.md section 4.5, copied by hand. If the parent file changes, change this too.
PARENT_4_5 = {
    "Business and ownership": [
        "location", "founded", "company_type", "ceo", "employees", "revenue", "investment", "investment_phase",
        "investors", "products_in_operation", "looking_for", "patent_count", "ip_people"],
    "Products, markets, finances": [
        "main_product", "other_products", "target_market", "customers", "product_cost", "running_cost",
        "production_capacity"],
    "Technology": ["operating_principle", "efficiency", "materials", "operating_conditions", "lifetime", "maintenance"],
    "Assessment by Atlas Copco": [
        "advantages", "competitive_advantage", "business_model", "business_conditions", "competitors",
        "disadvantages", "weakness_fixable", "maturity"],
    "Value for Atlas Copco": ["collaboration_view", "collaboration_point", "threat_or_opportunity", "ac_products_fit"],
    "Links": ["website", "contact", "attachments"],
}

# Every question line printed on new_format_MSA_V2.png, block by block, copied by hand from the image and kept
# apart from fields.py, so a line dropped, added or reworded on one side only fails this test.
TEMPLATE = {
    "Business and ownership": [
        "Where is startup from (city country)? When was it founded?",
        "What is a company type? (e.g. spin-off, stock market listed, private)",
        "Who is CEO?",
        "How many employees?",
        "What is yearly revenue, total investments? What is startup’s investment phase)",
        "Who are investors?",
        "How many products in operation? Where?",
        "What are they looking for (e.g. investment, strategic partnership, applications…). When?",
        "How many patents under company name?",
        "Are there any company employees with strong IP background?",
    ],
    "Products, markets, finances": [
        "What is their main product?",
        "Are there other products available?",
        "What is the target market (mentioned by the company and own opinion)",
        "Who are customers/clients (company names)?",
        "Product cost?",
        "Product OPEX, maintenance, license cost?",
        "Production capacity (e.g. units/year)?",
    ],
    "Technology": [
        "Short description of operating principles (focus on the novelty)",
        "What is efficiency?",
        "What are materials used?",
        "Operating conditions range (e.g. temperature, pressure, flow, working fluids, humidity…)?",
        "What is expected product lifetime?",
        "What are product service/maintenance requirements?",
    ],
    "Assessment by Atlas Copco": [
        "What are technology/product main advantages (strong points)?",
        "What is main competitive advantage (compared to similar products)?",
        "Does proposed solution/technology/product has strong/weak business model behind?",
        "Under which conditions would this solution have good business potential "
        "(e.g. low material price, high energy cost etc.)?",
        "Who are competitors and what is their position (e.g. market position, IP, development level…)?",
        "What are technology/product main disadvantages (weak points)?",
        "Could technology weak points be easily resolved (with AC or external expertise)?",
        "Is the technology well developed or in initial testing phase with a lot of uncertainties?",
    ],
    "Value for Atlas Copco": [
        "What is company’s/startup’s view on collaboration? Are they proposing or looking for something?",
        "What do we see as potential collaboration point?",
        "Does this technology represent market threat or opportunity for our existing products?",
        "Could we provide some AC products to improve their solution?",
    ],
    "Links": [
        "Link to company website",
        "Name, position and contact mail of the person who you were in contact with",
    ],
}
LABELS = ["Business Description and Ownership structure", "Products, markets and finances",
          "Technology /product/ service description", "Technology assessment by Atlas Copco",
          "Value for Atlas Copco", "Links and attachments"]

# The template lines that ask more than one thing, split into their questions (each must be one field).
SPLIT = {
    "Where is startup from (city country)? When was it founded?": ["location", "founded"],
    "What is yearly revenue, total investments? What is startup’s investment phase)":
        ["revenue", "investment", "investment_phase"],
}


def test_every_template_line_is_printed_in_order():
    for block, lines in TEMPLATE.items():
        assert F.template_lines(block) == lines, block


def test_every_template_question_has_exactly_one_field():
    for block, lines in TEMPLATE.items():
        for line in lines:
            owners = [f.field_id for f in F.by_block(block) if f.line == line]
            if line in SPLIT:
                assert owners == SPLIT[line], line
            else:
                assert len(owners) == 1, f"{block}: {line!r} has fields {owners}"
    # the attachments hint of the Links block is the attachments field
    assert F.get("attachments").line == F.BLOCK_ATTACHMENTS["Links"]
    printed = sum(len(v) for v in TEMPLATE.values()) + 1
    extra = sum(len(v) - 1 for v in SPLIT.values())
    assert printed + extra == len(F.FIELDS)


def test_each_question_is_a_piece_of_its_line():
    for f in F.FIELDS:
        assert f.question in f.line, f.field_id


def test_parent_field_ids_blocks_and_order():
    assert list(F.BLOCKS) == list(PARENT_4_5)
    for block, ids in PARENT_4_5.items():
        assert [f.field_id for f in F.by_block(block)] == ids
    assert list(F.FIELD_IDS) == [i for ids in PARENT_4_5.values() for i in ids]
    assert len(F.FIELD_IDS) == len(set(F.FIELD_IDS)) == 41


def test_block_labels_and_page_parts():
    assert [F.BLOCK_LABELS[b] for b in F.BLOCKS] == LABELS
    assert set(F.BLOCK_ATTACHMENTS) == {"Business and ownership", "Technology", "Links"}
    assert F.PAGE["version_columns"] == ("Document version", "Modifications", "Name, surname and role", "Date")
    assert F.PAGE["title"] == "Startup/company name" and F.PAGE["trl_scale"] == "TRL scale"


def test_every_field_is_complete():
    for f in F.FIELDS:
        assert f.question.strip() and f.line.strip()
        assert f.type in F.TYPES and f.block in F.BLOCKS


def test_personal_data_fields():
    assert F.PERSONAL_FIELD_IDS == {"ceo", "contact"}
    assert not set(F.research_field_ids()) & F.PERSONAL_FIELD_IDS


def test_who_fills_what():
    assessment = {f.field_id for f in F.FIELDS if f.filled_by == "assessment"}
    assert assessment == set(PARENT_4_5["Assessment by Atlas Copco"]) | set(PARENT_4_5["Value for Atlas Copco"])
    assert {f.field_id for f in F.FIELDS if f.filled_by == "links"} == set(PARENT_4_5["Links"])
    research = F.research_field_ids()
    assert "location" in research and "website" in research
    assert "advantages" not in research and "ceo" not in research and "contact" not in research


def test_types_that_others_rely_on():
    assert F.get("founded").type == "year"
    assert F.get("website").type == "url"
    assert F.get("revenue").type == "money"
    assert F.get("maturity").type == "text"          # the TRL itself is Assessment.trl, not a field


def test_get_and_by_block_errors():
    assert F.get("location").block == "Business and ownership"
    with pytest.raises(KeyError, match="unknown field_id 'locaton'.*location"):
        F.get("locaton")
    with pytest.raises(KeyError, match="unknown block"):
        F.by_block("Finances")


def test_fields_are_frozen():
    with pytest.raises(ValidationError):
        F.get("ceo").personal = False


def test_to_complete_text():
    assert F.TO_COMPLETE == "to complete"


def test_no_storage_network_or_v1_contract_imports():
    tree = ast.parse(Path(F.__file__).read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not imported & {"atlas.models", "atlas.storage", "atlas.v2.models", "httpx", "requests"}
