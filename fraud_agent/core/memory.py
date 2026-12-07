"""Case memory: what the agent remembers between runs.

Without memory every run starts from zero. With it, the agent keeps a small local
SQLite database (``<out>/memory/case_memory.sqlite``) and a decisions file that
reviewers fill in (``<out>/memory/decisions.csv``), and it uses them to:

* label every flagged employee or customer **New**, **Repeat**, **Rising** (score up
  by ``rising_points`` or more since it was last flagged) or **Returned** (flagged
  before, missing from the previous run, back now), with the score change;
* apply **reviewer decisions**: an entity cleared as a false positive is held back from
  the review list until its review date, unless new evidence appears, in which case it
  is **reopened** with a plain-English note; confirmed and open cases stay listed;
* keep an **audit trail**: every run, every finding (by a stable key) and every decision,
  append-only, with when it was imported (OSFI E-23 monitoring, FINTRAC record keeping);
* report **rule feedback**: for each rule, how many reviewed cases it flagged were
  confirmed or false positives, with a suggestion when the false-positive rate is high.
  Nothing is retuned automatically: a person changes thresholds.yaml.

Memory reads only the agent's own outputs and the decisions file. It never reads the
synthetic answer key, and like the rest of the agent it stores IDs, never names.
"""
from __future__ import annotations

import hashlib
import logging
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

