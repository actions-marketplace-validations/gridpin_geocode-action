# GridPin Geocode

**Countries:** Australia, Belgium, Brazil, Canada, Czechia, France, Germany, Italy, Mexico, Netherlands, New Zealand, Poland, Portugal, Serbia, Spain, United States. For addresses in other countries there are no answers.

A step for GitHub Actions that adds points to the addresses of a CSV file in your repository. The addresses are read
on the runner by the GridPin program: no API key, no account, and no address is sent anywhere.

```yaml
- uses: actions/checkout@v4
- uses: gridpin/geocode-action@v1
  with:
    file: data/shops.csv
    country: de
```

The step writes `data/shops.geocoded.csv`: your file with the columns `gp_lat`, `gp_lon`, `gp_precision`,
`gp_confidence`, `gp_weak`, `gp_street`, `gp_housenumber`, `gp_postcode`, `gp_commune`, `gp_region`,
`gp_match_level`, `gp_match_status` added at the end. The rows and your columns stay as they were. A short table of
the answers goes to the summary of the run.

## Inputs

| Input | What it is |
|---|---|
| `file` | The CSV (or TSV) file, one address per row. Required. |
| `country` | Two-letter code (`de`, `fr`, `us`, ...) or English name of the country. Required. |
| `column` | The address column, or several joined with `, ` (`street,city,postcode`). Default: the one column named `address`, `query` or `q`. |
| `delimiter` | Field delimiter of the input (`;`, `tab`, ...). Default: comma for `.csv`, tab for `.tsv`. The result is written with commas. |
| `output` | Where to write the result. Default: `<name>.geocoded.csv` next to the input. |
| `fail-on-weak` | Fail the step when the share of weak or unanswered rows is over this value, e.g. `0.05`. Default: empty, the step never fails on answers. |
| `cache` | Keep the program and the country file in the Actions cache. Default `true`. |

Outputs: `output` (path of the result), `rows`, `found` (rows with a point), `weak` (rows to check before use).

## How to read the answer

`gp_precision` says what the point is: `house` (the address itself), `interp` (placed along the street between known
numbers), `near` (the nearest known number of that street), `street`, `city`. `gp_weak` is `true` when the answer is a guess to check before use. An empty `gp_lat`
means no answer: the step does not invent one.

## What is downloaded

On the first run the step downloads two files and checks each against a SHA-256 written in this repository:
the GridPin program for the runner (about 3 MB) from the GridPin release on GitHub, and the file of the country from
`dl.gridpin.dev` (from 29 MB for New Zealand to 1.4 GB for the United States). With `cache: true` the next runs take
both from the Actions cache. Nothing else leaves the runner.

Runners: Linux (x64 and ARM64) and macOS on Apple silicon. Large countries need memory about the size of their file.

## Licence

Apache-2.0. The country files carry the licences of their sources: see https://gridpin.dev/from/github-action/docs.
Questions: contact@gridpin.dev.
