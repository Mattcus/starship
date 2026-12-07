"""Bank statements in the Vault (catch-up slice D): import a CSV, see spending by category. Plain rules, no AI, no bank logins.

- **Reading a statement.** The common Australian layouts are recognised: CommBank and ANZ (no header: date, amount,
  description[, balance]), and anything with a header row that names its columns (NAB, Westpac, ING, Up, Bendigo…),
  with either one amount column or separate debit and credit columns. Anything else returns its columns so the phone can
  ask which is the date, the amount and the description.
- **Nothing is saved until he says so.** `preview` reads and categorises but writes nothing; `save` writes the new lines.
- **Never doubled up.** Each line's fingerprint is its date, amount, tidied description and which repeat it is in that
  file (two identical coffees on one day are two lines). Importing the same statement, or an overlapping one, skips
  lines already in.
- **Categories** come from his rules first (taught by correcting a line), then a short starter list. Money in is
  "Income" unless a rule says otherwise. A hand-set category is never overwritten by a rule.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlmodel import Session, select

from .models import BankImport, BankTransaction, SpendRule

ROOM = "vault"
MAX_ROWS = 5000
MAX_BYTES = 2_000_000
OTHER = "Other"
INCOME = "Income"
TRANSFERS = "Transfers"
CATEGORIES = ["Groceries", "Eating out", "Transport", "Fuel", "Bills", "Subscriptions", "Shopping", "Health", "Home",
              "Kids", "Fun", "Gifts", "Travel", "Fees", TRANSFERS, INCOME, OTHER]

# Starter rules: a word or phrase in the tidied description → category. His own rules always come first.
STARTER: list[tuple[str, str]] = [
    ("bpay", "Bills"), ("osko", TRANSFERS), ("payid", TRANSFERS), ("transfer", TRANSFERS),
    ("coles express", "Fuel"), ("woolworths metro petrol", "Fuel"),
    ("woolworths", "Groceries"), ("coles", "Groceries"), ("aldi", "Groceries"), ("iga", "Groceries"), ("harris farm", "Groceries"),
    ("foodworks", "Groceries"),
    ("uber eats", "Eating out"), ("ubereats", "Eating out"), ("menulog", "Eating out"), ("doordash", "Eating out"),
    ("mcdonald", "Eating out"), ("kfc", "Eating out"), ("hungry jack", "Eating out"), ("guzman", "Eating out"),
    ("cafe", "Eating out"), ("coffee", "Eating out"), ("restaurant", "Eating out"), ("pizza", "Eating out"), ("sushi", "Eating out"),
    ("myki", "Transport"), ("ptv", "Transport"), ("opal", "Transport"), ("didi", "Transport"), ("uber", "Transport"),
    ("parking", "Transport"), ("citylink", "Transport"), ("linkt", "Transport"), ("eastlink", "Transport"),
    ("shell", "Fuel"), ("ampol", "Fuel"), ("caltex", "Fuel"), ("bp", "Fuel"), ("7-eleven", "Fuel"), ("united petrol", "Fuel"),
    ("telstra", "Bills"), ("optus", "Bills"), ("vodafone", "Bills"), ("agl", "Bills"), ("origin", "Bills"),
    ("energyaustralia", "Bills"), ("energy australia", "Bills"), ("red energy", "Bills"), ("yarra valley water", "Bills"),
    ("council", "Bills"), ("insurance", "Bills"), ("aussie broadband", "Bills"), ("tpg", "Bills"),
    ("netflix", "Subscriptions"), ("spotify", "Subscriptions"), ("apple.com", "Subscriptions"), ("disney", "Subscriptions"),
    ("stan.com", "Subscriptions"), ("youtube", "Subscriptions"), ("google", "Subscriptions"), ("adobe", "Subscriptions"),
    ("amazon prime", "Subscriptions"), ("binge", "Subscriptions"), ("patreon", "Subscriptions"), ("steam", "Fun"),
    ("kmart", "Shopping"), ("target", "Shopping"), ("big w", "Shopping"), ("jb hi-fi", "Shopping"), ("amazon", "Shopping"),
    ("officeworks", "Shopping"), ("myer", "Shopping"), ("david jones", "Shopping"), ("ebay", "Shopping"), ("uniqlo", "Shopping"),
    ("bunnings", "Home"), ("ikea", "Home"), ("mitre 10", "Home"),
    ("chemist", "Health"), ("pharmacy", "Health"), ("priceline", "Health"), ("medical", "Health"), ("dental", "Health"),
    ("physio", "Health"), ("gym", "Health"),
    ("childcare", "Kids"), ("early learning", "Kids"), ("school", "Kids"),
    ("cinema", "Fun"), ("hoyts", "Fun"), ("village", "Fun"), ("ticketek", "Fun"), ("ticketmaster", "Fun"),
    ("qantas", "Travel"), ("virgin", "Travel"), ("jetstar", "Travel"), ("airbnb", "Travel"), ("booking.com", "Travel"),
    ("fee", "Fees"), ("interest charged", "Fees"),
]
# Each starter word must start a word ("agl" isn't in "eagle"), but may run on ("mcdonald" in "mcdonalds").
STARTER_RULES = [(re.compile(r"(?<![a-z0-9])" + re.escape(word.strip())), category) for word, category in STARTER]

DATE_FORMATS = ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d %b %y", "%d %b %Y", "%d-%b-%y", "%d-%b-%Y", "%Y/%m/%d")
DATE_NAMES = ("date", "transaction date", "posted date", "effective date", "value date", "settled date", "time")
DESCRIPTION_NAMES = ("description", "narrative", "transaction details", "details", "payee", "merchant name", "merchant",
                     "transaction description", "memo")
AMOUNT_NAMES = ("amount", "total (aud)", "amount (aud)", "transaction amount", "value")
DEBIT_NAMES = ("debit", "debit amount", "withdrawal", "withdrawals", "money out")
CREDIT_NAMES = ("credit", "credit amount", "deposit", "deposits", "money in")


class StatementError(ValueError):
    """The file can't be read as a statement: the message says why, in plain words."""


