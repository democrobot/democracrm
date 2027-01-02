# Members of Congress

## Loading

```bash
python manage.py importdistricts
python manage.py importmembers
```

`importmembers` loads everyone who has served since the 119th Congress began, with their terms and committees. Run it
again at any time to bring the records up to date. It either saves everything or nothing. The source is the public-domain
[congress-legislators](https://github.com/unitedstates/congress-legislators) project.

## How the records fit together

- `core.Person` is the person, matched by Bioguide ID. `display_name` is the name as their office writes it.
- `lobbying.PublicOfficialPosition` is the seat. It lasts from one holder to the next, and its `public_official` is
  whoever holds it today. A vacant seat has none.
- `lobbying.PublicOfficial` is one term in a seat. A senator's term runs across three Congresses.
- `lobbying.LegislativeCommitteeRole` is a place on a committee. The source lists only today's members, so a role gets a
  `service_end` on the first import that no longer lists it.

## Who represents a place

`lobbying.congress.seats_for_point(point)` returns the state's Senate seats and the House seat, using the full Census lines
of the current Congress. Each `Seat` has its `holders`, its `vacancies`, and the `former` members who left during that
Congress.

Until a Congress has at least 400 House members loaded, its seats are reported as not loaded, never as vacant.

Address lookup uses Geocodio only to turn an address into a location, and needs `GEOCODIO_API_KEY`. Addresses aren't saved.
