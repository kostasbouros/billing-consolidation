# 0019. Rules on serial numbers

- Status: accepted (2026-12-26: the owner approved the plan). Replaces one point of ADR 0016: that rules offer
  nothing that identifies a device.
- Date: 2026-12-26

## Context
The owner needs rules on a device's serial number, as seen in AX, in 3DT or in both. ADR 0016 kept every field that
identifies a device out of rules. The owner was told what changes with serials in rules, and accepted it. The design
is `docs/superpowers/specs/2026-12-26-serial-rules-design.md`.

## Decision
We will let a rule test the serial number.

- **Three fields.** `serial`: the serial wherever it is found, an Active unit on neither side included.
  `3dt_serial`: only if the device is on the 3DT invoice. `ax_serial`: only if AX charges the device in the month.
  A 3DT and an AX condition in one rule reach the devices on both sides.
- **Comparing.** As devices are matched: without spaces, in capitals. With "is", "contains", "starts with" and
  `one_of`, a pasted list of at most 1,000 serials, separated by new lines, commas, semicolons or tabs.
- **Refused:** a serial that Excel shortened (`3.56938E+14`), because its digits are lost. The message names the rule,
  not the serial.
- **Privacy.** Serials in rules stay in every saved version. The 24-month retention does not reach them, and everyone
  with `rules:read` sees them. They are not written to logs or the audit log and are not sent to the AI provider. The
  screen suggests no serials. SIMs, plates and unit names are still not offered.

## Consequences
- An own category still never changes a match (ADR 0016). Golden values stay the same. The engine version is 5.
- An AX line that has ended or is not charged gives a device no AX serial. The built-in categories never reach a
  device that AX charges, so the screen offers `ax_serial` for own categories only.
- No migration: conditions are JSON. An earlier version of the app reads such a rule as matching nothing.
- To delete a serial for good, removing it from the rules is not enough, because older versions keep it.
