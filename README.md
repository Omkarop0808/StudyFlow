# StudyFlow

**A multilingual, source-grounded study companion powered by 8 Sarvam AI products — built for the Sarvam Year-End Hackathon 2026 (Resolution 04: Learn a New Skill).**

StudyFlow turns a course's textbook, slide decks, and lecture videos into an adaptive tutor and 2-minute narrated lesson films in **12 Indian languages** (`en`, `hi`, `hinglish`, `mr`, `ta`, `te`, `kn`, `bn`, `gu`, `ml`, `pa`, `od`). Every sentence carries a citation that opens the exact textbook page, slide, or lecture second.

### Sarvam AI Integration (8 Products)
| Product | Model / Endpoint | Role in StudyFlow | Where |
|---|---|---|---|
| **Sarvam 105B** | `sarvam-105b` / `sarvam-105b-conversations` | Grounded tutoring, reasoning, and lesson scripting via `api-subscription-key` | `studyflow/llm.py`, `studyflow/config.py` |
| **Bulbul** | `bulbul:v4-flash` (fallback `bulbul:v3`) | Natural Indian-language narration for Tutor read-aloud & lesson films with SHA-1 local WAV cache (0 credits on replay) | `studyflow/sarvam.py`, `studyflow/lesson/voice.py`, `web/js/core.js` |
| **Saaras** | `saaras:v4` (`/speech-to-text`) | Code-mixed voice questions in Indian languages & Hinglish | `studyflow/sarvam.py`, `POST /api/sarvam/stt` |
| **Mayura / Sarvam Translate** | `mayura:v1` / `sarvam-translate:v1` | Formula-preserving translation across 12 languages (masks LaTeX `[[MATH_0]]` so `$F = ma$` stays intact) | `studyflow/sarvam.py`, `POST /api/sarvam/translate` |
| **Sarvam Prism** | `sarvam-prism` (`POST /v2/systemone`) | Decisions API grounding check to verify whether tutor answers are supported by cited course excerpts | `studyflow/sarvam.py`, `POST /api/sarvam/prism/verify` |
| **Token Factory** | `POST /v2/chat/completions` | Open-weight LLM fallback chain for reliable bulk & reasoning calls | `studyflow/sarvam.py` |
| **Document AI** | `POST /doc-ai/v1/job/upload` | Async OCR/parse jobs for scanned Indic textbook PDFs | `studyflow/sarvam.py`, `/api/sarvam/document-ai/*` |
| **Dictate** | `saaras:v4` transcription + punctuation | Spoken study notes & lecture audio turned into clean punctuated text | `studyflow/sarvam.py`, `POST /api/sarvam/dictate` |

#### Planned Next (Days 3–4)
- **Voice Agents** — interactive *Oral Quiz & Doubt-Solving Voice Agent* loop (`Saaras` → `Sarvam 105B` → `Bulbul`).
- **Content Studio** — dubbing & voice-localized summaries for regional Indian-language lecture videos.

### Daily Build Log (Sarvam Year-End Hackathon 2026)
- **Day 1 (Dec 25):** Initialized **StudyFlow** with MIT attribution, `studyflow/config.py`, `studyflow/llm.py` (`api-subscription-key` support), and `studyflow/sarvam.py` covering all **8 Sarvam AI products** with local caching and fallback chains.
- **Day 2 (Dec 26 — Checkpoint 2: *It's Alive!*):** Wired Sarvam into `studyflow/api.py` (7 REST routes), `studyflow/lesson/voice.py` (Bulbul narration with local WAV cache & Kokoro-82M fallback), and `web/js/core.js` (browser `speak()` prefers Sarvam Bulbul). Verified live: `mayura:v1` translate, `bulbul:v4-flash` TTS generation, and instant local WAV cache replay.

### Active Sarvam REST Routes (`studyflow/api.py`)
```
GET  /api/sarvam/status                  # Provider status, active models & 12 supported languages
POST /api/sarvam/tts                     # Bulbul TTS narration (returns cached WAV)
POST /api/sarvam/stt                     # Saaras v4 speech-to-text
POST /api/sarvam/translate               # Mayura formula-safe translation
POST /api/sarvam/prism/verify            # Sarvam Prism grounding verification
POST /api/sarvam/dictate                 # Dictate clean punctuated study notes
POST /api/sarvam/document-ai/upload      # Document AI PDF parse job creation
GET  /api/sarvam/document-ai/jobs/{id}   # Document AI job status
```

### Quick Sarvam Setup
```bash
cp .env.example .env
# Add your Indus dashboard key to SARVAM_API_KEY (and LLM_API_KEY for Sarvam 105B)
# .env is git-ignored — never commit real keys.
```

*Open-source attribution: StudyFlow builds on and extends the MIT-licensed open-source Pramana project (Copyright © 2026 Yi Yu). See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).*

