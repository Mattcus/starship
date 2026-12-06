"""The Vault for the iPhone app. Every write returns the whole screen and is safe to repeat from the offline queue. No AI."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import crew_life, vault
from ...models import IncomeStream, Invoice, ReceivedIncome
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])

MAX_CENTS = 100_000_000_00  # a hundred million dollars: anything bigger is a typo


class NewStream(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str = "other"
    track: str = "creative"
    expected_monthly_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    rate_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    note: str = Field(default="", max_length=300)
    client_id: str = Field(default="", max_length=120)


class StreamChange(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    kind: str | None = None
    track: str | None = None
    expected_monthly_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    rate_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    note: str | None = Field(default=None, max_length=300)
    status: str | None = None


class StreamOrder(BaseModel):
    ids: list[int] = Field(max_length=200)


class NewPayment(BaseModel):
    stream_id: int
    amount_cents: int = Field(gt=0, le=MAX_CENTS)
    received_on: date | None = None
    project_id: int | None = None
    kind: str = "payment"
    note: str = Field(default="", max_length=300)
    client_id: str = Field(default="", max_length=120)


class PaymentChange(BaseModel):
    stream_id: int | None = None
    amount_cents: int | None = Field(default=None, gt=0, le=MAX_CENTS)
    received_on: date | None = None
    project_id: int | None = None
    kind: str | None = None
    note: str | None = Field(default=None, max_length=300)


class NewInvoice(BaseModel):
    stream_id: int
    title: str = Field(min_length=1, max_length=200)
    amount_cents: int = Field(gt=0, le=MAX_CENTS)
    due_on: date | None = None
    issued_on: date | None = None
    project_id: int | None = None
    status: str = "sent"
    note: str = Field(default="", max_length=500)
    client_id: str = Field(default="", max_length=120)


class InvoiceChange(BaseModel):
    stream_id: int | None = None
    title: str | None = Field(default=None, max_length=200)
    amount_cents: int | None = Field(default=None, gt=0, le=MAX_CENTS)
    due_on: date | None = None
    issued_on: date | None = None
    status: str | None = None
    note: str | None = Field(default=None, max_length=500)


class Paid(BaseModel):
    received_on: date | None = None


class Tax(BaseModel):
    percent: float | None = Field(default=None, ge=0, le=60)


def _get(session: Session, model, row_id: int, what: str):
    row = session.get(model, row_id)
    if row is None:
        raise HTTPException(404, f"{what} not found")
    return row


def _run(session: Session, action) -> dict:
    try:
        action()
    except LookupError as error:
        raise HTTPException(404, str(error).strip("'\""))
    except ValueError as error:
        raise HTTPException(422, str(error))
    return vault.screen(session)


@router.get("/api/v2/vault")
def get_vault(session: Session = Depends(session_dep)) -> dict:
    return vault.screen(session)


@router.post("/api/v2/vault/streams", status_code=201)
def add_stream(body: NewStream, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: vault.add_stream(session, body.name, body.kind, body.track, body.expected_monthly_cents,
                                                  body.rate_cents, body.note, body.client_id))


@router.put("/api/v2/vault/streams/order")
def order_streams(body: StreamOrder, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: vault.reorder(session, body.ids))


@router.patch("/api/v2/vault/streams/{stream_id}")
def change_stream(stream_id: int, body: StreamChange, session: Session = Depends(session_dep)) -> dict:
    stream = _get(session, IncomeStream, stream_id, "Income stream")
    return _run(session, lambda: vault.edit_stream(session, stream, body.model_dump(exclude_unset=True)))


@router.post("/api/v2/vault/payments", status_code=201)
def add_payment(body: NewPayment, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: vault.log_payment(session, body.stream_id, body.amount_cents, body.received_on or crew_life.local_today(session),
                                                   body.project_id, body.kind, body.note, body.client_id))


@router.patch("/api/v2/vault/payments/{payment_id}")
def change_payment(payment_id: int, body: PaymentChange, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, ReceivedIncome, payment_id, "Payment")
    return _run(session, lambda: vault.edit_payment(session, row, body.model_dump(exclude_unset=True)))


@router.delete("/api/v2/vault/payments/{payment_id}")
def remove_payment(payment_id: int, session: Session = Depends(session_dep)) -> dict:
    row = session.get(ReceivedIncome, payment_id)
    if row is None:  # already gone: a resend from the offline queue
        return vault.screen(session)
    return _run(session, lambda: vault.remove_payment(session, row))


@router.post("/api/v2/vault/invoices", status_code=201)
def add_invoice(body: NewInvoice, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: vault.add_invoice(session, body.stream_id, body.title, body.amount_cents, body.due_on, body.issued_on,
                                                   body.project_id, body.status, body.note, body.client_id))


@router.patch("/api/v2/vault/invoices/{invoice_id}")
def change_invoice(invoice_id: int, body: InvoiceChange, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, Invoice, invoice_id, "Invoice")
    return _run(session, lambda: vault.edit_invoice(session, row, body.model_dump(exclude_unset=True)))


@router.post("/api/v2/vault/invoices/{invoice_id}/paid")
def invoice_paid(invoice_id: int, body: Paid, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, Invoice, invoice_id, "Invoice")
    return _run(session, lambda: vault.mark_paid(session, row, body.received_on or crew_life.local_today(session)))


@router.post("/api/v2/vault/invoices/{invoice_id}/unpaid")
def invoice_unpaid(invoice_id: int, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, Invoice, invoice_id, "Invoice")
    return _run(session, lambda: vault.mark_unpaid(session, row))


@router.post("/api/v2/vault/invoices/{invoice_id}/chased")
def invoice_chased(invoice_id: int, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, Invoice, invoice_id, "Invoice")
    return _run(session, lambda: vault.chased(session, row))


@router.put("/api/v2/vault/tax")
def set_tax(body: Tax, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: vault.set_tax_percent(session, body.percent))
