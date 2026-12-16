# P5b follow-ups (deferred review findings)

These come from the P5b task reviews and the final whole-branch review. The final fix wave did not take them. That wave fixed:
- the [C] dual labels;
- the note that the cruise LP is dual-degenerate;
- `make simplex` flagging solver disagreements and exiting non-zero on them;
- 100 optimal random LPs;
- dual feasibility in the cruise test;
- the run header;
- `eq=False` on `SimplexResult`.

The final reviewer triaged every item below as "leave"; none blocks a merge.

## If P9 shows the hand simplex's tableau or duals

- **Marginals can print as `-0.00`.** `simplex` returns −0.0 on some rows. Normalise them with `+ 0.0` before a French table prints them.
- **The hand simplex's duals on the cruise LP are not HiGHS's.** The LP is dual-degenerate, so per-row duals can differ between the two solvers by up to 1564.49 (`dep_0`, mistral_2025_03) (data-quality P5b entry). The P5 € per hour figures come from HiGHS. A page that shows the hand simplex's duals must say which solver they come from.

## Minor, any later phase

- **`simplex.py`:**
  - A Phase I that finds an "unbounded" direction on coefficients below `tol` raises `RuntimeError`. For example, `simplex([1.0], a_eq=[[6e-10],[6e-10]], b_eq=[1,1])`. No caller reaches it.
  - The drive-out loop reads `t` through aliasing and reassigns `tab.t` and `tab.basis` from outside `_Tableau`. A `drop_rows` method would decouple them.
  - The message for a non-finite 1-D `c` says only "got shape (n,)".
- **Test gaps:**
  - No unit test covers Dantzig's rule reaching an optimum. The final reviewer's probes did run it to the optimum on 1 500 random LPs and 4 cruise LPs.
  - Untested: the `max_pivots` `RuntimeError`, `a_ub` without `b_ub`, the "non borné" label, and the max-sense NaN path in `concordance_row`.
  - The random-LP loop's asserts carry no kind or iteration context. The seed is fixed, so a failure reproduces anyway.
  - The Beale test pins the cycle (0, 6), not the Série's x1…x6 entering sequence. The Task 2 run recorded the sequence.
  - `lp_matrices` row names are pinned only at `eq_names[0]` and `ub_names[-1]`. `list(schedule.marginals) == eq_names + ub_names` held on all four runs the reviewer probed.
- **`m2_lp.py`:** `lp_matrices` and `_solve` each assemble `matrix(...)`. `test_lp_matrices_reproduce_the_schedule` pins them together at 1e-9.
- **Scale:** the dense tableau takes about 0.56 s at 300×60 and about 10 s at 600×120. The cruise LP is 163×24 and solves in about 21 ms. This only matters if P7/P8 hand it much larger LPs.
- **The plan file** `2026-12-16-p5b-simplex.md` still describes a 70/15/15 random mix. The test and the docs use 100/15/15.