@dataclass
class Mapping:
    date: int
    description: int
    amount: int | None = None
    debit: int | None = None
    credit: int | None = None
    has_header: bool = False

    def json(self) -> dict:
        return {"date": self.date, "description": self.description, "amount": self.amount, "debit": self.debit,
                "credit": self.credit, "has_header": self.has_header}


@dataclass
class Line:
    posted_on: date
    amount_cents: int
    description: str
    merchant: str
    fingerprint: str
    category: str = OTHER
    duplicate: bool = False


# ---------------------------------------------------------------- reading the file

def rows_of(text: str) -> list[list[str]]:
    if len(text.encode()) > MAX_BYTES:
        raise StatementError("That file is too big for one statement. Try a shorter date range.")
    text = text.lstrip("﻿")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text), dialect)]
    rows = [row for row in rows if any(row)]
    if not rows:
        raise StatementError("That file is empty.")
    if len(rows) > MAX_ROWS:
        raise StatementError(f"That's more than {MAX_ROWS} lines. Try a shorter date range.")
    return rows


def parse_date(text: str) -> date | None:
    text = text.strip()
    if re.match(r"^\d{4}-\d\d-\d\d[T ]\d", text):  # Up's "2026-12-01T10:00:00+11:00"
        text = text[:10]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_cents(text: str) -> int | None:
    """"-1,234.50", "$12.00", "+5.5", "(12.00)" and "12.00 DR" all read; blank is None."""
    raw = text.strip().replace("$", "").replace(",", "").replace(" ", "").replace("AUD", "")
    if not raw:
        return None
    sign = 1
    if raw.startswith("(") and raw.endswith(")"):
        raw, sign = raw[1:-1], -1
    upper = raw.upper()
    if upper.endswith("DR"):
        raw, sign = raw[:-2], -1
    elif upper.endswith("CR"):
        raw = raw[:-2]
    if raw.startswith("+"):
        raw = raw[1:]
    if raw.startswith("-"):
        raw, sign = raw[1:], -sign
    if not re.fullmatch(r"\d+(\.\d{1,2})?|\.\d{1,2}", raw):
        return None
    whole, _, part = raw.partition(".")
    return sign * (int(whole or 0) * 100 + int((part + "00")[:2]))


