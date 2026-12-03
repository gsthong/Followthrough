"""Bilingual Vi-En hybrid retrieval (BM25 lexical + concept clusters + char n-grams + optional vector RRF).

All queries remain strictly tenant-scoped (workspace_id + project_id, excluding unavailable/removed evidence).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select

from app.config import settings
from app.db import Evidence, Person, SourceEvent, Task, TaskEvidence

# Common Vietnamese and English function/filler words excluded from lexical overlap scoring.
_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "anh",
        "are",
        "as",
        "at",
        "ba",
        "ban",
        "be",
        "bi",
        "boi",
        "by",
        "cac",
        "cai",
        "can",
        "chi",
        "cho",
        "chua",
        "chuyen",
        "co",
        "con",
        "cong",
        "cua",
        "cung",
        "da",
        "dang",
        "de",
        "den",
        "di",
        "do",
        "doi",
        "duoc",
        "em",
        "for",
        "from",
        "gi",
        "giup",
        "hay",
        "het",
        "hoac",
        "hom",
        "in",
        "is",
        "it",
        "khi",
        "khong",
        "la",
        "lai",
        "lam",
        "len",
        "luon",
        "ma",
        "mai",
        "minh",
        "moi",
        "mot",
        "muon",
        "nay",
        "neu",
        "ngay",
        "nha",
        "nhe",
        "nhieu",
        "nhung",
        "no",
        "noi",
        "nua",
        "of",
        "on",
        "ong",
        "or",
        "phai",
        "qua",
        "ra",
        "roi",
        "sang",
        "sau",
        "se",
        "ta",
        "tai",
        "tam",
        "than",
        "theo",
        "the",
        "thi",
        "thoi",
        "thu",
        "ti",
        "to",
        "toi",
        "trong",
        "truoc",
        "tuan",
        "tu",
        "va",
        "vao",
        "vay",
        "ve",
        "viec",
        "voi",
        "xem",
        "xong",
    }
)

# Bilingual Vietnamese-English domain concept clusters (folded ASCII forms for both matching & queries).
CONCEPT_GROUPS: dict[str, tuple[str, ...]] = {
    "payment": (
        "payment",
        "pay",
        "thanh toan",
        "vietqr",
        "vnpay",
        "momo",
        "zalopay",
        "checkout",
        "cong thanh toan",
        "billing",
        "invoice",
        "hoa don",
        "giao dich",
        "doi soat",
        "reconcile",
        "chuyen khoan",
        "qr",
    ),
    "documentation": (
        "doc",
        "docs",
        "document",
        "documentation",
        "tai lieu",
        "spec",
        "specification",
        "dac ta",
        "readme",
        "wiki",
        "handbook",
        "manual",
        "runbook",
        "huong dan",
        "mo ta",
    ),
    "report_slide": (
        "report",
        "bao cao",
        "slide",
        "slides",
        "deck",
        "pitch",
        "thuyet trinh",
        "summary",
        "tong ket",
        "tong hop",
    ),
    "bug_fix": (
        "bug",
        "bugs",
        "fix",
        "hotfix",
        "patch",
        "issue",
        "error",
        "loi",
        "sua loi",
        "va loi",
        "khac phuc",
        "trouble",
        "crash",
        "timeout",
        "cham",
        "lag",
        "treo",
        "debug",
    ),
    "deploy_ops": (
        "deploy",
        "deployment",
        "release",
        "trien khai",
        "phat hanh",
        "vps",
        "server",
        "production",
        "prod",
        "staging",
        "docker",
        "compose",
        "domain",
        "ssl",
        "https",
        "ci",
        "cd",
        "pipeline",
        "build",
    ),
    "testing_qa": (
        "test",
        "testing",
        "qa",
        "qc",
        "kiem thu",
        "playwright",
        "e2e",
        "pytest",
        "unittest",
        "regression",
        "benchmark",
        "smoke",
        "case",
        "testset",
    ),
    "frontend_ui": (
        "ui",
        "ux",
        "frontend",
        "giao dien",
        "man hinh",
        "screen",
        "page",
        "trang",
        "button",
        "nut",
        "component",
        "css",
        "mobile",
        "responsive",
        "dashboard",
    ),
    "backend_api": (
        "api",
        "backend",
        "endpoint",
        "endpoints",
        "webhook",
        "webhooks",
        "route",
        "schema",
        "sdk",
        "rest",
        "graphql",
        "worker",
        "queue",
        "outbox",
    ),
    "database": (
        "db",
        "database",
        "postgres",
        "postgresql",
        "sql",
        "migration",
        "migrations",
        "index",
        "indexes",
        "schema",
        "co so du lieu",
        "backup",
        "sao luu",
    ),
    "meeting_minutes": (
        "meeting",
        "hop",
        "cuoc hop",
        "bien ban",
        "minutes",
        "recap",
        "transcript",
        "ghi am",
        "audio",
        "asr",
        "phien am",
        "standup",
        "giao ban",
    ),
    "security_auth": (
        "security",
        "bao mat",
        "auth",
        "authentication",
        "authorization",
        "oauth",
        "token",
        "tokens",
        "secret",
        "key",
        "keys",
        "permission",
        "phan quyen",
        "role",
        "quyen",
        "audit",
        "rotate",
    ),
    "integration_sync": (
        "integration",
        "integrations",
        "tich hop",
        "ket noi",
        "sync",
        "dong bo",
        "connector",
        "slack",
        "trello",
        "calendar",
        "discord",
        "telegram",
        "zalo",
    ),
    "design_figma": (
        "design",
        "thiet ke",
        "figma",
        "mockup",
        "wireframe",
        "prototype",
        "logo",
        "banner",
    ),
    "checklist": (
        "checklist",
        "check list",
        "danh sach kiem tra",
        "danh muc",
        "todo",
    ),
    "demo_showcase": (
        "demo",
        "showcase",
        "trinh dien",
        "giam khao",
        "judge",
        "judges",
        "chay thu",
        "thu nghiem",
        "pilot",
    ),
    "review_approve": (
        "review",
        "duyet",
        "phe duyet",
        "xac nhan",
        "confirm",
        "approve",
        "nghiem thu",
        "kiem tra",
    ),
    "client_partner": (
        "client",
        "customer",
        "khach hang",
        "partner",
        "doi tac",
        "user",
        "nguoi dung",
        "nhan su",
        "hr",
        "vendor",
        "contract",
        "hop dong",
    ),
    "video_media": (
        "video",
        "clip",
        "record",
        "recording",
        "quay",
        "dung video",
        "screen recording",
    ),
    "performance": (
        "perf",
        "performance",
        "hieu nang",
        "toi uu",
        "optimize",
        "cache",
        "latency",
        "toc do",
        "concurrency",
        "song song",
    ),
    "onboarding": (
        "onboarding",
        "setup",
        "thiet lap",
        "cai dat",
        "invite",
        "ma moi",
        "join",
        "tham gia",
    ),
    "monitoring": (
        "monitor",
        "monitoring",
        "giam sat",
        "alert",
        "canh bao",
        "log",
        "logs",
        "metric",
        "metrics",
        "analytics",
        "phan tich",
    ),
}

_SINGLE_TERM_TO_CONCEPTS: dict[str, list[str]] = defaultdict(list)
_PHRASE_CONCEPTS: list[tuple[str, str]] = []
for _cid, _terms in CONCEPT_GROUPS.items():
    for _term in _terms:
        if " " in _term:
            _PHRASE_CONCEPTS.append((_term, _cid))
        else:
            _SINGLE_TERM_TO_CONCEPTS[_term].append(_cid)


def fold_vi(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics (including đ -> d)."""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(ch)
    ).replace("đ", "d")


