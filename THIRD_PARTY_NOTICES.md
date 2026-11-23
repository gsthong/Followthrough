# Third-party notices and provenance

This file is an attribution inventory, not a relicensing of dependencies. Exact installed versions are pinned by frontend/package-lock.json and backend/uv.lock; original licenses remain with authors. Before external distribution, retain package/image license notices and verify chosen runtime/model terms.

| Component | Purpose | Upstream license / note |
|---|---|---|
| Next.js, React, React DOM, TypeScript | Frontend/runtime and compiler | MIT |
| Node.js | Frontend runtime/build container | MIT plus bundled third-party notices |
| @types/node/react/react-dom | Development typings | MIT |
| Playwright / @playwright/test | Browser E2E and real screenshots | Apache-2.0; Chromium carries its own notices |
| FastAPI, Pydantic, pydantic-settings | HTTP and typed schemas | MIT |
| Starlette | FastAPI HTTP toolkit | BSD-3-Clause |
| Uvicorn | Python HTTP runtime | BSD-3-Clause |
| HTTPX | Outbound provider client | BSD-3-Clause |
| python-multipart | Validated upload transport | Apache-2.0 |
| Pillow | CPU image loading/validation | HPND and bundled library notices |
| zxing-cpp | Local QR decoding | Apache-2.0 |
| Tesseract OCR + tessdata Vietnamese/English | Optional CPU OCR / container dependency | Apache-2.0; traineddata provenance is upstream distribution packages |
| Python | API/runtime | PSF license |
| pytest, pytest-asyncio | Tests | MIT / Apache-2.0 respectively |
| Ruff | Python linting | MIT |
| uv | Python dependency tooling | MIT OR Apache-2.0 |
| Docker Compose | Optional local orchestration | Apache-2.0; base images retain OS package notices |
| ReportLab (release-tools only) | Generated PDF documents | BSD license; check installed distribution notice |
| pypdf (release-tools only) | PDF page validation | BSD-3-Clause |
| DejaVu Sans | Unicode Vietnamese PDF font embedded from host | Bitstream Vera/DejaVu font license; see below |

## DejaVu font attribution
Fonts are © Bitstream, Inc. and DejaVu contributors. DejaVu changes are public domain; original Bitstream Vera font license permits use, modification and distribution with required notices and font-name restrictions. Preserve the full font license when distributing the PDFs/source. The font files are not copied into this repository; generated PDFs embed subsets.

## Project-authored material
- BEFORE name/wordmark, layouts, CSS, copy and diagrams are project-authored; no official MoMo logo or affiliation is used.
- Every demo/evaluation conversation is authored synthetic/fictional data. No real customer reports, account records, fraud-intelligence feeds, scraped chats or private personal identities are included.
- App screenshots, when present, are actual local Playwright captures using synthetic content; they are not Figma mockups.
- No third-party frontend trackers, analytics pixels, CDN fonts or hosted OCR API are intentionally used.

## External AI services and coding tools
- Runtime LLM: optional owner-configured OpenAI-compatible API, endpoint/model/key from environment. No provider identity, free tier, pricing, external reputation integration or live inference is invented. Operator must review provider terms, privacy, retention/training and model license before use.
- No fine-tuning or local GPU model. Deterministic fallback is labeled rules-only and not an AI success.
- Coding/document generation assisted by DeepSeek Harness (cx/gpt-6.1-sol lead and delegated agents). This assistance does not replace source validation, testing, security review or empirical evidence.

## Licensing of new project code
The owner has not selected a distribution license for project-authored code. Do not silently apply an open-source license or publish the repository. Third-party dependencies retain their respective licenses. Owner should choose terms before public release/submission if required by contest rules.
