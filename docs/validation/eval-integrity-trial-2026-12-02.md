# eval-integrity trial on the GenCAD headline — 2026-12-02

**Status:** done (trial run); keep-vs-delete decision open (Sumanth)
**Last verified:** 2026-12-02

Inputs given to the skill: `docs/validation/gencad_eval.md`, `notebooks/gencad_baseline.ipynb`,
`notebooks/gencad_train_qwen.ipynb`, `docs/validation/gencad_stop_rules.md` (the record of MecAgent
metric `dc94ef8cce16a7d45da9767fab42c0625ec10cb1`). The MecAgent repo is not on this machine
(no clone; HF cache holds no GenCAD data), so the metric source was not re-read. Every check
below uses the committed result files in `docs/validation/gencad/`, recomputed with a short
script on 2026-12-02. No network, no GPU, no dataset access.

**Claim tested:** Qwen2.5-VL-3B QLoRA (6k train rows, 1 epoch) reaches VSR 88/100 and mean IoU
0.256 on `hundred_subset`, versus 0/100 untuned and 1/100 one-shot, using MecAgent's metric.

## Verdict (skill output): INCONCLUSIVE

Reason: the ground truth is external and the split is the dataset authors' (good), but three
provenance items that decide independence are not recorded, and the 100/100 variant is tuned on
the eval rows.

## Findings, each checked against the source

### F1. No train/test overlap check is recorded — CONFIRMED (absence)
- Evidence: `gencad_train_qwen.ipynb` cell 4 samples 6,000 of the 147,289 `train` rows by seeded
  shuffle. Neither notebook nor the eval doc checks for duplicate or near-duplicate programs or
  images between that subset (or all of `train`) and `hundred_subset`. grep for
  `duplicate|dedup|overlap|leak|contaminat` in the eval, stop-rule and example docs finds only
  voxel-overlap uses.
- My check: confirmed absence by grep and notebook read. I could not test for overlap itself
  (dataset not available offline). So this is a missing check, not a found leak.
- **Result 2026-12-02 (overlap check run):** 37 of 100 eval programs occur verbatim in `train`
  (`scripts/gencad_overlap_check.py`; train itself repeats programs 38,791 times). Matched vs
  unmatched scores are close (VSR 0.84 vs 0.90; IoU 0.260 vs 0.253), so no sign of inflation.
  Exact 6k subset still unknown. Details in `gencad_eval.md` Limits.
- Impact: IoU 1.0 on idx 400 (plate) and idx 2440 (disc) are simple parts that a model could have
  memorised from a duplicate. The headline gain over baselines is the claim most exposed.
- Minimal fix: hash the reference programs (normalised) of the 6,000 training rows and the 100
  eval rows; report exact-match count. Needs the dataset, one CPU run.
- Residual: near-duplicates by geometry need a looser test.

### F2. Post-hoc rule tuned on the eval rows, shown as a headline row — PARTLY RECORDED
- Evidence: the summary table lists "QLoRA + stop rule R1 … 1.00 (100/100)" next to the
  untuned rows. R1 was designed after seeing the 12 failures on these same 100 rows
  (`gencad_stop_rules.md`, "offline on saved outputs").
- My check: the stop-rule doc does say R3 is "an eval-set sensitivity sweep, never a headline"
  and the eval doc says "offline". But no sentence in the summary table says R1 was fitted on the
  eval rows. The recovered 12 parts average IoU 0.038, so the honest quality number barely moved
  (0.225 → 0.230), which the doc states.
- Impact: 1.00 VSR is a ceiling on known failures, not an expected out-of-sample rate.
- Fix: one footnote under the summary table; or a fresh 100 non-subset rows.

### F3. Eval-row information used to set generation budget and one-shot example — NEW, minor
- Evidence: baseline notebook cell 3: `MAX_NEW = 1.2 × p95` of the **eval rows' reference token
  lengths** (1825); the one-shot example is chosen as the train row closest to the **eval set's
  median** length.
- My check: confirmed in code. The doc states the 1.2×p95 rule and the example rule, but not that
  they read the reference answers of the test rows. All 12 failures end at this cap
  (raw outputs 2,625–3,346 chars, all `'(' was never closed`, checked), so the budget directly
  decides VSR 88 vs. a different number.
- Impact: small. Uses lengths only, no content, and the cap is applied equally to all arms.
  A deployment would not know the reference length.
- Fix: state it in Setup; or set the cap from train-row lengths (the training cell already uses
  1500 tokens, about p95 of train).

### F4. Single run, n = 100, no uncertainty — NEW
- Evidence: one greedy run, one seed, one training run; no interval anywhere in the doc.
- My check: bootstrap over the 100 rows from `scores_qwen25vl3b_qlora.json`, 5,000 resamples:
  VSR 95 % CI 0.81–0.94; mean IoU (invalid = 0) 0.166–0.291. Baseline gap (0/100, 1/100) is far
  outside this, so the ranking claim survives. The "0.256 vs 0.230" and the per-bucket rows
  (n = 12, 13, 18) are within noise.
- Impact: ranking vs baselines holds; fine comparisons (shell vs filled by bucket, Gemma later)
  need intervals.
- Fix: add the CI to the summary; for Gemma run report paired differences.

### F5. Doc table error found by recomputation — NEW, real
- Evidence: doc row "4–8 sketches, n = 13: VSR 0.69, mean IoU 0.10". From `per_row_analysis.json`:
  10 of 13 valid = **VSR 0.77**; mean IoU over valid = **0.091** (0.070 with invalid = 0).
  Rows 1, 2, 3 reproduce exactly (57/1.00/0.312, 18/0.78/0.199, 12/0.58/0.147).
- Impact: "Accuracy falls with part complexity" holds for IoU (0.312 → 0.199 → 0.147 → 0.091) but
  not for VSR, which rises again at 4–8 (0.58 → 0.77). The doc currently shows a table that
  reads monotone for neither or both depending on the typo.
- Fix: correct the cell and word the claim as "IoU falls". Not edited here: night run touches
  only this report and the backlog; fix is for a day session.

### Not fired (checked, true)
Headline numbers reproduce: VSR 88/100, mean 0.2558, median 0.0473, 50 below 0.1, 22 ≥ 0.5,
10 ≥ 0.8, 6 ≥ 0.95; one-shot 1/100, IoU(invalid = 0) 0.00027. Metric pin: the Colab notebook
clones MecAgent at moving HEAD (cell 1), but `gencad_stop_rules.md` re-scored all 100 rows under
`dc94ef8` and matched (max IoU difference 3.3e-4) — covered. Untuned 0/100 is acknowledged as a
format effect and the one-shot control was added. Scorer-label coupling: scorer is MecAgent's,
not the author's; the author's filled-voxel variant is labelled as secondary.

## Trial assessment (input for the keep/delete decision)

The backlog rule: keep if it finds at least one unrecorded real gap or passes with traceable
checks. Of five findings, F5 (wrong table cell) and F3 (eval-row-derived settings) are unrecorded
and real; F1 is a real missing check; F2 and F4 partly restate the doc. F5 did not come from the
skill: it came from my recomputation. The skill found the structure (F1–F4) but cannot
recompute, so by its own rules it would not have caught F5. Mixed evidence; one honest reading is
that the checklist is cheap and fired useful questions, with the recomputation doing the real work.
**Decision left to Sumanth.**
