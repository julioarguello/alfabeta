# Feature Specification: Classroom comments, kept in Drive, interpreted and linked to facts

**Feature Branch**: `docs/312-spec-011-class-comments` (spec dir `011-class-comments`)

**Created**: 2026-12-01

**Status**: Draft

**Amended**: 2026-12-09 — FR-001a's hash key lives in the keychain, not the data folder ([plan.md](plan.md) D3);
2026-12-10 — FR-009 and FR-010, for how the comments are sent (plan D7); FR-011 and FR-012, for what a comment can be
linked to today (plan D11, D12)

**Input**: Operator's requests (translated from Spanish), julioarguello/alfabeta#312:

- 2026-11-30: "I am not sure it is taking the comments into account, the public ones and the private ones. I think
  they matter." Asked which: «Todos, compañeros incluidos» ("All of them, classmates included").
- 2026-11-30: "From those comments something that matters can come out, such as an exam or a clarification of a date
  … texts an LLM would have to interpret to carry them to the homework tasks or … to the calendar … one more input."
- 2026-11-30: "What matters is also to link these comments to facts: if they are about a topic, link them to that topic
  in the material for the notebook; if they are about an event, link them to that event … so that it feeds back. And I
  think they should be saved in Drive."
- 2026-11-30: "The program never writes a comment. In fact, the program does not write in Classroom … it only reads."
- 2026-12-01: asked whether a classmate's name is kept or replaced by a fixed alias («Compañero A»), with the alias
  recommended as the least data: «Nombre real» ("Real name"). Then, asked to approve the constitution's amendment for
  the real name: «No me importa el nombre de los menores, pero sí me importa que sea una relación unívoca. Podríamos
  quedarnos con las iniciales. Ejemplo: <first name> <surname> <surname> es <three initials>» ("I don't care about the
  minors' names, but I do care that it is a one-to-one relation. We could keep the initials.").

## Context and scope

Every comment on Classroom is dropped today: spec 001 FR-009 has the extractor skip class and private comments and their
authors, and constitution III keeps only what alfabeta's function needs and lets the unattended read take only the
student's own material. Yet a comment can carry a fact: a teacher answering «el examen pasa al jueves» under an
assignment, a private note returning a correction, a classmate asking whether page 40 enters. This spec reads them all,
keeps them where the family reads them, and turns the facts they carry into the proposals alfabeta already makes.

### What a read already opens

Every read, scheduled or by hand, opens «Trabajo de clase», then the detail page of every item listed there, then the
class's stream (`skills/classroom-sync/scripts/extract.js`, `captureClass`). A comment added today to an item of September is on a page the
read already opens: nothing extra has to be visited to see it. Private comments show only on the item's detail page;
class comments on an item's detail page and on a stream post.

### What is not known yet

The real pages saved by S3 (2026-10-25 and 26), checked on 2026-12-01, show only the empty threads («Ningún
comentario de clase», «Ningún comentario privado»), so the shape of a page with comments is unmeasured:

- whether Classroom shows every comment or collapses older ones behind a button, on the detail page and on a stream post;
- whether each comment carries a stable id in the page;
- how the page marks the author's role (the teacher, the student, a classmate) and the date (relative or absolute).

A live probe, observe-only and with no press, measures them after a real read (research R1, [research.md](research.md)). A button
that must be pressed to show comments is a question for the operator, as «Ver más publicaciones» was (#288).

Out of this spec:

- Writing anything in Classroom: a comment, a reply, a reaction (constitution IV; the operator's words above).
- Comments on the digital textbook, on Drive files or in Gmail.
- Attachments inside a comment: their links are kept as text in the comment; nothing is downloaded.
- The cloud read (spec 001 US7, measured closed): this spec is for the Mac's read.

## Clarifications

### Session 2026-11-30

- Q: Which comments: the student's and the teacher's, or every one? → A: «Todos, compañeros incluidos». Class and
  private, from the teacher, the student and classmates.
- Q: Where are they kept, and how are they used? → A: In Drive, readable by the family, and interpreted by an LLM that
  links each to a fact: a topic (its notebook material) or an event (agenda, calendar, tasks). A teacher's comment is a
  fact; a classmate's is a notice the family checks. Never written to Classroom.

### Session 2026-12-01

- Q: A classmate's name: kept, or replaced by a fixed alias per class? → A: first «Nombre real», then, asked to approve
  the amendment that the real name needs: the initials, as long as each stands for one person («relación unívoca»).
  Every author but the student is kept as their initials (FR-001a); the name is read only in memory and never stored.
  A notebook, the agenda and the calendar get a comment's words as «el profesor», «un compañero» or «el alumno»,
  without initials (FR-011, FR-012). Constitution 2.14.0 amends III.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every comment is in the item's folder in Drive (Priority: P1)

After a read, each item and each stream post with comments has a comments file next to its material in the student's
Drive folder: class comments and private comments apart, in date order, each with its author and role.

**Why this priority**: it is what the family reads, and the input of the rest.

**Independent Test**: on invented pages with class and private comments from a teacher, the student and two
classmates, a read and an apply leave one comments file per item with all of them, roles shown, nothing else changed.
A second apply with nothing new rewrites nothing.

**Acceptance Scenarios**:

1. **Given** an assignment with two class comments and one private comment from the teacher, **When** it is synced,
   **Then** its folder holds a comments file with the two under «Comentarios de la clase» and the private one under
   «Comentarios privados», each with author, role and date.
2. **Given** a stream post with a classmate's comment, **When** it is synced, **Then** the comment is in the post's
   comments file with the classmate's initials and the role «compañero».
3. **Given** a comment deleted in Classroom, **When** the next complete read of its class shows the whole thread and
   no longer that comment, **Then** it stays in the file, marked «retirado de Classroom», as a withdrawn item does
   (spec 001 FR-027).

### User Story 2 - A teacher's comment that moves an exam moves it (Priority: P1)

**Given** a teacher's comment «el examen será el jueves 10» under an assignment, **When** the read ends, **Then** the
interpretation proposes the exam and its date as a detected exam, the path a post takes (spec 001 FR-020b), citing the
comment; the agenda and the calendar show it with its source.

**Independent Test**: with the model replaced by a fake that returns a fixed answer, one teacher comment yields one
proposal that cites it, and the agenda line names the comment's date and author role.

### User Story 3 - A classmate's comment is a notice, never a date (Priority: P1)

**Given** a classmate's comment «el examen es el jueves», **When** it is interpreted, **Then** no date changes; the
agenda carries a notice «un compañero dice que … ; Classroom no lo confirma», citing the comment. This holds whatever the
model answers.

**Independent Test**: the fake model answers a date change for a classmate's comment; the proposal is downgraded to a
notice in code, from the role read on the page.

### User Story 4 - A comment about a topic reaches its notebook (Priority: P2)

**Given** a teacher's comment «entra también la página 40» on an item of a topic, **When** it is linked, **Then** the
topic's notebook material carries it with its date; a classmate's comment reaches it as «un compañero», without
initials.

### Edge Cases

- A comment whose author's role the page does not show is a classmate's (FR-004).
- The student's own comments are kept, and are notices like a classmate's: they are not the school's word.
- A comment edited in Classroom: with Classroom's own id it is a new version of the same comment (the file shows the
  latest, the state keeps both); with the fallback key (FR-003) it is a new comment and the old one is withdrawn. Either
  way only the new text is interpreted.
- The interpretation does not answer (no key, a refused call, no network): the comments are kept and the next read tries
  them again; nothing is lost and nothing else stops (constitution VII).
- A read that stops partway keeps the comments of the classes it read; a comment is withdrawn only by a complete capture
  of its class, as an item is (spec 001 FR-027).
- A thread Classroom shows only in part (some comments behind a button, FR-002) withdraws nothing.

## Requirements *(mandatory)*

### Functional Requirements

**Reading**

- **FR-001**: The read MUST capture every class comment on every item's detail page and every stream post, and every
  private comment on the student's items, that the page shows the student: the author's label (FR-001a), author role,
  date as shown and as an instant when it is absolute, and text as is (links included, as text).
- **FR-001a**: An author MUST be kept by their initials, never by name: the first letter of each word of the name the
  page shows, upper case, accents dropped («<first name> <surname> <surname>» → three letters). The relation MUST be
  one-to-one within the student's subjects: the same person always gets the same label, and two people whose initials
  match get a number after the second's (`ABC`, `ABC2`, invented), kept in the student's state. A person is told apart by
  Classroom's own id for them when the page carries one, else by a keyed hash of the shown name, computed inside the
  page, whose key lives only in the Mac's keychain, one per student (research R1 D2: the page carries no author id;
  plan D3, amended 2026-12-09: in the keychain the key never reaches the data home's backup in Drive). The name is read in memory, in the read, and never written: not to
  the capture, the state, the log or Drive. The student is «el alumno», with no initials.
- **FR-002**: Nothing MUST be written or pressed in Classroom to read them. If the probe finds comments collapsed behind
  a button, pressing it is the operator's decision, recorded here before it is built; until then the read takes what is
  shown and records how many it could not see.
- **FR-003**: Each comment MUST have a stable key: Classroom's own id when the page carries one, else a hash of the item,
  the kind, the author, the text and its place among identical ones (research R1 decides). A date the page shows relative («Ayer») never enters a key.
- **FR-004**: The role MUST come from the page's structure (the item's author, the student's own account, anyone else),
  never from the text or from a model. A role the page does not show is `classmate`.

**Keeping**

- **FR-005**: The student's state on the Mac MUST keep each item's comments by key, with every version of an edited one
  and a mark on one that a complete capture of its whole thread no longer shows. It is backed up to Drive with the rest of the
  state (spec 001 FR-035a).
- **FR-006**: Each item and stream post with comments MUST have a comments file beside its material in the student's
  Drive: inside the item's folder when it has one, else next to its single file or note, named so that it is told apart
  from the item's material. In Spanish, class and private comments apart, in date order, each with role, initials and date;
  rewritten only when its bytes change. It is never a notebook source: spec 005's living file skips it (spec 005 is
  amended). The teacher's grading comment stays in `correccion.md` as spec 001 reads it; the private thread may repeat it.
- **FR-007**: No URL, log line, printed line, error message, JSON result, issue, pull request or commit MUST carry a
  comment's text, an author's name or their initials: counts only (constitution III). A name written inside a comment's text is not
  detected, as with the teacher's own text (spec 001 FR-009): a known limitation where the text is cited without names
  (FR-011, FR-012).

**Interpreting**

- **FR-008**: After a read with new or changed comments, alfabeta MUST send only those, each with its context (subject,
  item title, its dates, its topic), to the model through the operator's API workspace (constitution III), and turn the
  answer into one of two things, each citing the comment's key: an exam and its date, which is a detected exam (spec 001
  FR-020b); or a notice in the agenda for any other fact (a due date said to move, a page or topic said to enter an
  exam, a clarification). A due date Classroom itself shows always wins over a comment: the notice says they differ.
