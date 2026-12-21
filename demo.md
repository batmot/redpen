# Try redpen on this page

This page is a redpen review. Highlight any passage to comment on it, pick answers in the questions, approve or reject the proposal, then click **Send**. Your agent replies in your threads and the page reloads by itself.

## How it works

```mermaid
flowchart LR
  A[The agent writes Markdown] --> B[redpen opens this page]
  B --> C[You answer and comment]
  C -->|Send| D[The agent reads your review]
  D -->|replies in your threads| B
```

Every click and comment is saved as you go, in a separate file, never in the document. Closing the tab loses nothing.

| What you do | What the agent gets |
| --- | --- |
| Highlight and comment | The exact passage and your comment |
| Pick an answer | The option you chose |
| Approve a proposal | Your decision, which it applies |

## Two questions

```question cache
How long should search results stay cached?
+ Five minutes
- One hour
- No cache

Five minutes absorbs repeated searches without showing stale results for long.
```

```question errors
Where should failed imports be reported?
- In the import screen only
+ In the import screen and by email
- By email only

Imports often run while nobody watches the screen.
```

## A proposal

```proposal rename
Rename the `items` table to `products`, since every item is a product.
```
