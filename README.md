# ![redpen](docs/banner.webp)

Review your coding agent's plans in the browser instead of in the chat.

When the agent needs your opinion on something substantial (a plan, a spec, several decisions), it writes a Markdown page and opens it in your browser. You answer clickable questions, approve or reject proposals, read diagrams and comment on any highlighted passage. Click **Send** and the agent reads your review, replies in your threads and updates the page. It works with Claude Code and Codex.

![A redpen review: a diagram, an answered question and a comment thread](docs/screenshot.png)

## Install and use with an LLM

Paste this in Claude Code or Codex:

```text
Install redpen, a skill to review your plans in my browser, and show it to me:

1. Clone https://github.com/batmot/redpen into your skills folder: ~/.claude/skills/redpen for Claude Code, ~/.codex/skills/redpen for Codex. If it is already there, run git pull in it instead. It needs Python 3.9 or later and nothing else.
2. Read its SKILL.md, then open its demo.md with redpen as SKILL.md says: this starts the server and opens the page. Give me the link and tell me to click Finish when I am done looking. It is only a demo: don't edit demo.md or apply its answers. Archive it afterwards.
3. Then ask me whether I want redpen in my workflow. If I say no, stop there. If I say yes:
   - Add this rule to my global instructions (~/.claude/CLAUDE.md for Claude Code, ~/.codex/AGENTS.md for Codex), unless an equivalent one is there: "When you want my opinion on a document (a plan, a spec, a recap, a long explanation, several decisions), use the redpen skill instead of a long chat message. When I ask for a plan, write it as a Markdown file on disk, then review it with redpen."
   - Read my other skills and find those that wait for my opinion: they question me, present a plan or a spec, or ask for my approval. Open a redpen review with one proposal per skill, showing the edit that makes it use redpen. Apply only the ones I approve.
```

**By hand:** clone the repository into the folder from step 1, and add the rule from step 3 if you want redpen by default. To use it with both agents, clone it once and symlink the other folder to it. Update with `git pull`.

## Use

Say "redpen this plan", or let the agent open a review when it needs your opinion.

- **Send** hands your review to the agent, which replies and updates the page. **Finish** closes it: the agent applies your answers without replying.
- Everything is saved as you go in `~/.cache/redpen/`, so closing the tab loses nothing.
- `http://127.0.0.1:41000/` lists every review in progress, across all your agent sessions. The sidebar shows the same list.
- Click an image or a diagram to zoom. Hover a table that lacks room to widen it with the ‹ › button.
- In [Conductor](https://conductor.build), the header links back to the agent's chat.

## Good to know

- **Local only.** The server listens on `127.0.0.1` and refuses other websites, so they cannot read or answer your reviews. The first review starts it; `python3 redpen.py --stop` stops it.
- **Safe with untrusted text.** Raw HTML in a document is sanitized. Only images the document links to are served, sandboxed.
- **Needs internet.** The page loads [marked](https://marked.js.org), [Mermaid](https://mermaid.js.org), [DOMPurify](https://github.com/cure53/DOMPurify) and [Panzoom](https://github.com/timmywil/panzoom) from esm.sh, at pinned versions.
- **Sandboxes.** The command needs access to `127.0.0.1` and `~/.cache/redpen`. If your agent's sandbox blocks them, it asks you to run the command outside it.
- **Platforms.** Used on macOS; the tests also pass on Linux; Windows is untested.
- **Separate instance.** Set `REDPEN_PORT` and `REDPEN_HOME`.

## Develop

```bash
python3 test_redpen.py
```

The test runs the real server and command end to end. `SKILL.md` is what the agent reads, `redpen.py` the server and command, `page.html` the page.

## License

MIT, see [LICENSE](LICENSE).