---

**Give it a concept and it makes the teaching video.** For any concept of the course, the one
the learner model says a student most needs or one they pick, StudyFlow writes, voices and cuts
a narrated lesson film of about two minutes, on the laptop, in about half a minute, from the
course's own textbook pages, slides and lecture clips. The film teaches the idea, walks through the textbook's own
worked example step by step, takes up a mistake (the student's own wrong answer, once they
have made one), says what to keep and ends on a checked question. No generated imagery; every
scene opens its source.
[How it works](docs/lessons.md) · `studyflow lesson mechanics --concept friction-forces` · the *Lessons* page of the app · 2:59 in the demo film.

*Pramāṇa* (प्रमाण) is Sanskrit for proof: the means by which something is known. StudyFlow
reads a course's textbook, slide decks and lecture videos, and then tutors and tests a
student from that material alone. Every sentence of an answer carries a number; the number
opens the textbook page with the passage outlined, the slide, or the lecture video at the
second it was said. When the material does not cover a question, the tutor says so. And when
a student needs a concept taught, it generates a short narrated teaching video of it from
those same pages, slides and lectures.

- **Docs:** [architecture](docs/architecture.md) · [grounding](docs/grounding.md) · [learner model](docs/learner-model.md) · [lessons](docs/lessons.md) · [evaluation method](docs/evaluation.md) · [results](docs/results.md)

## Results at a glance

Sample course: introductory mechanics from one textbook (OpenStax *University Physics*,
4 chapters), 4 slide decks and 16 MIT lecture videos. Every figure below is generated from
`evaluation/results/*.json` by `python -m evaluation.report`.

<!-- results:start -->
| Measured | Result |
|---|---|
| Citable units from 21 sources | 961 (64% needed vision to read) |
| Questions verified / rejected before use | 207 / 21 |
| Retrieval hits the exact page, slide or passage (n = 39) | hit@1 0.64, hit@3 0.87, MRR 0.76 |
| Context recall with vision / without (n = 39) | 1.00 / 0.77 |
| RAGAS (n = 39) | faithfulness 0.96, answer relevancy 0.91, context precision 0.92, context recall 1.00 |
| Off-material questions declined | 14 of 14 |
| In-material questions answered | 39 of 39 |
| Answer segments fully supported by their own citations | 98% of 58 |
| Lesson films: spoken lines supported by what they rest on | 98% of 194 (19 lessons; 17 with a worked example from the textbook; 0 scenes dropped by code) |
| Lesson films: a student's own wrong answer found and taken up | 19 of 19 concepts |
| Simulated students: gain in true proficiency (720 runs) | adaptive +0.098 against +0.061 for random selection; for novices +0.197, ahead of syllabus order (+0.172) and random (+0.088) |
| Repeated questions served by the selector | 0.0% |
<!-- results:end -->

## What it does

