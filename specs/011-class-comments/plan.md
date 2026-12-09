# Implementation Plan: Classroom comments, kept in Drive, interpreted and linked to facts

**Branch**: `docs/312-spec-011-plan` | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

**Input**: spec 011 and research R1 (the live probe of 2026-12-03 and 2026-12-04).

## Summary

The read already opens every page that shows a comment. The extractor learns to read the comment rows on an item's
detail page and on a stream announcement. Inside the page it turns each author's name into initials and a keyed hash,
so no name ever leaves the page. The host keeps the comments in the student's state by Classroom's own comment id.
`classroom apply` writes one comments file per item or announcement beside its material. Interpretation (slice 4)
and linking (slice 5) come after, on the state this plan leaves.

## Technical context

- **Extractor**: `skills/classroom-sync/scripts/extract.js`, run in the page by the container read
  (`docker/classroom/read.py`, `CLASS_JS`) and by the skill (`skills/classroom-sync/SKILL.md`). Tests on synthetic
  pages with jsdom (`tests/js/extract.test.mjs`).
- **Host**: Python 3.12. The pieces are `capture.py` (normalising), `model.py`, the state dict saved by `state.py`,
  `placement.py` (where each file goes) and `replicas.py` (what each note says and the apply). Tests with pytest,
  offline, with fakes.
- **Secret**: one key per student for the author hash, in the macOS keychain.
- **Constraints**:
  - FR-001a: no name in the capture, the state, the log or Drive.
  - FR-002: nothing is pressed.
  - FR-007: counts only in every line.
  - Constitution III, as amended in 2.14.0.

## Constitution check

| Principle | How this plan holds it |
|---|---|
| III — only what the function needs | Names become initials and a keyed hash inside the page. Lines carry counts. The key is a secret in the keychain |
| IV — never writes to Classroom | The rows are read. The only menu read is the «Eliminar» entry's presence, which is in the page unpressed |
| VII — the family keeps working | A comment that cannot be read never costs the material: the class is returned as today, with its comments marked unread |
| Unattended runs | No new prompt. The key is read from the keychain by the launcher and reaches the read on stdin, as the password does |

## Design

### D1 — Where the name stops: inside the page

The extractor has two layers, as today.

**A pure reader.** It runs on the document and returns rows with the shown name. It feeds `pageReading`, so a page is
taken only once its comments have stopped painting.

**An async step in `captureClass`.** Before the class capture is returned, it replaces every name with:

- `initials`: the first letter of each word, upper case, accents dropped;
- `person`: HMAC-SHA256 of the name, in NFC with spaces collapsed, under the student's key, in hex;
- `is_student`: the row's menu has a `[role=menuitem]` whose text is «Eliminar», and the name equals the account name
  in the Google bar's «Cuenta de Google: <name> (<address>)» label. `null` when the two disagree (research D3);
- `is_author`: the name equals the author shown in the item's header, or the author of any announcement on the same
  stream page.

The hasher is injected like `load`, `sleep` and `now`; in the page it is `crypto.subtle`. With no key, or with any
error in the comment step, the item or post carries `comments: null`, meaning not read. The material is returned as
today. No aria-label is ever copied: the menu's label carries the comment text and the author link's carries the name.

The capture also carries `damaged_names`: how many shown names held U+FFFD (research D5). It is a count only.

### D2 — Threads and their completeness

A thread is the rows under one heading: «N comentario(s) de clase» or «Ningún comentario de clase», and the same for
«privado(s)». The page draws each thread twice (two layouts), so rows are deduplicated by `data-comment-id`. A thread
is `whole` when its heading's number, with «Ningún» as 0, equals the rows read. Only a whole thread, in a complete
capture of its class, withdraws a comment it no longer shows.

On the stream, comments are read only under announcements. A notice of a new item repeats that item's class comments,
which its detail page already gives.

### D3 — The key

- `alfabeta` creates one random 32-byte key per student the first time a read needs it. It is kept in the login
  keychain, under the school password's service (`alfabeta.classroom`), as `comments-key-<student>`.
