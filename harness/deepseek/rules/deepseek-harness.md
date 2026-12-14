# DeepSeek Harness Surfaces

How this harness is wired for DeepSeek Harness (`dsh`). Claude Code reads
`.claude/`; `dsh` reads `AGENTS.md` plus `.agents/`. Same rules, different
loader.

## What dsh loads by itself

| Surface | Path | Loaded how |
|---|---|---|
| Project instructions | `AGENTS.md` (repo root, and any nested directory) | Injected automatically at session start; nested files are added when a `read`/`write`/`edit` touches that directory |
| User instructions | `$DSH_HOME/AGENTS.md` (default `~/.dsh/AGENTS.md`) | Injected before project instructions |
| Skills | `.agents/skills/<name>/SKILL.md` | Discovered by the local skill provider (`project-agents` root) |

Everything else in `.agents/` — rules, hooks, agents, bin — is loaded only
because `AGENTS.md` points at it or a skill reads it.

## Skills

- One directory per skill: `.agents/skills/<name>/SKILL.md`. Nested
  `**/SKILL.md` is **not** discovered — a skill directory is exactly one level
  under `.agents/skills/`.
- `name` must be kebab-case (`^[a-z0-9]+(-[a-z0-9]+)*$`) and match the
  directory name. `name` and `description` are required; a file missing either
  is skipped with a warning and the skill silently disappears from the catalog.
- Optional frontmatter: `whenToUse` (camelCase — extra routing guidance),
  `disable-model-invocation: true` (hide from the model catalog, keep the slash
  command), `user-invocable: false` (model-only). Both default to `true`.
- Invocation: the user runs `/<skill-name>`; the model calls the `skill` tool
  with `{ name }`. Reference files (`EXAMPLES.md`, `CHECKLIST.md`, `scripts/`)
  are resolved relative to the skill directory when the body links to them —
  they are not preloaded, so link them explicitly.
- Rank order matters when the same skill name exists twice:
  `.dsh/skills` (project) beats `.agents/skills` (project) beats
  `~/.dsh/skills` beats `~/.agents/skills`.

## Hooks

`dsh` has no hook config of its own. It runs the Claude Code hook dialect
through the `dsh-hooks-claude-code` bridge, pointed at `.agents/hooks.json`:

```yaml
- dsh-hooks-claude-code:
    configPath: ./.agents/hooks.json
    pluginRoot: ./.agents
    projectDir: .
```

Copy that block into the repo's `*.cordis.yml` composition (the installed
`.agents/hooks.cordis.yml` holds a ready-made copy). Until it is composed, the
hooks in `.agents/hooks/` never fire — the guard rails (protected-branch push
block, secret scan, branch/commit validation, lint on write) are **off**.

Supported events: `SessionStart`, `UserPromptSubmit`, `PreToolUse`,
`PostToolUse`, `Stop`, `SubagentStart`, `SubagentStop`. Only shell-form
(`type: "command"`) hooks run; anything else is parsed and skipped.

## Agents

`.agents/agents/*.md` are delegation personas, not a dsh discovery surface —
`dsh` resolves subagents through composed providers, not markdown files. A
skill that says "use the reviewer agent" means: read
`.agents/agents/reviewer.md` and follow it, in this session or in a delegated
child.

## Don't

- Don't put a skill at `.agents/skills/<group>/<name>/SKILL.md` — it will not
  be found.
- Don't rename a skill directory without updating `name:` in its frontmatter —
  a mismatch drops the skill from the catalog with only a log warning.
- Don't install the `codex` and `deepseek` targets into the same repo: both own
  `AGENTS.md` and `.agents/skills/`, with different rule paths baked into the
  skill bodies.
