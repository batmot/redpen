---
name: redpen
description: Open a Markdown document as an interactive review page in the user's browser, where they answer clickable questions, approve proposals, read diagrams and comment on highlighted passages, then hand it back. Use whenever you wait for the user's opinion on something substantial (a spec or plan recap, a grilling session, a long explanation, several decisions), or when the user says "redpen".
---

# redpen

The user reads visuals and structure far better than raw text. Put what needs their opinion in one page instead of a long chat message.

## Write the document

Write Markdown in the language of the conversation; the page's own interface is in English. Keep it short, lead with a diagram when something has moving parts, and use these fenced blocks:

````markdown
```mermaid
flowchart LR
  A[Spec] --> B[Plan]
```

```question storage
Where should the drafts live?
+ In the database: one row per draft
- In object storage
- On disk

Recommended because the drafts are small and already joined to studies.
```

```proposal rename-column
Rename `drafts.body` to `drafts.markdown`.
```
````

- `question <id>`: the prompt, then one line per option. `+ ` marks the recommended option and `- ` the others; lines after the options explain the recommendation. The user picks one option and can discuss it in a thread under the card.
- `proposal <id>`: a change you want to make. The user approves or rejects it and can discuss it in a thread under the card.
- Ids are short, unique and stable across rounds: answers and decisions are keyed by them.
- Images: link files on disk by a path relative to the document or an absolute one, `![Login screen](screenshots/login.png)`, rather than embedding them as data URIs. The user can click an image or a diagram to zoom into it.
- Front matter `steps: A, B, C` (first lines, between `---`) shows those steps in the header with the first one current, and renames **Finish** to `Start <b>`; **Send** stays the main button.

Save the document where it belongs: the plan or spec file, otherwise a scratch folder the repository ignores (such as `.context/redpen/<slug>.md`), so the review never lands in a commit.

## Open the page

Run `redpen.py` from this skill's directory (the folder holding this file) and wait for it to exit:

```bash
python3 -I <skill-dir>/redpen.py /absolute/path/to/doc.md
```

- In Claude Code, use the Bash tool with `run_in_background: true` and `timeout: 7200000`.
- With any other agent, if your tool stops waiting before the command exits, run the same command again: it waits on the same review and never resets it.
- The command starts a server on `127.0.0.1` and writes under `~/.cache/redpen`. If a sandbox blocks either, ask to run it outside the sandbox.

The first line prints the URL; give it to the user. The command opens a tab and waits; the page saves every click and comment as it happens. The command exits when the user clicks **Send** (prints `REVIEW_SUBMITTED`) or **Finish** (prints `REVIEW_FINAL`), followed by the state file's path and its JSON. Its exit is your signal to resume. If the user archives the review instead, it prints `REVIEW_ARCHIVED`: drop the review and don't reopen it unless asked.

After two hours without a click the command is killed. The page stays up and keeps the user's answers, so say so and run the same command again when the user asks: if they clicked Send in the meantime, it prints their review at once.

The pages come from one background server, started by the first command. `http://127.0.0.1:41000/` lists every review in progress, across sessions; `redpen.py --stop` stops the server.

## Read the review

The state file holds:

- `threads[]`: `anchor` (`quote`, `prefix`, `suffix`, or `null` for a general comment), `card` (the question or proposal id for a thread under that card), `messages[]` of `{by: "user"|"agent", text}`, `resolved`.
- `answers{id}`: `{choice}`; `choice` is the option text without its marker.
- `decisions{id}`: `"approved"`, `"rejected"` or `null`.
- `folded{id}`: questions and proposals shown collapsed as resolved.

## Answer a round (`REVIEW_SUBMITTED`)

Only edit the state file after the command has exited; while it waits, the page overwrites the file.

1. Reply in every thread whose last message is the user's: append `{"by": "agent", "text": "<markdown>"}`. Reply in the thread, not in chat. To raise a point on a passage yourself, add a thread whose `anchor.quote` is exact text from the rendered page.
2. Apply each approved proposal to its real target, and edit the document: settle answered questions, add follow-up questions or proposals, update diagrams.
3. Set `folded[id] = true` for every question or proposal the answers settled. The user never folds them; you do.
4. Save the state file and run the same command again. The open tab reloads itself with your replies marked new. Tell the user in one or two lines what you did.

Users often click Send when they mean Finish. If the round leaves nothing open (every question answered, every proposal decided, no thread asks you something, and you have no follow-up to add), treat it as `REVIEW_FINAL` instead of relaunching.

## Close (`REVIEW_FINAL`)

Apply the answers and approved proposals without replying in the threads or relaunching, then summarize the outcome in chat.

## Archive a finished review

When a review has nothing left for the user, take it off their list yourself:

```bash
python3 -I <skill-dir>/redpen.py --archive /absolute/path/to/doc.md
```

Archive after closing a review, and before moving on to a next step that uses another document (from a grilling to its spec, for example). Never archive while the user still has something to do on the page. Say it in one line, for example: "Done, I archived the review; on to the spec."