- **FR-009**: Only a teacher's comment MAY become a detected exam, by the same path and with the same confirmation as
  one read from a Classroom post. A comment of any other role MUST become only a notice in the agenda, naming the role
  and «Classroom no lo confirma»; it MUST NOT create an exam or change a date, whatever the model answers. So a call
  whose answer may become an exam MUST carry no comment but the teacher's (plan D7).
- **FR-010**: A comment that has been interpreted MUST NOT be sent again unless its text changes, or its author turns
  out to be a teacher. A failed interpretation MUST leave the comment pending for the next read and
  stop nothing else.

**Linking**

- **FR-011**: A teacher's comment linked to an event (an exam, a due date) MUST be cited by that event wherever it shows:
  the agenda line today, and the calendar event's description once spec 003 writes it. alfabeta writes no task (spec
  003 FR-024), so there is none to cite it. Any other role's comment stays a notice (FR-009). *(Amended 2026-12-10.)*
- **FR-012**: A class comment linked to a topic MUST reach that topic's notebook material with its date and role; a
  classmate or the student appears there as «un compañero» or «el alumno», never by name or initials. A private comment
  MUST NOT: it is the teacher and the student on the student's own work, which never enters a notebook's material
  (spec 005 FR-010, constitution III). *(Amended 2026-12-10.)*
