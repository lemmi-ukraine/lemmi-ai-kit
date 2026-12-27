---
name: ai-docs-lookup
description: >
  Fetches official AI provider documentation in real time before answering questions
  about model capabilities, API parameters, WebSocket event schemas, audio formats,
  session configuration, rate limits, or any provider-specific behavior. Use whenever
  the question concerns AI model internals that may have changed since the model's
  training cutoff. Prevents stale in-memory knowledge from producing incorrect answers.
metadata:
  type: task
---

# AI Documentation Lookup

## Why This Skill Exists

AI model documentation changes frequently — new models ship, event schemas evolve,
parameter names are renamed, and limits are revised. Answering from memory risks
giving the user wrong or outdated information. This skill mandates fetching the
authoritative source before answering.

**Rule:** For any question that touches AI provider internals, fetch first, answer second.

**Rule:** When the user (or a task doc) provides a specific documentation URL, fetch that EXACT URL —
never substitute a similar-looking one from memory (e.g. `developers.openai.com` vs
`platform.openai.com`, `platform.claude.com` vs `docs.anthropic.com`). Substituting the
"equivalent" URL you remember is the exact stale-memory failure this skill exists to prevent.

---

## When This Skill Activates

Activate when the question or task involves **any** of the following:

| Category | Examples |
|---|---|
| Model names / IDs | "Which model should I use?", "What's the latest realtime model?" |
| API capabilities | "Does the Realtime API support X?", "What events does it emit?" |
| Session / connection config | Turn detection params, audio formats, voice IDs, modalities |
| Token / context limits | Max tokens, context window size, output length limits |
| Rate limits & quotas | Requests per minute, concurrent sessions, token budgets |
| SDK usage | `openai` Python package classes, async client, streaming patterns |
| Claude / Anthropic specifics | Model IDs, tool use format, system prompt handling, pricing |
| Event / message schemas | WebSocket event types, event field names, response shapes |
| Audio specifics | Sample rates, codecs, transcription models, VAD settings |

Do **NOT** activate for:

- General Python or React programming questions unrelated to AI providers
- Internal project architecture questions (answered by reading the codebase)
- Tasks where no AI-provider-specific fact is needed

---

## Documentation Sources

Use these sources in priority order. Fetch the most specific source for the question.

### OpenAI

> **Access status (re-verified 2026-07-27)**: `developers.openai.com/api/docs/*` **renders fine via WebFetch** — guides, model cards, the changelog, deprecations, and pricing all fetch, though the answer can be a summary of the page (see Step 2). The older "returns empty JS/CSS" note is stale. `platform.openai.com` still 301s to developers.openai.com (changelog) or returns 403 (blog/pricing). Try the `developers.openai.com` page **first** for conceptual, model-card, pricing, and deprecation facts; keep the **SDK raw source** URLs below as the authority for exact field literals and wire shapes, and cross-check schemas there.

| Source | URL | Use for | Status |
|---|---|---|---|
| Realtime session types | `https://raw.githubusercontent.com/openai/openai-python/main/src/openai/types/beta/realtime/session.py` | TurnDetection fields, audio config, VAD params | **Working — use first** |
| Realtime session update event | `https://raw.githubusercontent.com/openai/openai-python/main/src/openai/types/beta/realtime/session_update_event.py` | Session update wire format | Working |
| Realtime incoming events | `https://raw.githubusercontent.com/openai/openai-python/main/src/openai/types/beta/realtime/` | All event types (list directory on GitHub) | Working |
| Realtime API guide | `https://developers.openai.com/api/docs/guides/realtime` | Conceptual guide, model cards, changelog, pricing | **Working** (re-verified 2026-07-27) |
| Models overview | `https://platform.openai.com/docs/models` | Model IDs, context windows | 403 — use the `developers.openai.com` model pages instead |
| Deprecations | `https://developers.openai.com/api/docs/deprecations` | Shutdown dates and replacements of models; the migration guides are linked below the tables | **Working** (fetched 2026-12-25) |
| Python SDK README | `https://raw.githubusercontent.com/openai/openai-python/main/README.md` | SDK usage patterns, client setup | Working |

