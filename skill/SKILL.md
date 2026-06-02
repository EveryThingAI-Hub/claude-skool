---
name: claude-skool
description: Build your Skool.com community classroom from the CLI — list joined communities, list courses, create courses, create lessons, and update lesson bodies — all from natural conversation with Claude. Use whenever the user wants to publish, edit, or organize Skool classroom content, including phrases like "create a Skool lesson", "add a module to my course", "publish this guide to my community", "build out the classroom for [community]", "update the lesson on X", "write this into Skool", or "set up my Skool from CLI".
---

# claude-skool

The Skool web app has no public API and the official `skool-pp-cli` is read-only for classroom. This skill ships `skool.py` — a small CLI that talks to the same private endpoints the Skool web app uses, so Claude (and humans) can build out a Skool community classroom from the command line.

## What this skill can do

| Command | Purpose |
|---|---|
| `skool list-courses --community <slug>` | List all courses in a community |
| `skool list-lessons --course-id <id>` | Show the lesson tree inside a course |
| `skool create-course --community <slug> --title "..." [--md desc.md]` | Create a new course |
| `skool create-lesson --community <slug> --course-id <id> --title "..." --md body.md` | Create a new lesson under a course |
| `skool update-lesson --lesson-id <id> --expect-title "..." --md new_body.md` | Replace a lesson body (title-guarded) |
| `skool md-preview --md file.md` | Inspect the TipTap JSON markdown will convert to (no network call) |

## Safety model — do not weaken

- **Writes are dry-run by default.** Add `--confirm` to actually send.
- **No delete capability.** Delete from Skool's web UI by hand.
- **`update-lesson` requires `--expect-title`** matching the lesson's current title exactly. Refuses otherwise. This is the guard that prevents you from overwriting the wrong live lesson when a community has paying members.

Before any first write to a live member-facing course, prove it works on a throwaway course (`create-course --title "ZZ TEST"`), publish a lesson into it, verify in the Skool UI, then delete the throwaway by hand.

## Auth

`skool.py` reads the auth_token from any of these (first wins):
1. `SKOOL_TOKEN` env var
2. `~/.config/skool-pp-cli/config.toml` (set by `skool-pp-cli auth login --chrome`)
3. `~/.config/claude-skool/token` (one-line file)

If none exist, the tool prints clear instructions on how to grab the cookie from Chrome DevTools.

## How Claude should use this skill

1. **Always run a discovery command first** so you know which community and course you're targeting. Start with `skool list-courses --community <slug>` (the slug is the URL part: `skool.com/<slug>`), then `skool list-lessons --course-id <id>`. Confirm the parent IDs with the user before any write.
2. **Author the lesson body as a markdown file first**, then point `--md` at it. Don't try to inline complex content in a shell quote — newlines and backticks get mangled.
3. **Run the create or update WITHOUT `--confirm` first.** Show the user the dry-run output (request URL + body + safety check result), then add `--confirm` only after explicit go-ahead.
4. **First-ever write goes to a throwaway course**, not a live one. Create it with `create-course --title "ZZ TEST - Delete Me"`, write into it, verify in Skool, then move to the real target.
5. **After a successful create**, the API response includes the new id and slug — surface the `https://www.skool.com/<community>/classroom/<slug>` URL so the user can open it.

## Markdown support

The built-in converter handles, dependency-free:
- `# ## ###` headings
- Fenced code blocks
- `- item` and `1. item` lists
- `---` horizontal rules
- `> quote` blockquotes
- Inline `` `code` ``, `**bold**`, `[label](url)`

## API spec (for debugging)

| Action | HTTP |
|---|---|
| Resolve community slug → group_id | `GET https://api2.skool.com/groups/<slug>` |
| List courses in a community | `GET https://api2.skool.com/groups/<group_id>/courses` |
| Get course tree (modules + lessons) | `GET https://api2.skool.com/courses/<course_id>?withChildren=true` |
| Create course or lesson | `POST https://api2.skool.com/courses` (body needs `group_id`, `unit_type`, `state: 2`; lessons also need `parent_id` and `root_id`) |
| Update lesson | `PUT https://api2.skool.com/courses/<id>` (body `metadata.desc` as `[v2]<tiptap-json>`) |

Auth is **cookie**, not Bearer: `Cookie: auth_token=<jwt>`. Bearer returns 401.

## When this skill is the wrong tool

- Updating member roles, banning, approvals → use the official `skool-pp-cli` (`members ban`, `members approve`). This skill is classroom-only.
- Reading posts / leaderboard / digest → use `skool-pp-cli` for those.
- Uploading video files → not supported here; set `--video <existing-url>` (YouTube, Vimeo, etc.) instead.
