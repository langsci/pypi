# history

The record of how the code got to where it is. **You do not need anything in this directory to install, use or change the package `langsci`**; it is here so that the reasons are not lost.

| Directory | What |
|---|---|
| `old/` | the code as it was before the refactoring (read-only reference). The characterization tests of `tests/characterization` hold the new code to what this code did (golden files); the corpus tests run both. |
| `notes/` | the working notes: findings (`findings.md`, numbered F1, F2, ...), decisions of the maintainer, reviews of the old code, strategy papers, the reviews of `bibnouns`. Start with `notes/handover.md`. |
| `instructions/` | the instructions of the refactoring job |

The notes were written while the package was in a directory `new/` next to `old/` and `notes/`. Read their paths like this:

| In the notes | Now |
|---|---|
| `new/...` (`new/src/langsci/...`, `new/tests/...`, `new/docs/...`) | the same path without `new/`, at the top of the repository (`src/langsci/...`, `tests/...`, `docs/...`) |
| `cd new` | stay in the top directory |
| `old/...` | `history/old/...` |
| `notes/...`, `../notes/...` | `history/notes/...` |
| `pip install -e new/` | `pip install -e .` |
