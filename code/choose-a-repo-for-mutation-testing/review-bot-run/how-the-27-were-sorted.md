# The 27 changes that no unit test noticed, and what I decided about each

From mutmut 3.10.0 on `policy.py`, `gate.py` and `proof/cited_code.py` of [agentic-code-review-bot](https://github.com/seanreed1111/agentic-code-review-bot/tree/79c072691a0bd774cbe3a66b449240ca74111f2a). To see one, run `mutmut show` with `review_bot.` in front of its name.

## A real gap: 8, all caught by the new tests

| Mutants | What changes | Who would notice |
|---|---|---|
| `gate.x__with_real_lines__mutmut_20`, `22`, `23`, `25` | The line of a finding is no longer the cited one nearest to it | The reader: the comment is on the wrong line |
| `gate.x_check_verification__mutmut_16`, `17` | The two reasons for not counting an answer get mixed up | The reader: the report says that no line was cited when a wrong one was, or the other way round |
| `proof.cited_code.x__is_header__mutmut_4` | Crashes on most functions without a docstring, such as one that starts with an `if` | The finding loses its proof |
| `proof.cited_code.x__is_header__mutmut_5` | Crashes when a function starts with an `if`, and takes a call in first place for a docstring | The finding loses its proof |

## Only wording: 7

| Mutants | What changes |
|---|---|
| `gate.x_check_verification__mutmut_18` to `21` | The text of those two reasons. The new test happens to catch `19` and `21` |
| `policy.x_place__mutmut_56` to `58` | The text of a question to the reader |

## Makes no difference: 9

| Mutants | Why no test can tell |
|---|---|
| `gate.x__merge__mutmut_29`, `30`, `31`, `35`, `36` | The line of a confirmed finding is always part of its evidence, and the next line of code checks all the evidence. So this check never decides anything |
| `proof.cited_code.x_find_symbol__mutmut_2` | The start value is always replaced before it is used |
| `proof.cited_code.x__last_line__mutmut_2`, `4`, `15` | The fallback is for an empty list, and the list always holds at least the node itself |

## Too small to matter: 3

| Mutants | When it shows |
|---|---|
| `proof.cited_code.x_parse__mutmut_7` | A file of exactly 1,000,000 characters |
| `proof.cited_code.x_whole_file__mutmut_10`, `x__last_line__mutmut_13` | A file without code, or with code on line 1 only |
