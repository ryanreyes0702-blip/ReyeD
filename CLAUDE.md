# CLAUDE.md

This file provides guidance for AI assistants (Claude Code and others) working in this repository.

---

## Repository Overview

**Repository**: `ryanreyes0702-blip/ReyeD`
**Status**: Initialized — project structure and tech stack to be established.

This document will be updated as the codebase evolves. Until a tech stack is chosen and initial code is committed, this file captures conventions and workflows that apply from the start.

---

## Development Branch

All development happens on feature branches. The naming convention is:

```
claude/<description>-<ID>
```

- Never push directly to `main` or `master` without an explicit PR review.
- Always open a pull request for changes targeting the default branch.

---

## Git Workflow

1. **Branch** off of the default branch for each task.
2. **Commit** small, focused changes with descriptive messages.
3. **Push** to the remote with: `git push -u origin <branch-name>`
4. **Open a PR** only when explicitly requested by the user.

### Commit Message Style

Use short, imperative subject lines (≤72 characters):

```
Add user authentication module
Fix null pointer in payment handler
Refactor database connection pooling
```

Avoid vague messages like `fix stuff` or `updates`.

---

## AI Assistant Instructions

### General Principles

- **Read before editing**: Always read a file with the `Read` tool before modifying it.
- **Minimal changes**: Only change what is necessary to fulfill the request. Do not refactor, add comments, or clean up surrounding code unless asked.
- **No speculative features**: Do not add error handling, logging, or abstractions for hypothetical future requirements.
- **No new files unless necessary**: Prefer editing existing files. Do not create helpers or utilities for one-off operations.
- **Security first**: Never introduce command injection, SQL injection, XSS, or other OWASP Top 10 vulnerabilities.

### Confirmation Required Before

- Deleting files or branches
- Force-pushing or resetting git history
- Running destructive database operations
- Pushing to shared/remote branches
- Creating pull requests (only when explicitly asked)

### Searching the Codebase

- Use `Glob` to find files by pattern (not `find` or `ls`).
- Use `Grep` to search file contents (not `grep` or `rg`).
- Use `Read` to open files (not `cat`, `head`, or `tail`).
- Use `Agent` with `subagent_type=Explore` for broader, multi-step codebase research.

---

## Testing

> To be filled in once a test framework is selected.

Until then:
- All new functionality should be accompanied by tests.
- Tests must pass before code is considered complete.
- Do not skip or disable tests to make a build pass.

---

## Code Style

> To be filled in once a language and linter are chosen.

Until then, follow these language-agnostic conventions:
- Use consistent indentation (spaces vs. tabs per the project's `.editorconfig` or linter config).
- Keep functions small and focused on a single responsibility.
- Name variables and functions descriptively.
- Avoid magic numbers — use named constants.

---

## Environment & Configuration

- Do not commit secrets, credentials, or API keys.
- Use `.env` files for local environment variables; add `.env` to `.gitignore`.
- Environment-specific configuration belongs in environment variables, not hardcoded values.

---

## Updating This File

This file should be updated whenever:
- A new tech stack, framework, or tool is adopted.
- New development workflows or conventions are established.
- Project structure changes significantly.
- Test or build commands change.

Keep it accurate and concise — it is the primary onboarding document for AI assistants.
