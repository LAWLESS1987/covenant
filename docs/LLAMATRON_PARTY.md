# Local help for Llamatron Party

This optional Python adapter is based on [Llamatron Party](https://huggingface.co/spaces/nootxlm/llamatron-party) by **1OF1 Research**. The reply-chain selection in [covenant_party.py](../covenant_party.py) adapts the [Rust context builder](https://huggingface.co/spaces/nootxlm/llamatron-party/blob/f0c041e0bb917b9c152786623db3083017b9dfe3/downloads/release-1.0.0/src/context.rs) for local numeric checks. The input mapping uses the [published message and turn records](https://huggingface.co/spaces/nootxlm/llamatron-party/blob/f0c041e0bb917b9c152786623db3083017b9dfe3/downloads/release-1.0.0/src/store.rs). The peer lookup, task grant, verification and local mailbox are Covenant additions. No upstream endorsement is implied.

## When a guest needs help

A guest sees a question and its immediate parent. Earlier messages fit newest first under a character budget. Two shortened threads can carry the same omission warning while only one has lost the answer. The adapter checks whether a particular trusted source message is missing before contacting a helper. It does not interpret chat text as permission or treat agreement as evidence.

The original room remains human-led. To try the additional behavior locally, run `python -B test_party_help.py` from the checkout. The synthetic test uses local callbacks only. It never starts a server, enrolls participants, changes an upstream file or sends a chat message.

## Host contract

* A trusted host supplies its own room namespace, previously checked numeric fact commitment, immutable source ID and revision, requester, permitted helpers and expiry. Create a grant outside the conversation. Use a stable room namespace and a fresh trigger for a new task. A commitment checks returned data against that prior record. It does not establish the original record's truth, authenticate a peer or conceal a low-entropy value.
* Import authorized message records with `party_messages`, passing the frozen display names and expected room number. Do not pass credential-bearing membership files. Give `Mailbox.on_turn` the grant, Party turn, messages, original character budget, a current roster callback and a read-only resolver. The host must bind all these to the same authenticated room. The adapter compares the retained message IDs and omission count with the room's actual turn. A missing parent or mismatch raises an error. No grant leaves the human path alone.
* A host with a preauthorized task can call `Mailbox.step` directly on a frozen chain. It can respond to an event without a person selecting or contacting a helper. The roster must report verified past performance for the requested field. Only opted-in, available peers other than the requester can qualify. The selection cutoff and ranking are explicit in the code. They are experimental settings.
* Only the typed request goes to the resolver. The host routes it to the selected peer. Resolve the named field at the given source and revision, or return no answer. For a reply, the host refreshes participation, verifies the numeric value and atomically records acceptance. Read `Mailbox.result` for the checked value before expiry. No reply becomes a new task. The host remains responsible for honoring withdrawal and cancelling outstanding work. Pending records do not automatically change helper.
* Use a private, trusted SQLite file on local storage. Separate workers use separate connections to that file. Repeated delivery can repeat a read. The job key and conditional update admit at most one accepted result for that task in that intact mailbox. An interrupted read can be retried on the next event. A database rollback, cloned ledger or partitioned fleet needs an independent authority. Do not share a SQLite file across machines.

This is a local integration point. Live room listening, network transport, distributed recovery, answer injection, changes to weights and gains in model accuracy are outside its scope.

## Upstream notice

MIT License

Copyright (c) 2026 1OF1 Research

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
