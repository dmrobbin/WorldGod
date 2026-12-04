# Town navigation and time: proposal (G7, G8, G9)

Status: proposal by Dracene, 2026-12-04, for Daryl to approve. It's based on Daryl's first play of the smithy errand
and Lumi's audit of it.

## What's wrong today

- **Finding things is hard.**
  - A town shows a flat list of about 20 places, sorted by distance, with no search. Open and closed places are mixed
    together.
  - The people at a place are listed below the whole list, often off-screen.
- **It isn't clear what you can do.**
  - A place's services are subtitle text behind a "Services" or "Talk" button.
  - Odd jobs are offered only in a separate Actions window, labelled as a past-tense log line ("took odd jobs for…").
- **Refusals are dead ends.** "Improve gear: cannot afford the attempt" doesn't give the price (100), what you have (10),
  or how to earn the rest.
- **The beat governs everything.** Each choice waits for the next beat and costs 6 minutes, even looking, talking or
  buying. Walking to a place in the same town costs 3 beats, so three things at the smithy take at least three beats.

## 1. Time: quick interactions are free, only real activity moves the clock

Every interaction falls into one of two kinds, and each button shows its cost.

| Kind | Examples | What happens |
|---|---|---|
| **Instant** | look around, open a place, talk, ask about services and prices, inspect a person or an item, buy, sell, commission, collect, pay, equip, every menu | Resolves at once, inside the current beat. No beat is spent and the world does not move. You can do as many as you like. |
| **Timed** | walk to a place (minutes), take a shift (4 h), train, craft, rest, sleep, wait, travel, fight | The button shows the time ("Take odd jobs · 4 h · about 20 coin"). Choosing it runs the world forward by exactly that long, as a time skip that stops for anything that needs you. |

- **The world waits for the player in adventure mode.** No time passes unless you choose something timed, or choose
  Wait.
  - "Advance a beat" and auto-advance become World-mode (designer) tools.
  - With the world waiting, a player can't sit idle and become a stand-in, so that rule only applies to logged-off
    characters.
- **Determinism.** Instant interactions go into the input log, each with its beat and its order within that beat, so a
  replay applies them identically. CPU characters keep the beat as it is today.
- **Walking within a town** costs real minutes, shown on the button: about 6 to 18 minutes, not 3 whole beats.

## 2. The town screen: find what you need

- **Places are grouped by purpose:**
  - Craft and trade: smithy, workshop, market.
  - Work.
  - Learn: trainers' hall.
  - Rest: inn, home.
  - Civic.
- **Open places come first in each group.** A closed place is greyed out with "opens 08:00" and has a button to wait
  until then.
- **A search box filters places, people and services as you type.** Typing "gear" finds "Improve gear → Smithy, Carys
  Hemford, 6 min walk".
- **"Where can I…?" quick links** for the common needs: improve gear, earn coin, sleep, train, heal. Each one says where
  to go, how far it is, and whether the place is open.
- **On a phone,** the groups fold and the search stays at the top.

## 3. The place screen: one list of what you can do here

Inside a place, the screen shows:
1. A header with the place's name, its hours and who's here.
2. A list of **things you can do here**, as verb buttons, each showing its cost and time:
   - "Improve gear (+0 → +1) · 100 coin · ready in about 3 h"
   - "Take odd jobs · 4 h · about 20 coin"
   - "Talk to Carys Hemford"
3. Actions you can't take yet stay in the list, greyed out with **why and what to do next**: "You have 10 of 100 coin.
   Earn it here: take odd jobs (4 h, about 20 coin)."
   - The next step is a button when it's possible.
   - Every refusal follows the same pattern: what's missing, then how to get it. The engine supplies both, so the page
     never guesses.

Actions that belong to a place (work, services, commissions) move out of the Actions window into that place. The
Actions window keeps only what you can do anywhere, such as extort.

## Build order

| Step | What | Who |
|---|---|---|
| T0 | Quick fixes: names in the goal bar instead of ids, a busy state ("Working at the smithy until 12:30"), no time controls before a character exists | Lumi, in progress |
| T1 | Engine: every action's refusal carries `missing` and `next_step`, every action carries its `duration` and `cost`, and services list their price | Thane |
| T2 | Mockups of the town and place screens in direction C, on the canvas | Lumi (Haiku), reviewed by Dracene |
| T3 | Engine: the instant and timed split, the world waiting in adventure mode, the input log with ordering inside a beat, walking time in minutes. Determinism digests checked; non-player digests must not move. | Thane |
| T4 | Build the town and place screens from the approved mockups | Lumi |
| T5 | Daryl replays the errand | Daryl |

## Decisions (Daryl, 2026-12-04)

1. **The world waits for the player in adventure mode.** Time moves only when the player chooses something timed, or
   Wait.
2. **Transactions are instant and free**: buy, sell, commission, collect and pay, like a shop counter.

T0 is done (Lumi): the goal bar shows names instead of ids and says when you're busy, and the time controls stay hidden
until a character exists.
