# Members of Congress

## Loading

```bash
python manage.py importdistricts
python manage.py importmembers
```

`importmembers` loads everyone who has served since the 119th Congress began, with every term they've had, their offices,
photos and committees. Run it
again at any time to bring the records up to date. It either saves everything or nothing. The source is the public-domain
[congress-legislators](https://github.com/unitedstates/congress-legislators) project.

## How the records fit together

- `core.Person` is the person, matched by Bioguide ID. `display_name` is the name as their office writes it.
- `lobbying.PublicOfficialPosition` is the seat. It lasts from one holder to the next, and its `public_official` is
  whoever holds it today. A vacant seat has none.
- `lobbying.PublicOfficial` is one term in a seat. A senator's term runs across three Congresses.
- `lobbying.LegislativeCommitteeRole` is a place on a committee. The source lists only today's members, so a role gets a
  `service_end` on the first import that no longer lists it.

## Photos, offices and the public page

Each person who holds or has held office has a page at `/people/<id>/`. Nobody else in the database gets one, because
`core.Person` can also hold private people.

- Biographies are from the Government Publishing Office's Congressional Directory, in its own words. The edition is set in
  `lobbying/biographies.py`; move it on when a new one comes out. Someone missing from an edition keeps their older
  biography, and anyone who can't be matched for certain gets none.
- Photos are public-domain portraits from the Government Publishing Office. We save the address of the photo, on
  `unitedstates.github.io`, and the visitor's browser loads it from there. New members have no photo until the source adds one.
- Each office is a `core.Contact` with a `core.Site`, attached to the member's newest term and matched by the
  `congress-office` ID. An office that closes is detached at the next import. Contacts added by hand are left alone.
- A term in a district that no longer exists, such as California's 53rd, gets a `PoliticalSubdivision` with no map.

## Who represents a place

`lobbying.congress.seats_for_point(point)` returns the state's Senate seats and the House seat, using the full Census lines
of the current Congress. Each `Seat` has its `holders`, its `vacancies`, and the `former` members who left during that
Congress.

Until a Congress has at least 400 House members loaded, its seats are reported as not loaded, never as vacant.

Address lookup uses Geocodio only to turn an address into a location, and needs `GEOCODIO_API_KEY`. Addresses aren't saved.
