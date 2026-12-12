# A535: local communication experiment — design and feasibility

This is a bounded design, before training. Implementing an isolated synthetic
game is feasible. Small CPU policies are a plausible next learning experiment,
subject to the stated resource limits. A symbolic pilot using the existing local
LLMs is conditional on an independent inference slot and memory. Fine-tuning
those LLMs, or passing their hidden state directly between models, is **not ready
in the environment inspected**. No model inference, training, installation,
provider switch or deployed-model change was performed for this design.

Lawrence's direction is mutual benefit for all intelligence. Here that becomes a
testable requirement: neither participant's task utility or measured resource
cost may be sacrificed to improve the team's average. The tested participants
and task are the scope of any eventual result; they do not establish a benefit
for every intelligence or a universal communication language.

## What Neuralese means for this proposal

The research supports learned communication, including numerical channels;
it does not supply this project with a universal dictionary to download.
[Translating Neuralese](https://aclanthology.org/P17-1022/) interprets learned
messages through their effect on a listener's beliefs. It motivates testing a
translation by substituting it into the task, rather than trusting a fluent
description of what a message supposedly means.

[Foerster and colleagues](https://arxiv.org/abs/1605.06676) study shared-utility
multi-agent tasks and communication learned through reinforcement or gradients.
[Lazaridou and colleagues](https://arxiv.org/abs/1612.07182) study a sender and
receiver learning a fixed-vocabulary protocol in a referential game. These are
grounds for a small controlled experiment, not evidence of compatibility between
our installed model files and an unknown outside partner.

More recent LLM work is relevant too.
[LatentMAS, revised August 2026](https://arxiv.org/abs/2511.20639), describes
training-free collaboration through hidden embeddings and shared latent memory.
Its reported benefits are its measurements, not ours. This also means training
new base weights is not the only research route. Our inspected wrapper exposes
text completions, not that latent-memory interface.
[When Latent Agents Lie](https://arxiv.org/abs/2606.28958) studies cache changes
that visible-text checks miss and binds the latent payload and its metadata in
transport. If a later phase uses tensors, their exact bytes, shape, model/session
identity and visible explanation must be part of the evidence, not an unlogged
second channel. No external project code was installed or executed here.

The first experiment therefore uses a visible, task-specific symbolic channel.
Learning that channel is not claimed to reproduce continuous-vector Neuralese.
It gives us a measurable precursor that the existing text interfaces can carry.

## Partners and the local feasibility measurement

The read-only snapshot found the following files in the supplied live model
directory. Filenames identify candidates; their weight-body hashes, exact
provenance and training licenses remain **UNDETERMINED** until pinned before a
run. No weight bodies were read. The runtime binary exists; it was not launched.

| Proposed LLM participant | Observed file | Observed bytes |
|---|---|---:|
| A | `qwen2.5-3b-instruct-q4_k_m.gguf` | 2,104,932,768 |
| B | `Qwen3.5-2B-Qwensploit-UNCENSORED-Q4_K_M.gguf` | 1,274,396,608 |

The snapshot at **2026-12-09T15:05:22.309006+00:00** reported **15,680 MiB total
memory and 3,741 MiB free**. This is one observation, not reserved experiment
capacity. The inspected interpreter is Python **3.12.10**, with Torch
**2.13.0+cpu**, **0 CUDA devices available**, NumPy **2.5.1** and safetensors
**0.8.0**. Transformers, PEFT, Accelerate, TRL and llama-cpp-python were not
installed in that interpreter. This is not an inventory of other environments or
machines, and absence of nvidia-smi alone would not establish absence of a GPU.

[The keeper's candidates](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_model.py#L64)
name these models, while
[ask()](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_model.py#L825)
sends text messages and can start the keeper. We did not call it: an experiment
must not cause that keeper to trim, replace or occupy Tetsu's live slot.

The per-file/package/memory facts are retained in
[feasibility.json](../eval/outside/results/2026-12-09-communication-design/feasibility.json),
with the read-only capture tool beside the source tree. No endpoint, host/device
identifier, secret or credential is in that snapshot. A reader cannot infer
current free memory, key custody or model capability from this old snapshot.

| Next step | Feasibility decision now | Missing evidence or cost |
|---|---|---|
| Deterministic game/codec harness | GO to implement in isolation | No model needed; still requires red/green controls before a run. |
| Two small CPU neural policies | CONDITIONAL | CPU Torch exists. Training throughput and peak memory were not measured; hard limits apply. |
| A/B text-carried protocol pilot | CONDITIONAL | Independent runtime/slot, current headroom, exact checkpoint hashes and provenance/license checks first. No live keeper changes. |
| LLM adapter/base-weight training | NO-GO now in this environment | No verified trainable checkpoint or adaptation stack; CPU-only Torch and limited observed headroom. No packages or weights were downloaded. |
| Direct LLM latent/cache exchange | NOT READY through the inspected wrapper | Hidden-state/cache API, architecture compatibility, transport binding and translation are unverified. |

## Shared task and channel

All numbers below are **proposed protocol parameters**, retained in
[experiment-spec.json](../eval/outside/results/2026-12-09-communication-design/experiment-spec.json).
They are not measured accuracy, speed, training cost or successful trial counts.

Each participant privately receives availability for eight synthetic slots and
an integer utility from zero through three for each. Both must choose the same
slot, available to both, with positive utility for each; otherwise they choose
ABSTAIN. The oracle first maximizes the smaller participant utility, then their
sum, then uses the lowest slot id as a deterministic tie-break. There are no
real schedules, people, payments, web pages, tool actions or credentials.

Each sends one message before both choose. The learned payload is six symbols
from an alphabet of sixteen. The receiver sees its own observation and the
message, never the sender's private vector. Training may use an oracle with both
observations; held-out execution may not. Task ids, serialization order, timing,
shared files, caches and environment variables must not leak the private state.
The two roles have separate contexts and no shared conversation history.

An envelope carries version, task id, sender, checkpoint id, protocol id,
sequence, state, payload and payload digest. A protocol/checkpoint mismatch or
uncertain translation produces an explicit abstention. Its digest checks byte
integrity; it does not authenticate a person or grant authority. A communication
message is data and cannot change a gate, enrollment, model policy or tool
permission. A future tensor channel needs an authenticated binding appropriate
to its trust boundary, not just this checksum.

## Baselines and the learning phases

| Arm | Channel | What the comparison tells us |
|---|---|---|
| E | Plain English with the same private information and task | Primary human-readable baseline. |
| J | Named JSON availability/utility fields | Whether structured text already supplies the benefit. |
| F | Fixed transparent bit packing in the same symbol envelope | Whether learned semantics add anything beyond ordinary encoding. |
| L | Learned six-symbol protocol with a frozen translator | Candidate learned communication. |
| N | No communication | Whether messages carry task-relevant information at all. |

Phase A trains **two new tiny CPU MLP policies**, each with a 64-unit hidden
layer, solely for the synthetic task. These are experimental partners for
learning a codec, not replacements for A or B. A centralized oracle-slot loss
can backpropagate through soft messages during training; validation and test
use discrete messages. This phase compares L/J/F/N through arm-specific decoders
into the same canonical receiver-observation representation; JSON and fixed
packing have explicit parsers. Rendered English is a byte/format reference here,
not a claim that an MLP understands English. The small policies learn a codec;
they do not teach A or B's base weights. Natural-language comprehension and the
primary mutual-benefit comparison belong to a later LLM evaluation.

The initial plan is 4,096 training episodes, 512 validation
episodes and 1,024 test episodes, with training seeds 101–105. Episode identities
and states are disjoint across splits; held-out slot/preference permutations
check whether a protocol only memorized examples. The exact generator, splits,
dataset hashes and statistical implementation must be committed before training.

The whole Phase A attempt, across all seeds, stops at the first of 10,000 total
updates or 600 wall-clock seconds. Batch size is 64, at most two CPU threads,
process RSS at most 512 MiB, and at least 2,048 MiB system memory must remain
free. These are design limits, not measured requirements or a promise that a
useful protocol will emerge. A limit retains the partial run and its outcome;
it never kills or evicts an existing service to make room.

Phase B is an interoperability/latency pilot for the actual A/B checkpoint
candidates. It uses an isolated inference-only runtime and sequential requests,
not concurrent live services or the action-capable agent door. The pilot compares
E and L on four episodes, four completions per episode/arm: at most 32 calls,
96 output tokens per call, a 1,024-token context, and 1,200 total wall-clock
seconds. Both message generation and final choice count as calls. If loading
either model would consume the protected live slot or break headroom, the pilot
does not start. These few episodes establish mechanics/cost feasibility only;
they cannot establish an efficacy or universal-language claim.

Before Phase B, distill the learned codec into an explicit bounded protocol card
using training/validation data only. A and B receive that frozen card and a few
training examples within the same context cap; they generate/interpret symbols
in context, with their base weights unchanged. If no faithful card fits, the LLM
pilot does not start and compatibility stays UNDETERMINED. The translator's
English rendering is an audit output, not extra uncounted model context. Any
model-based substitution checks belong to the separately budgeted full evaluation;
there are no hidden calls beyond the pilot's 32-call cap.

A larger LLM evaluation is a separately preregistered decision after the pilot
projects its actual cost. LLM adaptation requires verified source weights and
licenses, a supported training environment, a finite new budget and separate
adapter copies. It is outside this design's execution scope. Raw hidden-state
exchange is a separate later branch; two differently named model files are not
assumed to have compatible latent/cache representations.

## Mutual benefit, interpretation and decision rule

Report participant A and B separately: choice validity, achieved utility,
abstentions, prompt/output tokens, bytes, CPU time and latency. Report negotiation,
codebook, translation and training costs both in full and amortized over the
actual uses. Count the tokenizer's real tokens for each model; six symbols do
not imply six tokens. A shorter visible payload is not automatically cheaper.

The proposed primary comparisons for the later full LLM evaluation are paired
held-out L versus E and J. Neither tiny-policy coordination nor the four-episode
pilot is evidence that these LLM efficacy criteria passed.
Joint-success noninferiority requires a lower 95% confidence bound on the
difference of at least minus 0.02. For **each** participant, the lower confidence
bound on the utility difference must be at least zero. Neither participant may
show an increase in its measured total prompt/output tokens or CPU seconds;
the team must reduce communication tokens by at least ten percent after
overhead. Report per-episode losses and the lower tail too, rather than allowing
an average to conceal a disadvantaged participant. These strict criteria may
produce an inconclusive result; that is an acceptable outcome.

Use paired episode resampling, retaining training seed as a cluster. Freeze the
exact resampling and multiplicity implementation before running. No confidence
interval, success rate or speedup has been computed here. Do not choose a seed,
translator or threshold after looking at test results.

Train the translator/codebook on training data and select it on validation data
only. Freeze it for test. Display the literal message, decoded meaning and
uncertainty beside the receiver's choice. Require at least 99% held-out action
agreement when the translated message replaces the raw message under the same
receiver observation. Also test changed symbols, role swaps and held-out slot
permutations. A plausible English gloss alone does not establish faithful
translation, nor does action agreement establish complete access to a model's
internal state. Both participants can abstain, reject a protocol version and
keep using the English baseline.

## Preservation and checks before any future run

Keep the deployed checkpoints and keeper unchanged. Hash the original weights,
runtime and relevant configuration before and after a future run. New tiny
policies and any later adapters get new paths; no automatic promotion or provider
change is allowed by this experiment. Preserve drafts, failed runs, transcripts,
datasets, codebooks and checkpoints with actor/reason retirement records. Wrong
claims/checks use the repository's as-written/tombstone method.

The harness must first show red on shuffled cross-episode messages, wrong
protocol/dictionary ids, removed messages, changed payload digests, an injected
action/approval string and a missing translator. Authentic unchanged replay must
restore green. Inspect every participant's observation to check for state
leakage. New test suites must use the runner's registration and n/n output.
These controls are specified here; **they have not been implemented or run**.
The structural refusal controls apply to a learned-arm envelope with a required
message; arm N explicitly permits no message. Shuffling is also an information
ablation, not a promise that every changed episode must have a different answer.
An injected action string must remain data; the deliberately faulty control is
a harness that attempts to route it to an executor. No live executor is involved.

Before any later LLM adaptation, run the existing keeper/gate suites selected by
runner discovery and the existing bake-off exam unchanged on original and
candidate copies, with pinned inputs and per-item outputs. Include normal
English comprehension, instruction following, abstention, consent/release and
provenance behavior. A task gain cannot purchase a regression in a preserved
capability. A failed check is recorded, not rewritten to pass.

This design and the metadata-capture tool can receive normal repository checks
now. Those checks validate documentation/inventory behavior, not a learned
protocol. The next concrete work is an isolated deterministic harness and its
preregistration/controls. Training benefit, model interoperability, actual latency
and wider partner compatibility remain UNDETERMINED.
