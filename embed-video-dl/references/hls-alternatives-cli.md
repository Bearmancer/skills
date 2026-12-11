# Non-yt-dlp CLI downloaders for HLS-encrypted (EXT-X-KEY) video — source-cited inventory

Research lane A. Every capability line carries its primary source
(official repo README / source file:line / GitHub API). Lines marked **unverified** were not
run in this session's empirical phase (see § Empirical log). This complements
`docs/decrypt-mechanisms.md` (yt-dlp internals). No credentials used anywhere.

Pipeline question that matters most to this lab: **can the tool consume a LOCAL m3u8 that we
built ourselves after decrypting JS payloads, and inject a key we already hold?** Only two
tools say a clean yes: **N_m3u8DL-RE** and **ffmpeg** (and they differ — see verdict).

## Capability matrix

| Tool                            | AES-128 HLS              | master / variant select                                                                        | custom HTTP headers                   | TLS / JA3 impersonation     | key override (`--key`)                                                                                                           | decrypt beyond AES-128                               | segment post-proc / hooks                                                | live                     | resume / concurrency                                    | Windows                              | license      | last release (read from GitHub API outside this repo; cannot be reproduced here) | LOCAL m3u8 input                                                                         |
| ------------------------------- | ------------------------ | ---------------------------------------------------------------------------------------------- | ------------------------------------- | --------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------ | ------------------------ | ------------------------------------------------------- | ------------------------------------ | ------------ | -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| **N_m3u8DL-RE**                 | Yes                      | Yes (auto / regex / `--custom-range`)                                                          | Yes `-H` (per-name merge)             | **None**                    | Yes: `--custom-hls-key/iv/method`, `--key KID:KEY`                                                                               | Yes: AES_128(_ECB), SAMPLE_AES(_CTR), CENC, CHACHA20 | Yes: `--urlprocessor-args` ext. processors, mux-after-done, binary-merge | Yes (full live flags)    | Yes: `--thread-count`, `-mt`; tmp-dir reuse             | Yes (win-x64 single-file)            | MIT          | v0.6.0-beta 2026-06-28                                                           | **Yes** (checked outside this repo and cannot be reproduced here)                        |
| **ffmpeg** (native HLS demuxer) | Yes                      | Yes (all variants demuxed; pick via `-map`/`--var_stream_map` on muxer side, not CLI download) | Yes `-headers` / `-user_agent`        | **None**                    | **No CLI key flag** — key only via manifest `URI` (checked outside this repo and cannot be reproduced here: rc183 when URI-less) | SAMPLE-AES (TS) only                                 | Full re-encode/mux (not per-segment hooks)                               | Yes (`live_start_index`) | No (single-threaded segment fetch)                      | ubiquitous (gyan/zsnet builds)       | LGPL/GPL     | rolling tags (no GH release)                                                     | **Yes** (checked outside this repo and cannot be reproduced here; key must be reachable) |
| **hlsdl** (selsta)              | Yes                      | Yes `-b/-W/-H/-A`                                                                              | Yes `-h`,`-u`,`-C`,`-p`               | **None** (plain libcurl)    | Yes: `-K` force AES key (hex), `-k/-n` rewrite key URI                                                                           | SAMPLE-AES (TS), SAMPLE-AES-CTR recognized           | Minimal; `-d` prints openssl cmd                                         | Yes `-s/-i/-e`           | Concurrency **no** (README "Ideas: Multithreading")     | build-only (MSYS2/MSVC), no prebuilt | MIT          | no tagged GH release                                                             | likely file path **unverified**                                                          |
| **streamlink**                  | Yes (native, core)       | Yes (plugin + `-l`)                                                                            | Yes `--http-header`                   | **None** (requests/urllib3) | Yes `--hls-segment-key-uri` (URI override, not raw key)                                                                          | **No** — AES-128 only; other methods raise           | Yes `--postprocess` (**unverified**)                                     | Yes (`--hls-live-edge`)  | `--stream-segment-threads`, `--stream-segment-attempts` | pip + installer                      | BSD-2-Clause | 8.6.3 2026-10-29                                                                 | **No** — needs a site plugin (`NoPluginError`)                                           |
| **lux** (iawia002, ex-annie)    | Per-site extractors only | per-site                                                                                       | `--cookie`, referrer                  | **None**                    | No                                                                                                                               | No                                                   | aria2 + ffmpeg merge                                                     | some sites               | Yes (resume, `--threads`)                               | yes (scoop/choco/gh)                 | MIT          | v0.24.1 2024-05-06                                                               | No (site tool)                                                                           |
| **you-get**                     | via ffmpeg hand-off      | per-site                                                                                       | `--referer`,`--user-agent`,`--cookie` | **None**                    | No                                                                                                                               | ffmpeg-limited                                       | ffmpeg join                                                              | per-site                 | limited                                                 | any `python you-get`                 | MIT          | v0.4.1743 2025-01-04                                                             | No generic (unverified)                                                                  |
| **m3u8dl-cli** (nilaoda)        | Yes (shares M3U8DL core) | Yes                                                                                            | Yes                                   | **None**                    | Yes                                                                                                                              | Yes (core)                                           | mux                                                                      | Yes                      | Yes                                                     | yes (ships w/ M3U8DL)                | MIT          | see N_m3u8DL core                                                                | **Yes** (same engine) — **unverified** this session                                      |

