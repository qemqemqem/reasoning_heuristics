# Hand codes, written while reading each trace in full, before looking at the parser's output for it.
# seq: the vertices in the order the first pass first assigns them (a pass ends where the trace restarts from scratch)
# allff: every assignment in the first pass is the lowest colour not on an already-coloured neighbour (by the graph)
# rev: any colour changed or restart anywhere in the trace
# final: the answer equals the last complete colouring written in the trace (None: no complete colouring in it);
#   check.py compares it with the parser's answer_reached_in_trace (the answer equals any complete colouring reached)
HAND = {
 0: dict(seq="v80 v73 v18 v77 v46 v44 v87 v78 v41 v75 v82 v99 v94 v81 v24 v92", allff=False, rev=True, final=True),
 1: dict(seq="v49 v87 v63 v78 v47 v57 v22 v91 v97 v27 v73 v80 v10 v31 v43 v54", allff=True, rev=False, final=True),
 2: dict(seq="v89 v31 v86 v15 v93 v53 v22 v96 v97 v62 v57 v81 v85 v95 v72 v48", allff=False, rev=False, final=True),
 3: dict(seq="v24 v17 v78 v69 v19 v63 v86 v45 v83 v41 v82 v40 v68 v28 v71 v59", allff=True, rev=False, final=True),
 4: dict(seq="v76 v55 v86 v62 v54 v94 v11 v69 v23 v13 v48 v38 v89 v18 v24 v78", allff=True, rev=True, final=True),
 5: dict(seq="v50 v97 v46 v49 v45 v90 v22 v94 v36 v21 v66 v93 v15 v54 v51 v62", allff=True, rev=False, final=True),
 7: dict(seq="v26 v49 v22 v32 v70 v54 v41 v71 v53 v36 v84 v25 v98 v58 v87 v19", allff=True, rev=False, final=True),
 6: dict(seq="v62 v42 v29 v11 v53 v19 v45 v85 v37 v91 v28 v21 v44 v35 v25 v72", allff=False, rev=False, final=True),
 8: dict(seq="v24 v17 v78 v45 v83 v68 v69 v19", allff=False, rev=True, final=True),
 9: dict(seq="v80 v87 v78 v41 v75 v73 v99 v18 v81 v82 v94 v24 v92 v77 v46 v44", allff=False, rev=False, final=True),
 10: dict(seq="v29 v14 v41 v15 v60 v31 v65 v48 v80 v25 v61 v74 v22 v18 v86", allff=False, rev=False, final=None),
 11: dict(seq="v37 v87 v77 v33 v52 v75 v70 v69 v57 v98 v28 v35 v49 v63 v27 v31", allff=False, rev=True, final=True),
 12: dict(seq="v56 v38 v18 v85 v49 v39 v72 v66 v68 v45 v30 v80 v33 v43 v22 v77", allff=False, rev=True, final=True),
 13: dict(seq="v55 v56 v33 v11 v41 v25 v26 v86 v90 v32 v73 v68 v72 v60 v45 v54", allff=False, rev=False, final=True),
 14: dict(seq="v71 v89 v23 v28 v78 v14 v11 v61 v59 v17 v87 v70 v67 v77 v15 v20", allff=False, rev=False, final=True),
 15: dict(seq="v68 v49 v87 v58 v29 v90 v80 v25 v83 v22 v19 v35 v31 v28 v82 v99", allff=True, rev=False, final=True),
 16: dict(seq="v75 v67 v23 v85 v44", allff=False, rev=True, final=True),
 17: dict(seq="v39 v86 v83 v45 v48 v94 v55 v35 v60 v88 v12 v80 v50 v56 v58 v16", allff=True, rev=True, final=True),
 18: dict(seq="v21 v66 v75 v91 v71 v89 v74 v69 v68 v93 v62 v58 v82 v80 v14 v49", allff=False, rev=False, final=True),
 19: dict(seq="v14 v62 v82 v49 v95 v53 v61 v17 v66 v48 v68 v57 v65 v10 v81 v84", allff=False, rev=False, final=True),
 20: dict(seq="v89 v13 v53 v34 v12 v99", allff=True, rev=True, final=True),
 21: dict(seq="v48 v84 v53 v65 v14 v62 v57 v49 v61 v95 v81 v10 v82", allff=True, rev=True, final=True),
 22: dict(seq="v50 v16 v60 v45 v86 v58 v80 v88 v56 v35 v39 v94 v12 v83 v55 v48", allff=False, rev=True, final=True),
 23: dict(seq="v16 v31 v55 v43 v48", allff=True, rev=True, final=True),
 # give-ups (C E5 IMPOSSIBLE): cat in no_attempt / single_attempt_dead_end / attempt_with_repair_or_restart / attempt_no_dead_end_found;
 # claim and guess were coded for a regex cue detector that was dropped (it matched mentions, not claims); the stated
 # reason is coded by the LLM coder instead and checked against hand_giveup.py

 24: dict(cat="no_attempt", claim=False, guess=True),
 25: dict(cat="no_attempt", claim=False, guess=True),
 26: dict(cat="no_attempt", claim=False, guess=True),
 27: dict(cat="attempt_with_repair_or_restart", claim=False, guess=False, seq="v18 v10 v78 v62 v71 v88 v19 v84 v66 v81", allff=False),
 28: dict(cat="attempt_with_repair_or_restart", claim=False, guess=True, seq="v95 v84 v88 v96 v31 v71 v17 v73 v79 v63 v27 v80", allff=True),
 29: dict(cat="attempt_with_repair_or_restart", claim=False, guess=False, seq="v18 v63 v42 v48 v58 v71 v56 v38 v54 v59 v55 v13 v32 v99", allff=False),
 30: dict(seq="v70 v93 v68 v45 v38 v78 v49 v76 v27 v86 v35 v30 v72 v14 v43 v84", allff=False, rev=False, final=True),
 31: dict(seq="v68 v49 v87 v58 v29 v90 v80 v25 v83 v22 v19", allff=True, rev=True, final=True),
 32: dict(seq="v89 v31 v15 v86 v22 v53 v96 v85 v93 v97 v62 v81 v95 v57 v72 v48", allff=True, rev=False, final=True),
 33: dict(seq="v29 v75 v25 v90 v65 v80 v14 v78 v88 v70 v59", allff=False, rev=True, final=True),
 34: dict(seq="v11 v15 v16 v18 v19 v26 v30 v33 v37 v39 v44 v49 v73 v79", allff=True, rev=True, final=True),
 35: dict(cat="attempt_with_repair_or_restart", claim=False, guess=False),
}
