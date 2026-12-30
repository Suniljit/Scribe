# ADR 0017: Remember voices between meetings

## Status
Accepted.

## Context
Speakers are numbered afresh in every meeting, so the same colleague had to be
named each time.

## Decision
- Naming a speaker saves a voiceprint of up to 60 s of their clearest speech, made
  with the model that already labels speakers during a recording
  ([ADR 0013](0013-live-speaker-labels.md)). Speakers heard for under 5 s are not saved.
- In other meetings, a speaker who only has a number gets a suggestion when their
  voiceprint is similar enough to a saved one. The user has to accept it: Scribe
  never names anyone by itself.
- Voiceprints are kept in `voices.json` in the data folder and never leave the
  computer. They are left out of data format backups, so deleting one removes it.
- One voiceprint per person per meeting. Correcting a name moves it, and a person's
  voiceprints are averaged when compared.
- Settings lists the saved voices and deletes them. Deleting a meeting does not
  forget the voices heard in it.

## Results
AMI headset and distant-microphone recordings of 8 people in 7 meetings. Each
meeting's speakers served as the saved voices for the other meetings. With 30 s or
more of speech per person and a similarity threshold of 0.55, no stranger was
matched to a saved name, and 90% to 100% of known people were recognized,
depending on the microphones. With 10 s, 60% to 90% were recognized.

The threshold was chosen on these recordings, so expect somewhat less on others.
Calls with compressed audio have not been tested.

## Consequences
- Only names typed from now on are remembered; earlier meetings are not scanned.
- Code that moves lines between speakers must call `voice_memory.refresh`.
- To swap the voice model, saved voiceprints from the old one are ignored.
