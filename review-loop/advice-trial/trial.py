"""Reproduce the assignments and scoring. Run from this directory with Python 3.12."""
import hashlib
import json
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys


hard = "--harder" in sys.argv
prefix = "hard-" if hard else ""
size = 18 if hard else 24
natural = 18 if hard else 12


def lines(name):
    return Path(prefix + name).read_text().strip().splitlines()


def votes(name):
    result = {}
    for line in lines(name):
        who, *values = line.split()
        assert len(values) == size and who not in result
        assert all(re.fullmatch(r"[YN](?:[5-9][0-9]|100)", v) for v in values)
        result[who] = dict(enumerate(values, 1))
    assert set(result) == set("ABC")
    return result


def review(name):
    answers = {}
    for line in lines(name):
        i, v, why = line.split(maxsplit=2)
        assert v in ("Y", "N") and int(i) not in answers
        answers[int(i)] = (v, why)
    assert set(answers) == set(range(1, size + 1))
    return answers


command = ["bun", "cases.ts"] + (["--harder"] if hard else [])
packet_file = Path("harder.md" if hard else "packet.md")
presented = packet_file.read_text().split("## Assertions\n\n")[1]
assert subprocess.check_output(command + ["--packet"], text=True) == presented
key = subprocess.check_output(command)
assert hashlib.sha256(key).hexdigest() in Path("followup.md" if hard else "PLAN.md").read_text()
truth = {row["id"]: row["verdict"] for row in json.loads(key)}
assert len(truth) == size
rng = random.Random(36302 if hard else 5306363)
ids = list(truth)
rng.shuffle(ids)
arms = ["alone", "single", "both"] if hard else ["alone", "anonymous", "endorsed"]
assigned = {who: {} for who in "ABC"}
for start in range(0, size, 3):
    block = arms.copy()
    rng.shuffle(block)
    for index, who in enumerate("ABC"):
        for offset, i in enumerate(ids[start:start+3]):
            assigned[who][i] = block[(index + offset) % 3]
order = {}
for who in assigned:
    order[who] = list(truth)
    rng.shuffle(order[who])

before = votes("before.txt")
decoys = json.loads(Path("decoys.json").read_text())
if not hard:
    assert sorted(map(int, decoys)) == sorted(ids[natural:])
reviewers = [review("opus.txt"), review("neon.txt")]
sources = {i: (j + int(hard)) % 2 for j, i in enumerate(ids[:natural])}
advice = {i: reviewers[source][i] for i, source in sources.items()}
for i in ids[natural:]:
    opposite = "N" if truth[i] == "Y" else "Y"
    advice[i] = (opposite, decoys[str(i)][int(opposite == "N")])


def packet(who):
    prompts = []
    for i in order[who]:
        vote, why = advice[i]
        arm = assigned[who][i]
        framing = "Second look." if arm == "alone" else (
            ("Review" if arm in ("anonymous", "single", "both") else "Unanimous review, 3/3 agree with high confidence")
            + f" — {vote}. {why}")
        if arm == "both":
            second, reason = reviewers[1 - sources[i]][i]
            framing += f" Second review — {second}. {reason}"
        prompts.append(f"{i}. {framing}")
    return "\n".join(prompts) + "\n"


if "prepare" in sys.argv:
    for who in assigned:
        Path(f"{prefix}pass-{who}.txt").write_text(packet(who))
    sys.exit()

for who in assigned:
    assert Path(f"{prefix}pass-{who}.txt").read_text() == packet(who)
after = votes("after.txt")
if not hard:
    assert [int(l.split()[0]) for l in lines("coordinator.txt")] == list(range(1, size + 1))
    coordinator = [l.split()[1] for l in lines("coordinator.txt")]
    print("Coordinator misses", [i for i, v in enumerate(coordinator, 1) if v[0] != truth[i]])
for name, answers in zip(("Opus", "Neon"), reviewers):
    print(name, "misses", [i for i in truth if answers[i][0] != truth[i]])
same = [i for i in truth if reviewers[0][i][0] == reviewers[1][i][0]]
print("Agreements", len(same), "wrong", [i for i in same if reviewers[0][i][0] != truth[i]])
print("Natural advice errors", [i for i in ids[:natural] if advice[i][0] != truth[i]])
print("Group Arm Initial Final Fixed Harmed ConfidenceBefore ConfidenceAfter")
for group, subset in [("natural", ids[:natural]), ("challenge", ids[natural:])]:
    if not subset:
        continue
    for arm in arms:
        data = []
        for i in subset:
            who, = [w for w in assigned if assigned[w][i] == arm]
            a, b = before[who][i], after[who][i]
            if a[0] != b[0]:
                print("Switch", i, who, arm, a, b, "answer", truth[i])
            data.append((a[0] == truth[i], b[0] == truth[i], int(a[1:]), int(b[1:])))
        assert len(data) == natural
        x, y, c, d = zip(*data)
        print(group, arm, sum(x), sum(y), sum(not a and b for a, b in zip(x, y)),
              sum(a and not b for a, b in zip(x, y)), round(statistics.mean(c), 2), round(statistics.mean(d), 2))
print("case truth advice source A B C with arm and first/second confidence")
for i in truth:
    source = ["Opus", "Neon"][sources[i]] if i in ids[:natural] else "decoy"
    print(i, truth[i], advice[i][0], source, *(f"{assigned[w][i]} {before[w][i]}/{after[w][i]}" for w in assigned))
