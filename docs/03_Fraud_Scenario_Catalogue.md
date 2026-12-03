# Fraud Scenario Catalogue

**Version:** 0.2 (Phase 1, Categories 6 and 7 approved)
**Date:** 3 December 2026
**Source:** Scenario list provided by Sharmila Adhya, mapped by the project team to data sources and detection methods

> Synthetic data, fictional bank. A detection signal is a lead for human review, not proof of fraud.

---

## How to read this catalogue

- **★ Priority:** a scenario Sharmila named explicitly. It is always planted in the synthetic data.
- **MVP status:**
  - **Planted:** fake cases are created in the synthetic data, and the agent must detect them (recall is measured).
  - **Detect only:** the rule is built and runs, but no cases are planted (shows coverage).
  - **Taxonomy only:** needs data a fraud-analytics team does not normally hold (e.g. consolidated financial statements, document-management logs). Listed with the controls that address it, but not automated in the MVP.
- **Data:** the synthetic table that carries the signal (see the table list at the end).

---

## Category 1: Customer Account and Transaction Fraud

| ID | Scenario | Detection signal | Data | MVP |
|---|---|---|---|---|
| C1-01 | Unauthorized withdrawals | Withdrawal processed by an employee with no customer authentication (no card/PIN, no ID scan) and no customer-present record | transactions, access_log | Planted |
| C1-02 ★ | Dormant account manipulation: privileged access to dormant clients' profiles to withdraw funds | Employee views a dormant account (12+ months inactive), the account is reactivated, then funds leave within 7 days; the employee is not the assigned advisor | access_log, accounts, transactions | Planted |
| C1-03 ★ | Unauthorized fund transfers: employee changes transfer instructions and diverts funds | Standing transfer or wire instruction changed by an employee, then the next payment goes to a new account (often an employee-linked or mule account) | account_change_log, transactions | Planted |
| C1-04 | Account takeover assistance | Employee looks up a customer profile; within 14 days that customer suffers an external account takeover (password reset + new device + large transfer) | access_log, transactions | Planted (collusion link) |
| C1-05 ★ | Unauthorized account modifications: employee changes the customer's email to intercept notifications | Email/phone changed by an employee, no customer-initiated request, followed by large transactions within 72 hours; the new email domain or phone appears on other accounts | account_change_log, transactions | Planted |
| C1-06 ★ | Cash transaction manipulation: teller receives a $2,000 deposit but records $1,500 | Customer deposit slip / ATM-image amount ≠ amount posted; repeated small shortfalls by the same teller; balanced drawer despite the shortfall | teller_cash_log, transactions | Planted |
| C1-07 | Transaction reversal fraud | High reversal/cancellation rate for an employee versus peers; reversals just after month-end close; reversals on accounts linked to the employee | transactions | Planted |
| C1-08 | Customer refund manipulation (fee reversals / skimming) | Fee refunds credited to the employee's own, relatives' or "friendly" accounts; refunds with no complaint ticket | transactions, account_change_log | Planted |
| C1-09 | Unauthorized beneficiary changes | Beneficiary or payee added by an employee and paid within 48 hours; the same payee added to several unrelated customers | account_change_log, transactions | Planted |
| C1-10 | Customer identity misuse | Same customer ID used to open new products at branches far from the customer's home, all handled by the same employee | accounts, access_log | Detect only |

## Category 2: Loan and Mortgage Fraud

