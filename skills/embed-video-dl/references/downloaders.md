# When plain yt-dlp is not enough

Check every result with [step 5](../SKILL.md#5-verify-and-report).

## Pick the tool

| Situation                                                                | Tool                                                                                                                                                                                                                                                            |
| ------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| You hold the AES-128 key, and the playlist has no key URI or a dead one  | `yt-dlp --extractor-args "generic:hls_key=<hex key>,<hex IV>" <manifest>`. Leave out the IV when the playlist gives one.                                                                                                                                        |
| The same, for a proof, or when a guard rejects a key on the command line | `N_m3u8DL-RE <manifest> --custom-hls-method AES_128 --custom-hls-key <key file> --auto-select --save-dir <new folder>`. The key file holds the 16 raw bytes. Add `--custom-hls-iv 0x<hex>` when the playlist gives no IV, and `--custom-range 0-2` for a proof. |
| The playlist is a local file                                             | N_m3u8DL-RE takes the path. yt-dlp takes `--enable-file-urls "file:///<full path>"`.                                                                                                                                                                            |
| 403 because of the TLS fingerprint                                       | `yt-dlp --impersonate chrome --referer <page URL> <manifest>`. If it still fails, fetch the playlist and segments with `curl_cffi`, as `scripts/missav-dl.py` does.                                                                                             |
| 403 for want of a header                                                 | `yt-dlp --add-headers "<Name>:<value>"`, or N_m3u8DL-RE `-H "<Name>: <value>"`. Whether N_m3u8DL-RE sends it with the segments too is unconfirmed.                                                                                                              |
| Segments that carry another file type                                    | [Disguised segments](#disguised-segments)                                                                                                                                                                                                                       |
| `blob:` URL                                                              | [Read the bytes in the page](browser-capture.md#blob-bytes): no downloader can open one.                                                                                                                                                                        |

## Disguised segments

Some hosts dress MPEG-TS segments as images to stop scrapers. MPEG-TS repeats the byte `0x47` every 188 bytes, so find the first offset in a segment where it does. One `0x47` proves nothing, because `GIF` starts with it too:

- **At byte 0:** only the file extension lies. yt-dlp copes; for a local copy, ffmpeg needs `-allowed_extensions ALL` before `-i`.
- **Further in:** a stub comes first. In a script of your own, cut each segment at its offset and join them in order, then run `ffmpeg -i stream.ts -c copy stream.mp4`. `scripts/videplay-dl.mjs` does all of this for a videplay embed: copy its fetch, cut and join.
- **Nowhere:** it is not MPEG-TS. Report the first bytes and stop.

`--download-sections` fails on the second kind and has failed on the first. When it does, fetch the first three segments yourself for a proof.

## Limits that cost time

- **Page crypto:** no downloader has an option for it. Get the manifest URL out of the page first.
- **ffmpeg** takes a key only through the playlist's key URI; without one it exits with 183. To use it, save the key as a file, name that file in the `URI`, and pass `-allowed_extensions ALL`.
- **N_m3u8DL-RE** cannot imitate a browser's TLS. With no key it logs `Failed to get KEY` and still exits 0.
- **An `#EXT-X-KEY` method other than AES-128** is untested here. Say so if you try one.

## Shell traps

- PowerShell takes one `%` in a yt-dlp template: `%%(ext)s` becomes part of the file name.
- `yt-dlp --cookies-from-browser vivaldi` fails while Vivaldi runs (`Could not copy Chrome cookie database`). Ask the user to close it when a site needs their login.