## Primary-source references

GitHub API values (repo/license/activity), read outside this repo and cannot be reproduced here, from `https://api.github.com/repos/<owner>/<repo>`:

- nilaoda/N_m3u8DL-RE — MIT, pushed 2026-11-23, latest release `v0.6.0-beta` (2026-06-28), 9.1k★. Assets incl. `N_m3u8DL-RE_v0.6.0-beta_win-x64_20260629.zip`.
- selsta/hlsdl — MIT, pushed 2026-10-02; `releases/latest` empty (no tagged release).
- streamlink/streamlink — BSD-2-Clause, pushed 2026-12-03, release `8.6.3` (2026-10-29), 12k★.
- iawia002/lux — MIT, pushed 2026-03-29, release `v0.24.1` (2024-05-06). (lux is the renamed annie — README `<h1>Lux</h1>`; the project was formerly `iawia002/annie`.)
- soimort/you-get — LICENSE.txt = MIT (verified text: "MIT License", © 2012-2024 Mort Yao), pushed 2026-11-15, release `v0.4.1743` (2025-01-04). API spdx reads NOASSERTION because the file is `LICENSE.txt`.
- FFmpeg/FFmpeg — LGPL/GPL (`NOASSERTION` via API), active (pushed 2026-12-07); ships tags, not GitHub "releases". Build checked outside this repo and cannot be reproduced here: ffmpeg 9.1 (gyan full build).

### N_m3u8DL-RE — leading candidate

README: <https://github.com/nilaoda/N_m3u8DL-RE/blob/main/README.md>; options also in `N_m3u8DL-RE --help`.

