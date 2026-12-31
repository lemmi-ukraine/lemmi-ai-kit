# A site that is closed to an agent's web tools, 2026-12-30

The question was whether a large discussion site can be a source for a research run at all, or only when a person
pastes the page. Looked at in one Claude Code session on Windows (client 2.1.358).

**reddit.com is closed to both web tools.**

| Tried | Answer |
|---|---|
| `WebFetch` on two addresses of the site | refused: the client says that it is unable to fetch from that host |
| `WebSearch` limited to the site | error 400: the site is not accessible to the tool's user agent |
| The same search without the limit | 17 results, none of them from the site |
| Control: `WebFetch` on the front page of another discussion site, Hacker News | the page's text |

The refusal of the fetch comes before any request to the site: the client looks the name up first. Its documentation
describes the message (<https://code.claude.com/docs/en/errors.md#claude-code-is-unable-to-fetch-from-a-host>).

**What follows for a research run:** the source planner (Step 2) plans another source for such a site or asks the
person to paste the page.

## Where this stops

One site, one day, one client. Another host's tools, a browser or an API with a key were not tried, and no other site
was looked at. A site's owner can open or close it at any time, so try one address again before you plan around this
record.