- The container request carries it on stdin like the password, and `CLASS_JS` passes it to `captureClass`.
- The skill passes none, so a read done through the skill keeps comments unread.
- The key is not backed up to Drive with the records. If it is lost, the same people get new labels. Old files keep
  the old ones, and the read logs `comments_key_new`.

This replaces FR-001a's «key lives only in the student's data folder»: in the keychain it never reaches the data
home's backup in Drive. The spec is amended with this plan.

### D4 — The state

`state["comments"][<comment id>]` holds:

- `item`: the item or announcement id;
- `kind`: `class` or `private`;
- `person` and `role`: `teacher`, `student`, `classmate` or `unclassified`;
- `date_text` and `date`: an ISO day or instant, or `null`, per research D4;
- `versions`: a list of `{text, seen}`, newest last;
- `withdrawn`: the day it was withdrawn, or `null`;
- `interpreted`: `null` until slice 4.

`state["comment_authors"][<person>]` holds `{label}`. The label is the initials, with a number from the second person
on when two people share them (`ABC`, `ABC2`), and it never changes once given.

The role is set in code, from D1's flags and the thread's kind:

- the student when `is_student`, `unclassified` when it is `null`;
- in a private thread, anyone else is `teacher`;
- in a class thread, `teacher` when `is_author`, else `classmate`.

### D5 — The comments file

It is a new role, `ReplicaRole.COMMENTS`, placed beside the item's material:

- `comentarios.md` inside the item's folder when it has one;
- otherwise `<the note's or the single file's stem> - comentarios.md` next to it.

The targets of every other role stay byte-identical, so no replica moves. The file is written from the state, not
from the capture, so withdrawn comments stay in it:

- in Spanish, with «Comentarios de la clase» and «Comentarios privados» apart, in date order;
- each comment shows its role («profesor», «alumno», «compañero», «sin clasificar»), its label (none for the
  student), the date as Classroom showed it and the text;
- a withdrawn comment is marked «retirado de Classroom».

Spec 005's living file and every other reader of a topic's folder skip it; the study-pack skill reads it as
comments, never as the teacher's material.

Known limits, accepted (#312 review):

- The comments file's name is registered like any other, so a later item whose own name is exactly that name
  on the same day is numbered.
- A single-file material whose file never arrived keeps its comments beside the missing file, while its
  `enlaces.md` goes in a folder named after it.

### D6 — Lines and logs

Each class event and the run's log line add counts only: comments read, new, changed, withdrawn, unread items,
`damaged_names`.

## Slices and pull requests

1. **This plan, the tasks and the FR-001a amendment.** A docs PR.
2. **The extractor reads comments.**
   - The JS readers and the async step, with their tests.
   - The capture schema with `comments` optional.
   - The key's path: the keychain, the container request, `CLASS_JS`.
   - The schema's two copies change together.
   - No host behaviour changes yet; the host ignores the new fields.
3. **The host keeps them and writes the file.**
   - `capture.py`, the state, labels and roles, `ReplicaRole.COMMENTS`, the note, and the living file's skip.
   - The SC-003 test: after extract, collect and apply, a planted name is in no file at all.
4. **Interpretation** (spec slice 4), its own plan update.
5. **Linking** (spec slice 5).

**Deployment:** the host first, then the image, never between 15:00 and 17:30. An old image with a new host reads no
comments. A new image with an old host is never run, since the host builds the image.

## Project structure (files touched in slices 2–3)

```text
skills/classroom-sync/scripts/extract.js
skills/classroom-sync/SKILL.md
docker/classroom/read.py
src/alfabeta/classroom/container.py, refresh.py
src/alfabeta/schemas/capture.schema.json
specs/001-classroom-sync/contracts/capture.schema.json
src/alfabeta/capture.py, model.py, comments.py (new), placement.py, replicas.py
src/alfabeta/notes/ (the living file's skip)
tests/js/extract.test.mjs, tests/fixtures/classroom/pages/*-comments.html (invented)
tests/test_comments.py (new), tests/test_capture.py, tests/test_placement.py
```
