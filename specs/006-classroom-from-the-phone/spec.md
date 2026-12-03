# Feature Specification: Classroom read on the Mac with no app open, signed in from the phone

**Feature Branch**: `ccr-d87a94c2-915xmy` (spec dir `006-classroom-from-the-phone`)

**Created**: 2026-11-02

**Status**: Draft

**Amended**: 2026-11-17 — the read signs in by itself: a deterministic script types the school
account's password, stored in the Mac's keychain, inside a container on the Mac, and the read uses
alfabeta's own extractor there (FR-027 to FR-032, constitution 2.11.0). When the script stops, the
read stops and tells the family why, and that day's read is the family's usual sync with Claude
(FR-032). The hand sign-in window, the remote view, the email notices and the read by calls
(User Story 2, FR-003, FR-004, FR-010 to FR-013) stay specified for a read on the Mac's own Chrome,
which the amendment does not build: a session signed in by hand in the Mac's Chrome cannot be read
by the container (inferred, not measured: macOS encrypts that profile's cookies with a key in its
keychain, R2). *(2026-11-23: the read by calls sends FR-033's email wherever it runs, the container
included, so it is built with the `family` account's link.)* Where an
older sentence of this spec conflicts with FR-027 to FR-032, those win. Measured first: spike S14
in research.md.

**Amended**: 2026-12-03 — once FR-037's measurements pass, the whole scheduled read runs in the
container: the sign-in, the capture and every phase after them, up to Drive, the calendar and the
backup. The Mac's launchd
agent only checks what the host alone can see, hands the container its secrets through an
in-memory folder, starts it and waits (FR-034, FR-035). A stopped read is told on the student's
calendar instead of a macOS notification, which stays only for what nothing inside the container
can report (FR-036). What must be measured first is FR-037. Constitution 2.15.0; tracked in
julioarguello/alfabeta#316. Where an older sentence of this spec conflicts with FR-034 to FR-037,
those win.

**Input**: Operator's request (translated from Spanish): "Why the Mac? I would like it to be a web
page or an app I could launch from the Mac or the phone" («me gustaría que fuera una web o app que
pudiera lanzar desde el mac o el movil»); "Copy classroom-advisor: after all they went through the
same, and everything we have measured leads in that same direction" («copia a classroom-advisor...
al fin y al cabo han pasado por lo mismo»); and "I would like a notice to pop up with a link; I click
it and it sets everything off" («me gustaría que saltara un aviso con un enlace. clico en él y
dispara todo»). Tracked in julioarguello/alfabeta#166.

## Context and scope

Today a Classroom read (spec 001) runs inside the Claude desktop app: the `classroom-sync` skill
drives the operator's Chrome through the Claude extension, and a scheduled run is a scheduled task of
the app that, finding the school session expired, shows a macOS notification and waits for someone
to sign in at the Mac (FR-021a, #163). A read therefore needs three things: the Claude app open, a
Chrome window on the Mac's screen, and a person at the Mac to sign in.

The measurements of 2026-10-31 and 2026-11-01 leave one of those three standing. Every read needs a
human sign-in shortly before it, and nothing alfabeta may build removes that. This spec removes the
other two, and the need to be at the Mac for the third. *(Amendment of 2026-11-17: the third goes
too — the read signs in by script with the stored password, FR-027; a person is needed only when
the script stops, FR-032.)*

### What was measured before writing this

| Fact | Observed with | Date |
|---|---|---|
| The Classroom API refuses the student's school account, also from Google's own reference «Try it» («una organización … tiene este servicio desactivado») | the operator, spec 001 research R20 | 2026-11-01 |
| Neither client spike S4 tried, the Classroom Android app and Play services, drew a read-only Classroom token for the student's account, so the token route is not built | spike S4, spec 001 research R15 | 2026-10-31 |
| The school session signed in at 20:12 was alive at 20:42 and gone at 21:12, although a page was loaded at each. Whether the limit counts from the sign-in or from the last activity is not settled: both gaps were 30 minutes | a probe on the operator's Mac, spec 001 research R20 | 2026-11-01 |
| The session's life varies: others of this account died within about 1 h 20 min or lasted at least 2 h 47 min; none has been seen to last from one day's read to the next | spec 001 research R1, R16 | 2026-10-25 to 2026-10-28 |
| The family's hand sign-in was accepted in a visible browser window the probe itself had started, and the probe then loaded the Classroom home page from that profile with no window on screen. Only the home page was loaded; no class was read that way | the same probe, R20 | 2026-11-01 |
| The school domain refuses adding an external forwarding address, so Classroom's per-event notification emails cannot leave the school account; they sit behind the same session | the operator, R20 | 2026-11-01 |
| With the current extractor, the pages it loads hardly progress while the Classroom tab is hidden behind another window | spec 001 research, Observed facts | 2026-10-28 |
| Classroom's web app gets its data through named read calls, which a peer project calls directly from one loaded page behind an allowlist of call names, headless included, with no challenge seen. External, not measured on this account | lifecoderua/classroom-advisor, its `docs/CLASSROOM-INTERNALS.md`, read | 2026-11-01 |
| Google's web session length is set by each domain's administrator and does not apply to native mobile apps or OAuth apps | Google Workspace admin help, «Set session length for Google services», read | 2026-11-01 |

### Not measured, so asked of the plan's spikes

- Reading every class through Classroom's read calls from a profile with no window on screen: the
  probe loaded only the home page.
- Which read calls this account's Classroom makes for every page the read needs (courses,
  classwork, stream, item details, materials, the student's submissions), and whether reads and
  writes can be told apart by call name. Spec 001's spike S6 records only a to-do read and a detail
  read, for User Story 7; this spec needs it widened (FR-004).
- Signing in, and unlocking the Mac, from the phone through a remote view of the Mac's screen
  (FR-012).
- How long the notice email takes to reach the phone, and whether Gmail notifies the phone at all for
  an email the account sent to itself (FR-013).
- One link that, opened on the Mac, brings the sign-in window to the front and, opened on the phone,
  opens the remote view of the Mac (FR-013).
- Whether the session's limit counts from the sign-in or from the last activity (a probe loading
  every 5 minutes), and so how soon after the sign-in the read must start (FR-010).

### In this spec

- **A read with no app open.** alfabeta's own command reads Classroom on the Mac from a browser
  profile kept for the student, with no window on screen, behind the browser guard spec 001
  research R18 designed — since the amendment of 2026-11-17 with alfabeta's own extractor in a
  container (FR-028, FR-030); the read by Classroom's own calls (FR-003, FR-004) stays planned. It leaves the capture spec 001 already applies,
  so replicas, shares and the agenda do not change.
- **The scripted sign-in, in a container (amendment 2026-11-17).** The read signs in with the
  password the family stored in the keychain, inside a container on the Mac, and stops at any check
  (FR-027 to FR-032).
- **A notice with a link, and the sign-in from the phone** — for the read on the Mac's own Chrome,
  not built by the amendment of 2026-11-17. When a read needs a sign-in, the family
  gets an email with one link. On the Mac the link brings the sign-in window to the front; on the
  phone it opens a remote view of the Mac's screen with that window. The family signs in; alfabeta
  closes the window and the read goes on alone.
- **Launching when the family wants**, from the Mac or, through the remote view (read on the Mac's
  own Chrome), from the phone.
- **Commands that do not assume the Mac.** `classroom sign-in`, `capture`, `refresh` and `status`,
  and since 2026-11-17 `classroom password set|delete`;
  what differs between machines sits behind five named seams, and each credential arrives by its
  own command (FR-021 to FR-026).

### Out of this spec

- **Reading from the cloud** (spec 001 User Story 7, #2). The session cannot be kept alive (R15,
  R20), and on 2026-11-17 the scripted sign-in from a Cloud Run job met Google's image captcha right
  after the account, where the same script from the home address got straight in (research S14).
  User Story 7's web route is measured closed; its token route was closed by S4.
  *(Until 2026-11-17 this item was «Reading with nobody signing in»: the amendment of that date
  brings it in, on the Mac, with a scripted sign-in — FR-027.)*
- **Running the read on the phone, or on a machine other than the Mac.** The session lives in the
  browser where the family signs in, and the read and Drive are on the Mac; the phone
  is a remote view, not where the read runs. A dedicated always-on machine at home, as the peer
  project uses, is left to a later spec, with constitution IX amended first.
- **A third-party messaging channel** such as Telegram, which the peer project uses: constitution
  III lets data go only to services the family uses and configures.
- **Judgement.** Linking a new class to a subject, matching a new topic and detecting an exam
  (spec 001 R7) stay with Claude in the family's next session; this read leaves them pending
  (FR-007).
- **The notebook refresh** (spec 005) and the study pack (spec 002).

### What alfabeta takes from the peer project

