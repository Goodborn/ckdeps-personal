"""--demo: walk through the whole app with simulated work. Nothing is changed."""

import random
import time

from .runner import OK, SKIPPED, FAILED


def simulate(tasks):
    rng = random.Random(7)
    for i, t in enumerate(tasks):
        outcome = SKIPPED if i % 7 == 3 else FAILED if i == len(tasks) - 2 and len(tasks) > 5 else OK

        def run(ctx, t=t, outcome=outcome):
            for n in range(rng.randint(3, 9)):
                if ctx.cancel_event.is_set():
                    break
                ctx.say(f"[demo] {t.title}: step {n + 1}")
                time.sleep(0.12 + rng.random() * 0.2)
            msg = {OK: "Done (demo)", SKIPPED: "Already in place (demo)", FAILED: "Simulated failure (demo)"}[outcome]
            return outcome, msg

        t.run = run
