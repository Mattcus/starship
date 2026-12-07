"""Bank statements in the Vault for the iPhone app (catch-up slice D). Plain rules, no AI, no bank logins.

The phone reads the CSV from Files and sends its text. `preview` writes nothing; `import` saves only new lines.
Correcting a category is safe to repeat from the offline queue.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import bank, crew_life
from ...models import BankTransaction
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class Statement(BaseModel):
    csv: str = Field(max_length=bank.MAX_BYTES)
    mapping: dict | None = None
    file_name: str = Field(default="", max_length=200)
    account: str = Field(default="", max_length=80)


class CategoryChange(BaseModel):
    category: str = Field(min_length=1, max_length=40)
    teach: bool = True


@router.post("/api/v2/vault/bank/preview")
def preview(body: Statement, session: Session = Depends(session_dep)) -> dict:
    try:
        return bank.preview(session, body.csv, body.mapping)
    except bank.StatementError as error:
        raise HTTPException(422, str(error))


@router.post("/api/v2/vault/bank/import")
def save(body: Statement, session: Session = Depends(session_dep)) -> dict:
    try:
        result = bank.save(session, body.csv, body.mapping, body.file_name, body.account)
    except bank.StatementError as error:
        raise HTTPException(422, str(error))
    return {**result, "spending": bank.screen(session, crew_life.local_today(session),
                                              result["last_on"].strftime("%Y-%m") if result["last_on"] else None)}


@router.get("/api/v2/vault/spending")
def spending(month: str | None = None, session: Session = Depends(session_dep)) -> dict:
    try:
        return bank.screen(session, crew_life.local_today(session), month)
    except ValueError as error:
        raise HTTPException(422, str(error))


@router.put("/api/v2/vault/bank/transactions/{transaction_id}/category")
def recategorise(transaction_id: int, body: CategoryChange, session: Session = Depends(session_dep)) -> dict:
    row = session.get(BankTransaction, transaction_id)
    if row is None:
        raise HTTPException(404, "That line isn't there any more.")
    changed = bank.recategorise(session, row, body.category, body.teach)
    return {"id": row.id, "category": row.category, "also_changed": changed}
