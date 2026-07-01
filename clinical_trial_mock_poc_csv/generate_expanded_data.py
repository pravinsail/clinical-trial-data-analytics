"""
Generates 8 expanded mock CSV files for the Clinical Trial Analytics dashboard.
All dates are internally consistent; all foreign keys match existing mock tables.

Run from the clinical_trial_mock_poc_csv/ directory:
    python generate_expanded_data.py
"""
import csv
import os
from datetime import date, timedelta

STUDY_ID = "MOCK-TROPION-B01"
DATA_SOURCE = "mock_expanded"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ── site metadata aligned with sites.csv ──────────────────────────────────────
SITES = [
    ("USA-001", "United States", "North America", "Houston",        "TX", "Medical Center of Houston"),
    ("USA-002", "United States", "North America", "Boston",         "MA", "Boston Academic Medical Center"),
    ("USA-003", "United States", "North America", "Chicago",        "IL", "Midwest Oncology Institute"),
    ("USA-004", "United States", "North America", "New York",       "NY", "Manhattan Cancer Research Center"),
    ("USA-005", "United States", "North America", "Los Angeles",    "CA", "Pacific Oncology Center"),
    ("USA-006", "United States", "North America", "Seattle",        "WA", "Northwest Medical Institute"),
    ("USA-007", "United States", "North America", "Philadelphia",   "PA", "Philadelphia University Hospital"),
    ("CAN-008", "Canada",        "North America", "Toronto",        "",   "Toronto General Research Institute"),
    ("CAN-009", "Canada",        "North America", "Vancouver",      "",   "British Columbia Cancer Centre"),
    ("DEU-010", "Germany",       "Europe",        "Berlin",         "",   "Charité Oncology Department"),
    ("DEU-011", "Germany",       "Europe",        "Munich",         "",   "LMU Klinikum – Oncology"),
    ("DEU-012", "Germany",       "Europe",        "Hamburg",        "",   "Universitätsklinikum Hamburg-Eppendorf"),
    ("FRA-013", "France",        "Europe",        "Paris",          "",   "Institut Curie"),
    ("FRA-014", "France",        "Europe",        "Lyon",           "",   "Centre Léon Bérard"),
    ("FRA-015", "France",        "Europe",        "Marseille",      "",   "CHU de la Timone"),
    ("ESP-016", "Spain",         "Europe",        "Madrid",         "",   "Hospital Universitario La Paz"),
    ("ESP-017", "Spain",         "Europe",        "Barcelona",      "",   "Hospital Vall d'Hebron"),
    ("ESP-018", "Spain",         "Europe",        "Seville",        "",   "Hospital Virgen del Rocío"),
    ("ITA-019", "Italy",         "Europe",        "Milan",          "",   "Istituto Nazionale Tumori di Milano"),
    ("ITA-020", "Italy",         "Europe",        "Rome",           "",   "Policlinico Universitario Umberto I"),
    ("ITA-021", "Italy",         "Europe",        "Turin",          "",   "AO Città della Salute e della Scienza"),
    ("NLD-022", "Netherlands",   "Europe",        "Amsterdam",      "",   "Netherlands Cancer Institute"),
    ("NLD-023", "Netherlands",   "Europe",        "Rotterdam",      "",   "Erasmus MC Cancer Institute"),
    ("GBR-024", "United Kingdom","Europe",        "London",         "",   "Royal Marsden Hospital"),
    ("GBR-025", "United Kingdom","Europe",        "Manchester",     "",   "Christie NHS Foundation Trust"),
    ("GBR-026", "United Kingdom","Europe",        "Edinburgh",      "",   "Western General Hospital"),
    ("POL-027", "Poland",        "Europe",        "Warsaw",         "",   "Maria Skłodowska-Curie National Institute"),
    ("POL-028", "Poland",        "Europe",        "Kraków",         "",   "Jagiellonian University Hospital"),
    ("BRA-029", "Brazil",        "South America", "São Paulo",      "",   "Instituto do Câncer do Estado de SP"),
    ("BRA-030", "Brazil",        "South America", "Rio de Janeiro", "",   "Instituto Nacional de Câncer"),
    ("BRA-031", "Brazil",        "South America", "Brasília",       "",   "Hospital de Base do DF"),
    ("ARG-032", "Argentina",     "South America", "Buenos Aires",   "",   "Instituto Alexander Fleming"),
    ("ARG-033", "Argentina",     "South America", "Córdoba",        "",   "Hospital Privado Centro Médico"),
    ("BEL-034", "Belgium",       "Europe",        "Brussels",       "",   "Institut Jules Bordet"),
    ("BEL-035", "Belgium",       "Europe",        "Antwerp",        "",   "Oncologisch Centrum Antwerpen"),
]

