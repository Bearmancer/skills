---
name: embed-video-dl
description: "Extract and download video from embed-based tube sites when yt-dlp fails: page → embed → manifest, then yt-dlp, N_m3u8DL-RE or ffmpeg."
---

# embed-video-dl

Chain: **page URL → embed URL → manifest URL → downloader**. Evidence at every hop: quote the HTTP status or the matched snippet. Never download the full video unless asked — verify with `--simulate` / `-g` and curl. Manifest tokens rotate per page fetch: extract fresh immediately before downloading; hosts rotate too (observed `apiraw1`/`api` × `streamplay.win`/`videplay.us`).

## 1. Static recon (no browser)

- Fetch page HTML (`curl -A "Mozilla/5.0"`; zenrows scrape for bot-protected pages). Hunt in this order:
  1. Plain manifest literal: `/https:\/\/[^"']*?[\w-]+\.m3u8\/[A-Za-z0-9+\/=]+/` — player scripts often embed a fallback URL in source (videplay `realembed()`). This alone is usually enough.
  2. `data:text/javascript;base64,` script attrs (wp-rocket lazy-load) → atob → `var defaultUrl = "https://host/x/<id>"` (retrotube click-to-load embed).
  3. `<video>`, `<source>`, iframe srcs — drop ad domains (whitetrafsa, magsrv, tybacog, tsyndicate, histats, jwpsrv).
  4. Encrypted payloads: `let pox = '<b64>'; let dp = '<b64>'` pair, or `data-mpu="..."` on `#video-player`.
- Tool: `scripts/m3u8-hunt.mjs <url>` prints all candidates + markers.

## 2. videplay/videplay.us decrypt (SOLVED)

`bun scripts/videplay-decrypt.mjs <embed-url>` — recipe if hand-rolling:

1. `pass = pox.split("+")[1].slice(1)` (10-char passphrase; pr() transform).
2. EVP_BytesToKey-MD5 (CryptoJS passphrase mode): D1 = MD5(pass‖salt), Dn = MD5(Dn-1‖pass‖salt); salt = hex `s`; take key 32 B + iv 16 B.
3. AES-256-CBC decrypt ct (base64). Plaintext = JSON string containing the m3u8 URL. Provided hex iv also works as iv.
4. pitfall: a global `var CryptoJS=...` bypasses a `defineProperty` setter hook; to capture site crypto at runtime, inject the hook as a **defer script directly after the CryptoJS script tag** (defer order = DOM order), and never before the 50 ms-poll — ply decrypts on DOMContentLoaded.
5. pitfall: `BAD_DECRYPT` = wrong variant, not corrupt data. If both KDF shapes fail, capture the real call: wrap `CryptoJS.AES.decrypt` in the page and read `arguments[1]` (may be a plain string passphrase, not a WordArray) + `arguments[2]` cfg + `.toString(enc.Utf8)` of the result.
6. pitfall: stream segments are MPEG-TS wrapped in a 70-byte PNG stub (`89 50 4e 47` magic, content-type image/png) to defeat magic-byte scrapers — strip the first 70 bytes before demux or yt-dlp/ffmpeg produce garbage (`--download-sections` fails on it). `scripts/videplay-dl.mjs` handles decrypt + strip + concat + ffmpeg remux in one command and accepts either the embed URL or the javcc page URL.
7. pitfall: the passphrase and pox/dp AND the manifest host rotate per embed fetch; tokens are host-bound — replaying a videplay-issued token on a streamplay host = 502. Re-extract instead of reusing.

## 3. Browser capture (when static fails)

- browse CLI (drives the real Vivaldi): `browse navigate <url>` → tab id; `browse execute --tab <id> --code '<js>'` runs Playwright-style `page`. Start Vivaldi first; `browse status` must show `Relay: running http://127.0.0.1:19988` + `Extension: connected`.
- `browse navigate` opens only web pages (http, https, about:blank, data:, blob:, file:, view-source:); `chrome-extension:` URLs open another app, so browse never follows them.
- `yt-dlp --cookies-from-browser vivaldi` fails while Vivaldi runs (`Could not copy Chrome cookie database`, PermissionError 13 on its `Cookies` file); without cookies the run hits the account limit.
- Video DownloadHelper pages live on `v10.downloadhelper.net`; `video-downloadhelper.com` does not resolve (ENOTFOUND).
- Click-to-load: overlay ads block real clicks ("X is on top of it") → click via JS: `page.evaluate(() => document.querySelector(".play-button").click())`.
- Manifest discovery: wait ~8 s, then `performance.getEntriesByType("resource")` filtered to `m3u8|mp4|mpd` — top-level page resources are readable; JWPlayer with hlsjs fetches the manifest on init.
- Sandboxed/cross-origin blob iframe (`contentDocument` null): open the embed URL as its OWN top-level tab and read there.
- blob: URLs die after revoke and are dead cross-tab — read inside the creating page immediately, or skip.
- No browse extension / needs automation or stealth → Playwright route: `addInitScript` hooks recover blob bytes even after revoke, and requests made from inside blob: docs are visible on the page session (verified). Stealth forks (patchright, nodriver, Camoufox) untested here. Matrix: `references/downloaders-and-transport.md`.

## 4. Isolated-world gotcha

