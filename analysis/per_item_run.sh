# The per-item likelihood's evaluation (docs/PER_ITEM_LIKELIHOOD.md), one step after another:
#   bash analysis/per_item_run.sh <step> ...    steps: fits | fits-templates | recovery-pc20 | recovery-pc40
# Each step uses 3 worker processes, niced; run it on the agent box, e.g.
#   remote-run start per-item -- bash analysis/per_item_run.sh fits fits-templates recovery-pc20 recovery-pc40
#   remote-run fetch per-item analysis/out/per_item
export OMP_NUM_THREADS=1 PYTHONPATH=src
OUT=analysis/out/per_item
mkdir -p $OUT
REC="--alphas 0.3,3,30,inf --null-q --samples 2 --reps 60 --boot 100 --chunk 20 --noise KEQ-r --independent --workers 3"
for step in "$@"; do
  echo "=== $(date +%T) $step"
  case $step in
    # the 16 gated (unit, run) fits of the 8 repeat runs, independent and per-item, with recurrence and predictive checks
    fits) nice -n 10 python analysis/per_item_eval.py fits --noise KEQ-r --ppc-reps 30 --workers 3 --out $OUT/fits_KEQ-r.json ;;
    fits-templates) nice -n 10 python analysis/per_item_eval.py fits --noise KEQ-r --templates --ppc-reps 30 --workers 3 \
      --out $OUT/fits_KEQ-r_templates.json ;;
    # planted alpha with two samples per item at pilot sizes (the Stage 0 units)
    recovery-pc20) nice -n 10 python -m reasoning_heuristics.identify.recovery per-item --items data/items/pc20 --label pc20 \
      --units 'C_E2/colouring;C_E2/knapsack;AH_E5/SAT' $REC --out $OUT/recovery_pc20_KEQ-r.json ;;
    recovery-pc40) nice -n 10 python -m reasoning_heuristics.identify.recovery per-item --items data/items/pc40 --label pc40 \
      --units 'C_E5/3-SAT (partial assignment given)' $REC --out $OUT/recovery_pc40_KEQ-r.json ;;
    # the same pc20 run split by cost: A/H E5 SAT (100 items) is light, colouring and knapsack (300 items each) heavy
    recovery-pc20-light) nice -n 10 python -m reasoning_heuristics.identify.recovery per-item --items data/items/pc20 \
      --label pc20 --units 'AH_E5/SAT' $REC --out $OUT/recovery_pc20_ah_KEQ-r.json ;;
    recovery-pc20-heavy) nice -n 10 python -m reasoning_heuristics.identify.recovery per-item --items data/items/pc20 \
      --label pc20 --units 'C_E2/colouring;C_E2/knapsack' $REC --out $OUT/recovery_pc20_c_KEQ-r.json ;;
    *) echo "unknown step $step"; exit 2 ;;
  esac
  echo "=== $(date +%T) done $step (exit $?)"
done
