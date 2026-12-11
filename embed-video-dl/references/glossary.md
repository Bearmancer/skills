# embed-video-dl references: glossary

Terms the reference files use. Each term has one meaning.

| Term       | Meaning                                                                                                                                                                                                  |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| V          | videplay embed: CryptoJS `{pox,dp}` page-side decrypt to an m3u8, behind a `document.write` closure and a DevtoolsDetector shim.                                                                         |
| M          | missav.ws: Cloudflare plus the surrit CDN, `.jpeg`-named segments that are plain MPEG-TS, passed by `curl_cffi` with `impersonate="chrome"`. Checked outside this repo; not reproducible here.           |
| B          | bestjavporn: encrypted `/api/play` JSON and an obfuscated `cast.js` that mounts a revoked `blob:` iframe.                                                                                                |
| Lane A     | The source-cited survey of CLI downloaders for `EXT-X-KEY` HLS and its AES-128 key-override log: `hls-alternatives-cli.md`.                                                                              |
| Lane B     | The survey of browser automation, traffic capture, TLS-impersonating clients and JS hosts, plus the per-case route for V, M and B: `hls-alternatives-runtime.md`.                                        |
| UNVERIFIED | A claim that was not run. It never becomes a verdict.                                                                                                                                                    |
| carry-over | A claim a lane file marked UNVERIFIED, repeated in the `Unverified (carry-over from lanes)` section of `alternatives-verdict.md`, so the verdict stays honest. It is not a result and not a new finding. |
