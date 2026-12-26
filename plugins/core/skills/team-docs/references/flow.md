# <How something runs, as a sentence>

- Owner: <login>
- Version: <today>
- As of: <service> <commit> <folder>, <folder>; <service> not checked

<Two sentences: what comes out at the end, and which service decides.>

```mermaid
sequenceDiagram
    participant <service>
    participant <other service>
    <service>->><other service>: <call, named as in the code>
```

| Step | What happens | When it fails | Where |
|---|---|---|---|
| 1 | <what> | <what the caller or the user gets> | `<service>` `<path or symbol>` |

## Changes

- <today>, <login>: first version, because <why the team needs it>