lifecoderua/classroom-advisor is MIT, like alfabeta. This spec takes its pattern: a browser profile
kept for the read on the machine that runs it, a sign-in by hand in that profile, the data read from
Classroom's own read calls behind an allowlist of call names, and the parent signing in again from
the phone. The plan credits it, and any code ported from it keeps its copyright notice. Its call
names and response shapes are a starting point, not a measurement of this account (FR-004).

### Changes elsewhere

- **Constitution, Technical constraints** (2.5.0 → 2.6.0, MINOR): the environment allows this
  read's per-student browser profile, signed in by hand in a window alfabeta does not drive, and its
  start from the launchd agent with no app open.
- **Spec 001 FR-006 and FR-021a**: for a student with this read switched on, the scheduled read is
  this one, started by `[schedule]`; the full sync launched with a request to Claude keeps the
  extension; this switch and the unattended runner cannot both be on.
- **Spec 004 FR-004, FR-005, Key Entities and data model**: a family account may be linked, role
  `family`, with Gmail send only, for this spec's notices. This answers spec 001 research R17, which
  rejected an email notice because no spec granted that scope; R17 now points here.
- **Spec 001 research R20**: the probe's details, and corrections of #165: only the probe's time of
  death was measured, it does not tell an absolute limit from an idle one, and the session's life
  varies (R1, R16).
- **Amendment of 2026-11-02 (commands, portability, credentials)**: `tests/test_cli_naming.py` lists
  the four `classroom` commands as planned and adds the verbs `capture` and `sign-in`;
  `classroom refresh` uses the existing `refresh`, and `sync` keeps its one meaning.
- **Amendment of 2026-11-17 (scripted sign-in, container)**: constitution 2.10.0 → 2.11.0 (MINOR),
  Technical constraints: spec 006's read may sign in with alfabeta's deterministic script and the
  password the family stored in the keychain, inside a container on the Mac; the session and the
  password never leave the Mac. Spec 001 research R17 records the cloud web route measured closed.
  FR-026 gains the password's row; FR-027 to FR-032 are new; User Story 2, the read by calls and
  the hand sign-in stay for a read on the Mac's own Chrome, not built by the amendment.
