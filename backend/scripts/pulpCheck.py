from pulp import LpProblem, LpMaximize, LpVariable, PULP_CBC_CMD

prob = LpProblem("test", LpMaximize)
x = LpVariable("x", 0, 10)
prob += x
status = prob.solve(PULP_CBC_CMD(msg=1))
print("Status:", status)