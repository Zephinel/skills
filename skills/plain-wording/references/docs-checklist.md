# Developer Docs and Public Doc-Comment Checklist

Use this reference when auditing or rewriting developer documentation (`docs` surface) and public API doc comments (`doc-comments` surface), or when configuring `scripts/scan_wording.py` for a repository.

## 1. Developer docs before/after pairs (`docs` surface)

Developer docs keep accurate technical vocabulary (`hostname`, `idempotent`, `webhook`, `configured`) while removing ambiguity, filler, and unverified claims.

<!-- skill-wording: ignore-start -->
<!-- plain-wording: ignore-start -->
| Area | Before | After | Why |
| --- | --- | --- | --- |
| Ambiguous modal | `The client may retry failed requests if the server is busy.` | `The client retries 429 and 503 responses up to 3 times by default.` | Replaces ambiguous `may` with the real contract. |
| Future tense & `;` chain | `Calling reset() will clear the cache; it would also drop pending writes.` | `Calling reset() clears the cache and discards pending writes.` | Uses present tense and removes `;` chain. |
| Vague directive | `Configure authentication properly and handle errors appropriately.` | `Set API_TOKEN in the environment. Retry 5xx responses with exponential backoff and fail fast on 401.` | Replaces filler with concrete actions. |
| Minimizing filler | `Simply run the migration script and you can easily upgrade to v3.` | `Back up the database before running scripts/migrate-v3.sh.` | Drops patronizing `Simply`/`easily` and puts the backup prerequisite first. |
| Throat-clearing | `Please note that it should be noted that timeouts are in seconds.` | `Set timeout in seconds (default: 30).` | Removes filler and adds the missing default. |
| Buried condition | `Delete the old index once you have verified the new index builds cleanly and passes queries.` | `After the new index builds and passes test queries, delete the old index.` | Puts prerequisite before destructive action without a lone sentence-initial adverb. |
| Ambiguous referent | `Pass the token and project ID to createSession(). If it is expired, the call fails.` | `Pass the token and project ID to createSession(). If the token is expired, the call returns 401.` | Repeats noun (`the token`) and names the exact failure. |
| False absolute | `Webhooks are always delivered in order.` | `Webhooks arrive in order per resource unless a delivery fails and retries.` | States the real exception. |
| Term drift | Guide A says `workspace`, Guide B says `project root`, CLI ref says `target dir`. | Pick `workspace` in the glossary and use `workspace` across UI, docs, and CLI reference. | Enforces one word per concept across surfaces. |
| Unexplained project jargon | `Enable RLP before sealing the epoch.` | `Enable rate-limit protection (RLP) before closing the billing epoch.` | Defines project-specific acronym on first use. |
<!-- plain-wording: ignore-end -->
<!-- skill-wording: ignore-end -->

## 2. Public doc-comment before/after pairs (`doc-comments` surface)

Public doc comments appear in IDE hovers and generated API references. Lead with one crisp behavior sentence and document what the type signature cannot express. Match the host language's established mood convention (PEP 257 imperative mood for Python docstrings, and third-person indicative for JSDoc, TSDoc, GoDoc, Rustdoc, and Javadoc) instead of rewriting idiomatic summaries into another language's mood.

<!-- skill-wording: ignore-start -->
<!-- plain-wording: ignore-start -->
| Language | Before | After | Why |
| --- | --- | --- | --- |
| JSDoc / TSDoc | `/** Gets the user by id. Will return null if it may not exist. @param id the id */` | `/** Returns the user matching id, or null when no user exists. Throws AuthError if the session token is expired. @param id Canonical user UUID. */` | Present tense, removes `Will`/`may`, documents thrown error and ID format. |
| Python docstring | `"""This function simply parses a config file and handles errors appropriately."""` | `"""Parse a UTF-8 JSON config file into a Settings object.\n\nRaises ValueError if required keys are missing or non-finite numbers appear.\n"""` | Drops `simply` and vague filler; states encoding, return shape, and exception. |
| GoDoc | `// Helper that will refresh tokens when needed.` | `// Refresh exchanges a valid refresh token for a new access token.\n// It returns ErrRevoked if the refresh token was revoked.\n// Refresh is safe for concurrent use.` | Starts with symbol name, present tense, states sentinel error and concurrency contract. |
| Rustdoc | `/// Creates a client. May fail if configured badly.` | `/// Creates an HTTP client using the given timeout and base URL.\n///\n/// # Errors\n/// Returns [`ConfigError::InvalidUrl`] if `base_url` lacks an `http` or `https` scheme.` | Removes `May`, documents exact error variant and failure condition. |
<!-- plain-wording: ignore-end -->
<!-- skill-wording: ignore-end -->

