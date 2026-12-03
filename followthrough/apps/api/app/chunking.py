"""Turn-aligned transcript chunking with exact codepoint offset remapping and merge."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.retrieval import fold_vi
from app.schemas import Candidate, DecisionItem, Extraction, GroundedQuote


@dataclass(frozen=True)
class TranscriptChunk:
    text: str
    char_offset: int
    index: int
    total: int


def _split_long_segment(segment: str, base_offset: int, max_chars: int) -> list[tuple[int, int]]:
    """Split a single overly long line without newlines into sentence/space-bounded spans."""
    spans: list[tuple[int, int]] = []
    pos = 0
    length = len(segment)
    while pos < length:
        end = min(length, pos + max_chars)
        if end < length:
            window = segment[pos:end]
            split_rel = max(
                window.rfind(". "),
                window.rfind("! "),
                window.rfind("? "),
                window.rfind("; "),
            )
            if split_rel >= max_chars // 3:
                end = pos + split_rel + 2
            else:
                space_rel = window.rfind(" ")
                if space_rel >= max_chars // 2:
                    end = pos + space_rel + 1
        spans.append((base_offset + pos, base_offset + end))
        pos = end
    return spans


def split_transcript_chunks(
    text: str,
    *,
    max_chars: int = 8000,
    overlap_lines: int = 2,
    max_chunks: int = 10,
) -> list[TranscriptChunk]:
    """Split long transcripts along line boundaries with exact character offsets."""
    if len(text) <= max_chars or max_chunks <= 1:
        return [TranscriptChunk(text=text, char_offset=0, index=0, total=1)]

    raw_lines = text.splitlines(keepends=True)
    segments: list[tuple[int, int]] = []
    cursor = 0
    for line in raw_lines:
        line_len = len(line)
        if line_len > max_chars:
            segments.extend(_split_long_segment(line, cursor, max_chars))
        else:
            segments.append((cursor, cursor + line_len))
        cursor += line_len

    if not segments:
        return [TranscriptChunk(text=text, char_offset=0, index=0, total=1)]

    chunk_ranges: list[tuple[int, int]] = []
    idx = 0
    n_seg = len(segments)
    while idx < n_seg and len(chunk_ranges) < max_chunks:
        chunk_start = segments[idx][0]
        chunk_end = segments[idx][1]
        seg_end_idx = idx
        while seg_end_idx + 1 < n_seg:
            cand_end = segments[seg_end_idx + 1][1]
            if cand_end - chunk_start > max_chars:
                break
            seg_end_idx += 1
            chunk_end = cand_end
        if seg_end_idx + 1 < n_seg and len(chunk_ranges) + 1 >= max_chunks:
            # Last allowed chunk extends cleanly only up to max_chars; tail ignored beyond budget.
            chunk_ranges.append((chunk_start, chunk_end))
            break
        chunk_ranges.append((chunk_start, chunk_end))
        if seg_end_idx + 1 >= n_seg:
            break
        # Compute overlap backwards cleanly within 600 chars so we always advance forward.
        next_idx = seg_end_idx + 1
        if overlap_lines > 0:
            back_idx = seg_end_idx
            taken = 0
            overlap_chars = 0
            while back_idx > idx and taken < overlap_lines:
                seg_len = segments[back_idx][1] - segments[back_idx][0]
                if overlap_chars + seg_len > 600:
                    break
                overlap_chars += seg_len
                next_idx = back_idx
                back_idx -= 1
                taken += 1
        idx = max(idx + 1, next_idx)

    if chunk_ranges and text[chunk_ranges[-1][1] :].strip():
        raise ValueError("TRANSCRIPT_CHUNK_LIMIT")
    total = len(chunk_ranges)
    return [
        TranscriptChunk(text=text[start:end], char_offset=start, index=i, total=total)
        for i, (start, end) in enumerate(chunk_ranges)
    ]


def _remap_span(
    full_text: str, quote: str, chunk_offset: int, start: int, end: int
) -> tuple[int, int]:
    """Remap chunk-relative offsets into full_text coordinates with exact substring fallback."""
    global_start = chunk_offset + start
    global_end = chunk_offset + end
    if (
        0 <= global_start < global_end <= len(full_text)
        and full_text[global_start:global_end] == quote
    ):
        return global_start, global_end
    pos = full_text.find(quote, max(0, chunk_offset - 50))
    if pos == -1:
        pos = full_text.find(quote)
    if pos != -1:
        return pos, pos + len(quote)
    return max(0, global_start), max(1, global_end)


def _norm_key(text: str) -> str:
    return re.sub(r"\s+", " ", fold_vi(text)).strip()


def merge_chunk_extractions(
    chunk_results: list[tuple[TranscriptChunk, Extraction]],
    full_text: str,
) -> Extraction:
    """Remap spans to full_text coordinates and deduplicate overlapping chunk extractions."""
    merged_items: list[Candidate] = []
    item_keys: dict[tuple, int] = {}
    quote_seen: set[tuple] = set()

    merged_decisions: list[DecisionItem] = []
    decision_keys: set[str] = set()
    total_ignored = 0

    for chunk, extraction in chunk_results:
        total_ignored += extraction.ignored
        for item in extraction.items:
            remapped_ev: list[GroundedQuote] = []
            for ev in item.evidence:
                g_start, g_end = _remap_span(
                    full_text, ev.quote, chunk.char_offset, ev.start, ev.end
                )
                remapped_ev.append(
                    GroundedQuote(
                        source_event_id=ev.source_event_id,
                        quote=ev.quote,
                        start=g_start,
                        end=g_end,
                    )
                )
            remapped_item = item.model_copy(update={"evidence": remapped_ev})
            primary_quote = _norm_key(remapped_ev[0].quote) if remapped_ev else ""
            # Same title is not the same commitment across owners or recurring due dates.
            owner = remapped_item.owner_ref or remapped_item.patch.owner_id or ""
            due = str(remapped_item.patch.due_date or remapped_item.deadline_raw or "")
            identity = (
                remapped_item.operation,
                remapped_item.target_task_id,
                _norm_key(owner),
                _norm_key(due),
            )
            dedup_key = (*identity, _norm_key(remapped_item.title))
            quote_key = (*identity, primary_quote)
            if quote_key in quote_seen:
                continue
            if dedup_key in item_keys:
                existing_idx = item_keys[dedup_key]
                existing = merged_items[existing_idx]
                # Prefer the candidate carrying richer metadata (owner_ref or deadline_raw).
                existing_score = int(bool(existing.owner_ref)) + int(bool(existing.deadline_raw))
                new_score = int(bool(remapped_item.owner_ref)) + int(
                    bool(remapped_item.deadline_raw)
                )
                if new_score > existing_score:
                    merged_items[existing_idx] = remapped_item
                quote_seen.add(quote_key)
                continue
            if len(merged_items) < 20:
                item_keys[dedup_key] = len(merged_items)
                quote_seen.add(quote_key)
                merged_items.append(remapped_item)

        for dec in extraction.decisions:
            d_start, d_end = _remap_span(
                full_text, dec.quote, chunk.char_offset, dec.start, dec.end
            )
            d_key = _norm_key(dec.statement)
            q_key = _norm_key(dec.quote)
            if d_key in decision_keys or q_key in decision_keys:
                continue
            if len(merged_decisions) < 10:
                decision_keys.add(d_key)
                decision_keys.add(q_key)
                merged_decisions.append(
                    DecisionItem(
                        statement=dec.statement,
                        quote=dec.quote,
                        start=d_start,
                        end=d_end,
                    )
                )

    return Extraction(items=merged_items, decisions=merged_decisions, ignored=total_ignored)
