# Bills in Congress

## Loading

```bash
python manage.py importmembers
python manage.py importbills
```

`importbills` loads every bill and resolution of the 119th Congress from the Government Publishing Office's
[Bill Status files](https://www.govinfo.gov/bulkdata/BILLSTATUS). It needs no key. The download is about 60 MB and the
records take about 125 MB. Use `--congress 120` for the next Congress once its files exist.

Run it again at any time to bring the records up to date. Only bills that the source has changed are saved again, unless
you add `--all`, which is for when our own code changes. It either saves everything or nothing, and it stops if the files
hold fewer bills than we already have.

## How the records fit together

- `lobbying.Legislation` is the bill, matched by its `congress-bill` ID, such as `119/hr/1`. `description` is the
  Congressional Research Service's newest summary as plain text, and `policy_area` is its topic.
- `sponsor` and `co_sponsors` are terms in office (`PublicOfficial`), so they keep the seat and party of the time. Members
  who withdrew their support aren't listed.
- `lobbying.LegislationAction` is one event, in the official wording. Where the chamber and the Library of Congress
  recorded the same event in the same words on the same day, it's kept once.

## Status

The files don't say how far a bill got, so `lobbying.bills.status()` works it out from the official action codes. A
failed vote that is later retaken counts by its last result. A bill counts as law once it's signed, and `law_number`
follows some days later. If the second chamber changed a bill, it stays at "Resolving Differences" until the first
agrees.

When a Congress ends, `has_expired()` is true for everything still undecided. Those bills have to be introduced again.