# Planned activation dates from sites.csv (used to back-derive selection dates)
PLANNED_ACTIVATION = {
    "USA-001": date(2025, 9, 13), "USA-002": date(2025, 10, 21), "USA-003": date(2025, 10, 11),
    "USA-004": date(2025, 8, 15), "USA-005": date(2025, 9, 24), "USA-006": date(2025, 8, 15),
    "USA-007": date(2025, 9, 25), "CAN-008": date(2025, 10, 17), "CAN-009": date(2025, 8, 20),
    "DEU-010": date(2025, 8, 22), "DEU-011": date(2025, 9, 27), "DEU-012": date(2025, 10, 19),
    "FRA-013": date(2025, 11,  2), "FRA-014": date(2025, 8, 16), "FRA-015": date(2025, 10, 15),
    "ESP-016": date(2025, 8, 27), "ESP-017": date(2025, 10, 20), "ESP-018": date(2025, 9, 18),
    "ITA-019": date(2025, 9,  3), "ITA-020": date(2025, 8, 17), "ITA-021": date(2025, 10, 11),
    "NLD-022": date(2025, 8, 17), "NLD-023": date(2025, 9, 25), "GBR-024": date(2025, 9, 21),
    "GBR-025": date(2025, 9, 24), "GBR-026": date(2025, 9, 15), "POL-027": date(2025, 9, 28),
    "POL-028": date(2025, 8, 16), "BRA-029": date(2025, 9, 27), "BRA-030": date(2025, 10, 10),
    "BRA-031": date(2025, 8, 15), "ARG-032": date(2025, 8, 25), "ARG-033": date(2025, 11,  2),
    "BEL-034": date(2025, 9, 26), "BEL-035": date(2025, 8, 24),
}

# First activation dates per country (earliest actual_activation_date from sites.csv)
FIRST_ACTIVATION = {
    "United States": date(2025,  8, 10),
    "Canada":        date(2025,  8, 20),
    "Germany":       date(2025,  8, 22),
    "France":        date(2025,  8, 11),
    "Spain":         date(2025,  8, 22),
    "Italy":         date(2025,  8, 17),
    "Netherlands":   date(2025,  8, 12),
    "United Kingdom":date(2025, 10,  3),
    "Poland":        date(2025,  8, 24),
    "Brazil":        date(2025, 10, 22),
    "Argentina":     date(2025,  9,  4),
    "Belgium":       date(2025,  8, 19),
}

# CRO per region
CRO = {
    "North America": "Parexel International",
    "Europe":        "IQVIA Holdings",
    "South America": "Syneos Health",
}

# Lead CTM per country
LEAD_CTM = {
    "United States": "Sarah Chen",         "Canada":         "Michael Tremblay",
    "Germany":       "Klaus Weber",         "France":         "Marie Dubois",
    "Spain":         "Ana García",          "Italy":          "Luca Romano",
    "Netherlands":   "Pieter van der Berg", "United Kingdom": "James Mitchell",
    "Poland":        "Agnieszka Kowalski",  "Brazil":         "Carlos Mendes",
    "Argentina":     "Diego Fernández",     "Belgium":        "Isabelle Laurent",
}


def write_csv(filename, headers, rows):
    path = os.path.join(OUT_DIR, filename)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)
    print(f"  wrote {filename} ({len(rows)} rows)")


def fmt(d):
    return d.isoformat() if d else ""


# ── 1. site_master_extended ────────────────────────────────────────────────────
def gen_site_master_extended():
    rows = []
    for (site_id, country, region, city, state, site_name) in SITES:
        planned_act = PLANNED_ACTIVATION[site_id]
        # Site selected ~90-120 days before planned activation
        selected = planned_act - timedelta(days=100 + hash(site_id) % 30)
        rows.append({
            "study_id":          STUDY_ID,
            "site_id":           site_id,
            "site_name":         site_name,
            "city":              city,
            "state":             state,
            "site_selected_date": fmt(selected),
            "site_closed_date":  "",
            "data_source":       DATA_SOURCE,
        })
    write_csv("site_master_extended.csv",
              ["study_id", "site_id", "site_name", "city", "state",
               "site_selected_date", "site_closed_date", "data_source"], rows)


