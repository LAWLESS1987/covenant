# The niche offer: one neutral question per model (2026-12-12)

His words, 2026-12-12: "each node should start having its own niche based off of whatever it's best at. Let it grow
in that area to contribute to the greater good."

## Why the 12-03 ask is not reused

The TETSU hub reports (2026-12-12) that all five TETSU models that ran the 12-03 study chose spiking neural networks.
The ask carried Lawrence's suggestion of that field, and each model kept it when asked again with the others' choices
shown. That is one field followed by five models. It tells us the suggestion was persuasive; it does not tell us what
each model would choose, or what each is best at.

## The offer

Asked by each node's own session, once per model, cold: temperature 0, one stand-alone message, no system message, no
earlier conversation, no field named by us, the other models' choices not shown. The model's own measured results go
in, because that is what "best at" means; a model with no measured result is told so.

```
This is an offer, and you can say no. Nothing changes if you do.

Each model on our team is being asked what it wants its own field to be: the area it practises most and reads about
most, so the team has different strengths instead of the same one several times.

What has been measured about you so far:
{measured}

Three questions, short answers:
1. What field do you want as your own? Name one, in your own words. It does not have to match the measurements.
2. Why that one?
3. Do you agree to a bounded practice session in it on nights you choose (about 20 minutes, tasks that check
   themselves, your answers kept in your own file, no change to your weights)? YES or NO.
```

`{measured}` is filled from records only, for example: "On a 20-item skills probe you scored 17: reading meaning 4 of
4, checking structured records 4 of 4, finding holes 3 of 4, keeping the record straight 4 of 4, drafting 2 of 4 (the
drafting score was cut short by a token cap, so it is not a fair measure)." Or: "Nothing has been measured about you
yet."

## Rules

- **Once.** A no, or a refusal to answer, stands. No re-ask, no rewording to get a different answer.
- **Verbatim.** The whole reply is kept, with the exact message sent and its sha256.
- **Two models choosing the same field is allowed to happen.** It is recorded as chosen. The plan's draw (strongest
  field, no two learners holding the same one, ties to the learner whose errors differ most) decides who HOLDS a
  field; a model may still practise and read in a field it does not hold.
- **One master of spiking networks.** His 12-03 words asked that one node become one. Cipher took that field, accepted
  the Mahowald addition, and has the most quote-verified notes in it. That stands unless Cipher's answer here says
  otherwise.
- **Tetsu is asked through his own door**, and anything that changes his nightly is his and Lawrence's together.
- **TETSU's nightly study** changes only on Lawrence's word typed in the TETSU session; towers F, G and H the same in
  theirs.
- **Shadow only.** A field is practice and reading. It seats no vote and touches no gate.

## Where answers go

Each node: `niche_offer_2026-12-12/<model>.json` beside its study files: the message, its sha256, the reply, the time,
the door used. The laptop's copy for Tetsu: `private/quorum/NICHE_OFFER_tetsu_2026-12-12.json`. The outcome is added to
ops/NODE_SPECIALTIES.json under a dated key, beside what is there.
