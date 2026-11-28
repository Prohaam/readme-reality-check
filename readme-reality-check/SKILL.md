---
name: readme-reality-check
description: Checks a project's README against its actual code and reports what is true, what isn't built, and what would break for a new user - features with no code behind them, TODO features presented as done, unproven claims like user counts, broken links and images, setup commands that don't exist, environment variables the code needs but the README never mentions, and license mismatches. Writes a report with exact fixes and never edits the README unless asked. Use when the user asks to check, review or audit a README, asks whether it is accurate or up to date, or is about to publish, open-source or launch a repo. Do not use for writing a README from scratch, for changelogs or docs sites, or for reviewing code quality.
---

# README Reality Check

A README is the first thing people read and the last thing anyone updates. This skill compares it with the code and tells the user, line by line, what a new visitor would find to be untrue or broken.

In the commands below, `SKILL_DIR` is the folder this SKILL.md is in and `PROJECT` is the project root. Use `python3` (or `python` if that's what the system has). The scripts never change project files, never open real `.env` files (only `.env.example`-style templates) and never use the network.

## Step 1: Run the mechanical checks

```
python3 SKILL_DIR/scripts/check_readme.py PROJECT
```

It reports broken local links and images, run commands that point to scripts, modules or CLI commands the project doesn't have, CLI commands the README never mentions, environment variables the code reads but the README doesn't document (and the reverse), and license mismatches. It also lists the README's feature claims, its intro sentence and the TODO lines in the code.

**Every script line is a lead, not a finding.** Before reporting one, open the file it names (package.json, the workspace package, LICENSE, the code line) and confirm it. Drop anything you can't confirm. If it prints a WARNING that the scan was truncated, write "not found in the files checked" instead of "missing".

For more detail on the project (routes, pages, stack), run:

```
python3 SKILL_DIR/scripts/scan_repo.py PROJECT
```

No Python available? Do the same checks by reading the README, the manifest (`package.json`, `pyproject.toml`...) and the main source files.

## Step 2: Verify every claim by reading code

Go through every claim in the README, not only the feature list: the intro sentence, badges, "why" sections, comparisons, numbers. For each one, open the files that would implement it and decide:

| Status | Meaning |
|---|---|
| `true` | You read code that does it. Give `file:line` and a few words on the logic that performs it. A route, button, function name or stub alone is `partly` at most. |
| `partly` | It exists but does less than the README says (e.g. "export to PDF" renders an empty page, "supports S3 and GCS" only has S3). Say exactly what's missing. |
| `planned` | Only a TODO, stub, `NotImplementedError` or commented-out code. |
| `not found` | No code for it after a real search (file names, routes, function names, dependencies). |
| `unproven` | A claim code can't prove: user counts, stars, "fast", "secure", "trusted by", benchmarks, testimonials. |

Rules:
- Search before you say `not found`: grep for the feature's key words, check routes, pages, CLI commands and dependencies. If the repo is large and you checked only part of it, say `not found in the files checked` and name the folders you checked.
- Never mark something `true` because the README, a comment or a file name says so. Only working code counts.
- Be specific: "`src/lib/pdf.tsx` renders only the title; line items and totals aren't drawn" beats "PDF export is incomplete".

## Step 3: Write the report

Write `readme-check/README-REPORT.md` in the project:

```markdown
# README reality check: {project}
**Verdict:** READY | FIX FIRST ({n} issues a new user would hit)

## Claims
| # | README says | Status | Evidence | Fix |
|---|---|---|---|---|

## Will break for a new user
(broken links, missing scripts, undocumented env vars, wrong license: one line each, with the exact fix)

## Missing from the README
(things the code does or needs that the README doesn't mention: commands, env vars, requirements)

## Suggested edits
(exact replacements: "Replace `...` with `...`" or "Delete the line `...`", in README order)
```

Verdict: `FIX FIRST` if anything in "Will break for a new user" exists, or any claim is `not found` or `unproven`, or a `planned` item is listed as a current feature. A `planned` item already under a Roadmap or "Coming soon" heading doesn't count. Otherwise `READY`.

Suggested edits must be exact text the user can apply. For `planned` features, suggest moving them under a "Roadmap" or "Coming next" heading rather than deleting them. For `unproven` claims, suggest removing them or adding the source.

**Only if the user asks**, apply the edits to the README itself. Otherwise leave the README untouched.

## Step 4: Reply

Keep it short, in this order:
1. The verdict and the counts: claims checked, true, partly, planned, not found, unproven.
2. The 3 most important fixes, one line each (what a new visitor would hit first).
3. "Full report: `readme-check/README-REPORT.md`. Want me to apply the suggested edits?"
4. Mention that `readme-check/` is safe to delete or add to `.gitignore`.
5. Only if the user says they are launching or announcing the project: one line that the verified features from this report are a good basis for launch copy.

## Example

User: "Is my README accurate? I'm open-sourcing this next week."

Reply:
> **FIX FIRST**: 9 claims checked: 2 true, 1 partly, 2 planned, 3 not found, 1 unproven. 6 setup issues.
>
> Most important:
> - `npm run seed` in Getting started fails: package.json has no `seed` script.
> - "Trusted by 2,000+ freelancers": no source. Remove it or link the source.
> - The code reads `SUPABASE_URL` and `SUPABASE_ANON_KEY`, but the README tells people to set `DATABASE_URL`, which the code never reads.
>
> Full report: `readme-check/README-REPORT.md` (safe to delete or add to `.gitignore`). Want me to apply the suggested edits?

---
About: readme-reality-check v1.0 by Proham.
