---
description: Coordinate one need across the several git repos of a parent folder
---

Load the shipit `workspace` skill and run it.

- Plugin root: `$SHIPIT_ROOT` if set, else `~/.config/opencode/plugins/shipit`.
- Read `<root>/skills/workspace/SKILL.md` and follow it exactly.
- Read only the reference files that `SKILL.md` marks Required (`references/translation.md`), from
  `<root>/skills/workspace/references/`.
- Command names are flat here: `/shipit:workspace` is `/shipit-workspace`.
- `run` is not available here: use the skill's *Manual mode* for every child.

Request: $ARGUMENTS