- **Local input**: `Arguments: <input>  Input Url or File` (help) — file or URL. Checked outside this repo and cannot be reproduced here.
- **Key override**: `--custom-hls-key <FILE|HEX|BASE64>`, `--custom-hls-method (AES_128|AES_128_ECB|CENC|CHACHA20|NONE|SAMPLE_AES|SAMPLE_AES_CTR|UNKNOWN)`, `--custom-hls-iv`, `--custom-hls-scope (ALL|VIDEO|AUDIO)` — README:211-214,252. Separate DRM path `--key KID:KEY` + `--key-text-file` + `--decryption-engine FFMPEG|MP4DECRYPT|SHAKA_PACKAGER` — README:201-208. Checked outside this repo and cannot be reproduced here: `--custom-hls-method AES_128 --custom-hls-key <hex> --custom-hls-iv 0x<hex>` decrypted a local URI-less manifest (see empirical).
- **Headers**: `-H/--header`, merged per-name, CLI overrides config — README:67,191.
- **Beyond AES-128**: SAMPLE_AES/CENC/CHACHA20 via `--custom-hls-method` + external decrypt engines.
- **Hooks / post-processing**: `--urlprocessor-args` (string passed to external "URL Processor"), `--mux-after-done`, `--binary-merge`, `--custom-range`, `--ad-keyword` — README:200,256; help.
- **Live**: `--live-perform-as-vod`, `--live-real-time-merge`, `--live-pipe-mux`, `--live-record-limit`, `--live-wait-time`, `--live-take-count` — help.
- **Concurrency**: `--thread-count` (default 8), `-mt/--concurrent-download`, `--download-retry-count` — help. **Resume**: reuses `--tmp-dir`, skips already-fetched segments (README:103 dir-reuse) — **empirically unverified** (no explicit resume flag).
- **TLS/JA3 impersonation**: none. .NET `HttpClient`; no `--impersonate`-style flag in help — **absence-based**.
- **Windows**: win-x64/win-arm64/NT6.0-x86 single-file zips (release assets); PowerShell completion embedded, cmder for legacy terminals, config at `%APPDATA%\N_m3u8DL-RE\config.conf` — README:13,29,54.

### ffmpeg — native HLS demuxer

Source `libavformat/hls.c`: <https://github.com/FFmpeg/FFmpeg/blob/master/libavformat/hls.c>

- **Only two key types**: `KEY_AES_128`, `KEY_SAMPLE_AES` (hls.c:76-77). EXT-X-KEY mapping METHOD=AES-128→KEY_AES_128, SAMPLE-AES→KEY_SAMPLE_AES (hls.c:1098-1101). No CENC / CHACHA20 / SAMPLE-AES-CTR in the HLS key path.
- **IV**: from `IV=0x…` hex else defaults to segment sequence number (hls.c:1102-1104, 1162-1167, 1248-1253).
- **Key fetch**: AES-128 segment opened via `crypto:` protocol with the fetched key + iv (hls.c:1705-1723). The key bytes come from the manifest `URI` resolved by the same opener (so a relative/local file URI works) — **there is no command-line key value**. Checked outside this repo and cannot be reproduced here: a URI-less local manifest → rc183 (cannot decrypt).
- **Headers**: `-headers`, `-user_agent`, `-referer`; `-allowed_extensions` for file: key/segment reads. Live via demux; single-threaded segment pull; no resume.
- Local m3u8: yes (read `enc_uri.m3u8` in temp and produced valid output) — checked outside this repo and cannot be reproduced here.

### hlsdl — selsta/hlsdl

README: <https://github.com/selsta/hlsdl/blob/master/README.md>; `src/main.c`.

- AES-128 + SAMPLE-AES for MPEG-2 TS; EXT-X-MAP + separate-audio/SAMPLE-AES unsupported (README:4,76). Method enum strings: `AES-128`,`SAMPLE-AES`,`SAMPLE-AES-CTR` (main.c:27-29) — CTR _recognized_; real CTR decryption **unverified**.
- Key: `-K` force AES key value (hexstring) (README:113); `-k/-n` find/replace key URI (README:105-107).
- Headers: `-h` custom header, `-u` UA, `-C` cookie (Netscape), `-p` proxy (README:99-137). Variant: `-b/-W/-H/-A`. Live: `-s/-i/-e`. **Single-threaded** ("Ideas: Multithreading", README:147). Windows: build via MSYS2/MSVC, no prebuilt binary; no tagged release.

### streamlink — core HLS, no site plugin for raw URLs

Source `src/streamlink/stream/hls/hls.py`, `.../hls/m3u8.py`, `src/streamlink/session/session.py`.