def _raw_tokens(text: str) -> list[str]:
    return [tok for tok in re.findall(r"[\w]+", text.casefold()) if len(tok) >= 2]


def content_tokens(text: str) -> list[str]:
    """Extract diacritic-folded content tokens excluding common stopwords."""
    folded = fold_vi(text)
    return [
        tok for tok in re.findall(r"[a-z0-9_]+", folded) if len(tok) >= 2 and tok not in _STOPWORDS
    ]


def expand_concepts(text: str) -> set[str]:
    """Map surface words and multi-word Vi/En phrases into canonical concept tags."""
    folded = " " + re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", fold_vi(text))).strip() + " "
    concepts: set[str] = set()
    for phrase, cid in _PHRASE_CONCEPTS:
        if f" {phrase} " in folded:
            concepts.add(f"__c:{cid}")
    for tok in re.findall(r"[a-z0-9_]+", folded):
        for cid in _SINGLE_TERM_TO_CONCEPTS.get(tok, ()):
            concepts.add(f"__c:{cid}")
    return concepts


def char_ngrams(text: str, n: int = 3) -> Counter[str]:
    cleaned = re.sub(r"\s+", " ", fold_vi(text)).strip()
    if len(cleaned) < n:
        return Counter([cleaned]) if cleaned else Counter()
    return Counter(cleaned[i : i + n] for i in range(len(cleaned) - n + 1))


