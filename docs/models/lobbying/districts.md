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
