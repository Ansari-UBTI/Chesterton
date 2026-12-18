# Demo script (about 6 minutes)

Start state: Admin → Reset demo. Simulated date 18 Dec 2026.

1. **Hook (30s)**: login page. "Someone built this fence. Nobody remembers why."
2. **Dashboard (45s)**: 13 rules, 3 expiring this month, 1 orphan, hours saved from R13, accumulation gauge.
3. **Staff: Priya (45s)**: /report → type "Lost Kestrel Payments renewal, we were 28% above competitor, spent 3 hrs on exception." AI maps to R01 → confirm.
4. **R01 detail (90s)**: orphan owner Vikram (left). Scorecard: hours, lost quotes, only 2 small floods since the 2022 drain fix. Double-charge: Block 1–3 pay 1.50× flood; Blocks 8–10 pay flood loading on a low-flood building. Fence Map: D01 → CLM-0007 → D15 drain fix → GLM flood_zone.
5. **Owner: Arjun (60s)**: types "Flood is risky in Chennai." → AI: weak, suggests lighter rule. He does not renew. Then R03: strong reason about LPG (model has no LPG variable) → AI: strong → Renew 12 months.
6. **Rule Finder (40s)**: upload `demo/rule_finder_demo_memo.txt` → 2 rules extracted → create.
7. **Demo check (45s)**: Admin → Time Machine +14 days → R01 and R04 lapse (sunset animation), R06 escalates to Meena. KPIs update. Quote Workbench: same tenant now cheaper.
8. **Ask Chesterton (30s)**: "Why did R01 exist and what changed?" → cited answer [D01][D15][D14].
9. **Admin metrics (30s)**: tokens, cost, p95 latency, a trace waterfall.
10. **Close (15s)**: "Chesterton makes every rule prove it still earns its place."
