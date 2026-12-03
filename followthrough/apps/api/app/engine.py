"""Evidence-grounded proposals and shared canonical resolution with hard tenant checks."""

import re
import unicodedata
from difflib import SequenceMatcher

from fastapi import HTTPException
from sqlalchemy import select

from app.db import Decision, Evidence, Person, Proposal, SourceEvent, Task, Workspace
from app.extraction import resolve_date, suggest_date_options
from app.retrieval import content_tokens, fold_vi, rank_tasks_for_source
from app.workflow import add_dependency, create_task, mutate, scoped, validate_patch


def _fold_vi(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c)
    ).replace("đ", "d")


_HONORIFIC_RE = re.compile(
    r"^(?:anh|chị|chi|bạn|ban|em|ông|ong|bà|ba|mr\.?|ms\.?|mrs\.?|dr\.?|@)\s+",
    re.IGNORECASE,
)


def _resolve_person_ref(raw_ref: str | None, people: dict[str, Person]) -> str | None:
    """Resolve UUID or Vietnamese honorific/alias reference to one unambiguous Person.id."""
    if not raw_ref or not raw_ref.strip():
        return None
    if raw_ref in people:
        return raw_ref
    cleaned = _HONORIFIC_RE.sub("", raw_ref.strip().lstrip("@")).strip()
    cand_low = cleaned.casefold()
    cand_fold = _fold_vi(cleaned)
    if not cand_low:
        return None
    exact_matches = []
    folded_matches = []
    for person in people.values():
        names = [person.display_name, *(person.aliases or [])]
        norm_names = [n.strip().lstrip("@") for n in names if isinstance(n, str) and n.strip()]
        if any(n.casefold() == cand_low for n in norm_names):
            exact_matches.append(person.id)
        elif any(_fold_vi(n) == cand_fold for n in norm_names):
            folded_matches.append(person.id)
    if len(exact_matches) == 1:
        return exact_matches[0]
    if len(exact_matches) > 1:
        return None
    if len(folded_matches) == 1:
        return folded_matches[0]
    return None


def _resolve_person_candidates(raw_ref: str | None, people: dict[str, Person]) -> list[Person]:
    """Return matching candidate Person rows when an honorific/alias matches multiple people."""
    if not raw_ref or not raw_ref.strip() or raw_ref in people:
        return []
    cleaned = _HONORIFIC_RE.sub("", raw_ref.strip().lstrip("@")).strip()
    if not cleaned:
        return []
    cand_fold = _fold_vi(cleaned)
    matches = []
    for person in people.values():
        names = [person.display_name, *(person.aliases or [])]
        norm_names = [n.strip().lstrip("@") for n in names if isinstance(n, str) and n.strip()]
        if any(_fold_vi(n) == cand_fold for n in norm_names):
            matches.append(person)
    return matches if len(matches) > 1 else []


def _tokens(text: str) -> list[str]:
    return [tok for tok in re.findall(r"[\w]+", text.casefold()) if len(tok) >= 2]


def _candidate_score(source: SourceEvent, task: Task, recency_idx: int) -> float:
    src_lower = source.text.casefold()
    src_folded = _fold_vi(source.text)
    title_tokens = _tokens(task.title)
    if not title_tokens:
        return 0.0
    exact_hits = sum(1 for tok in title_tokens if tok in src_lower)
    folded_tokens = [_fold_vi(tok) for tok in title_tokens]
    folded_hits = sum(1 for tok in folded_tokens if tok and tok in src_folded)
    exact_recall = exact_hits / len(title_tokens)
    folded_recall = folded_hits / len(title_tokens)
    seq_ratio = SequenceMatcher(None, src_lower[:300], task.title.casefold()).ratio()
    owner_bonus = 0.06 if (source.actor_id and task.owner_id == source.actor_id) else 0.0
    recency_bonus = max(0.0, 0.04 * (1.0 - min(recency_idx, 50) / 50.0))
    return (
        0.55 * exact_recall + 0.25 * folded_recall + 0.10 * seq_ratio + owner_bonus + recency_bonus
    )