## 3. Code-truth and contract verification checklist

Before declaring a developer doc or doc comment clean, verify each item against the actual repository:

1. **Symbols and signatures:** Function names, class names, module import paths, parameter names, optionality, and return types match the real source files.
2. **Configuration and CLI:** Every documented CLI subcommand, flag (`--max-words`), env var (`API_TOKEN`), JSON/YAML key, default value, and unit (`ms` vs `s`) exists in the code with that exact spelling and default.
3. **Failure modes and edge cases:** Documented HTTP status codes, exit codes, error classes, retry behavior, and empty/null handling match the implementation.
4. **Prerequisites and order:** Required runtime versions, permissions, env vars, and destructive-step warnings appear before the commands that depend on them.
5. **Examples and copy-paste hygiene:** Code snippets use current imports and non-deprecated APIs, omit `$ ` shell prompt prefixes that break copy-paste, separate commands from output, explain placeholders (`<API_TOKEN>`), and contain no personal host paths (`/Users/...`). Relative Markdown links and heading anchors resolve to real files and headings.
6. **Deprecation and migration completeness:** Every `@deprecated` tag and breaking release note names the replacement API, gives the concrete migration step, and states the target removal version.
7. **Single source of truth:** Avoid duplicating the same flag table, error catalog, or config schema across multiple docs. Keep one canonical reference and link to it.
8. **Intentional technical exceptions:** When an ADR compares future trade-offs, a deprecation notice cites a future removal milestone, or a protocol spec uses RFC 2119 normative keywords (`MUST`, `SHOULD`, `MAY`), exempt those specific lines with inline directives or narrow `allow` entries rather than disabling rules across the whole repo.

## 4. Chinese developer docs adaptation

When developer documentation or doc comments are in Chinese:

- **Direct structure:** Put prerequisites and conditions before commands (`运行迁移前，请先备份数据库。`, `如果 token 已过期，接口返回 401。`).
- **Keep standard technical terms crisp:** Keep accepted English identifiers and protocol terms (`HTTP 429`, `webhook`, `idempotent` / `幂等`, `stdout`, CLI flag names) exact. Avoid awkward literal translations.
- **One word per concept:** Standardize Chinese domain terms across UI and docs (for example, always use `工作区` rather than mixing `工作区` / `项目目录` / `工程根目录`).
- **Cut vague and wordy filler:** Replace `请适当处理错误`, `按最佳实践配置`, `需要注意的是`, `只需简单运行即可` with the exact rule, default, or command.
- **Punctuation and spacing:** Avoid mixed broken punctuation (`。）。`, `。。`, half-width `;` chaining Chinese clauses), and wrap code identifiers, paths, flags, and values in inline backticks.

## Systematic doc guardrail blueprint

Keep developer docs and doc comments from rotting after refactors:

1. **Single-source reference generation:** Generate CLI help tables, OpenAPI/JSON Schema docs, or error code lists from source code where practical instead of hand-maintaining duplicates.
2. **Executable examples:** Run doctests or example checks in CI (`python -m doctest`, `cargo test --doc`, `go test ./...`, or TypeScript `--noEmit` checks on extracted snippets).
3. **Link and wording fence in CI:** Run `"<skill-dir>/scripts/scan_wording.py"` in CI with a committed `plain-wording.json` config: scan `docs/` for developer docs and links, run `--surface doc-comments` on public API source files, and use `--include-doc-comments` only on files that contain both UI strings and public doc comments.
4. **PR review pairing:** Whenever a PR changes a public flag, config key, error code, or exported signature, update the canonical doc page and doc comment in the same commit.

## Scanner CLI, rule IDs, and defaults

### CLI behavior and exit codes

- **Surface mapping (`--surface auto`):** Code and `.json` files map to `ui`. `.md`, `.mdx`, `.rst`, and `.txt` files map to `docs`. Pass `--surface doc-comments` to scan only public doc comments in library source trees without scanning internal code strings as UI copy. Pass `--include-doc-comments` only on files or directories that contain both UI strings and public doc comments.
- **Word limits:** Off by default. Pass `--max-words N` (positive integer) on the CLI to override all surfaces, or set `maxWords`, `uiMaxWords`, and `docsMaxWords` in config (`docsMaxWords` applies to both `docs` and `doc-comments`). Markdown word counts run per source line so findings report exact line numbers, which means hard-wrapped prose lines are measured line by line.
- **Output format and inline directives:** Pass `--format text` (default) or `--format json`. Inline directives work inside host comments (`//`, `/* ... */`, `#`, or Markdown `<!-- ... -->`): `plain-wording: ignore-next-line`, `ignore-start`, `ignore-end`, and `surface=ui|docs|doc-comments|reset` (legacy `plain-ui-copy:` prefix also accepted).
- **Terminology config:** Each `terminology` entry supports `prefer` (string), `avoid` (string list), optional `surfaces`, and optional `caseSensitive` (boolean, default `false`).
- **Link checks:** On by default for `.md` and `.mdx` files. Disable with `--no-link-check` or `"disableRules": ["broken-relative-link"]`.
- **Exit codes:** `0` = 0 findings, `1` = findings detected, `2` = invalid arguments, invalid config, unreadable/non-UTF-8 file, or invalid JSON (diagnostics go to stderr).

