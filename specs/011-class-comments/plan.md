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
- `is_author`: the name is the author of some classwork of the class, which its items' headers show: a teacher
  (research D3). So a class's threads are sealed once all its items are read.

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

### D7 — When and with what the comments are interpreted (FR-008, FR-010)

Inside `classroom apply`, after the state with the merged comments is saved and before the agenda is written, so
the same read shows what it found. The module is `src/alfabeta/interpret.py`.

- **Pending**: a comment whose `interpreted` is `null` and that is not withdrawn, of an item still placed and in a
  linked class. The role does not exempt one: the student's own comments are interpreted too (Edge Cases).
- **A teacher's comments and the others never share a call.** An item or announcement with pending comments gets
  one call for its teacher's and one for everyone else's, so no classmate's words can make the model pin an exam
  on the teacher. The calls go to the Messages API through spec 004's `HttpTransport`, with the key
  `claude set-key` stores and the model of `notes.model`: no new dependency, key or setting. The answer is a JSON
  schema (`output_config.format`), effort `medium`.
- **What is sent**: the subject's folder name; the item's title (none for an announcement, whose title is its own
  first line and may be a student's), kind, posted and due dates and topic; and the
  pending comments only, each with a number, its role as a word, its date with the weekday and its text. Never
  initials, hashes, Classroom ids or links, nor a comment already interpreted.
- **What comes back**, per comment: zero or more facts, each `exam` or `notice`, with its date (`YYYY-MM-DD` or
  `YYYY-MM-DDTHH:MM`) or none, whether it moves a date already set, and one Spanish sentence.
- **Failure**: no key, no network, a refusal, a spend limit or an answer that does not fit leave those comments
  pending and stop nothing else. A spend limit, a missing or refused key, or an API that does not answer ends the
  pass; any other failure costs only its call. A comment whose call failed goes alone, and last, in the next pass. A
  call carries at most 10 comments; a pass makes at most 40 calls and starts none after 5 minutes. A cloud run, which
  holds no comments, makes none. What a pass read reaches the agenda only once the state that holds it is saved.
- **Again** only when the comment's text changes, or when its author turns out to be a teacher.

### D8 — What a fact becomes: decided in code (FR-008, FR-009)

| Role of the comment | Fact `exam` | Fact `notice` |
|---|---|---|
| `teacher` | a detected exam; with no day, a notice | a notice, «El profesor dice: …» |
| `classmate`, `unclassified` | a notice | a notice, «Un compañero dice: … Classroom no lo confirma.» |
| `student` | a notice | a notice, «El alumno dice: … Classroom no lo confirma.» |

- **The detected exam** is a `detected_exam` proposal in `decisions.json`, as a post's is: origin
  `<item>#comment-<comment id>-<k>`, never `#exam-`, so it settles no candidate of the item's own text; target
  `date` and `category` (`exam`); a fixed `reason`; `origin_hash` the SHA-256 of the comment's text. It holds no
  word of the comment. It counts once proposed, «detectado», and the family corrects or discards it with
  `decision update-exam`.
- **The agenda checks the gate again**: it shows a comment's exam only while the state holds that comment, not
  withdrawn, with that text and with the role `teacher` (the family's correction keeps it past an edit). An exam
  of the same subject and day the agenda already has is not listed twice, unless the family corrected it. Its
  title is the item's.
- **A date** the answer gives must be a real one, not before the comment and inside the school year; otherwise
  the fact has none.
- **A moved date**: when the answer says so and Classroom shows another due date, the notice adds «Classroom
  muestra <date>». A moved exam, or one whose day differs from the decision in force, adds a notice asking the family
  to check the one already in the agenda.
- **The sentence** is the model's and the comment is untrusted: it is cut to one line of 200 characters, its
  Markdown is escaped, and the role's words around it are the code's.

### D9 — Notices in the agenda

Lines at the top of `agenda.md`, after the notices it already has (spec 001 FR-020c fixes the order of its lists):
«Comentario», the comment's day, subject, what it says, the item's title and its Classroom link. Newest first.
`agenda.json` does not carry them. A notice leaves once its comment is withdrawn or edited, or once its class has a
capture later than its date or, with no date, than 21 days after the comment: nothing depends on the day the agenda
is written (spec 001 FR-020). An exam's line adds «según un comentario del profesor del <date>».

### D10 — The record and the log

`interpreted` holds the text's hash and the facts kept. The run's log line gains `interpretation`, counts only:
calls, comments, exams, notices, failed, still pending, tokens in and out, and the reason a pass ended early.

### D11 — The agenda cites a teacher's comment (FR-011)

The link is the page's, never the model's: nothing new is asked of it, so no comment is sent again. An entry that is
an event (in «Pendiente» or «Hecho») ends with «comentario del profesor del <date>» for each teacher's comment that
stands and holds a fact, when the comment hangs on the entry's item, or when it names an exam of the same subject and
day, unless the family corrected that exam. The day of the comment the entry itself comes from is not repeated. *(Amended 2026-12-13, with spec 003's first slice:)* `agenda.json` carries those days as `cited`, dates only, so the calendar, whose input it is, can cite them; no word of a comment, no name and no initials reach it.

The calendar cites them from spec 003's first slice: a due-date event's description adds «Comentario del profesor del
<date>» per day, and an exam's event will from its slice 3. alfabeta writes no task.

### D12 — A topic's clarifications (FR-012)

A note of its own, role `ReplicaRole.CLARIFICATIONS`, since the comments file holds initials and is never a source:

- `aclaraciones de los comentarios.md` in the item's folder, or «<stem> - aclaraciones de los comentarios.md» beside its note or single file, placed after
  the comments file so no other name changes;
- one line per fact of the item's **class** comments that stand, oldest first: the date, «El profesor dice: …», or
  «Un compañero dice: … Classroom no lo confirma.» Only the facts read, never the comment's own text;
- only for an item in a topic: an announcement, or an item with no topic, is linked to none;
- dropped when nothing is left to say; one the family edited stays then, but a new fact writes it again.

A comment once read as private stays private, whatever a later read says. (In the pages saved by R1, every thread is
under its count heading and a second title, «Comentarios privados» or «Comentarios de la clase».)

It reaches the notebook as any other file of the item does: the living file takes it with no change to spec 005's
placing code, on the next pass of `note transcribe`; only the search for the problems' statements skips it. It is written from what earlier reads interpreted, so a new fact is in it
one read later.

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
4. **Interpretation** (D7 to D10).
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