def _repair_quote_span(source_text: str, quote: str, hinted_start: int, hinted_end: int):
    """Guarantee exact substring provenance while rescuing off-by-N LLM character offsets."""
    if not quote:
        return None
    if (
        0 <= hinted_start < hinted_end <= len(source_text)
        and source_text[hinted_start:hinted_end] == quote
    ):
        return quote, hinted_start, hinted_end
    for candidate_quote in (quote, quote.strip()):
        if not candidate_quote:
            continue
        positions = []
        pos = source_text.find(candidate_quote)
        while pos != -1:
            positions.append(pos)
            pos = source_text.find(candidate_quote, pos + 1)
        if positions:
            best_start = min(positions, key=lambda p: abs(p - max(0, hinted_start)))
            return candidate_quote, best_start, best_start + len(candidate_quote)
    return None


_UNDECIDED_DECISION_MARKERS = (
    "chua chot",
    "chua quyet",
    "chua thong nhat",
    "chua xac nhan",
    "chua dong y",
    "tam chua",
    "chua chon",
    "cho xem",
    "not decided",
    "no decision",
    "undecided",
)

_NEGATED_DECISION_MARKERS = (
    "khong chon",
    "khong dung",
    "khong lam",
    "khong duyet",
    "khong dong y",
    "bac bo",
    "tu choi",
    "huy bo",
    "won't",
    "do not",
    "don't",
    "not use",
    "not choose",
)


def _has_negation_marker(text: str) -> bool:
    folded = " " + re.sub(r"\s+", " ", fold_vi(text)).strip() + " "
    return any(
        f" {marker} " in folded
        for marker in ("khong", "chua", "bac bo", "tu choi", "huy", "not", "won't", "don't", "no")
    )


def _ground_decision(source_text: str, decision_item) -> tuple[str, str, int, int] | None:
    """Validate structured DecisionItem against verbatim quote + negation/overlap guards."""
    if isinstance(decision_item, str):
        statement = decision_item.strip()
        quote = statement
        hinted_start, hinted_end = 0, len(statement)
    else:
        statement = (decision_item.statement or "").strip()
        quote = (decision_item.quote or "").strip()
        hinted_start, hinted_end = decision_item.start, decision_item.end
    if not statement or not quote:
        return None
    direct = _repair_quote_span(source_text, quote, hinted_start, hinted_end)
    if direct is None:
        return None
    d_quote, d_start, d_end = direct
    folded_quote = " " + re.sub(r"\s+", " ", fold_vi(d_quote)).strip() + " "
    # Undecided statements must never become confirmed decisions.
    if any(marker in folded_quote for marker in _UNDECIDED_DECISION_MARKERS):
        return None
    # Negated source quotes must preserve negation in the summarized statement.
    if any(marker in folded_quote for marker in _NEGATED_DECISION_MARKERS) and not _has_negation_marker(
        statement
    ):
        return None
    stmt_tokens = set(content_tokens(statement))
    quote_tokens = set(content_tokens(d_quote))
    if stmt_tokens and quote_tokens and not (stmt_tokens & quote_tokens):
        return None
    return statement, d_quote, d_start, d_end


def candidates(db, source):
    return rank_tasks_for_source(db, source, limit=20)