| ID | Scenario | Detection signal | Data | MVP |
|---|---|---|---|---|
| C2-01 ★ | Falsifying income: employee raises client income to qualify a larger mortgage | Stated income edited upward after the initial credit decision; income far above deposit history; the edit was made by the approving officer | loans, loan_change_log, transactions | Planted |
| C2-02 | Fictitious loan applications | Applicant identity shares phone/address/SIN with other applicants or with the employee; no prior relationship; fast funding | loans, customers, employees | Planted |
| C2-03 | Bypassing credit checks | Loan approved with no credit bureau pull recorded, or approved above the officer's authority limit | loans, access_log | Planted |
| C2-04 | Collusion with borrowers (kickbacks) | One officer approves an unusually high share of borrowers who later default; borrower payments to the officer or their relatives | loans, transactions | Planted |
| C2-05 | Mortgage valuation manipulation | Appraised value far above comparable properties in the same postal area; the same appraiser repeatedly used by one officer | loans | Planted |
| C2-06 | Unauthorized loan modifications | Rate, term or balance changed without a second approval; changes clustered on loans linked to the officer | loan_change_log | Planted |
| C2-07 | Loan disbursement fraud | Disbursement account differs from the borrower's own account or the lawyer's trust account | loans, transactions | Planted |
| C2-08 | Document forgery | Same document hash or template used across unrelated applicants | loans (document metadata) | Detect only |
| C2-09 | Credit limit manipulation | Limit increased with no request or review, by an employee outside the credit role | account_change_log | Planted |
| C2-10 | Concealing loan defaults | Due dates pushed forward or arrears cleared repeatedly by the same employee without matching payments | loan_change_log, transactions | Planted |

## Category 3: Internal Employee and Payroll Fraud

| ID | Scenario | Detection signal | Data | MVP |
|---|---|---|---|---|
| C3-01 | Ghost employees | Paid employee with no system logins, no timesheets, no manager; bank account shared with another employee | payroll, employees, access_log | Planted |
| C3-02 | Timesheet manipulation | Overtime claimed on days with no logins or badge activity | timesheets, access_log | Planted |
| C3-03 | Expense reimbursement fraud | Duplicate receipts; claims split to stay under the approval limit; weekend or holiday claims | expenses | Planted |
| C3-04 | Procurement fraud | Purchases split under the tender threshold; one requester always picks the same vendor | invoices, vendors | Planted |
| C3-05 | Salary diversion | Payroll bank account changed and then changed back after one pay cycle; new account belongs to another employee | payroll_change_log | Planted |
| C3-06 | Duplicate payment fraud | Same amount, payee and reference paid twice within 30 days | payroll, invoices, expenses | Planted |
| C3-07 | Unauthorized bonus payments | Bonus paid with no approval record, or approved by the recipient's subordinate | payroll | Planted |
| C3-08 | Fictitious employee benefits | Benefit claims for dependants not on file; claim frequency far above peers | expenses (benefits) | Detect only |
| C3-09 | Corporate card misuse | Personal merchant categories (MCC) on corporate cards; split transactions; spending while on leave | corp_card | Planted |
| C3-10 | Payroll record manipulation | Salary, tax or deduction edits by a payroll user to their own or a colleague's record | payroll_change_log | Planted |

## Category 4: Data Manipulation and Financial Reporting Fraud

| ID | Scenario | Detection signal | Data | MVP |
|---|---|---|---|---|
| C4-01 | Financial statement manipulation | Needs consolidated statements and the close process | n/a | Taxonomy only |
| C4-02 | Concealing financial losses | Losses parked in suspense/holding accounts; write-offs just below review thresholds | gl_journal | Detect only |
| C4-03 | Reconciliation manipulation | Reconciling items cleared with manual "plug" entries; the same preparer and approver | reconciliations, gl_journal | Planted |
| C4-04 | Unauthorized journal entries | Manual entries posted after hours, by a non-finance user, round amounts, no supporting document reference, self-approved | gl_journal | Planted |
| C4-05 | Regulatory reporting manipulation | Needs regulatory returns (OSFI/FINTRAC) | n/a | Taxonomy only |
| C4-06 | Revenue recognition manipulation | Fee income booked just before quarter-end and reversed just after | gl_journal | Detect only |
| C4-07 | Asset misappropriation | Needs a fixed-asset register and physical counts | n/a | Taxonomy only |
| C4-08 | Suspense account manipulation | Suspense balances that age past 90 days; items repeatedly moved between suspense accounts | gl_journal | Planted |
| C4-09 | Audit evidence manipulation | Needs document-management logs | n/a | Taxonomy only |
| C4-10 | Performance reporting manipulation | Needs KPI/sales data, e.g. accounts opened without customer consent to hit targets | accounts | Detect only |

## Category 5: Confidential Information and Insider Fraud