def _find(header: list[str], names: tuple[str, ...]) -> int | None:
    lowered = [cell.strip().lower() for cell in header]
    for name in names:
        if name in lowered:
            return lowered.index(name)
    return None


def detect(rows: list[list[str]]) -> tuple[Mapping | None, str]:
    """Work out the layout. Returns (mapping, label), or (None, "") when the phone needs to ask."""
    first = rows[0]
    if parse_date(first[0]) is None and any(cell.strip().lower() in DATE_NAMES for cell in first):
        day = _find(first, DATE_NAMES)
        text = _find(first, DESCRIPTION_NAMES)
        amount = _find(first, AMOUNT_NAMES)
        debit, credit = _find(first, DEBIT_NAMES), _find(first, CREDIT_NAMES)
        if day is not None and text is not None and (amount is not None or (debit is not None and credit is not None)):
            lowered = {cell.strip().lower() for cell in first}
            label = ("Westpac" if "narrative" in lowered else "NAB" if "transaction details" in lowered
                     else "Up" if "total (aud)" in lowered else "ING" if {"credit", "debit"} <= lowered else "With headings")
            return Mapping(day, text, amount if amount is not None else None,
                           None if amount is not None else debit, None if amount is not None else credit, True), label
        return None, ""
    # No header: CommBank (date, amount, description, balance) and ANZ (date, amount, description).
    if len(first) >= 3 and parse_date(first[0]) and parse_cents(first[1]) is not None:
        return Mapping(0, 2, amount=1), "CommBank" if len(first) >= 4 else "ANZ"
    return None, ""


def columns(rows: list[list[str]]) -> list[dict]:
    """Each column's heading (or number) and a sample value, for the phone to ask which is which."""
    header = rows[0]
    has_header = parse_date(header[0]) is None and not any(parse_cents(cell) is not None and cell for cell in header[:3])
    sample = rows[1] if has_header and len(rows) > 1 else rows[0]
    width = max(len(row) for row in rows[:20])
    return [{"index": i,
             "name": (header[i] if has_header and i < len(header) and header[i] else f"Column {i + 1}"),
             "sample": sample[i] if i < len(sample) else "",
             "has_header": has_header} for i in range(width)]


def merchant_of(description: str) -> str:
    """A tidy, stable key for "who": lower case, card and reference noise dropped, the first few words kept."""
    text = description.lower()
    text = re.sub(r"\b(visa|eftpos|debit|credit|card|purchase|pos|tap and pay|apple pay|google pay|value date:?)\b", " ", text)
    text = re.sub(r"\b(xx+\d*|\d{4,}|\d+/\d+(/\d+)?|ref\S*|receipt\S*)\b", " ", text)
    text = re.sub(r"\b(aus|au|australia|nsw|vic|qld|wa|sa|tas|act|nt)\b", " ", text)
    text = re.sub(r"[^a-z0-9.&' -]", " ", text)
    words = [word for word in text.split() if not word.isdigit()]
    return " ".join(words[:3])[:120]


def lines_of(rows: list[list[str]], mapping: Mapping) -> tuple[list[Line], int]:
    """Statement lines, with how many rows couldn't be read (blank amounts, footers…)."""
    body = rows[1:] if mapping.has_header else rows
    seen: Counter = Counter()
    lines, unreadable = [], 0
    for row in body:
        def cell(index: int | None) -> str:
            return row[index] if index is not None and index < len(row) else ""
        day = parse_date(cell(mapping.date))
        if mapping.amount is not None:
            cents = parse_cents(cell(mapping.amount))
        else:
            out, into = parse_cents(cell(mapping.debit)), parse_cents(cell(mapping.credit))
            cents = None if out is None and into is None else (into or 0) - abs(out or 0)
        text = " ".join(cell(mapping.description).split())[:300]
        if day is None or cents is None or cents == 0:
            unreadable += 1
            continue
        key = (day.isoformat(), cents, text.lower())
        seen[key] += 1
        print_ = hashlib.sha256("|".join([*map(str, key), str(seen[key])]).encode()).hexdigest()
        lines.append(Line(day, cents, text, merchant_of(text), print_))
    return lines, unreadable