- **Native AES-128**: `create_decryptor` — `if key.method != "AES-128": raise StreamError("Unable to decrypt cipher …")` (hls.py:141-143); decrypts with `AES.new(key, MODE_CBC, iv)` + `unpad(...,"pkcs7")` (hls.py:178-183,330-331). So any HLS AES-128 is handled by the stream layer, not per-site code.
- **Key-URI override**: `self.key_uri_override = options.get("hls-segment-key-uri")` → `--hls-segment-key-uri` rewrites where the key is fetched (hls.py:127,145-159); `--hls-passthrough`-style `passthrough_encrypted` skips decrypt (hls.py:300). EXT-X-KEY parse incl. KEYFORMAT/KEYFORMATVERSIONS (m3u8.py:350-368).
- **Raw/local m3u8: NO.** `resolve_url` → `NoPluginError` when no plugin `match_url`s the URL (session.py:95-125). Streamlink cannot be pointed at an arbitrary/local m3u8; it needs a site plugin to hand it an `HLSStream`. **This disqualifies streamlink for our local-manifest pipeline**, even though its AES-128 core is good.

### lux / you-get — site extractors, not generic m3u8 tools

- lux README "Download anything else" (lux.README.md:185-203): a bare URL is downloaded **directly as a single file** ("Site: Universal … image/jpeg"), _not_ parsed/decrypted as an m3u8. HLS/AES-128 only inside supported-site extractors; no custom-key path, no arbitrary/local manifest input. Resume/threads/referrer/cookies/aria2 all apply to those site streams (README TOC 39-57).
- you-get: ffmpeg required to "download and join videos streamed in multiple parts" (youget.README.md:264) — HLS AES-128 rides ffmpeg's demuxer; no key override; site-centric; stagnant releases.

### m3u8dl-cli / M3U8-Downloader — same author/core

`nilaoda/M3U8-Downloader` returns empty via API (repo renamed); the current core is the N_m3u8DL-RE "M3U8DL" library. `m3u8dl-cli` is the ffmpeg-invokable wrapper of that engine (same AES-128/SAMPLE_AES/CENC behavior, same MIT, ships with M3U8DL builds). **Not independently re-tested this session — unverified**; treat capability as = N_m3u8DL-RE core.

## Empirical log (Windows / git-bash; run outside this repo in %TEMP%\hls-alts, not reproducible here)

Binary: downloaded `N_m3u8DL-RE_v0.6.0-beta_win-x64_20260629.zip` (5,477,475 B, HTTP 200), extracted with `unzip`. ffmpeg 9.1 already on PATH. OpenSSL 3.5.9.

1. **N_m3u8DL-RE `--help`** — exit **0**; self-contained (bundled .NET), no runtime install needed. Full option list captured (basis for the flags cited above).

2. **Real HLS download (mux public test stream).**
   `N_m3u8DL-RE <mux 240p media playlist> --custom-range 0-1 --binary-merge --thread-count 2 --tmp-dir tmpA --save-dir outA --save-name testmux --disable-update-check --no-log`
   → exit **0**, produced `outA/testmux.ts` = **689,020 bytes**; ffprobe: duration 20.00 s, h264 320x184 + aac (HE-AAC). Master-list path also checked outside this repo and cannot be reproduced here: pointing at the master + `--auto-select -H "Referer: …" -H "User-Agent: …"` parsed **5 variants** (1080p…240p), applied `--custom-range 0-2`, accepted both headers, exit **0** (`--skip-download`). So master/variant selection + header acceptance + range + concurrency were checked outside this repo only. Header application to _segments_ not separately observed (**unverified** beyond flag acceptance).

