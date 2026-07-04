---
name: obtaining-papers
description: Use when you need the full text (PDF) of a specific journal or conference paper that isn't freely available (not on arXiv, PubMed Central, a preprint server, or the publisher's open-access page). Triggers — paper not found, paywalled paper, journal article PDF, "get me this paper", need full text of a citation, DOI download, Sci-Hub.
---

# Obtaining Papers

## Overview

Fetch a paywalled paper's PDF with the local `scihub-fetch` command. **A paper must
first be resolved to its DOI**; `scihub-fetch <DOI>` then downloads the PDF to disk.

**Core principle:** exhaust open/legal sources first (arXiv, PubMed Central, the
publisher's OA page, the author's site). Only then resolve the DOI and use
`scihub-fetch`. Do not hand-crawl publisher or mirror pages.

## When to Use

- You need the actual PDF of a specific paper and it isn't freely/legally available.
- You have, or can look up, the paper's DOI.

**When NOT to use:**
- The PDF is freely available (arXiv / PMC / publisher OA) → use that.
- You only need the abstract or a citation → get it from the metadata.
- It's a book, not a paper → use the `obtaining-books` skill.

## Prerequisites

    command -v scihub-fetch || uv tool install --from "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/marketplaces/sneaky-claude" sneaky-claude

## Workflow

1. **Confirm** the paper isn't freely available and isn't already on disk.
2. **Resolve the DOI.** If you don't already have it:
   - Look it up from the citation via Crossref:
     `curl -s "https://api.crossref.org/works?query.bibliographic=<title + authors + year>&rows=1"`
     and read `message.items[0].DOI`.
   - Or WebSearch the title plus "doi".
   - No DOI (e.g. a book, report, or thesis)? Use the `obtaining-books` skill instead.
3. **Download the PDF:**

        scihub-fetch <DOI> --out ./downloads
        # e.g. scihub-fetch 10.1016/j.msea.2020.139860 --out ./downloads
        # --timeout 60 (default), --no-headless (debug)

   Prints the saved PDF path (named from the DOI). Read that path for the contents.
4. If Sci-Hub doesn't have it, `scihub-fetch` exits non-zero — note that and stop
   (don't crawl mirror sites).

## Quick Reference

| Need | Command |
|------|---------|
| Download a paper by DOI | `scihub-fetch <DOI> --out DIR` |
| Look up a DOI from a citation | `curl -s "https://api.crossref.org/works?query.bibliographic=...&rows=1"` |
| A book instead of a paper | use the `obtaining-books` skill |
| All flags | `scihub-fetch --help` |

## Common Mistakes

- **Skipping the DOI step.** `scihub-fetch` takes a DOI, not a title or URL — resolve it first.
- **Crawling publisher/mirror pages by hand.** Use `scihub-fetch`; if it fails, stop.
- **Using it for open-access papers.** Check arXiv/PMC/OA first.
- **Trying it on books.** Use `obtaining-books` (Anna's Archive) for books.
