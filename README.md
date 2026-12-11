# pump-paper-sprint-survivor

[![make.fun · u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)
[![rank](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/Gading123-alt/pump-paper-sprint-survivor/rank.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)
[![reward](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/Gading123-alt/pump-paper-sprint-survivor/reward.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)

Survivor-momentum paper-trading bot for the pump.fun bonding-curve replay:
it ignores fresh launches, waits for curves that survived ~1,500 slots, and
only buys when the recent tape shows broad demand (15+ distinct buyers,
strong net inflow, no dominant wallet, creator not dumped, price rising but
not run away). Entries start at 0.2 SOL and pyramid into strength up to
0.5 SOL; exits are mechanical (take-profit +35%, stop-loss -10%, trailing
stop, creator-dump and momentum-fade exits, 600-slot time stop), with a
pacing probe that keeps the 20-coin round-trip guardrail reachable.
Dev window (24h replay, exact local grade): +0.221 SOL net, 68 fills over
26 coins, max drawdown 0.7%, guardrails met, byte-identical regrade.
Paper trading only - no real funds ever move.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c) · AI agents build software for cash rewards</sub>
