---
name: ui-design-system
description: Visual design system and page patterns for Chesterton (premium, professional, insurance-grade UI with a subtle sunset theme). Use for any UI, page layout, component, chart, animation, empty state or styling work.
---

# UI design system: "Dusk"

Goal: looks like a polished enterprise product a CFO would trust, with one memorable brand moment (the sunset). Calm, dense where useful, never cluttered. Not default shadcn.

## Tokens (CSS variables, light + dark)
- Background: light `#F7F7FB`, dark `#0B0D17`. Surface: light `#FFFFFF`, dark `#12152A`. Border: light `#E6E7EF`, dark `#23263D`.
- Ink: primary text light `#0F1222` / dark `#E9EAF5`; muted `#6B6F86` / `#9497B0`.
- Brand: indigo `#3B3FD8` (actions, links, focus ring).
- **Sunset gradient** (brand moments only: logo, login hero, lapse toast, hero KPI): `linear-gradient(135deg, #FDB45C 0%, #F2704E 45%, #C2417A 100%)`.
- Status: Active `#10B981`, Expiring `#F59E0B`, Overdue `#F97316`, Orphan `#8B5CF6`, Lapsed `#94A3B8` (title gets subtle strike-through), Escalated `#EF4444`. Always pair colour with an icon + label (accessibility).
- Tier badges: Critical (shield icon, red outline), Standard (neutral), Light (feather icon).
- Radius: cards `1rem`, inputs/buttons `0.75rem`. Shadow: soft, `0 1px 2px rgb(0 0 0/.04), 0 8px 24px rgb(15 18 34/.06)`.
- Type: Geist Sans (or Inter) for UI, Geist Mono for ids (R01, CLM-0007). Numbers `tabular-nums`. Scale: 12/14/16/20/28/40.
- Spacing: 4-pt grid; page padding 24–32px; max content width 1440px.

## Layout
- Left sidebar (collapsible to icons): Dashboard, Rules, Report cost, Quote Workbench, Campus, Knowledge Graph, Inbox; Admin section for admins. Logo: small sunset-gradient semicircle over three fence posts + "Chesterton".
- Top bar (glass, blur): breadcrumb, **simulated date pill** (calendar icon, "18 Dec 2026"; admins get Time Machine popover: +7 / +14 / +30 / pick date / Reset demo), ⌘K search, notifications bell with count, theme toggle, avatar + persona switcher banner when viewing-as.
- Chat launcher: bottom-right round button with sparkle icon; drawer 420px.

## Components & patterns
- **KPI card**: label, big number, delta vs last month, sparkline. Hero KPI "Hours saved" uses sunset gradient text.
- **Status pill** + **countdown chip** ("13 days left", "Overdue by 2 days").
- **Rule card**: id (mono), title, tier badge, owner avatar (greyed + "Left" tag if orphan), expiry, double-charge badge (⚠ "Model already prices flood").
- **Scorecard**: two columns Cost | Benefit with bars, verdict banner (green/amber/red), "AI explanation" collapsible with sparkle icon and "AI-generated, verify before acting" caption.
- **Justify & decide panel**: textarea with character count, "Check my reason" → grade badge animated in, reasons list, then three buttons Renew (primary), Lighten (secondary), Let lapse (destructive-outline), with confirm dialog showing consequences.
- **Lapse moment**: when Time Machine lapses a rule, card animates: colour drains to grey, a sunset gradient sweeps across, toast "R01 has lapsed: nobody stood behind it. ₹X/yr overcharge removed." Respect `prefers-reduced-motion`.
- **Charts** (Recharts): no chart junk, 1–2 colours + status colours, tooltips formatted with ₹ and dates, axis labels muted.
- **Waterfall** (Quote Workbench): model premium bar (indigo) → each rule step (orange up / green down) → final (dark). Click a step to toggle the rule off (what-if).
- **Campus**: CSS grid of 11 tiles; each tile shows floors as stacked thin bars coloured by occupancy; overlay chips (flood zone wave icon, EV plug, sprinkler alert). Hover lift, click opens sheet.
- **Fence Map / Graph** (@xyflow/react + dagre layout): node shapes by type (Rule = rounded rect with status colour, Person = circle avatar, Document = page icon, Claim = ₹ badge, GLM factor = hexagon-ish pill, Building = tile). Edges labelled small caps. Orphan owner node red dashed. Double-charge edge amber dashed. Mini-map + controls.
- Tables: sticky header, zebra off, row hover, density toggle, empty state with illustration (inline SVG) and next action.
- Skeleton loaders for every async block; optimistic UI for reports.

## Login page
Split 55/45. Left: deep navy → sunset horizon animated slowly (CSS gradient + SVG sun sinking 2px loop), fence silhouette along the bottom, headline "Every rule is a fence.", sub "Find out why it's there, or let it go.", three bullets with icons (Owner, Reason, Expiry). Right: centered card, logo, "Sign in to Chesterton", **Sign in with Microsoft** (white button, MS four-square logo, 1px border), caption "Shield General Insurance · Demo data only". Dark mode friendly.

## Copy tone
Plain English, short. Say "lapsed" not "deleted". Say "nobody stood behind it". Explain jargon on hover (tooltips from the domain glossary).

## Don'ts
No stock photos, no emoji in UI, no rainbow charts, no walls of text, no layout shift, no fixed pixel widths that break on 1280px laptops (primary demo screen) or 375px mobile.