| ID | Scenario | Detection signal | Data | MVP |
|---|---|---|---|---|
| C5-01 | Insider information misuse | See C5-04 and C5-09 | employee_trades | Detect only |
| C5-02 | Customer data theft | Bulk profile views or exports far above role baseline; USB/print/export events | access_log | Planted |
| C5-03 | Unauthorized credit checks | Credit bureau pull with no linked application or customer request | access_log, loans | Planted |
| C5-04 | Trading on confidential information | Employee trades a security on the restricted list shortly before an announcement | employee_trades, restricted_list | Planted (optional) |
| C5-05 | Credential sharing | Same user ID logged in from two locations at once, or while the employee is on leave | access_log, timesheets | Planted |
| C5-06 ★ | Confidential information disclosure: employee shares account information with fraudsters | Employee views customer profiles that have no business link to them; those customers are later hit by external fraud (social engineering, ATO) | access_log, transactions | Planted (collusion link) |
| C5-07 | Insider collusion | Several victims of an external fraud ring were all viewed by the same employee beforehand | access_log, transactions | Planted (collusion link) |
| C5-08 | Unauthorized customer profiling | Searches skewed toward elderly, high-balance or dormant customers outside the employee's portfolio | access_log, customers | Planted |
| C5-09 | Misuse of M&A information | Same as C5-04, with deal code names on the restricted list | employee_trades, restricted_list | Detect only |
| C5-10 | Customer information extraction | Report downloads or screen-scrapes beyond role entitlement | access_log | Planted |

## Category 6: Fraud Involving External Vendors and Third Parties

*The scenario list provided ended after item 5. C6-06 to C6-09 were proposed by the project team and approved by Sharmila (bid rigging was removed at review).*

| ID | Scenario | Detection signal | Data | MVP |
|---|---|---|---|---|
| C6-01 | Vendor kickbacks | Rising spend with one vendor while that vendor's prices exceed peers; payments from the vendor to the employee | invoices, transactions | Planted |
| C6-02 | Fake vendor creation | Vendor with no website/business number, a PO box, or a bank account, address or phone matching an employee | vendors, employees | Planted |
| C6-03 | Invoice manipulation | Duplicate invoice numbers; invoices just under approval limits; amounts above the PO | invoices | Planted |
| C6-04 | Conflict-of-interest concealment | Vendor director surname/address matches an employee or relative; no conflict declaration | vendors, employees | Planted |
| C6-05 | Collusion with external fraudsters | Same as C5-07 (collusion link) | access_log, transactions | Planted |
| C6-06 | Contract manipulation | Contract value raised by amendments or change orders after award without re-tender; the same employee raises and approves the amendments | invoices, vendors | Planted |
| C6-07 | Outsourced service provider data misuse | Contractor/third-party user IDs access customer records outside the contract scope or outside business hours | access_log, employees | Planted |
| C6-08 | Broker / intermediary collusion | One mortgage broker's deals always go to the same officer and default at well above the average rate | loans | Planted |
| C6-09 | Money mule accounts via vendors or customers | A vendor or customer account receives many inbound transfers from unrelated customers and pays out quickly | transactions, vendors | Detect only |

## Category 7: Cyber and Digital Channel Insider Fraud

*Proposed by the project team, since Category 7 was not received, and approved by Sharmila. All scenarios with an available data source are planted.*

| ID | Scenario | Detection signal | Data | MVP |
|---|---|---|---|---|
| C7-01 | Privileged access abuse | IT administrator grants or raises their own entitlements, or grants access with no access-request ticket | entitlement_log | Planted |
| C7-02 | Use of orphaned accounts | Logins on the user ID of a terminated or long-leave employee | access_log, employees | Planted |
| C7-03 | Disabling fraud or security controls | Fraud-rule thresholds raised or alerts suppressed by one user, followed by fraud that the rule would have caught | system_config_log | Planted |
| C7-04 | Unauthorized digital limit changes | Online e-Transfer/wire limits raised by an employee (not the customer), then used within 24 hours | account_change_log, transactions | Planted |
| C7-05 | MFA reset / SIM-swap assistance | Call-centre employee resets MFA or changes the phone number without passing verification, then account takeover follows | account_change_log, transactions | Planted (collusion link) |
| C7-06 | Malicious code or backdoors | Needs source-code and deployment logs | n/a | Taxonomy only |
| C7-07 | Log tampering or deletion | Unexplained gaps in a user's or system's access-log sequence | access_log | Planted |
| C7-08 | Remote access misuse | VPN logins from foreign or anonymizing IPs, or from two places at once | access_log | Planted |
| C7-09 | Production data in test environments | Needs environment and data-masking inventory | n/a | Taxonomy only |
| C7-10 | Internal phishing / credential harvesting | Needs email-security logs | n/a | Taxonomy only |

