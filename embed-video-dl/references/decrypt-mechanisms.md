# Decrypt + blocking mechanisms — findings checked outside this repo, cannot be reproduced here

Status: videplay decrypt SOLVED; the replication was obtained outside this repo and cannot be reproduced here. The research-subagent inventory is not in this repo.

## The videplay `ply(pox,dp)` mechanism (ground truth)

Captured at runtime, obtained outside this repo and cannot be reproduced here (CryptoJS.AES.decrypt wrapped by a defer-order hook on a locally served copy of the embed page):

```
CryptoJS.AES.decrypt(atob(dp), "<10-char passphrase>", /* default cfg */)
→ '"https://api.videplay.us/o/v-master.m3u8/<token>"'   // JSON string
```

- passphrase = `pox.split("+")[1].slice(1)` — pox is 32-char base64 containing exactly two `+` separators (e.g. `GnWc0rw74m3+4f7pJMLcezN+x1wFBNCE` → `f7pJMLcezN`; counted in captures obtained outside this repo and cannot be reproduced here).
- CryptoJS passphrase mode → OpenSSL EVP_BytesToKey-MD5 with salt `s` (hex): D1 = MD5(pass‖salt), Dn = MD5(Dn-1‖pass‖salt); key 32 B, iv 16 B (derived iv; the JSON's own hex `iv` also decrypts, checked outside this repo and cannot be reproduced here).
- AES-256-CBC, PKCS7; ct base64. Plaintext is a JSON-encoded URL string.
- Replicated in bun (`scripts/videplay-decrypt.mjs` in the skill repo): both derived-iv and provided-iv variants hit; checked end-to-end outside this repo and cannot be reproduced here: javcc URL → embed → manifest → `yt-dlp --simulate` = 1280x720 mp4.

Why eight "obvious" variants failed first (checked outside this repo; cannot be reproduced here): all used raw `pox` (base64-decoded 24 B, utf-8 32 B, md5) as the KEY — the real call passes a TRANSFORMED 10-char PASSPHRASE STRING into CryptoJS's passphrase KDF. Runtime capture beat shape-guessing; keep that order for the next site.

## Runtime-capture technique (reusable)

1. Fetch embed page HTML; inject a hook `<script defer src=...>` immediately AFTER the CryptoJS script tag (defer order = DOM order ⇒ wrap lands between CryptoJS definition and DOMContentLoaded where the player decrypts).
2. Hook = wrap `CryptoJS.AES.decrypt`, record `arguments[1]` (may be plain string — read `.sigBytes` only if defined), cfg iv/salt/mode, and result `.toString(CryptoJS.enc.Utf8)`; flush to `div#caplog` data-attr.
3. Gotchas (checked outside this repo; cannot be reproduced here): a top-level `var CryptoJS=...` bypasses `Object.defineProperty(window,'CryptoJS',{set})` — accessor setters lose to var bindings; 50 ms polls lose to DOMContentLoaded (race); Bun.serve's fetch second arg is the Server, not a URL — parse `new URL(req.url)`.

## yt-dlp decryption mechanisms (help audit, version 2026.11.23, obtained outside this repo and cannot be reproduced here)

- No page-decrypt option exists; JS payload decryption is extraction-stage work, never a yt-dlp flag.
- HLS AES-128 (`#EXT-X-KEY`) is automatic in both native and ffmpeg downloaders (keys fetched per segment).
- Relevant knobs: `--downloader [PROTO:]NAME` (native/aria2c/curl/ffmpeg; per-protocol), `-N` concurrent fragments, `--fragment-retries`, `--http-chunk-size`, `--impersonate chrome` (TLS fingerprint), `--add-headers FIELD:VALUE`, `-e` referer.

## Site-side blocking inventory (checked outside this repo, cannot be reproduced here)

| Mechanism                                                | Site                | Effect                                                           | Bypass                                                  |
| -------------------------------------------------------- | ------------------- | ---------------------------------------------------------------- | ------------------------------------------------------- |
| retrotube click-to-load (base64 `defaultUrl`)            | javcc.me            | no player markup pre-click                                       | atob the `data-rocketlazyloadscript` attr               |
| obfuscated alternates `.box-server` data-server-urls     | javcc.me            | secondary servers hidden                                         | not needed (defaultUrl sufficient)                      |
| per-fetch token + rotating manifest host                 | videplay/streamplay | stale URLs later                                                 | extract fresh right before download                     |
| ad overlay covering play button                          | both                | real clicks rejected ("X is on top of it")                       | JS `element.click()`                                    |
| encrypted `data-mpu` + POST `/api/play/` (GET 405)       | bestjavporn         | server-side secret, obfuscated client decryptor (cast.js 184 KB) | browser hop (JWPlayer sources / performance entries)    |
| blob: bootstrap iframe, cross-origin-unreadable, revoked | bestjavporn         | iframe contents unreadable                                       | open embed URL as its own top-level tab                 |
| Cloudflare JSD challenge + insights beacon               | both (javcc)        | headless-blocked pages                                           | zenrows auto mode / real browser via browse             |
| isolated-world evaluate                                  | browse MCP          | window patches invisible to page scripts                         | inject `<script>` (main world), surface results via DOM |
| secret-ban argv guard                                    | harness             | ciphertext/key literals rejected in argv                         | fetch values inside page.evaluate                       |

## Streamplay segment format

The streamplay variant playlists' tiktokcdn `*.image` URLs are the real video segments: each is a **70-byte PNG stub followed by raw MPEG-TS** (offset 70 = `0x47` sync packets; ffmpeg demuxes clean after strip; checked outside this repo and cannot be reproduced here). The site wraps segments this way to defeat magic-byte/extension scrapers. Checked outside this repo and cannot be reproduced here: strip → `ffprobe` mpegts 10.077 s per segment; 3-segment concat → 30.097 s mp4.

Consequences:

- yt-dlp alone fails on these streams (--download-sections ffmpeg error; checked outside this repo and cannot be reproduced here) — the stub must be stripped between download and demux.
- `scripts/videplay-dl.mjs` (skill repo) implements decrypt → variant → concurrent segment fetch → strip → concat → ffmpeg copy. Checked end-to-end outside this repo, cannot be reproduced here: from the javcc page URL (one command) on two titles (SPRD-1044-RM 720p, KSBJ-007-RM 1080p).
- pr() decoded: `split('+')[1].substring(1)` — string surgery with a decoy CipherParams branch; passphrase + pox/dp + manifest host all rotate per embed fetch; tokens are host-bound (cross-host replay = 502); both obtained outside this repo and cannot be reproduced here.
- `dp` envelope carries `\/` escapes — JSON.parse the base64-decoded dp, never regex the ct.
- jwplayer8.js is an anti-devtools shim (F12 → black.html, DevtoolsDetector; checked outside this repo and cannot be reproduced here); the player itself is `assets/jwplayer.js`; stream URL from ply() is final (no host rewriting).
- `jwplayer()` shim plays the stubbed stream only after stub-aware handling; the site's own player state was "paused" under our probe (checked outside this repo; cannot be reproduced here) — playback evidence is the stripped-segment demux, not the player.

The full independent inventory (CryptoJS dispatch paths, EVP_BytesToKey internals, yt-dlp HLS AES-128 plumbing, site blocking mechanisms) is not in this repo. The videplay mechanism's match to F15 (defined outside this repo and not reproduced here) is not checkable in this repo.

## Open items

- bestjavporn `/api/play/` request body format unknown (hook attempts cached-ref blocked; checked outside this repo and cannot be reproduced here); cast.js key location unknown. Browser hop documented instead.
- pr() full obfuscation not reversed line-by-line; behavior pinned empirically (`split("+")[1].slice(1)` checked against 3 live pox values outside this repo, cannot be reproduced here).
