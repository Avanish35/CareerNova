# CareerNova

CareerNova is an explainable career guidance project for students in Classes
9–12 in India. The local React frontend reports the API and PostgreSQL
connection state. Phase 2 adds Supabase accounts, profile permissions,
and student profiles backed by PostgreSQL.

See the [Phase 9 research guide](research/README.md) for the reproducible evaluation workflow and synthetic pipeline test.

## Monorepo layout

| Path | Purpose |
| --- | --- |
| `apps/web/` | React, TypeScript, Vite, connection status, and account and profile pages |
| `apps/api/` | FastAPI, Supabase JWT verification, SQLAlchemy, Alembic, and API tests |
| `scripts/db/` | Local PostgreSQL initialization |
| `docker-compose.yml` | PostgreSQL 17, pgvector, and a persistent local volume |
| `data/seed/`, `data/instruments/` | Planned career seed data and versioned assessment definitions |
| `research/experiments/`, `research/metrics/`, `research/notebooks/`, `research/protocols/` | Planned reproducible research workflows |
| `docs/` | Planned architecture, API, database, and privacy documentation |

The frontend and API run on Windows during development. Compose runs only the
database, bound to loopback. The API checks pgvector by casting a value to
the vector type. It returns HTTP 503 when that check fails, so the UI can
distinguish an API response from a failed connection. In later phases, the
deterministic recommendation engine will rank careers, RAG will retrieve
verified evidence, and the LLM will explain the rankings.

## Windows PowerShell setup

Install Python 3.12 or newer, Node.js 22.12 or newer (an LTS release is
recommended), and Docker Desktop with Linux containers and Compose v2.
Start Docker Desktop before running Compose. A Supabase project is required
for sign-in. The status page works with the Supabase settings left blank.

