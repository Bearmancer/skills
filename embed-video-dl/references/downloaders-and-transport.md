# Non-yt-dlp routes: tooling decision tables

Source: 2026-12-07 exhaustive research (two primary-source lanes, empirical tests).
Full lane files with per-claim citations and test logs sit beside this file:
`hls-alternatives-cli.md` (downloaders), `hls-alternatives-runtime.md`
(browser/transport), `alternatives-verdict.md` (reconciled), `decrypt-mechanisms.md`
(decrypt ground truth). Reading rules: `findings-guide.md`; terms: `glossary.md`.

## Decision table — manifest in hand

| Situation                                          | Tool                                                                                         | Notes                                                                   |
| -------------------------------------------------- | -------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Plain HLS, key in playlist                         | yt-dlp or ffmpeg `-c copy`                                                                   | fetch key automatically                                                 |
| AES-128, **key in hand / URI-less playlist**       | **N_m3u8DL-RE** `--custom-hls-method AES_128 --custom-hls-key <hex> [--custom-hls-iv 0x...]` | only mainstream CLI with external-key injection; verified 0.6.0 locally |
| Segments need headers/referer                      | either; `-H` (RE) / `--add-headers` (yt-dlp)                                                 | wire-captured only on yt-dlp                                            |
| TLS-fingerprint gate (Cloudflare)                  | `curl_cffi impersonate="chrome"` fetch, then hand manifest to a downloader                   | no downloader impersonates TLS; yt-dlp `--impersonate` is the exception |
| Segment bytes disguised (PNG-70B stub, `.jpeg`-TS) | our own fetcher + strip, then ffmpeg mux                                                     | `videplay-dl.mjs` / `missav-dl.py` in `scripts/`                        |
| Playlist hidden behind page crypto                 | extract via §2/§5 of SKILL.md; downloaders never see it                                      |                                                                         |
| blob: iframe bytes                                 | in-page hook capture (Playwright `addInitScript`); no HTTP route can see them                | CDP `getResponseBody` fails on binary/revoked blobs                     |

## Downloader matrix (lane A, tested on Windows)

| Tool              | AES-128            | External key                             | Headers    | TLS impersonation | Win binary | License | Verdict                            |
| ----------------- | ------------------ | ---------------------------------------- | ---------- | ----------------- | ---------- | ------- | ---------------------------------- |
| N_m3u8DL-RE 0.6.0 | yes                | **yes** (`--custom-hls-*`, plus KID:KEY) | `-H`       | no                | single exe | MIT     | **base engine**                    |
| ffmpeg            | yes (URI key only) | **no**                                   | `-headers` | no                | yes        | LGPL    | muxer/fallback                     |
| hlsdl             | yes                | `-K` (source)                            | yes        | no                | no build   | BSD     | niche                              |
| streamlink        | via plugins only   | no                                       | yes        | no                | yes        | BSD     | rejects raw m3u8 (`NoPluginError`) |
| lux               | site plugins       | no                                       | yes        | no                | yes        | MIT     | extractor, not generic             |

RE extras: `--auto-select`, `--custom-range`, `--binary-merge`, live flags,
`--custom-hls-method SAMPLE_AES`/CENC via external decryptors (mp4decrypt/shaka),
`--urlprocessor-args` (documented bolt-on point for custom segment fetches — the
hook for routing through curl_cffi or stripping stubs). No page crypto, by design.

## Transport / capture matrix (lane B, tested where noted)

| Route                                                                         | Sees                                            | Blind to                             | Verified           |
| ----------------------------------------------------------------------------- | ----------------------------------------------- | ------------------------------------ | ------------------ |
| curl_cffi `impersonate="chrome"`                                              | page HTML, manifest, segments behind CF         | JS challenges beyond TLS fingerprint | yes — missav chain |
| tls-client (Go) / wreq (Rust)                                                 | same class as curl_cffi                         | same                                 | docs only          |
| Playwright `page.route`/response events                                       | all requests incl. from blob: docs; text bodies | binary blobs via `getResponseBody`   | yes                |
| Playwright `addInitScript` hooks (`createObjectURL`, `SourceBuffer`, `fetch`) | blob bytes **before/after revoke**              | nothing in-page                      | yes                |
| raw CDP                                                                       | URL discovery (`requestWillBeSent`)             | blob byte channel                    | yes                |
| mitmproxy / Charles / Fiddler                                                 | everything that hits the wire plainly           | in-page crypto, blob:, TLS-pinned    | docs               |
| node/bun replay of page closure                                               | offline decrypt (videplay class)                | nothing needed                       | yes — §2 recipe    |

Stealth forks when a site detects automation: patchright (Playwright API),
nodriver (CDP, undetected-chromedriver successor), Camoufox (Firefox).
Pass rates unverified in this lab — report what was tested, don't assume.

## Composition rule

1. **Resolve** (page → manifest [+ key]): regex/atob, offline decrypt replica,
   curl_cffi fetch, or Playwright hooks.
2. **Download**: key in manifest → ffmpeg/yt-dlp; key in hand → RE; segment
   surgery needed → own fetcher.
3. **Mux** ffmpeg `-c copy` / RE binary merge.

## Unverified (do not claim as fact)

hlsdl on Windows; streamlink plugin internals; SAMPLE-AES/CENC payloads;
RE cross-run resume and segment header propagation; patchright/nodriver/Camoufox
anti-bot pass rates; wreq/tls-client end-to-end.