`page.evaluate` runs in an ISOLATED world: shared DOM, separate JS. Window patches (fetch/XHR/createObjectURL/CryptoJS) set from evaluate are invisible to page scripts. To hook page-side code: inject a `<script>` element (main world) that writes findings into the DOM (e.g. `div#capdump` setAttribute), then read the attribute back from evaluate. Never pass ciphertext/key material as shell argv (secret-ban guard) — fetch such values inside page.evaluate.

## 5. Server-encrypted players (bestjavporn pattern)

`#video-player` `data-mpu` + POST `/api/play/` (GET = 405) → `{status,data,ver,lo,reserve}` all encrypted; client decryptor is an obfuscated external script (cast.js, ~184 KB). Static extraction has no shortcut: either (a) browser hop — click play, read JWPlayer/video sources or performance entries in the player context, or (b) reverse the decryptor (runtime key capture per §2.5, applied to cast.js). Budget a browser hop first. Blob bytes: hook `createObjectURL`/`SourceBuffer`/`fetch` via `addInitScript` before load (works after revoke); CDP `Network.getResponseBody` returns no bytes for binary or revoked blobs — URL discovery only.

## 6. Downloader choice + verification

- HLS m3u8, no DRM → yt-dlp (native HLS; ffmpeg present for merge). Verify: `curl -sS <m3u8>` → 200 + `#EXTM3U`; then `yt-dlp --simulate <m3u8>`.
- Headers usually NOT needed (streamplay.win serves bare); add `-e <referer>` / `--add-headers` only on 403. TLS-fingerprint blocks → `--impersonate chrome`.
- AES-128-encrypted HLS (`#EXT-X-KEY`) needs no manual work: native and ffmpeg downloaders fetch keys automatically.
- Per-protocol downloader: `--downloader "m3u8:native"`, `-N 4` concurrent fragments, `--fragment-retries inf`.
- In PowerShell, yt-dlp templates take one `%`: `-o 'subs/name.%(ext)s'`. `%%` wrote files named with a literal `%(ext)s`. Test one item and list its filename first.
- mp4 → yt-dlp or aria2c. DASH/DRM → stop and report.
- yt-dlp has NO page-decrypt option: JS-level payload decryption is extraction-stage work (§2/§5), never a yt-dlp flag.
- **Key in hand, playlist local** (URI-less `EXT-X-KEY` or a key you already decrypted) → `N_m3u8DL-RE <playlist|url> --custom-hls-method AES_128 --custom-hls-key <32-hex> [--custom-hls-iv 0x...]` — the only mainstream CLI that takes a local playlist plus an external key (verified 0.6.0: local m3u8 + CLI key → clean 6 s TS). Also `-H`, `--auto-select`, `--custom-range`, single exe; no TLS impersonation.
- ffmpeg decrypts only when the key is reachable from the playlist URI (`rc 183` otherwise) — muxer/fallback, not key injector.
- No downloader does page crypto, and only yt-dlp impersonates TLS (`--impersonate chrome`): CF/TLS-gated sites → `curl_cffi` fetch first (§7 missav), then hand the manifest to a downloader; blob:-iframe bytes → in-page capture only (§3/§5).
- Decision tables, tested capability matrix, composition rule, unverified list: `references/downloaders-and-transport.md`. Source-cited evidence behind them: `references/alternatives-verdict.md` (read first), `hls-alternatives-cli.md`, `hls-alternatives-runtime.md`, `decrypt-mechanisms.md`; reading rules in `references/findings-guide.md`.

## 7. Known site recipes (evidence 2026-12-07)

- **javcc.me**: page → atob `data-rocketlazyloadscript` → `x.videplay.us/x/<id>` → §2 decrypt or plain regex → streamplay m3u8 (720p/1080p per title) → `videplay-dl.mjs` (stub-strip) → mp4. Fully scriptable, no browser: verified end-to-end 2026-12-07 (`bun scripts/videplay-dl.mjs https://javcc.me/sprd-1044-rm`).
- **bestjavporn.com**: §5 pattern (`data-mpu` + `/api/play/` + cast.js blob iframe); browser hop needed; Cloudflare challenge blocks plain fetches (hunt script reports it). Content also on javcc route (same movie, different embed).
- **missav.ws**: surrit.com CDN behind Cloudflare — plain curl/yt-dlp get 403; `curl_cffi` with `impersonate="chrome"` passes BOTH missav page and c.surrit.com (verified; no cookies needed). Page HTML carries the surrit uuid (no plain m3u8; 2 Dean-Edwards eval packers); `scripts/missav-dl.py <page-url> [outdir] [maxSegs] [res]` probes `<uuid>/playlist.m3u8`, picks the res variant, downloads `.jpeg`-named segments — these are PLAIN MPEG-TS (0x47 at byte 0, extension-only disguise; NO stub) — concats and remuxes. Verified 2026-12-07 (VEC-786, 720p, 3 segs → 12.0 s mp4; 1438 segs ≈ 96 min full). yt-dlp works on the manifest only with `--impersonate chrome --referer <page-url>`, and `--download-sections` still fails (ffmpeg error on the stream) — use the script.
- **Cloudflare bypass ranking** (verified order of success): `curl_cffi impersonate="chrome"` → zenrows scrape (js_render) → browse CLI real browser. Try in that order; report the failure level reached.

## 8. Report format

Per site: extractor used (static / browser / decrypt), manifest URL, downloader verification line (status + `#EXTM3U` first lines + `--simulate` result). Unverifiable steps are flagged or dropped, never hedged.
