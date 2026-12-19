# Adding real agricultural sources
No ICAR/KVK/university documents are bundled. To ingest one, add `<name>.json` here (restart the backend). Files missing any provenance field are rejected and listed in `/api/health` under `knowledge.rejected`.
```json
{"id": "short-unique-id", "title": "<exact title>", "publisher": "<ICAR institute / SAU / KVK>", "url": "<page you read>",
 "date": "<publication date>", "crop": "paddy", "aliases": ["<local crop names>"],
 "text": {"en": "<passage, copied or faithfully summarised from the source>", "hi": "...", "te": "..."}}
```
Only put in text you have read from the cited source. Translations must be reviewed by a speaker before use. Ingested documents are marked verified-source in the app; reviewing the text is still your responsibility.

## Two layers of knowledge (finale upgrade)
1. **Source documents** (`knowledge/*.json`, 28 files): each is a faithful summary of one cited page (TNAU Agritech, ICAR journals, ICAR-IIHR, ICAR-IIWBR, NHB ...) with
   publisher, URL, date, region and what was deliberately left out. They are the only thing the assistant may cite by name. The 11 added on 2026-12-10 carry
   `evidence_level`: they were written from the search-result excerpt of the page, so re-read the page before relying on them.
2. **Structured crop reference** (`knowledge/crops/*.crops.txt`, 53 crops, about 1,200 records): general agronomy guidance organised by crop, topic, pest, disease,
   deficiency and disorder. It is **not source-verified** and is labelled that way everywhere. Format and rules: `crops/FORMAT.md`.
Retrieval puts layer 1 first and adds layer 2 for the same crop; with no known crop, layer 2 is not used and the assistant asks which crop it is.
