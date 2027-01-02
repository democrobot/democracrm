# REST API

The API serves the same public records as the website, for a mobile app and for other projects. It's read-only, needs no
key, and returns JSON. The machine-readable description (OpenAPI) is at `/api/v1/openapi.json`, which tools can turn into
client code for a mobile app.

| Request | Returns |
|---|---|
| `GET /api/v1/states` | States and territories with their codes |
| `GET /api/v1/states/{code}/districts` | A state's House districts, who holds each one, and which are vacant |
| `GET /api/v1/members` | Everyone who has served in a Congress. Filter with `state` and `chamber` (`house` or `senate`) |
| `GET /api/v1/members/{bioguide}` | One member, with every term, office and committee |
| `GET /api/v1/bills` | Bills and resolutions, newest first. Filter with `q` (a number or words in the title), `topic`, `status`, `sponsor` (a Bioguide ID) and `congress` |
| `GET /api/v1/bills/{congress}/{type}/{number}` | One bill with its summary, backers, committees and every action, such as `/bills/119/hr/1` |
| `POST /api/v1/lookup` | Who represents a location, sent as `{"latitude": 38.98, "longitude": -76.49}` |

- **IDs:** members go by their Bioguide ID and districts by their Census code, so the IDs stay the same everywhere.
- **Which Congress:** requests use the current Congress. For another one, add `?congress=119` to the districts or members
  request. A Congress we haven't loaded returns a 404 with a message, never an empty list.
- **Repeats:** `members` has one entry per term, so someone who moved from the House to the Senate appears twice.
- **Pages:** `members` and `bills` return 100 at a time. Use `limit` and `offset`; `count` is the total.
- **Rate limit:** 120 requests a minute from one address. After that, requests get a 429 until the minute is over.
- **Locations:** lookups use POST so that coordinates stay out of web addresses and server logs. We don't save them.
- **Maps:** the district outlines are vector tiles at `/us/tiles/us/119/{z}/{x}/{y}.mvt`. Put a state's code in place of
  `us` for one state, and `120`, `upper` or `lower` in place of `119` for other districts.

Private records never appear. Only people who have held office are listed, and only contact details that came from a public
source. The code is in `core/api.py`.

Within version 1, fields can be added but won't be renamed or removed. Accounts and write access aren't part of it.
