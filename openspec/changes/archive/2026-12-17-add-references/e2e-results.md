# End-to-end results (task 6.2)

Run on 2026-12-17 by the maintainer against their own deployment, rather than a test deployment with synthetic data. The record's contents and the deployment's details are left out of this record.

## What happened

| Step | Result |
| --- | --- |
| A client cites a calendar event on a claim | Done by the maintainer; reported complete |
| `memory_get` with `include: ["references"]` | Done by the maintainer; reported complete |
| Recall does not return the external id | Done by the maintainer; reported complete |

## Findings

- **Labels are not shown where references are read.** While testing, the maintainer drafted a note with one reference. The note's review item listed its three held claims but nothing about the reference, and recall returns only reference ids. Filed as [#54](https://github.com/HappyCynic/pv-memory/issues/54), planned for v0.5.0.