# ── 2. trial_milestones ─────────────────────────────────────────────────────────
def gen_trial_milestones():
    milestones = [
        (1,  "Final Protocol Approved",          "Regulatory",  date(2025, 5, 15), date(2025, 5, 12), "Completed"),
        (2,  "First Country Regulatory Approval","Regulatory",  date(2025, 7,  1), date(2025, 7,  5), "Completed"),
        (3,  "First Site Selected",              "Start-up",    date(2025, 7, 10), date(2025, 7,  8), "Completed"),
        (4,  "First Site Activated",             "Start-up",    date(2025, 8, 15), date(2025, 8, 10), "Completed"),
        (5,  "25% of Sites Activated",           "Start-up",    date(2025, 9,  1), date(2025, 9, 12), "Completed"),
        (6,  "First Participant Screened",       "Enrollment",  date(2025, 9,  5), date(2025, 9,  3), "Completed"),
        (7,  "First Participant First Dose (FPFD)","Enrollment", date(2025, 9, 10), date(2025, 9, 7),  "Completed"),
        (8,  "75% of Sites Activated",           "Start-up",    date(2025,10, 15), date(2025,11,  3), "Completed"),
        (9,  "25% Enrollment Target",            "Enrollment",  date(2025,12,  1), date(2025,12, 18), "Completed"),
        (10, "50% Enrollment Target",            "Enrollment",  date(2026, 2,  1), date(2026, 2, 24), "Completed"),
        (11, "Last Participant First Dose (LPFD)","Enrollment",  date(2026, 8,  1), None,             "Not Started"),
        (12, "Last Participant Last Visit (LPLV)","Treatment",   date(2026,12,  1), None,             "Not Started"),
        (13, "Database Lock",                    "Close-out",   date(2027, 2,  1), None,             "Not Started"),
        (14, "Clinical Study Report (CSR)",      "Close-out",   date(2027, 5,  1), None,             "Not Started"),
        (15, "Final TMF Transfer",               "Close-out",   date(2027, 6,  1), None,             "Not Started"),
    ]
    rows = []
    for seq, name, mtype, planned, actual, status in milestones:
        delay = (actual - planned).days if actual else None
        rows.append({
            "study_id":         STUDY_ID,
            "sequence_number":  seq,
            "milestone_name":   name,
            "milestone_type":   mtype,
            "planned_date":     fmt(planned),
            "actual_date":      fmt(actual),
            "status":           status,
            "delay_days":       delay if delay is not None else "",
            "data_source":      DATA_SOURCE,
        })
    write_csv("trial_milestones.csv",
              ["study_id", "sequence_number", "milestone_name", "milestone_type",
               "planned_date", "actual_date", "status", "delay_days", "data_source"], rows)


# ── 3. regulatory_milestones ────────────────────────────────────────────────────
def gen_regulatory_milestones():
    # milestone_type: CEC_Submission, CEC_Approval, RA_Submission, RA_Approval, First_Submission
    MILESTONE_DEFS = [
        ("First Regulatory Submission", "Regulatory",  1, 120, None),
        ("RA Submission",               "Regulatory",  2,  90, None),
        ("RA Approval",                 "Regulatory",  3,  45, None),
        ("CEC Submission",              "Ethics",      4,  90, None),
        ("CEC Approval",                "Ethics",      5,  40, None),
    ]
    rows = []
    for country, first_act in FIRST_ACTIVATION.items():
        for name, mtype, seq, days_before, _ in MILESTONE_DEFS:
            planned = first_act - timedelta(days=days_before)
            # Add ±5 day jitter per country using hash
            jitter = (hash(country + name) % 11) - 5
            actual = planned + timedelta(days=jitter)
            # Future milestones are not yet actual
            if actual > date(2026, 6, 1):
                actual = None
                status = "Not Started"
            elif actual > date(2026, 6, 1) - timedelta(days=30):
                actual = None
                status = "In Progress"
            else:
                status = "Completed"
            delay = (actual - planned).days if actual else None
            rows.append({
                "study_id":        STUDY_ID,
                "country":         country,
                "milestone_name":  name,
                "milestone_type":  mtype,
                "sequence_number": seq,
                "planned_date":    fmt(planned),
                "actual_date":     fmt(actual) if actual else "",
                "status":          status,
                "delay_days":      delay if delay is not None else "",
                "data_source":     DATA_SOURCE,
            })
    write_csv("regulatory_milestones.csv",
              ["study_id", "country", "milestone_name", "milestone_type", "sequence_number",
               "planned_date", "actual_date", "status", "delay_days", "data_source"], rows)


