# ![redpen](docs/banner.webp)

Review your coding agent's plans in the browser instead of in the chat.

When the agent needs your opinion on something substantial (a plan, a spec, several decisions), it writes a Markdown page and opens it in your browser. You answer clickable questions, approve or reject proposals, read diagrams and comment on any highlighted passage. Click **Send** and the agent reads your review, replies in your threads and updates the page. It works with Claude Code and Codex.

![A redpen review: a diagram, an answered question and a comment thread](docs/screenshot.png)

## Install

You need Python 3.9 or later and a browser. There is nothing else to install: redpen is a skill made of four files.

For Claude Code:

```bash
git clone https://github.com/batmot/redpen ~/.claude/skills/redpen
```

For Codex:

```bash
git clone https://github.com/batmot/redpen ~/.codex/skills/redpen
```

To use it with both, clone it once and symlink the other folder to it. Update with `git pull` in that folder.

## Set it up in your flow

Installed as is, the agent opens redpen when you say "redpen", and sometimes by itself. To make it the default way your agent asks for your opinion, add this rule to your global instructions: `~/.claude/CLAUDE.md` for Claude Code, `~/.codex/AGENTS.md` for Codex.

```markdown
## Reviews: redpen

When you want my opinion on a document (a plan, a spec, a recap, a long explanation, several decisions), use the redpen skill instead of a long chat message. When I ask for a plan, write it as a Markdown file on disk, then review it with redpen.
```

Or let your agent do the setup. Paste this prompt in a new session:

```text
Set up the redpen skill in my workflow:

1. Add a "Reviews: redpen" rule to my global instructions (~/.claude/CLAUDE.md for Claude Code, ~/.codex/AGENTS.md for Codex), unless an equivalent rule is already there: when you want my opinion on a document (a plan, a spec, a recap, a long explanation, several decisions), use the redpen skill instead of a long chat message; when I ask for a plan, write it as a Markdown file on disk, then review it with redpen.
2. Read my other skills and list those that ask for my opinion: they grill me, present a plan or a spec, ask me to pick between options, or wait for my approval. For each one, propose the edit that makes it open its document with redpen: questions as `question` blocks, yes/no decisions as `proposal` blocks, and archiving the review once it is done. Show me each edit and apply only those I approve.
3. Open redpen's demo.md with redpen so I can check that the page opens.
```

## Use

Ask your agent to "redpen" something ("redpen this plan"). The agent also opens a review by itself when it waits for your opinion on something long.

To see the page without an agent, open the demo:

```bash
python3 ~/.claude/skills/redpen/redpen.py ~/.claude/skills/redpen/demo.md
```

The command waits until you click **Send** or **Finish**, then prints your review as JSON: that is what the agent reads.

When a review is done, the agent archives it (`redpen.py --archive <doc.md>`), so it leaves your list even if you only ever clicked **Send**. You can also archive one yourself from the sidebar.

`http://127.0.0.1:41000/` lists every review in progress, across all your agent sessions. On a review, the icon at the top left opens a sidebar with the same list, to switch between them.

When the agent runs in [Conductor](https://conductor.build), the header links back to its chat: **Open in Conductor** opens that session. In Control Room, the link only brings the app forward, since it cannot open a given thread.

When a table lacks room, hover it: the ‹ › button on its top right corner (Wide tables) lets tables grow to the width they need while the text keeps its reading width. The choice applies to every review; one where no table lacks room keeps the normal layout.

Documents can show images from your disk, by a path relative to the document or an absolute one: `![Login screen](screenshots/login.png)`. Click an image or a diagram to open it in a viewer: zoom with the wheel, the buttons or `+` `−` `0`, drag to move around, and press `F` or the corner button for full screen.

## How it works

- `SKILL.md` tells the agent how to write the page and how to answer your review: the `question`, `proposal` and `mermaid` blocks, and the state file's format.
- `redpen.py` runs a small server on `127.0.0.1:41000`, started by the first review. The agent's command registers the document and waits; it exits when you click **Send**, which hands control back to the agent.
- `page.html` renders the page. Every click and comment is saved as you go to `~/.cache/redpen/`, so closing the tab or the agent timing out loses nothing.
- `python3 redpen.py --stop` stops the server. The next review starts it again.

## Security

- The server listens on `127.0.0.1` only. It refuses requests whose `Host` is not `127.0.0.1:41000` and writes from any page but its own, so other websites cannot read or answer your reviews.
- Raw HTML in a document is sanitized before display, so a document quoting untrusted text cannot run code in the page.
- The server only serves image files (PNG, JPEG, GIF, WebP, AVIF, SVG) that a document links to, sandboxed so an SVG cannot run code in redpen's page.
- The page loads [marked](https://marked.js.org), [Mermaid](https://mermaid.js.org), [DOMPurify](https://github.com/cure53/DOMPurify) and [Panzoom](https://github.com/timmywil/panzoom) from esm.sh, at pinned versions, so it needs an internet connection.

## Limits

- Used on macOS with Claude Code, and with Codex running without its sandbox. The tests also pass on Linux; Windows is untested.
- The command needs network access to `127.0.0.1` and write access to `~/.cache/redpen`. If your agent's sandbox blocks them, `SKILL.md` tells it to ask you to run the command outside the sandbox.
- One port for all reviews: set `REDPEN_PORT` and `REDPEN_HOME` to run a separate instance.

## Develop

```bash
python3 test_redpen.py
```

The test runs the real server and command end to end, on port 41999. GitHub Actions runs it on every push and pull request, on Python 3.9 and the latest.

## License

MIT, see [LICENSE](LICENSE).