def accept_proposal(db, proposal, reviewer, correction=None):
    if proposal.status != "pending":
        raise HTTPException(409, "PROPOSAL_ALREADY_REVIEWED")
    patch = dict(proposal.patch)
    dependency_id = patch.pop("dependency_task_id", None)
    if correction:
        patch.update(validate_patch(db, proposal.workspace_id, correction))
    source_at = None
    # Removed evidence cannot authorize a later review mutation.
    for evidence_id in proposal.evidence_ids:
        checked_evidence = scoped(db, Evidence, evidence_id, proposal.workspace_id)
        checked_source = scoped(
            db, SourceEvent, checked_evidence.source_event_id, proposal.workspace_id, lock=True
        )
        db.refresh(checked_evidence)
        if checked_evidence.unavailable or checked_source.data.get("removed"):
            raise HTTPException(409, "SOURCE_REMOVED")
    if proposal.evidence_ids:
        evidence = scoped(db, Evidence, proposal.evidence_ids[0], proposal.workspace_id)
        source = scoped(db, SourceEvent, evidence.source_event_id, proposal.workspace_id)
        source_at = source.occurred_at
    actor = "review:" + reviewer
    manual_correction = not reviewer.startswith("automatic:")
    if manual_correction and proposal.target_id:
        target = scoped(db, Task, proposal.target_id, proposal.workspace_id, lock=True)
        if target.version != proposal.expected_version:
            raise HTTPException(409, "VERSION_CONFLICT")
    if proposal.operation == "CREATE":
        patch.setdefault("title", proposal.title)
        task = create_task(
            db,
            proposal.workspace_id,
            proposal.project_id,
            patch,
            actor,
            proposal.evidence_ids,
            source_at,
        )
        proposal.target_id = task.id
    elif proposal.operation in {
        "PATCH",
        "LINK_EVIDENCE",
        "COMPLETE",
        "REOPEN",
        "CANCEL",
        "PROPOSE_DEPENDENCY",
    }:
        if not proposal.target_id:
            raise HTTPException(409, "TARGET_REQUIRED")
        task = scoped(db, Task, proposal.target_id, proposal.workspace_id, lock=True)
        if task.project_id != proposal.project_id:
            raise HTTPException(409, "PROJECT_CONFLICT")
        if proposal.operation == "COMPLETE":
            patch["status"] = "done"
        elif proposal.operation == "CANCEL":
            patch["status"] = "cancelled"
        elif proposal.operation == "REOPEN":
            patch["status"] = "open"
        if proposal.operation == "PROPOSE_DEPENDENCY":
            if not dependency_id:
                raise HTTPException(422, "DEPENDENCY_TARGET_REQUIRED")
            add_dependency(
                db,
                proposal.workspace_id,
                task.id,
                dependency_id,
                proposal.evidence_ids[0] if proposal.evidence_ids else None,
            )
            patch = {"status": "blocked"}
        task = mutate(
            db,
            proposal.workspace_id,
            task.id,
            proposal.expected_version,
            patch,
            actor,
            operation=proposal.operation,
            evidence_ids=proposal.evidence_ids,
            source_at=source_at,
            manual=manual_correction,
        )
    elif proposal.operation == "ASK_CLARIFICATION":
        if not manual_correction:
            raise HTTPException(409, "CLARIFICATION_REQUIRED")
        if proposal.target_id:
            task = scoped(db, Task, proposal.target_id, proposal.workspace_id, lock=True)
            if task.project_id != proposal.project_id:
                raise HTTPException(409, "PROJECT_CONFLICT")
            clean_patch = {k: v for k, v in patch.items() if k != "title" or v != task.title}
            task = mutate(
                db,
                proposal.workspace_id,
                task.id,
                proposal.expected_version,
                clean_patch,
                actor,
                operation="PATCH" if clean_patch else "LINK_EVIDENCE",
                evidence_ids=proposal.evidence_ids,
                source_at=source_at,
                manual=True,
            )
        else:
            patch.setdefault("title", proposal.title)
            task = create_task(
                db,
                proposal.workspace_id,
                proposal.project_id,
                patch,
                actor,
                proposal.evidence_ids,
                source_at,
            )
            proposal.target_id = task.id
    else:
        task = None
    proposal.status = "accepted"
    db.flush()
    return task


# Workspaces where every member is an equal guest: anyone may confirm a brand-new task.
OPEN_REVIEW_KINDS = {"public_trial", "showcase"}


def may_review(db, workspace, person, proposal):
    """Admins review everything; owners review changes to their task; in an open-review
    workspace (no-login team, Slack showcase) any member may confirm a new task;
    in a Slack showcase any member may also review non-destructive updates."""
    if person.role == "admin":
        return True
    if proposal.operation == "CREATE" and not proposal.target_id:
        return workspace.kind in OPEN_REVIEW_KINDS
    if workspace.kind == "showcase" and proposal.operation in {
        "PATCH",
        "LINK_EVIDENCE",
        "ASK_CLARIFICATION",
        "PROPOSE_DEPENDENCY",
    }:
        return True
    if not proposal.target_id:
        return False
    return scoped(db, Task, proposal.target_id, workspace.id).owner_id == person.id