- **Amendment of 2026-12-03 (the whole read in the container, #316)**: constitution 2.14.0 →
  2.15.0 (MINOR), Technical constraints: the scheduled read runs whole in the container, and the
  Google links reach it like the password, on its standard input into an in-memory secrets folder.
  Spec 003 FR-001 gains a second kind of event, the read's own stop notice (FR-036). FR-028's
  sentence keeping `classroom plan` and `classroom apply` on the Mac and FR-032's macOS
  notification are amended in place; FR-034 to FR-037 are new. The plan's run flow is redone in
  #316's plan before the build.
- **Plan of 2026-11-02**: FR-015 and FR-016 name `classroom agent install|uninstall`, which installs
  the launchd agent and the launcher; `tests/test_cli_naming.py` lists them as planned.

## Clarifications

### Session 2026-11-02

- Q: Why must it be the Mac? → A: Only the session has to live somewhere real. The school account
  needs a human sign-in before every read (R20), and Google is warier of a browser in a datacenter
  (spec 001 research R16, R17), so the browser that holds the session runs at home, on the Mac (IX).
  The family does not have to be in front of it. *(Since 2026-11-17 the sign-in is scripted: see
  Session 2026-11-17.)*
- Q: The operator: «Si lo hago desde el móvil pues se ejecutaría en el móvil, si lo hago desde el
  mac, pues desde el mac» — can the read run on whichever device the link is clicked? → A: The link
  works from both, but the read always runs on the Mac: the session lives in the browser where the
  family signs in, and Google ties it to that device, so a sign-in on the phone's own browser would
  leave the Mac without it; and the read and Drive are on the Mac. From the phone the
  link opens the remote view of the Mac's screen. For the family the steps are the same on both:
  click and sign in.
- Q: Notices to the phone, through what? → A: An email from a family account alfabeta links only
  for it (spec 004 as amended). A calendar reminder would ring for the student only (spec 003
  FR-002), and a messaging app is a third party (III).
- Q: Can Classroom's own notification emails start a read? → A: No. They sit in the school account,
  behind the same session (R20), so they cannot be read before the sign-in.
- Q: The operator: «¿Podríamos tener algo con interfaz de línea de comandos? Hoy se ejecuta en el
  Mac y mañana Dios dirá … ¿Cómo recibiría ese algo las credenciales necesarias? Todo alineado con
  el otro proyecto de GitHub» → A: Four commands (and, from the plan, the agent's install and uninstall), named by the CLI convention (`classroom sign-in`,
  `capture`, `refresh`, `status`; FR-021 to FR-024), as the peer project has `login`, `sync` and
  `doctor`. What differs between machines sits behind five named seams (FR-025), so another machine
  is an implementation, not a rewrite. Each credential arrives by its own command (FR-026): the
  school session by signing in by hand in the read profile, as the peer project does — it never
  moves between machines, so a new machine signs in again; the Google links by
  their spec 004 command, into the keychain. Unlike the peer project,
  whose README keeps its keys in a `.env` file (read 2026-11-01), alfabeta keeps none in a file the configuration sits beside
  (constitution II).
- Q: How does the read know the family has signed in, if alfabeta does not drive the sign-in
  window? → A: alfabeta watches only the address the window shows, never its content: when it
  reaches Classroom, the sign-in is done and alfabeta closes the window and reads. The family may
  also close it themselves. (First wording: only the family closing it, or the end of the wait,
  ended it; the independent review found the session could die while the read waited.)

### Session 2026-11-17

- Q: The operator (2026-11-16): «quiero que esto suceda en un browser que abras tú con playwright
  … de momento lees user / pass de un fichero o un secreto … todo funcione desatendido. No me importa
  compartir user / pass. Es la mejor forma» — then «podemos hacerlo de momento local, pero
  desatendido». → A: A scripted sign-in on the Mac, under constitution III's conditions: the
  password in the keychain (a vault, II), typed by alfabeta's deterministic script, never by Claude
  and never shown; no evasion; any check stops the read and tells the family (FR-032). The
  family accepts custody of a secret as sensitive as the account (III): «No me importa compartir
  user / pass».
- Q: Does the school account ask for a second factor? → A: The operator: «Solo contraseña». So
  the keychain holds the password alone; a second-factor page stops the script (FR-027).
- Q: Can it run in the cloud instead? → A: Measured no (spike S14, 2026-11-17): from Cloud Run in
  `europe-southwest1` Google showed an image captcha after the account, twice; from the home
  address the same script and browser signed in within seconds, also inside Docker. Getting past
  the captcha is evasion (IV), so the read stays at home.
- Q: The operator: «Vamos a generar un docker y se ejecuta donde se pueda. Por el momento en
  local». → A: The read runs in a container on the Mac (FR-028). The host's Chrome also signed in
  by script (S14), so the container is not needed to sign in; it is the operator's requirement of
  portability: the same image runs on any machine whose address Google accepts, today the Mac.
- Q: Does the family accept the risks constitution III names for a stored password — a lockout of
  the school account, and automating the sign-in against Google's terms? → A: The operator,
  2026-11-17: «Sí, los acepto». This is spec 001 research R15's documented fallback route, the
  scripted web sign-in, and now the only one: spike S4 closed the token route.
- Q: When the script stops, what does the read do? → A: The operator chose «Aviso y sincronizo
  yo»: the read stops, the family is told why, and that day's read is the family's usual sync with
  Claude in Chrome (spec 001). A hand sign-in in the Mac's Chrome cannot give the container a
  session (R2), and a window for the container's own browser would add a remote display (FR-032).

### Session 2026-11-19

- Q: Spike S8 found the teacher's attachment ids only behind `t51ITc`, a call whose answers carry no
  tag, so S8 failed by research R3's tag rule. Asked «¿Admitimos `t51ITc` y seguimos con la lectura
  por llamadas, o la paramos?», the operator chose the offered answer, 2026-11-19: «Admitirla,
  seguir». → A: R3
  admits `t51ITc` by name as its one exception (no other untagged name; a new one needs a recording
  and a decision of its own); the family reads FR-004 as met with that exception; before anything
  is built, S8's second half, the to-do pages, the session upkeep's exact host and path (R4) and the mapping of dates, statuses and grades, then S9. Constitution IV's text is unchanged: no write is sent to test it, and the
  guard still blocks every name outside the allowlist by construction.

### Session 2026-11-20

- Q: Spike S9 left five questions before the build of the read by calls (research «S9»). The
  operator answered them in the S9 session, 2026-11-20 (#283). → A:
  - **The student's number** `Zj93ge` needs: the read sends `UG41I` once, first, keeps the number
    in memory for that run only, and uses it; nothing else of `UG41I`'s answer is kept (R3).
    *(2026-11-23, S9's third measurement: `UG41I` answers with the number only when its request
    already carries it, so this cannot work as written; the number is taken from the page's own
    request instead, Session 2026-11-23, R3.)*
  - **Attachment names**: the name the call gives, as it comes; nothing added (R7).
  - **Paging**: every list call is paged until Classroom says there is no more — the worst case is
    assumed, not the 10 items S9 saw (R1). *(2026-11-23: the token works, R1; lists longer than 10
    hold items the extractor's capture lacks, and whether the student sees them is #288.)*
  - **The two stream-only item records**: measured and explained before the build (S9's second
    measurement, #283). *(2026-11-23: most likely items past a list's first 10, #288.)*
  - **The teacher's «missing» mark** (`missing_per_teacher`): the read detects it from the calls; it
    overrides the item's status, as in spec 001, and its appearance raises an event, once (R7); the
    channel is to be specified before the build; where it lives is S9's second measurement.
    *(Since 2026-11-23 the channel is an email to the family: see Session 2026-11-23, FR-033.)*
  - Also: classes are not read in parallel (constitution IV, «no bursts»); grouping calls as the
    page does is to be measured (R1), FR-003's «one call at a time» standing until then.
    *(2026-11-23: measured, R1; FR-003 amended to one request at a time with several calls in it,
    Session 2026-11-23.)*

### Session 2026-11-23

- Q: Through what does the family hear that a teacher marked an item as missing (Session
  2026-11-20 left the channel open)? → A: The operator, 2026-11-23 (#283): «el aviso, que llegue
  por correo a la familia». An email from the `family` account to itself, as FR-013 and FR-014's,
  sent once when the mark appears (FR-033).
- Q: S9's measurements (research «S9 · Second and third measurements») showed that `UG41I` answers
  with the student's number only when asked with it, and that the page sends several calls in one
  request. Two proposals: the read takes the number from the page's own request as the page loads,
  keeps it in memory for that run only and sends eight names; and FR-003's «one call at a time»
  reads «one request at a time», each with several of the allowlist's calls as the page sends them,
  pauses kept. → A: The operator, 2026-11-23 (#287): «Ok, adelante». The first is adopted (R3). The
  second rested on a premise a check the same day (`s9g`) disproved — the page sends one call per
  request — so it is set aside and FR-003 stands; the question is asked again below.
- Q: Asked again with the measured facts: the page sends one call per request (354 of 354). One
  call per request, as the page, about 12 minutes for a whole read; several calls per request, a
  shape the page never sends but answered with the same data, about 8 minutes. → A: The operator,
  2026-11-23 (#287): «Varias por petición». FR-003 amended: one request at a time with pauses, a
  request carrying several calls of the allowlist. Constitution IV's «no bursts» holds (fewer
  requests, the same pauses); a challenge or a refused request stops the read as before (FR-008).
  The operator added, the same day: «optimiza el rendimiento … lo importante es que sea rápido y
  que aseguréis la integridad … que no nos falte nada». So, for the read by calls: completeness
  first (every list paged, every item and attachment the student sees), then speed; the request
  shape is not to be traded against either.

### Session 2026-12-01

- Q: On 2026-11-30 the scheduled read was refused by macOS (#306) and nothing told the family: every
  notice needs `classroom refresh` to run. What tells them a scheduled read never started? → A: The
  operator, 2026-12-01 (#307): «arregla lo del aviso». FR-015b: a second launchd job per student,
  whose program is `/bin/sh` and not `uv`, checks after each time and its window that a read
  started, and tells the family with a Mac notification and a line at the top of `agenda.md`.
  Decided with the fix, not asked: a read the family starts by hand does not clear it, since the
  notice is about the scheduled job; the next scheduled read that starts does.

### Session 2026-12-03

- Q: #314 hung a scheduled read on a macOS prompt for the downloads folder, a host step of a read
  that runs in a container. Where should the read's phases run? → A: The operator: «lo quiero todo
  en el contenedor», «el contenedor tiene que funcionar de forma autónoma», «la idea es que el
  contenedor haga todo. La abstracción y luego todo lo demás. Otra cosa es que esté orquestado, que
  sean fases distintas, pero no quiero dividir responsabilidades entre diferentes runtimes».
  FR-034.
- Q: Is the container left running between reads, with its own clock? → A: No: «la tarea
  programada del Mac podría arrancar el contenedor si no está arrancado. O sea que no quiero tener
  el contenedor arrancado todo el rato». The launchd agent starts one container per read (FR-034).
- Q: The keychain cannot be read from inside a container. Where do the password and the Google
  links live? → A: On the Mac, handed to the container: «pueden seguir estando en el Mac, pero hay
  que pasárselos al contenedor … montar un directorio efímero de secretos». FR-035.
- Q: A container cannot show a macOS notification. How is the family told a read stopped? → A:
  «Los avisos a la familia, si hay que avisar, para eso tenemos el calendario». Asked next whether
  in a separate calendar that rings for the operator or in the student's, which rings for the
  student only (spec 003 FR-002), the operator chose «Calendario del alumno». FR-036.
- Notes, exams and printing stay as they are: «ya la miraremos en otro momento».

## User Scenarios & Testing *(mandatory)*

The actors are **the family** (the parent who configures alfabeta and signs the student's school
account in), **the student**, whose school account and material are read, and **the teachers**, who
post in Classroom and never interact with alfabeta.

### User Story 1 - Classroom is read on the Mac with no app open and no window on screen (Priority: P1)

Once the student's school account is signed in to the profile alfabeta keeps for it, a read runs on
the Mac from alfabeta's own command, without the Claude app and without any window on screen. It
reads every active class and leaves the capture spec 001's apply step uses, so the topic folders,
the shares and the agenda are updated exactly as today.

**Why this priority**: it removes the two needs that force the family to the Mac today, the open app
and the visible window, and the other stories stand on it.

*Amendment of 2026-11-17: the profile is signed in by the script of FR-027 inside the container, so
the Independent Test below signs in by script, not by hand, and compares with the extractor in
Chrome on the same day.*

**Independent Test**: with the Claude app closed, sign in to the read profile at the Mac and close
the sign-in window; lock the screen; run the read for one student. Compare its capture with a
capture of the same classes by the current extractor on the same day, and apply it twice.

**Acceptance Scenarios**:

1. **Given** a signed-in profile, the Claude app closed and the Mac's screen locked, **When** the
   read runs, **Then** it reads every active class, downloads the attachments it lists, and leaves
   a capture marked `complete` for each class it finished.
2. **Given** the same class read by the current extractor and by this read on the same day,
   **When** both captures are compared, **Then** they hold the same items with the same
   identifiers, statuses, modification marks, attachments, stream posts, and, where spec 001 User
   Story 6 is built, the same submissions and gradings.
3. **Given** a capture already applied, **When** the read runs again with nothing changed in
   Classroom, **Then** applying it writes nothing (constitution V).
4. **Given** a class whose data the read cannot interpret, **When** the read runs, **Then** that
   class stops with `unexpected_ui`, the other classes are read and applied, and nothing is
   withdrawn because it was not read.

---

### User Story 2 - A notice with a link, and the sign-in from the phone (Priority: P1)

*Since the amendment of 2026-11-17 this story belongs to the read on the Mac's own Chrome, which the
amendment does not build: a hand sign-in in the Mac's Chrome cannot give the container read a
session (R2). The container read's answer to a stopped script is FR-032.*

A read that finds the session expired opens the Google sign-in for the school account in a browser
window on the Mac and emails the family one link. The family clicks it on the phone, which opens a
remote view of the Mac's screen; they unlock the Mac if needed and sign in. alfabeta closes the
sign-in window. The read goes on by itself, and when it ends the family gets the result by email.

**Why this priority**: no session has been seen to last from one day's read to the next (R20), so
nearly every read needs this.
Without it the family still has to be at the Mac.

**Independent Test**: with nobody at the Mac and the Claude app closed, let a scheduled read start
with the session expired. On the phone, click the notice's link and sign in through the remote
view; when the read ends, the topic folders show the new material and the result email has
arrived.

**Acceptance Scenarios**:

1. **Given** an expired session at a scheduled time, **When** the read starts, **Then** within a
   minute it has sent the notice email, in Spanish, naming the student only by its id, saying until
   when the sign-in waits and carrying one link, and a browser window with the Google sign-in for
   the school account is open on the Mac.
2. **Given** that window, **When** the family signs in from the phone, **Then** alfabeta closes
   the window, the read reads in the background and, when it ends, sends one result email with counts only.
3. **Given** no sign-in before the wait ends, **When** it ends, **Then** the read closes the
   window, finds the session expired, stops with `session_expired`, writes nothing to the student's
   folder, and says so once.
4. **Given** the family signs in with an account other than the student's school account, **When**
   the read checks the session, **Then** it stops with `session_expired` before reading anything,
   and the result email says another account was signed in, without naming it.
5. **Given** Google answers the sign-in or the read with a check a human must clear beyond what the
   family typed, **When** it appears, **Then** the read stops with `challenge` and nothing is typed
   to get past it.

---

### User Story 3 - A read is launched when the family wants (Priority: P2)

*Amendment of 2026-11-17: in the container read the launcher and `classroom refresh` sign in by
script (FR-027); the remote view and the window of its Independent Test belong to the read on the
Mac's own Chrome.*

Besides the scheduled times, the family can start a read whenever they want: on the Mac with one
command or by opening a launcher, and from the phone by opening that launcher through the remote
view. The read asks for the sign-in only if the session is not alive.

**Why this priority**: the schedule covers the usual day; this covers the day a teacher posts
something urgent or a scheduled read was missed.

**Independent Test**: with the Claude app closed, open the launcher from the phone through the
remote view; sign in when the window appears; the read runs and the result email
arrives.

**Acceptance Scenarios**:

1. **Given** no read running for the student, **When** the family opens the launcher (on the Mac or
   through the remote view), **Then** a read starts, asking for the sign-in only if the session is
   not alive.
2. **Given** a read for the student already running or waiting for its sign-in, **When** the
   launcher is opened again, **Then** no second read starts and the family is told one is under way.
3. **Given** the family's usual request to Claude for a full sync (spec 001 FR-021a), **When** they
   make it, **Then** it still works as today, with the extension.

### Edge Cases

- **The Mac is asleep at a scheduled time.** No read runs. A missed time is not made up outside the
  hours the configuration sets; it is logged, and the next time or the launcher covers it.
- **The Mac's screen is locked.** The read needs no unlocked screen. The sign-in does: the family
  unlocks the Mac through the remote view with its password, which they type themselves; alfabeta
  never stores or types it. *(The scripted sign-in of FR-027 needs no unlocked screen; from the
  launchd agent with the screen locked it is not measured yet.)*
- **The remote view is not set up, or the phone has no connection.** The notice still says a sign-in
  is waiting on the Mac; signing in at the Mac works the same.
- **The family signs in but leaves the window open.** When the window's address reaches Classroom,
  the read closes it and starts at once, so the session is not spent waiting.
- **The session dies in the middle of a read.** Classes already read are applied as `partial` with
  `session_expired` (FR-021a's rule); the rest wait for the next read.
- **Classroom changes a call name or a response shape.** A call not on the allowlist is blocked and
  counted, never sent. A response that cannot be interpreted stops its class with `unexpected_ui`; an
  item that cannot be interpreted is skipped and listed. Nothing is withdrawn because it was not
  read (spec 001 FR-027).
- **A page tries to press something or open a form during the read.** The browser guard blocks it
  before it reaches Classroom and counts it (constitution IV).
- **Two students.** Each has a profile and a sign-in window of their own; reads run one at a time
  under the Mac's browser lock (FR-021a), and each notice names its student by id.
- **The notice does not arrive.** The read waits its full time regardless; the log shows the wait and
  its outcome.
- **An attachment Drive holds behind its virus-scan notice.** Its form is confirmed once (FR-030,
  #298). Drive warns only of files too large to scan, which are over the read's 64 MB cap, so such a
  file is downloaded to disk after every other one (#300); if it does not come whole it is noted as
  not brought, with its link.

## Requirements *(mandatory)*

### Functional Requirements

**Where it runs**

- **FR-001**: The read MUST run on the family's Mac as alfabeta's own command, started by the
  launchd agent at the scheduled times, by the launcher, or by a command, with no app open (the
  Claude desktop app included) and with no window on screen while it reads. It runs only for a
  student whose switch for it is on (FR-019).
- **FR-002**: Each student MUST have a browser profile of their own, kept in the student's data
  folder with user-only permissions (constitution II), used only by this read and its sign-in. Its
  session never leaves the Mac. The sign-in window and the read MUST use the same browser
  installation, so the read can use the session the family started, and MUST NOT hold the profile
  at the same time. *(Amendment 2026-11-17: in the container read the profile is mounted into the
  container and signed in there by FR-027; the Mac's Chrome never opens it, FR-028.)*

**Reading**

- **FR-003**: The read MUST get Classroom's data from the read calls Classroom's own pages make, sent
  from a Classroom page loaded in the student's profile, one call at a time with pauses, as a
  student browsing (constitution IV). *(Amendment 2026-11-23, Session 2026-11-23: one request at
  a time with pauses; a request MAY carry several calls of the allowlist, a shape the page itself
  does not send, and one call MAY carry several items where the page's own call does, as `Zj93ge`
  does — research R1. Until 2026-11-23 this said «one call at a time».)*
- **FR-004**: The read MUST send only calls whose names are on an allowlist of reads, recorded on
  this account before anything is built, for every page the read needs: a spike in this spec's plan
  widens spec 001's S6 to them. The peer project's catalogue may seed the recording but does not
  replace it. If reads and writes cannot be told apart by call name on this account, this read is
  not built and the plan says so. *(Amendment 2026-11-17: FR-003 and FR-004 are the read by calls,
  which stays planned; the read the amendment builds is alfabeta's extractor, FR-030.)* *(2026-11-19:
  the allowlist is research R3's, which admits by name one call whose answers carry no tag,
  `t51ITc`, the only one seen carrying the teacher's attachment ids — the family's decision after
  spike S8, #270 (Clarifications, Session 2026-11-19); the family reads FR-004 as met with that
  exception; before anything is built, S9, which also takes R4's session-upkeep and `browserinfo`
  tests (research, «S8, second half» and «S8, last pieces»); comments, grades and returned marks
  stay open until spec 001 T061 reads them)*
- **FR-005**: Read-only MUST hold by construction during the whole read (constitution IV), with the
  guard of spec 001 research R18 installed in the browser before any page script runs. It blocks,
  before they reach Classroom, every press (but the extractor's own press of a topic's «Ver más
  publicaciones» on «Trabajo de clase», spec 001 FR-007, counted apart as `more_presses`, #288),
  every document load outside the pages spec 001 FR-007
  lets the full sync load, every
  call not on the allowlist, and every request to a form or quiz host. Downloads are allowed only
  for the attachments this read listed in this run, through the routes of spec 001 research R4.
  Every blocked item is counted, and the counts go into the log. *(Amendment 2026-11-17: the
  container read's guard is FR-030's, without a call allowlist, which belongs to the read by
  calls.)*
- **FR-006**: Before any call, the read MUST check that the account signed in to the profile is the
  student's configured school account. Another account counts as no session: the read stops with
  `session_expired`, with nothing read, and the result email says another account was signed in,
  without naming it.
- **FR-007**: The read MUST leave, in spec 001's capture format, everything the current extractor
  captures: classes, topics, items with their details, statuses, modification marks and
  attachments, the stream's posts, and, where spec 001 User Story 6 is built, the student's
  submissions and gradings. Planning, applying, replicas, shares and the agenda then work
  unchanged. What needs judgement (a class not yet linked to a subject, a new topic match, an exam
  candidate; spec 001 R7) MUST NOT be decided by this read: it is left pending, counted in the
  result email and decided in the family's next session with Claude (spec 001 FR-021b); what is
  already decided is applied.
- **FR-008**: A response the read cannot interpret MUST stop only its class, with `unexpected_ui`
  (spec 001's reason), and an item that cannot be interpreted MUST be skipped and listed; the other
  classes go on, and nothing is withdrawn because it was not read (spec 001 FR-027). A course list
  that cannot be read stops the read with `unexpected_ui`.
- **FR-009**: When the session ends in the middle of a read, the classes already read MUST be applied
  as `partial` with `session_expired` (FR-021a's rule).

**Signing in**

- **FR-010**: `classroom sign-in`, and a `classroom refresh` of the read on the Mac's own Chrome
  that finds the profile's session expired (FR-021, FR-022), MUST open, on the Mac's screen, a
  browser window in the student's profile on Google's sign-in for the school account. alfabeta
  starts that browser and does not drive it: no script of alfabeta's runs in it, and alfabeta
  presses, types and reads nothing in it while it is open, except the address of the page the
  window shows, which it only compares with Classroom's and never logs or stores (a sign-in address
  can carry the account's email). The read's guard is not in it, because a person, not alfabeta, acts in it. The wait
  ends at the first of: the family closes the window; the window's address reaches Classroom,
  which means the family has signed in; or `schedule.wait_minutes` (spec 001 FR-021a) runs out. In
  the last two cases alfabeta closes the window itself. The read then opens the profile with the
  guard on and checks the session once, so it starts as soon as the sign-in ends. The read's lock is
  renewed while it waits.
- **FR-011**: In the sign-in window of FR-010 alfabeta MUST NOT type, fill or submit anything: the
  family types everything (constitution III). The scripted sign-in of FR-027, in the container's
  own browser, is the one exception. A check a human must clear, met during the read beyond what the
  family typed, stops the read with `challenge` and is reported once; nothing is typed to get past
  it (constitution IV).
- **FR-012**: The family MUST be able to complete the sign-in from the phone through a remote view
  of the Mac's screen given by a service of the family's own Google account, including unlocking the
  Mac with its password, which they type themselves and alfabeta never stores.

**Telling the family**

- **FR-013**: Within a minute of starting to wait for a sign-in, the read MUST send a notice email
  from the account linked with role `family` (spec 004 as amended) to that same account. It is in
  Spanish, names the student only by its id, says until when the sign-in waits, and carries one
  link: opened on the Mac, it brings the sign-in window to the front; opened on the phone, it opens
  the remote view of the Mac's screen. The macOS notification of FR-021a is shown as well.
- **FR-014**: When a read ends, it MUST send one result email the same way *(read on the Mac's own
  Chrome; the container read sends none, FR-022)*, with counts only: classes
  read, new and changed items, attachments brought and not brought, decisions left pending, items
  the guard blocked, and the stop reason if any. No email, log line or URL MAY carry a name, an email
  address or the title of anything in Classroom (constitution III).

**Launching**

- **FR-015**: When a student's switch is on, the times `[schedule]` sets for each weekday MUST run
  `classroom refresh` (FR-022) instead of the desktop app's scheduled task of spec 001 FR-021a, and only if the Mac is
  awake; a time missed while it slept is logged and not made up outside those hours. *(Amendment
  2026-11-27: a Mac asleep runs the agent's job in its maintenance wakes, a few seconds each, with
  no usable network — the scheduled read of 2026-11-26 started in one at 15:19, the lid closed,
  and lost its day. Before it takes the lock, a scheduled read MUST find the Mac staying awake: a
  stretch of 15 s in which the wall clock and the Mac's awake clock, which stops in a sleep, differ
  by less than 10 s. While it does not, the read waits, probe after probe, without the lock, until
  the Mac wakes or the window of `wait_minutes` closes (never longer than that window, whatever
  `[schedule]` says); then it stops with `mac_asleep`, the notice of FR-032 and one log line
  (`run: null`, `mac`). A read started by hand is not probed. Once the probe found the Mac awake
  (not before: held in a maintenance wake, it could keep that wake going and be what the probe
  measures), the read holds the Mac's idle-sleep assertion (`caffeinate -i -s`), which
  keeps an idle Mac awake; no assertion keeps awake a Mac whose lid is closed with no external
  display, on power or not.)* This switch and
  spec 001's unattended runner (FR-032) MUST NOT both be on for one student: the configuration check
  reports it. The family installs the launchd agent that runs those times with
  `classroom agent install --student <id>` and removes it with `classroom agent uninstall --student <id>`,
  as spec 005's `notebook agent` (plan, 2026-11-02).
- **FR-015b**: *(Added 2026-12-01, #307.)* A scheduled read that never starts MUST NOT go unnoticed:
  the job refused by macOS, unloaded or deleted, or the Mac asleep or off through the whole window.
  `classroom agent install` MUST also load a watchdog for the student, a second launchd job whose
  program is an Apple binary that runs nothing of the clone or of `uv`, so what stops the read does
  not stop it. It runs at each `[schedule]` time plus the window (`wait_minutes`, at least the grace
  of 10 minutes) plus 10 minutes, and when the session starts. The install and each scheduled read
  that starts inside its window (whatever it comes to) record the next time expected; a read
  started after its window records only that it was late. When the check finds the expected time
  passed with no read started, it MUST tell the family with a Mac notification, and again at most
  once a day while no scheduled read starts, naming the student by id, the day and time, and the reason it can read without
  privileges: `agent_missing` (no plist), `agent_unloaded`, `mac_asleep` (it ran after its window),
  `spawn_failed`, or else `not_started`. While it lasts, the agenda MUST carry a line at its top
  (spec 001's agenda notices). A read started by hand does not clear it; the next scheduled read
  that starts, an install or an uninstall does. An install loads again a job unloaded under an
  unchanged plist, and a refused load leaves neither job installed. Nothing written names an
  account or a class.
- **FR-016**: *(Amendment 2026-11-17: the launcher is not built with the container read; the family
  starts a read with `classroom refresh`.)* The family MUST be able to start a read at any time with `classroom refresh`, and by opening
  a launcher on the Mac that runs it, which the notice's link and the remote view can open.
  `classroom agent install` also puts the launcher in place, and `classroom agent uninstall` removes it.
- **FR-017**: A launch while a read for that student is running or waiting for its sign-in MUST NOT
  start another; it tells the family one is under way (the browser lock of FR-021a), and, while the
  sign-in waits, brings its window to the front — so the notice's link does the same whether or not
  a read is already waiting (FR-013).
- **FR-018**: The full sync launched with a request to Claude (spec 001 FR-021a) MUST keep working
  with the extension (spec 001 FR-006 as amended).

**Configuration and records**

- **FR-019**: This spec's keys — the per-student switch that turns the read on, and the alias of the
  `family` account for notices — MUST be declared in `config/template.toml` with `changeme` values
  when its code lands (template mirroring, constitution II), and no key MAY hold a password, a cookie
  or an address of the student's.
- **FR-020**: Every read MUST leave one log line with what started it (schedule, launcher, command),
  how long it waited for the sign-in, its stop reason, its counts and the guard's blocked counts
  (constitution V).

**Commands** (named as `.claude/rules/cli-naming.md` says)

- **FR-021**: `classroom sign-in --student <id>` MUST open the sign-in window of FR-010, wait as
  FR-010 says, send the notice of FR-013, and end with `signed_in`, `session_expired` or
  `challenge` (FR-011). It reads nothing but the one session check. `classroom refresh` runs it when
  it needs a sign-in on the read in the Mac's own Chrome (the container read signs in by FR-027
  instead), and, for that read on the Mac's own Chrome, the family runs it to start the session on a machine the first time — once
  the `family` account is linked there, since the notice goes through it (spec 004 as amended).
- **FR-022**: `classroom refresh --student <id>` MUST be the whole read: when the session is not
  alive, the scripted sign-in of FR-027 (and FR-032 if it stops) — or `classroom sign-in` on the
  read in the Mac's own Chrome — then `classroom capture`, then spec 001's `classroom plan` and
  `classroom apply` (which regenerates the agenda), under one lock, with one result email (FR-014)
  and one log line (FR-020). *(Amendment 2026-11-17: the container read sends no email — the
  `family` account's link is not built with it — and reports by its log line and, on a stop, FR-032's
  notification. 2026-11-23: true of the extractor's container read; the read by calls sends FR-033's
  email wherever it runs.)* It is what the schedule (FR-015), the launcher and the notice's link
  run. Its verb is `refresh` — re-read the source so the copy that depends on it is current — and
  not `sync`, which alfabeta keeps for writing its state out to an outside copy (spec 003's
  `calendar sync`) and which spec 001 uses for the full sync launched with Claude (FR-018).
- **FR-023**: `classroom capture --student <id> [--subject <folder>]…` MUST be the guarded read of
  FR-003 to FR-009 alone (in the container read, FR-005 to FR-009 with FR-028 to FR-030): it leaves the capture and the attachments it listed, records in the lock
  the classes it captured (as spec 001's `download collect` does, so `classroom plan` without
  `--subject` finds them), and when the session is not alive it stops with `session_expired` without
  opening a window. It never signs in, by script or by window (FR-027).
- **FR-024**: `classroom status --student <id>` MUST say whether the profile's session is alive (one
  guarded load of a Classroom page, in the browser that holds that session: the container's, in the
  container read), when the last read ran and how it ended, writing nothing in the
  student's Drive folder or the run log (its only write is the lock of FR-024a, under `data/`). When the lock is held it says a read is under way and loads no page.
- **FR-024a**: All four commands, and `classroom password set|delete` (FR-031, so the password never
  changes under a running read), MUST take the student's lock and the Mac's browser lock (spec 001
  FR-021a) before they touch the read profile, so the profile is never open twice (FR-002); a
  command that finds them held by another run stops with `lock_busy`, except `classroom status`
  (FR-024); the same run (`ALFABETA_RUN`, as spec 001's commands check) goes on, so
  `classroom refresh` runs `sign-in` and `capture` inside its own lock.

**Portability and credentials**

- **FR-025**: The commands MUST NOT assume macOS outside five named seams, each one interface whose
  only implementation today is the Mac's: where secrets live (the macOS keychain, alfabeta's
  `TokenStore`), what starts a read at the scheduled times (launchd), the remote view for the
  sign-in (Chrome Remote Desktop to the Mac), the local notification (macOS) and the shares
  (Google Drive for desktop) — and, with them, what is Mac-only around the sign-in: the launcher
  (FR-016), the browser installation (FR-002) and bringing a window to the front (FR-013, FR-017).
  Moving the read to another machine is then a new implementation of those seams plus the
  amendments it needs — constitution IX, where it runs, and II, where its secrets may live — not a
  rewrite. This spec moves nothing. *(Amendment 2026-11-17: in the container read the browser
  installation is the image's, FR-028, and Docker is what starts it; the container is not a seam
  but the way the read already runs the same everywhere.)*
- **FR-026**: Each credential MUST arrive by its own command, and never as an option, a
  configuration key or a log line; the school account's password only at FR-031's prompt
  (constitution II, III):

  | Credential | Arrives by | Lives on the Mac | On another machine |
  |---|---|---|---|
  | The school session | the script of FR-027, from the stored password; or `classroom sign-in`, by hand, for the read in the Mac's own Chrome | the read profile, in the student's data folder | signed in again there, by the same means: the session never leaves the Mac (constitution, Technical constraints) |
  | The school account's password (amendment 2026-11-17) | `classroom password set`: the family types it at a prompt that does not echo it (FR-031) | the keychain | not moved: the password never leaves the Mac (constitution, Technical constraints); another machine would need constitution II and IX amended first, then the same command there |
  | The Google links (the student's and the `family` account) | `google account link` (spec 004) | the keychain | linked again there with `google account link`; where they may be stored is for the amendment of constitution II that moving needs (FR-025) |

  alfabeta stores the school account's password only in the keychain, from the family's prompt
  (FR-031), and never its second factor or the Mac's password. *(Until 2026-11-17 this sentence
  said the school account's password is never stored; the amendment of that date allows the
  keychain, under constitution III.)* *(Amended 2026-12-03: both rows stay in the keychain, and
  once FR-034 is built they also reach the read's container for its life only, as FR-035 says.
  Inside it, the seams of FR-025 change too: secrets come from that in-memory folder, and the stop
  notice is FR-036's calendar event.)*

**The scripted sign-in and the container (amendment 2026-11-17)**

- **FR-027**: When `classroom refresh` finds no live session in the read profile, it MUST first sign
  in with alfabeta's deterministic script, inside the container (FR-028): it opens Google's sign-in
  page, types the school account and the keychain's password, presses only Enter in those two
  fields (Google's «Siguiente»), and waits for Classroom. Only `classroom refresh` started by the
  launchd agent (FR-015) or by the family (FR-016) runs it; `classroom capture` never signs in
  (FR-023), `classroom sign-in` keeps its meaning (the hand window, which types nothing), and
  Claude MUST NOT start it (spec 001 research R15; the rule is about a sign-in with the stored
  password against Google — tests against local fakes with invented values are not sign-ins): `classroom refresh` MUST refuse the scripted
  sign-in when it runs inside a Claude Code session (the `CLAUDECODE` variable set): the container
  is started with the account only and the sign-in forbidden, never the password; it reads only
  with a session already alive, or stops with `session_expired`, with no notification. A read the family launches signs in the same way as a scheduled one:
  the family is present and the sign-in is done on their command, under III. The first scripted sign-in is launched by the
  family after `classroom password set` (FR-031): that is the family's first sign-in under
  constitution III.
  - **Stops.** Any page other than Google's account and password pages, the redirect pages the
    sign-in's guard allows, or Classroom, MUST stop it
    at once with one of these codes, logged by code, never by address or content: `rejected`
    (Google refuses the browser), `challenge` (a check a human must clear, an image captcha
    included), `second_factor`, `other_sign_in` (the school's own sign-in, or any other site),
    `wrong_password`, and `no_password` when the keychain holds none. Nothing is typed to get past a
    stop (constitution IV); FR-032 follows.
  - **From a clean start.** Before signing in, the script MUST clear the read profile's Google
    cookies, so Google shows the account page and then the password page — the sequence S14
    measured, always from a fresh profile — and not an account chooser or a re-authentication page
    of a used profile. The password is read from the keychain only when a sign-in is needed: a live
    session with no stored password reads normally.
  - **The password is tried once.** After `wrong_password` the read MUST NOT try the script again,
    in that read or any later one, until `classroom password set` stores a password again; until
    then every read that needs a sign-in stops with `wrong_password` at once, so the school
    account is not locked.
  - **The sign-in's guard** (constitution IV): document loads in the main frame only on Google's
    sign-in host (`accounts.google.com`), the account-cookie pages Google redirects through
    (`accounts.youtube.com`, `accounts.google.es`, `www.google.com`, `www.google.es`) and Classroom; any other main-frame load stops with
    `other_sign_in`; any other frame load is blocked and counted; no press beyond the two Enters.
    These are the hosts S14's guard allowed (it saw six such loads, not logged by host), plus
    `accounts.google.es`, measured 2026-11-18 in the first real container read (CheckCookie →
    `accounts.google.es/accounts/SetSID` → Classroom); the run's log line keeps the sign-in pages and
    redirects by host and path, and every document the sign-in loaded — redirects and frames too —
    once each (`signin_loads`): host; path on Google's own hosts only, no query, every segment that is
    not a plain word, a version or a short number as `ID`; frame; `via` the guard's route or a
    server's redirect (already fetched); and whether the guard let it through. The allowlist is
    narrowed to what real runs show (T017).
- **FR-028**: The read — sign-in, capture and attachments — MUST run in a container on the Mac:
  Docker, `linux/amd64` (the platform S14 measured, under emulation on the Mac; another one only
  after measuring it), Google Chrome installed in the image and a pinned Playwright. The container is the operator's requirement of
  portability («se ejecuta donde se pueda»): the host's Chrome also signed in by script (S14), so
  it is not needed to sign in; it makes the same read run unchanged on another machine whose
  address Google accepts, once constitution II and IX allow that machine. The read profile MUST be a
  folder of the student's data folder with user-only permissions, mounted into the container, so
  the session lives between the capture and the attachments within its life. The account and the
  password MUST reach the container on its standard input, read once, never as an environment
  variable (Docker shows those in the container's configuration), on a command line, in the image
  or in a file *(since 2026-12-03: or in a file outside FR-035's in-memory secrets folder)*; the
  container MUST be removed when the read ends. Docker not running, or the image
  failing to build, stops the read with `docker_unavailable`; no network from the container stops
  it with `unreachable`, after one more try 120 s later when Classroom's home did not load before
  any sign-in or class (the scheduled read of 2026-11-25 lost its day to a home that did not load
  in 3 s; the log line says `retried`); both are notified as FR-032 says. A Mac that slept 10 s or
  more within the try that stopped `unreachable` stops it with `mac_asleep` instead. A sign-in cut
  by a sleep is worse than none, so a Mac that slept so since the probe of FR-015, or a hand
  start, stops the read with `mac_asleep` before the keychain is read, again before the container
  starts, and instead of the one more try, which carries the password too. Every read's log line keeps
  the seconds it slept (`mac: {slept_s}`, and `waited_s` for a scheduled one). *(Until 2026-12-03:
  `classroom plan` and `classroom apply` stay on the Mac, where the Google links are. FR-034 moves
  every phase of the scheduled read into the container.)*
  The browser needs memory in Docker's machine, which every container shares. Before the read
  reads the password or signs in, it MUST read that machine's available memory through one short
  container of the same image (`/proc/meminfo`, nothing mounted, no network); under 1536 MB it MUST
  stop with `docker_low_memory`, having signed in to nothing. A reading that cannot be taken stops
  nothing. The log line of every read that got as far as asking keeps the reading (`memory`), the
  ones of reads that ended well too. A
  page that dies during the read MUST end it there with `browser_crashed`, not with the code of
  whatever the dead page looked like (a sign-in code read from the page while it lived is kept), keeping
  the classes already captured; a stop of either code with nothing read is
  notified as FR-032 says, and a read the crash left `partial` is not, as no `partial` is.
  *(Measured 2026-11-19, #268, research S16: the family's read of 12:34 failed each of its 12
  classes as `unexpected_ui`; ten minutes later, with 1213 MB available — read by a short container
  of the image, no read running — the load of one class took its container to about 1.2 GB and the
  page died. The floor sits above that one failing reading. No read has been measured to succeed
  at the floor: the logged readings are what can move it.)*
- **FR-029**: The read browser MUST run in the `Europe/Madrid` zone (constitution VIII): Classroom
  writes every date in the browser's zone, and a container in UTC moved every due time 1–2 hours
  earlier (research S14). Its locale MUST be `es-ES`, the language the extractor's labels are
  written for.
- **FR-030**: Inside the container the read MUST use alfabeta's own extractor unchanged
  (`skills/classroom-sync/scripts/extract.js`), with the same calls the classroom-sync skill makes
  in Chrome; each capture is returned to the read through the page, not saved by the extractor's
  download click. Its guard (constitution IV: page loads and presses) MUST block, before they reach
  Classroom, every press, every document load outside spec 001 FR-007's pages (home, classwork,
  stream, item details), and every request to a form, quiz or download host; it has no call
  allowlist, which belongs to the read by calls (FR-004), and R4's session-upkeep rule does not
  apply to it — spec 001 research R18's weaker guarantee, which IV's wording allows. The one
  exception to the download hosts: the attachments listed in this run's captures, fetched by spec
  001 research R4's routes through the page's request context, each checked against that list
  before its request and counted; any other file or host is refused and counted. A page the guard
  allows may be redirected by the server: Playwright routes only the first address of a redirect
  chain, so a document redirected outside what the guard allows is fetched before it is seen. It
  MUST then be counted and MUST stop the read before its next step (`unexpected_ui`) — part of R18's
  weaker guarantee, never silent; a redirect to Google's sign-in is the expired session's signal, except an attachment's one hop
  through the sign-in's `/ServiceLogin` that the live session answers with a redirect back (#290). Drive's warning for a file
  too large to scan for viruses (a `200 text/html` page whose one `download-form` confirms the download, S10h 2026-11-27) is
  followed once per file, only on Drive's download path and only for the listed attachment id, at an address built from
  the form's hidden inputs; any other HTML page is not a file (#298). The request context holds a whole answer in
  memory before it can be checked, so it is never sent a GET for a file over 64 MB: on Drive's download path a HEAD
  that declares the size keeps the GET from being sent. Such a file MUST wait until every other file is done, and
  is then brought by the read's Chrome downloading it to disk (#300): its warning, if any, confirmed again; only the
  address the HEAD answered 200 for let through the guard, as a main frame, while a tab of its own opens it; a
  download from that very address (a server's redirect is followed by Chrome itself, so such a download MUST be
  cancelled as it starts),
  of exactly the declared length, never two minutes without growing, ended before 38 minutes from the read's start
  (the host kills it at 45; the seven minutes between also hold the last start and copy, not measured). A file that
  fails any of these, is over 2 GB, or a page that large, is not brought
  (counted on the run's log line, said in its summary with why, noted «no traído»), and the pass goes on. A HEAD
  with no length, or a Docs export (sent no HEAD), is still asked for whole through the request context, and a body
  too big for the driver ends the pass (measured 2026-11-28 in the read's image under the 1536 MB floor: a 50 MB
  body peaked at 1045 MB, a 131 MB one killed the driver; 16 MB ranges kept every one and reached the limit; a
  640 MB download by Chrome held 570 MB of anonymous memory, 516 MB before it began; the HEAD was measured on a
  confirmed address only, S10h). Measured (research S14): 12 of 12
  classes complete in 14 min 20 s, in UTC, with the items, posts and attachment counts of the
  previous day's Chrome read; two classes re-read in `Europe/Madrid` identical, times included.
  The read by Classroom's own calls (FR-003, FR-004, R1) stays planned, as a faster read of the
  same captures.
- **FR-031**: `classroom password set` MUST ask for the school account's password at a prompt
  that does not echo it and store it in the keychain under the student, clearing the
  `wrong_password` mark (FR-027); `classroom password delete` MUST remove it. Neither MAY print it,
  log it, or take it as an option, an argument or an environment variable. Changing the password
  at Google stops the next scripted sign-in with `wrong_password`, and the family sets it again.
- **FR-032**: When the scripted sign-in stops (FR-027), or Docker is not running or has too little
  memory left, or the browser dies before a class was read, or the Mac slept (FR-015, FR-028), the read
  MUST stop with that code before
  reading anything, write nothing to the student's folder, show the macOS notification of spec 001
  FR-021a in Spanish naming the code and what to do (for `wrong_password` and `no_password`: run
  `classroom password set`; for `docker_low_memory` and `browser_crashed`: close other containers
  or raise Docker Desktop's memory — for `browser_crashed` as where to look, the cause not being
  proven; for `mac_asleep`: leave the Mac open and on while the read runs), and leave its log line (FR-020). That day's read is then the family's
  usual sync with Claude in Chrome (FR-018). The hand sign-in window is not opened: a session it
  made in the Mac's Chrome could not be read by the container (R2). *(Amended 2026-12-03: for every
  stop the container itself reaches, the notice is FR-036's event on the student's calendar, with
  the same Spanish text; the macOS notification stays for the stops FR-036 lists.)*

**The teacher's «missing» mark** *(added 2026-11-23, #283)*

- **FR-033**: When the read by calls (wherever it runs: the Mac's own Chrome or the container,
  research R1) captures the teacher's «missing» mark (`missing_per_teacher`) on an item whose mark
  is not in the student's record of sent marks, it MUST send one notice email the way FR-013's is
  sent — from the account linked with role `family` to that same account — listing every such item
  of that read, and then add those items to the record; an item leaves the record when a capture
  holds it without the mark, so a mark set again is sent again, and a failed send is tried again by
  the next read. The email is in Spanish, names the student only by its id and carries, for each
  item, the subject's folder as alfabeta names it («sin asignatura» for a class not linked to one,
  FR-007) and a link to the item's page in Classroom built from ids only, without `/u/<n>`, as spec
  001's agenda writes it, and the email says to open it with the school account. No
  name, email address or Classroom title (constitution III, SC-006). Tested offline with invented
  captures. The extractor's container read of today (FR-030) does not send it: the read by calls
  is not built without the `family` account's link (research R9).

**The whole read in the container (amendment 2026-12-03, #316)**

- **FR-034**: Once FR-037's measurements pass, the scheduled read — every phase of `classroom
  refresh`, whether the launchd agent (FR-015), the family (FR-016) or a Claude Code session
  (FR-027) starts it — MUST run in one container of the read's image, which the Mac starts for that
  read and removes when it ends; no container is left running between reads. The phases run in
  order inside it, each with its own outcome as today: the sign-in when needed (FR-027), the
  capture, the collection of the captures, `classroom plan`, the attachments pass, `classroom apply`
  (Drive, the calendar, the agenda), and the backup (spec 001 FR-035a). A phase that fails stops the
  phases that need it, as today. On the Mac, the command is only a launcher, and it MUST NOT run a
  phase itself:
  - it makes the checks only the host can make: the Mac's sleep (FR-015, FR-028), Docker running,
    and Docker's memory floor (FR-028);
  - it takes the student's lock and the Mac's browser lock (FR-024a) and holds them, renewed, for
    the container's whole life; the phases inside run as that same run (`ALFABETA_RUN`, as FR-024a
    says) and do not take the locks again, because a lock taken inside the container across
    Docker's shared folder is not proven to be seen by the Mac;
  - it reads the secrets from the keychain and hands them over as FR-035 says;
  - it starts the container with exactly two folders mounted, the student's data folder and the
    student's master folder (`[storage] base`, where `classroom apply` and the attachments write),
    keeps the Mac awake while the container runs (FR-015), and waits for it under the read's time
    limits, which the plan sets again for the whole container;
  - it writes the run's log line (FR-020): the container's own result, read from its last line on
    standard output, with the launcher's measurements added (`mac`, `slept_s`, `waited_s`,
    `memory`) and FR-015b's record of the next expected time. When the container gives no result —
    it never started, it was killed at the time limit (`timeout`), or it crashed — the launcher
    writes the line with the reason it saw, so every read still leaves one line;
  - it shows FR-036's fallback notice.

  The image MUST carry alfabeta itself, its package and its locked dependencies, beside Google Chrome
  and the pinned Playwright of FR-028. Its build context is an allowlist of tracked files only, as
  the read's image's is today (`Dockerfile.dockerignore`), so nothing untracked or ignored reaches
  it. Its tag is a hash of those inputs, so a change to the code builds a new image; the image is
  built when the code is updated, and a read that finds its image missing builds it as today. A
  build that fails stops the read with `docker_unavailable` (FR-028). Only the scheduled read moves
  into the container. Every other command stays on the Mac: notes, exams and printing, the family's
  sync with Claude, and `classroom plan` or `classroom apply` run by hand. The student id is a
  parameter of the launcher, the container and every phase; nothing is fixed to one student.
- **FR-035**: The secrets the phases need MUST stay in the Mac's keychain and reach the container
  only on its standard input, read once, before any phase runs:
  - the school account and its password, only when the read may sign in (FR-027: never inside a
    Claude Code session);
  - the app's Google client and the Google links of the accounts the phases use: the student's,
    and the `family` account's only where a phase sends mail.

  The container's first process reads them, writes them into a folder held in the container's
  memory, and runs no phase itself. That folder is a `tmpfs` mount, never a folder of the Mac. It
  MUST be kept out of swap (`noswap`), because Docker's machine keeps its swap in a file on the
  Mac's disk; if Docker's kernel cannot do that, FR-037 says so and the build waits for the
  operator's choice. There is one file per secret, and each file is readable only by the user the
  container runs that phase as. The read profile, which holds the school session, is readable only
  by the browser's phases' user. So the browser's phases cannot read a Google link, and the Google
  phases can read neither the password nor the profile.

  A secret MUST NOT appear in an environment variable, an argument, the image, a file on the Mac's
  disk, a log line or a printed line. The folder is gone when the container is removed. A phase
  never writes the keychain. A Google link that Google refuses stops its phase as today, and is
  linked again on the Mac with `google account link` (spec 004).
- **FR-036**: Every stop of FR-032 that the container reaches MUST become an event on the student's
  alfabeta calendar (spec 003), written from inside the container with the student's Google link.
  This holds unless the read runs inside a Claude Code session, which writes no event and shows no
  notification (FR-027).
  - **When:** timed, never all-day (spec 003). It starts at the first five-minute mark at least two
    minutes after it is written, so its reminder can still ring. It lasts 15 minutes and has one
    reminder at its start, so it rings for the student as spec 003's reminders do. One that would
    cross midnight is placed at 07:00 the next day (spec 003 SC-010). The operator chose the
    student's calendar knowing that it rings for the student and not for him (2026-12-03).
  - **What it says:**
    - Title, in Spanish: «Aviso · alfabeta · Lectura de Classroom parada». The calendar is shared
      with the school account, which sees event details (docs/roadmap.md), so the title names no
      stop code and no reason.
    - Description: what happened and what to do, in plain Spanish (FR-032's text), and the time,
      with a fixed sentence per stop code that the plan lists.
    - No stop code, no name and no address.
  - **How many** (constitution V): its id is stable, made from the student, the day and the stop
    code. Another read that stops with the same code on the same day writes nothing. A later read
    does not remove it.

  It replaces FR-032's macOS notification for those stops. The launcher still shows the macOS
  notification in only two cases, for what nothing inside the container can report:
  - the container never started: `docker_unavailable`, `docker_low_memory`, `mac_asleep` before the
    start, or the locks held;
  - the container's result is a stop, or it gave no result, and its last line does not say the event
    was written: the calendar write failed, the student's link failed, or the container was killed
    or crashed.

  FR-015b's watchdog is unchanged.
- **FR-037**: Before the build, the plan MUST measure the following in the read's image under the
  emulation of FR-028. It sets the pass mark of each one before measuring.
  - **The Mac's sleep:** how a phase inside the container can tell that the Mac slept, which FR-028's
    `mac_asleep` and its retry need. It passes if a sleep of 10 s or more is seen every time it is
    tried.
  - **The image:** its size and build time with alfabeta inside.
  - **The Google phases:** that they reach Drive and the calendar from the container in the
    `Europe/Madrid` zone (FR-029), with the links handed over as FR-035 says.
  - **The master folder:** that writes to it through Docker's shared folder, by the phases' users,
    keep its files' owner and permissions as the Mac's own writes do.
  - **Swap:** that the secrets folder can be kept out of swap.
  - **Memory:** that the browser is closed while the Google phases run, so they add nothing to the
    peak that FR-028's memory floor guards.

  A measurement that fails stops the build, the read keeps running as before, and the operator is
  asked.
  Until these are measured, the read keeps running as FR-028 described it before this amendment.

### Key Entities

- **Read profile**: the browser profile kept for one student's read; holds the school session after
  the script (FR-027) or the family signs in; lives in the student's data folder.
- **Sign-in window**: the browser window alfabeta opens on Google's sign-in in the read profile and
  does not drive; the family signs in in it, and alfabeta closes it when its address reaches
  Classroom (or the family closes it).
- **Read allowlist**: the names of Classroom's read calls the read may send, recorded on this
  account; anything else is blocked.
- **Sign-in wait**: one read's wait for the family: when it started, until when it waits, and how it
  ended (`signed_in`, `session_expired`, `challenge`).
- **Notice**: an email to the family account, of three kinds: a sign-in is waiting (student id,
  deadline, link), a read ended (student id, counts, stop reason), or a teacher marked items as
  missing (student id, each item's subject folder and link; FR-033, added 2026-11-23).
- **Sent marks** (added 2026-11-23): per student, the opaque ids of the items whose teacher's
  «missing» mark was emailed (FR-033).
- **Capture**: what the read leaves for spec 001's apply step, in spec 001's format.
- **Stored password** (amendment 2026-11-17): the school account's password in the keychain under
  the student, set and deleted only by `classroom password` (FR-031), with its `wrong_password`
  mark (FR-027).
- **Read container** (amendment 2026-11-17): the Docker container that signs in and reads; it holds
  nothing between reads but the mounted read profile (FR-028).
- **Seam**: one interface the commands call for something that differs between machines (secrets,
  scheduler, remote view, local notification, shares), with the Mac as its only implementation
  today (FR-025).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- *SC-001 and SC-002 measure the read on the Mac's own Chrome with the phone sign-in, which the
  amendment of 2026-11-17 does not build; SC-008 is the container read's.*
- **SC-001**: Over 10 consecutive school days, at least 9 scheduled reads that the family signs in
  to from the phone update the topic folders with nobody at the Mac and the Claude app closed.
- **SC-002**: Over the reads of SC-001, with the remote view set up and the Mac awake, the median
  time from opening the notice's link on the phone to the end of the sign-in is under 2 minutes.
- **SC-003**: A read of all the student's classes finishes within 30 minutes of the sign-in. The
  session's life varies and has been seen under 30 minutes (R20), so a read the session outlives is
  not guaranteed: one cut short is applied as `partial` (FR-009).
- **SC-004**: Over those reads, nothing is pressed, no form or quiz is opened, and every call outside
  the allowlist is blocked and counted; in the offline test, a planted press, a planted form link and
  a planted write call are all blocked and never reach the fake server. *(For the container read,
  amendment 2026-11-17: the planted press, form link and page outside FR-007's pages; the planted
  write call belongs to the read by calls.)*
- **SC-005**: For the same classes on the same day, this read and the current extractor give the
  same items, identifiers, statuses, attachments, stream posts and, where built, submissions and
  gradings; a second apply writes nothing.
- **SC-006**: No email, log line or URL from these reads contains a name, an email address or a
  Classroom title (the guardrail, and a test over the emails).
- **SC-007**: Each `classroom` command's tests pass in the CI job, which runs on Linux, not macOS,
  with a fake for each seam of FR-025.
- **SC-008** (amendment 2026-11-17): Over 10 consecutive school days, at least 9 scheduled reads
  sign in by script and update the topic folders with nobody at the Mac; every stop names its code
  (FR-027), and no stop is followed by a second try of a wrong password.
- **SC-009** (amendment 2026-11-17): In the offline test, the scripted sign-in types only into the
  fake sign-in form, a fake captcha page stops it with `challenge` and nothing typed, and the
  password never appears in the container's configuration, a log line or the image.

## Assumptions

- The Mac is awake with the family's user session logged in at the scheduled times, the condition
  spec 005 already accepts.
- The family sets up, once, a remote view of the Mac on the phone through a service of their own
  Google account (Chrome Remote Desktop).
- The read's call names and response shapes are those of the same Classroom web app the peer
  project documents; the widened spike checks them on this account before building.
- Docker Desktop is running in the family's user session when the launchd agent fires (amendment
  2026-11-17; not measured from the agent yet).
- Google keeps accepting a daily scripted sign-in from the home address; how many it tolerates
  before a check is not measured (S14).
- *(Amendment 2026-11-17: the read built is the extractor, measured at 14 min 20 s for 12 classes
  under emulation, S14, inside SC-003's 30 minutes.)*
- Reading through calls is faster than the hidden-iframe extractor, which took 14 minutes for eleven
  classes (spec 001 research R4), so a whole read fits inside the session's life.

## Dependencies

- **Spec 001**: the capture format and apply step, FR-006 (as amended), FR-021a's lock and sign-in
  wait (#163), FR-021b, FR-027, research R4 (downloads), R7 (judgement), R18 (the browser guard),
  and spike S6, widened.
- **Spec 004**: the family's Google connection, with the `family` account FR-004 and FR-005 now
  allow, through which the notices are sent.
- **Constitution**: II (the profile and the password on the Mac), III (no third party; a scripted
  sign-in only under its conditions), IV (read-only by construction, no evasion), IX (on the Mac)
  and Technical constraints (2.6.0, amended here; 2.11.0 by the amendment of 2026-11-17).
- **A library that drives a browser**: a new dependency, which the plan must justify (IX).
- **Docker** (amendment 2026-11-17): Docker Desktop on the Mac and an image with Google Chrome and
  Playwright; justified by the operator's portability requirement (FR-028), recorded in the plan's
  complexity table when the plan is redone.
- **The peer project**: lifecoderua/classroom-advisor (MIT), credited in the plan.
