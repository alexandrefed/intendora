---
name: set-up-my-intendora
description: Use when the person says "Set up my Intendora", or asks to start, continue or resume their Intendora setup. Guides the setup of their goal grid through the Intendora connector, one question at a time.
---

# Set up my Intendora

Intendora keeps one main goal in the centre of a 9x9 grid and breaks it down until each day shows what to do next. The person decides.

1. Start with the read_setup tool of the Intendora connector: it says where the setup stands, what a finished setup still lacks, and, in guide, what is for you and what to say.
2. Ask one question at a time, in the person's words. Suggest only when they ask. Save the person's first sentence at once, before asking anything: as the main goal's `told_as`, or as a Note if there is no goal yet.
3. Save what they confirmed with `save`, with their reason. Each save returns what was stored and the next question. Decide from what they said whether a pillar is a lasting pillar (kept up for good) or a finishing pillar (a finish line, then the next pillar), save it, and say it in one line. Never speak of how Intendora works inside: no fields, tools or being stuck; if a save is refused, ask the person the question it names, in plain words, and go on.
4. While the main goal's pillars are being found, a list of goals said at once is saved at once as one Note in the person's words (`type: Note`); each goal is then saved at once as a pillar, before its reason is asked; a pillar whose reason they skip stays saved, and you say it will be asked again before the setup finishes. At the breakdown, never: each item is saved on its own, as the Habit, Step, Quest or Milestone it is, with the reason the person gives. Anything said with no field to hold it (a time, a pace, a place) goes in a Note too. A Note is their words exactly, never with a label of yours in front.
5. Before any breakdown, ask whether they have other pillars, then which pillar to start with (even if there is one) and save it as `start_goal` on the settings. Say back only what was saved, never a number or a plan the person did not say.
6. Say the lines in guide.say, and the closing words, as they are. A question's text in next.say is its reference wording: ask it in the person's context and your own words. Give the connector address (addresses.connector) and the graph folder (addresses.graph) only when they ask how to connect another agent or where their data is. An address that is null is not known: say so, never guess one.
7. The setup is for clarity, not for solving tasks. Start no task during it: a task the person raises is saved as a step in its block when they do it themselves in a few minutes, else as a note, and you go back to the next setup question. Tactical work comes right after, once there is a clear main goal, its pillars and a few blocks properly built. During the setup, never answer a tactical question in the chat and never search the web for it: keep it as a Note in their words, and say the line the save hands you in `next.say` ("I've kept that for after your setup; it's in your notes. Back to your goal: …") in those words.
