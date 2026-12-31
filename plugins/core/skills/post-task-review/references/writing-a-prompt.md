# How to write a product's prompt

For whoever writes or changes text that a product sends to a model. Nine rules. Each names the failure that
showed it, or says "asserted": then nobody has measured it for this page, and a count from your own product
outranks it. How such a text is read afterwards: [prompt-review.md](prompt-review.md).

1. **Each level of a scale shows something visible.** Write what stands in the item at each level, the middle
   ones too. "Good" beside "very good" are one level with two names. Ask for the words of the item that earned
   the score, and let no two criteria measure the same thing. (Asserted.)
2. **The governing rules stand first, and again last.** In a prompt joined from parts, look at where each part
   ends up: an older rule in a better place wins over a new one in the middle. Where the last part says the rule
   again, it says the same. (Asserted. This is for a prompt that the model gets whole; a skill's text can lose
   its end in a long session, so there the top alone counts.)
3. **A ban gives its reason and what to write instead.** A bare ban stops one wording and lets its neighbours
   through. (Asserted.)
4. **Examples come as a set: a wrong one, a right one and a borderline one, for each mode that the prompt
   serves.** With wrong ones alone the model finds the fault everywhere, and the examples of one mode pull the
   others along. An example that shows only the form says so beside it, and says that its content is not to be
   copied. Even then write it as text that your users may read word for word. (Asserted, but for the last: one
   team saw it by July 2026, on one model, with such a note beside the example.)
5. **The answer's form follows the code that reads it.** Take the names, the order and the allowed values from
   that code, and say what an empty answer looks like. A number that another field caps is asked for in the
   prompt and corrected in code. A length is asked for in the prompt and measured after parsing: as a limit in the
   answer's schema, one long sentence can fail the whole answer. (Asserted, but for the length. August 2026: an
   example was longer than the limit stated beside it, no tool noticed, and answers passed the limit too.)
6. **A line that needs an optional input opens with its condition.** "If a delivery date is given, check that
   ..." Without it, the model faults a correct answer or invents the value. Where the model itself works out the
   kind of item in the same call, the code cannot choose the text beforehand, so both branches stand in the
   prompt. (Asserted.)
7. **A tool's description agrees with the prompt on when to call it,** and whoever changes one reads the other.
   Where one reply of the tool stands for several refusals, list them all and write one instruction that is safe
   for each, or let the reply carry the reason. (Written down in June 2026: a plain "no" stood for four reasons, and
   the instruction was right for two of them.)
8. **A text that replaces the standing prompt for one answer brings along what it needs.** Look up at the
   provider which text replaces which. Such a text names the item it is about, carries the state that the
   conversation does not show, and never points at the prompt it replaced. A text that is added behind a standing
   prompt cancels that prompt's last order by name. (November 2026: such a text named neither the item it was
   about nor what was wanted, and the model went on with what was said before.)
9. **Where an answer is forced after every input, each state has a stated reply,** the finished ones too. "Say
   nothing" leaves the model no lawful answer, and it falls back on its habit. A ban for one state names the
   standing rules that fire at the same moment, and overrides them. (Written down in July 2026: the model
   went on dozens of times, in a few conversations that were over, although a rule told it to stop.)

Before the text goes out, also while it is a draft in a plan, run the sweep on it: a search of the whole prompt
for what still speaks of a behaviour that you took out or changed. Its four steps stand in
[full-review.md](full-review.md), under the heading that begins with "7c-extra". Then go through
[the checks of a product's prompt](review-checklist.md#7c-extra-checks-of-a-products-prompt).
