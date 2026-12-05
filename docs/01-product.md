# 1. What the product is

## Who uses it

Two people work on the same case, at different times, under different constraints.

- **The dispatcher** is on the phone with the customer, with the case screen open. In two to five minutes they decide what to ask, what parts go on the van, and who goes. They can ask questions but cannot touch the machine.
- **The technician** is standing at the machine with a phone, maybe wearing gloves, maybe in a basement with one bar of signal. They can measure and open things, but every check costs minutes.

They share one case, so they share one diagnostic session. What the dispatcher learned on the phone is already there when the technician opens the job.

## What it is

**Diagnostic Assist is a panel inside the existing case screen and the technician's job view, not a separate app.** The equipment type is already known from the asset record, so the user never has to state it.

The panel has three blocks:

1. **Likely causes.** A ranked list. Each row has a cause in the user's language, a probability rounded to 5 %, the part it usually needs, and "based on N similar cases". Under the list is a *Something else* row, because the catalogue never covers everything. When it applies, a separate line reads *"No fault found on X % of similar visits"*. That figure is kept out of the list because it is an outcome of a visit, not a cause.
2. **Ask / check next.** One to three questions, each with one-tap answers including *Don't know*. The dispatcher only gets questions a customer can answer over the phone. The technician gets on-site checks with a time estimate, ordered by how much each would change the list per minute spent.
3. **Similar past cases.** The three closest historical cases, one line each: what the customer said, then what the technician found. This is what makes the numbers believable, and it lets the technician read the original note.

Two deliberate restrictions:

- When there are too few similar cases to back a number (effective sample size under 8), the panel shows the ranking without percentages and says "few similar cases".
- The system never preselects an answer for the user.

## How a session runs

1. **Describe.** The user types or dictates what is wrong, in their own words and language: *"no crank, dead panel"*, *"Maschine startet nicht"*.
2. **First answer, in about a second.** The ranked causes appear while the user is still on the phone. A slower second pass (2–6 s) rewrites shorthand and retrieves again. It updates the list only if the result changes.
3. **Narrow down.** Each answer re-ranks the list immediately, with no LLM call involved, and replaces the questions. Answering is optional.
4. **Dispatcher hand-off.** When the call ends, the dispatcher sees a **van list**: the parts that cover most of the probability, each with its coverage, e.g. *"CONTACTOR-M1 + BATT-95AH cover 60 %; the ground fault needs no part"*. They tick what goes on the job. Urgency stays their decision. The description, answers and list are stored on the case.
5. **Technician on site.** The same panel opens with the dispatcher's answers already applied, now showing on-site checks. Each check result re-ranks.

**What ends it.** The technician closes the job by answering *"What was it?"*. They pick from the current list, choose *Something else* (free text), or choose *No fault found*. Nothing is preselected, so the default is not to agree with the machine. This single tap ends the session, and it is also the labelled data the corpus has never had. The system signals *"nothing left to ask would change this list"* when that is true, but it never declares the diagnosis finished. That is the technician's call.

## Walkthrough: C-48590, "no crank, dead panel"

This case is useful because the true cause (a loose ground strap) is *not* the most common cause of this symptom, and the technician fixed it without a part.

> The probabilities below are what the design would produce from the full corpus. In the 22-case sample only five cases match this symptom, too few for real estimates. What matters here is the flow and the reasons behind the numbers, not the digits.

**08:12, dispatcher on the phone.** The case is open; the asset record says CX-450, family *Air Compressor CX*. The customer says it won't crank and the panel is dead. The dispatcher types exactly that: `no crank, dead panel`.

**08:12 + 1 s.** The panel shows:

```text
Likely causes · CX-450 · based on 140 similar cases
  Main contactor                 35 %   CONTACTOR-M1
  Battery                        25 %   BATT-95AH
  Alternator (not charging)      10 %   ALT-450
  Loose / corroded ground strap  10 %   no part
  Something else                 20 %
  No fault found on 15 % of similar visits (often cold-morning starts)

Ask the customer
  Has the battery gone flat before recently?           [Yes] [No] [Don't know]
  Does it only fail when cold, e.g. first thing?        [Yes] [No] [Don't know]
  Is anything lit on the panel at all, even dimly?      [Yes] [No] [Don't know]

Similar cases
  C-48211 "won't start, no lights"       -> main contactor coil open
  C-48377 "startet nicht, keine Anzeige" -> Hauptschütz defekt
  C-49040 "dead on arrival"              -> battery failed load test
```

Each question is there because its answer splits the list:

- **Repeated flat battery** points to the alternator (C-49002: "battery dead again", the battery tested fine, the alternator was not charging).
- **Cold only** points to the battery or an intermittent fault (C-49301).
- **Completely dark versus dim** separates an open circuit (contactor, ground) from a weak battery.

**08:13.** The customer says it's the first time; it failed at midday, not in the morning; nothing at all is lit. The list re-ranks instantly:

```text
  Main contactor 45 % · Loose / corroded ground strap 20 % · Battery 15 % · Alternator 5 % · Something else 15 %
```

**08:15, hand-off.** The van list reads *"CONTACTOR-M1 + BATT-95AH cover 60 %; the ground strap needs no part, only a wire brush and torque wrench."* The dispatcher ticks both parts.

**10:40, technician on site.** The job opens with the dispatcher's answers already applied. The panel now lists checks:

```text
Check next                                         time
  1. Battery voltage at the terminals              2 min   [< 11 V] [11–12.4 V] [> 12.4 V]
  2. Main contactor coil continuity                5 min   [Open] [OK]
  3. Ground strap at frame: tight and clean?       3 min   [Loose / corroded] [OK]
```

The battery reads 12.6 V, so battery and alternator drop to almost nothing. The contactor coil tests OK, so the contactor drops. The list is now *Loose / corroded ground strap 60 % · Something else 30 % · …*. The technician finds the strap loose and heavily corroded, cleans it, re-torques it, and the unit runs.

**Close-out.** *"What was it?"* The technician taps *Loose / corroded ground strap*, not preselected, and writes notes as today. The session ends there. The case goes into the corpus as a labelled example, with the dispatcher's answers and the technician's check results attached. That is the data that will make the *ground strap* row, and the check that finds it, rank higher next time.

The same flow in German (*"Maschine startet nicht, keine Anzeige"*, C-48377) produces the same list, because retrieval is multilingual and the cause catalogue is language-neutral.
