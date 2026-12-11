# Verdict — non-yt-dlp routes for HLS-encrypted sites

Research compiled from two primary-source lanes; each lane file carries its own
citations and test logs:

- `docs/hls-alternatives-cli.md` — downloads tools (lane A): N_m3u8DL-RE, ffmpeg, hlsdl,
  streamlink, lux, m3u8dl-cli; capability matrix; install + real-download tests.
- `docs/hls-alternatives-runtime.md` — runtime/transport routes (lane B): Playwright/CDP,
  patchright, nodriver, Camoufox, mitmproxy, curl_cffi/tls-client/wreq, node/jsdom/bun/deno.

Independent verification ran outside this repo (this session, outside both lanes). Its fixture (`enc.m3u8`) and output (`my-verify`) are not committed, so the verdict cannot be reproduced from this repo:

```
N_m3u8DL-RE.exe 0.6.0+df70f0b3 ("Beta 20260628")
$ RE enc.m3u8 --custom-hls-method AES_128 --custom-hls-key <32-hex> --save-dir my-verify
→ 3/3 segments, binary merge → ffprobe: mpegts, 6.000000 s        (exit 0)
```

i.e. RE took a **local** AES `#EXT-X-KEY` playlist **and a key supplied on the command
line**, with no key URI anywhere — the one capability yt-dlp and ffmpeg both lack.

## Answer per site class

| Site class (lab case)                                                                                              | Best non-yt-dlp toolchain                                                                                                                                | Why                                                                                                                                                                            |
| ------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| AES-128 HLS, manifest reachable, key in manifest URI                                                               | **ffmpeg** `-c copy` (or yt-dlp; RE also works, checked outside this repo and cannot be reproduced here)                                                 | ffmpeg native AES-128; nothing else needed                                                                                                                                     |
| AES-128 HLS, **key we already hold** (decrypted or fetched)                                                        | **N_m3u8DL-RE** `--custom-hls-method AES_128 --custom-hls-key` (+`--custom-hls-iv`)                                                                      | only mainstream CLI with key override on a local playlist; checked outside this repo and cannot be reproduced here                                                             |
| Cloudflare / TLS-fingerprint CDN (missav.ws)                                                                       | **curl_cffi** (`impersonate="chrome"`) fetch → hand segments to ffmpeg/RE                                                                                | no downloader has JA3 impersonation; checked outside this repo in `scripts/missav-dl.py` (skill repo: embed-video-dl/scripts/; not in this repo) and cannot be reproduced here |
| m3u8 hidden behind in-page CryptoJS payload (videplay)                                                             | **offline repl replication** (node/bun) of the page closure after one hooked-page capture run                                                            | downloaders never see the URL; recipe in `docs/decrypt-mechanisms.md`                                                                                                          |
| blob:-iframe player (bestjavporn)                                                                                  | **Playwright/patchright** main-world init hooks (`createObjectURL` + `SourceBuffer` + fetch), bytes captured in-page                                     | blob bytes never touch HTTP; CDP `Network.getResponseBody` fails on binary/revoked blobs, hook checked outside this repo in lane B and cannot be reproduced here               |
| Disguised/stubbed segments (PNG-70-byte stub, checked outside this repo and cannot be reproduced here; `.jpeg` TS) | any downloader + **strip + concat** post-processing, or fetch+strip yourself (`videplay-dl.mjs` (skill repo: embed-video-dl/scripts/; not in this repo)) | segment bytes are media; only the wrapper lies                                                                                                                                 |

## Composition rule

No single tool covers page-level crypto or TLS impersonation, so the working shape is:

1. **Resolve** (page → manifest [+ key]) with the site-specific method: plain regex/extract,
   offline decrypt replica, `curl_cffi` fetch, or Playwright hooks.
2. **Download** the segments with the best segment engine available:
   - key in manifest → ffmpeg or RE, no extra flags;
   - key in hand → **RE `--custom-hls-key`** (file:// playlist or local rewrite);
   - segments need impersonation or byte surgery → keep our own fetcher
     (`videplay-dl.mjs` (skill repo: embed-video-dl/scripts/; not in this repo), `missav-dl.py` (skill repo: embed-video-dl/scripts/; not in this repo)) and mux with ffmpeg.
3. **Mux** with ffmpeg (`-c copy`) / RE binary merge.

RE's `--urlprocessor-args` (README) is the documented bolt-on point if a segment fetch must
be rewritten (proxy that re-issues it through curl_cffi, strips stubs, etc.).

## Tool verdicts (short)

- **N_m3u8DL-RE 0.6.0** — best general engine outside yt-dlp: local playlists, key override,
  `-H` headers, variant selection, ranges, live flags, external `--custom-hls-method`
  (`SAMPLE_AES`, CENC via mp4decrypt/shaka), single-file Windows binary, MIT. Gap: no TLS
  impersonation, no page crypto (by design).
- **ffmpeg** — perfect fallback/muxer; AES-128 only when the key is reachable from the
  playlist (`rc=183` without it, checked outside this repo and cannot be reproduced here); no key CLI.
- **hlsdl** — AES-128 capable, no Windows binary, single-threaded; niche.
- **streamlink** — HLS only through site plugins; rejects raw m3u8 (`NoPluginError`).
- **lux / you-get / annie** — site extractors, not arbitrary-manifest tools; stale.
- **Playwright / patchright** — the only route that recovers blob:-iframe bytes (checked outside this repo; cannot be reproduced here); main-world
  hooks needed (`page.evaluate` is isolated world; inject `<script>` or `addInitScript`).
- **CDP alone** — URL discovery yes (`requestWillBeSent` sees blob-doc requests); blob byte
  channel no (`getResponseBody` fails media-typed/revoked blobs; checked outside this repo and cannot be reproduced here).
- **mitmproxy / Charles / Fiddler** — only where bytes hit the wire plainly; structurally
  blind to in-page crypto and blobs.
- **curl_cffi / tls-client / wreq** — TLS/JA3 impersonation without a browser; the missav
  route; JA4 absence and JS-challenge caveats in lane B.

## Unverified (carry-over from lanes)

- streamlink plugin internals not executed; hlsdl on Windows not run (no binary).
- patchright/nodriver/Camoufox anti-bot pass rates not self-tested; wreq/tls-client
  end-to-end not run.
- RE true cross-run resume, header propagation to segment GETs (not wire-captured), and
  SAMPLE-AES/CENC paths not exercised against a real payload.
- Public AES-128 test manifest swapped for a locally generated one (ffmpeg) after Mux/Apple
  samples proved unencrypted.
