# Feature Specification: A topic's study material, prepared in its notebook and on paper

**Feature Branch**: `docs/21-spec-002-study-pack` (spec dir `002-study-pack`)

**Created**: 2026-10-26

**Status**: Draft

**Amended**: 2026-10-28 — the day before an exam: alfabeta's `exam build` asks the topic's notebook
for a theory sheet and a problems sheet and prints them (User Story 7, julioarguello/alfabeta#97;
the command is julioarguello/alfabeta#106).

**Amended**: 2026-10-28 — confirmed blocks are provisional until the teacher's announcement of the
exam: a point it names that no block covers gets one video, and a video's exclusions need a source
(FR-001, FR-022, User Story 1; julioarguello/alfabeta#121).

**Input**: Operator's description (translated from Spanish and condensed): "Prepare in advance the
material the student needs, to cut the time spent preparing exams. Short explainer videos in
Spanish; if the subject is taught in Basque or English, explain in Spanish and give the terms in
that language. Sources: the textbook, what the teacher posts in Classroom, and the student's own
class notes. The parent is the 'teacher' at home, knows no Basque, and needs material in Spanish.
Name every generated piece so it is obvious what it is. Do not overwhelm the student. One notebook
per topic. Make videos when Classroom moves to a new topic. And be able to print all of it, mind
maps included, filed in the Drive."

## Context and scope

This is the third epic that [spec 001](../001-classroom-sync/spec.md) names, «Prepárame el tema»
("prepare the topic for me"), tracked in julioarguello/alfabeta#21. It takes the
topic folder that the textbook capture and `classroom-sync` (spec 001) fill, and turns it into
material to study from: inside the topic's Gemini Notebook notebook for the student, in the
topic's `notebook/` folder in Drive, the parent's material included, and in one printable document
for paper.

The procedure was run by hand on one topic on 2026-10-26, as the `study-pack` skill
(julioarguello/alfabeta#20). This spec states what that procedure must guarantee so it can run
without someone watching; the measurements behind each requirement are in
[About preparing study material in advance](../../docs/explanation/study-material.md) and in the
skill's own table of measured behaviour.

A second procedure was run by hand and checked 2026-10-28, for one exam the next day: two sheets
on paper for the day before the exam, a theory sheet and a problems sheet (the topic's
`Teoría para el examen` and `Problemas tipo` PDFs). An agent wrote them that day from the topic
folder; the operator then decided that alfabeta makes them by itself, with its own command
`exam build` asking the topic's notebook (User Story 7, FR-029 to FR-037, and the
[command contract](contracts/cli.md)). They add to the spaced practice of Stories 1 and 5 and do
not replace it: the design page's case against material made only the night before still holds;
these sheets narrow what was practised to what the announcement names.

Out of this spec: writing to Classroom or to the textbook platform, the calendar beyond the facts
spec 001 puts there and the two links of FR-026, audio overviews, and recognising handwriting in the class-note
photos (it is a dependency, not a requirement here). Running `exam build` by itself when an exam is
close belongs to the unattended runner (spec 001 User Story 7) and is later work.

## Clarifications

### Session 2026-10-26

- Q: When are the videos made? → A: When Classroom shows material in a new topic, judged by
  Classroom's posting dates; the previous topic is then finished. An announced exam makes the pack
  at once, whatever the dates say. Revised by the operator the same day: the goal is study day by
  day, so material is made as the teacher's content arrives, not only when a topic ends; detecting
  the end of a topic is not deterministic, so err on making too much rather than too little; an
  announced exam is a clear trigger to make more, early enough to be used; and nothing for the
  student is labelled optional, because what is optional does not get done. Settled in three
  moments that need no end-of-topic detection: «HOY» on every new material, «REPASO SEMANA» on a
  fixed weekday, «EXAMEN» as soon as an exam is known (FR-020 to FR-023).
- Q: Which source wins when they disagree about what the exam asks? → A: The student's class notes,
  then Classroom, then the textbook. The teacher's material prioritises scope; it does not limit it.
- Q: In which language is each piece? → A: Explanations, videos and the study guide in Spanish, with
  each key term also in the subject's language. Practice, quiz and flashcards in the subject's language.
  Everything for the parent in Spanish. (The exam's problems sheet aside: FR-029.)
- Q: How many notebooks per topic? → A: One. The parent's material does not go into it.
- Q: What is a block, and how many videos? → A: A block is an idea the exam can ask, grouped so two
  ideas students confuse stay apart. Two or three blocks per topic, one video each, a few minutes
  long.
- Q: What may a video be told not to explain? → A: The other blocks, and what a source says is out
  of the exam — the teacher's announcement, the teacher — with that source named. Never a textbook
  lesson, a notes page or a Classroom item because the teacher's sheets do not practise it. Measured
  2026-10-28 on one topic: the blocks were cut from the weight of the handouts before the notes and
  the announcement arrived; a video's prompt excluded an idea the textbook gives a whole lesson and
  the mind map a first-level branch, and the announcement named it as one of its three points.
- Q: What happens when the announcement arrives after the blocks were confirmed? → A: Its points
  are compared with the blocks; a point no block covers gets one video for that point, numbered
  after the existing pieces. Nothing else is made again: the exception to FR-001's freeze is one
  video per uncovered point, not a new pack. The two-or-three count yields to the announcement: a
  pair split under FR-003 never takes the slot of a point the teacher named.
- Q: How does the student know where to start? → A: Every piece is numbered in study order and its
  title says what it is, what about and how long; a note numbered 0 says what to do first. Titles
  are in Spanish, as the constitution asks of everything the family reads, even when the piece's
  content is in the subject's language.
- Q: What happens with a teacher's answer key that is wrong? → A: Every numeric answer is
  recomputed. The parent's guide shows the correct value next to the sheet's, neutrally; nothing
  the student sees repeats the wrong value or names the teacher. (Revised for the exam's problems
  sheet only, in the session below.)
- Q: Can it all be printed? → A: Yes: one A4 PDF per topic in the topic's Drive folder, with every
  piece except the videos, the mind map included; and each of the parent's documents as its own PDF.
- Q: Does any of this go in the calendar? → A: No study blocks and no reminders: the calendar holds
  only facts read from Classroom. (Revised by spec 003: plus warnings that restate those facts; and by
  spec 007: plus exams the family declares, labelled as such.)
- Q: May an exam's calendar event point to the topic's material? → A: Yes: the description of the
  exam event that is already there carries two links, to the topic's Drive folder and to its
  notebook. No new event is created for it.

### Session 2026-10-28

Written after an exam was prepared by hand the day before it. The first answers record what was
done that day; the last three, what the operator decided once it was done (User Story 7).

- Q: Where does an exam's scope come from? → A: From the teacher's announcement of the exam on the
  class's Classroom stream, whose text and date spec 001 captures. The theory sheet's sections are
  the announcement's points, in its order. (Revised by spec 007: with no announcement, the
  family names the topics, and the sheets cover all of them.)
- Q: What does the student work through the day before? → A: One theory sheet that follows the
  class notes (notes > Classroom > textbook), sized to the study slot the family has: a 90-minute
  slot took four A4 pages. Each term comes first in the subject's language, because the exam is
  written in it, then in Spanish. The sheet opens with a timed plan for the slot whose last step is
  a blank-page recall. A study guide generated before the class notes reached the folder is stale
  and is regenerated before anything is printed; that day the topic's guide was stale and was not
  regenerated.
- Q: What does the student practise? → A: One problems sheet. Every problem of the teacher's
  Classroom photocopies goes into a pattern, with as few patterns as possible: one formula is
  about one pattern, and the direct and the inverse use of a formula are the same pattern; a
  pattern can also be a chain of formulas or a classification with none. For each pattern the
  sheet works the hardest problem, one the teacher assigned when there is one: the statement in
  its original language, a Spanish translation, and the solutions after a page break. Two
  photocopies fitted six patterns.
- Q: How did the numbers reach that day's sheets? → A: The agent that wrote them computed every
  result with a script, though a few unit conversions and derived figures were still typed. The
  script recomputed every answer the photocopies print, at the precision it is printed with, and
  reported three wrong answers on the teacher's sheet and a worked example of the textbook that
  contradicts itself; each disagreement was listed with the printed and the computed value.
- Q: The answer read 2026-10-26 says nothing the student sees repeats a wrong value of a
  teacher's key. Does that hold for the problems sheet? → A: No; this revises it for that sheet
  only. The student solves these problems on the photocopy, where the wrong value is printed
  beside the exercise, so the sheet lists the printed answers that do not match, with both values,
  after the solutions and under a neutral heading that names no one. Every other piece keeps the
  earlier rule; the practice sheet never reuses the teacher's data (FR-006), so it never shows a
  teacher's key. (The table was withdrawn in Session 2026-11-06.)
- Q: Who prepares the two sheets after that day? → A: alfabeta, by itself, through the topic's
  notebook. The operator does not want to prepare an exam in front of Claude, but to have their own
  tool do it unattended, and chose that alfabeta's command `exam build` asks the notebook for the two
  sheets as reports with fixed prompts and prints them, with no Claude and no Claude API («Sí, haz
  tu recomendación. Y actualiza el README con estos comandos que tendríamos en alfabeta»). The two
  sheets are therefore pieces of the notebook, in the moment «EXAMEN» (FR-014), and each is also
  printed on its own into the topic's `exam/` folder.
- Q: Where in the topic folder do the printed sheets go? → A: In its `exam/` subfolder, whose name
  carries no date; the exam's date stays in each file's name, so a second exam on the same topic
  sits beside the first (spec 007: «sin fecha» when no date is known). The operator set this when deciding the topic folders' layout, with every
  directory name the code decides in English, because the project is public; file names keep their
  language. The constitution was amended the same day to match (2.2.0, julioarguello/alfabeta#110).
  That day's two PDFs were moved there by hand.
- Q: Who computes the numbers, then? → A: The notebook, as an accepted risk. The operator accepted
  it because the parent's guide checked 2026-10-26 got right the three answers the teacher's sheet
  printed wrong. That guide's prompt carried those corrections, recomputed beforehand (the
  `{corrections}` of the parent-guide prompt), so whether the notebook finds a wrong printed
  answer by itself had not been measured (Session 2026-11-06 measured it: it does not). A check by a
  model that executes code may later be added for that step alone (FR-036).
- Q: What if notebooks are switched off, or `nlm` does not work? → A: The command refuses before it
  asks the notebook for anything, with a message that says why, and prints nothing: the notebook is
  an optional output that can break (constitution VII).
- Q: Where does the rest of the pack go, now that a topic folder holds only folders? → A: In the
  topic's `notebook/` folder, named after the product, like `classroom/` and `sciencebits/`:
  everything the notebook generates, the videos copied from it, the printed topic, the blocks and
  the parent's documents. It replaces `docente/` and the files the pack left at the topic's root.
  There is no separate folder for the parent: the practice sheet already carries its solutions.
  «cuaderno» was rejected, because for a student it means their own notes. The operator decided
  it with the exam sheets' folder (constitution 2.2.0, julioarguello/alfabeta#110); the class notes
  are in `notes/` (it was `apuntes/`).

### Session 2026-10-29

- Q: When the student's notes hold schemes, what shape does the study material take? → A: The
  schemes' shape. The blocks, their order and their names are the scheme's branches, in the
  student's words; the textbook and Classroom are hung from those branches, and every piece says
  which branch it covers. The operator asked for it after seeing the physics-and-chemistry Tema 01
  pack laid out in the textbook's order leave the student lost, and made it constitutional
  (constitution 2.3.0, principle X; julioarguello/alfabeta#128). The source ranking of FR-002 is
  unchanged: it decides what the exam asks, the schemes decide how the material is laid out.
- Q: Who checks the transcription of the student's notes? → A: Nobody by hand. The operator said
  there will be no human reviewer: each doubtful reading is settled by agreement with another
  source — the topic's own first (textbook in both languages, the other pages of the notes,
  Classroom), an external reference only if none settles it — and the source is written beside the
  word. A word no source settles stays marked with the sources tried.
- Q: What does the student open first? → A: «0 · Guía de estudio». The operator asked that the
  material be in order and that 0 be the study guide, telling him very briefly how to use each video
  (taking notes), what is expected of him once the session is over, with times that are not
  aggressive, and breaks (FR-015). The separate start note goes.
- Q: Where does the theory go, then? → A: Not in the guide. Seeing the first guide (plan plus
  content) the operator found it too dense — "se va a agobiar" — and asked for the guide to hold
  only how to study, pointing at the other pieces, and for a summary to study from, condensing the
  student's notes: «Resumen de tus apuntes», on the notes' schemes, one short part per
  session (FR-015).
- Q: How does the student reach the videos, when a viewer may not see them in the notebook? → A:
  Through Drive, always. The operator checked on the student's account that the notebook showed
  every piece but the three videos, and asked that the guide link each video straight to its copy
  in the topic's `notebook/` folder in Drive, whether the notebook shows it or not, so he never
  gets lost (FR-039).
- Q: What went wrong generating the pack by hand on 2026-10-29? → A: Four things, measured on
  one biology topic. (1) Asking the notebook to copy the guide's plan verbatim worked two times out
  of five: the other three came back rewritten — one replaced every piece with sources, added a
  calculus of energy expenditure and turned the four Drive links into one generic address (FR-040).
  (2) The summary, made before the textbook in Basque was a source, gave as Basque terms the
  Spanish words the student had written in his notes, with his spelling, and kept a reading no
  source had settled; the quiz carried one invented
  word (FR-041). (3) The student's account saw every Studio piece but none of the three videos,
  not even the oldest — the guide's Drive links are how he reaches them (FR-039). (4) Classroom held
  nothing for the subject and no exam was announced, so the blocks came from the notes' schemes
  alone and every textbook lesson without a branch stayed a question for the family; the operator
  capped the whole topic at two hours of study, two 45-minute blocks with a 15-minute break
  (FR-042).

### Session 2026-10-30

Lessons from extending the same biology topic by hand with eight new pages of notes, recorded for
the final implementation.

- Q: Do new pages about another body system mean a new topic? → A: Not by themselves. The pages on
  the respiratory and the circulatory systems looked like a second and a third topic; the textbook
  topic already being studied holds both as its lessons 6 and 7. A page belongs to the textbook
  topic whose lesson headings cover it (FR-044); the family had expected the respiratory system and
  did not see it because the page's title was in the subject's language («Arnas aparatua»).
- Q: How does a pack grow when the notes add blocks? → A: Not the way it was done by hand that day.
  The run kept the three digestion videos, added one video per new block and made the summary,
  mind map, practice sheet, quiz, flashcards and guide again over five blocks. That broke spec 005
  FR-012 (adding material regenerates nothing), redid what the student already had, and made every
  topic-wide piece denser — the operator's complaint: «es un tema muy extenso … cómo hacemos para
  que no sea muy denso?». A panel of four advisors and a devil's advocate (run by hand, the same
  evening) agreed that the density came from topic-wide pieces regenerated on growth, not from a
  missing boundary, and that no per-subject «strategy» setting is needed; it split on what the
  stable unit is.
- Q: What is the stable unit, then? → A: For a subject with a textbook, the textbook's lessons: they
  are known before any notes arrive, so new material falls into a slot that already exists (the
  operator: «el propio libro marca los subtemas»). A long textbook topic is split along them into
  subtopics, and each subtopic is treated as a topic of its own — folder, notebook and pack
  (constitution 2.4.0; the operator chose it over one notebook with subtopic-numbered pieces, after
  counting about 25 pieces for the whole Bio topic in one notebook). Inside a subtopic the blocks
  still follow the student's scheme (FR-038). A redone scheme reaches only its own subtopic
  (FR-043, FR-044). Subjects without a textbook are left as they are until the family first
  prepares one of them. The code is julioarguello/alfabeta#146.
- Q: Can a piece be held to one part of a notebook? → A: Measured: a quiz of 10 questions asked
  with a focus on the respiratory block of the Bio notebook, which held five blocks, came back with
  all 10 on that block (one drew on the excretion lesson's paragraph about water vapour in exhaled
  air, still about breathing). Per-block pieces inside one notebook are possible; the operator
  still chose one notebook per subtopic.
- Q: How is an exam over several subtopics prepared? → A: By preparing each of its subtopics'
  notebooks (the operator: «que preparar un examen sea preparar todos los cuadernos»), rather than
  a temporary exam notebook or the last subtopic's notebook holding everyone's sources, which were
  the two alternatives put to him (FR-045).
- Q: Does the 45-minute limit still hold with five videos? → A: The limit is the length of a study
  block, not of the topic. The guide gives each video about 15 minutes (watch, draw his own scheme,
  compare it), so a videos block holds three; five videos and the checking block do not fit in two
  hours without cutting what he does with each video. The topic takes as many blocks as it needs,
  at most two a day with the 15-minute break between them (FR-042).
- Q: Which terms when the textbook in the subject's language lacks a lesson? → A: Its capture had
  stopped at lesson 5 when the session expired; lessons 6 and 7 had no Basque source in the
  notebook. The run settled each Basque term against an external reference (the Basque Wikipedia
  articles on the respiratory system, blood and the heart) and passed the list to every prompt
  explicitly. Capturing the missing lessons comes first; the external reference is the fallback
  (FR-041).
- Q: Does `nlm download` take the profile like the other commands? → A: No. It reads `nlm`'s default
  profile only, so the run sets `auth.default_profile` to the notebook owner's profile and restores
  it afterwards (measured 2026-10-28 and again 2026-10-30, `nlm` 0.15.8).

### Session 2026-10-31

- Q: What does a piece do when the notes state a fact a source contradicts? → A: It teaches the
  source's fact and tells the student his page says otherwise, unless the notes insist (FR-046).
  The notes lead the structure and the wording (constitution X), not the facts: a fact written
  wrong in class is most likely a misreading, and the operator decided that the material corrects
  it, «salvo que los apuntes insistan». Measured 2026-10-31 on the biology topic: page 12 of the
  notes calls hemoglobin «una proteína de la superficie del glóbulo rojo»; the summary and one
  flashcard made that day repeated it, while the practice sheet, made from the same notebook, put it
  inside the cell — one notebook teaching both. The Spanish textbook (lesson 7) says what
  hemoglobin does, not where it is; the Basque Wikipedia article «Hemoglobina» says «barruko
  hemoglobina» (inside). So that correction came from an external reference, the fallback FR-046
  allows where the textbook and the teacher's material are silent on the point.
- Q: How often does it happen? → A: The same day, all thirteen pages of that topic's notes were
  read against the textbook in both languages: three facts the textbook contradicts (vitamins
  under the «inorganic» branch, carbon dioxide «expelled through the blood», arteries and veins
  labelled by the gas they carry), none of them repeated or boxed; and three the textbook does not
  treat that the notes repeat, one of them three times inside a box (glucose «entering the
  mitochondrion»). The first three were corrected in the summaries; the last three became
  questions for the family.
- Q: Why did the student not see three notebooks shared with him? → A: A shared notebook is not
  listed for the viewer until it is opened once through its link (FR-047). Measured 2026-10-31:
  the three biology notebooks, shared as viewer with both of the student's accounts and listed by
  `nlm share status` as active, appeared in neither account's list («Todos», «Compartido conmigo»);
  once each was opened through its link, it was listed. nlm 0.15.8 asks for the notice email
  (`add_collaborator(..., notify=True)`, read in its source); whether it arrived was not checked.
  Google documents this only for NotebookLM Enterprise group shares
  ([Share notebooks](https://docs.cloud.google.com/agentspace/notebooklm-enterprise/docs/share-notebooks));
  for individual shares the same page says the notebook is listed, which these accounts contradict.
  «Cuaderno» names the notebook here, as the prompts already do to the student; the 2026-10-28
  rejection of the word was for the folder, where it would read as his own notes.
  The operator decided that the link goes where the student already looks: the topic's
  `notebook/` folder and the printed topic.

### Session 2026-11-06

- Q: Does the notebook find the printed answers that are wrong? → A: No. Three problems sheets of
  one real topic, generated through the notebook, carried the table, and it was false in all three:
  the notebook reads formulas printed as images badly and reports a correct printed answer as wrong,
  or turns other material into errors of the teacher. Recomputing by hand showed every printed
  answer of those photocopies right. Tightening standing rules did not converge, and a family reader
  cannot tell a false row from a true one.
- Q: What replaces the table? → A: Nothing on the sheet by default: the prompt tells the notebook
  not to compare and not to say that a printed answer is wrong. The student can still see a
  difference between a solution and the photocopy, and the sheet says nothing about it. Comparing is done outside the sheet, by whoever can compute: an answer recomputed
  and found wrong, if the family wants it on the sheet, goes in as a standing rule (spec 009), which
  prevails over the prompt. The operator decided this on 2026-11-06.
- Q: What became of those three sheets? → A: The operator chose, that once, to have the third
  corrected by hand against the sources and printed, instead of generating a fourth. Each run had
  fixed the last one's errors and brought new ones. It is not a procedure: this spec still says
  nobody writes the sheets by hand.

### Session 2026-11-07

- Q: Which problems does the problems sheet use when the notes hold solved problems? → A: Those too.
  The operator decided that a problem solved in the notes is matched to its statement (spec 005,
  FR-016d). The sheet shows the statement when the sources hold it and says it is missing when they do
  not; it never writes one. A real topic had no photocopy with problems and two solved in the notes.
- Q: Where does a book read for a subject go, when it is no textbook unit? → A: In its own folder,
  `<YYYYMMDD> - Irakurketa - <title>`, with no `Tema NN`, which stays for textbook units. The
  operator confirmed the name, and said the book's exam was independent of the subject's, so the
  run asks which it is (FR-048). The folder never counts as the subject's most recent topic, or the
  subject's next exam and its notices would land in the book.
- Q: Can Studio copy a long answer key word for word, from the prompt, into a guide? → A: Not in
  what was measured, on a notebook holding only the publisher's 31-page guide. One report kept the
  opening chapters and then wrote filler rows and changed solutions; two shorter reports, with the
  key row by row and told to copy it literally, answered the pending questions with invented
  citations and invented whole questions. A script compared every row with the key, which is how
  this was seen. The piece was written from the key and printed with the skill's renderer (FR-048).
  Whether a key held as a source would fare better was not measured. The regular parent guide
  (FR-012), which recomputes from its sources, was not part of this measurement.
- Q: How does a student tell a problem of the class from one nobody in the class set? → A: The
  sheet says so, on every such problem (FR-049). The operator asked for practice problems in a real
  problems sheet, for two laws with none in any source, asked to have them marked, and then asked
  for the mark to be general. A problem the tool, the notebook or the family wrote says nothing about what enters
  the exam or how the teacher asks. Those problems were added by hand to that one sheet, on the
  operator's word: the notebook is still told to use only the class's problems, adding them is no step of
  `exam build`, and generating the sheet again would drop them.
- Q: Questions on a book are days away, the student read half of it and the book is not there: does a
  guide's question stay «Pendiente»? → A: Not if the family says so. The operator asked for as many
  answers as possible, so a study document answers them all, each marked with how far it can be
  trusted, and a second agent that has not seen them solves them apart (FR-048). No answer passes as
  confirmed, and the document leaves the notebook when the photos arrive.
- Q: Can one document hold a piece's text in Spanish and in the subject's language? → A: No (FR-050).
  The operator was given one guide with both mixed and asked for two, always: mixed, it is a mess.

### Session 2026-11-08

- Q: The textbook has its own tests, recorded for the teacher: does the study guide send the student
  to them? → A: Yes (FR-051). For a Tecnología exam the operator asked the guide to include the
  tecno12-18 tests — the interactive version of each part, with tests between pages, and the
  chapter's global test — and then asked for it to be the rule. The student does them himself, in
  the version the teacher asked for; the tool never answers them on his account, and no piece gives
  their answers before he has done them, or the result the teacher sees would not be his.

### Session 2026-11-09

- Q: How is a piece laid out, and how do two languages share it? → A: To be scanned (FR-052,
  constitution XI). Reading the exam material of a topic taught in Basque, the operator found the
  notes "overuse 'brick' text, with little structured text, which makes learning harder", and the
  languages "so intermixed that it is hard to read quickly" («abusan de texto "ladrillo" y veo poco
  texto estructurado, lo cual dificulta el aprendizaje… cuando es multi-idioma está tan entremezclado
  que es complejo leer rápidamente»). He did not want that material redone then, but the rule in the
  most basic prompts, "for everything" («esto aplica para todo»).

### Session 2026-11-12

- Q: The student is a viewer of the notebook; should he be able to change it? → A: Yes. The
  operator, 2026-11-12: every notebook is shared with the student's two accounts as editor, always
  (spec 001 Session 2026-11-12, FR-011b, FR-011c; julioarguello/alfabeta#233). This skill runs
  `notebook share` for the topic before it generates anything, so a notebook nobody shared is
  shared by the first run that touches it. The requirements that keep the parent's material out of
  Studio (FR-009, FR-010, FR-013) stand: an editor sees at least what a viewer saw.

## User Scenarios & Testing *(mandatory)*

The actors are **the family** (the parent who launches alfabeta and helps at home, reading Spanish
only), **the student** (who reaches the topic's notebook through the accounts it is shared with, as editor since 2026-11-12, spec 001
FR-011b; a viewer before) and **the teachers** (never interact).

### User Story 1 - An announced exam gets its full pack, checked before anyone sees it (Priority: P1)

An exam is announced. As soon as it is known, alfabeta proposes the topic's blocks from its folder,
taking the announcement's points, in its order, when it has them; once they are confirmed it makes,
in the topic's notebook, one explainer video per block, a practice sheet, a quiz and flashcards in
the subject's language, a study guide and a mind map. When the blocks were confirmed before the
announcement, it compares the announcement's points with them and makes one video for each point
no block covers, and nothing else. It checks every piece before showing it: the language of the
whole text, every number, and that the practice problems do not reuse the teacher's data.

**Why this priority**: an exam is the clearest deadline the student has, and the one signal that
needs no guessing.

**Independent Test**: with a test topic folder holding a teacher's sheet with a known wrong answer
and a subject with a known `language`, run the pack and check each piece against the acceptance scenarios.

**Acceptance Scenarios**:

1. **Given** a topic folder and confirmed blocks, **When** the pack runs, **Then** the notebook has
   one video per block, a practice sheet, a quiz, flashcards, a study guide and a mind map.
2. **Given** a subject taught in Basque, **When** the pack runs, **Then** the
   practice sheet, quiz and flashcards are entirely in Basque and the videos and study guide in
   Spanish.
3. **Given** a generated practice sheet that reuses a problem's data from the teacher's sheet,
   **When** it is verified, **Then** it is regenerated, and the family is never pointed at it.
4. **Given** a piece with a numeric answer that does not match its recomputation, **When** it is
   verified, **Then** it is not in the notebook when the run ends and the family is told which
   answer failed.
5. **Given** a run that changed the notebook account's output language, **When** it ends, by
   success or by failure, **Then** the setting is back to what it was before the run.
6. **Given** blocks confirmed before the announcement, **When** the announcement names a point no
   block covers, **Then** the notebook gains one video for that point, numbered after the existing
   pieces, and no other piece is made again.
7. **Given** a proposed video whose exclusion names a textbook lesson, a notes page or a Classroom
   item with no source saying it is out of the exam, **When** the blocks are shown to the family,
   **Then** that item is shown as a question, not written into the exclusion.
8. **Given** a generated practice sheet with no line saying its problems are not the teacher's,
   **When** it is verified, **Then** it is regenerated, and the family is never pointed at it.
9. **Given** a quiz in the notebook, **When** the student reads the list of pieces, **Then** its title
   says its questions are not the teacher's.

---

### User Story 2 - The parent's material, in Spanish and out of the notebook (Priority: P1)

The parent opens the topic's `notebook/` folder and finds, in Spanish, the blocks with the files
they came from, a guide with questions to ask at home and the expected answers, the teacher's
answer key recomputed with every mismatch marked, and a glossary in the subject's language, Spanish
and English. None of it is in the Gemini notebook, where the student studies; the `notebook/`
folder also holds what the student uses, and the family chose no separate folder for the parent.

**Why this priority**: the parent cannot help without it, and a wrong key discourages the student.

**Independent Test**: with the same test topic, check that `notebook/` holds the four documents as
PDF and Markdown, that the known wrong answer is marked with its correct value, and that the
Gemini notebook lists none of them.

**Acceptance Scenarios**:

1. **Given** a teacher's sheet with answers, **When** the pack runs, **Then** the parent's guide
   lists each exercise translated to Spanish with its recomputed result, and marks each mismatch
   with both values.
2. **Given** an exercise whose statement lacks a datum, **When** the pack runs, **Then** the
   parent's guide says so instead of inventing it.
3. **Given** the pack has finished, **When** the student opens the notebook from an account it is
   shared with,
   **Then** neither the parent's guide nor the glossary is listed.

---

### User Story 3 - The student opens the notebook and knows what to do today (Priority: P1)

The student opens the topic's notebook. The first item is «0 · Guía de estudio», the plan: every
piece by its number, how to use each video, how long each block takes and its breaks, with each
video linked to its copy in his Drive (FR-015, FR-039; it replaced, on 2026-10-29, a note
numbered 0 that named the one thing to do today). Every
title says which moment it belongs to (today, yesterday, the weekly review, the exam), what it is,
what about and how long, and none of them invites skipping it. The chat answers as a tutor: a hint
before the answer, explanations in Spanish with the terms in the subject's language.

**Why this priority**: a notebook the student does not know how to use is not used.

**Independent Test**: open the notebook as the student and read the list top to bottom.

**Acceptance Scenarios**:

1. **Given** a run has finished, **When** the notebook is opened, **Then** the note is first,
   names one task with its duration, and the piece it names is second.
2. **Given** any piece, **When** its title is read, **Then** it carries its moment, its number
   within that moment when there are several, its kind, its subject and, for a video or a quiz, its
   real length or number of questions.
3. **Given** every title and the note, **When** they are read, **Then** none says «opcional»,
   «extra», «si quieres» or anything that presents the piece as skippable.
4. **Given** a question in the chat, **When** the student asks for an exercise's solution,
   **Then** the tutor gives a hint first and does not attribute any source to a person.

---

### User Story 4 - The whole topic on paper (Priority: P2)

The family prints the topic. In the topic's `notebook/` folder in Drive there is one A4 PDF with
an index of every piece (videos marked as "in the notebook") and then each piece on a new page in
the numbered order: the practice sheet, the quiz with its answers at the end, the flashcards as a
table, the study guide and the mind map drawn as a diagram. Formulas print as formulas.

**Why this priority**: the parent prints what the student works on, and the platform has no print
view for a report or a mind map (the operator found that exporting a report to Google Docs lost
characters, 2026-10-26).

**Independent Test**: build the PDF for the test topic and check the index against the notebook's
list, the page each piece starts on, a formula and the mind map's legibility at print size.

**Acceptance Scenarios**:

1. **Given** a finished pack, **When** the topic is printed, **Then** the PDF's index lists every
   piece of the notebook in the same order and with the same titles.
2. **Given** the printed PDF, **When** it is read, **Then** each piece starts on a new page and the
   quiz's answers come after its questions.
3. **Given** a mind map, **When** it is printed, **Then** it fits one A4 page and its labels are
   readable.
4. **Given** a shared notebook, **When** the topic is printed, **Then** the first page carries the
   notebook's link under the title, and the topic's `notebook/` folder holds «Abrir el cuaderno.pdf»
   with the same link (FR-047).

---

### User Story 5 - Something to do every day the teacher posts, and a review every week (Priority: P2)

After each Classroom sync, every new material the teacher posted becomes a small piece for today in
its topic's notebook: a short quiz and a few flashcards in the subject's language, about that material
alone, titled «HOY» with how long it takes. What was «HOY» yesterday becomes «Ayer». Once a week, on
a fixed day, a «REPASO SEMANA» brings one short video per idea that arrived that week and a quiz
that mixes the week with earlier ones; that week's «Ayer» pieces then leave the list. Nothing
waits for a topic to end.

**Why this priority**: it is what makes the study daily instead of a rush before the exam, and it
needs the daily Classroom sync of spec 001 to exist.

**Independent Test**: feed the agenda of spec 001 with a material on Monday, another on Wednesday,
nothing on Thursday and an exam announced on Thursday; run the syncs and the weekly day, and read
the notebook's list after each.

**Acceptance Scenarios**:

1. **Given** a sync that brings a new material, **When** it ends, **Then** the notebook of that
   material's topic has a «HOY» quiz and «HOY» flashcards about that material only, under the note,
   and the previous «HOY» pieces are titled «Ayer».
2. **Given** a sync that brings nothing new, **When** it ends, **Then** no piece is made and the
   note names the oldest piece not yet done (the latest «HOY», «Ayer» or the review).
3. **Given** a material already covered by a «HOY» piece, **When** it is synced again, **Then** no
   second piece is made for it.
4. **Given** the weekly review day, **When** its run ends, **Then** there is one video per idea
   that arrived that week, a quiz mixing the week with earlier weeks, and none of that week's
   «Ayer» pieces.
5. **Given** a material without a topic in Classroom, **When** it is synced, **Then** its «HOY»
   piece goes to the notebook of its subject's most recent topic and the family is told.
6. **Given** an exam announced or declared, **When** the sync ends, **Then** the exam's blocks are
   proposed at once (Story 1) and the exam event carries the two links of FR-026.

---

### User Story 6 - The student's class notes lead (Priority: P3)

The family drops photos of the student's class notes into the topic's `notes/` folder. They are
transcribed literally, the transcription is checked by someone who can read the notes, and only
then does it become a source of the notebook — the most trusted one: when the notes show what was
taught, the blocks follow them.

**Why this priority**: the notes are the best evidence of what the exam asks, but turning photos
of handwriting into a usable source had not been tried when this was written.

**Independent Test**: with photos in `notes/` that stress an idea the textbook barely covers,
check that the proposed blocks include it.

**Acceptance Scenarios**:

1. **Given** photos in `notes/` with a checked transcription, **When** the pack runs, **Then**
   the transcription is a source of the notebook and the proposed blocks cite it.
2. **Given** photos whose transcription nobody has checked, **When** the pack runs, **Then** they
   are not a source and the family is told.

> Superseded on 2026-10-27 by spec 005 (julioarguello/alfabeta#44): transcriptions reach the
> notebook without a check, each page saying it is automatic and whether the student checked it,
> and only through the topic's living notes file: the pack adds no source of its own for them.
> The ranking of the notes first is unchanged.

---

### User Story 7 - The day before an exam, two sheets on paper (Priority: P1)

An exam is announced. The family runs one command: alfabeta asks the topic's notebook, with fixed
prompts, for two reports — a theory sheet the student works through in the study slot, following a
plan printed on it, and a problems sheet with one worked problem for each kind of problem the
teacher's photocopies hold — and prints each into the topic's `exam/` folder. Nobody writes them
by hand, and no Claude is involved.

**Why this priority**: the notebook's pieces are for practice spread over days; the day before an
exam the student has one slot, and needs what the announcement names, in the order it names it, on
paper.

**Independent Test**: run the command against a test notebook whose sources hold an announcement,
class notes, a textbook chapter and two photocopies, one of them with a known wrong answer and one
worked example that contradicts itself, for a 90-minute slot; then read the two PDFs against the
acceptance scenarios. It needs a real notebook: the command's own tests use a stand-in for `nlm`
and cannot judge what the notebook writes.

**Acceptance Scenarios**:

1. **Given** an announcement that lists three points, **When** the command runs, **Then** the
   theory sheet's sections are those three points in the announcement's order.
2. **Given** an exam whose announcement has not been captured, **When** the command runs with no
   `--topic`, **Then** it refuses, says so, and asks the notebook for nothing. (With `--topic`, spec 007
   User Story 5: both sheets over the topics named.)
3. **Given** notebooks switched off in the configuration, or `nlm` signed out or failing, **When**
   the command starts, **Then** it refuses with a message that names the cause, and prints nothing.
4. **Given** a study slot, **When** the theory sheet is printed, **Then** it fits the pages that
   slot allows (four for 90 minutes, measured once) and opens with a plan that divides the slot by
   section, whose last step is a blank-page recall; a longer sheet is printed and reported.
5. **Given** a term the class material writes in the subject's language, **When** it appears on
   either sheet, **Then** it is written first in that language, then in Spanish.
6. **Given** a study guide made before the last revision of the topic's living notes file,
   **When** the command runs, **Then** the guide is regenerated before anything is printed.
7. **Given** the teacher's photocopies, **When** the problems sheet is read, **Then** every
   exercise is in exactly one pattern, exercises printed on two photocopies are named as repeats,
   each pattern has one worked problem (one the teacher assigned when the pattern has one), each
   statement is in its original language followed by a Spanish translation (none for a subject
   taught in Spanish), and the solutions come only after a page break.
8. **Given** a photocopy with a known wrong printed answer, **When** the problems sheet is read,
   **Then** nothing on the sheet says that a printed answer is wrong or names anyone, unless a
   standing rule of the family gives that answer.
9. **Given** a problem solved in the notes, **When** the problems sheet is read, **Then** it appears
   in a pattern with its statement if the sources hold it, and otherwise says «Enunciado no disponible»
   and gives the notes' data, with no statement written for it.
10. **Given** a problems sheet the family asked to extend with practice problems, **When** it is read,
    **Then** each of them says it is not the teacher's, beside its statement and its solution, and
    none is in the table of patterns.

---

### Edge Cases

- The notebook account is at its usage limit: the run stops before generating, says when the
  window resets, and changes nothing.
- A generation fails or never completes: the piece is reported missing; the others are kept.
- The family has already renamed or deleted a piece by hand: the pack does not recreate it unless
  asked.
- The teacher posts more material into a topic whose pack exists (Story 5, scenario 2).
- A topic has no calculations: its videos have no worked example and its practice sheet holds
  questions instead of problems.
- A subject is taught in Spanish: practice, quiz and flashcards are in Spanish, and the glossary
  keeps Spanish and English. No piece asks for a translation or gives a term twice: the language
  placeholders of `prompts.md` take their castellano values (#224, #226).
- The mind map leaves out a block: it is reported; it is not regenerated, because its content
  cannot be steered.
- An exam is announced only in class, or spec 001 detected it in a material or an assignment, so
  there is no announcement: the command refuses it unless the family names the topics, which then are
  the scope (FR-030; spec 007 User Story 5).
- The exam is on an earlier topic than the subject's most recent one: the family names the topic,
  since the announcement does not give it (FR-030).
- The notebook's theory sheet runs longer than the slot allows: it is printed, and the command
  reports its page count; it is not regenerated (FR-031).
- A statement lacks a datum that the same page gives elsewhere (observed 2026-10-28: a mass where a
  volume was needed, and the density in a worked example beside it): the solution says so, with its
  result under each reading (FR-036).
- The notes, the teacher's sheets and the textbook name one quantity in different words, or give
  one name two meanings (observed 2026-10-28: «masa-kontzentrazioa» as a percentage on a sheet and in
  g/L in the book): the theory sheet shows each wording and how to tell them apart (FR-032).

## Requirements *(mandatory)*

### Functional Requirements

**Scope and sources**

- **FR-001**: alfabeta MUST propose a topic's blocks from its folder (class notes, Classroom
  material, textbook; not spec 005's living files, which repeat them), naming for each block the
  files it comes from, and MUST NOT generate until they are confirmed — the mind map excepted: it
  takes no focus, so it reads the sources, not the blocks, and the proposal maps its first-level
  branches like the textbook's lessons and the notes' pages. When the teacher's announcement of
  the exam exists and no scheme in the notes sets the blocks (FR-038), its points, in its order, are the proposed blocks; with a scheme, a point no branch covers is hung from the nearest branch, or gets its own video under FR-022 when no branch is near. Once
  confirmed, the blocks of a topic are not proposed again, with one exception: an announcement
  that arrives later reopens them for the points it names that no block covers (FR-022). A
  video's exclusion MUST name only the other blocks and what a source says is out of the exam,
  with that source; a textbook lesson, a notes page or a Classroom item is never excluded for not
  being practised in the teacher's sheets.
- **FR-002**: When sources disagree about what the exam asks, the class notes MUST win over
  Classroom and Classroom over the textbook.
- **FR-003**: Two ideas that the teacher's material or the parent's guide name as a typical
  confusion MUST fall in different blocks; a point of the announcement that holds such a pair is
  two blocks.

**Generation**

- **FR-004**: The pack MUST hold, in the topic's single notebook: one explainer video per block, a
  practice sheet, a quiz, flashcards, a study guide and a mind map. Class notes become a source
  as their literal transcription (spec 005, which superseded the check this requirement asked for).
- **FR-005**: Videos and the study guide MUST be in Spanish, giving each key term also in the
  subject's language (the one it is taught and examined in) as the class material writes it; for a
  subject taught in Spanish, once, as the class material writes it (#226).
  Practice sheet, quiz and flashcards MUST be in the subject's language, configured per subject.
  The exam's problems sheet is the exception (FR-029).
- **FR-006**: The practice sheet MUST go from a fully worked example to partly worked ones to
  problems without help, with the solutions in a separate section at the end, and MUST NOT reuse
  any numeric data of the teacher's sheets.
- **FR-007**: Any change to a setting of the notebook account that affects other notebooks MUST be
  undone before the run ends, whether it succeeds or fails.
- **FR-008**: A run MUST NOT create a second notebook for a topic.

**Verification**

- **FR-009**: Before the family is told the pack is ready, alfabeta MUST check the language of
  every piece's whole text (for a video, its on-screen text), recompute every numeric answer, and,
  for the practice sheet, compare its data with the teacher's sheets and check its mark (FR-049). The exam sheets of
  `exam build` are the one exception: nothing checks them before they print but their page count,
  neither their language nor their numbers, which the notebook computes (FR-036).
- **FR-010**: A piece that fails verification MUST NOT be in the notebook when the run ends; it is
  regenerated or reported.
- **FR-011**: Every teacher's answer key in the topic's `classroom/` (not in spec 005's living
  Classroom file, which repeats them) MUST be recomputed; each mismatch, and each statement
  missing a datum, is recorded for the parent's guide.

**The parent's material**

- **FR-012**: The topic's `notebook/` folder MUST hold, in Spanish: the confirmed blocks with their
  sources; a parent's guide with questions to ask at home and the teacher's sheets translated and
  recomputed, each mismatch marked neutrally; and a glossary (the subject's language, Spanish, English,
  one-line definition, formula). For a subject taught in Spanish nothing is translated and the
  glossary has one Spanish column (#226). The guide and the glossary as PDF and Markdown.
- **FR-013**: None of the parent's material may be visible in the notebook when the run ends.

**Order and names**

- **FR-014**: Every piece's title MUST be in Spanish and start with its moment — `HOY`, `Ayer`,
  `REPASO SEMANA` or `EXAMEN <weekday>` — followed by its number within that moment when there are
  several; it says what the piece is, what it is about and, for a video or quiz, its measured length
  or question count, with no date and no recipient. A piece in the subject's language says so.
- **FR-015**: When a run ends, the notebook's list MUST open with «0 · Guía de estudio», a report
  that numbers every other piece in study order, says how to use each video (notes taken on the
  student's own scheme), gives each session its minutes and a break, and says what the student can
  do when the session ends, and holds no theory; and among the pieces «Resumen de tus apuntes»,
  the notes condensed on their schemes, one short part per content block (FR-001), each studied with its video. The guide replaces the note «0 · Empieza aquí» (2026-10-29). `exam build`
  (FR-029) writes its note under its moment, «EXAMEN <weekday> · Empieza aquí», and leaves a note
  «0 · …» as it is (#141). No title and no note may
  present a piece as optional.
- **FR-016**: The notebook's chat MUST be set to answer as a tutor: a hint before the answer,
  Spanish explanations with the exam's terms, the source order of FR-002, the corrections to the
  notes of FR-046, and no attribution of a source to a person.

**Printing**

- **FR-017**: alfabeta MUST write one A4 PDF per topic into the topic's `notebook/`, holding an
  the notebook's link under its title (FR-047), an index of every piece in the notebook's order,
  then the study guide, then every piece except
  videos, each on a new page: the
  quiz with its answers after its questions, the flashcards as a table, the mind map as a diagram
  that fits one page.
- **FR-018**: Formulas MUST print as typeset formulas, and lists and tables as such.
- **FR-019**: Each of the parent's documents in `notebook/` MUST also print as its own PDF.

**Trigger and record**

- **FR-020**: Each sync that brings a new teacher's material to a subject MUST make, in the notebook
  of that material's topic, a «HOY» piece about that material alone: a quiz of about five questions
  and about five flashcards in the subject's language. The previous «HOY» pieces are retitled «Ayer».
  No video is made at this moment. A material already covered never gets a second «HOY» piece.
- **FR-021**: On a fixed weekday, set in the configuration, alfabeta MUST make a «REPASO SEMANA» per
  notebook that received material that week: one explainer video per idea that arrived, and a quiz
  mixing that week with earlier ones. Once it is verified, that week's «Ayer» pieces are deleted.
- **FR-022**: As soon as an exam is known — from the Classroom agenda or declared by the family —
  alfabeta MUST, for the topic or for each subtopic the exam covers (FR-045; the proposal asks the
  family which subtopics those are), propose the blocks and make the exam pack of Story 1 on confirmation; with
  no answer within one day, it makes it with the proposed blocks and says so. When the blocks were
  confirmed before the announcement, it MUST compare the announcement's points with them and make
  one explainer video per point no block covers, numbered after the existing pieces, and MUST NOT
  make any other piece again. The family is told how many afternoons remain before the exam.
- **FR-023**: No step may depend on detecting that a topic has ended. A material without a topic in
  Classroom goes to the notebook of its subject's most recent topic, never a book read for the subject
  (FR-048), and the family is told.
- **FR-024**: alfabeta MUST keep, per topic, a record: blocks, each piece with its notebook id,
  moment, title, language, verification result and date, the materials each «HOY» piece covers,
  and the corrections found. A later run reads it to avoid regenerating what exists.

**Boundaries**

- **FR-025**: alfabeta MUST NOT write study blocks or reminders of the study pack into the calendar,
  and MUST NOT create events for the study pack's material. The calendar holds only objective facts from
  Classroom and exams the family declares, labelled as such (spec 007), plus the warnings that restate
  those facts (spec 003, julioarguello/alfabeta#28), and the notice of a scheduled read that stopped
  (spec 006 FR-036, julioarguello/alfabeta#316).
- **FR-026**: When a topic has an exam event, its description MUST carry a link
  to the topic's Drive folder and one to its notebook, written once and not duplicated by later
  runs.
- **FR-027**: Nothing about the student MAY enter the repository: prompts, names, ids and paths
  come from the private configuration.
- **FR-028**: alfabeta MUST NOT type a password; the family signs in.

**The exam eve**

- **FR-029**: alfabeta MUST provide a command, `exam build` ([contract](contracts/cli.md)), that for
  a known exam (FR-022) asks the topic's notebook for two reports with fixed prompts, a theory
  sheet and a problems sheet, titles them as pieces of the moment `EXAMEN <weekday>` (FR-014),
  numbered after the pieces that moment already holds, rewrites the start note (FR-015), records
  them (FR-024), and prints each as its own A4 PDF (FR-018) into the topic's `exam/` folder,
  whose name carries no date: `exam/Teoría para el examen · TNN[X] (<D> <mmm>).pdf` and
  `exam/Problemas tipo · TNN[X] (<D> <mmm>).pdf`, with the topic's or subtopic's number and the exam's date
  (`(sin fecha)` with none, spec 007). The prompts are fixed texts of the repository, filled
  only with the exam's date, its announcement and that announcement's date, the study slot and the
  pages it allows, the subject's folder and language, and the grade level (and, with no announcement, the
  topic's name and the corrections of its `bloques.md`, spec 007). After filling, each prompt gains the student's and the
  subject's standing rules that speak to it, if any (spec 009 FR-003). Both reports are asked
  for in Spanish, terms and statements aside (FR-032, FR-035), with the report's own language
  option, so the account-wide setting of FR-007 is not touched. That makes the problems sheet an
  exception to FR-005, which puts practice in the subject's language: it is the sheet the parent
  reviews with the student, as observed 2026-10-28. No agent writes either sheet.
- **FR-030**: The exam's scope MUST come from the teacher's announcement of the exam, as spec 001
  captures it (text and date). The topic is the one the family names, or else the subject's most
  recent topic (FR-023): spec 001 files announcements outside any topic. An exam over several
  subtopics names each of them (FR-045). The theory sheet quotes the
  announcement in its language with its date, its sections are the announcement's points in the
  announcement's order, and it says what of the topic the announcement leaves out. When the exam has
  no captured announcement, including an exam spec 001 detected in a material or an assignment, the
  command MUST refuse and ask the notebook for nothing, unless the family names the topics: then both
  sheets cover the whole of them and say no announcement backs them (spec 007 FR-025 to FR-029).
- **FR-031**: The theory-sheet prompt MUST ask the notebook to follow the class notes, completed by
  Classroom and then the textbook (FR-002), and to fit the study slot (measured 2026-10-28: four
  A4 pages for 90 minutes). The sheet opens with a plan that divides the slot by section, with
  clock times and a short break, and whose last step is a blank-page recall: write from memory, in
  the subject's language, what the sheet holds that the exam asks to reproduce, then correct it
  against the sheet. Each section carries a way to test it without looking, with its answers. The
  command reports the printed page count against the slot; a longer sheet is printed and
  reported, not regenerated.
- **FR-032**: On both sheets every term MUST appear first in the subject's language, as the class
  material writes it, and then in Spanish; for a subject taught in Spanish, once, as the class
  material writes it, since the pair would be the same word twice (#224). Where the notes, the teacher's sheets and the textbook
  use different words for one thing, or one word for two things, the theory sheet shows each and
  how to tell them apart.
- **FR-033**: The command MUST first bring the notebook's class-notes source up to date, as spec
  005's refresh does. When the topic's living notes file was last revised after the topic's study
  guide was made, the command MUST regenerate the guide (FR-004), even though the pack record
  (FR-024) holds it, before anything is printed. A guide made before the notes is never handed out
  for an exam. That guide is the FR-004 theory guide, never the plan «0 · Guía de estudio» of
  FR-015: the command MUST NOT regenerate, retitle or delete the plan, nor take its creation time for
  the guide's; a report whose title starts with `0 ·` is never a guide (#141).
- **FR-034**: The problems-sheet prompt MUST ask the notebook to put every exercise of the
  teacher's Classroom photocopies, worked examples included, into a pattern, using as few patterns
  as possible, the default a subject's standing rule may change (spec 009 FR-006): one formula is about one pattern, and solving the same formula for another unknown
  (direct or inverse) is the same pattern; a chain of formulas, or a classification with none, can
  also be one. The sheet names the photocopies with their dates, maps each pattern to its
  exercises, names the exercises printed on two photocopies and marks those the teacher assigned.
  It MUST also ask for the problems solved in the student's notes, with their statement when the
  sources hold it (spec 005 FR-016d); one with none says «Enunciado no disponible» and gives only the
  notes' data, with no statement written for it.
- **FR-035**: For each pattern the problems sheet MUST work one problem, the hardest, preferring one
  the teacher assigned, and say why it is the hardest; it may name a second one of the same pattern
  for spare time, asked for as «another of the same pattern» and never labelled optional (SC-009;
  «para si sobra tiempo» came back as «Problema Opcional para Tiempo Extra», #224). Each worked
  problem gives its statement in its original language followed by a Spanish translation, unless no
  source holds it (FR-034) or the subject is taught in Spanish, where it has no translation. The sheet gives the order and about how long each pattern takes, and every
  solution comes after a page break, at the end.
- **FR-036**: The notebook computes every number of both sheets. This is an accepted risk
  (see Clarifications) and the one exception to FR-009 and SC-001. The
  problems-sheet prompt MUST NOT ask the notebook to compare its results with the answers the
  photocopies print, and MUST tell it not to say that a printed answer is wrong. A statement missing
  a datum is noted beside its solution, with the result under each reading. A wrong printed value
  reaches the sheet only through a standing rule of the family (spec 009).
  A check of the sheets' numbers by a model that executes code MAY later be inserted between
  generation and printing, for that step alone.
- **FR-037**: Before it asks the notebook for anything, the command MUST refuse, with a message
  that names the cause and its exit code, and print nothing, when notebooks are switched off in the
  configuration, when `nlm` is signed out or failing, and when the exam, its announcement or the
  topic's notebook is not found (constitution VII). A report that fails later is reported, and the
  other one is still printed.

- **FR-039**: The study guide MUST link every video to its copy in the student's Drive (the topic's
  `notebook/` folder, step 9 of the skill), with a direct link to the file, and the folder itself
  once, whether or not the notebook shows the video to a viewer (measured 2026-10-29: the
  student's account saw every Studio piece except the three videos). The copy is made, and its link
  read, before the guide is generated.

- **FR-047**: A shared notebook MUST reach the student through its link, not through the share
  alone (measured 2026-10-31: not listed for a viewer until opened once by its link). The Science
  Bits skill's notebook step (spec 001 FR-011b), on every run that finds the notebook shared with
  an account of `notebook.share_with`, now or before, and since 2026-11-12 this skill's own share
  step and the sweep after a sync on the Mac for each topic it shared (spec 001 FR-011c), MUST
  leave in the topic's `notebook/` folder
  a one-page PDF, «Abrir el cuaderno.pdf», with the notebook's title and its link; and the printed topic MUST carry the same link under its title, on the first
  page (FR-017). The link is the one `nlm notebook get` returns; alfabeta never builds it. The
  file is written only when it is absent or does not carry that link; otherwise the folder receives no write (spec 001 FR-025). A PDF and not a shortcut file (`.url`, `.webloc`),
  since the student opens the folder in Drive, which shows a PDF; that Drive's viewer follows the
  link is not yet measured and the first topic it is written for checks it. A failed write does
  not undo the share: the summary says the notebook's link was not left in the folder, and the
  share is not done for the student until a later run leaves it.

- **FR-040**: A piece whose text alfabeta writes (the study guide's plan) MUST be checked line by
  line against that text after it is downloaded, links included, and generated again until it
  matches, at most three times; if it still does not match, the run says so and the family is
  told, rather than leaving a rewritten guide in the notebook. Measured 2026-10-29: two of five
  verbatim requests came back verbatim.
- **FR-041**: Every term in the subject's language that a piece gives the student MUST come from the
  textbook in that language or from the teacher's material; a word from the notes is used as such
  a term only when one of those confirms it. So the textbook in the subject's language MUST be a
  source of the notebook before the summary, the quiz, the flashcards, the glossary or the parent
  guide are generated, and each is checked for words in another language given as the subject's.
  When that textbook lacks lessons the topic covers, they MUST be captured first; only if the
  capture fails is a term taken from an external reference, named in the transcription and in
  `bloques.md`, and every prompt then lists the terms to use (measured 2026-10-30: capture had
  stopped at lesson 5 of 9). A term list given to a prompt MUST be taken by search from the
  textbook's text (or, for lessons it lacks, from the external reference named above), never
  written from memory, and every piece is checked against it after download:
  on 2026-10-30 a list written by hand carried «heste mehea» where the textbook says «heste
  meharra», the quiz and the flashcards that received it used it, and the summary and the practice
  sheet, given no list for those blocks, wrote «azido grasoak», «higadoa» and «peristalpikoak»; all
  four were made again with the list taken from the textbook.
- **FR-042**: The guide's plan MUST be built from study blocks of 45 minutes at most, two a day at
  most, with a 15-minute break away from screens between them; a videos block holds at most three
  videos (about 15 minutes each: watch, draw his own scheme, compare it with the mind map and the
  summary), and the checking block (practice, quiz, flashcards, marking what he got wrong) comes
  after the last videos block. A topic of up to three videos fits in one day; a larger one takes
  as many days as its blocks need, and the guide says which day each block belongs to. Nothing is
  marked optional to make it fit. (The operator capped the topic at two hours on 2026-10-29; on
  2026-10-30 the topic grew to five videos and the cap became per block.)

**Subtopics of a textbook topic**

- **FR-043**: In a subject with a textbook, alfabeta MUST propose splitting a textbook topic along
  its lessons into subtopics, and each confirmed subtopic MUST be handled as a topic of its own
  (constitution 2.4.0): its folder `<YYYYMMDD> - Tema NNX - <title>`, its notebook, its
  `bloques.md` and its pack, made with every rule of this spec as for any topic.
  - **What a subtopic holds**, read from the textbook alone: one lesson; a lesson with no content
    of its own (an introduction, an experiment, a recap) joins the lesson after it. Consecutive
    lessons are one subtopic when the family says so, or when one scheme of the notes spans them
    and cannot be cut by branch (constitution X: the textbook is hung from the scheme, never the
    reverse). Its title is its lesson's, or one naming the lessons it groups; its letter follows the
    lessons' order and never changes once given.
  - **When**: a topic with no pack yet holds all its lessons and is never split while it has none.
    The split is proposed, as a decision the family confirms or rejects (`alfabeta decision`), in
    two moments only: when the topic's first pack is about to be made and the lessons its material
    covers would not fit one study day (more than three videos, FR-042) — subtopics are then
    proposed instead of one pack; and when the topic already has a pack and material arrives for a
    lesson its blocks do not cover (FR-044). A rejected split leaves the topic whole, and is
    proposed again only at the next of those moments. A confirmed subtopic is never split again.
  - **The first split of an existing topic** turns the `Tema NN` folder into subtopic `A`, which
    holds the lessons the confirmed split decision gives it: those its pack's blocks already cover
    (`bloques.md`) when the topic has a pack, or the first lessons in order when the split is made
    at its first pack. If it is made at its first pack, A has nothing to keep: before any piece is
    made, its notebook's whole-topic textbook is replaced by A's own lessons, as for a new subtopic. The folder is renamed `Tema NNA - <title>`, keeping its date, its contents
    and its Drive id, so its living files and their notebook sources stay where they are (spec 005
    FR-011 forbids moving them; a rename of their parent moves nothing); its notebook is renamed the
    same way (`nlm notebook rename`) and keeps its pack, which is subtopic A's; alfabeta's records
    follow the rename in the same step. Only lessons outside subtopic A get new folders. The other accounts
    see the rename at once in the shared school-year folder (spec 001 FR-011a); the family is told. A topic never split keeps its `Tema NN` name, and counts as holding the
    lessons its pack's blocks cover.
  - **Its sources**: a new subtopic's notebook takes the textbook of its own lessons only — each
    language's textbook Markdown cut at that file's own lesson headings (`## Lección N:`,
    `## Ikasgaia N:`, `## Lesson N:`) — so no piece of it, the mind map included, reads another
    subtopic's lessons; its `sciencebits/` folder holds the whole topic's files (spec 001 FR-013).
    Subtopic A of a split made after its pack is the one exception: its notebook already holds the whole topic's
    textbook, and its kept pack was made over its own blocks. A piece made for A later is asked
    with its blocks as focus (measured 2026-10-30: a quiz focused on one block of a five-block
    notebook came back 10 of 10 on that block); remaking A's mind map, which takes no focus, first
    replaces the whole-topic textbook source with A's own lessons, on the family's word (spec 005
    FR-011). Until then A's kept pieces, its mind map included, are A's, not a piece across
    subtopics.
  - **Its date**: the posting date of its first Classroom material, or the day it is created when
    notes or the split create it (spec 001 FR-012).
  - Inside a subtopic the blocks are its scheme's branches (FR-038). Subjects without a textbook
    are not split by this requirement; how they are is decided when the family first prepares one
    (2026-10-30).
- **FR-044**: When new material reaches a textbook topic, each page or item MUST be matched to the
  lesson whose heading covers it, and the run reports it (spec 005 FR-020); alfabeta moves nothing
  on its own. Then:
  - in the folder of the subtopic that holds its lesson, it produces the "what it adds" report
    only (spec 005 FR-012);
  - for a lesson that no confirmed subtopic holds, in a topic that already has a pack (an unsplit
    topic with a pack holds the lessons its blocks cover; one without a pack holds every lesson and
    proposes nothing here, FR-043), it proposes a subtopic; confirming it
    creates its folder, its notebook and its pack, the family or the agent at its word moves the
    pages there, and nothing of the other subtopics is made again;
  - material that redoes a subtopic's scheme makes that subtopic's pack again, only on the family's
    word, and only that subtopic's.

  No piece covers more than one subtopic, an exam's included (FR-045).
- **FR-045** (spec 007: with no announcement, `--topic` may name several topics of any kind): Preparing an exam that covers several subtopics MUST mean preparing each of their
  notebooks (the operator, 2026-10-30: «que preparar un examen sea preparar todos los cuadernos»):
  `exam build` takes one `--topic` per subtopic the exam covers and, for each, asks that subtopic's
  own notebook for its two sheets, from its own sources, as FR-029 to FR-037 describe for a topic.
  The study slot is shared in equal parts among them, in the subtopics' order, and each theory
  sheet's plan covers its part only. A sheet's sections are the announcement's points its
  subtopic's blocks cover (FR-030); a point no subtopic covers is listed on every sheet as not
  covered. No notebook spans subtopics and no piece mixes them. What this gives up is mixed
  practice across subtopics and questions that join them (the blood carrying oxygen from the lungs
  and nutrients from the intestine crosses three Bio subtopics); a mixed piece is added only if a
  real exam shows such questions, measured against that exam.

**Structure from the student's schemes**

- **FR-038**: When the topic's class notes hold a scheme (a tree, a concept map, a chain of arrows,
  a labelled drawing), the proposed blocks MUST be its branches, in its order and with the
  student's names for them, and `bloques.md` MUST name, for each block, the scheme and branch it
  comes from. What the textbook or Classroom teaches and no branch holds MUST be hung from the
  nearest branch or listed apart, never used to reorder the blocks; a branch no source explains is
  a question for the family. Every piece's title or opening line, the study guide (and the exam's start note) and the printed
  index MUST name the branch each piece covers. Notes without a scheme leave FR-001 as it is
  (constitution X).
- **FR-046**: The notes lead the structure and the wording, not the facts. Before any piece is
  made, every fact a block's notes state MUST be checked against the topic's sources. In
  `bloques.md`, each one a source contradicts and the notes do not insist on goes under
  «Correcciones a los apuntes» (the notes page and line, quoted; the source, its lesson or article,
  quoted; what the material says); each one the notes insist on, each disagreement between sources
  and each doubt no source settles goes under «Preguntas sobre los apuntes», with the same quotes;
  a doubted fact an external reference confirms is noted after both, as checked and left as it
  is, and asks the family nothing. Only the first section changes any piece.
  - **Which source**: the textbook (in either language) and the teacher's material; if those two
    disagree with each other on the point, it is a question for the family, not a correction.
    Where both are silent, the fact stays as the notes have it, unless the run doubts it: then it
    consults an external reference, named in `bloques.md` with the quote, and lists the fact either
    as a correction (the reference contradicts it) or as left as it is. A doubt no source settles is
    a question for the family. Silence alone never makes a correction.
  - **The correction**: every piece teaches the source's fact, on the notes' branch and with the
    rest of their wording; no piece teaches the notes' version as true. The summary's part for that
    branch adds one line, «Corrige en tus apuntes: <the source's fact>.», so the student corrects
    his page. Every prompt of that block receives the source's fact and «No digas que <the notes'
    version>.» (`{notes_corrections}`, study-pack prompts), and the notebook's chat instructions
    (FR-016) list the corrections, so the chat does not give back what the pieces corrected. After
    download, each piece is searched for the notes' version stated as true; the «Corrige en tus
    apuntes» line is not a hit.
  - **Unless the notes insist**: the claim repeated on another page, boxed or underlined, marked as important («ojo», «importante»), or written as the teacher's own words. Then it may be what the
    teacher asks for in the exam: the pieces keep the notes' version and say nothing against it,
    `bloques.md` lists it as a question, and the family is asked; their answer, recorded there,
    decides, and the pieces it touches are made again. An answer that decides against the notes moves the
    line to «Correcciones a los apuntes», with the answer, so what reads that section alone (`exam build`
    with no announcement, spec 007) has it.
  - New pages that reach a topic later are checked the same way, and the report names each
    correction and each question (spec 005 FR-020).

- **FR-048**: A book read for a subject MUST get its own folder, `<YYYYMMDD> - Irakurketa -
  <title>`, once the family confirms it, dated the day it is made when Classroom posted nothing, and
  the run MUST ask whether its exam is the subject's or one of its own. Its sources are the
  publisher's guide and the family's photos of the book, which rank as the book and not as class
  notes; a copy from a download site is never one. Until the photos arrive, the run MUST say that the
  notebook cannot summarise the book and MUST make no piece that depends on its text. A question of
  the guide is answered only when the transcribed book says it, the guide quotes the sentence that
  settles it, or it is an unequivocal general fact the book does not contradict; any other reads
  «Pendiente — no se puede confirmar sin el libro», with the pages missing. An answer key that must
  reach a piece word for word MUST be checked row by row against the key before printing; a key
  Studio did not copy faithfully (measured 2026-11-07) is written by the run from the key, and the
  report says so. A key written by the run MUST be compared with the answers of an agent that has not
  seen it, each difference settled or marked doubtful. On the family's word, when questions on the book
  are due within the days the family names and the book is not there, a study document MAY answer what
  this rule leaves pending; it is no piece that depends on the book's text. Every answer MUST then say
  whether it is sure, probable or a guess, an agent that has not seen them MUST solve the same
  questions, the lower of the two grades stands, the document MUST say it was made without the book,
  and the run MUST remove it from the notebook's sources when the photos arrive. This folder MUST NOT
  count as the subject's most recent topic (FR-023, FR-030): only `--topic` reaches it.
- **FR-049**: A problem to solve that comes from no class source (Classroom, the textbook, the
  student's notes, a statement of the teacher's the family supplied), whoever wrote it, MUST say that
  it is not the teacher's, in the language of the sheet, beside its statement and beside its solution.
  It is numbered apart from the class's problems, stays out of the FR-034 table, and its numbers are
  recomputed before it reaches the student: FR-036's exception does not cover it. A piece made only of
  such problems says it instead at its head and at the head of its solutions, as the practice sheet
  does; a quiz, «HOY» and «REPASO SEMANA» included, has no head of its own and says it in its title.
  The mark says nothing about what the teacher would ask. Questions on the theory or the vocabulary
  are no problems to solve and are outside this requirement: the flashcards, the tests of FR-031, the
  parent guide's questions for home, a video's questions. Nothing catches a problem the notebook
  invents in an exam sheet against its prompt, since nothing reads those sheets before they print
  (FR-036).
- **FR-050**: A document the family or the student reads MUST hold one language in its running text;
  a piece wanted in Spanish and in the subject's language MUST be two documents, never one mixed.
  Outside this requirement are the terms in the subject's language that a text gives beside their
  Spanish (FR-005, FR-032), a problem statement followed by its translation (FR-035), a glossary, whose
  job is the pair of words, and an exercise's solution in the subject's language, which stays as it is
  with its meaning beside it; each of them laid out as FR-052 says: a term once per concept and in a
  fixed place, a translation as a block of its own.
- **FR-051**: When the topic's textbook offers its own exercises or tests for the topic (questions
  between its pages, an interactive version, a whole-topic test), the study guide MUST schedule them,
  with their minutes, inside its blocks (FR-042): each part's tests in the learning block, beside
  the part they test, and a whole-topic test in the checking block, before the practice sheet or
  quiz, done without looking at anything. The student does them in the version the teacher asked
  for, the one that records his results when there are two. The tool MUST NOT answer them on the
  student's account, and no piece may give their answers before he has done them. A test the
  teacher has not opened is a step that says to go on to the next, not an optional piece (FR-015).
  What he failed in them joins what he reviews before the exam.
- **FR-052**: Every piece the student or the family reads, whoever writes it (a notebook prompt,
  `exam build` or the agent by hand), MUST be laid out to be scanned (constitution XI): a heading per
  section, one idea per line in indented lists or tables, short sentences, no long paragraph and no
  line stringing several ideas with `·`, commas or full stops, bold only for what is to be learnt.
  Each sentence is whole in one language; a term in the subject's language appears once per concept,
  in the same place on its line throughout the document or in a column of its own, never translated
  word by word inside a sentence. The subject's language leads and castellano is a help under it, in
  italics, the only use of italics, with the same words in bold: a short text (question, option,
  term, single sentence) has its translation on the next line, a long one has the whole castellano
  block right under it; the printed sheet shows castellano smaller and grey, so the two read apart in
  greyscale. The words live once, in the section «Reading format — added to a prompt» of the skill's
  `prompts.md`: `exam build` adds it to both sheets after the filled prompt and before any standing
  rules, and refuses (`invalid_prompt`) when the section is missing; the skill adds it to the
  summary, the practice sheet, the parent guide, the glossary and the tutor chat, and follows it in
  what it writes itself. For a subject taught in Spanish its sentences on a second language are
  dropped (#224). The video (spoken), the quiz and flashcards (laid out by the notebook), guide 0
  (copied word for word, so its `{plan}` follows it) and the start notes do not take it. Spec 009's
  SC-001 reads «as it was» as the filled prompt and this text.

### Key Entities

- **Topic**: a school year, subject and topic folder, with its notebook and the subject's language.
- **Block**: an idea the exam can ask; title, the files it comes from, confirmed or not.
- **Piece**: something in the notebook: kind (video, report, quiz, flashcards, mind map, note),
  number, title, language, audience (student or parent), verification result.
- **Correction**: an exercise of a teacher's sheet whose recomputed result differs from the sheet,
  or whose statement lacks a datum.
- **Pack record**: per topic, the blocks, the pieces with their moment, the materials each «HOY»
  piece covers, and the corrections, with dates (FR-024).
- **Exam sheet**: one of the two reports `exam build` asks the notebook for, theory or problems: a
  piece of the moment «EXAMEN», also printed as its own A4 PDF in the topic's `exam/` folder
  (FR-029).
- **Pattern**: one way of solving that a group of the photocopies' exercises shares: a formula
  used directly or inversely, a chain of them, or a classification; its exercises, the ones the
  teacher assigned, and its hardest (FR-034, FR-035).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: No numeric answer the student sees differs from its recomputation, across every
  piece of every pack, the exam sheets aside (FR-036).
- **SC-002**: Every text piece intended for the subject's language contains no paragraph in another
  language, and every Spanish text piece gives each key term in the subject's language. (A video's
  audio cannot be checked by the run; its on-screen text is.)
- **SC-003**: When a run ends, the notebook account's output language is what it was before the
  run, in every run, including failed ones.
- **SC-004**: When a run ends, the note is first, the piece it names is second, and no piece of
  the parent's material is listed.
- **SC-005**: The printed PDF lists every non-video piece of the notebook, in the same order, each
  starting on a new page.
- **SC-006**: An exam pack fits in one 5-hour usage window of the notebook account (measured
  2026-10-26: about 80 % for three videos and three reports).
- **SC-007**: From an exam being known to its pack being ready, the family intervenes at most
  twice: to confirm the blocks and, if a checked transcription of the
  class notes is missing, to check it. Every other step runs without them.
- **SC-008**: Every sync that brings new material ends with a «HOY» piece for it in its notebook,
  and every weekly review day ends with its «REPASO SEMANA»; no «HOY» piece is made twice for the
  same material.
- **SC-009**: No title and no note in any notebook says «opcional», «extra» or «si quieres».
- **SC-010**: In every problems sheet, every exercise of every photocopy of the topic and every
  problem solved in its notes appears in exactly one pattern, and every pattern with a problem has
  exactly one worked problem.
- **SC-011**: On a test topic with no standing rule about its printed answers, no problems sheet
  has a table of printed answers or says that one is wrong; and no exam sheet is printed when notebooks are switched off
  or `nlm` is not usable when the command starts.
- **SC-012**: A theory sheet fits the pages of its slot (measured once, 2026-10-28: four A4 pages
  for a 90-minute slot), and its sections follow the announcement's points one to one.
- **SC-013**: Each problem from outside the class sources added to a sheet says so beside its
  statement and its solution, every practice sheet says so at its head and over its solutions, and
  every quiz says so in its title.
- **SC-014**: In a piece made after FR-052, no paragraph runs over four printed lines, no line holds
  more than one idea strung with `·`, and no sentence mixes the two languages beyond one term in its
  fixed place; checked by reading the first pieces of a topic taught in another language. Not
  measured yet.

## Assumptions

- The topic folder exists with its sources, filled by the textbook capture and by `classroom-sync`.
- The notebook is owned by a parent's personal Google account on a paid plan and shared with the
  student's accounts as editor (spec 001 FR-011b and FR-011c, Session 2026-11-12 there; as viewer
  before). What this spec measured about what the student sees was measured as a viewer and is
  dated; none of it was measured again as an editor. An editor can change the notebook, and what
  repairs a piece or a source the student deletes is settled only for the two living files:
  `notebook prepare` adds a deleted living-file source again and `notebook refresh` tells the
  family it is gone (spec 005 FR-009a and FR-018a, julioarguello/alfabeta#235). For the textbook's
  sources, this spec's own sources and a Studio piece, nothing is decided or measured.
- The notebook platform has no public API; the tool that reaches it may break, in which case the
  run stops and says so.
- The study guide, mind map and quiz are generated from the whole notebook; the platform does not
  let a mind map be steered, so it may leave a block out.
- How many pieces the student can face is a hypothesis: the design page proposes few, citing
  choice-overload research, and the first topic ended with six to work through and two to consult.
  The family decides whether to trim.
- While a run lasts, a piece not yet verified, or the parent's material, may be visible to a viewer
  for some minutes: the platform shows a viewer every piece as soon as it exists. FR-009, FR-010
  and FR-013 hold at the end of the run, not during it.
- What a viewer sees was checked from the student's accounts twice: no video of the notebook
  (FR-039, 2026-10-29) and no shared notebook in the list until it is opened once by its link
  (FR-047, 2026-10-31). Every other Studio piece showed as it does to the owner; the rest of the
  requirements on what the student sees assume it stays so.
- «HOY» needs the daily Classroom sync of spec 001; until it runs unattended, a «HOY» piece exists
  only on the days someone runs the sync.
- The quota cost of «HOY» pieces and weekly reviews across several subjects has not been measured;
  quiz and flashcards cost less than videos, which is why «HOY» makes no video.
- The weekly review day defaults to Friday.
- The study slot of an exam sheet is given on the command line each time: the configuration has no
  key for it (`[schedule]` holds the sync's times). Four pages for 90 minutes was measured once.
- When the exam sheets are made, relative to the exam, is the family's call: the one run,
  observed 2026-10-28, made them on the morning of the day before, for that afternoon's slot.
- Whether the notebook follows the current prompts closely enough to print its sheets unread has not
  been measured. Real runs of `exam build` on 2026-11-06 did not (see that session).
- The teacher's photocopies are sources of the topic's notebook (spec 005's Classroom living file,
  or added as sources); a photocopy that is not cannot be mapped.
- An exam announced only in class, or detected in a material or an assignment, has no announcement
  text, so the command refuses it unless the family names its topics (spec 007).
- The quota cost of `exam build` (two reports, three when the guide is regenerated) has not been
  measured; SC-006 measured a whole pack.

## Dependencies

- Spec 001 (`classroom-sync`): the topic folders, and the agenda that carries new topics and
  announced exams (FR-020, FR-022), including an exam announced only on the stream, with a link to
  the announcement (its User Story 2); and the stream's announcements saved with their text and
  creation date (its User Story 6), from which the exam sheets take their scope (FR-030).
- `nlm` (`notebooklm-mcp-cli`), `pandoc`, Graphviz and Google Chrome on the machine that runs it.
- A browser session of the notebook's owner for the one setting `nlm` cannot change: the output
  language of quiz and flashcards is account-wide (FR-007). The run drives that session itself.