# ---------------------------------------------------------------- categories

def rules(session: Session) -> dict[str, str]:
    return {row.merchant: row.category for row in session.exec(select(SpendRule)).all()}


def categorise(description: str, merchant: str, cents: int, taught: dict[str, str]) -> str:
    if merchant in taught:
        return taught[merchant]
    text = description.lower()
    for pattern, category in STARTER_RULES:
        if pattern.search(text):
            if cents > 0 and category not in (TRANSFERS,):
                return INCOME
            return category
    return INCOME if cents > 0 else OTHER


# ---------------------------------------------------------------- preview and save

def _mapping(rows: list[list[str]], given: dict | None) -> tuple[Mapping | None, str]:
    if given:
        try:
            mapping = Mapping(int(given["date"]), int(given["description"]),
                              None if given.get("amount") is None else int(given["amount"]),
                              None if given.get("debit") is None else int(given["debit"]),
                              None if given.get("credit") is None else int(given["credit"]),
                              bool(given.get("has_header", False)))
        except (KeyError, TypeError, ValueError):
            raise StatementError("Pick the date, the amount and the description columns.")
        if mapping.amount is None and (mapping.debit is None or mapping.credit is None):
            raise StatementError("Pick the amount column (or both the money-out and money-in columns).")
        return mapping, "Your columns"
    return detect(rows)


def read(session: Session, text: str, given: dict | None = None) -> dict:
    """Everything `preview` and `save` need, writing nothing."""
    rows = rows_of(text)
    mapping, layout = _mapping(rows, given)
    if mapping is None:
        return {"needs_mapping": True, "columns": columns(rows), "layout": "", "lines": [], "unreadable": 0}
    lines, unreadable = lines_of(rows, mapping)
    if not lines:
        raise StatementError("Couldn't find any dated amounts in that file. Check the columns.")
    known = set(session.exec(select(BankTransaction.fingerprint).where(
        BankTransaction.fingerprint.in_([line.fingerprint for line in lines]))).all())
    taught = rules(session)
    for line in lines:
        line.duplicate = line.fingerprint in known
        line.category = categorise(line.description, line.merchant, line.amount_cents, taught)
    return {"needs_mapping": False, "columns": columns(rows), "layout": layout, "mapping": mapping, "lines": lines,
            "unreadable": unreadable}


def preview(session: Session, text: str, given: dict | None = None) -> dict:
    found = read(session, text, given)
    lines: list[Line] = found["lines"]
    new = [line for line in lines if not line.duplicate]
    return {
        "needs_mapping": found["needs_mapping"],
        "layout": found["layout"],
        "mapping": found["mapping"].json() if found.get("mapping") else None,
        "columns": found["columns"],
        "new_count": len(new),
        "already_in": len(lines) - len(new),
        "unreadable": found["unreadable"],
        "first_on": min((line.posted_on for line in lines), default=None),
        "last_on": max((line.posted_on for line in lines), default=None),
        "out_cents": sum(line.amount_cents for line in new if line.amount_cents < 0),
        "in_cents": sum(line.amount_cents for line in new if line.amount_cents > 0),
        "lines": [{"posted_on": line.posted_on, "amount_cents": line.amount_cents, "description": line.description,
                   "category": line.category, "duplicate": line.duplicate} for line in lines[:200]],
    }