### Anthropic / Claude

| Source | URL | Use for |
|---|---|---|
| Claude docs home | `https://platform.claude.com/docs/en/home` | Navigation starting point, all Claude docs |
| Models overview | `https://docs.anthropic.com/en/docs/about-claude/models/overview` | Model IDs, context windows, capabilities |
| Model deprecations | `https://platform.claude.com/docs/en/about-claude/model-deprecations` | Shutdown dates and replacements of models; the guides are linked in the text of each announcement |
| Tool use guide | `https://docs.anthropic.com/en/docs/build-with-claude/tool-use` | Function/tool calling format |
| Claude API reference | `https://docs.anthropic.com/en/api/messages` | Messages API schema |

---

## Lookup Process

### Step 0 — If the SDK is installed, read the PINNED source FIRST

The tables above point at the provider's **`main` branch**. That is the right source for "what does
this API do *now*", and the **wrong** source for "what does the code in this repo do" — the two
disagree exactly when it matters, and `main` always looks more capable.

Measured: a reconnect question was answered from `main`, where the realtime client carries
`max_retries`, `initial_delay`, `max_delay`, `on_reconnecting` and `max_queue_size`. The project
pinned an earlier version, and grepping the **installed** source for every one of those symbols
returned **nothing** — the entire reconnect layer post-dated the pin. A scenario's verdict turned on
that behaviour, and reading `main` would have documented a capability the deployed code does not
have.

So, before any `WebFetch`:

```bash
grep -n "version\|==" pyproject.toml | grep -i <package>     # what is pinned?
grep -rn "<symbol>" <venv>/lib/*/site-packages/<package>/    # does the PIN have it?
```

The pin is read wherever the project pins it; the two greps are the Python example.
The installed source is both **authoritative for this repo** and cheaper than a fetch. Use `main`
only when the package is not installed, or when the question really is about the current API.

**Cite the version in the evidence** — `provider-doc: <claim> in the pinned <package>==<version>` —
so the claim expires visibly on a bump, and name the bump as the invalidation trigger wherever the
claim is recorded. A provider citation with no version silently becomes false at the next upgrade,
and nothing will flag it.

### Step 1 — Identify the Question Type

Classify what needs to be looked up:

- **Model facts**: name, ID, context window, modality support → fetch **Models** page; whether a
  model exists is checked on **that model's own page**, never inferred from the index
- **API behavior**: events, parameters, session config → fetch the **Guide** page
- **SDK usage**: class names, method signatures → fetch the **SDK README**
- **Model migration** (a model is retired or replaced): in the **deprecations** page, first open the
  migration guide it links for the model (in the model's row, below the tables or in the text of the
  announcement) and quote its parameter checklist; then the new model's own
  page for limits and endpoints. A model page can be silent on the request parameters its model
  refuses: for one OpenAI model (2026-12-13), four readers of the model page, the deprecations page,
  other guides and the SDK types all answered "not stated" on `temperature`, and the rule to omit it
  stood only in the guide that the deprecations page links. Give every reader the links that page
  names, or have the reviewer follow them
- **Multiple aspects**: fetch 1–2 most relevant pages, not all of them

### Step 2 — Fetch the Source

Use `WebFetch` with the URL from the table above, and a prompt that asks for the exact text.

```
WebFetch(
  url="https://developers.openai.com/api/docs/guides/realtime",
  prompt="Quote verbatim, as numbered lines of under 120 characters each, every sentence that states <the fact>. If there is none, answer NOT ON THE PAGE.",
)
```

The fetch tool may cap each verbatim quote at about 125 characters and summarise the rest (observed
2026-11-12 and 2026-12-03), which is why the prompt asks for numbered lines of under 120 characters;
a quote that stops near that length before its sentence ends is cut, not the page's words.

