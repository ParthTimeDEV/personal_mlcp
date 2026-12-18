"""A made-up sample company for Version 2 report tests and visual checks. Every name, number and link is
invented (example.com), so nothing here describes a real company. Built from plain objects, not
atlas.v2.models, so it works before the contract lands."""
from types import SimpleNamespace

SITE = "https://www.example-rotary.example.com"


def dp(field_id, value, url, quote, confidence="high", domain_status="trusted", conflict=False, citation="confirmed",
       source_date="2026-11-02"):
    return {"field_id": field_id, "value": value, "source_url": url, "quote": quote, "source_date": source_date,
            "confidence": confidence, "domain_status": domain_status, "conflict": conflict, "citation": citation}


def sample_points():
    news = "https://news.example.org/2026/rotodyne-pilot"
    return [
        dp("location", "Espoo, Finland", f"{SITE}/about", "Rotodyne Example Oy is headquartered in Espoo, Finland."),
        dp("founded", "2016", f"{SITE}/about", "The company was founded in 2016 as a university spin-off."),
        dp("company_type", "spin-off", f"{SITE}/about", "The company was founded in 2016 as a university spin-off."),
        dp("employees", "48", news, "Rotodyne Example now has 48 employees across Finland and the Netherlands.",
           confidence="medium", domain_status="new"),
        dp("employees", "55", f"{SITE}/careers", "Our team of 55 engineers and specialists.", conflict=True),
        dp("investment", "EUR 12 million", news, "Rotodyne Example closed a EUR 12 million Series A round.",
           confidence="medium", domain_status="new"),
        dp("investment_phase", "Series A", news, "Rotodyne Example closed a EUR 12 million Series A round.",
           confidence="medium", domain_status="new"),
        dp("investors", "Example Ventures", news, "The round was led by Example Ventures.", confidence="medium",
           domain_status="new"),
        dp("products_in_operation", "2 pilots (Netherlands, Finland)", news,
           "Two pilot units are in operation, one in the Netherlands and one in Finland.", confidence="medium",
           domain_status="new"),
        dp("patent_count", "15", f"{SITE}/technology", "Rotodyne Example holds 15 granted patents."),
        dp("main_product", "Rotary high-temperature gas heater", f"{SITE}/product",
           "Our main product is a rotary high-temperature gas heater for process industries."),
        dp("target_market", "Steam cracking, steel, cement and chemicals", f"{SITE}/product",
           "Target markets are steam cracking, steel, cement and chemicals."),
        dp("production_capacity", "2 units/year", news, "Production capacity is 2 units per year.", confidence="medium",
           domain_status="new"),
        dp("operating_principle", "Rotor blades accelerate gas to supersonic speed; diffusers turn the speed into heat",
           f"{SITE}/technology", "Rotor blades accelerate the gas to supersonic speed and diffusers turn that speed into heat."),
        dp("efficiency", "90 to 95%", f"{SITE}/technology", "Efficiency is 90 to 95% at full load."),
        dp("operating_conditions", "up to 1,700 °C, 5 to 12 krpm", f"{SITE}/technology",
           "It heats gas up to 1,700 °C at 5 to 12 krpm."),
        dp("website", SITE, f"{SITE}/", "Rotodyne Example Oy: electric heating for industry."),
        dp("customers", "Rejected Corp", "https://blocked.example.net/x", "Rejected Corp is a customer.",
           domain_status="blocked"),
        dp("revenue", "EUR 3 million", "https://rumours.example.net/x", "Revenue is EUR 3 million.",
           citation="rejected"),
    ]


def sample_job(**over):
    assessment = SimpleNamespace(
        answers={"advantages": "Stated efficiency: 90 to 95%. Stated operating range: up to 1,700 °C "
                               "(from sources; Atlas Copco to judge).",
                 "maturity": "TRL 7: System prototype demonstration in operational environment. See the TRL reason "
                             "for the evidence.",
                 "collaboration_view": "The company states it is looking for: industrial pilot partners."},
        trl=7, trl_reason="TRL 7 (System prototype demonstration in operational environment): 2 data points from 2 sites.",
        is_draft=True)
    job = SimpleNamespace(job_id="job_sample", company="Rotodyne Example Oy", website=SITE, focus=None,
                          data_points=sample_points(), assessment=assessment, report=None, documents=[])
    for k, v in over.items():
        setattr(job, k, v)
    return job
