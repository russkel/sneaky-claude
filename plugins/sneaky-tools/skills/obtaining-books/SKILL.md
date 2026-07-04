---
name: obtaining-books
description: Use when you need the full text of a specific book (a downloadable ebook file — PDF/EPUB/DjVu) and it is NOT available from open or legal sources you have already checked (Project Gutenberg, Internet Archive / Open Library, arXiv, publisher open access, Google Books). Also for a paywalled journal paper when you have its DOI. Triggers — book/ebook not found, full text unavailable, out-of-print, paywalled, access-restricted, "buy it / interlibrary loan" is the only option, downloading a mirror keeps returning HTML/403/timeouts.
---

# Obtaining Books

## Overview

Two local CLI tools on this machine fetch documents that open/legal collections don't have:

- **`annas-archive-fetch`** — books (searches Anna's Archive; downloads via IPFS, with an automatic no-waitlist slow-partner fallback).
- **`scihub-fetch`** — journal papers by DOI.

**Core principle:** exhaust open/legal sources first. Once you've confirmed the book isn't there, **do not hand-crawl random PDF-mirror sites** (they return HTML, 403s, and timeouts and waste effort) — go straight to `annas-archive-fetch`, which resolves proper IPFS sources for you.

## When to Use

- You need an actual ebook file of a specific title and it's not on Project Gutenberg, Internet Archive/Open Library, arXiv, publisher OA, or Google Books.
- The only "sources" left are paywalled (Wiley/Scribd/etc.) or sketchy document-mirror sites.
- You have a DOI for a paywalled paper → use `scihub-fetch` (see below).

**When NOT to use:**
- The text is freely/legally available → use that instead.
- You only need a short quote/citation obtainable from a preview or the abstract.
- A copy already exists on this machine → search the filesystem first.

## Prerequisites

The commands live in the `sneaky-search` project and install as `uv` tools:

```bash
command -v annas-archive-fetch || uv tool install --from "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/marketplaces/sneaky-claude" sneaky-claude
```

Downloads use IPFS; if the `ipfs` (kubo) daemon isn't running the download step starts it automatically.

## Workflow — books

1. **Confirm** the book isn't in open/legal sources and isn't already on disk.
2. **Search** — prints a JSON array of candidates:
   ```bash
   annas-archive-fetch search "TITLE AUTHOR" --max-results 20
   # optional: --ext epub  --lang en  --sort ""  (defaults: ext=pdf, lang=en)
   ```
3. **Pick** the right result. Compare the JSON fields — `title`, `authors`, `year`, `extension`, `language`, `size` — and take that record's `md5`. Prefer the correct edition/format over the first hit.
4. **Download** by `md5` (not title) — prints the saved file path:
   ```bash
   annas-archive-fetch download <md5> --out ./downloads
   ```
   The `--out` directory is created if missing. It tries IPFS first (kubo, then public gateways, ~20s). If the record has **no IPFS sources** — or every IPFS source fails — it **automatically falls back to Anna's no-waitlist slow partner servers** and still fetches the file. The slow fallback can take longer, so allow more time (raise `--timeout`). You normally do **not** need to hop candidates; only try a different candidate's `md5` if the download ultimately fails across all sources. `--list` shows the IPFS sources without downloading; `--no-slow` disables the slow fallback.

## Papers

For a journal or conference **paper**, use the `obtaining-papers` skill instead
(resolve the paper to a DOI, then `scihub-fetch <DOI> --out …` downloads the PDF).

## Quick Reference

| Need | Command |
|------|---------|
| Find book candidates | `annas-archive-fetch search "title author" --max-results 20` |
| EPUB instead of PDF | add `--ext epub` |
| Download a chosen result | `annas-archive-fetch download <md5> --out DIR` |
| List download sources only (no fetch) | `annas-archive-fetch download <md5> --list` |
| A paper instead of a book | use the `obtaining-papers` skill |
| All flags | append `--help` to either command |

## Common Mistakes

- **Crawling PDF-mirror sites by hand.** That's the failure mode this skill replaces — the tool already resolves working IPFS gateways. Don't reinvent it.
- **Skipping open sources.** Check Gutenberg/Archive/arXiv/OA first; only escalate when they lack it.
- **Passing a title to `download`.** `download` takes the 32-hex `md5` from a search result, not a title.
- **Grabbing the first search hit.** Verify edition, language, and format against the JSON fields before downloading.
- **Assuming failure means "buy it".** If `search` returns candidates, you can get the file — don't fall back to "purchase / interlibrary loan."