If the fetched content is a navigation page (table of contents, no direct content),
follow one specific link from it that targets the actual answer.

Limit: fetch at most **2 pages** per question (3 for a model migration: the deprecations page, the
guide it links, the model's page). Do not crawl indefinitely.

> **A `WebSearch` result is a pointer to fetch, never a citable fact.** Its summarization step
> fabricates *specific-sounding claims*, not just numbers. Asked for OpenAI Realtime voice
> characteristics, WebSearch returned confident per-voice adjectives — "coral: warm and friendly",
> "sage: calm and thoughtful" — presented as if from OpenAI's docs. A direct `WebFetch` of the
> actual pages (`developers.openai.com/api/docs/guides/text-to-speech`,
> `.../realtime-conversations`) showed **none of that text exists anywhere on OpenAI's docs**: the
> real pages give zero textual voice-character description, only "for best quality use `marin` or
> `cedar`." The invention was the search tool's, not the underlying page's — and adjectives like
> those would have gone straight into a voice-selection recommendation.
>
> Using WebSearch to LOCATE a doc URL is legitimate. Citing its summarized content is not: always
> follow through with a `WebFetch` of the primary URL before using any characterization. This
> generalizes the uncited-number caution to ANY specific claim.

> **A `WebFetch` answer can be a model's summary of the page, not the page:** an index summary can
> say an item is missing when its own page exists, and a 404 speaks for that URL only. Never
> conclude that a model, parameter or page does not exist from a summarized fetch; fetch the item's
> own page or make a live API call, else use the Step 4 template and name the URLs read.

> **A long page can come back cut, and a summary of one drops or invents detail** (`WebFetch`,
> 2026-12-21: one page stopped at 100,000 of its 303,000 characters). Before you quote a figure from it,
> or say that something is not on it, save it (`curl -sSL -o <file> <url>`) and search the file, first
> for a phrase the fetch did return: tags can split a phrase, and a page that a script builds may hold
> none of its text. A quote taken from that file counts as fetched text in Step 3.

### Step 3 — Extract and Answer

From the fetched content:

1. Quote only text the fetch returned verbatim; label any paraphrase as one
2. State the source URL
3. Distinguish between what the docs say and any project-specific inference you make
4. If the docs don't answer the question clearly, say so — do not fall back to memory silently

### Step 4 — Flag If Documentation Is Unclear

If the fetched page does not contain a clear answer:

```
The official documentation at {URL} does not explicitly address this.
The closest relevant information is: {quote or summary}.
My interpretation: {inference}.
Recommend verifying directly in the OpenAI/Anthropic dashboard or by testing.
```

---

## Project-Specific AI Integration Points

When looking up information for a project, keep its AI integration points in mind.
Typical concerns to cross-reference (adapt the locations to the project's actual layout):

| Concern | Where in codebase | What to verify |
|---|---|---|
| Realtime model ID | AI provider config module (e.g., `core/ai/config/`) | Match the model ID string against the current docs |
| Session config params | Realtime session setup code (e.g., `core/streaming/session/`) | Turn detection fields, audio format fields |
| Realtime event types | The provider event router/dispatcher | Event names match current schema |
| Chat completions model | Chat/completions client code (e.g., `core/ai/chat/`) | Model ID, response format, tool use schema |
| Audio format | Audio handling code (e.g., `core/realtime/audio/`) | Sample rate, encoding (pcm16 vs others) |

After fetching docs, cross-reference any discovered differences against the codebase
and flag them to the user as potential update candidates.

---

## Output Format

When this skill drives an answer, present it as:

```
**Source:** {URL fetched}

{Direct quote or accurate paraphrase from the docs}

**Project impact:** {Any implication for the codebase, or "None identified"}
```

If the question required no lookup (purely internal project question), do not invoke
this skill and do not mention it.