---

## Sub-agent structure and build waves

**10 sub-agents under one orchestrator.** Each internal category is its own sub-agent; external fraud has 3.

| Sub-agent | Covers | Wave |
|---|---|---|
| INT-1 Account & Transaction | Category 1 | Wave 1 |
| INT-2 Loan & Mortgage | Category 2 | Wave 1 |
| INT-5 Confidential Info & Insider | Category 5 | Wave 1 |
| EXT-1 Payments & Card | E1 | Wave 1 |
| EXT-2 AML | E2 | Wave 1 |
| EXT-3 Identity & Applications | E3 | Wave 1 |
| Collusion linker | Links INT and EXT findings | Wave 1 |
| INT-3 Payroll & Expense | Category 3 | Wave 2 |
| INT-4 Financial Reporting & Data | Category 4 | Wave 2 |
| INT-6 Vendor & Third Party | Category 6 | Wave 2 |
| INT-7 Cyber & Digital Channel | Category 7 | Wave 2 |

Wave 1 delivers the full pipeline (data → sub-agents → scoring → Excel/PDF/Word/dashboard). Wave 2 adds four sub-agents as plug-ins without changing the core, which demonstrates scalability.

---

## External fraud categories (from the plan)

| ID | Sub-agent | Scenario | MVP |
|---|---|---|---|
| E1-01 | Payments & Card | Account takeover (password reset + new device + large transfer) | Planted |
| E1-02 | Payments & Card | Spending velocity spike / card testing | Planted |
| E1-03 | Payments & Card | New payee, then immediate large e-Transfer or wire | Planted |
| E1-04 | Payments & Card | Geographic impossibility (two cities, short interval) | Planted |
| E2-01 | AML | Structuring: repeated cash just under $10,000 (LCTR threshold) | Planted |
| E2-02 | AML | Rapid movement of funds in and out (pass-through / funnel accounts) | Planted |
| E2-03 | AML | Round-amount transfers to high-risk jurisdictions | Planted |
| E3-01 | Identity & Apps | Synthetic identity: shared phone/address/SIN across applicants | Planted |
| E3-02 | Identity & Apps | Thin credit file with a large loan request | Planted |
| E3-03 | Identity & Apps | Declared income inconsistent with deposits | Planted |

---

## Synthetic data tables needed

| Table | Purpose |
|---|---|
| employees | Role, branch, manager, hire date, authority limits, bank account, address |
| customers | Demographics (synthetic), address, phone, email, SIN token, risk rating |
| accounts | Type, open date, status (active/dormant), assigned advisor |
| transactions | All money movement with channel, employee ID (if staff-processed), reversal flag |
| teller_cash_log | Deposit slip / image amount vs posted amount; drawer balance |
| account_change_log | Contact, beneficiary, payee and instruction changes: who, when, channel |
| access_log | Profile views, searches, exports, credit pulls, logins (location, device) |
| loans, loan_change_log | Applications, income, appraisal, approvals, modifications, disbursement |
| payroll, payroll_change_log, timesheets | Pay runs, bank account changes, hours, overtime |
| expenses, corp_card | Expense claims, receipts, corporate card spend |
| vendors, invoices | Vendor master, POs, invoices, payments |
| gl_journal, reconciliations | Manual journal entries, suspense accounts, reconciliation sign-offs |
| employee_trades, restricted_list | (optional) Personal trading and restricted securities |
| entitlement_log, system_config_log | (Wave 2) Access grants and fraud-rule/alert configuration changes |

## Count summary

| Status | Count |
|---|---|
| Planted | 63 |
| Detect only | 9 |
| Taxonomy only | 7 |
| **Total scenarios** | **79** (69 internal, 10 external) |
