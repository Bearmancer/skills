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
| `missav.ws`                               | `uv run <skill dir>/scripts/missav-dl.py <page URL> <new folder> [max segments] [resolution]`, after `uv pip install curl_cffi` once     |
| `bestjavporn.com`                         | [Server-encrypted player](references/browser-capture.md#server-encrypted-players). The same film on `javcc.me` is the shorter way to it. |

For a proof, set max segments to 3; `0`, or leaving it out, means all. Each script writes `stream.ts`, and `stream.mp4` when ffmpeg is present.

- **Give a new folder every time:** a script joins every `seg-*.ts` in its folder into the video, then deletes them.
- **Quality:** `videplay-dl.mjs` takes the first variant the manifest lists, which may not be the best. `missav-dl.py` takes the variant whose line contains the resolution (`720p` unless you name one), or the last one listed when none does.
- **Failure:** go by the output, since a script can fail and exit 0. A line starting with `0 `, fewer segments `downloaded` than asked for, and `ffmpeg remux skipped/failed` are failures.
- **Manifest URL**, for a videplay link or the report: `bun <skill dir>/scripts/videplay-decrypt.mjs <embed URL>`. For a `javcc.me` page, step 2 finds the embed URL without a download.

After a download, go to step 5. When a route fails, the site has probably changed: go to step 2.

## 2. Hunt for the manifest

```
bun <skill dir>/scripts/m3u8-hunt.mjs <url>
```

Act on the first row that matches its output:

| Output                                                         | Next                                                                                                                                                                                                                                                                                                                                                                          |
| -------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `marker> let pox`                                              | A videplay embed: use its route in step 1. When that route has already failed, take the URL that `videplay-decrypt.mjs` prints to step 3; if it prints `0 candidates`, [capture the decrypt call](references/browser-capture.md#capture-a-decrypt-call).                                                                                                                      |
| an `.m3u8` URL                                                 | Step 3. The script cuts a URL at `?`, so take any query string from the page source.                                                                                                                                                                                                                                                                                          |
| `b64js>` that sets `defaultUrl`                                | A click-to-load player. Hunt the embed URL it sets, which is also on a `b64>` line. The script cuts `b64js>` lines short, so a `b64>` URL that looks like a player counts too.                                                                                                                                                                                                |
| `marker> data-mpu=` or `api/play/`                             | [Server-encrypted player](references/browser-capture.md#server-encrypted-players).                                                                                                                                                                                                                                                                                            |
| an `.mpd` URL                                                  | DASH: stop and report.                                                                                                                                                                                                                                                                                                                                                        |
| an `.mp4` URL                                                  | Step 4. When its name or length says preview or trailer, read on down the table.                                                                                                                                                                                                                                                                                              |
| `BLOCKED`                                                      | [Get past a block](#get-past-a-block).                                                                                                                                                                                                                                                                                                                                        |
| `0 candidates`, another marker, or nothing a row above settles | Fetch the source with `curl -sS -i -A "Mozilla/5.0" <url>`. A 403 or 503 is [a block](#get-past-a-block). Otherwise look for what the script skips: the `src` of each `<iframe>`, `<video>` and `<source>`, and URLs whose slashes are escaped as `\/`. Hunt each iframe; an ad frame shows no player marker. With none left, [use a browser](references/browser-capture.md). |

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
ffprobe -v error -show_entries format=duration:stream=codec_name,height,r_frame_rate,avg_frame_rate <file>
```

Done when it shows a video codec, a duration that matches the `#EXTINF` values you downloaded, and an average frame rate close to `r_frame_rate`. A lost segment at the end shortens the file; one in the middle only lowers the average, and `videplay-dl.mjs` saves an error page as a segment without a word.

Report for each site: how the manifest was found (known route, hunt, browser or decrypt), the manifest URL, its status and first lines, the `--simulate` result, and the file's duration and height. For a link only, leave out the file; for a stop, name the hop and the line that stopped you.

## Get past a block

A page that answers 403 or a Cloudflare challenge usually judges the client's TLS fingerprint. Go down this list and report the level that worked:

1. `curl_cffi`, installed as in step 1, from a script run with `uv run`: `requests.get(url, impersonate="chrome", headers={"referer": page_url})`, after `from curl_cffi import requests`.
2. `zenrows/scrape`; the web-mcp-routing skill covers that server.
3. [A real browser](references/browser-capture.md).

Save the HTML that 1 or 2 returns and hunt the copy: `m3u8-hunt.mjs` accepts `file:///<full path>`. A blocked manifest or segment is a case in [downloaders.md](references/downloaders.md).