- **FR-013**: Everything is per student: one student's comments never reach another's state, folder or notebook.

### Key Entities

- **Comment**: item or post it belongs to, kind (class, private), key, author label (initials), role (teacher, student, classmate),
  date shown and instant, text, versions, withdrawn mark, interpretation status.
- **Author**: Classroom's id for the person or the keyed hash of the shown name, and the label (initials, with a number
  when shared). Never the name.
- **Comment proposal**: the comment's key, the kind of fact, the fact (an exam's date, or the notice's text), and what
  it became (applied, notice, rejected).

## Success Criteria *(mandatory)*

- **SC-001**: On the invented pages, 100 % of the planted comments are in their comments files, with the right role.
- **SC-002**: No classmate's comment creates an exam or changes a date in any test, whatever the fake model answers.
- **SC-003**: No log, output or repository file of a test run holds a planted comment's text, author name or initials;
  no file at all holds a planted author's name.
- **SC-004**: Over ten school days of real reads, every comment the family finds in Classroom is in Drive (recorded in
  #312, counts only).

## Assumptions

- The model is called through the operator's API workspace with the key `claude set-key` stores (spec 005), within its
  monthly cap; a few comments a day cost little.
- Comments are few next to the material: interpreting only the new ones keeps each read's cost and time small.
- The comments file sits in the school-year folder, which spec 001 shares with the student's own accounts (constitution
  VII); a classmate appears there by initials only.

## Dependencies

- Constitution 2.14.0 (III amended for comments).
- Spec 001 FR-009 and US6 amended by this spec; spec 001 detected exams (FR-020b), agenda and calendar; spec 005's
  living file (amended: it skips the comments file) and topic material; spec 006 container read.
- Research R1 (the live probe) before the extractor changes.
