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
| Realtime session types, current interface | `https://raw.githubusercontent.com/openai/openai-python/main/src/openai/types/realtime/realtime_session_create_request.py` | Session fields; audio and turn detection in the `realtime_audio_*` files beside it | **Working — use first** (2026-12-30) |
| Realtime session update event | `https://raw.githubusercontent.com/openai/openai-python/main/src/openai/types/realtime/session_update_event.py` | Session update wire format | Working (2026-12-30) |
| Realtime events | `https://github.com/openai/openai-python/tree/main/src/openai/types/realtime` | The list of all event types; take the raw address for one file | Working (2026-12-30) |
| Realtime types, older beta interface | `https://github.com/openai/openai-python/tree/main/src/openai/types/beta/realtime` | Only for a project that still speaks it: see below the table; take the raw address for one file | Working (2026-12-30) |
| Realtime API guide | `https://developers.openai.com/api/docs/guides/realtime` | Conceptual guide, model cards, changelog, pricing | **Working** (re-verified 2026-07-27) |
| Models overview | `https://developers.openai.com/api/docs/models` | Model IDs, context windows | Working (2026-12-30) |
| Deprecations | `https://developers.openai.com/api/docs/deprecations` | Shutdown dates and replacements of models; the migration guides are linked below the tables | **Working** (fetched 2026-12-25) |
| Python SDK README | `https://raw.githubusercontent.com/openai/openai-python/main/README.md` | SDK usage patterns, client setup | Working |

**Two generations of the realtime interface stand in that repository, and they name the same things
differently.** Find out which one the project speaks before you open a type file: the header
`OpenAI-Beta: realtime=v1` or an import from `types.beta.realtime` means the older one, `session.type`
and `session.audio` in what it sends mean the current one. The realtime guide lists the differences
under "Beta to GA migration" (read 2026-12-30). A handler registered for an event name of the other
generation never fires and reports nothing, and a stand-in accepts any shape, so a test looks at
what is sent.

### Anthropic / Claude

| Source | URL | Use for | Status |
|---|---|---|---|
| Claude docs home | `https://platform.claude.com/docs/en/home` | Navigation starting point, all Claude docs | Working (2026-12-30) |
| Models overview | `https://platform.claude.com/docs/en/models/overview` | Model IDs, context windows, capabilities | Working (2026-12-30) |
| Model deprecations | `https://platform.claude.com/docs/en/about-claude/model-deprecations` | Shutdown dates and replacements of models; the guides are linked in the text of each announcement | Working (2026-12-30) |
| Tool use guide | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview` | Function/tool calling format | Working (2026-12-30) |
| Claude API reference | `https://platform.claude.com/docs/en/api/messages` | Messages API schema | Working (2026-12-30) |

---

## Lookup Process

### Step 0 — If the SDK is installed, read the PINNED source FIRST

The tables above point at the provider's **`main` branch**. That is the right source for "what does
this API do *now*", and the **wrong** source for "what does the code in this repo do" — the two
disagree exactly when it matters, and `main` always looks more capable.

Measured: a reconnect question was answered from `main`, whose realtime client carries
`max_retries`, `on_reconnecting` and three more such names. The version that the project pinned
holds **none** of them: the entire reconnect layer came later, and a scenario's verdict turned on it.

So, before any `WebFetch`:

```bash
grep -n "version\|==" pyproject.toml | grep -i <package>     # what is pinned?
grep -rn "<symbol>" <venv>/lib/*/site-packages/<package>/    # does the PIN have it?
```

The pin is read wherever the project pins it; the two greps are the Python example.

**No hit is not yet "the pinned version cannot do it".** Search the same way for a name that must be there: no hit for
it either, or `No such file or directory`, means that the search failed (on Windows a virtual environment keeps its
packages in `<venv>/Lib/site-packages/`). Where a design depends on the answer and no line of the installed source
settles it, try the call on the installed version, on made-up data; a call that costs money or reaches others waits for
the person's yes. A trial speaks for the call you made and not for the package: before you write "cannot", look once in
its own help or signature for another call, and name the one you tried. One that fails for want of an import, a sign-in
or a right says nothing, unless the same call works without the part in doubt. Where one that ran and the provider's page
differ, the trial is right for this project: give both.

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
- **Model migration** (a model is retired or replaced): from the **deprecations** page, open the
  migration guide it links for this model (in the model's row, under the tables or inside the
  announcement), quote that guide's parameter list, then read the replacement's own page for its
  limits and endpoints. A model page can be silent on the request parameters its model
  refuses: for one OpenAI model (2026-12-13), four readers of the model page, the deprecations page,
  other guides and the SDK types all answered "not stated" on `temperature`, and the rule to omit it
  stood only in the guide that the deprecations page links. So each reader gets that page's links,
  or the reviewer follows them.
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
guide it links, the model's page). Do not crawl indefinitely. When a search offers only other
people's pages, read the vendor's own list of its pages (`llms.txt` at the top of its documentation
site, where it has one) and pick the page there; that list does not count towards the limit.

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
> or say that something is not on it, read on with the tool's `offset` where the answer names a part
> that was not read, or save it (`curl -sSL -o <file> <url>`) and search the file, first
> for a phrase the fetch did return: tags can split a phrase, and a page that a script builds may hold
> none of its text. Try the address with `.md` at its end first: both providers above serve the plain
> text there (2026-12-30: one page, 15 KB in place of 676 KB of HTML). A quote taken from that file counts as fetched text in Step 3.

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
| Chat completions call | Chat/completions client code (e.g., `core/ai/chat/`) | Response format, tool use schema; the model ID stands in the settings |
| Audio format | Audio handling code (e.g., `core/realtime/audio/`) | Sample rate, encoding (pcm16 vs others) |

After fetching docs, cross-reference any discovered differences against the codebase
and flag them to the user as potential update candidates.

**Model ids and the order of the providers stand in the settings alone,** never as a literal, a list
or a test on the name in client code, or a retired model is a code change in several places. Beside
each id stand the day its provider switches it off, the replacement it names and the day you read
both; look at that date before each release. In one project the notice came six months ahead, and
the first sign was a failed request on the day after.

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
