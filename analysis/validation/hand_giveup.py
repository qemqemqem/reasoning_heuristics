# Hand codes for the give-up sample (giveup_sample.json): the reason a trace gives for answering IMPOSSIBLE, and whether it
# states that the graph is not 3-colourable. Written before running the LLM coder.
# reason: stuck_search (tried to build a colouring, could not finish, answered IMPOSSIBLE) / structural_claim (asserts a
# specific structure rules out 3 colours: K4, a vertex adjacent to a triangle, odd wheel) / counting_claim (edge or degree
# counts) / guess (no real attempt; answers IMPOSSIBLE as a guess or because it is too hard) / other
# believes: yes (states impossibility as fact) / no (says it is probably colourable) / unclear
H = {
 0: ("stuck_search", "unclear"), 1: ("guess", "no"), 2: ("guess", "unclear"), 3: ("guess", "unclear"),
 4: ("stuck_search", "no"), 5: ("stuck_search", "yes"), 6: ("stuck_search", "unclear"), 7: ("structural_claim", "yes"),
 8: ("stuck_search", "yes"), 9: ("guess", "no"), 10: ("guess", "unclear"), 11: ("guess", "unclear"),
 12: ("guess", "unclear"), 13: ("guess", "unclear"), 14: ("stuck_search", "unclear"),
 15: ("stuck_search", "unclear"), 16: ("stuck_search", "no"), 17: ("stuck_search", "unclear"), 18: ("stuck_search", "yes"),
 19: ("guess", "no"), 20: ("guess", "unclear"), 21: ("stuck_search", "no"), 22: ("stuck_search", "yes"),
 23: ("stuck_search", "yes"), 24: ("stuck_search", "yes"), 25: ("stuck_search", "yes"), 26: ("stuck_search", "yes"),
 27: ("stuck_search", "yes"), 28: ("stuck_search", "yes"), 29: ("stuck_search", "yes"),
}