### Built-in rule IDs

Use these IDs in `disableRules` when adapting for Chinese or narrow workflows:

| Rule ID | Default surfaces | What it checks | Chinese-safe |
| --- | --- | --- | --- |
| `modal-may` | `ui`, `docs`, `doc-comments` | Ambiguous `may` (ignores calendar dates like `May 2026` and `15 May`) | Disable for pure Chinese |
| `future-conditional` | `ui`, `docs`, `doc-comments` | `would` / `will` instead of present tense | Disable for pure Chinese |
| `coined-phrase` | `ui`, `docs`, `doc-comments` | Coined or unnatural English phrases | Disable for pure Chinese |
| `garden-path` | `ui`, `docs`, `doc-comments` | Garden-path English constructions | Disable for pure Chinese |
| `non-native` | `ui`, `docs`, `doc-comments` (`can be written` is `ui`-only) | Non-native English collocations | Disable for pure Chinese |
| `phrasal-verb` | `ui`, `docs`, `doc-comments` | Phrasal verbs (such as `write over`, `take out`, `go back to`) | Disable for pure Chinese |
| `jargon` | `ui` | Developer jargon in end-user UI (`consent`, `configured`, `provider`, `hostname`, `exempt`) | Disable for pure Chinese |
| `vague-directive` | `ui`, `docs`, `doc-comments` | Vague filler (`handle(s) ... appropriately`, `follow best practices`, `适当处理`, `妥善处理`) | Yes |
| `minimizing-filler` | `ui`, `docs`, `doc-comments` | Minimizers and throat-clearing (`simply run`, `just call`, `please note that`, `只需简单`, `需要注意的是`) | Yes |
| `semicolon-chain` | `ui`, `docs`, `doc-comments` | Mid-sentence `;` or `；` joining prose clauses (ignores HTML entities) | Yes |
| `double-punctuation` | `ui`, `docs`, `doc-comments` | `..`, `.).`, `!.`, `?.`, `。）。`, `。。` (ignores `...` and `../`) | Yes |
| `repeated-word` | `ui`, `docs`, `doc-comments` | Consecutive repeated English words | Yes |
| `terminology` | per entry | Project vocabulary `avoid` terms mapped to `prefer` | Yes |
| `broken-relative-link` | `docs` (`.md`/`.mdx`) | Relative Markdown links pointing to missing files | Yes |
| `long-sentence` | per `*MaxWords` | English word count exceeding `uiMaxWords` / `docsMaxWords` / `maxWords` | Disable for pure Chinese |

## Sample scanner config

Use a project-local JSON file with `python3 "<skill-dir>/scripts/scan_wording.py" --config plain-wording.json <targets>` to enforce project vocabulary, surface-specific word limits, custom rules, and narrow exemptions without modifying the shared script:

```json
{
  "terminology": [
    {
      "prefer": "workspace",
      "avoid": ["project directory", "working repo"],
      "surfaces": ["ui", "docs", "doc-comments"]
    },
    {
      "prefer": "permission settings",
      "avoid": ["your settings"],
      "surfaces": ["ui"]
    }
  ],
  "extraRules": [
    {
      "id": "no-internal-module",
      "name": "do not name the internal extension in UI copy",
      "pattern": "\\bthe permission extension\\b",
      "flags": "i",
      "surfaces": ["ui"]
    },
    {
      "id": "banned-ui-synonyms",
      "name": "banned rule synonyms (use allow / ask / deny / blocked)",
      "pattern": "\\b(always ask|refuse[ds]?|needs your approval|stop allowing)\\b",
      "flags": "i",
      "surfaces": ["ui"]
    }
  ],
  "disableRules": [],
  "allow": [
    "You Shall Pass",
    "cloud providers"
  ],
  "excludeBlocks": [
    {
      "file": "model-copy.ts",
      "start": "  investigation:",
      "end": null
    }
  ],
  "excludeSections": [
    "Before / After",
    "Historical Changelog"
  ],
  "excludePaths": [
    "docs/vendor/"
  ],
  "uiMaxWords": 25,
  "docsMaxWords": 30
}
```