def review_authority(db, source, actor):
    """Whose authority applies to automatic changes: the signed-in submitter when recorded,
    otherwise the verified speaker (messenger bridges). actor_id alone is only attribution."""
    submitter = source.data.get("submitted_by") if source.data else None
    if submitter:
        person = db.get(Person, submitter)
        if person and person.workspace_id == source.workspace_id:
            return person
        return None
    return actor


def process_extraction(db, source, extraction):
    if source.data.get("removed"):
        raise ValueError("SOURCE_REMOVED")
    workspace = db.get(Workspace, source.workspace_id)
    actor = db.get(Person, source.actor_id) if source.actor_id else None
    authority = review_authority(db, source, actor)
    result = {
        "proposal_ids": [],
        "task_ids": [],
        "ignored": extraction.ignored,
        "model_status": "DEMO_FIXTURE" if source.data.get("fixture_mode") else "LIVE_AI",
    }
    shortlist = {task.id: task for task in candidates(db, source)}
    people = {
        p.id: p
        for p in db.scalars(select(Person).where(Person.workspace_id == source.workspace_id))
    }
    for item in extraction.items:
        if item.operation == "NO_OP":
            result["ignored"] += 1
            continue
        # Every quote must match source ID, project, raw Unicode span exactly (with deterministic offset repair).
        repaired_spans = []
        valid_evidence = True
        for e in item.evidence:
            if e.source_event_id != source.id:
                valid_evidence = False
                break
            repaired = _repair_quote_span(source.text, e.quote, e.start, e.end)
            if repaired is None:
                valid_evidence = False
                break
            repaired_spans.append(repaired)
        if not valid_evidence or not repaired_spans:
            result["ignored"] += 1
            continue
        evidence_ids = []
        for exact_quote, start_pos, end_pos in repaired_spans:
            evidence = Evidence(
                workspace_id=source.workspace_id,
                source_event_id=source.id,
                quote=exact_quote,
                char_start=start_pos,
                char_end=end_pos,
            )
            db.add(evidence)
            db.flush()
            evidence_ids.append(evidence.id)
        uncertainties = list(item.uncertainties)
        clarification_options: dict = {}
        patch = item.patch.model_dump(mode="json", exclude_unset=True)
        target = shortlist.get(item.target_task_id) if item.target_task_id else None
        if item.target_task_id and target is None:
            uncertainties.append("Mã công việc không nằm trong danh sách dự án được phép.")
        operation = item.operation
        if operation == "LINK_EVIDENCE":
            patch = {}
        elif patch.get("status") == "done":
            operation = "COMPLETE" if target else "ASK_CLARIFICATION"
        elif patch.get("status") == "cancelled":
            operation = "CANCEL" if target else "ASK_CLARIFICATION"
        if operation == "CREATE" and item.owner_ref is None and not patch.get("owner_id"):
            uncertainties.append("Chưa xác minh người phụ trách; không tự gán cho người gửi.")
        if item.owner_ref is not None:
            resolved_owner = _resolve_person_ref(item.owner_ref, people)
            if resolved_owner is None:
                uncertainties.append("Người phụ trách chưa được xác minh trong không gian.")
                owner_cands = _resolve_person_candidates(item.owner_ref, people)
                if owner_cands:
                    clarification_options["owner_candidates"] = [
                        {"id": p.id, "display_name": p.display_name} for p in owner_cands[:5]
                    ]
            else:
                patch["owner_id"] = resolved_owner
        if patch.get("owner_id") and patch["owner_id"] not in people:
            resolved_patch_owner = _resolve_person_ref(patch["owner_id"], people)
            if resolved_patch_owner is None:
                patch.pop("owner_id")
                uncertainties.append("Người phụ trách chưa được xác minh trong không gian.")
            else:
                patch["owner_id"] = resolved_patch_owner
        # Model dates are never authority: only anchored raw source expression may set a date.
        patch.pop("due_date", None)
        if item.deadline_raw:
            if item.deadline_raw.casefold() not in source.text.casefold():
                uncertainties.append("Biểu thức thời hạn không có trong nguồn.")
            else:
                resolved, date_unknowns = resolve_date(
                    item.deadline_raw, source.occurred_at, source.timezone
                )
                uncertainties.extend(date_unknowns)
                if resolved:
                    patch["due_date"] = resolved
                else:
                    date_opts = suggest_date_options(
                        item.deadline_raw, source.occurred_at, source.timezone
                    )
                    if date_opts:
                        clarification_options["due_date_options"] = date_opts
        if operation == "CREATE":
            exact = [
                task
                for task in shortlist.values()
                if task.title.casefold().strip() == item.title.casefold().strip()
            ]
            if len(exact) == 1:
                # Exact title alone cannot decide recurring/new instance. Review instead of merging.
                operation = "ASK_CLARIFICATION"
                target = exact[0]
                uncertainties.append(
                    "Đã có công việc cùng tên; cần xác nhận cùng cam kết hay kỳ mới."
                )
            patch["title"] = item.title
        elif operation not in {"ASK_CLARIFICATION", "NO_OP"} and target is None:
            operation = "ASK_CLARIFICATION"
            uncertainties.append("Cần xác định công việc được nhắc đến.")
        if operation == "LINK_EVIDENCE":
            patch = {}
        if target and any(key in target.manual_locks for key in patch):
            uncertainties.append("Trường đã được sửa thủ công; cần người dùng xem xét xung đột.")
        if item.dependency_task_id:
            if item.dependency_task_id not in shortlist:
                uncertainties.append("Chưa có cam kết làm tiền đề được xác minh.")
            else:
                patch["dependency_task_id"] = item.dependency_task_id
        proposal = Proposal(
            workspace_id=source.workspace_id,
            project_id=source.project_id,
            operation=operation,
            target_id=target.id if target else None,
            expected_version=target.version if target else None,
            patch=patch,
            evidence_ids=evidence_ids,
            title=item.title,
            uncertainties=uncertainties,
            clarification_options=clarification_options,
            reason_codes=[
                "EXACT_SOURCE_GROUNDING",
                "DEMO_FIXTURE" if source.data.get("fixture_mode") else "MODEL_PROPOSAL",
            ],
        )
        db.add(proposal)
        db.flush()
        result["proposal_ids"].append(proposal.id)
        authorized = authority and (
            authority.role == "admin" or (target and target.owner_id == authority.id)
        )
        auto = (
            workspace.automation_policy != "observe"
            and not uncertainties
            and item.acceptance_state == "explicit"
            and authorized
            and operation in {"CREATE", "PATCH", "LINK_EVIDENCE"}
        )
        if auto:
            try:
                with db.begin_nested():
                    task = accept_proposal(db, proposal, "automatic:" + authority.id)
                if task:
                    result["task_ids"].append(task.id)
            except HTTPException:
                proposal.uncertainties = uncertainties + [
                    "Xung đột trạng thái; cần xác nhận trước khi thay đổi."
                ]
    for raw_decision in extraction.decisions:
        grounded = _ground_decision(source.text, raw_decision)
        if grounded is None:
            continue
        d_statement, d_quote, d_start, d_end = grounded
        d_evidence = Evidence(
            workspace_id=source.workspace_id,
            source_event_id=source.id,
            quote=d_quote,
            char_start=d_start,
            char_end=d_end,
        )
        db.add(d_evidence)
        db.flush()
        normalized_statement = d_statement.strip()[:1000]
        existing_decision = db.scalar(
            select(Decision).where(
                Decision.workspace_id == source.workspace_id,
                Decision.project_id == source.project_id,
                Decision.statement == normalized_statement,
            )
        )
        if not existing_decision:
            db.add(
                Decision(
                    workspace_id=source.workspace_id,
                    project_id=source.project_id,
                    statement=normalized_statement,
                    evidence_ids=[d_evidence.id],
                )
            )
            db.flush()
    return result