3. **Local AES-128 m3u8 + key override (the pipeline-critical test).** Built `locB/`: ffmpeg testsrc → 3× 2 s `clear_*.ts` → `openssl enc -aes-128-cbc` (CBC+PKCS7 = HLS AES-128) → hand-written manifest with `METHOD=AES-128,IV=0x…02` and **no `URI`**.
   - **Negative** `N_m3u8DL-RE locB/enc.m3u8 --binary-merge` → RE logs `ERROR: Failed to get KEY, ignore` + `An unrecognized encryption method is detected, binary merging is automatically enabled`; output `nokey.ts` is **undecryptable** (ffprobe: "Invalid data found"). exit 0 (it does not treat it as fatal).
   - **Override** `N_m3u8DL-RE locB/enc.m3u8 --custom-hls-method AES_128 --custom-hls-key 000102030405060708090a0b0c0d0e0f --custom-hls-iv 0x00000000000000000000000000000002 --binary-merge` → logs `METHOD changed from AES-128 to AES_128`, exit **0**, output `okkey.ts` = **154,912 bytes**, ffprobe: h264 320x184, duration 6.00 s. **Key override + local-manifest input checked outside this repo and cannot be reproduced here.**
   - **Native local-URI fetch** on a second manifest with `URI="enc_key.bin"` (key reachable as a relative file), no override → RE exit **0**, `uri.ts` = 154,912 B, 6.00 s. RE fetches a local key file like a remote one.
   - **ffmpeg comparison:** same URI-less `enc.m3u8` → exit **183**, "Invalid data found when processing input" (cannot decrypt, no CLI key). With `enc_uri.m3u8` (URI key reachable) + `-allowed_extensions ALL` → exit **0**, `ff_uri.mp4` duration 6.00 s. Confirms ffmpeg's key path is manifest-URI-only. (A clear mux stream via ffmpeg `-user_agent … -c copy -t 8` → exit 0, `ff_clear.mp4` 169,916 B.)

   Caveat (honest): the hand-built fixture CBC-encrypts each whole segment independently, so ffprobe prints a `Packet corrupt` warning on each file's trailing short packet. Same artifact appears for both RE and ffmpeg → it is a property of the synthetic fixture (real HLS pads to TS-packet boundaries), not a tool defect; durations/codecs/resolutions are valid in all decrypted outputs.

## Could not verify

- hlsdl: no prebuilt Windows binary in scope → not installed/runned; local-file input, `-K` key force, and SAMPLE-AES-CTR decryption are **unverified**.
- streamlink: not installed/runned; `--hls-segment-key-uri`, `--postprocess`, `--stream-segment-threads` behavior are **source/doc-level only**; raw/local m3u8 rejection is source-verified (session.py:104,125) but not executed.
- N_m3u8DL-RE: TLS/JA3 impersonation = none (absence of flag, not a network fingerprint test); actual download **resume** across interrupted runs not exercised; header propagation to per-segment GETs not captured on the wire.
- m3u8dl-cli / M3U8-Downloader core: not run this session.
- Real SAMPLE-AES / CENC / CHACHA20 payloads (only AES-128 path was executed).

## Verdict (5 lines)

1. **Base the pipeline on N_m3u8DL-RE** — it is the only widely-used CLI that consumes a LOCAL m3u8 _and_ takes a key we already hold (`--custom-hls-method AES_128 --custom-hls-key <hex>`), checked end-to-end outside this repo and cannot be reproduced here, with variant selection, `-H` headers, concurrency, live flags, and a Windows single-file binary, all MIT.
2. It also uniquely covers **beyond AES-128** (SAMPLE_AES / CENC / CHACHA20 via `--custom-hls-method` + mp4decrypt/shaka/ffmpeg engines) and offers **external URL/Raw-Data processor hooks** (`--urlprocessor-args`) — the closest thing to a segment pre/post-processing API in any non-yt-dlp CLI.
3. **ffmpeg is the fallback, not the base**: native AES-128 + SAMPLE-AES(TS) is solid and universally available, but it has **no CLI key injection** — the key must be reachable via a manifest `URI` (we'd have to write a key file and set the URI, or re-mux), so our decrypt-then-hands-off flow is clunkier than RE's flag.
4. **streamlink is disqualified for raw input** (needs a site plugin, `NoPluginError`), and **hlsdl** is single-threaded with no Windows build; **lux/you-get** are site extractors that don't take an arbitrary/local encrypted manifest.
5. **Shared weakness of all of them vs yt-dlp: no TLS/JA3 impersonation** — so any site gating on TLS fingerprint still needs our own header/UA spoofing or a browser hop; RE's `--urlprocessor-args` is where we'd bolt custom fetch/decrypt logic if needed.
