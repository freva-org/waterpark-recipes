# Working with agents

A coding agent (a program that reads and changes files for you, such as Claude
Code, Codex, Cursor or GitHub Copilot) can write most of a recipe. This
repository is set up for that: the agent finds its instructions here, and the
checks catch the usual mistakes. **You stay responsible for what you submit**:
the licence, the units and the picture need your own eyes.

## What the agent reads

| File | What it says |
|---|---|
| `AGENTS.md` | the rules for agents: what to read, what never to do, when to ask a person |
| `CLAUDE.md` | points Claude Code to `AGENTS.md` |
| `.claude/skills/write-recipe` | step by step: write or change a recipe |
| `.claude/skills/run-recipe` | for the team: convert a recipe and check the result |
| `.claude/skills/catalogue` | for the team: how a store gets into the catalogue |
| `docs/` | the full reference; if the skills and `docs/` disagree, `docs/` is right |

You do not need to explain the recipe format to the agent. Point it at the
dataset.

## How to start

1. Open an issue for the dataset first (see [Adding a dataset](Adding-a-dataset)).
2. Clone the repository and start your agent in its folder.
3. Give it what only you know, in one message:

```text
Write a recipe for <dataset and version> (issue #<number>).
Provider page: <link>. Licence page: <link>.
Sample files: <one or two paths or URLs>.
Groups I want: hourly means and daily maxima of <variables>.
Follow the write-recipe skill. Stop and ask me if the licence is unclear.
```

4. Let it work through the steps of the skill. It looks at the sample files,
   fills `recipe.toml`, writes `files()` and `open_files()`, compares a few time
   steps with the source, and draws the picture.

The more real material you give it (sample files, the provider's pages, the
paper), the less it has to guess. An agent that cannot open a file should ask
you for one, not invent its contents.

## What you check yourself

Before you open the pull request, read these with your own eyes:

- [ ] **Licence:** open the link in `LICENSE-DATA.md`. Does the page really say
      that sharing converted data is allowed?
- [ ] **Citation and DOI:** copied from the provider, not made up?
- [ ] **Units and time stamps:** the numbers in the recipe's `README.md` (what
      the agent compared) look right to you?
- [ ] **Picture:** open `card.webp`. North up, coasts in place, values sensible?
- [ ] **No secrets:** no passwords, keys or paths in your home folder.
- [ ] `just check` passes.

Say in the pull request that an agent wrote the recipe and what you checked
yourself. The reviewers look at the same points.

## Good habits

- **One dataset per session.** Start a new session for the next one.
- **Ask for numbers.** "The units are fine" says nothing; "the global mean of tas
  is 287.6 K, the source says 287.6 K" does.
- **Let it stop.** If the agent wants to ask you something, answer it. Agents
  are told to ask when the licence is unclear, when no category fits, or when a
  change might alter published data.
- **Keep what it learned.** If the agent found something surprising about the
  data (a time shift, a wrong unit in the source), make sure it is in the
  recipe's `README.md`. The next person will need it.
- **Improve the instructions.** If the agent got something wrong because the
  instructions were unclear, fix `AGENTS.md`, a skill or `docs/` in a pull
  request. That helps every later contributor.

## What agents must not do

These are in `AGENTS.md`, and the checks enforce some of them:

- write to, or delete from, the hub or any bucket;
- set `published = true` or change a published store;
- invent a licence, citation, DOI or unit;
- loosen a check or add a recipe to the `legacy` list to make it pass.

## For the team: agents that run conversions

The `run-recipe` skill covers the test ladder (two days, one month, then the
full run), the size and time estimates, and the checks of a finished store. An
agent running conversions should report numbers for what it checked, and what it
did not test. It must never overwrite or delete a store without asking.
Long runs need someone, or a scheduled job, to look at them regularly: jobs stop
at time limits and need a restart.