| Requirement of the brief | How StudyFlow meets it | Where |
|---|---|---|
| Ingest lecture videos, textbooks and slide decks without manual preprocessing | Drop in a PDF, PPTX or video. Pages are rendered and read by a vision model; decks are parsed (including Office Math that ordinary extractors skip) and rendered; video is transcribed and one frame per passage of the board is read | `studyflow/ingest/` |
| Every unit linked to its origin | 961 units, each with a page and rectangle, a slide number, or a start and end time | `units.locator`, `studyflow/cite.py` |
| Topics, concepts, prerequisites; every unit tagged | 4 topics, 19 concepts, 22 prerequisite edges forced into a DAG; 951 of 961 units tagged | `studyflow/ingest/concepts.py` |
| Use information from figures and diagrams | 119 figures described with bounding boxes; 83 board readings; equations restored as LaTeX | `studyflow/ingest/vision.py` |
| Cited answers that open the exact page, slide or timestamp | Answers are returned as segments that each name their sources; the viewer opens the page image with the passage outlined, the slide, or the video seeked to the second | `studyflow/tutor.py`, `web/js/viewer.js` |
| Decline or flag what the material does not cover; keep outside knowledge separate | Two refusal gates; outside knowledge only on request and only in a separately labelled block | `studyflow/tutor.py`, [grounding.md](docs/grounding.md) |
| Quizzes and mock exams: MCQ, short answer, numerical; tagged to topic, source and difficulty | 207 verified questions, each tied to a concept, source units and a difficulty from 1 to 5 | `studyflow/assess/` |
| Verify question correctness; avoid repeats | Structure check, arithmetic recomputation of numerical keys, blind solve by a different model, near-duplicate filter; an attempted question is never served again | `studyflow/assess/generate.py`, `select.py` |
| Cited feedback; report with weak topics and likely misconceptions | Every MCQ distractor is written with the misconception it catches; wrong numbers are matched against slip signatures; the report traces weak topics to their weakest prerequisite | `studyflow/assess/grade.py`, `session.py` |
| Per-topic mastery that updates after every quiz and conversation | Bayesian knowledge tracing with item-aware guess and slip, forgetting, and evidence that flows along the prerequisite map; chat messages are read as evidence too | `studyflow/learner.py`, [learner-model.md](docs/learner-model.md) |
| New students | A 10-question diagnostic that picks the most informative item each time, or an intake conversation | `Selector.diagnostic_question` |
| Evaluate with a standard framework; simulated students | RAGAS on a 53-question test set with known source locations; 720 simulated students across 6 profiles and 3 policies | `evaluation/` |
| A lesson, not only an answer | For the concept the learner model recommends (or one the student picks), a narrated film of about two minutes cut from the course itself: the page with the passage outlined and the quoted words lit, the slide, the lecture in the lecturer's own voice, the textbook's own worked example one step at a time, the student's own wrong answer from practice with the slip named, what to keep, and one checked question they have not met. Scenes that cannot be tied to a source are dropped by code; every scene is clickable to its source | `studyflow/lesson/`, [lessons.md](docs/lessons.md) |
| Optional: course map, revision material, schedule, Indian-language interaction, audio | Interactive prerequisite map coloured by mastery; cited flashcards with an audio brief; a study plan from weak topics and forgetting curves; answers in Hindi or Hinglish; voice input and read-aloud | `web/`, `studyflow/schedule.py`, `studyflow/revision.py` |

## Quick start

Requirements: Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). No Node, no
Docker, no office suite, no system ffmpeg. About 2 GB of disk for the course files, models
and rendered pages. The first lesson film also downloads the narrator's voice (120 MB).

```bash
git clone https://github.com/yy5652-hash/studyflow && cd studyflow
make setup                      # virtual environment and dependencies
make fetch                      # downloads the open course files, about 470 MB
make course                     # builds the sample course from the committed caches, about 2 minutes
make serve                      # open http://127.0.0.1:8000
```

**No API key needed to try it.** The repository includes the cached replies of every model
call used to build the sample course, plus the speech transcripts, so `make course` builds
the knowledge base, the concept map and the question bank without a key or a network call.
In the app, the suggested tutor questions, practice with checked questions, a new student's
lesson films, progress, the course map and the evidence page all work without one.

**With a key, ask anything.** To ask your own questions, put a free Gemini key from
[Google AI Studio](https://aistudio.google.com/apikey) in `.env` (`cp .env.example .env`,
then `LLM_API_KEY=...`) and restart `make serve`. `make replay` also reruns the whole
evaluation from the caches.

**Without make** (for example on Windows), each step is one command inside the virtual
environment: `uv venv --python 3.12 .venv`, `uv pip install -e ".[eval,dev]"`, then
`studyflow fetch mechanics`, `studyflow ingest mechanics`, `studyflow bank mechanics` and
`studyflow serve`.

**Any OpenAI-compatible endpoint works.** Set `LLM_BASE_URL` and `LLM_API_KEY` in `.env`.
The default is Google's Gemini endpoint, whose free tier is enough to build and run the
sample course. For a local model: `LLM_BASE_URL=http://localhost:11434/v1` (Ollama) and set
the `STUDYFLOW_*_MODELS` variables to a model that accepts images.

**Your own course.** Open the app, go to Library, and drop in a PDF, a PPTX or a lecture
video. Or write a manifest like `course/mechanics/course.yaml` and run the same three
commands with your course id.

## Using it

- **Tutor.** Ask a question. Click a number to open its source. Switch the answer language
  to Hindi or Hinglish. Tick *Allow outside knowledge* to also get a labelled answer for
  things the course does not cover. Answer the check question and watch your mastery move.
- **Lessons.** *Cut this lesson* makes a film of about two minutes on the concept you most
  need, from your own course, in about half a minute: the idea, the rule, a worked example from the
  textbook, a mistake (your own, once you have answered something wrongly in Practice), what
  to keep, and one question. Beside the player, every scene lists the source it shows.
- **Practice.** Start with the diagnostic if you are new. Quizzes pick each next question
  from your weakest ready concept; mock exams cover a scope evenly.
- **Progress.** Mastery per concept, every update that produced it, a study plan and
  flashcards for your weakest topics.
