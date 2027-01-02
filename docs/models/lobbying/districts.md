# Districts and Boundaries

## Description

Census TIGER/Line boundaries connect an address to the people who represent it. Three models work together:

- `core.Boundary` holds a shape from a Census file. A congressional district has one boundary for each Congress, marked
  by `cdsessn`, because lines can be redrawn.
- `lobbying.PoliticalSubdivision` is the lasting district, such as "Ohio's 9th". It keeps its identity when its lines
  change.
- `lobbying.SubdivisionBoundary` says which boundary a district had in a legislative session.

To find the district for an address, match the point and the session together:

```python
PoliticalSubdivision.objects.get(
    public_office=house,
    session_boundaries__legislative_session=session,
    session_boundaries__boundary__geom__contains=point,
)
```

A boundary has two shapes. `geom` has full Census detail and decides what contains a point. `geom_simplified` is a
lighter outline for drawing maps, and must not be used to place an address.

## Loading the map

```bash
python manage.py importdistricts
```

This downloads about 500 MB from the Census Bureau, loads the states, the House districts for the 119th and 120th
Congresses, and every state's legislative districts, and deletes the downloads. Use `--folder` to keep and reuse them. It needs about 1.5 GB of free disk space while
it runs, and about 600 MB in the database afterwards. Running it again updates the same records.

Each Congress must have 435 voting districts and 6 delegate districts, or nothing is saved for it. The state chambers are
checked against the counts in `CHAMBERS`, which need updating when a newer Census file changes them. State districts keep
only their current lines.

The full Census shapes run out to sea, so the light outlines are cut at the shoreline. Neighbouring districts in a state
are simplified together, so no gaps open between them. This needs PostGIS 3.4 or later with GEOS 3.12 or later.

The home page is a map of the US that leads to a page for each state, such as `/us/pa/`. PostGIS draws them as vector tiles, so a browser downloads only the part on screen. It needs no map
provider or key.
