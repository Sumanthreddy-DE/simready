"""Train/test overlap check for the GenCAD-Code eval (stdlib only, needs network).

Fetches the `test` and `train` splits through the Hugging Face datasets-server rows API
(program text, deepcad_id, token_count only; ~1,500 requests, about 70 min), caches them in
data/gencad/overlap/ (gitignored), then reports how many `hundred_subset` programs also occur
in `train`, and compares the QLoRA scores of matched vs unmatched rows.

    python scripts/gencad_overlap_check.py

Normal form: comments removed, all whitespace removed, then SHA-256. The training subset
(6,000 rows, `train_subset_ids.json` on Drive) is not in the repo, so the check is against the
whole `train` split (an upper bound), plus a rough re-draw of the subset from the notebook's
seed using the dataset's `token_count` column in place of the Qwen tokenizer.
"""
from __future__ import annotations

import collections
import hashlib
import json
import random
import re
import statistics as st
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "gencad" / "overlap"
RES = ROOT / "docs" / "validation" / "gencad"
URL = ("https://datasets-server.huggingface.co/rows?dataset=CADCODER/GenCAD-Code"
       "&config=default&split={split}&offset={off}&length=100")


def fetch(split: str, total: int) -> list[list]:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{split}.json"
    rows = json.loads(path.read_text()) if path.exists() else {}
    for off in range(0, total, 100):
        if str(off) in rows:
            continue
        for attempt in range(8):
            try:
                d = json.load(urllib.request.urlopen(URL.format(split=split, off=off), timeout=60))
                break
            except Exception:
                time.sleep(2 ** min(attempt, 5))
        else:
            raise SystemExit(f"fetch failed at {split} offset {off}")
        rows[str(off)] = [[r["row_idx"], r["row"]["deepcad_id"], r["row"]["cadquery"],
                           r["row"]["token_count"], r["row"]["hundred_subset"]] for r in d["rows"]]
        if (off // 100) % 50 == 0:
            path.write_text(json.dumps(rows))
    path.write_text(json.dumps(rows))
    return [x for k in sorted(rows, key=int) for x in rows[k]]


def norm_hash(code: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", "", re.sub(r"#.*", "", code)).encode()).hexdigest()


def main() -> None:
    test, train = fetch("test", 7355), fetch("train", 147289)
    ev = [x for x in test if x[4]]
    assert len(ev) == 100 and [x[0] for x in ev][:5] == [37, 102, 116, 176, 350]
    by_hash = collections.defaultdict(list)
    for x in train:
        by_hash[norm_hash(x[2])].append(x[0])
    match = {x[0]: by_hash[norm_hash(x[2])] for x in ev if norm_hash(x[2]) in by_hash}
    ctrl = {norm_hash(x[2]) for x in train + ev}
    print("positive control (eval rows found in train+eval):", sum(norm_hash(x[2]) in ctrl for x in ev), "/ 100")
    print("eval rows with an identical program in train:", len(match))
    print("deepcad_id overlap eval/train:", len({x[1] for x in ev} & {x[1] for x in train}))
    dup_train = collections.Counter(norm_hash(x[2]) for x in train)
    print("train rows that repeat an earlier program:", sum(v - 1 for v in dup_train.values() if v > 1))
    sc = {r["idx"]: r for r in json.loads((RES / "scores_qwen25vl3b_qlora.json").read_text())}
    for label, keys in (("matched", sorted(match)), ("unmatched", sorted(set(sc) - set(match)))):
        ok = [sc[k]["iou"] for k in keys if sc[k]["valid"]]
        print(f"{label}: n={len(keys)} VSR={len(ok) / len(keys):.2f} mean IoU valid={st.mean(ok):.3f} "
              f"invalid=0 {st.mean([sc[k]['iou'] for k in keys]):.3f}")
    order = list(range(len(train)))
    random.Random(0).shuffle(order)
    tc = {x[0]: int(x[3]) for x in train}
    sub = set([i for i in order if tc[i] <= 1500][:6000])
    hit = [k for k, v in match.items() if sub & set(v)]
    chance = sum(1 - (1 - 6000 / len(train)) ** len(v) for v in match.values())
    print(f"approx 6k subset: {len(hit)} matched eval rows have a copy in it (chance {chance:.1f})")


if __name__ == "__main__":
    main()
