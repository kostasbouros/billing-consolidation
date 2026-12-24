# 0009. Removing a file also removes its results; review cases stay

- Status: accepted (2026-12-24: the owner approved the plan)
- Date: 2026-12-24

## Context
Nothing could be removed: a wrong file or a month opened by mistake stayed until the retention job
deleted it after 24 months. A run's figures come from its files, so a file cannot go and leave them.

## Decision
- Removing a file deletes the stored original, its rows, and every run that used it, with the
  results and exports. If one of those runs was published, the month's trend figures and AI summary
  go too. Deleting a month does this for all its files and then removes the month.
- Review cases, their notes and history stay. So do marks set by hand, mappings, rules, dashboards
  and the audit log. A case link whose run is gone keeps its month with no run ("Waiting for new
  data"). Publishing the month again applies the rule for a replaced run: a device still unexplained
  keeps its case, an untouched case that is no longer needed goes, a worked one waits for a person.
- Refused for a locked month, and while an import, run or export of an affected month is at work.
- New permissions `imports:delete` and `periods:delete`, for Administrator and Billing manager.
- The screen first says what will go. Deleting a month also asks for the month to be typed.
- Rows go in one transaction; stored files are deleted only after it commits. Retention uses the
  same steps.
- No undo and no recycle bin. The nightly backup is the only way back.

## Consequences
- A unit listing may have been used by a run of another month. Removing it removes that run as well,
  and the question names the month.
- Removing a replacement does not bring the older file back; it can be uploaded again.
- Backups, files already downloaded and the folder import's `processed/` folder are not touched. The
  audit log keeps the removed file's name.
- `review_case.opened_in_period` and `review_case_period.period` no longer refer to `core.period`,
  because a case may outlive its month (migration 0017).
- Marks of devices that are in no run are purged by age, so a removed month can be loaded again
  without losing them.
- Measured on 2026-12-24 with full-size made-up files and about 25,000 units a month: 1.9 s for a
  month, 1.8 s for a file. No background job is needed.