def _cosine_counter(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _cosine_dense(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _query_windows(text: str, max_len: int = 240) -> list[str]:
    stripped = text.strip()
    if len(stripped) <= max_len:
        return [stripped]
    parts = [p.strip() for p in re.split(r"[\n.!?]+", stripped) if len(p.strip()) >= 4]
    if not parts:
        return [stripped[:max_len]]
    return parts[:40]


def embed_text(text: str, *, transport=None) -> list[float] | None:
    """Optionally compute a dense embedding vector when EMBEDDING_MODEL is explicitly configured."""
    if not settings.embedding_configured or not text or not text.strip():
        return None
    base = (settings.embedding_base_url or settings.llm_base_url).rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        return None
    key = settings.embedding_api_key.get_secret_value() or settings.llm_api_key.get_secret_value()
    try:
        with httpx.Client(follow_redirects=False, trust_env=False, transport=transport) as client:
            resp = client.post(
                f"{base}/embeddings",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": settings.embedding_model, "input": text[:4000]},
                timeout=settings.embedding_timeout_seconds,
            )
            resp.raise_for_status()
            data = resp.json().get("data", [])
            if data and isinstance(data[0].get("embedding"), list):
                vec = [float(x) for x in data[0]["embedding"]]
                norm = math.sqrt(sum(v * v for v in vec))
                return [v / norm for v in vec] if norm > 0 else vec
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return None
    return None


def _task_doc_parts(
    task: Task,
    evidence_quotes: list[str],
    people_by_id: dict[str, Person],
) -> tuple[str, str]:
    owner = people_by_id.get(task.owner_id) if task.owner_id else None
    owner_text = ""
    if owner:
        aliases = " ".join(a for a in (owner.aliases or []) if isinstance(a, str))
        owner_text = f"{owner.display_name} {aliases}".strip()
    evidence_text = " ".join(q[:600] for q in evidence_quotes[:4])
    full_doc = " ".join(
        part
        for part in (task.title, task.title, task.description[:600], evidence_text, owner_text)
        if part
    )
    return task.title, full_doc


def rank_tasks(
    query_text: str,
    tasks: list[Task],
    *,
    evidence_by_task: dict[str, list[str]] | None = None,
    people_by_id: dict[str, Person] | None = None,
    actor_id: str | None = None,
    thread_task_ids: set[str] | None = None,
    query_embedding: list[float] | None = None,
    limit: int = 20,
) -> list[Task]:
    """Rank tasks against query_text using hybrid RRF across lexical, concept, char-ngram, and vector signals."""
    if not tasks:
        return []
    evidence_map = evidence_by_task or {}
    people_map = people_by_id or {}
    thread_ids = thread_task_ids or set()
    n_tasks = len(tasks)

    q_exact_tokens = set(_raw_tokens(query_text))
    q_folded_tokens = set(content_tokens(query_text))
    q_concepts = expand_concepts(query_text)
    q_window_ngrams = [char_ngrams(w) for w in _query_windows(query_text)]

    # Document frequency for IDF weighting within the project's task set.
    doc_freq: Counter[str] = Counter()
    prepared: list[dict] = []
    for idx, task in enumerate(tasks):
        title_text, doc_text = _task_doc_parts(task, evidence_map.get(task.id, []), people_map)
        title_exact = set(_raw_tokens(title_text))
        title_folded = content_tokens(title_text)
        doc_folded = content_tokens(doc_text)
        unique_doc = set(doc_folded)
        for tok in unique_doc:
            doc_freq[tok] += 1
        t_concepts = expand_concepts(f"{title_text} {doc_text}")
        t_ngrams = char_ngrams(f"{title_text} {' '.join(evidence_map.get(task.id, [])[:2])}")
        prepared.append(
            {
                "idx": idx,
                "task": task,
                "title_exact": title_exact,
                "title_folded": set(title_folded),
                "doc_folded": unique_doc,
                "concepts": t_concepts,
                "ngrams": t_ngrams,
            }
        )

    def idf(tok: str) -> float:
        return math.log(1.0 + (n_tasks - doc_freq.get(tok, 0) + 0.5) / (doc_freq.get(tok, 0) + 0.5))

    lexical_scores: list[float] = []
    concept_scores: list[float] = []
    ngram_scores: list[float] = []
    vector_scores: list[float] = []

    for row in prepared:
        # Channel A: IDF-weighted asymmetric lexical recall (protects against long transcripts).
        title_set = row["title_folded"]
        doc_set = row["doc_folded"]
        if title_set:
            total_title_idf = sum(idf(t) for t in title_set) or 1.0
            hit_title_idf = sum(idf(t) for t in (title_set & q_folded_tokens))
            exact_title_hits = (
                sum(1 for t in row["title_exact"] if t in q_exact_tokens) / max(1, len(row["title_exact"]))
            )
            title_recall = hit_title_idf / total_title_idf
        else:
            title_recall = 0.0
            exact_title_hits = 0.0
        if doc_set:
            total_doc_idf = sum(idf(t) for t in doc_set) or 1.0
            doc_recall = sum(idf(t) for t in (doc_set & q_folded_tokens)) / total_doc_idf
        else:
            doc_recall = 0.0
        lex = 0.55 * title_recall + 0.25 * exact_title_hits + 0.20 * doc_recall
        lexical_scores.append(lex)

        # Channel B: Bilingual concept cluster overlap (weighted by specificity).
        shared_concepts = q_concepts & row["concepts"]
        if shared_concepts and row["concepts"]:
            # Asymmetric + Jaccard blend favors tasks where multiple concepts co-occur.
            c_score = len(shared_concepts) / math.sqrt(len(row["concepts"]) + 0.5)
        else:
            c_score = 0.0
        concept_scores.append(c_score)

        # Channel C: Char 3-gram best-window similarity (threshold filters function-word coincidences).
        best_ng = max((_cosine_counter(w_ng, row["ngrams"]) for w_ng in q_window_ngrams), default=0.0)
        ngram_scores.append(best_ng if best_ng >= 0.14 else 0.0)

        # Channel D: Dense vector cosine similarity (when explicitly configured).
        task_emb = getattr(row["task"], "embedding", None)
        v_score = _cosine_dense(query_embedding, task_emb) if (query_embedding and task_emb) else 0.0
        vector_scores.append(max(0.0, v_score))

    any_signal = any(
        lexical_scores[i] > 0 or concept_scores[i] > 0 or ngram_scores[i] > 0 or vector_scores[i] > 0
        for i in range(n_tasks)
    )
    if not any_signal:
        return list(tasks[:limit])

    rrf_k = 20.0
    rrf = [0.0] * n_tasks

    def add_channel(scores: list[float], weight: float) -> None:
        positive = [i for i, val in enumerate(scores) if val > 0]
        positive.sort(key=lambda i: (-scores[i], i))
        for rank, idx in enumerate(positive, start=1):
            rrf[idx] += weight / (rrf_k + rank)

    add_channel(lexical_scores, 1.35)
    add_channel(concept_scores, 1.25)
    add_channel(ngram_scores, 0.85)
    add_channel(vector_scores, 1.30)

    final_scores: list[tuple[float, int, Task]] = []
    for i, task in enumerate(tasks):
        bonus = 0.0
        if task.id in thread_ids:
            bonus += 0.018
        if actor_id and task.owner_id == actor_id:
            bonus += 0.008
        if task.status not in {"done", "cancelled"}:
            bonus += 0.004
        # Mild recency tie-breaker.
        bonus += 0.003 * (1.0 - min(i, 50) / 50.0)
        final_scores.append((rrf[i] + bonus, -i, task))

    final_scores.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in final_scores[:limit]]


def _scoped_evidence_and_threads(
    db,
    workspace_id: str,
    task_ids: list[str],
    *,
    project_id: str | None = None,
    channel_id: str | None = None,
    thread_id: str | None = None,
) -> tuple[dict[str, list[str]], set[str]]:
    if not task_ids:
        return {}, set()
    rows = db.execute(
        select(TaskEvidence.task_id, Evidence, SourceEvent)
        .join(Evidence, TaskEvidence.evidence_id == Evidence.id)
        .join(SourceEvent, Evidence.source_event_id == SourceEvent.id)
        .where(
            TaskEvidence.task_id.in_(task_ids),
            Evidence.workspace_id == workspace_id,
            SourceEvent.workspace_id == workspace_id,
            Evidence.unavailable.is_(False),
        )
        .order_by(SourceEvent.occurred_at.desc())
    ).all()
    evidence_by_task: dict[str, list[str]] = defaultdict(list)
    thread_task_ids: set[str] = set()
    for task_id, ev, src in rows:
        if project_id and src.project_id != project_id:
            continue
        if src.data and src.data.get("removed"):
            continue
        if len(evidence_by_task[task_id]) < 4 and ev.quote:
            evidence_by_task[task_id].append(ev.quote)
        if thread_id and src.thread_id == thread_id and src.channel_id == channel_id:
            thread_task_ids.add(task_id)
    return evidence_by_task, thread_task_ids


def rank_tasks_for_source(db, source: SourceEvent, limit: int = 20) -> list[Task]:
    """Return top `limit` scoped project tasks most relevant to `source`."""
    tasks = list(
        db.scalars(
            select(Task)
            .where(Task.workspace_id == source.workspace_id, Task.project_id == source.project_id)
            .order_by(Task.updated_at.desc(), Task.id)
            .limit(200)
        ).all()
    )
    if not tasks:
        return []
    task_ids = [t.id for t in tasks]
    evidence_by_task, thread_task_ids = _scoped_evidence_and_threads(
        db,
        source.workspace_id,
        task_ids,
        project_id=source.project_id,
        channel_id=source.channel_id,
        thread_id=source.thread_id,
    )
    people_by_id = {
        p.id: p
        for p in db.scalars(select(Person).where(Person.workspace_id == source.workspace_id)).all()
    }
    query_embedding = embed_text(source.text) if settings.embedding_configured else None
    return rank_tasks(
        source.text,
        tasks,
        evidence_by_task=evidence_by_task,
        people_by_id=people_by_id,
        actor_id=source.actor_id,
        thread_task_ids=thread_task_ids,
        query_embedding=query_embedding,
        limit=limit,
    )


def rank_tasks_for_query(
    db,
    workspace_id: str,
    tasks: list[Task],
    question: str,
    people_by_id: dict[str, Person],
    *,
    limit: int = 30,
) -> list[Task]:
    """Rank workspace/project tasks for read-only assistant Q&A."""
    if not tasks or not question or not question.strip():
        return list(tasks[:limit])
    task_ids = [t.id for t in tasks]
    evidence_by_task, _ = _scoped_evidence_and_threads(db, workspace_id, task_ids)
    query_embedding = embed_text(question) if settings.embedding_configured else None
    return rank_tasks(
        question,
        tasks,
        evidence_by_task=evidence_by_task,
        people_by_id=people_by_id,
        query_embedding=query_embedding,
        limit=limit,
    )
