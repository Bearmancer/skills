# Title restyle (existing library)

For a merged library with default or incoherent titles or the old naming style:

1. **Survey** every MKV (segment title via `mkvmerge -J`, global TITLE via
   `mkvextract tags`) and folder name.
2. **Map** each folder and file to its new name and get owner approval.
3. **Apply** with `scripts/Apply-Restyle.ps1` and the mapping JSON (`-PreflightOnly` and
   `-VerifyOnly` modes). It edits metadata and names without re-merging.
4. **Verify** with step 4 of the pipeline.
