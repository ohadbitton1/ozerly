"""Grounded action draft orchestration for Phase 4.

Generated drafts are returned inline and are not persisted by default. Calendar
actions are deterministic and never call the LLM.
"""

from __future__ import annotations

import inspect
import logging
import uuid
from datetime import date, datetime, time, timezone
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.db import ActionDraft, Document, Obligation
from app.services import citation_validator, evidence_filter, grounded_generator, retrieval_service
from app.services.grounded_generator import TechnicalUnavailable
from app.services.query_understanding import QueryAnalysis

logger = logging.getLogger(__name__)

SUPPORTED_ACTION_TYPES = {"email", "letter", "cancellation", "summary", "calendar"}
LLM_ACTION_TYPES = {"email", "letter", "cancellation", "summary"}
REFUSAL_COPY = (
    "I could not ground this in your document evidence. "
    "Open the source to review it yourself before continuing."
)
UNAVAILABLE_COPY = (
    "Drafts aren't available right now. Your vault is still here - try again in a moment."
)


class CitationOut(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page_number: Optional[int] = None


class CalendarEvent(BaseModel):
    title: str
    begin_time_ms: int
    description: str


class ActionGenerationResponse(BaseModel):
    action_type: str
    response_state: str
    draft_text: Optional[str] = None
    calendar_event: Optional[CalendarEvent] = None
    citations: list[CitationOut] = Field(default_factory=list)
    source_document_id: Optional[str] = None
    source_document_name: Optional[str] = None
    refusal_reason: Optional[str] = None


class DraftValidationError(ValueError):
    """A save_draft request that the server refuses on validation grounds.

    Mapped to HTTP 422 by the router. `detail` is calm, user-safe copy.
    """

    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(detail)


class SavedDraft(BaseModel):
    draft_id: str
    action_type: str
    document_id: str
    obligation_id: str
    created_at: str


async def generate(
    *,
    user_id: str,
    db: AsyncSession,
    document_id: str,
    obligation_id: Optional[str],
    action_type: str,
) -> ActionGenerationResponse:
    if action_type not in SUPPORTED_ACTION_TYPES:
        raise ValueError(f"unsupported action_type: {action_type}")

    doc = (
        await db.execute(
            select(Document).where(
                Document.user_id == user_id,
                Document.id == document_id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        return ActionGenerationResponse(
            action_type=action_type,
            response_state="no_result",
            refusal_reason="Document not found in your vault.",
        )

    obligation = await _load_obligation(
        db=db,
        user_id=user_id,
        document_id=document_id,
        obligation_id=obligation_id,
    )

    if action_type == "calendar":
        return _build_calendar_response(doc, obligation)

    retriever = await retrieval_service.build_hybrid_retriever(
        user_id=user_id,
        db=db,
        scoped_document_id=document_id,
    )
    query = _synthesize_action_query(action_type, obligation, doc)
    retrieved = await _retrieve(retriever, query)

    analysis = QueryAnalysis(
        intent="policy_or_contract_clause" if action_type != "summary" else "fact_lookup",
        high_stakes="legal" if action_type in {"letter", "cancellation"} else "none",
        wants_all_matching=True,
        owner_ambiguous=False,
    )
    evidence_nodes = await _maybe_await(
        evidence_filter.filter_nodes(
            query=query,
            raw_nodes=retrieved,
            analysis=analysis,
            scoped=True,
        )
    )

    if not evidence_nodes:
        return ActionGenerationResponse(
            action_type=action_type,
            response_state="no_result",
            refusal_reason=REFUSAL_COPY,
            source_document_id=document_id,
            source_document_name=doc.display_name,
        )

    try:
        draft = await grounded_generator.generate_action(
            action_type=action_type,
            obligation_summary=_format_obligation_summary(obligation, doc),
            evidence_nodes=evidence_nodes,
        )
    except TechnicalUnavailable:
        return ActionGenerationResponse(
            action_type=action_type,
            response_state="technical_unavailable",
            refusal_reason=UNAVAILABLE_COPY,
            source_document_id=document_id,
            source_document_name=doc.display_name,
        )

    if draft.refusal_reason or not draft.draft_text:
        return ActionGenerationResponse(
            action_type=action_type,
            response_state="no_result",
            refusal_reason=draft.refusal_reason or REFUSAL_COPY,
            source_document_id=document_id,
            source_document_name=doc.display_name,
        )

    validated = await _maybe_await(
        citation_validator.validate(
            supporting_chunk_ids=draft.supporting_chunk_ids,
            evidence_nodes=evidence_nodes,
            answer_text=draft.draft_text,
        )
    )
    validated_citations = list(getattr(validated, "validated_citations", validated) or [])
    if not validated_citations:
        return ActionGenerationResponse(
            action_type=action_type,
            response_state="no_result",
            refusal_reason=REFUSAL_COPY,
            source_document_id=document_id,
            source_document_name=doc.display_name,
        )

    return ActionGenerationResponse(
        action_type=action_type,
        response_state="success",
        draft_text=draft.draft_text,
        citations=[_citation_out(citation) for citation in validated_citations],
        source_document_id=document_id,
        source_document_name=doc.display_name,
    )


async def save_draft(
    *,
    user_id: str,
    db: AsyncSession,
    document_id: str,
    obligation_id: Optional[str],
    action_type: str,
    generated_text: str,
) -> Optional[SavedDraft]:
    """Persist one user-reviewed action draft (explicit "Save draft" opt-in).

    The server is the sole authority for linkage, supporting evidence, and
    provenance. The client supplies only its own edited content plus references
    that are validated here:

    - `document_id` must be an existing, non-deleted document owned by `user_id`
      (else returns None -> 404).
    - `obligation_id` is required and must resolve to the user's obligation FOR
      that same document; a mismatch is rejected, never silently saved.
    - `supporting_chunk_ids` is server-derived as the validated obligation anchor,
      not accepted from the client.
    - `model_version`/`prompt_version` are server-stamped from the known generation
      constants; `prompt_version` carries a `+user_saved` marker so the record does
      not imply the model produced the final, user-reviewed text.
    """
    if action_type not in SUPPORTED_ACTION_TYPES:
        raise DraftValidationError(f"Unsupported action type: {action_type}.")

    text = (generated_text or "").strip()
    if not text:
        raise DraftValidationError("There's nothing to save yet.")

    if not (obligation_id or "").strip():
        raise DraftValidationError("A reminder is required to save this draft.")

    doc = (
        await db.execute(
            select(Document).where(
                Document.user_id == user_id,
                Document.id == document_id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        return None

    obligation = await _load_obligation(
        db=db,
        user_id=user_id,
        document_id=document_id,
        obligation_id=obligation_id,
    )
    if obligation is None:
        raise DraftValidationError("This reminder does not belong to that document.")

    supporting_chunk_ids = [f"obligation:{obligation.id}"]

    if action_type == "calendar":
        model_version, prompt_version = "deterministic", "calendar_v1"
    else:
        model_version, prompt_version = grounded_generator.MODEL_VERSION, "action_draft_v1"
    prompt_version = f"{prompt_version}+user_saved"

    row = ActionDraft(
        user_id=user_id,
        document_id=document_id,
        obligation_id=obligation.id,
        action_type=action_type,
        generated_text=text,
        supporting_chunk_ids=supporting_chunk_ids,
        model_version=model_version,
        prompt_version=prompt_version,
    )
    db.add(row)
    await db.flush()
    await db.commit()

    return SavedDraft(
        draft_id=str(row.id),
        action_type=action_type,
        document_id=document_id,
        obligation_id=str(obligation.id),
        created_at=(row.created_at.isoformat() if row.created_at else datetime.now(timezone.utc).isoformat()),
    )


async def _load_obligation(
    *,
    db: AsyncSession,
    user_id: str,
    document_id: str,
    obligation_id: Optional[str],
) -> Optional[Obligation]:
    if not obligation_id:
        return None
    try:
        parsed_id = uuid.UUID(str(obligation_id))
    except ValueError:
        return None
    return (
        await db.execute(
            select(Obligation).where(
                Obligation.user_id == user_id,
                Obligation.document_id == document_id,
                Obligation.id == parsed_id,
            )
        )
    ).scalar_one_or_none()


def _synthesize_action_query(
    action_type: str,
    obligation: Optional[Obligation],
    doc: Document,
) -> str:
    base = _format_obligation_summary(obligation, doc)
    by_type = {
        "email": "recipient name, address, contract terms, key dates",
        "letter": "recipient name, address, contract terms, key dates",
        "cancellation": "termination terms, notice period, addresses, parties",
        "summary": "key entities, dates, amounts, parties",
    }
    return f"{base}. Find {by_type[action_type]}."


def _format_obligation_summary(obligation: Optional[Obligation], doc: Document) -> str:
    if obligation is None:
        return f"Action from {doc.display_name}"
    return f"{obligation.action_prompt} (from {doc.display_name}) - {obligation.rule_explanation}"


def _build_calendar_response(
    doc: Document,
    obligation: Optional[Obligation],
) -> ActionGenerationResponse:
    title = obligation.action_prompt if obligation else f"Reminder from {doc.display_name}"
    begin_date = (
        obligation.calculated_deadline
        or obligation.base_date
        if obligation
        else date.today()
    )
    if isinstance(begin_date, datetime):
        begin_day = begin_date.date()
    else:
        begin_day = begin_date or date.today()
    begin_at = datetime.combine(begin_day, time(9, 0), tzinfo=timezone.utc)
    description_detail = obligation.rule_explanation if obligation else "See document for details."
    page_number = obligation.source_page_number if obligation and obligation.source_page_number else 1
    return ActionGenerationResponse(
        action_type="calendar",
        response_state="success",
        calendar_event=CalendarEvent(
            title=title,
            begin_time_ms=int(begin_at.timestamp() * 1000),
            description=(
                f"From {doc.display_name}: {description_detail} "
                f"Source: ozerly://documents/{doc.id}"
            ),
        ),
        citations=[
            CitationOut(
                chunk_id=f"obligation:{obligation.id}" if obligation else f"document:{doc.id}",
                document_id=str(doc.id),
                document_name=doc.display_name,
                page_number=page_number,
            )
        ],
        source_document_id=str(doc.id),
        source_document_name=doc.display_name,
    )


async def _retrieve(retriever, query: str) -> list:
    if hasattr(retriever, "aretrieve"):
        return await retriever.aretrieve(query)
    return await _maybe_await(retriever.retrieve(query))


async def _maybe_await(value):
    if inspect.isawaitable(value):
        return await value
    return value


def _citation_out(citation) -> CitationOut:
    if isinstance(citation, dict):
        return CitationOut(**citation)
    return CitationOut(
        chunk_id=str(getattr(citation, "chunk_id", "")),
        document_id=str(getattr(citation, "document_id", "")),
        document_name=str(getattr(citation, "document_name", "")),
        page_number=getattr(citation, "page_number", None),
    )
