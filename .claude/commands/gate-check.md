---
description: Check whether a phase gate in SPEC.md is met
argument-hint: <phase number>
---
Check the gate for Phase $ARGUMENTS in SPEC.md.

1. Read the phase section and the tasks in each of its OpenSpec changes (archived ones under `openspec/changes/archive/`).
2. For each task, say done or not done, with evidence: test names, files, commands.
3. Run `uv run pytest -q`, and the probe runner if it exists; report scores per probe family.
4. State the gate metric, the measured value and whether it is met. If the gate needs a real-world measurement, tell me exactly what to measure and stop.

Do not archive any change.
