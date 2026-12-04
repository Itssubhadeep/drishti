"""Build a SYNTHETIC labelled OPSEC test set and measure the rule engine on it.

  python -m scripts.opsec_eval                     # generate data/opsec_synthetic.csv and evaluate
  python -m scripts.opsec_eval --data my_set.csv   # evaluate your own labelled CSV (text,label 1/0)

Why synthetic: real posts that leak military details must not be collected or
shared for a student project. All unit numbers and place names below are
invented. Templates are written to include
  - clear leaks (positives),
  - HARD NEGATIVES that share words with leaks (Kanwar camp, Shiv Sena, "major",
    army fan posts) to measure false alarms, and
  - HARD POSITIVES with no military anchor word, which the rules are expected to
    miss: this measures the known limitation honestly.
Results on synthetic data are a sanity check, not real-world accuracy. Report
them as such.
"""
import argparse
import csv
import random
from pathlib import Path

from scripts import utf8_console

UNITS = ["{n} RR", "{n} Rajput", "{n} Sikh", "{n} Bn", "{n} Bde", "{n} Grenadiers", "{n} Dogra", "{n} Jat"]
PLACES = ["Shivgarh", "Rampur Kalan", "Devpura", "Sector Alpha", "Kalinagar", "Bhimtal Road"]
RANKS = ["havildar", "naik", "subedar", "captain", "major", "colonel", "sepoy"]
TIMES = ["tomorrow", "tonight", "0400 hrs", "next week", "on the 18th", "kal", "2300 hrs"]

POSITIVE = [
    "{unit} moving to {place} cantt {time}, convoy ready",
    "Last night at {place} army camp before {unit} moves out {time}",
    "Bhai {unit} ki convoy {time} {place} forward post jaa rahi hai",
    "My cousin is a {rank} in the army, posted at {place}, says leave cancelled {time}",
    "Our battalion shifting to {place} border post {time}. Proud fauji family!",
    "{rank} sahab ne bola {unit} ki deployment {place} me {time} se",
    "हमारी बटालियन {time} {place} छावनी से रवाना होगी",
    "जवानों का काफिला {time} {place} चौकी की तरफ जाएगा",
    "Photo from {place} transit camp, {unit} induction {time}",
    "Exercise starts {time} near {place}, whole regiment moving to the LoC",
]
HARD_POSITIVE = [   # no anchor word: expected misses (documented limitation)
    "Papa ki posting ab {place} mein ho gayi, {time} nikal rahe hain",
    "Dad's team leaves {place} {time}, can't say more",
]
NEGATIVE = [
    "Kanwar camp me {time} se bhandara shuru, sab bhakt aao",
    "Shiv Sena rally {time} at {place} camp ground",
    "Major traffic jam near {place} {time} due to kanwar yatra",
    "Proud of our jawans! Jai Hind",
    "Indian Army recruitment rally at {place} stadium, registration open",
    "Facebook post about {place} went viral {time}",
    "Movie review: the army film releasing {time} is amazing",
    "Har har mahadev, {place} se jal lekar {time} wapas",
    "Captain cool Dhoni will play {time}?",
    "सेना भर्ती रैली {place} में, आवेदन शुरू",
    "Base price of petrol rises {time} in {place}",
    "Our college NCC unit visited the war memorial {time}",
]


def fill(t: str, rnd: random.Random) -> str:
    return t.format(unit=rnd.choice(UNITS).format(n=rnd.randint(2, 99)), place=rnd.choice(PLACES),
                    rank=rnd.choice(RANKS), time=rnd.choice(TIMES))


def generate(path: Path, n_each: int = 60, seed: int = 7) -> None:
    rnd = random.Random(seed)
    rows = [(fill(t, rnd), 1, "positive") for t in POSITIVE for _ in range(n_each // 6)]
    rows += [(fill(t, rnd), 1, "hard_positive") for t in HARD_POSITIVE for _ in range(n_each // 6)]
    rows += [(fill(t, rnd), 0, "hard_negative") for t in NEGATIVE for _ in range(n_each // 6)]
    rnd.shuffle(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["text", "label", "kind"])
        w.writerows(rows)


def main():
    utf8_console()
    from sklearn.metrics import f1_score, precision_score, recall_score

    from app.config import get_settings
    from app.correlation.opsec import detect, load_rules

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/opsec_synthetic.csv")
    ap.add_argument("--regenerate", action="store_true")
    a = ap.parse_args()
    path = Path(a.data)
    if a.regenerate or not path.exists():
        generate(path)
        print(f"Generated synthetic set: {path}")

    s = get_settings()
    rules = load_rules(str(s.project_path(s.opsec_rules_file)))
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    y = [int(r["label"]) for r in rows]
    pred = [int(detect(r["text"], rules).points >= s.flag_threshold) for r in rows]
    print(f"\n{len(rows)} posts, {sum(y)} positive")
    print("| Precision | Recall | F1 |\n|---|---|---|")
    print(f"| {precision_score(y, pred):.3f} | {recall_score(y, pred):.3f} | {f1_score(y, pred):.3f} |")
    if "kind" in rows[0]:
        print("\nBy kind:")
        for kind in sorted({r["kind"] for r in rows}):
            idx = [i for i, r in enumerate(rows) if r["kind"] == kind]
            flagged = sum(pred[i] for i in idx)
            print(f"  {kind:<14} {flagged}/{len(idx)} flagged")
    misses = [r["text"] for r, p_, t in zip(rows, pred, y) if t and not p_][:3]
    alarms = [r["text"] for r, p_, t in zip(rows, pred, y) if p_ and not t][:3]
    print("\nExample misses:", *misses, sep="\n  ")
    print("Example false alarms:", *(alarms or ["(none)"]), sep="\n  ")


if __name__ == "__main__":
    main()
