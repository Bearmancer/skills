# Reading and extending the research references

- Start at `alternatives-verdict.md`, then follow its links to `hls-alternatives-cli.md`, `hls-alternatives-runtime.md` and `decrypt-mechanisms.md`.
- The lane files and `decrypt-mechanisms.md` are evidence. Tie each claim to a primary source (URL or file:line) or to a logged command, so the claim can be rechecked.
- Mark a claim that was not run as **UNVERIFIED**, and never promote it to a verdict. Each file keeps its own list: `alternatives-verdict.md` (`Unverified (carry-over from lanes)`), `hls-alternatives-cli.md` (`Could not verify`), `hls-alternatives-runtime.md` (`7. Unverified list`).
- Label an absence claim as one ("no TLS impersonation flag in help"), because an absence read from help text can be wrong.
- Record a new empirical result in the matching log section with the exact command and its exit code.
- Name sites with the shorthand V, M and B from `glossary.md`.
- The scripts these files name (`videplay-decrypt.mjs`, `videplay-dl.mjs`, `missav-dl.py`) live in `../scripts/`.
