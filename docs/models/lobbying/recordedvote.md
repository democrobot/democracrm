# Recorded Vote

## Description

The `lobbying.RecordedVote` model is one vote in a chamber where each member's position was recorded, also known as a
roll call. Each member's position is a `lobbying.MemberVote`. Voice votes have no record of individual positions, so
they appear only as an action on the bill.

- **A vote is identified by its session, chamber, year and number.** Congress restarts its vote numbers each year, so
  `session_number` is 1 or 2 for the first or second session of a Congress. Some states don't number their votes, so
  `number` can be empty.
- **The official wording is kept.** `question` and `MemberVote.recorded_position` hold the source's own words, such as
  "Aye" or "Yea". `position` sorts them into yes, no, present, not voting or other. "Other" covers votes for a named
  candidate, such as the election of the Speaker.
- **Party is stored with each vote,** because a member can change party during a term.
- **Totals can be checked.** The published totals are stored with the vote, and `totals_match()` compares them with the
  members' votes.
- **A tie-breaking vote is stored separately,** because the Vice President isn't a senator.

## Matching outside records

`core.ExternalIdentifier` holds the IDs that outside sources use, such as a member's Bioguide ID. Imports should look
records up by these IDs, so that running an import twice updates records instead of duplicating them:

```python
ExternalIdentifier.objects.find(Person, ExternalIdentifier.BIOGUIDE, 'D000000')
```

Imported records also have `source_url` and `source_fetched_at`, which link each fact back to the official record.
