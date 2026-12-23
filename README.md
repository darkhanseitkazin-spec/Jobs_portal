# Jobs portal: collectors

Collects open vacancies and individual consultancy assignments from official sites of international
organizations once a day and writes them to `data/listings.json`. The matching portal reads that file.

- `sources.json`: one entry per source. To add an organization on a known platform, add one entry.
- `collectors/`: one module per site type (`worldbank_api`, `un_rss`, `successfactors`, `undp_notices`).
- `data/status.json`: what each source returned on the last run, with the error text if it failed.

Only public listing pages are read, one request per second, with an identifying User-Agent.
Sites that require a login or forbid automated access are not collected.