def save(session: Session, text: str, given: dict | None = None, file_name: str = "", account: str = "") -> dict:
    found = read(session, text, given)
    if found["needs_mapping"]:
        raise StatementError("Pick the date, the amount and the description columns first.")
    lines: list[Line] = found["lines"]
    new = [line for line in lines if not line.duplicate]
    record = BankImport(file_name=file_name[:200], layout=found["layout"], account=account[:80], added=len(new),
                        skipped=len(lines) - len(new), room=ROOM,
                        first_on=min((line.posted_on for line in lines), default=None),
                        last_on=max((line.posted_on for line in lines), default=None))
    session.add(record)
    session.flush()
    for line in new:
        session.add(BankTransaction(posted_on=line.posted_on, amount_cents=line.amount_cents, description=line.description,
                                    merchant=line.merchant, category=line.category, account=account[:80],
                                    fingerprint=line.fingerprint, import_id=record.id, room=ROOM))
    session.commit()
    return {"added": record.added, "already_in": record.skipped, "first_on": record.first_on, "last_on": record.last_on}


# ---------------------------------------------------------------- correcting a category teaches the rule

def recategorise(session: Session, row: BankTransaction, category: str, teach: bool = True) -> int:
    """Set this line's category by hand. With `teach`, every other line from the same merchant that a rule set follows
    it, and later imports do too. Returns how many other lines changed."""
    category = category.strip()[:40]
    if not category:
        raise ValueError("Pick a category.")
    row.category, row.category_by = category, "you"
    session.add(row)
    changed = 0
    if teach and row.merchant:
        rule = session.exec(select(SpendRule).where(SpendRule.merchant == row.merchant)).first()
        if rule:
            rule.category, rule.updated_at = category, datetime.now(timezone.utc)
        else:
            rule = SpendRule(merchant=row.merchant, category=category, room=ROOM)
        session.add(rule)
        others = session.exec(select(BankTransaction).where(BankTransaction.merchant == row.merchant,
                                                            BankTransaction.category_by == "rule",
                                                            BankTransaction.id != row.id)).all()
        for other in others:
            if other.category != category:
                other.category = category
                session.add(other)
                changed += 1
    session.commit()
    return changed


# ---------------------------------------------------------------- the spending screen

def month_bounds(month: str | None, today: date) -> tuple[date, date]:
    if month:
        try:
            start = datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise ValueError("Month looks like 2026-12.")
    else:
        start = today.replace(day=1)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return start, end


def screen(session: Session, today: date, month: str | None = None) -> dict:
    start, end = month_bounds(month, today)
    rows = session.exec(select(BankTransaction).where(BankTransaction.posted_on >= start, BankTransaction.posted_on < end)
                        .order_by(BankTransaction.posted_on.desc(), BankTransaction.id.desc())).all()
    spent = [row for row in rows if row.amount_cents < 0 and row.category not in (TRANSFERS,)]
    out_total = -sum(row.amount_cents for row in spent)
    by: dict[str, list[BankTransaction]] = defaultdict(list)
    for row in spent:
        by[row.category].append(row)
    categories = sorted(({"name": name, "cents": -sum(r.amount_cents for r in items), "count": len(items)}
                         for name, items in by.items()), key=lambda item: -item["cents"])
    for item in categories:
        item["share"] = round(item["cents"] / out_total, 3) if out_total else 0
    months = sorted({row.strftime("%Y-%m") for row in session.exec(select(BankTransaction.posted_on)).all()}, reverse=True)
    last = session.exec(select(BankImport).order_by(BankImport.id.desc())).first()
    return {
        "month": start.strftime("%Y-%m"),
        "label": start.strftime("%B %Y"),
        "out_cents": out_total,
        "in_cents": sum(row.amount_cents for row in rows if row.amount_cents > 0 and row.category != TRANSFERS),
        "transfers_cents": sum(row.amount_cents for row in rows if row.category == TRANSFERS),
        "categories": categories,
        "transactions": [{"id": row.id, "posted_on": row.posted_on, "amount_cents": row.amount_cents,
                          "description": row.description, "merchant": row.merchant, "category": row.category,
                          "category_by": row.category_by} for row in rows[:400]],
        "months": months,
        "category_names": CATEGORIES,
        "last_import": None if last is None else {"at": last.created_at, "file_name": last.file_name, "added": last.added,
                                                  "first_on": last.first_on, "last_on": last.last_on},
    }
