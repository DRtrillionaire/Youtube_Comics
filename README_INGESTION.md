# Source Ingestion: How to get panels into the pipeline

This project expects comic panels as images under:

- `data/panels/{story}/{kind}/panel_XX.png`
  - `{story}`: e.g., `Final_Crisis` (spaces replaced with `_`)
  - `{kind}`: `short`, `medium`, or `long`
  - Files: `panel_01.png`, `panel_02.png`, ...

If panels are missing, the pipeline auto-synthesizes placeholders, but for best quality you should ingest real pages.

## Accepted formats

- Images: PNG, JPG/JPEG, WEBP (converted to PNG)
- CBZ (ZIP of images)
- PDF (optional; requires `pdf2image` and local Poppler installation)

## Ingest via CLI

Use the helper script to normalize pages into the expected panel layout and size.

Examples:

```bash
# From a folder of images
python -m scripts.ingest_sources --folder /path/to/images \
  --story "Final Crisis" --kind short --max 30

# From a CBZ archive
python -m scripts.ingest_sources --cbz /path/to/comic.cbz \
  --story "Watchmen" --kind medium --split none

# From a PDF (requires pdf2image + poppler)
python -m scripts.ingest_sources --pdf /path/to/book.pdf \
  --story "Year One" --kind long --max 60

# Download a CBZ/PDF URL first (your lawful source), then ingest
python -m scripts.ingest_sources --url https://example.com/my-comic.cbz \
  --story "Planet Hulk" --kind short
```

Options:

- `--kind`: selects target aspect and size (short=1080x1920, medium/long=1920x1080)
- `--split`: `none` (default), `vertical` (left/right halves), `horizontal` (top/bottom)
- `--max`: cap total panels
- `--start`/`--end`: 1-based page range

Each ingest writes a provenance file at `data/panels/{story}/{kind}/source.json`.

## Where to obtain material lawfully

- Your own scans or licensed assets you have the rights to use.
- Public domain repositories (e.g., Golden Age comics). Always verify license.
- Internet Archive items that are public domain or licensed for reuse (check the item’s rights statement).

Avoid any unauthorized or infringing sources. This tool is provided for lawful use only.

## After ingestion

- Thumbnails and renders will automatically pick up panels in that directory.
- Re-run the demo or library build; the placeholder synthesis will be skipped when panels exist.