1. From the project root, prepare the local configuration and start the database.

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   if (-not (Test-Path apps/api/.env)) { Copy-Item apps/api/.env.example apps/api/.env }
   if (-not (Test-Path apps/web/.env)) { Copy-Item apps/web/.env.example apps/web/.env }
   docker compose up -d --wait
   ```

   The example password is for local development. If you change the database
   credentials or port, update both the root `.env` and the API's
   `DATABASE_URL`. URL-encode special characters in the URL credentials.
   PostgreSQL runs the initialization SQL when creating an empty data volume.

2. In Supabase Auth, enable email/password sign-in and email confirmation,
   and use an active asymmetric signing key (ES256 or RS256). Set the Site
   URL to `http://localhost:5173` for local development and allow both exact
   redirect URLs, `http://localhost:5173/account` and
   `http://localhost:5173/account/recovery`. Open email links in the browser
   that initiated the request so the PKCE exchange has the original verifier.

   Set `SUPABASE_URL` in `apps/api/.env` and `VITE_SUPABASE_URL` in
   `apps/web/.env` to the same HTTPS project origin. Set
   `VITE_SUPABASE_PUBLISHABLE_KEY` to the project's `sb_publishable_…` key.
   Keep secret keys and service-role keys out of `VITE_*` variables.
   [Supabase signing keys](https://supabase.com/docs/guides/auth/signing-keys)

3. In an API terminal opened at the project root, run:

   ```powershell
   Set-Location apps/api
   if (-not (Test-Path .venv/Scripts/python.exe)) { py -3.12 -m venv .venv }
   .\.venv\Scripts\python.exe -m ensurepip --upgrade
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

   Use the corresponding launcher selector for a newer Python installation.
   Calling the virtual environment's executable avoids script activation.
   If the environment was created with uv, you can use
   `uv pip install --python .venv/Scripts/python.exe -r requirements-dev.txt`
   in place of the two pip setup commands.

4. In a web terminal opened at the project root, run:

   ```powershell
   Set-Location apps/web
   npm.cmd ci
   npm.cmd run dev
   ```

   Open <http://localhost:5173>. The API docs are at
   <http://localhost:8000/docs>. If you change the browser origin, set
   `WEB_ORIGIN` to that exact origin in `apps/api/.env`. If you change the
   API address, set `VITE_API_URL` and restart Vite.

## Accounts and student profiles

Open `http://localhost:5173/account` to register, sign in, reset a password,
or manage a profile. Every new account starts as a student. Supabase owns
the login credentials and email address. CareerNova stores the Supabase
user UUID and its own role. The API verifies the signature, project issuer,
audience, expiry, and user session claims against the project JWKS. Existing
access tokens can remain valid until expiry after browser sign-out.

| Route | Access |
| --- | --- |
| `POST /api/v1/me` | Initialises the caller's local account |
| `GET /api/v1/me` | Reads the caller's account |
| `GET, POST /api/v1/me/consent` | Reads or records the student's assent and research preference |
| `GET, PUT /api/v1/me/profile` | Reads or replaces the caller's profile after permissions are recorded |
| `GET /api/v1/counsellor/access` | Counsellor role check |
| `GET /api/v1/admin/access` | Administrator role check |
| `POST /api/v1/admin/students/{student_id}/guardian-consent` | Records or withdraws verified guardian authorisation |

The web app sends the current Supabase access token as a bearer token.
Use a short-lived access token from the test user's Supabase session to try
these routes in the local API docs. After a trusted operator verifies a
staff member's identity and they sign in once, the operator can assign
the role using the local database shell. Use the exact account UUID and
confirm that one row was updated.

```powershell
docker compose exec db psql -U careernova -d careernova
```

```sql
UPDATE users SET role = 'administrator' WHERE id = '<verified staff UUID>';
-- Use 'counsellor' or 'researcher' for those roles.
```

Phase 2 requires guardian authorisation for every student profile without
collecting dates of birth. An administrator must verify guardian permission
outside CareerNova and then use the protected guardian-consent endpoint with
`{"granted":true}`. The student records assent in the account page and can
refresh permissions after the administrator records authorisation. Research
preference is separate and records interest in being contacted for a future
study. Actual research enrolment requires its own consent process.

Withdrawing assent or guardian authorisation blocks profile reads and writes.
It preserves consent history and stored profile data for operator-managed
retention or deletion. Before collecting real student data, define and
communicate the programme's retention period and deletion contact. For
verified deletion requests, a trusted operator should disable the Supabase
account and revoke its sessions, wait for issued access tokens to expire,
then delete the local user row. Profile, marks and subject consent history
cascade from that row. Apply the programme's retention policy to backups as
well. Keep database credentials server-side and use the migration owner for
the current API connection. PostgreSQL row-level security blocks direct
reads and writes by browser-facing roles without a policy.

## Verification

```powershell
# From apps/api
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic upgrade head --sql

# From apps/web
npm.cmd test
npm.cmd run build

# From the project root with the API and database running
curl.exe -i http://localhost:8000/api/v1/health
docker compose exec db psql -U careernova -d careernova -c "SELECT '[1,2,3]'::vector"
```

A ready database returns HTTP 200 with
`{"status":"ok","database":"ready"}`. An unavailable database or missing
pgvector extension returns HTTP 503 with
`{"status":"degraded","database":"unavailable"}`. Tests use a temporary
SQLite database and local signed test tokens with a mocked JWKS response.
Stop the dev servers with
Ctrl+C and run `docker compose down` from the root to stop the database
while keeping its volume.

## RIASEC interest assessment

From `apps/api`, apply `alembic upgrade head` using the virtual environment,
then restart the API. From the **Account** page, students can open the
**RIASEC interest explorer** once they have recorded assent and an administrator
has recorded guardian authorisation. Ratings save individually and resume
from the first unanswered question. Submission freezes the answers and
stores the six raw totals and normalized scores with the scoring version.

Each activity takes a rating from 1 (strongly dislike) to 5 (strongly like).
For each dimension the raw total is the sum of ratings. The displayed
0–100 score is `25 × (mean rating − 1)`, rounded to two decimal places.
These are preference scores to support exploration.

`careernova-demo-1` contains 18 demonstration activities, three per dimension.
Six prompts adapt public-domain items from the IPIP Oregon Vocational
Interest Scales (Pozzebon, Visser, Ashton, Lee and Goldberg, 2010). The
remaining twelve were written for CareerNova. This combined item bank,
RIASEC mapping, and scoring have not undergone psychometric validation.
See the [IPIP public-domain statement](https://www.ipip.ori.org/) and
[ORVIS item source](https://ipip.ori.org/newORVISKey.htm).

Questions are seeded by migration. Publish content changes as a new
instrument version with a higher release number and new question IDs.
Existing drafts resume on their pinned version and results remain stored
against the version used to complete the assessment. CareerNova allows one
attempt per student per instrument version. Student deletion also removes
their RIASEC attempts, ratings, and scores.

## Phase 4 student tools

From the signed-in student account, open **All assessments**, **Academic
performance**, or **Feature profile**. Student assent and administrator-recorded
guardian authorisation protect each page's data. Phase 3 supplies the RIASEC
values through its existing endpoints and stored results.

The three new assessments use original demonstration activities. The
personality questionnaire is a four-axis preference exercise and contains
no proprietary MBTI items. The emotional skills questionnaire follows a
five-domain self-report model covering awareness, regulation, empathy,
social skills, and emotional understanding. These exercises have no
clinical, normative, or career-predictive interpretation.

| Dimension | Scoring |
| --- | --- |
| RIASEC | Existing 0–100 dimension scores divided by 100 |
| Personality | Rate 1–5; reverse opposite-pole items with `6 − rating`. Normalize each sum with `(sum − n) / (4 × n)`. Higher values indicate the Extraversion, Intuition, Thinking or Judging pole. |
| Cognitive aptitude | Correct answers divided by the number of items in each category. Standard is untimed. Challenge allows 10 minutes from start, including time away from the page. After expiry, saved answers can be submitted and unanswered items count as incorrect. |
| Emotional skills | Rate 1–5; reverse negatively keyed items with `6 − rating`. Normalize each domain sum with `(sum − n) / (4 × n)`. |
| Academics | Divide the recorded marks or numeric grade points by the supplied maximum, per subject. Subject names are student-entered and case-insensitively unique. Letter-only grades require a numeric value and maximum from the board's own conversion. |

Publish revisions and difficulty or deadline changes as new immutable
definitions. Drafts use their original question and scoring configuration.
Phase 4 assessments can be retaken, and the feature service uses the latest
completed attempt per dimension. Aptitude source metadata includes the
difficulty. Standard and Challenge scores have no cross-form equating.

### Feature response

```json
{
  "student_id": "<uuid>",
  "version": "student-features-v1",
  "generated_at": "<UTC timestamp>",
  "features": {
    "riasec": null,
    "personality": null,
    "aptitude": null,
    "emotional_intelligence": null,
    "academics": { "mathematics": 0.92 }
  },
  "raw": {
    "academics": { "mathematics": { "subject": "Mathematics", "marks": "46.00", "maximum_marks": "50.00" } }
  },
  "sources": { "academics": { "version": "marks-ratio-v1", "grade": 10, "board": "Example Board" } },
  "missing": ["riasec", "personality", "aptitude", "emotional_intelligence"]
}
```

The numbers above are illustrative. Present groups contain normalized
values from 0 to 1. Assessment source metadata includes instrument and
scoring versions and an attempt ID. Raw assessments retain the keyed sums
and ranges. The snapshot refreshes when an assessment is submitted or
academic data changes. An existing student's first feature read builds
the snapshot from their saved records, including pre-Phase-4 RIASEC scores.

### Phase 4 API

All routes are under `/api/v1` and scoped to the authenticated student.

| Method and path | Behavior |
| --- | --- |
| `GET /assessments` | Lists the Phase 4 forms and the student's resume/result links. RIASEC continues under `/riasec`. |
| `GET /assessments/{assessment_id}` | Reads the versioned questions and choices. |
| `POST /attempts` | Starts or resumes a draft with `{"assessment_id":"<uuid>"}`. |
| `GET /attempts/{attempt_id}` | Reads saved choices and the original version. |
| `PATCH /attempts/{attempt_id}/answers` | Saves choices, for example `{"answers":{"q01":3}}`. Option numbers start at 1. |
| `POST /attempts/{attempt_id}/submit` | Scores and freezes the attempt. Repeating submission returns the saved result. |
| `GET /attempts/{attempt_id}/results` | Reads completed scores and provenance. |
| `GET /academics` | Reads class, board, and normalized subject records. |
| `PATCH /academics` | Saves class and board with `{"grade":10,"board":"CBSE"}`. |
| `POST /academics` | Adds a subject with `subject`, `marks`, and `maximum_marks`. |
| `PATCH /academics/{record_id}` | Replaces the subject and its marks. |
| `DELETE /academics/{record_id}` | Removes the subject. |
| `GET /students/me/features` | Reads the saved five-dimensional snapshot with raw data and versions. |

### Upgrade an existing Windows checkout

Start Docker Desktop and run `docker compose up -d --wait` from the
repository root. Then run the following in the API terminal:

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

From another terminal at the repository root:

```powershell
Set-Location apps/web
npm.cmd ci
npm.cmd run dev
```

Use the existing Supabase environment configuration. The migration adds
the new tables and demonstration banks while retaining existing student and
RIASEC records.

## Deterministic career recommendations

Migration `0004_recommendations` seeds 20 **demonstration career profiles**.
Their numeric targets are example configuration values. They have no
validated career norms or admission criteria. Compatibility describes
the match to these example targets and is never a probability of success.
The engine runs locally in Python and requires no LLM, network requests,
or API keys.

The engine consumes the saved Phase 4 feature vector. It validates values
on `[0, 1]`, canonicalizes labels and common subject aliases, and averages
entries that resolve to the same label. RIASEC and personality compare
preferences using `1 − abs(student − target)`. Aptitude, emotional skills
and academics use `min(student / target, 1)` for positive targets.

Default weights are RIASEC 30%, personality 10%, aptitude 30%, emotional
skills 10%, and academics 20%. A request may override individual weights
from 0 to 1. The merged weights are normalized to sum to 1. A zero weight
disables the dimension.

For each career, a dimension's coverage is the fraction of its target
features that have student values. Missing features are excluded. Its
configured weight is multiplied by that fraction, and the resulting
weights are normalized over the available evidence. Overall coverage is
the sum of the pre-normalization weights. A career with no weighted overlap
is excluded. Career ranking uses compatibility rounded to six decimals,
then coverage rounded to six decimals, then the stable career ID. A
high score on sparse data can rank highly, so read its coverage alongside it.

| Method and path | Behavior |
| --- | --- |
| `POST /api/v1/recommendations/runs` | Generate and save a run. Send `{}` for Top 5 or use `{"top_k":3,"weights":{"academics":0.25}}`. |
| `GET /api/v1/recommendations/runs` | List your saved runs, newest first, with optional `limit` and `offset`. |
| `GET /api/v1/recommendations/runs/{run_id}` | Read a saved run with its inputs, ranks, scores, coverage, and feature-level evidence. |

These endpoints enforce student ownership and the existing student assent
and guardian authorisation checks. Runs store the algorithm, weight,
catalogue and feature versions, the resolved weights, and a snapshot of
inputs and result explanations. A later profile update does not rescore an
old run. Publish changed career targets as a new catalogue version. Use
the [local API docs](http://localhost:8000/docs) to try a run after applying
`alembic upgrade head` and restarting FastAPI.

## Career evidence and RAG reports

Install the updated API requirements, apply migration `0005_rag`, and
restart the API. In Windows PowerShell, from the project root:

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Set `OPENAI_API_KEY` in the ignored `apps/api/.env` before making
non-mocked embedding or explanation requests. Keep this key server-side.
`RAG_EXPLANATION_MODEL` defaults to `gpt-4.1-mini` and must support
structured Responses API output. Retrieval uses
`text-embedding-3-small` with 1,536 dimensions.
[OpenAI embeddings guide](https://developers.openai.com/api/docs/guides/embeddings)

To use Gemini instead, set `RAG_PROVIDER=gemini` and `GEMINI_API_KEY` in
`apps/api/.env` and restart FastAPI. The explanation model defaults to
`gemini-3.1-flash-lite` and can be set with `GEMINI_EXPLANATION_MODEL`.
Gemini uses `gemini-embedding-001` at 1,536 dimensions. Documents indexed
under OpenAI cannot answer Gemini queries. To migrate a source, ingest its
text with a higher revision while Gemini is active. The newest source
revision remains authoritative across providers. Demo testing on free
tiers should use synthetic profiles and public source text.

### Ingest evidence

1. As a CareerNova administrator, call `GET /api/v1/admin/rag/careers`
   to get the career profile UUID.
2. Review a public source, check that you can reuse its text, and extract
   the relevant plain text. The ingestion endpoint accepts text provided by
   the administrator.
3. Send that text to `POST /api/v1/admin/rag/documents` along with
   `career_profile_id`, `title`, `publisher`, `source_url`, `revision`,
   `verified_on`, and optional `published_on` (ISO dates). Use a public
   HTTPS URL. Keep personally identifying data out of source text.

Verification dates are administrator attestations. Ingestion normalizes
whitespace, hashes the retained text, splits it into overlapping chunks
of up to 1,400 characters, and writes the revision and embeddings together.
Submitting identical metadata and content for an existing revision returns
its original ID. Submit a new integer revision when content or metadata
changes. Retrieval considers the highest revision of each source per career.
The migration starts with an empty evidence library.

### Generate and retrieve a report

- `POST /api/v1/recommendations/runs/{run_id}/reports` generates and saves
  a report for a recommendation run the student already owns.
- `GET /api/v1/recommendations/runs/{run_id}/reports` lists the saved reports
  for that run.
- `GET /api/v1/recommendations/runs/{run_id}/reports/{report_id}` retrieves
  that saved report without a new model call.

PostgreSQL uses exact pgvector cosine distance inside each saved career
profile. The query deduplicates excerpts and supplies up to four per career,
using `RAG_MINIMUM_SIMILARITY` (default `0.25`). Open the student
**Career matches** page at `/account/careers`, generate a ranked run, and
choose **Generate career report**. Earlier reports remain readable.

Prompt `india-student-roadmap-v2` uses the saved ranking and compatibility
breakdowns, the class level when available, the five-dimensional normalized
profile with aggregate academic scores, and the retrieved excerpts. Account
identifiers, raw marks, school board names, and custom subject labels stay local.
The OpenAI request uses a Pydantic schema and disables response storage through
the Responses API's `store` option.
[OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

The report explains suitability from saved scoring contributions, highlights
strengths and practice gaps against the demonstration targets, and shows
roadmap actions appropriate for Classes 9–12. The LLM chooses career-scoped
citations and bounded actions. CareerNova checks topic markers in excerpts
about streams, degrees, and entrance examinations, then renders exact
source excerpts and vetted action text. Missing educational evidence is
called out in the report. Citation checks enforce provenance and topic
constraints. Administrator review still matters for source accuracy and
interpretation, and admissions details should be checked with the official
institution or examination authority.

Each career is marked `grounded`, `insufficient_evidence`, or
`review_required`. Insufficient evidence leaves the saved ranking
explanation available without sources. Cross-career and invented citations
are omitted and marked for review. The report preserves the deterministic
order, rank, compatibility, and coverage and stores model and prompt
versions with the retrieved evidence. Student ownership and consent
are checked before generation and again before saving.

Run the mocked test suite with `python -m pytest -q` from `apps/api`
using the API virtual environment.

## Student, counsellor and administrator dashboards

After installing the updated API dependencies, run `alembic upgrade head`
and restart FastAPI. Phase 8 adds migration `0006_dashboards` and preserves
Phase 7 report and recommendation history.

- Students open **Student dashboard** from **Account**. It shows assessment
  completion, normalized profile scores, the latest match breakdown, and
  saved roadmaps. From a report, students can download its PDF and save or
  update usefulness feedback.
- Counsellors sign in to their own account. The dashboard lists only
  students who have an active assignment and both sharing approvals.
  Counsellors review the feature profile and save an independent suitability
  rating and rationale per career. This screen does not show algorithmic
  rankings.
- Administrators use their account dashboard to publish career catalogues and
  question-bank revisions, ingest or withdraw knowledge documents, and record
  permission changes. The version editors use JSON templates loaded from
  existing versions. Publish under a new version name. Drafts and historical
  runs retain their original versions. Documents are tied to a specific
  career profile revision. Ingest reviewed evidence for any new catalogue
  profiles that need it. Withdrawing a revision removes it from future
  retrieval while keeping saved report citations intact.

### Counsellor sharing

An administrator assigns the counsellor using the two account IDs and records
guardian approval specifically for sharing with that counsellor. The student
then opens **Student dashboard → Counsellor sharing** to agree. CareerNova
also checks the existing student assent and general guardian authorisation
each time a counsellor opens or evaluates the student record. Unassigning
the counsellor or revoking any required permission stops future access.

| Method and path under `/api/v1` | Purpose |
| --- | --- |
| `GET /students/me/dashboard` | Completion, feature scores, latest matches and recent reports |
| `GET /students/me/counsellors`, `PUT /students/me/counsellors/{id}` | View assignments or update the student's sharing agreement |
| `PUT /admin/counselling/{student_id}/{counsellor_id}` | Record an assignment and guardian sharing approval |
| `GET /counsellor/students`, `GET /counsellor/students/{id}` | List authorized students or review one feature profile |
| `PUT /counsellor/students/{id}/evaluation` | Save or update an independent suitability evaluation |
| `GET, PUT /recommendations/runs/{run_id}/reports/{report_id}/feedback` | Read or save the student's report feedback |
| `GET /recommendations/runs/{run_id}/reports/{report_id}/pdf` | Export a private report as a PDF |
| `GET, POST /admin/catalogue`, `/admin/assessment-definitions`, `/admin/riasec-definition` | Inspect and publish catalogue and assessment versions |
| `GET, POST /admin/rag/documents`, `POST /admin/rag/documents/{id}/withdraw` | List revisions, ingest evidence, or withdraw it from retrieval |