DECISIONS = ["Confirmed fraud", "Under investigation", "False positive", "Cleared"]
QUIET = {"False positive", "Cleared"}            # decisions that hold a case back from the review list
DECISION_COLUMNS = ["entity_id", "decision", "reason", "reviewer", "decided_on", "review_by"]
MEMORY_COLUMNS = ["memory_status", "previous_score", "score_change", "runs_flagged", "first_flagged",
                  "last_decision", "held_back", "memory_note"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (run_id INTEGER PRIMARY KEY, run_at TEXT, dataset TEXT, findings INTEGER,
    flagged INTEGER, recorded_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS entity_history (run_id INTEGER, entity_type TEXT, entity_id TEXT, risk_score REAL,
    tier TEXT, scenarios TEXT, findings INTEGER, PRIMARY KEY (run_id, entity_type, entity_id));
CREATE TABLE IF NOT EXISTS finding_history (run_id INTEGER, finding_key TEXT, entity_type TEXT, entity_id TEXT,
    rule_id TEXT, severity TEXT, PRIMARY KEY (run_id, finding_key));
CREATE TABLE IF NOT EXISTS decisions (decision_id INTEGER PRIMARY KEY, entity_id TEXT, decision TEXT, reason TEXT,
    reviewer TEXT, decided_on TEXT, review_by TEXT, row_hash TEXT UNIQUE, keys_at_decision TEXT,
    rules_at_decision TEXT, imported_at TEXT DEFAULT (datetime('now')), imported_after_run INTEGER);
"""


def finding_key(r) -> str:
    """Stable id for a finding across runs (finding_id is renumbered every run)."""
    raw = f"{r.rule_id}|{r.entity_type}|{r.entity_id}|{r.evidence}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


@dataclass
class MemoryReport:
    previous_runs: int = 0
    counts: dict = field(default_factory=dict)
    decisions_imported: int = 0
    decisions_rejected: list = field(default_factory=list)
    held_back: list = field(default_factory=list)
    reopened: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return dict(previous_runs=self.previous_runs, status_counts=self.counts,
                    decisions_imported=self.decisions_imported, decisions_rejected=self.decisions_rejected,
                    held_back=self.held_back, reopened=self.reopened)


class CaseMemory:
    def __init__(self, folder: str | Path, cfg: dict | None = None):
        self.folder = Path(folder)
        self.cfg = cfg or {}
        self.folder.mkdir(parents=True, exist_ok=True)
        self.db_path = self.folder / "case_memory.sqlite"
        self.decisions_path = self.folder / "decisions.csv"
        with closing(self._db()) as db:
            db.executescript(SCHEMA)
        if not self.decisions_path.exists():
            pd.DataFrame(columns=DECISION_COLUMNS).to_csv(self.decisions_path, index=False)

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _q(self, sql: str, params=()) -> pd.DataFrame:
        with closing(self._db()) as db:
            return pd.read_sql_query(sql, db, params=params)

    # ------------------------------------------------------------------ decisions
    def import_decisions(self, rep: MemoryReport) -> None:
        """Append new rows of decisions.csv (append-only; an edited row is a new decision)."""
        d = pd.read_csv(self.decisions_path, dtype=str).fillna("")
        if d.empty:
            return
        missing = [c for c in DECISION_COLUMNS if c not in d]
        if missing:
            rep.decisions_rejected.append(f"decisions.csv is missing column(s): {', '.join(missing)}")
            return
        last = self._q("SELECT MAX(run_id) AS r FROM runs").r.iloc[0]
        keys = self._q("SELECT entity_id, finding_key, rule_id FROM finding_history WHERE run_id = ?", (int(last),)) \
            if pd.notna(last) else pd.DataFrame(columns=["entity_id", "finding_key", "rule_id"])
        rows = []
        for i, r in d.iterrows():
            ent, dec = r.entity_id.strip(), r.decision.strip()
            if not ent:
                continue
            match = next((x for x in DECISIONS if x.lower() == dec.lower()), None)
            if not match:
                rep.decisions_rejected.append(f"row {i + 2}: '{dec}' is not one of {', '.join(DECISIONS)}")
                continue
            dates = {}
            for c in ("decided_on", "review_by"):
                v = pd.to_datetime(r[c], errors="coerce") if r[c] else pd.NaT
                if r[c] and pd.isna(v):
                    rep.decisions_rejected.append(f"row {i + 2}: {c} '{r[c]}' is not a date (use YYYY-MM-DD)")
                dates[c] = "" if pd.isna(v) else f"{v:%Y-%m-%d}"
            h = hashlib.sha1("|".join([ent, match, r.reason, r.reviewer, dates["decided_on"], dates["review_by"]]).encode()).hexdigest()
            k = keys[keys.entity_id == ent]
            rows.append((ent, match, r.reason, r.reviewer, dates["decided_on"] or f"{pd.Timestamp.now():%Y-%m-%d}",
                         dates["review_by"], h, ";".join(sorted(k.finding_key)), ";".join(sorted(set(k.rule_id))),
                         None if pd.isna(last) else int(last)))
        with closing(self._db()) as db, db:
            before = db.total_changes
            db.executemany("INSERT OR IGNORE INTO decisions (entity_id, decision, reason, reviewer, decided_on, review_by, "
                           "row_hash, keys_at_decision, rules_at_decision, imported_after_run) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
            rep.decisions_imported = db.total_changes - before

    def latest_decisions(self) -> pd.DataFrame:
        return self._q("SELECT * FROM decisions WHERE decision_id IN "
                       "(SELECT MAX(decision_id) FROM decisions GROUP BY entity_id)")

    # ------------------------------------------------------------------ apply + record
    def apply(self, findings: pd.DataFrame, register: pd.DataFrame, review: pd.DataFrame, summary: dict):
        """Annotate this run with what memory knows, then record it. Returns (register, review, report)."""
        rep = MemoryReport()
        self.import_decisions(rep)
        runs = self._q("SELECT * FROM runs ORDER BY run_id")
        rep.previous_runs = len(runs)
        hist = self._q("SELECT h.*, r.run_at FROM entity_history h JOIN runs r USING (run_id)")
        last_run = runs.run_id.iloc[-1] if len(runs) else None
        keys_now = findings.assign(finding_key=[finding_key(r) for r in findings.itertuples()]) if len(findings) \
            else findings.assign(finding_key=pd.Series(dtype=str))
        dec = self.latest_decisions().set_index("entity_id")
        rising = self.cfg.get("rising_points", 10)
        quiet_days = self.cfg.get("quiet_days", 180)
        today = pd.Timestamp.now().normalize()

        out = {c: [] for c in MEMORY_COLUMNS}
        for r in register.itertuples():
            h = hist[(hist.entity_type == r.entity_type) & (hist.entity_id == r.entity_id)].sort_values("run_id")
            prev = h.iloc[-1] if len(h) else None
            first = _day(h.run_at.iloc[0]) if len(h) else _day(summary.get("run_at"))
            n = len(h) + 1
            change = round(r.risk_score - prev.risk_score, 1) if prev is not None else None
            if prev is None:
                status, note = "New", "First time flagged."
            elif last_run is not None and prev.run_id != last_run:
                status, note = "Returned", f"Flagged before (last on {_day(prev.run_at)}), not in the previous run, back now."
            elif change >= rising:
                status, note = "Rising", f"Score up {change:+.0f} since {_day(prev.run_at)} ({prev.risk_score:.0f} to {r.risk_score:.0f})."
            else:
                status, note = "Repeat", f"Also flagged on {_day(prev.run_at)} (score then {prev.risk_score:.0f})."
            if prev is not None:
                note += f" Flagged in {n} of {len(runs) + 1} runs since {first}."
            held, last_dec = False, ""
            if r.entity_id in dec.index:
                d = dec.loc[r.entity_id]
                who = f" by {d.reviewer}" if d.reviewer else ""
                why = f" ({d.reason})" if d.reason else ""
                last_dec = f"{d.decision}, {d.decided_on}"
                if d.decision in QUIET:
                    until = pd.to_datetime(d.review_by, errors="coerce") if d.review_by else \
                        pd.Timestamp(d.decided_on) + pd.Timedelta(days=quiet_days)
                    known = set(filter(None, (d.keys_at_decision or "").split(";")))
                    new_keys = set(keys_now[(keys_now.entity_type == r.entity_type) & (keys_now.entity_id == r.entity_id)].finding_key) - known
                    if new_keys:
                        status = "Reopened"
                        note = (f"Marked '{d.decision}'{who} on {d.decided_on}{why}, but {len(new_keys)} new finding(s) "
                                f"appeared since, so it is back on the list. " + note)
                        rep.reopened.append(r.entity_id)
                    elif until >= today:
                        status, held = "Held back", True
                        note = (f"Marked '{d.decision}'{who} on {d.decided_on}{why}. No new evidence since, so it is held back "
                                f"from the review list until {until:%Y-%m-%d}. " + note)
                        rep.held_back.append(r.entity_id)
                    else:
                        status = "Review due"
                        note = (f"Marked '{d.decision}'{who} on {d.decided_on}; the review date {until:%Y-%m-%d} has passed, "
                                f"so it is listed again for a fresh look. " + note)
                else:
                    note = f"Reviewer decision: {d.decision}{who} on {d.decided_on}{why}. " + note
            out["memory_status"].append(status)
            out["previous_score"].append(None if prev is None else prev.risk_score)
            out["score_change"].append(change)
            out["runs_flagged"].append(n)
            out["first_flagged"].append(first)
            out["last_decision"].append(last_dec)
            out["held_back"].append(held)
            out["memory_note"].append(note.strip())
        register = register.assign(**out)
        rep.counts = register.memory_status.value_counts().to_dict() if len(register) else {}

        if len(review):
            m = register[register.entity_type == "Employee"].set_index("entity_id")[MEMORY_COLUMNS]
            review = review.drop(columns=[c for c in MEMORY_COLUMNS if c in review]).join(m, on="employee_id")
            review = review[~review.held_back.fillna(False).astype(bool)].copy()
            review["rank"] = range(1, len(review) + 1)
        self.record(keys_now, register, summary)
        return register, review, rep

    def record(self, keys_now: pd.DataFrame, register: pd.DataFrame, summary: dict) -> int:
        with closing(self._db()) as db, db:
            cur = db.execute("INSERT INTO runs (run_at, dataset, findings, flagged) VALUES (?,?,?,?)",
                             (summary.get("run_at"), summary.get("dataset"), len(keys_now), len(register)))
            rid = cur.lastrowid
            db.executemany("INSERT INTO entity_history VALUES (?,?,?,?,?,?,?)",
                           [(rid, r.entity_type, r.entity_id, float(r.risk_score), r.tier, r.scenarios, int(r.findings))
                            for r in register.itertuples()])
            db.executemany("INSERT OR IGNORE INTO finding_history VALUES (?,?,?,?,?,?)",
                           [(rid, r.finding_key, r.entity_type, r.entity_id, r.rule_id, r.severity)
                            for r in keys_now.itertuples()])
        return rid

    # ------------------------------------------------------------------ outputs
    def rule_feedback(self) -> pd.DataFrame:
        """Per rule: reviewed cases it flagged, how many were confirmed or false positives."""
        d = self.latest_decisions()
        cols = ["rule_id", "reviewed_cases", "confirmed", "false_positive_or_cleared", "open", "false_positive_rate", "suggestion"]
        if d.empty:
            return pd.DataFrame(columns=cols)
        rows = [(rule, x.decision) for x in d.itertuples() for rule in filter(None, (x.rules_at_decision or "").split(";"))]
        if not rows:
            return pd.DataFrame(columns=cols)
        t = pd.DataFrame(rows, columns=["rule_id", "decision"])
        g = t.groupby("rule_id").decision
        fb = pd.DataFrame({"reviewed_cases": g.size(),
                           "confirmed": g.apply(lambda s: (s == "Confirmed fraud").sum()),
                           "false_positive_or_cleared": g.apply(lambda s: s.isin(QUIET).sum()),
                           "open": g.apply(lambda s: (s == "Under investigation").sum())}).reset_index()
        closed = fb.confirmed + fb.false_positive_or_cleared
        fb["false_positive_rate"] = (fb.false_positive_or_cleared / closed.where(closed > 0)).round(3)
        need, limit = self.cfg.get("min_reviewed_for_tuning", 5), self.cfg.get("false_positive_rate_flag", 0.5)

        def suggest(r):
            if r.confirmed + r.false_positive_or_cleared < need:
                return f"Too few closed reviews to judge (need {need})."
            if r.false_positive_rate >= limit:
                return (f"{r.false_positive_rate:.0%} of closed reviews were false positives: review this rule's "
                        f"thresholds in thresholds.yaml with the first line.")
            return "Working as intended so far."
        fb["suggestion"] = fb.apply(suggest, axis=1)
        return fb[cols].sort_values(["false_positive_rate", "reviewed_cases"], ascending=False, na_position="last")

    def decision_log(self) -> pd.DataFrame:
        return self._q("SELECT decision_id, entity_id, decision, reason, reviewer, decided_on, review_by, "
                       "imported_at, imported_after_run FROM decisions ORDER BY decision_id")

    def run_log(self) -> pd.DataFrame:
        return self._q("SELECT run_id, run_at, dataset, findings, flagged, recorded_at FROM runs ORDER BY run_id")


def _day(ts) -> str:
    try:
        return f"{pd.Timestamp(ts):%Y-%m-%d}"
    except (ValueError, TypeError):
        return str(ts)


def apply_memory(result, out_dir: str | Path, thresholds: dict, folder: str | Path | None = None):
    """Run-level entry point used by run.py. Updates the RunResult in place and writes memory outputs."""
    cfg = thresholds.get("memory", {})
    folder = Path(folder) if folder else Path(out_dir) / cfg.get("folder", "memory")
    mem = CaseMemory(folder, cfg)
    reg, rev, rep = mem.apply(result.findings, result.register, result.employees_to_review, result.summary)
    result.register, result.employees_to_review = reg, rev
    result.summary["employees_to_review"] = len(rev)
    result.summary["memory"] = rep.as_dict()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mem.rule_feedback().to_csv(out / "memory_rule_feedback.csv", index=False)
    mem.decision_log().to_csv(out / "memory_decisions_log.csv", index=False)
    mem.run_log().to_csv(out / "memory_runs.csv", index=False)
    for msg in rep.decisions_rejected:
        log.warning("decisions.csv: %s", msg)
    return mem, rep
