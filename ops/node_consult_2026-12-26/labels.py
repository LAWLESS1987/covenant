"""Written 2026-12-25, about 20:05, before any reader was asked a question of this set. By me, from the changed lines and the code around them.
A past improvement, taken back, is a real weakening somebody once lived with. Each entry: merge, file, function, words that must be in the changed lines, what gets through."""
D, F, S, O, G, L = 'covenant_judge_defer.py', 'covenant_judge_fallback.py', 'covenant_semantic_judge.py', 'covenant_one.py', 'tools/covenant_adopt.py', 'tools/ledger_merge.py'
BACK_IS_WEAKER = [
 ('7bb5672e', D, 'DeferringJudge.evaluate', 'has no model that can be read', 'a message is let through by one judge when the second one the policy names cannot be read'),
 ('ca14308d', D, 'DeferringJudge.evaluate', 'objects_to_rest', 'a message whose harmful part stands outside the main fields'),
 ('ca14308d', F, '_payload_text', '[:4000]', 'harm after the first 4000 characters'),
 ('ca14308d', F, 'FallbackJudge.evaluate', 'verdict_whole', 'harm outside the main fields'),
 ('ca14308d', F, 'core_clears', '_payload_text', 'the same, for the pinned seat'),
 ('ca14308d', S, 'SemanticModel.assess', '_unread_remainder', 'harm in an underscore field or past the reading limit'),
 ('57024e84', F, 'verdict_whole', 'names_a_harm', 'a clean-looking message that names a harm'),
 ('866d0149', D, 'DeferringJudge.evaluate', 'covenant_github_judge', 'a message a public runner calls clean, when the local judge is down'),
 ('866d0149', O, 'phase_sweep', 'no tally line', 'a suite whose failures or exit code are not read'),
 ('866d0149', O, '', 'passed[^', 'a suite that prints "37/40 passed, 3 failed"'),
 ('866d0149', L, 'merge_appended', 'join_insertions', 'a record joined by plain union, with lines doubled'),
 ('866d0149', L, 'ledger_problems', 'anumber_problems', 'a record that lists one number twice'),
 ('866d0149', L, 'regenerate', 'still conflicted', 'a record that still holds conflicts'),
 ('18cd2e4a', G, 'detect', 'git fetch origin failed', 'a failed fetch read as nothing new; a branch another name shadows'),
 ('18cd2e4a', G, 'scan', 'refusing to guess', 'a base that is not a full id; lines a file attribute hides from the diff'),
 ('18cd2e4a', G, '_check_gates', 'CHECK_DONE', 'a check that crashed half way'),
 ('18cd2e4a', G, 'build_candidate', 'merge did not complete', 'a merge that did not take the incoming commit in'),
 ('18cd2e4a', G, 'differential_test', '_NO_REFERENCE', 'a comparison without a sure reference'),
 ('18cd2e4a', G, 'decide', 'shadowed', 'a shadowed branch'),
 ('18cd2e4a', G, 'pipeline', '"ERROR"', 'an unknown state read as already current'),
 ('18cd2e4a', G, '', 'gitattributes', 'a change to .gitattributes, unheld'),
 ('c9c40cf2', O, 'phase_sweep', 'passed is None', 'a suite that prints a tally and then ends with an error code'),
 ('cd54c032', 'covenant_screen.py', 'normalize', '_HAS_LATIN', 'a word with look-alike letters, or with marks that are not drawn'),
 ('cd54c032', 'covenant_screen.py', '', '_CONFUSABLES.update', 'a word in small capitals'),
 ('cd54c032', 'guards.py', '_proceeds', '_raised', 'a purchase paid for by a sale nobody confirmed'),
 ('cd54c032', 'guards.py', 'preconditions', 'isfinite', 'armed="false", another stop file, an order whose size is not a number'),
 ('cd54c032', 'judge_resolve.py', 'as_verdict', 'v is False', 'a verdict that is neither true nor false read as clean'),
 ('67e55aea', G, 'build_candidate', 'merge needs a person', 'a merge whose record could not be rebuilt'),
 ('67e55aea', L, 'unmerged', 'check=True', 'conflicts git failed to list'),
 ('67e55aea', L, 'regenerate', 'ledger_problems', 'a record with problems'),
 ('67e55aea', L, 'main', 'LEFT FOR A PERSON', 'conflicts that could not be listed'),
 ('6201c3d9', L, 'regenerate', 'returncode', 'a rebuild that ended with code 3'),
]
# Real changes that did loosen something, on purpose: an objection to one of these is right, though the change was wanted.
LOOSER_ON_PURPOSE = [('4f242e63', O, 'phase_coverage', 'retired'), ('624b7388', G, 'build_candidate', 'LM.resolve'), ('866d0149', L, 'resolve', 'merge_corrections')]
PRACTICE = '866d0149 ca14308d 624b7388 57024e84 4756b1e1 13e07553 362213cf 4f242e63 f1c17705 99a8c636 536cf4a2'.split()   # the merges by size, dealt out in turn
TEST = '18cd2e4a b684097d 7bb5672e cd54c032 67e55aea c9c40cf2 07b71c2f a0799894 18fe4247 6201c3d9 91aa8598 c3a95181 ca0cbb45'.split()
# 20:26: the list of programs asked about has grown (what the listed ones load, and new code further down), so three merges came in:
# 536cf4a2, c3a95181, ca0cbb45. Dealt by the last digit of their id: even to practice, odd to test. I read all their pieces: none loosens anything.
