"""Catch-up slice D: bank statements into the Vault."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import bank, crew_life
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import BankImport, BankTransaction, NotificationSettings, SpendRule

COMMBANK = """01/12/2026,"-54.20","WOOLWORTHS 3344 FITZROY VIC AUS Card xx1234 Value Date: 30/11/2026","+1,203.11"
02/12/2026,"-4.50","CAFE GRIND RICHMOND","+1,198.61"
02/12/2026,"-4.50","CAFE GRIND RICHMOND","+1,194.11"
03/12/2026,"+2,500.00","Salary BRX PTY LTD","+3,694.11"
04/12/2026,"-120.00","Transfer to Savings NetBank","+3,574.11"
05/12/2026,"-89.00","AGL ENERGY BPAY","+3,485.11"
06/12/2026,"-12.99","EAGLE BOYS PIZZA","+3,472.12"
"""

WESTPAC = """Bank Account,Date,Narrative,Debit Amount,Credit Amount,Balance,Categories,Serial
032000123456,07/12/2026,"DEBIT CARD PURCHASE COLES 0712 MELBOURNE",31.40,,1000.00,OTHER,
032000123456,08/12/2026,"DEPOSIT ONLINE FROM J SMITH",,50.00,1050.00,DEP,
"""

UP = """Time,BSB / Account Number,Transaction Type,Payee,Description,Category,Tags,Subtotal (AUD),Currency,Subtotal (Transaction Currency),Round Up (AUD),Total (AUD),Payment Method,Settled Date
2026-12-09T10:00:00+11:00,,Purchase,Netflix,Netflix,tv-and-music,,-18.99,AUD,-18.99,,-18.99,card,2026-12-10
"""

ODD = """When;What;How much
09.12.2026;Mystery shop;-10,00
"""


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: date(2026, 12, 10))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings())
        session.commit()
        yield session


def test_amounts_and_dates_read_the_australian_ways():
    assert bank.parse_cents("-1,234.50") == -123450 and bank.parse_cents("+5.5") == 550 and bank.parse_cents("$12") == 1200
    assert bank.parse_cents("(12.00)") == -1200 and bank.parse_cents("12.00 DR") == -1200 and bank.parse_cents("") is None
    assert bank.parse_cents("abc") is None
    assert bank.parse_date("01/12/2026") == date(2026, 12, 1) and bank.parse_date("05 Dec 26") == date(2026, 12, 5)
    assert bank.parse_date("2026-12-09T10:00:00+11:00") == date(2026, 12, 9)


def test_commbank_is_recognised_and_preview_saves_nothing(db):
    found = bank.preview(db, COMMBANK)
    assert found["layout"] == "CommBank" and not found["needs_mapping"]
    assert found["new_count"] == 7 and found["already_in"] == 0
    cats = {line["description"]: line["category"] for line in found["lines"]}
    assert cats["CAFE GRIND RICHMOND"] == "Eating out"
    assert cats["Salary BRX PTY LTD"] == "Income"
    assert cats["Transfer to Savings NetBank"] == "Transfers"
    assert cats["AGL ENERGY BPAY"] == "Bills"
    assert cats["EAGLE BOYS PIZZA"] == "Eating out"  # pizza, not AGL
    assert found["lines"][0]["category"] == "Groceries"
    assert bank.categorise("SHELL COLES EXPRESS 1234", "shell coles express", -3100, {}) == "Fuel"
    assert db.exec(select(BankTransaction)).all() == []


def test_reimport_never_doubles_up_but_keeps_two_identical_coffees(db):
    first = bank.save(db, COMMBANK, file_name="dec.csv")
    assert first["added"] == 7
    coffees = db.exec(select(BankTransaction).where(BankTransaction.description == "CAFE GRIND RICHMOND")).all()
    assert len(coffees) == 2
    again = bank.save(db, COMMBANK)
    assert again["added"] == 0 and again["already_in"] == 7
    overlap = COMMBANK + '07/12/2026,"-9.00","MYKI TOP UP","+3,463.12"\n'
    assert bank.preview(db, overlap)["new_count"] == 1
    assert len(db.exec(select(BankImport)).all()) == 2


def test_header_layouts_with_debit_and_credit_columns(db):
    westpac = bank.preview(db, WESTPAC)
    assert westpac["layout"] == "Westpac"
    assert [line["amount_cents"] for line in westpac["lines"]] == [-3140, 5000]
    assert westpac["lines"][0]["category"] == "Groceries"
    up = bank.preview(db, UP)
    assert up["layout"] == "Up" and up["lines"][0]["amount_cents"] == -1899 and up["lines"][0]["category"] == "Subscriptions"


def test_unknown_layout_asks_which_column_is_which(db):
    found = bank.preview(db, ODD)
    assert found["needs_mapping"] and [c["name"] for c in found["columns"]] == ["When", "What", "How much"]
    with pytest.raises(bank.StatementError):
        bank.preview(db, ODD, {"date": 0, "description": 1})
    with pytest.raises(bank.StatementError):  # the dates and amounts in that file aren't readable
        bank.preview(db, ODD, {"date": 0, "description": 1, "amount": 2, "has_header": True})
    ok = "When,What,How much\n09/12/2026,Mystery shop,-10.00\n"
    found = bank.preview(db, ok, {"date": 0, "description": 1, "amount": 2, "has_header": True})
    assert found["new_count"] == 1 and found["lines"][0]["amount_cents"] == -1000


def test_correcting_a_category_teaches_the_rule(db):
    bank.save(db, COMMBANK)
    coffees = db.exec(select(BankTransaction).where(BankTransaction.description == "CAFE GRIND RICHMOND")).all()
    assert bank.recategorise(db, coffees[0], "Fun") == 1
    assert {row.category for row in coffees} == {"Fun"} and coffees[0].category_by == "you"
    assert db.exec(select(SpendRule)).one().merchant == coffees[0].merchant
    later = '10/12/2026,"-5.00","CAFE GRIND RICHMOND","+1.00"\n'
    assert bank.preview(db, later)["lines"][0]["category"] == "Fun"
    # A hand-set line isn't moved by a later rule change for the same merchant.
    bank.recategorise(db, coffees[1], "Eating out", teach=False)
    bank.recategorise(db, coffees[0], "Health")
    db.refresh(coffees[1])
    assert coffees[1].category == "Eating out"


def test_spending_by_category_for_the_month(db):
    bank.save(db, COMMBANK)
    screen = bank.screen(db, date(2026, 12, 10))
    assert screen["label"] == "December 2026" and screen["months"] == ["2026-12"]
    names = [c["name"] for c in screen["categories"]]
    assert "Transfers" not in names and "Income" not in names
    assert screen["out_cents"] == 5420 + 450 + 450 + 8900 + 1299
    assert screen["in_cents"] == 250000 and screen["transfers_cents"] == -12000
    assert screen["categories"][0]["name"] == "Bills" and sum(c["cents"] for c in screen["categories"]) == screen["out_cents"]
    assert bank.screen(db, date(2026, 12, 10), "2026-11")["transactions"] == []


def test_api(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    assert client.post("/api/v2/vault/bank/preview", json={"csv": ""}).status_code == 422
    assert client.post("/api/v2/vault/bank/preview", json={"csv": COMMBANK}).json()["new_count"] == 7
    saved = client.post("/api/v2/vault/bank/import", json={"csv": COMMBANK, "file_name": "dec.csv"}).json()
    assert saved["added"] == 7 and saved["spending"]["month"] == "2026-12"
    line = saved["spending"]["transactions"][-1]
    changed = client.put(f"/api/v2/vault/bank/transactions/{line['id']}/category", json={"category": "Shopping"}).json()
    assert changed["category"] == "Shopping"
    assert client.get("/api/v2/vault/spending?month=2026-12").json()["last_import"]["file_name"] == "dec.csv"
    assert client.get("/api/v2/vault/spending?month=december").status_code == 422
    assert client.put("/api/v2/vault/bank/transactions/999/category", json={"category": "Fun"}).status_code == 404
