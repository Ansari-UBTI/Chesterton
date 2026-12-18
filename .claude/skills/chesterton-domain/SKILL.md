---
name: chesterton-domain
description: Business domain for Chesterton (commercial fire insurance pricing rules on the DLF Porur campus). Use whenever working on features, copy, seed data, demo story, or anything that needs to know what a rule, owner, persona, building or tenant means.
---

# Chesterton domain

## The problem in one breath
Rules get added after one incident. The reason is forgotten, the owner leaves, and the rule stays for years. Removing it feels risky and nobody owns that decision. Chesterton flips the default: **a rule disappears unless someone stands behind it.**

## Simple glossary (use these words in the UI)
- **Commercial Fire insurance**: covers a business's building contents, IT equipment and stock against fire, flood, lightning, etc.
- **Sum insured (SI)**: the maximum we pay; premium is a rate on SI. Shown in ₹ crore.
- **GLM / model premium**: our pricing model: `SI × base rate × factor × factor…`. The "technical" price.
- **Rule / loading**: a manual adjustment on top of the model (e.g. +25%). Also process rules (survey, referral) and data rules.
- **Double charging**: a rule loads a risk the model already prices (e.g. flood).
- **Orphan rule**: owner has left the company.
- **Lapse**: rule stops applying because nobody justified it before expiry. Not deleted.
- **Escalate**: what a *critical* rule does instead of lapsing.
- **Accumulation**: total sum insured we hold in one place (one event can hit many policies).
- **Fire NOC**: fire department's no-objection certificate for a building (legal requirement).

## Campus (made-up data on a real place)
- **Block 1 – Block 10**: office blocks, 10 floors each, built 2008–2016, basements. Flood zone: Blocks 1–3 high, 4–7 medium, 8–10 low. EV chargers in Blocks 4, 5, 8. Block 3 sprinkler test overdue (last Nov 2024).
- **The Hub**: mall, 4 floors (food court on 4th, cinema 3–4, retail, gym, bank, play zone). LPG kitchens. Fire NOC valid till 31 Dec 2026.
- 52 tenants (40 in blocks incl. 3 server-room/data-centre tenants: Talon (B06, no gas suppression, ₹165 Cr), Umbra (B04, ₹120 Cr), Vayu (B09); 12 in The Hub).

## Personas (users table)
| id | Name | Persona | Role |
|---|---|---|---|
| U01 | Priya Raman | Underwriter | staff |
| U02 | Farhan Sheikh | Underwriter | staff |
| U03 | Karthik Iyer | Pricing Analyst | staff |
| U04 | Suresh Babu | Risk Surveyor | staff |
| U05 | Arjun Menon | Pricing Actuary (joined Oct 2024, replaced Vikram) | owner |
| U06 | Lakshmi Narayanan | Head of Underwriting | owner |
| U07 | Meena Krishnan | Chief Actuary (escalations, orphans) | owner |
| U08 | Vikram Sethi | Former Pricing Actuary, **left 30 Sep 2024** | owner (left) |
| U09 | Ramesh Pillai | Former Head of Underwriting, left 2022 | owner (left) |
| U10 | Anand Prakash | Platform Admin | admin |

## The 13 rules (each has a job in the demo)
| ID | Rule | Tier | Owner | Expiry | Demo role |
|---|---|---|---|---|---|
| R01 | +25% flood loading on all DLF Porur risks | standard | Vikram (**left**) | 31 Dec 2026 | ⭐ Hero. Orphan, missed in 2024 handover. Double-charges GLM `flood_zone` (already 1.20 for high). Drain fixed in 2022 (doc D15). Loads even low-zone Blocks 8–10. Lapses on +14d. |
| R02 | +40% server-room loading | standard | Arjun | 15 Jan 2027 | Overlaps `occupancy` (server_room 1.35). Lighter: only without gas suppression. |
| R03 | +30% Hub food-court LPG loading | standard | Arjun | 10 Jan 2027 | Good rule: model has no LPG variable. Owner renews live with strong reason. |
| R04 | Sprinkler credit capped at 10% | light | Arjun | 30 Dec 2026 | Seeded **weak** justification, pending. Lapses on +14d. Lighter: cap only where test >12 months (Block 3). |
| R05 | Physical survey before every policy | light | Lakshmi | 28 Feb 2027 | Biggest time cost. Lighter: survey only above ₹25 Cr or high-hazard occupancy. |
| R06 | Exclude claims > ₹10 Cr from model data | **critical** | Meena | 31 Dec 2026 | **Escalates** on +14d instead of lapsing. |
| R07 | Renewal change capped ±15% | standard | Arjun | 30 Sep 2027 | Healthy, renewed with strong reason. |
| R08 | Minimum premium ₹25,000 | light | Lakshmi | 31 Mar 2027 | Small Hub shops priced out. |
| R09 | Referral for SI ≥ ₹100 Cr | standard | Lakshmi | 31 Jan 2027 | Approval delays. |
| R10 | Campus accumulation limit ₹600 Cr | **critical** | Meena | 30 Jun 2027 | Gauge on dashboard (~84% used). |
| R11 | Valid Fire NOC before issue/renewal | **critical** (regulatory) | Meena | 31 Dec 2027 | The Hub's NOC expires 31 Dec 2026, shows compliance alert. |
| R12 | +20% basement EV charging loading | standard | Arjun | 28 Feb 2027 | New, justified, survives (model has no EV variable). |
| R13 | Wet-signed proposal forms | light | Lakshmi | 31 Oct 2026 | **Already lapsed** on 1 Nov 2026 → provides "hours saved" baseline. |

## The story (demo order)
1. Upload `demo/rule_finder_demo_memo.txt` → Rule Finder extracts a new rule (Hub perfume/aerosol stock loading).
2. Priya loses another quote; types it in plain English → AI maps to R01.
3. R01 detail: orphan, scorecard, Fence Map shows memo D01 → claim CLM-0007 → drain fixed D15 → overlaps GLM flood_zone → 70+ lost quotes.
4. Arjun (assigned by Meena) writes a weak reason → AI grades weak, suggests lighter rule; he doesn't renew.
5. Arjun renews R03 with a strong reason → AI grades strong. Good rules survive.
6. Admin: Time Machine +14d → R01, R04 lapse; R06 escalates. Dashboard updates; workbench price drops.
7. Ask Chesterton: "Why did R01 exist and what changed?" → cited answer.
8. Admin → Usage & Metrics: tokens, cost, latency, traces.

## Data facts to keep consistent
- Demo today: **2026-12-18**. Chesterton rollout (rules imported): 2026-07-01.
- 145 quotes (2024–2026), 59 won, 83 lost, 3 pending. 59 policies (19 active). 80 claims (2019–2026). 150 cost reports. 15 documents.
- Only 2 small flood claims after the 2022 drain fix.
