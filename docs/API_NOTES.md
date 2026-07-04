# Third-party API notes (confirmed against installed versions)

**Reproducibility:** every signature quoted below is produced verbatim by
`scratch/verify_api.py`'s `print_signatures()` function, which calls
`inspect.signature()` directly on the live, installed objects (not
recalled/assumed from memory or docs). To regenerate and re-verify, run:

```
uv run python scratch/verify_api.py
```

The raw `inspect.signature()` output block is reproduced verbatim in the
"Observed verify run output" section near the bottom of this file — diff
against that if anything below is ever suspected to be stale.

Confirmed by running `scratch/verify_api.py` on 2026-07-04 against:

- `trafilatura==2.1.0`
- `zendriver==0.15.4`
- `markdownify==1.2.3`
- `httpx==0.28.1`
- `beautifulsoup4==4.15.0` (transitive dep of trafilatura; also added directly per brief Step 3)
- Python `3.12.13` (pinned via `uv python pin 3.12`)
- System Chromium at `/usr/bin/chromium` (zendriver's `browser="auto"` autodetected it; no Google Chrome installed)

Tasks 3 and 4 **must** use the signatures below.

## trafilatura

```python
trafilatura.extract(filecontent, output_format="markdown", ...) -> str | None
```

Full confirmed signature (`inspect.signature(trafilatura.extract)`, raw
output from `scratch/verify_api.py`, line-wrapped here for readability —
see the "Observed verify run output" section for the exact unwrapped line):

```
(filecontent: Any, url: str | None = None, record_id: str | None = None,
 fast: bool = False, no_fallback: bool = False, favor_precision: bool = False,
 favor_recall: bool = False, include_comments: bool = True,
 output_format: str = 'txt', tei_validation: bool = False,
 target_language: str | None = None, include_tables: bool = True,
 include_images: bool = False, include_formatting: bool = False,
 include_links: bool = False, deduplicate: bool = False,
 date_extraction_params: dict[str, typing.Any] | None = None, with_metadata: bool = False,
 only_with_metadata: bool = False, max_tree_size: int | None = None,
 url_blacklist: set[str] | None = None, author_blacklist: set[str] | None = None,
 settingsfile: str | None = None, prune_xpath: str | list[str] | None = None,
 config: configparser.ConfigParser = <configparser.ConfigParser object at 0x...>,
 options: trafilatura.settings.Extractor | None = None
) -> str | None
```

- `output_format="markdown"` (as the plan assumes) is correct — **no delta** in the kwarg name/value itself.
- **Delta / gotcha found:** `include_formatting` defaults to `False`, but this did *not* matter in practice for headings — `output_format="markdown"` alone was sufficient to keep `#`/`##` heading markers, **once the input document was long enough**.
  - With the brief's tiny test snippet (`<article><h1>Hi</h1><p>Body text here.</p></article>`, ~2 words of body text), `trafilatura.extract(html, output_format="markdown")` returned `'Hi\nBody text here.'` — **the `#` heading marker was silently dropped**, both with and without `include_formatting=True`. This is trafilatura's content-length/precision heuristics rejecting a too-short snippet as not "substantive," falling back to bare paragraph text.
  - With a realistic-length article (multi-sentence paragraphs, ~30+ words), the same call correctly returned `'# Hi There Big Title\n\n...\n\n## Subheading\n\n...'` — full Markdown headings preserved, `include_formatting` made no observable difference either way.
  - **Implication for Task 3/4:** do not unit-test trafilatura extraction with toy one-line HTML fixtures and expect heading markers — use realistic paragraph-length fixture content, or assert on the presence of body text rather than exact heading formatting for tiny fixtures. Real-world fetched pages are virtually always long enough that this isn't a concern for the actual tool.
  - `include_formatting=True` is still worth passing explicitly for production code (keeps bold/italic/lists in output per trafilatura docs), even though it wasn't the fix for the heading-drop issue.

## markdownify

```python
markdownify(html, **options) -> str
```

- `inspect.signature(markdownify)` confirms: `(html, **options)` — a permissive kwargs pass-through (no fixed keyword list to introspect). `heading_style="ATX"` (as used in the brief) is accepted and produces `# Heading` style output. Confirmed: `markdownify(html, heading_style="ATX")` on the tiny snippet correctly returned `'# Hi\n\nBody text here.'` (unlike trafilatura, markdownify does not drop the heading for short input — it's a direct HTML→MD converter, not a content-extraction heuristic).

## zendriver

```python
browser = await zendriver.start(headless=True)   # -> Browser
page = await browser.get("https://example.com")  # -> Tab
await page.sleep(1)
html = await page.get_content()                  # -> str
val = await page.evaluate("document.title")       # -> Any
await browser.stop()                             # -> None
```

Classes are exposed directly off the `zendriver` package: `zendriver.Browser`
(`zendriver.core.browser.Browser`) and `zendriver.Tab`
(`zendriver.core.tab.Tab`). All signatures below are the raw, unedited
output of `inspect.signature()` as printed by `scratch/verify_api.py`
(zendriver's own methods use string/forward-reference type hints, e.g.
`'Optional[Config]'`, which is why they appear quoted below — this is how
`inspect.signature()` actually renders them, not a doc simplification)
— **no delta from the brief's assumed call shapes**:

- `zendriver.start(config: 'Optional[Config]' = None, *, user_data_dir: 'Optional[PathLike]' = None, headless: 'Optional[bool]' = False, browser_executable_path: 'Optional[PathLike]' = None, browser: 'BrowserType' = 'auto', browser_args: 'Optional[List[str]]' = None, sandbox: 'Optional[bool]' = True, lang: 'Optional[str]' = None, host: 'Optional[str]' = None, port: 'Optional[int]' = None, expert: 'Optional[bool]' = None, user_agent: 'Optional[str]' = None, **kwargs: 'Any') -> 'Browser'`
  - `headless` defaults to `False`; the brief's explicit `headless=True` is required for a headless run.
  - `browser='auto'` autodetects the system Chromium at `/usr/bin/chromium` — no need to pass `browser_executable_path` explicitly on this machine.
- `zendriver.Browser.get(self, url: 'str' = 'about:blank', new_tab: 'bool' = False, new_window: 'bool' = False) -> 'tab.Tab'` (i.e. `zendriver.Tab`)
- `zendriver.Browser.stop(self) -> 'None'`
- `zendriver.Tab.get_content(self) -> 'str'`
- `zendriver.Tab.evaluate(self, expression: 'str', await_promise: 'bool' = False, return_by_value: 'bool' = True) -> 'Any | None | typing.Tuple[cdp.runtime.RemoteObject, cdp.runtime.ExceptionDetails | None]'`
- `zendriver.Tab.save_screenshot(self, filename: 'Optional[PathLike]' = 'auto', format: 'str' = 'jpeg', full_page: 'bool' = False) -> 'str'` (not exercised by the verify script's runtime call, but signature confirmed via introspection for later tasks — note default `format='jpeg'`, not `'png'`)
- `zendriver.Tab.sleep(self, t: 'Union[int, float]' = 0.25) -> 'None'`

### Observed verify run output

Full, exact output of `uv run python scratch/verify_api.py` (re-run
2026-07-04 after extending the script with `print_signatures()`), including
the raw `inspect.signature()` dumps that back every signature quoted above:

```
trafilatura.extract(output_format='markdown') -> 'Hi\nBody text here.'
markdownify -> '# Hi\n\nBody text here.'
get_content len: 559 | title: Example Domain | href: https://example.com/

--- inspect.signature() dumps (ground truth for docs/API_NOTES.md) ---
trafilatura.extract(filecontent: Any, url: str | None = None, record_id: str | None = None, fast: bool = False, no_fallback: bool = False, favor_precision: bool = False, favor_recall: bool = False, include_comments: bool = True, output_format: str = 'txt', tei_validation: bool = False, target_language: str | None = None, include_tables: bool = True, include_images: bool = False, include_formatting: bool = False, include_links: bool = False, deduplicate: bool = False, date_extraction_params: dict[str, typing.Any] | None = None, with_metadata: bool = False, only_with_metadata: bool = False, max_tree_size: int | None = None, url_blacklist: set[str] | None = None, author_blacklist: set[str] | None = None, settingsfile: str | None = None, prune_xpath: str | list[str] | None = None, config: configparser.ConfigParser = <configparser.ConfigParser object at 0x7fcde15a4950>, options: trafilatura.settings.Extractor | None = None) -> str | None
markdownify.markdownify(html, **options)
zendriver.start(config: 'Optional[Config]' = None, *, user_data_dir: 'Optional[PathLike]' = None, headless: 'Optional[bool]' = False, browser_executable_path: 'Optional[PathLike]' = None, browser: 'BrowserType' = 'auto', browser_args: 'Optional[List[str]]' = None, sandbox: 'Optional[bool]' = True, lang: 'Optional[str]' = None, host: 'Optional[str]' = None, port: 'Optional[int]' = None, expert: 'Optional[bool]' = None, user_agent: 'Optional[str]' = None, **kwargs: 'Any') -> 'Browser'
zendriver.Browser.get(self, url: 'str' = 'about:blank', new_tab: 'bool' = False, new_window: 'bool' = False) -> 'tab.Tab'
zendriver.Browser.stop(self) -> 'None'
zendriver.Tab.get_content(self) -> 'str'
zendriver.Tab.evaluate(self, expression: 'str', await_promise: 'bool' = False, return_by_value: 'bool' = True) -> 'Any | None | typing.Tuple[cdp.runtime.RemoteObject, cdp.runtime.ExceptionDetails | None]'
zendriver.Tab.save_screenshot(self, filename: 'Optional[PathLike]' = 'auto', format: 'str' = 'jpeg', full_page: 'bool' = False) -> 'str'
zendriver.Tab.sleep(self, t: 'Union[int, float]' = 0.25) -> 'None'
```

The `config: configparser.ConfigParser = <configparser.ConfigParser object at 0x...>`
default's hex memory address will differ on every run/machine (it's a live
object instance, not a stable literal) — that is expected and does not
indicate drift.

- `get_content()` returned real, non-zero-length HTML (559 chars) for `https://example.com`.
- `evaluate("document.title")` returned `"Example Domain"` exactly as expected.
- `evaluate("location.href")` returned `"https://example.com/"` (note trailing slash — the plan/tasks should not assume the href is byte-identical to the input URL if the input lacks a trailing slash).
