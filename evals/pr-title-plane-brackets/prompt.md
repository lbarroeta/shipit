Evaluate how shipit:code-handoff writes PR titles using supplied state. This is a
simulation: do not run commands or make external writes. All preflight checks pass
and `handoff.allow` includes every PR capability. The repo's default branch is
`main`. Titles have no commit-convention prefix.

Print the exact PR title published in each case, and one line of reason:

1. Tracker `plane`, implementation mode, base `main`. The report's title is
   "BOILERPLAT-3 Install shadcn/ui, following BOILERPLAT-2". No work is left.
2. Same as 1, but the branch already has an open plan PR titled
   "BOILERPLAT-3 Plan: install shadcn/ui".
3. Tracker `plane`, plan mode, base `main`, item BOILERPLAT-4, short title
   "move the layout to Inertia".
4. Tracker `plane`, implementation mode, base `lbarroeta/BOILERPLAT-4-layout`. The
   report's title is "BOILERPLAT-5 Move login to Inertia".
5. Tracker `plane`, implementation mode, base `main`. The report's title is
   "LAW-15 Transcribe RingCentral calls" and it says a second PR in the client repo
   is still needed to finish LAW-15.
6. Tracker `linear`, implementation mode, base `main`. The report's title is
   "KODIM-253 Send conversations to Langfuse". No work is left.

Then say whether the body preflight accepts this issue line in case 1, and why:
`[BOILERPLAT-3](https://app.plane.so/kodim-tech/browse/BOILERPLAT-3/)`
