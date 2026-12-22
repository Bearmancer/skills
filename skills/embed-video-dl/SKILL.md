---
name: embed-video-dl
description: "Download video from an embed-based tube site when yt-dlp fails (Unsupported URL): find the embed, m3u8 or encrypted stream, then fetch it. Needs a shell with yt-dlp, N_m3u8DL-RE or ffmpeg."
---

# Embed video download

A tube page hides its video behind a chain of **hops**: page → embed → manifest → file. Take one hop at a time, starting from what the user already has: with a manifest in hand, start at step 3.

`<skill dir>` is the folder that holds this file. The `.mjs` scripts run on `bun`. In PowerShell, write `curl.exe` for `curl`.

## Rules

1. **Evidence for every hop.** Quote the HTTP status or the matched snippet. Report a hop you could not verify as unverified.
2. **Resolve fresh.** Payloads, manifest hosts and tokens change on every page load, and a token works only on the host that issued it. Extract again right before each download.
3. **Proof first.** A **proof** is a few seconds of video that pass step 5. Download the full video only when the user asked for the file, and after a proof. When they asked only for the link, step 3 is enough.
4. **Stop and report at DRM or DASH** (an `.mpd` manifest).

## 1. Take a known route

| Site                                      | Route                                                                                                                                    |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `javcc.me`, or a videplay embed elsewhere | `bun <skill dir>/scripts/videplay-dl.mjs <javcc.me page URL, or the embed URL> <new folder> [max segments]`                              |
| `missav.ws`                               | `uv run <skill dir>/scripts/missav-dl.py <page URL> <new folder> [max segments] [height]`, after `uv pip install curl_cffi` once         |
| `bestjavporn.com`                         | [Server-encrypted player](references/browser-capture.md#server-encrypted-players). The same film on `javcc.me` is the shorter way to it. |

For a proof, set max segments to 3; `0`, or leaving it out, means all. Each script writes `stream.ts`, and `stream.mp4` when ffmpeg is present.

- **Folder:** each run needs a new or empty one.
- **Quality:** both take the best variant. For another, give `missav-dl.py` a height such as `720p`.
- **Result:** exit 0 means that every segment asked for is in the video. Otherwise the last line names the hop that failed.
- **`guess:`** means that `missav-dl.py` found no address of the site's own: check that it is the right film.
- **Manifest URL**, for a videplay link or the report: `bun <skill dir>/scripts/videplay-decrypt.mjs "<javcc.me page URL, or the embed URL>"`.

After a download, go to step 5. After a failure, act on the first row that matches:

| Last line                           | Next                                                                      |
| ----------------------------------- | ------------------------------------------------------------------------- |
| `stopped at DRM`                    | Stop and report.                                                          |
| `stopped: this script cannot join`  | Take the URL it names to step 3.                                          |
| `failed at the remux`               | Probe `stream.ts` as in step 5 and report what it holds.                  |
| `failed at segment`                 | Run the script again for a fresh token. The second time, report the line. |
| HTTP 401, 403, 429 or 503           | [Get past a block](#get-past-a-block).                                    |
| `0 variants at` a height, or exit 2 | Change what the line says and run it again.                               |
| anything else                       | The site has probably changed: go to step 2.                              |

## 2. Hunt for the manifest

```
bun <skill dir>/scripts/m3u8-hunt.mjs "<url>"
```

Act on the first row that matches its output:

| Output                                                         | Next                                                                                                                                                                                                                                                     |
| -------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `BLOCKED`                                                      | [Get past a block](#get-past-a-block).                                                                                                                                                                                                                   |
| `HTTP` and a status                                            | The page did not load: check its address, and report the status when it is right.                                                                                                                                                                        |
| `marker> pox`                                                  | A videplay embed: use its route in step 1. When that route has already failed, take the URL that `videplay-decrypt.mjs` prints to step 3; if it prints `0 candidates`, [capture the decrypt call](references/browser-capture.md#capture-a-decrypt-call). |
| an `.m3u8` URL                                                 | Step 3.                                                                                                                                                                                                                                                  |
| `embed>`                                                       | A click-to-load player: hunt that URL.                                                                                                                                                                                                                   |
| `marker> data-mpu=` or `api/play/`                             | [Server-encrypted player](references/browser-capture.md#server-encrypted-players).                                                                                                                                                                       |
| an `.mpd` URL                                                  | DASH: stop and report.                                                                                                                                                                                                                                   |
| an `.mp4` URL, or `video>`                                     | Step 4. When its name or length says preview or trailer, read on down the table.                                                                                                                                                                         |
| `iframe>`                                                      | Hunt each one. An ad frame shows no player marker.                                                                                                                                                                                                       |
| `0 candidates`, another marker, or nothing a row above settles | Read the source, `curl -sS -L -A "Mozilla/5.0" "<url>"`, for an address the script does not know, and hunt a `b64>` URL that looks like a player. With none left, [use a browser](references/browser-capture.md).                                        |

Done when you hold a manifest or `.mp4` URL and the snippet it came from.

## 3. Check the manifest

1. **It answers:** `curl -sS -i <manifest>` shows 200 and `#EXTM3U`. On a 403, add `-e <embed URL>`; if that fails too, go to [downloaders.md](references/downloaders.md).
2. **It is not DRM:** `yt-dlp -g <manifest>` prints the best variant's playlist, on two lines when the audio is separate, or an error that says `DRM protected`. A printed URL does not rule DRM out: fetch it and read its `#EXT-X-KEY` line. Go on with no such line, or with `METHOD=AES-128` and no `KEYFORMAT` or `KEYFORMAT="identity"`. An `skd://` key or any other `KEYFORMAT` is DRM: stop. `yt-dlp --simulate` passes some DRM streams, so it does not settle this. For any other method, see [the limits](references/downloaders.md#limits-that-cost-time).
3. **Its segments are video:** probe the first segment of that playlist:

   ```
   ffprobe -v error -show_entries stream=codec_name -of csv=p=0 <segment URL>
   ```

   An image codec such as `png` means [disguised segments](references/downloaders.md#disguised-segments), which yt-dlp saves as an unplayable file with exit code 0. With an `#EXT-X-KEY` or `#EXT-X-MAP` line, one segment cannot be probed alone: rely on the proof.
4. **yt-dlp accepts it:** `yt-dlp --simulate <manifest>` passes.

## 4. Download

- **HLS**, plain or with an AES-128 key the playlist links to; yt-dlp fetches the key itself:

  ```
  yt-dlp -N 4 --abort-on-unavailable-fragments -o "<new folder>/<name>.%(ext)s" <manifest>
  ```

  Without the abort option, yt-dlp skips a segment it cannot fetch and still exits 0. A segment that keeps failing usually means an expired token: extract again.
- **MP4:** `yt-dlp <url>`, or `aria2c`.
- **Anything else** (a key you hold, a 403, disguised segments): [downloaders.md](references/downloaders.md).

For a proof, add `--download-sections "*0-10"` and name the file `<name>-proof`: yt-dlp skips a name that already exists. If the option fails on segments with an odd extension, see [disguised segments](references/downloaders.md#disguised-segments).

## 5. Verify and report

```
ffprobe -v error -show_entries format=duration:stream=codec_name,height <file>
```

Done when the downloader reported success, and the file shows a video codec and a duration that matches the `#EXTINF` values you downloaded. Both halves count: a segment lost in the middle leaves the duration as it was, and only the downloader knows of it.

Report for each site: how the manifest was found (known route, hunt, browser or decrypt), the manifest URL, its status and first lines, the `--simulate` result, and the file's duration and height. For a link only, leave out the file; for a stop, name the hop and the line that stopped you.

## Get past a block

A page that answers 403 or a Cloudflare challenge usually judges the client's TLS fingerprint. Go down this list and report the level that worked:

1. `curl_cffi`, installed as in step 1, from a script run with `uv run`: `requests.get(url, impersonate="chrome", headers={"referer": page_url})`, after `from curl_cffi import requests`.
2. `zenrows/scrape`; the web-mcp-routing skill covers that server.
3. [A real browser](references/browser-capture.md).

Save the HTML that 1 or 2 returns and give `m3u8-hunt.mjs` its path; a relative address it prints belongs to the page's own URL. A blocked manifest or segment is a case in [downloaders.md](references/downloaders.md).
