# GenAI rules

AI tools are allowed in this project, but we must note how we use them while we work, not afterwards.
Last time the feedback was that the docs read like AI explaining our project. This time it has to be us.

## The rules

1. **Log as you go.** Each time AI helps in a way that matters (code, an idea, a bug fix, an explanation), add one entry to your own log in `docs/logs/<name>.md`. Autocomplete and typo fixes don't count.
2. **Say what you changed.** A log entry says what you asked, what you kept, what you changed or threw away, and why.
3. **Only commit what you can explain.** At the oral defense each of us has to walk through our own code without AI. If you can't explain a line, don't commit it.
4. **We write the report ourselves.** AI may check spelling and grammar. It does not write the text, the reasoning or the conclusions.
5. **No secrets in AI tools.** Never paste API keys (Groq, etc.) or `.env` into a chat. Keys stay in `.env`, and `.env` stays out of git.
6. **Decisions go in the decision log.** If a choice affects someone else's part, or we'd have to defend it, it goes in `docs/decisions.md` with the why.

## Where things go

- `docs/logs/<name>.md` → your own work, your decisions inside your part, your AI use.
- `docs/decisions.md` → team decisions: interfaces, tools, scope.
- Pull requests → the checklist asks whether AI was used and whether it's logged.