# ── 4. participant_milestones ───────────────────────────────────────────────────
def gen_participant_milestones():
    rows = [
        {"study_id": STUDY_ID, "milestone_name": "First Participant Screened",
         "milestone_type": "Screening", "milestone_date": "2025-09-03", "status": "Completed", "data_source": DATA_SOURCE},
        {"study_id": STUDY_ID, "milestone_name": "First Participant First Dose (FPFD)",
         "milestone_type": "Treatment", "milestone_date": "2025-09-07", "status": "Completed", "data_source": DATA_SOURCE},
        {"study_id": STUDY_ID, "milestone_name": "First Participant First Visit (FPFV)",
         "milestone_type": "Enrollment", "milestone_date": "2025-09-03", "status": "Completed", "data_source": DATA_SOURCE},
        {"study_id": STUDY_ID, "milestone_name": "Last Participant Screened (to date)",
         "milestone_type": "Screening", "milestone_date": "2026-05-29", "status": "Ongoing", "data_source": DATA_SOURCE},
        {"study_id": STUDY_ID, "milestone_name": "Last Participant First Dose (LPFD, projected)",
         "milestone_type": "Treatment", "milestone_date": "", "status": "Not Reached", "data_source": DATA_SOURCE},
        {"study_id": STUDY_ID, "milestone_name": "Last Participant Last Visit (LPLV, projected)",
         "milestone_type": "Close-out", "milestone_date": "", "status": "Not Reached", "data_source": DATA_SOURCE},
    ]
    write_csv("participant_milestones.csv",
              ["study_id", "milestone_name", "milestone_type", "milestone_date", "status", "data_source"], rows)


# ── 5. protocol_versions ────────────────────────────────────────────────────────
def gen_protocol_versions():
    rows = [
        {"study_id": STUDY_ID, "version_number": "v1.0", "version_date": "2025-04-10",
         "amendment_number": 0, "amendment_date": "", "final_protocol_approved_actual": "2025-05-12",
         "version_status": "Superseded", "data_source": DATA_SOURCE},
        {"study_id": STUDY_ID, "version_number": "v1.1", "version_date": "2025-07-22",
         "amendment_number": 1, "amendment_date": "2025-07-22", "final_protocol_approved_actual": "",
         "version_status": "Superseded", "data_source": DATA_SOURCE},
        {"study_id": STUDY_ID, "version_number": "v1.2", "version_date": "2025-11-05",
         "amendment_number": 2, "amendment_date": "2025-11-05", "final_protocol_approved_actual": "",
         "version_status": "Current", "data_source": DATA_SOURCE},
    ]
    write_csv("protocol_versions.csv",
              ["study_id", "version_number", "version_date", "amendment_number", "amendment_date",
               "final_protocol_approved_actual", "version_status", "data_source"], rows)


# ── 6. study_portfolio ──────────────────────────────────────────────────────────
def gen_study_portfolio():
    rows = [{"study_id": STUDY_ID, "program": "TROPION", "program_name": "TROPION Oncology Programme",
             "platform": "Dato-DXd (DS-1062a)", "substudy": "", "performing_trials": 1,
             "data_source": DATA_SOURCE}]
    write_csv("study_portfolio.csv",
              ["study_id", "program", "program_name", "platform", "substudy", "performing_trials", "data_source"], rows)


# ── 7. study_team_assignments ───────────────────────────────────────────────────
# NOTE: investigator_name intentionally excluded — exposure_status: hidden in governance
def gen_study_team_assignments():
    rows = []
    seen_region = set()
    for site_id, country, region, *_ in SITES:
        lead_ctm = LEAD_CTM.get(country, "TBD")
        cro_name = CRO.get(region, "TBD")
        # One CTM row per country
        country_key = (country, "Lead CTM")
        if country_key not in seen_region:
            seen_region.add(country_key)
            rows.append({
                "study_id":  STUDY_ID, "country": country, "site_id": "",
                "role":      "Lead CTM", "cro_name": cro_name, "lead_ctm_name": lead_ctm,
                "data_source": DATA_SOURCE,
            })
        # One CRO row per region
        region_key = (region, "CRO")
        if region_key not in seen_region:
            seen_region.add(region_key)
            rows.append({
                "study_id":  STUDY_ID, "country": "", "site_id": "",
                "role":      "CRO",     "cro_name": cro_name, "lead_ctm_name": "",
                "data_source": DATA_SOURCE,
            })
    write_csv("study_team_assignments.csv",
              ["study_id", "country", "site_id", "role", "cro_name", "lead_ctm_name", "data_source"], rows)


# ── 8. tmf_milestones ──────────────────────────────────────────────────────────
def gen_tmf_milestones():
    rows = [{"study_id": STUDY_ID, "milestone_name": "Final TMF Transfer",
             "planned_date": "2027-06-01", "actual_date": "", "status": "Not Started",
             "delay_days": "", "data_source": DATA_SOURCE}]
    write_csv("tmf_milestones.csv",
              ["study_id", "milestone_name", "planned_date", "actual_date", "status", "delay_days", "data_source"], rows)


if __name__ == "__main__":
    print("Generating expanded mock data...")
    gen_site_master_extended()
    gen_trial_milestones()
    gen_regulatory_milestones()
    gen_participant_milestones()
    gen_protocol_versions()
    gen_study_portfolio()
    gen_study_team_assignments()
    gen_tmf_milestones()
    print("Done. 8 CSV files written.")
