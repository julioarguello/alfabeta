# Tasks: Classroom comments (spec 011)

**Input**: [plan.md](plan.md), [research.md](research.md), [spec.md](spec.md).

Tests come before the code they cover. `[P]` marks tasks that touch different files and can run side by side.

## Slice 2 — the extractor reads comments

- [x] T001 [P] Invented threads with the masked skeleton of research R1 and only invented names, planted by the
  tests into the existing pages (`tests/js/extract.test.mjs`) and served by the fake Classroom's `comments` mode
  (`tests/fake_classroom.py`):
  - an assignment with a 5-row private thread (teacher and student) and no class comment;
  - a material with one class comment by a classmate;
  - a stream with one announcement holding a teacher's comment, and one item notice holding a comment.
  - Each page carries the Google bar's account label and the thread headings with their counts. One page draws its
    thread twice.
- [x] T002 [P] JS tests in `tests/js/extract.test.mjs` for the reader:
  - rows deduplicated by comment id;
  - kind by heading;
  - `whole` when the heading's count matches;
  - «Ningún» as 0;
  - stream comments only under announcements;
  - the date text as shown;
  - no aria-label in the output.
- [x] T003 [P] JS tests for the async step:
  - with a fake hasher, the name is replaced by initials and `person`;
  - `is_student` from «Eliminar» and the account name, `null` when they disagree;
  - `is_author` from the item's header or an announcement's author;
  - no planted name anywhere in the class capture's JSON;
  - no key, or a hasher that throws, gives `comments: null` and the material unchanged;
  - `damaged_names` counts U+FFFD.
- [x] T004 The reader and the async step in `extract.js`:
  - `pageReading` includes the raw rows;
  - `captureClass` takes `commentKey` and `hash`;
  - the header comment and the FR-009 wording are updated.
- [x] T005 [P] `comments` and `damaged_names` in both copies of `capture.schema.json`, optional, with a test that a
  capture with and without them validates.
- [x] T006 The key in the keychain (`comments-key-<student>`): created once, read by the launcher, and sent in the
  container request. `CLASS_JS` passes it with `crypto.subtle` as the hasher. Tests with the fake keychain:
  - the key is created once;
  - it is never in a log line, an argument or an event;
  - a request without it still reads.
- [x] T007 `SKILL.md`: the skill passes no key; comments stay unread on that path.

## Slice 3 — the host keeps them and writes the file

- [x] T008 [P] SC-003 end-to-end test first:
  - extract the T001 pages with a fake hasher, then collect, apply and push the backup into a temporary home;
  - no planted name appears in any file;
  - no initials or comment text appear in the log or the printed lines.
- [x] T009 [P] Tests for `comments.py`:
  - labels are one-to-one, and a shared initial gets `ABC2`;
  - roles follow plan D4;
  - dates follow research D4 («HH:MM», «Ayer», «D mmm» across a new year);
  - an edited text becomes a new version;
  - withdrawal happens only with a whole thread in a complete capture;
  - a comment shown again is no longer withdrawn;
  - `comments: null` changes nothing.
- [x] T010 `src/alfabeta/comments.py`: merge a class capture's comments into the state, with labels, roles, dates,
  versions and withdrawal.
- [x] T011 Not needed in `capture.py`: `comments.py` reads the raw capture itself, so normalising is unchanged;
  `model.py` gains only `ReplicaRole.COMMENTS`.
- [x] T012 [P] Placement tests:
  - the comments target for each item shape (a folder, a single file, a note-only material, a note-only announcement,
    an announcement with a folder);
  - every other target is byte-identical with and without comments.
- [x] T013 `ReplicaRole.COMMENTS` in `placement.py`, and its note in `replicas.py`:
  - the Spanish layout of plan D5;
  - rewritten only when its bytes change.
- [x] T014 The living file of spec 005, and any other reader of a topic folder, skip the comments file. Tested.
- [x] T015 Counts in the class events and the run's log line (plan D6). Tested against the FR-007 rule.
- [ ] T016 Deploy:
  - the host, then the image, outside 15:00–17:30;
  - the first read's counts are checked against the probe's;
  - D5 (`damaged_names`) is recorded in research R1;
  - the ten-day record of SC-004 starts in #312.

## Slices 4 and 5

Planned when slice 3 is merged: interpretation through the API workspace (FR-008–FR-010) and linking (FR-011,
FR-012).
