# Get the manifest from a browser

For a page whose source holds no manifest: the player builds the URL at run time. Work through the next three sections in order until one gives a manifest URL, then go to [step 3](../SKILL.md#3-check-the-manifest); when none does, report what each one showed and stop. The sections after them are special cases. On a machine with neither `browse` nor a Playwright browser, stop: report the hunt's output and that a browser is needed.

## Open the embed

Use the `browse` CLI, which drives the user's own Vivaldi. Vivaldi must be open, and `browse status` must show the relay running and the extension connected.

```
browse navigate <embed URL>
browse execute --tab <id> --code '<js>'
```

`navigate` prints the tab id, and `execute` gives your code a Playwright-style `page`. Without `browse`, or for hooks that must run before the page's own scripts, use Playwright.

Open the embed URL as its own tab, not the page around it: a cross-origin or sandboxed iframe reads as `contentDocument` null.

## Read what the player loaded

1. **Start the player from code**, because an ad overlay catches real clicks (`X is on top of it`): `page.evaluate(() => document.querySelector(".play-button").click())`.
2. **Wait about 8 seconds**, then list what the tab fetched:

   ```js
   page.evaluate(() => performance.getEntriesByType("resource").map(e => e.name).filter(u => /m3u8|mp4|mpd/.test(u)));
   ```

   JWPlayer fetches its manifest as soon as it is set up, so the URL is usually here.

## Hook the page's own code

When the list is empty, catch the URL where the page makes it.

**Hooks must live in the page's main world.** In `browse`, `page.evaluate` runs in an isolated world: it shares the DOM, but page scripts never see a `fetch` or `CryptoJS` it replaces. Insert a `<script>` element that writes what it finds to a DOM attribute, and read the attribute back with `evaluate`. In Playwright, `page.addInitScript` runs in the main world before any page script.

Hook `fetch`, `XMLHttpRequest`, `URL.createObjectURL` and `SourceBuffer.prototype.appendBuffer` before the player loads.

### Capture a decrypt call

For a payload decrypted in the page with CryptoJS, record the real call before you guess at keys: on videplay the visible string was not the key, and every guess at its shape failed.

1. Serve a local copy of the embed page with your own `<script defer>` directly after the CryptoJS tag. There it runs once CryptoJS exists and before the player decrypts on `DOMContentLoaded`. A `defineProperty` setter misses a `var CryptoJS`, and a polling loop runs too late.
2. In it, wrap `CryptoJS.AES.decrypt`. Record the second argument (a plain string is a passphrase, not a key), the config's IV, salt and mode, and the result as `.toString(CryptoJS.enc.Utf8)`.
3. Repeat the call outside the browser. `scripts/videplay-decrypt.mjs` is the worked example for a CryptoJS passphrase. `BAD_DECRYPT` means the wrong key, passphrase or key derivation, not damaged data.

When a secret guard rejects a key or ciphertext on the command line, fetch it inside the page or read it from a file.

## Blob bytes

A `blob:` URL works only in the page that made it, and only until the page revokes it. Its bytes never cross the network, so a proxy such as mitmproxy cannot see them.

- **Keep the object, not the URL:** the `createObjectURL` hook receives the `Blob`, which stays readable after the URL is revoked. A `MediaSource` gives its bytes to the `appendBuffer` hook instead.
- **Watch requests from inside a blob frame:** Playwright's `request` and `response` events report them, bodies included, and the manifest is often among them.
- **CDP reads HTML blobs only:** `Network.getResponseBody` returned the body of a `text/html` blob document, and nothing for a media blob or a revoked one.
- **Use absolute URLs** in a fetch from inside a blob document, which has no base path.

Bytes that start with `#EXTM3U` are the manifest: save them and take the local-file row of [downloaders.md](downloaders.md#pick-the-tool). Save any others as the video and go to [step 5](../SKILL.md#5-verify-and-report).

## Server-encrypted players

The mark is `data-mpu` on `#video-player` and a POST to `/api/play/` (a GET answers 405), as on bestjavporn.com. Both the attribute and the reply are encrypted, and an obfuscated script (`cast.js` there) decrypts them and mounts a `blob:` iframe that it then revokes.

Nothing in the source is a shortcut, and a revoked iframe has no address to open as a tab. Use Playwright:

1. Add the hooks above with `page.addInitScript`, which also runs in child frames, and start the player.
2. In each of `page.frames()`, list the performance entries and read the `src` of the `<video>` and the sources of the JWPlayer.
3. Read what the hooks caught.

Reverse the script only when all three give nothing. Nobody has yet run this route to a finished download.

## When the site detects automation

`browse` drives a real browser, so try it first. The stealth builds (patchright, nodriver, Camoufox) are untested here: say so if you use one, and report what it got past.
