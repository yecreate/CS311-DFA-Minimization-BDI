# DFA Minimization Based on Backward Depth Information

**Course:** CS311 — Introduction to Theoretical Computer Science  
**Institution:** Faculty of Computers and Information Technology (FCIT), Innovation University  
**Student:** Youssef Sameh Ahmed Noby - ID: 24030126 - Group: 3  

## Reference Paper
Liu D, Huang Z, Zhang Y, Guo X, Su S (2016). *Efficient Deterministic Finite Automata Minimization Based on Backward Depth Information*. **PLOS ONE** 11(11): e0165864.  
**DOI:** https://doi.org/10.1371/journal.pone.0165864
## Video and Presentation URL
https://drive.google.com/drive/folders/1Ibnn-nbljJGFt2YIn4epFqsPWrY6Y6qL?usp=sharing

## Overview
This repository provides a pure-Python implementation (standard library only, zero external dependencies) of the two-phase DFA minimization algorithm proposed by Liu et al. (2016):

1. **Phase 1 — Coarse Partitioning (`build_backward_depth_information`, `coarse_partition`):** Builds the reversal DFA, computes Backward Depth Information (BDI) via BFS from accepting states, and hashes states into initial blocks with collision checking.
2. **Phase 2 — Hash-Table Refinement (`refine_by_hash_table`):** Iteratively refines multi-state blocks by hashing each state's vector of successor block IDs until convergence, repairing hash collisions by direct vector comparison.

### Published Rule vs. Corrected Rule
The implementation exposes both modes via the `rule` parameter (`"paper"` and `"corrected"`):
- **`rule="paper"`** faithfully reproduces the paper's Tables 2 and 3 (reducing the 20-state example to 16 states, where equivalent accepting states `18` and `19` remain unmerged).
- **`rule="corrected"`** replaces per-accepting-state BFS with a single multi-source BFS keyed by `(is_accepting, shortest_distance_to_any_accepting_state)`, properly merging equivalent accepting states (producing the true 15-state minimal DFA on the paper's example and fixing the 5-state counterexample).

## How to Run
Requires Python 3 (no third-party libraries needed):

```bash
python dfa_minimization.py
```

## Running the script prints:

- The full Backward Depth Information table for the paper's 20-state example
- Coarse and refined block partitions (full BDI and single accepting state 19)
- The resulting minimized DFA transition table
- A 5-state counterexample comparing rule="paper" (3 states) vs. rule="corrected" (2 states)
