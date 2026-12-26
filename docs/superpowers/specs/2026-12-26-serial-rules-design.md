# Rules on serial numbers: design

Status: approved by the owner on 2026-12-26. Decision record: `docs/decisions/0019-rules-on-serial-numbers.md`.

## Context
A rule can test the company, customer, product, region and so on, but not the serial number.

**What the owner decided (2026-12-26)**
- A rule can test the start or part of a serial, and a pasted list of exact serials.
- Each condition says which side: 3DT or AX, 3DT, or AX.
- Serials may stay in saved rules versions, with no 24-month deletion, visible to whoever can read Rules.

## What people see
```
Category: Demo units      Applies to: Only devices without a match
  [Serial number (3DT or AX)] [is one of  ] [ 860120000000001 ]
                                            [ 860120000000002 ]
                                            Serial numbers in the list: 2 (at most 1000)
  [3DT serial number        ] [starts with] [ 86012           ]
```
A read-only list is folded behind its count. Spaces do not separate serials, so the count shows a wrongly pasted
list. Changing a list to another comparison or field keeps its first serial.

## Behaviour
Fields, comparing, limits and privacy are in ADR 0019. A list has at most 20,000 characters, any other value 500.

## Approaches considered
1. **Three fields and one comparison in the existing conditions (chosen).** No migration and no new screen; preview,
   versions and runs work as they are.
2. A table of serial lists that rules refer to. Reusable, but a new screen and versioning for the same result.
3. A regular expression on serials. No new comparison, but unsuitable for a pasted list.

## Not included
Rules on SIMs, plates or unit names; serial suggestions; loading a list from a file.
