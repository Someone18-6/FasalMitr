# Structured crop reference: file format

Every `*.crops.txt` file in this folder is loaded at start-up by `backend/app/cropkb.py`. One crop is one block; one line is one retrievable record.
Adding a crop, a region note or a pest is adding lines here: no code changes, no prompt changes.

```
@crop <key>                      lower_snake_case, unique; reuse an existing key to stay compatible (rice is `paddy`)
category: cereals | pulses | oilseeds | cash | plantation | fruits | vegetables
scientific: <botanical name>
names: en=a,b; hi=..; te=..; ta=..; kn=..; ml=..        names farmers use, in each language's own script
roman: a, b$                     Romanised spellings ("mirchi"); a trailing $ means "whole word only"
authority: <the ICAR institute / SAU a farmer or officer should confirm with>
<topic>: <text>                  one record
<topic> (<stage or region>): <text>
pest: <name> | <signs> | <management>          also disease:, disorder:
deficiency: <nutrient> | <signs> | <what helps>
special: <title> | <text>        crop-specific practice (nursery, ratoon, pegging, bahar ...)
```

Topics: `regions climate soil season seed planting stages water nutrient weeds ipm weather harvest postharvest lowyield sustainable`
plus the named kinds `pest disease deficiency disorder special`. Leave a topic out when it does not apply to the crop.

Name matching rules (so add names with care):
* The longest name wins and hides shorter names inside it (`மக்காச்சோளம்` is maize, not `சோளம்` sorghum; `green gram` is moong).
* English names match whole words and plurals. Native-script names match inside longer words because case endings are glued on; add `$` to force a standalone word
  for names that are also ordinary words (`आम$` mango / "common", `जौ$`).
* Do not add a name that is an everyday word in that language (Telugu `నువ్వు` "you", Kannada `ಹೆಸರು` "name", Telugu `పసుపు` "yellow"): use a longer phrase.
* `python -m pytest backend/test_cropkb.py` fails if two crops collide or an everyday sentence is mistaken for a crop.

Rules for the text (enforced by tests):
* **No doses, amounts, concentrations, spray schedules or pesticide active-ingredient names.** Say what kind of problem it is, how to recognise it, the non-chemical
  steps, and send the farmer to the KVK / agriculture officer for products and quantities.
* Write only what you are confident of. If something is region-specific or unknown, say so or leave it out. Do not fill a field to make the crop look complete.
* These records are shown to the model and the farmer as **general reference, not source-verified**. To add a statement that carries a citation, put it in a
  `knowledge/<id>.json` source document instead (publisher, URL, date, region are mandatory there, see `../README.md`); source documents are always ranked first.
* Get the text reviewed by an agronomist, and local names by a native speaker, before relying on it in the field.
