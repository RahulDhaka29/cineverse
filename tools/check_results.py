"""Reconcile rounded, reported aggregates. This is not an evaluation on raw data."""
from decimal import Decimal as D

def check(condition, message):
    if not condition:
        raise ValueError(message)

def main():
    als, equal = D("10.825993"), D("11.522608")
    delta = equal - als
    users = 5401
    better, tied, worse = 1217, 2848, 1336
    check(better + tied + worse == users, "User counts")
    impact = (better * D('13.246192') - worse * D('9.250148')) / users
    check(abs(delta - impact) < D('0.000002'), "Impact totals")
    check(D('0.426798') < delta < D('0.960355'), "Reported interval")
    only_equal, only_als, both, neither = 361, 340, 1932, 2768
    check(only_equal + only_als + both + neither == users, "Hit groups")
    check(only_equal + both == 2293 and only_als + both == 2272, "Hit totals")
    check(only_equal + 856 == better and only_als + 996 == worse and 80 + neither == tied, "Paired groups")
    print(f"Frozen comparison | {users:,} users | {delta:+.6f} pp | {only_equal-only_als:+d} users with a hit")
    # Rows = 1, 3, 5 likes. Columns = thriller, animation, sci-fi, crime, rom-com.
    original = [[2,4,2,4,3], [1,5,1,3,5], [0,5,2,4,5]]
    similarity = [[5]*5 for _ in original]
    check([sum(row) for row in original] == [15,15,16], "Original rounds")
    check(sum(sum(r) for r in similarity) == 75, "Personal pilot")
    print(f"Personal pilot | watch votes: {sum(map(sum,original))}/75 vs {sum(map(sum,similarity))}/75")
    print("PASS | Reported aggregates reconcile. No rankings were recomputed.")

if __name__ == '__main__':
    main()