- **Course map.** The prerequisite graph, coloured by your mastery.
- **Library.** What is in the knowledge base and how each piece was read. Upload here.
- **Evidence.** The evaluation results, drawn from the result files.

## How it works, briefly

```
PDF ─► render page ─┐
PPTX ─► parse + draw ├─► vision model ─► units with locators ─► embeddings ─► hybrid retrieval ─► tutor
video ─► ASR, frames ┘                         │                                   (cited segments, or decline)
                                               └─► concept map ─► verified question bank ─► adaptive assessment
                                                        └──────────► learner model ◄──── answers, conversations
```

Three decisions shape the system:

1. **Vision is in the main path, because the text is not enough.** This textbook's PDF has
   no equations in its text layer: they are vector drawings. The slide decks hide theirs in
   Office Math blocks that python-pptx skips. 64 % of the knowledge base could not have
   been read without a vision model.
2. **Grounding is enforced by code.** The model must answer in segments that name their
   sources. A segment without a valid source is deleted before display, and an answer with
   no surviving segment becomes a refusal.
3. **Nothing reaches a student unchecked.** A question enters the bank only if arithmetic
   reproduces its key (for numerical items) and a different model, solving it blind, agrees.
   11 % of drafts were rejected.

More in [architecture.md](docs/architecture.md).

## Evaluation

```bash
make eval      # retrieval, vision ablation, grounding, RAGAS, simulated students, report
make test      # 57 unit tests: learner model, selection, grading, scheduling, parsing helpers, lessons
```

The method is written up in [evaluation.md](docs/evaluation.md). Every result, with the
command that reproduces it, is in [results.md](docs/results.md).

## Repository layout

```
studyflow/            the package
  ingest/           pdf.py, slides.py, video.py, vision.py, concepts.py
  assess/           generate.py (generation + verification), select.py, grade.py, session.py, numeric.py
  tutor.py          the grounded tutor
  lesson/           script.py (storyboard, grounded by code), build.py, render.py (the film), typeset.py (formulas on cards), voice.py
  learner.py        the learner model
  retrieve.py       BM25 + dense + re-ranking
  llm.py            one client for any OpenAI-compatible endpoint: cache, replay, fallback chains
  api.py            FastAPI routes; serves web/
web/                the browser app (plain ES modules, no build step; KaTeX vendored)
evaluation/         test set, retrieval, grounding, RAGAS, ablation, simulated students, report
course/mechanics/   the sample course manifest (what to download, and its licences)
data/llm_cache/     cached model replies (committed; this is what replay reads)
data/asr_cache/     cached speech transcripts (committed)
docs/               architecture, grounding, learner model, lessons, evaluation method, results
tests/              unit tests
demo-film/          the demo film's source: Remotion shots, the scripts that record the app, and its tools
```

## Licences and attribution

Code: MIT ([LICENSE](LICENSE)). The sample course is built from openly licensed material:
`make fetch` downloads the textbook and the lectures from their publishers, and the four
slide decks (CC BY 4.0) ship with the repository.
Sources, licences and third-party software are listed in [NOTICE.md](NOTICE.md). Because the
textbook and the lecture videos are CC BY-NC-SA, the sample course is for non-commercial
use.

- Textbook: Ling, Sanny, Moebs et al., *University Physics Volume 1*, OpenStax. Access for free at <https://openstax.org/details/books/university-physics-volume-1>
- Slides: Collin College Physics Department, PHYS 2425 Lecture Slides, CC BY 4.0
- Lectures: MIT OpenCourseWare, 8.01SC Classical Mechanics, Fall 2016, CC BY-NC-SA 4.0

## AI assistance

The hackathon rules ask for this to be stated plainly.

- **Claude Code (Anthropic)** wrote the code, the tests, the documentation and the demo
  film's pipeline. That is every file in this repository. It also proposed the
  architecture and picked the sample course. I chose the track, set the direction
  (including the film's) and decided what was submitted.
- **Gemini models** (Google) run inside the product: `gemini-3.5-flash-lite` for vision
  reading, tagging, tutoring and judging; `gemini-3.8-flash` and `gemini-3.6-flash` for the
  concept map and for writing questions when their free quota allowed. They also drafted
  35 of the 53 test questions; Claude Code checked each draft against its source, dropped
  two and wrote the rest.
- **Local models:** Whisper `small.en` (speech), `bge-small-en-v1.5` (embeddings),
  `ms-marco-MiniLM-L-6-v2` (re-ranking), Kokoro-82M (the narrator of the lesson films).
- **Film:** narration by Kokoro-82M; composition in Remotion, starting from the
  video-shotcraft template (Apache-2.0). Its source is in [demo-film/](demo-film/README.md).

Author: Yi Yu.
