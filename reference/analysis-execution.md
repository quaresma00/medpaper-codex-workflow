# Executed results and targeted reproduction

## Shared clinical cutoffs

Use `interval_rules` inside `01_protocol/analysis_contract.json` when several
implementations apply an interval. Omit it when no such interval is used. Each row has
a unique id, lower and/or upper, a boolean lower_closed or upper_closed for every bound,
a positive step in the measured unit, missing (true, false or null) and outputs listing
the actual consuming `03_analysis/results/*.json` files. Base step on the finest
available measurement, not the printed rounding. Use one rule per precision if needed.

The real Python and R producers read that same contract with their other inputs.
Call `boundary_probes(rule, classify)` from tools/analysis/results.py or results.R
with the very same scalar function used for classification, returning a boolean or
missing value. Include its rows in the result payload as `boundary_probes[rule_id]`.
Use the managed writer with the contract in inputs. S05 and readiness compare each
consumer's actual output at every cutoff, one step below and above, and missing.
Check the whole applicable population separately when implementations also differ in
eligibility, preprocessing or unit conversion. Boundary probes alone cannot establish
overall equivalence. A documented change of definition requires affected analyses to
be recomputed before acceptance.

Read at S05/S06 and when a scientific revision changes a result producer. Keep this
infrastructure backstage; it is not a manuscript section or a reason to refit for labels.

## One producer, real execution

New/revised producers use `tools/analysis/results.py::write_results` or
`tools/analysis/results.R::medpaper_write_results`. Declare every actual input/config/helper
by project-relative path; use the complete acquired data, not a test subset. Set the seed
before stochastic work and pass that same seed. Persist full-precision findings separately
from the writer's observed `environment`. Do not hand-write, repair, or backfill receipts.
Existing result schemas remain usable; wrap the actual producer, not a new metadata-only script.
Legacy unreceipted results are explicitly not claimed to have been reproduced.
New `wf init` projects require executed receipts before writing; deleting a receipt is
not a migration mechanism. Existing studies retain their compatibility state.

Run a single producer from the project directory:

```powershell
.\.venv\Scripts\python.exe tools/analysis/reproduce.py run --script 03_analysis/code/primary.py
# The same command accepts a real primary.R; it binds Python for streaming hashes.
.\.venv\Scripts\python.exe tools/analysis/reproduce.py replay --output 03_analysis/results/primary.json
.\.venv\Scripts\python.exe tools/analysis/reproduce.py check
```

Python imports `from analysis.results import set_seed, write_results` through the managed
runner. `write_results("primary.json", result_object, seed=37, inputs=[...])` runs at the
end of the actual scientific producer. R sources the helper through `MEDPAPER_ROOT`, sets
`set.seed(37)` before analysis, and calls `medpaper_write_results` with the same arguments.
For R arrays of length one use `I(...)` when the schema needs an array, not a scalar.
The managed R runner activates an existing project `renv/activate.R`, or the workspace's
when that is where its environment lives, before executing the actual producer. It suppresses
unrelated user/site startup files and preserves the producer's real `--file` identity. A
lockfile without activation or failed activation stops execution, rather than using global
packages. The receipt binds activation/lockfile hashes; a change invalidates affected R
evidence. Replay uses the original environment in place, not a copied R library or a fresh
installation in every sandbox. Restore the selected environment separately when missing;
do not silently install/upgrade the full medical package catalogue. Missing values are explicit JSON null;
never round statistics for storage or silently discard missing observations.

The controlled startup is deliberate: R's `--vanilla` disables user profiles, including
an activation placed in one. The runner instead permits only its task-owned profile when
renv is selected, while disabling unrelated startup files. See the official
[R startup options](https://stat.ethz.ch/R-manual/R-devel/library/base/html/Startup.html).

## Reuse without redoing the whole study

Read the data/replay sections of `reference/data-and-review-isolation.md`. Register existing
authorized originals once with `data_sources.py` and declare `data:` inputs in Python/R;
they are read in place without data copying or writable hard links. Replay copies only
complete declared LOCAL inputs and one producer, under its explicit 200 MiB copy budget,
into a task-owned project-local sandbox. It executes that producer and compares actual output values, counts, seeds and
environment exactly. It ignores only the receipt's write time, not scientific timestamps.
It retains matched replay evidence under `.wf/`, not in the manuscript or submission bundle.
The writing-readiness gate rechecks source/output hashes and actual retained comparison;
a `verified=true` flag is insufficient. It does not rerun models at every manuscript stage.

After an input/producer change, rerun that producer and its true dependent producers in
their declared dependency order, then replay only their outputs. No filename-order guessing,
automatic reacquisition, whole-folder replays, data truncation or downstream-stage rewind.
For a manuscript/figure-format change reuse current result evidence without any refitting.
Declare imported project helpers as inputs so changes invalidate the right outputs.

An exact replay mismatch is a scientific implementation issue to investigate; do not
increase tolerance merely to turn a gate green. Methods with unavoidable numerical
nondeterminism need a reviewed, method-specific comparison before adopting this interface;
do not manufacture an exact proof. Reproduction establishes repeatability, not unbiased
methods, valid inference, complete data acquisition or publication fitness. Those existing
checks and human review remain necessary. Hashes guard accidental drift, not a malicious
local actor who controls both results and evidence.
