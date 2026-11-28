# README Reality Check

A Claude skill that checks your README against your actual code and tells you, line by line, what a new visitor would find untrue or broken.

READMEs drift: features that were never finished, a setup command that was renamed, an env var nobody documented, a license that doesn't match. This skill finds them before your users do.

## What it does

- Marks every README claim as `true`, `partly`, `planned`, `not found` or `unproven`, with `file:line` evidence
- Finds broken local links and images, and setup commands that point to scripts the project doesn't have
- Lists env vars the code reads but the README never mentions (names only, never values)
- Flags license mismatches and CLI commands the README never mentions
- Writes a report with exact text replacements to `readme-check/README-REPORT.md`
- Never edits your README unless you ask

## Install

Copy the `readme-reality-check/` folder into your skills folder:

```
git clone https://github.com/Prohaam/readme-reality-check
cp -r readme-reality-check/readme-reality-check ~/.claude/skills/
```

Or zip the `readme-reality-check/` folder and upload it in Claude under Settings > Capabilities > Skills.

## Use

Open your project and ask:

> Is my README accurate? I'm open-sourcing this next week.

Example reply:

> **FIX FIRST**: 9 claims checked: 2 true, 1 partly, 2 planned, 3 not found, 1 unproven. 6 setup issues.
>
> - `npm run seed` in Getting started fails: package.json has no `seed` script.
> - "Trusted by 2,000+ freelancers": no source. Remove it or link the source.
> - The code reads `SUPABASE_URL`, but the README tells people to set `DATABASE_URL`.

You can also run the mechanical checks yourself:

```
python3 readme-reality-check/scripts/check_readme.py path/to/project
python3 readme-reality-check/scripts/scan_repo.py path/to/project
```

## Requirements

Python 3 and an agent that can read project files (Claude Code, Claude with code execution, Cursor, Codex CLI). No packages to install.

## Privacy

The scripts are read-only and never use the network. They never open `.env` files (only `.env.example`-style templates) and blank out anything that looks like a key before storing text.

## Limitations

- Web links are not checked (no network).
- It can't run your app, so `true` means the code is there and wired up, not that it was executed.
- Very large repos are scanned up to 4,000 code files; the report says when results come from a partial scan.

## More tools

More skills that check their own claims: [portfolio](https://github.com/Prohaam/portfolio).

## License

MIT
