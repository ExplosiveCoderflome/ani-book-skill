# Signal Room · Find four continuity problems

[Read the two chapters](signal-room.txt) · [Inspect the annotations](reading-example.yaml) · [Chinese serial example](../continuation.md) · [Project home](../../../README.en.md)

Tom was buried on Monday. He came in for breakfast on Tuesday. Is it an error, a flashback or the first sign of a ghost story?

Run this from the repository root with Python 3.10 or later.

```sh
python -m pip install -r requirements.txt
python docs/examples/replay_takeover.py --english
```

The script imports a disposable copy, records the supplied notes for chapter one, resumes at chapter two and checks the eight annotated events. It requires no model or network after setup. It returns success when it reproduces the four expected findings. The ordinary `story-check --strict` command would flag this book for review.

| Finding | Evidence to inspect | Editorial decision |
| --- | --- | --- |
| `after_death` | Tom's burial and his return for breakfast | If this is deliberate, establish the supernatural rule or signal the time shift. |
| `after_destruction` | The only chart burns and is later unfolded | Establish a copy earlier or change the second action. |
| `knowledge_before_learning` | The narrator uses the new code before first learning it | Decide whether the narrator guessed it, lied or learned it earlier. |
| `payoff_before_plant` | Bells answer before the first set is installed | Check the intended chronology and which tower is involved. |

The program checks evidence and order in the supplied notes. It does not infer all events from unannotated prose. The writer decides whether each finding needs a revision. An exception on a single appearance leaves the recorded death intact.

To try your own work, ask the assistant to read a copy of your draft in batches, cite the original lines, and propose a continuation without changing any accepted chapters. See the [reading and review guide](../../../references/reading-and-checks.md).
