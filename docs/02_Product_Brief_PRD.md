# Product Brief (PRD): Fraud Detection Agent

**Product owner:** Sharmila Adhya
**Version:** 0.1 DRAFT (Phase 1, Discovery & Scoping)
**Date:** 3 December 2026

> Synthetic data and a fictional bank ("Aurora Maple Bank") are used throughout.

---

## 1. Problem statement

Fraud analysts in Canadian banks review alerts from several disconnected systems: card fraud tools, AML transaction monitoring, and HR or access-log reviews for insider risk. As a result:

- **Insider involvement is missed** when an external fraud case is never linked to the employee who opened or approved the account.
- **Alerts are hard to explain**, which slows investigations and makes model-risk approval difficult.
- **Small institutions and teams lack tooling**; each new data source means custom work.

**Product vision:** *One explainable agent that looks across internal and external fraud, tells investigators who and what to review first and why, and recommends the controls that would prevent it from happening again.*

## 2. Target users and needs

| Persona | Need | What the agent gives them |
|---|---|---|
| **Fraud analyst** (2nd line) | Know which cases to work first | Ranked queue, risk score, plain-English reasons |
| **AML compliance officer** | Spot structuring and laundering typologies | AML findings mapped to FINTRAC indicators; STR-candidate list (no auto-filing) |
| **Branch / operations manager** (1st line) | Know which staff and processes need attention | Employees-to-review list; control gaps by branch |
| **Head of Fraud / CRO** | Enterprise view for the risk committee | Executive PDF report, heat map, trends |
| **Internal auditor** (3rd line) | Evidence that controls work | Control-to-finding mapping; full audit trail of rules and thresholds |
| **Data / model risk team** | Validate the model | Transparent rules, documented features, performance metrics |

## 3. Key user stories

1. *As a fraud analyst,* I want flagged employees ranked by risk score with the reasons listed, so I can start with the most serious cases.
2. *As a compliance officer,* I want customers with repeated cash deposits just under $10,000 identified, so I can decide whether an STR is needed.
3. *As a branch manager,* I want to see which of my staff breached segregation of duties, so I can fix access rights.
4. *As the CRO,* I want a one-page summary of fraud exposure by category and region for the quarterly risk committee.
5. *As an internal auditor,* I want each finding mapped to a COSO control principle, so I can test the right controls.
6. *As a data analyst at another institution,* I want to load my own files by editing one mapping file, so I can reuse the agent.

## 4. Product features (MVP)

| Feature | Description | Priority |
|---|---|---|
| Data loader + validator | Reads CSV/Excel, maps columns, flags data-quality issues | Must |
| Synthetic data generator | Fictional bank with planted, labelled fraud | Must |
| Sub-agent A: Internal/Employee | SoD, self-approval, dormant-account access, after-hours, fee reversals, ghost employees, expense splitting | Must |
| Sub-agent B: Payments & Card | Account takeover, velocity, new payee + large transfer, geo impossibility | Must |
| Sub-agent C: AML | Structuring, rapid in/out, round amounts, high-risk jurisdictions | Must |
| Sub-agent D: Identity & Apps | Shared identifiers, thin file + large loan, income mismatch | Must |
| Risk scoring + tiers | Rules plus anomaly score → 0–100 score; Low/Medium/High/Critical | Must |
| Collusion indicator | Links external cases to employees who touched the accounts | Should |
| Excel/CSV export | Full risk register, employee list, controls, data dictionary | Must |
| PDF executive report | Risk-committee style summary | Must |
| Word investigation memo | Editable per-employee case notes | Must |
| Interactive dashboard | Filters, drill-down, KPIs; single HTML file | Must |
| Performance report | Precision, recall, false positives vs planted labels | Must |
| Reusability demo | Second dataset via new mapping | Should |

## 5. Advantages of this agent

1. **Covers internal and external fraud in one view**, including employee–customer collusion links that siloed tools miss.
2. **Explainable by design:** every flag states which rule fired and why, which supports OSFI E-23 model-risk expectations and speeds up investigations.
3. **Aligned with Canadian frameworks:** OSFI E-21/B-13, FINTRAC/PCMLTFA, the Three Lines model, COSO and the ACFE Fraud Tree are built into the outputs.
4. **Reusable and scalable:** YAML configuration for columns and thresholds; a modular sub-agent design where new fraud categories plug in.
5. **Action-oriented:** it goes beyond detection to recommend specific preventive controls.
6. **Low cost:** open-source Python; no licences, servers or API fees.
7. **Privacy-safe demonstration:** synthetic data, with PII masking in the dashboard.

## 6. Limitations

1. **Synthetic data:** performance metrics only show the method works; they do not predict real-world accuracy.
2. **Batch, not real-time:** it analyzes data files after the fact and does not block transactions.
3. **Thresholds need local tuning** for each institution's products, customers and risk appetite.
4. **No independent model validation:** a real deployment would need Model Risk Management sign-off.
5. **Patterns, not intent:** a flag is a lead for human review, never proof of wrongdoing.
6. **Limited data types:** no voice, email, device-fingerprint or external bureau data in the MVP.
7. **English only** in the MVP.

## 7. Success metrics

| Metric | Target |
|---|---|
| Recall on planted scenarios | ≥ 85% |
| Precision on High/Critical tiers | ≥ 60% |
| Flags with an explanation | 100% |
| End-to-end runtime (200K transactions) | < 5 minutes |
| Time to adapt to a new dataset | < 1 hour (mapping file only) |
| Portfolio impact | Published on sharmila-adhya.com and GitHub; used in interviews |

## 8. Product phases (product-manager view)

| Stage | Product question | Output |
|---|---|---|
| **Discover** | Who are the users and what fraud matters most? | Personas, fraud taxonomy, this PRD |
| **Define** | What is the smallest product that proves value? | MVP feature list, success metrics |
| **Build (MVP)** | Does detection work and can it be explained? | Data, sub-agents, scoring |
| **Validate** | Does it meet targets? Would a bank trust it? | Performance report, threshold tuning |
| **Deliver** | Can users act on it easily? | Reports and dashboard |
| **Scale** | Does it work on other data and institutions? | Reusability demo, config guide |
| **Launch** | How is it presented? | GitHub, website case study |

*Project-manager view (scope, schedule, check-ins, risks) is in the Project Charter, section 11.*

## 9. Future enhancements (post-MVP)
- Real-time streaming detection
- Network/graph analytics for fraud rings
- An LLM-written narrative for each case (e.g. Claude), with human review
- French-language outputs
- Feedback loop: investigator outcomes retrain the model (first step delivered: case memory records outcomes and reports per-rule false-positive rates; thresholds are still changed by a person)
- Integration with case-management tools
