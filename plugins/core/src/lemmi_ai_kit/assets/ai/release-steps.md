# Release Steps

> What a release needs and no merge does: a setting that somebody sets by hand, a script over stored
> data, a queue that has to run empty first, the order of two services. The closing review of a task
> writes a step here when the task leaves one, and `release-readiness` reads the list first.
>
> **Owner:** {the one person, by name or role, who sees to it that the list is read before a release}
>
> **What belongs here:** only what no command can find out. What is merged and not released yet comes
> from git and is not listed. Name a setting or a key, never its value.
>
> **How it changes:** whoever leaves a step adds it, in the change that needs it. Whoever did a step
> takes it out and says so in the release's record. A step that waits for the next release stays.
>
> While the Steps section has no entry, nobody has written a step down. That is no proof that none is open.

## Steps

<!-- One block per step, in this shape. The block below only shows the shape; delete it.

### Set `MAIL_SENDER` in production

- **When:** before the release of the mail service
- **Look:** the settings page of the mail service: does the name stand there?
- **It stands there:** nothing to do. **It does not:** the owner of the mail service sets it, then releases
- **In the other order:** {only for an order of two releases: what a user meets when the second goes out first}
- **Reason:** {the task's slug or its pull request}
-->
