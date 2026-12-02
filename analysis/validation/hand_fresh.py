# Hand codes for the fresh validation sample (trace_parser_fresh_sample.json), written before running the parser on these traces.
# Same definitions as hand_dev.py. Index 1 is excluded: it is a trace read while developing the parser.
HAND = {
 0: dict(seq="v63 v53 v38 v19 v40 v50 v57 v18 v93 v24 v17 v76 v60 v62 v89 v15", allff=False, rev=False, final=True),
 2: dict(seq="v62 v44 v40 v17 v10 v57 v35 v26 v58 v48 v81 v14 v43 v85 v50", allff=False, rev=False, final=None),
 3: dict(seq="v55 v52 v21 v33 v38 v12 v26 v27 v99 v37 v75 v87 v54 v83 v94", allff=False, rev=True, final=None),
 4: dict(seq="v12 v35 v39 v45 v48 v50 v55 v56 v58 v60 v80 v83 v86 v88 v94 v16", allff=False, rev=True, final=True),
 5: dict(seq="v91 v16 v84 v33 v30 v31 v61 v69 v38 v35 v53 v64 v56 v80 v40 v20", allff=False, rev=False, final=True),
 8: dict(seq="v85 v53 v78 v74 v44 v81 v93 v41 v92 v40 v20 v33 v30 v71 v62 v46", allff=True, rev=False, final=True),
 9: dict(seq="v58 v20 v62 v87 v83 v37 v31 v43 v78 v74 v99 v40 v65 v67 v92 v54", allff=True, rev=False, final=True),
 13: dict(seq="v81 v52 v33 v69 v53 v79 v28 v94 v39 v32 v20 v63 v50 v56 v86 v72", allff=True, rev=False, final=True),
 10: dict(seq="v24 v17 v78 v19 v63 v86 v45 v83 v41 v82 v40 v68 v28 v71 v59 v69", allff=False, rev=False, final=True),
 12: dict(seq="v66 v25 v35 v82 v49 v83 v20 v18 v12 v23 v38 v89 v52 v42 v47 v15", allff=False, rev=True, final=True),
 11: dict(seq="v22 v18 v62 v81 v77 v60 v33 v39 v35 v52 v76 v69 v70 v88 v55 v89", allff=False, rev=False, final=True),
 15: dict(seq="v12 v83 v16 v60 v35 v56 v39 v45 v48 v55 v86 v88 v80 v50 v58 v94", allff=False, rev=True, final=True),
 6: dict(seq="v16 v30 v40 v84 v91 v69 v38 v80 v61 v33 v64 v56 v53 v35 v31 v20", allff=False, rev=True, final=True),
 14: dict(seq="v75 v50 v48 v44 v36 v72 v91 v84 v62 v68 v76 v26 v95 v47 v61 v98", allff=True, rev=False, final=True),
 7: dict(seq="v28 v31 v16 v39 v55 v85 v48 v61 v75 v43 v64 v95 v59 v73 v84 v69", allff=False, rev=True, final=True),
 16: dict(seq="v65 v67 v49 v78 v60 v11 v14 v15 v84 v32 v97", allff=True, rev=True, final=True),
 17: dict(seq="v81 v12 v29 v26 v84 v92 v68 v88 v28 v62 v13 v55 v37 v11 v20 v89", allff=True, final=True),
 19: dict(seq="v12 v52 v18 v47 v23"),   # only the start of the first pass was read
}
# 18: not coded (first pass not located in the part read)
