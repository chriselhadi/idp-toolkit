#!/usr/bin/env python3
"""Synthetic Pediatrics Handoff (fictional names, MRNs, doctors and values), in the shape read_file_content gives
for the real .docx: one 5-column pipe table, an empty header row, a ':-:' rule row, a full-width banner row, then
patient rows whose cell lines run together (the export drops the line breaks).

Usage: peds_fixture.py <out.json> [YYYY-MM-DD]   (dates are set relative to that day; default 2026-12-05)
As a module: doc(today, extra_rows) -> the fileContent text; write(path, today, extra_rows).
"""
import datetime as dt, json, sys


def doc(today="2026-12-05", extra_rows=()):
    t = dt.date.fromisoformat(today)

    def d(k, year=True):
        x = t - dt.timedelta(days=k)
        return x.strftime("%d/%m/%Y") if year else x.strftime("%d/%m")

    def dot(k):
        return (t - dt.timedelta(days=k)).strftime("%d.%m")

    nicu = (
        "| NICU 2Baby (Testmother) PlaceholderDr Alpha ExampleCs ID Dr Beta ExampleDOB: %s"
        "DOA: %sMRN: 900101Mom BG: O+Dad BG: A+BW 1450 g "
        "| 30+2 WGA baby boy born by C-section to a 35 yo G2P1 mother. Toxo/rubella: immune/immune"
        "Admitted for prematurity R/O EONS vs RDS "
        "| DOL: 4 GA: 30+2 BW: 1.45kg CW: 1.40 (+20g)Resp: nCPAP PEEP 5 FiO2 30%%"
        "Labs (%s): wbc 12, Hb 10 g/dL, CO2 22 Mg 2, CRP 15 mg/L"
        "Blood culture (%s): pending "
        "| UV line D3TFI: 150cc/kg/dayD10%%W + 3 meq/kg NaCl"
        "Ampicillin 100mg/kg/dose Q12h D3Gentamicin 4mg/kg Q24h D3"
        "Caffeine loading dose 20 mg/kg once then 5 mg/kg OD D2Pediavit 0.5 ml OD at 9am"
        "Blood Transfusion 15ml/kg given on %s "
        "| Pending:- Blood culture (%s)Update: ID: -keep ampicillin and gentamicin, follow up the culture |"
    ) % (d(4), d(4), dot(1), d(3, False), d(2, False), d(3, False))
    picu = (
        "| PICU 3Zed TestcaseDr. Gamma ExampleCs Cardio (Dr. Delta Example)DOB: 10.03.2019DOA: %sMRN: 900102Wt: 22kg "
        "| 7 years old boy presenting with fever and cough for three days "
        "| Vitals: fever 38.9 (%s)Lungs: right crackles CXR (%s): right lower lobe consolidation "
        "| IV D5NSS M rate 60 cc/hrCeftriaxone 75mg/kg div bid D2Klacid 7.5mg/kg BID D1"
        "IVIG 2g/kg onceParacetamol 15mg/Kg PRNVentolin Q4hNSS Neb PRNQ4h "
        "| Pending:Blood culture (%s) |"
    ) % (d(2).lstrip("0"), d(1, False), d(2, False), d(2, False))
    ward = (
        "| 352Yara FixturenameDOB: 15.07.2021DOA: %sMRN: 900103Dr. Epsilon ExampleCs. Dr. Zeta ExampleW: 16kg "
        "| Case of 5 years old girl, she was DC on augmentin 90mg/kg div BID for 7 days, took 1ml syrup at home "
        "| Labs %s: Wbc 9 CRP 40Chest X-ray (%s): right infiltrates "
        "| IV D5NSS M Rate 54 cc/hrCeftriaxone 600mg IV onceClindamycin IV 30mg/kg div Q8h D3"
        "PARACETAMOL PRNADVIL PRNHome meds:Urbanil 10mg BID, PULMICORT 0.5MG BID "
        "| Pending:Multiplex pneumonia panel (%s) |"
    ) % (d(3), d(3, False), d(2, False), d(2, False))
    truncated = (
        "| 35 Xavi TestrowDr Eta Example (Dr Theta Example)CS Dr Iota Example MRN: 900104DOB: 14/02/2023DOA:%s  "
        "| This is the case of a 3year-old boy with a febrile seizure "
        "| Vitals: 38.3 at presentation (%s)Rapid test: Flu A positive |  |  |"
    ) % (d(0), d(0, False))
    lines = [
        "|  |  |  |  |  |",
        "| :-: | :-: | :-: | :-: | :-: |",
        "| Nursery: call the desk before rounding to make sure the babies are not feeding  |  |  |  |  |",
        nicu, picu, ward, truncated,
    ] + list(extra_rows)
    return "\n".join(lines)


def write(path, today="2026-12-05", extra_rows=()):
    json.dump({"fileContent": doc(today, extra_rows), "title": "Pediatrics Handoff.docx"}, open(path, "w", encoding="utf-8"))


if __name__ == "__main__":
    write(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "2026-12-05")
    print("peds fixture: %s" % sys.argv[1])
