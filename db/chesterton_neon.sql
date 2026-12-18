-- =====================================================================
-- CHESTERTON: Neon Postgres schema + mock data
-- Commercial Fire | DLF Porur campus (Block 1-10 + The Hub)
-- ALL companies, people, policies, claims and memos are MADE-UP demo data.
-- Run the whole file in the Neon SQL Editor. It is safe to re-run (drops first).
-- Demo "today" = 2026-12-18 (app_settings.simulated_today)
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS vector;   -- @pg-only
CREATE EXTENSION IF NOT EXISTS pgcrypto; -- @pg-only

DROP VIEW IF EXISTS v_rule_scorecard CASCADE;
DROP TABLE IF EXISTS chat_messages CASCADE;
DROP TABLE IF EXISTS chat_sessions CASCADE;
DROP TABLE IF EXISTS llm_calls CASCADE;
DROP TABLE IF EXISTS spans CASCADE;
DROP TABLE IF EXISTS traces CASCADE;
DROP TABLE IF EXISTS request_logs CASCADE;
DROP TABLE IF EXISTS model_pricing CASCADE;
DROP TABLE IF EXISTS app_settings CASCADE;
DROP TABLE IF EXISTS notifications CASCADE;
DROP TABLE IF EXISTS rule_history CASCADE;
DROP TABLE IF EXISTS rule_reviews CASCADE;
DROP TABLE IF EXISTS cost_reports CASCADE;
DROP TABLE IF EXISTS claims CASCADE;
DROP TABLE IF EXISTS policies CASCADE;
DROP TABLE IF EXISTS quote_rules CASCADE;
DROP TABLE IF EXISTS quotes CASCADE;
DROP TABLE IF EXISTS rules_baseline CASCADE;
DROP TABLE IF EXISTS rules CASCADE;
DROP TABLE IF EXISTS document_chunks CASCADE;
DROP TABLE IF EXISTS documents CASCADE;
DROP TABLE IF EXISTS glm_factors CASCADE;
DROP TABLE IF EXISTS tenants CASCADE;
DROP TABLE IF EXISTS buildings CASCADE;
DROP TABLE IF EXISTS auth_identities CASCADE;
DROP TABLE IF EXISTS users CASCADE;

-- ---------------------------------------------------------------- people
CREATE TABLE users (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  email         TEXT NOT NULL UNIQUE,
  persona       TEXT NOT NULL,                 -- underwriter | pricing_analyst | risk_surveyor | pricing_actuary | head_of_underwriting | chief_actuary | platform_admin
  role          TEXT NOT NULL CHECK (role IN ('staff','owner','admin')),
  title         TEXT NOT NULL,
  status        TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','left')),
  manager_id    TEXT REFERENCES users(id),
  joined_on     DATE,
  left_on       DATE,
  is_seed       BOOLEAN NOT NULL DEFAULT TRUE
);

-- Real Microsoft Entra ID sign-ins are mapped to a user row here.
CREATE TABLE auth_identities (
  email         TEXT PRIMARY KEY,
  user_id       TEXT NOT NULL REFERENCES users(id),
  display_name  TEXT,
  last_login_at TIMESTAMPTZ
);

-- ---------------------------------------------------------------- campus
CREATE TABLE buildings (
  id                    TEXT PRIMARY KEY,           -- B01..B10, HUB
  name                  TEXT NOT NULL,
  building_type         TEXT NOT NULL CHECK (building_type IN ('office_block','mall')),
  floors                INTEGER NOT NULL,
  construction_type     TEXT NOT NULL,
  year_built            INTEGER NOT NULL,
  flood_zone            TEXT NOT NULL CHECK (flood_zone IN ('low','medium','high')),
  has_sprinklers        BOOLEAN NOT NULL,
  sprinkler_last_tested DATE,
  has_basement_parking  BOOLEAN NOT NULL,
  ev_chargers           INTEGER NOT NULL DEFAULT 0,
  fire_noc_valid_till   DATE NOT NULL
);

CREATE TABLE tenants (
  id                    TEXT PRIMARY KEY,
  company_name          TEXT NOT NULL,
  building_id           TEXT NOT NULL REFERENCES buildings(id),
  floor_from            INTEGER NOT NULL,
  floor_to              INTEGER NOT NULL,
  occupancy_type        TEXT NOT NULL,             -- it_office | server_room | food_court | retail | cinema | gym | bank_branch | entertainment
  employees             INTEGER NOT NULL,
  has_server_room       BOOLEAN NOT NULL DEFAULT FALSE,
  has_gas_suppression   BOOLEAN NOT NULL DEFAULT FALSE,
  uses_lpg              BOOLEAN NOT NULL DEFAULT FALSE,
  declared_sum_insured  BIGINT NOT NULL           -- INR
);

-- ---------------------------------------------------------------- pricing model
CREATE TABLE glm_factors (
  id          TEXT PRIMARY KEY,
  factor      TEXT NOT NULL,
  level       TEXT NOT NULL,
  relativity  NUMERIC(8,4) NOT NULL,
  description TEXT,
  UNIQUE (factor, level)
);

-- ---------------------------------------------------------------- knowledge (RAG)
CREATE TABLE documents (
  id          TEXT PRIMARY KEY,
  title       TEXT NOT NULL,
  doc_type    TEXT NOT NULL,                       -- pricing_memo | uw_circular | actuarial_note | compliance_note | model_doc | claim_note | uploaded
  author_id   TEXT REFERENCES users(id),
  doc_date    DATE,
  body        TEXT NOT NULL,
  is_seed     BOOLEAN NOT NULL DEFAULT FALSE,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Filled by `npm run embed` (text-embedding-ada-002 = 1536 dimensions)
CREATE TABLE document_chunks (
  id           TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
  document_id  TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index  INTEGER NOT NULL,
  content      TEXT NOT NULL,
  token_count  INTEGER,
  embedding    vector(1536),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (document_id, chunk_index)
);

-- ---------------------------------------------------------------- rules
CREATE TABLE rules (
  id                    TEXT PRIMARY KEY,
  title                 TEXT NOT NULL,
  description           TEXT NOT NULL,
  rule_type             TEXT NOT NULL,             -- loading | discount_cap | process | data | capping | minimum_premium | referral | accumulation | regulatory
  tier                  TEXT NOT NULL CHECK (tier IN ('critical','standard','light')),
  effect_type           TEXT NOT NULL,             -- multiplier | discount_cap | min_premium | referral | process | data | cap_change | accumulation | compliance
  effect_value          NUMERIC(16,4),
  scope                 JSONB NOT NULL,
  overlaps_glm_factor   TEXT,                      -- GLM factor that already prices this risk (double-charge check)
  owner_user_id         TEXT NOT NULL REFERENCES users(id),
  owner_role            TEXT NOT NULL,             -- ownership belongs to a role; person is current holder
  original_reason       TEXT NOT NULL,
  source_document_id    TEXT REFERENCES documents(id),
  created_on            DATE NOT NULL,
  last_renewed_on       DATE,
  expiry_date           DATE NOT NULL,
  review_period_months  INTEGER NOT NULL,          -- max renewal length
  status                TEXT NOT NULL CHECK (status IN ('active','lapsed','escalated','retired')),
  lapsed_on             DATE,
  line_of_business      TEXT NOT NULL DEFAULT 'commercial_fire',
  imported_on           DATE,
  is_seed               BOOLEAN NOT NULL DEFAULT TRUE
);

-- ---------------------------------------------------------------- business transactions
CREATE TABLE quotes (
  id                  TEXT PRIMARY KEY,
  tenant_id           TEXT NOT NULL REFERENCES tenants(id),
  underwriter_id      TEXT NOT NULL REFERENCES users(id),
  quote_date          DATE NOT NULL,
  sum_insured         BIGINT NOT NULL,
  model_premium       NUMERIC(14,2) NOT NULL,      -- GLM technical premium
  final_premium       NUMERIC(14,2) NOT NULL,      -- after manual rules
  competitor_premium  NUMERIC(14,2),
  outcome             TEXT NOT NULL CHECK (outcome IN ('won','lost','pending')),
  lost_reason         TEXT,
  claims_last_3y      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE quote_rules (
  quote_id        TEXT NOT NULL REFERENCES quotes(id) ON DELETE CASCADE,
  rule_id         TEXT NOT NULL REFERENCES rules(id),
  premium_impact  NUMERIC(14,2) NOT NULL DEFAULT 0, -- INR added by this rule (0 for process rules)
  PRIMARY KEY (quote_id, rule_id)
);

CREATE TABLE policies (
  id             TEXT PRIMARY KEY,
  tenant_id      TEXT NOT NULL REFERENCES tenants(id),
  quote_id       TEXT REFERENCES quotes(id),
  sum_insured    BIGINT NOT NULL,
  model_premium  NUMERIC(14,2) NOT NULL,
  final_premium  NUMERIC(14,2) NOT NULL,
  start_date     DATE NOT NULL,
  end_date       DATE NOT NULL,
  status         TEXT NOT NULL CHECK (status IN ('active','expired'))
);

CREATE TABLE claims (
  id              TEXT PRIMARY KEY,
  policy_id       TEXT REFERENCES policies(id),
  tenant_id       TEXT NOT NULL REFERENCES tenants(id),
  building_id     TEXT NOT NULL REFERENCES buildings(id),
  loss_date       DATE NOT NULL,
  cause           TEXT NOT NULL,
  amount          BIGINT NOT NULL,
  description     TEXT,
  status          TEXT NOT NULL CHECK (status IN ('open','settled')),
  linked_rule_id  TEXT REFERENCES rules(id)        -- claim that caused a rule to be created
);

-- ---------------------------------------------------------------- rule lifecycle
CREATE TABLE cost_reports (
  id               TEXT PRIMARY KEY,
  rule_id          TEXT NOT NULL REFERENCES rules(id),
  reported_by      TEXT NOT NULL REFERENCES users(id),
  report_date      DATE NOT NULL,
  hours_lost       NUMERIC(6,1) NOT NULL DEFAULT 0,
  deal_value_lost  NUMERIC(14,2) NOT NULL DEFAULT 0,
  quote_id         TEXT REFERENCES quotes(id),
  note             TEXT,
  source           TEXT NOT NULL DEFAULT 'form' CHECK (source IN ('form','ai_parsed')),
  is_seed          BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE rule_reviews (
  id                TEXT PRIMARY KEY,
  rule_id           TEXT NOT NULL REFERENCES rules(id),
  reviewer_id       TEXT NOT NULL REFERENCES users(id),
  submitted_on      DATE NOT NULL,
  justification     TEXT NOT NULL,
  ai_grade          TEXT CHECK (ai_grade IN ('strong','weak','missing_evidence')),
  ai_feedback       TEXT,
  decision          TEXT NOT NULL CHECK (decision IN ('pending','renew','lighten','let_lapse')),
  new_expiry        DATE,
  lighter_proposal  TEXT,
  is_seed           BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE rule_history (
  id          TEXT PRIMARY KEY,
  rule_id     TEXT NOT NULL REFERENCES rules(id),
  event       TEXT NOT NULL,                       -- created | imported | reassigned | flagged_orphan | justification_submitted | renewed | lightened | lapsed | escalated | revived | date_advanced
  actor_id    TEXT NOT NULL,                       -- user id or 'system'
  event_date  DATE NOT NULL,
  details     TEXT,
  is_seed     BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE notifications (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL REFERENCES users(id),
  rule_id     TEXT REFERENCES rules(id),
  kind        TEXT NOT NULL,
  message     TEXT NOT NULL,
  created_on  DATE NOT NULL,
  is_read     BOOLEAN NOT NULL DEFAULT FALSE,
  is_seed     BOOLEAN NOT NULL DEFAULT FALSE
);

-- ---------------------------------------------------------------- settings
CREATE TABLE app_settings (
  key    TEXT PRIMARY KEY,
  value  TEXT
);

CREATE TABLE model_pricing (
  model                    TEXT PRIMARY KEY,
  deployment_env           TEXT NOT NULL,
  input_usd_per_1m         NUMERIC(10,4),          -- NULL until admin enters current Azure pricing
  cached_input_usd_per_1m  NUMERIC(10,4),
  output_usd_per_1m        NUMERIC(10,4),
  kind                     TEXT NOT NULL CHECK (kind IN ('chat','embedding')),
  notes                    TEXT
);

-- ---------------------------------------------------------------- observability (written by the app)
CREATE TABLE traces (
  id           TEXT PRIMARY KEY,
  name         TEXT NOT NULL,                      -- e.g. 'ai.justification_check'
  user_id      TEXT,
  started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  duration_ms  INTEGER,
  status       TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','error')),
  error        TEXT
);

CREATE TABLE spans (
  id           TEXT PRIMARY KEY,
  trace_id     TEXT NOT NULL REFERENCES traces(id) ON DELETE CASCADE,
  parent_id    TEXT,
  name         TEXT NOT NULL,
  kind         TEXT NOT NULL CHECK (kind IN ('http','db','llm','embedding','retrieval','graph','tool','internal')),
  started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  duration_ms  INTEGER,
  attributes   JSONB,
  status       TEXT NOT NULL DEFAULT 'ok'
);

CREATE TABLE llm_calls (
  id                 TEXT PRIMARY KEY,
  trace_id           TEXT REFERENCES traces(id) ON DELETE SET NULL,
  span_id            TEXT,
  feature            TEXT NOT NULL,                -- rule_finder | ask_chesterton | justification_checker | double_charge_explainer | lighter_rule | what_if_summary | cost_report_parser | embedding
  model              TEXT NOT NULL,
  input_tokens       INTEGER NOT NULL DEFAULT 0,
  cached_tokens      INTEGER NOT NULL DEFAULT 0,
  output_tokens      INTEGER NOT NULL DEFAULT 0,
  reasoning_tokens   INTEGER NOT NULL DEFAULT 0,
  cost_usd           NUMERIC(12,6),
  latency_ms         INTEGER NOT NULL,
  ttft_ms            INTEGER,
  status             TEXT NOT NULL CHECK (status IN ('ok','error')),
  error              TEXT,
  user_id            TEXT,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE request_logs (
  id           TEXT PRIMARY KEY,
  route        TEXT NOT NULL,
  method       TEXT NOT NULL,
  status_code  INTEGER NOT NULL,
  duration_ms  INTEGER NOT NULL,
  user_id      TEXT,
  trace_id     TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- chatbot
CREATE TABLE chat_sessions (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL REFERENCES users(id),
  title       TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE chat_messages (
  id          TEXT PRIMARY KEY,
  session_id  TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
  role        TEXT NOT NULL CHECK (role IN ('user','assistant')),
  content     TEXT NOT NULL,
  citations   JSONB,
  trace_id    TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- =====================================================================
-- MOCK DATA
-- =====================================================================
INSERT INTO users (id, name, email, persona, role, title, status, manager_id, joined_on, left_on) VALUES
  ('U01', 'Priya Raman', 'priya.raman@shieldgeneral.demo', 'underwriter', 'staff', 'Underwriter, Commercial Fire', 'active', 'U06', '2021-04-05', NULL),
  ('U02', 'Farhan Sheikh', 'farhan.sheikh@shieldgeneral.demo', 'underwriter', 'staff', 'Underwriter, Commercial Fire', 'active', 'U06', '2023-01-09', NULL),
  ('U03', 'Karthik Iyer', 'karthik.iyer@shieldgeneral.demo', 'pricing_analyst', 'staff', 'Pricing Analyst', 'active', 'U05', '2022-07-01', NULL),
  ('U04', 'Suresh Babu', 'suresh.babu@shieldgeneral.demo', 'risk_surveyor', 'staff', 'Risk Surveyor', 'active', 'U06', '2019-11-18', NULL),
  ('U05', 'Arjun Menon', 'arjun.menon@shieldgeneral.demo', 'pricing_actuary', 'owner', 'Pricing Actuary', 'active', 'U07', '2024-10-14', NULL),
  ('U06', 'Lakshmi Narayanan', 'lakshmi.narayanan@shieldgeneral.demo', 'head_of_underwriting', 'owner', 'Head of Underwriting', 'active', 'U07', '2022-04-04', NULL),
  ('U07', 'Meena Krishnan', 'meena.krishnan@shieldgeneral.demo', 'chief_actuary', 'owner', 'Chief Actuary', 'active', NULL, '2017-02-01', NULL),
  ('U08', 'Vikram Sethi', 'vikram.sethi@shieldgeneral.demo', 'pricing_actuary', 'owner', 'Former Pricing Actuary', 'left', 'U07', '2018-06-11', '2024-09-30'),
  ('U09', 'Ramesh Pillai', 'ramesh.pillai@shieldgeneral.demo', 'head_of_underwriting', 'owner', 'Former Head of Underwriting', 'left', 'U07', '2015-08-03', '2022-03-31'),
  ('U10', 'Anand Prakash', 'anand.prakash@shieldgeneral.demo', 'platform_admin', 'admin', 'Platform Admin', 'active', NULL, '2020-01-06', NULL);

INSERT INTO buildings (id, name, building_type, floors, construction_type, year_built, flood_zone, has_sprinklers, sprinkler_last_tested, has_basement_parking, ev_chargers, fire_noc_valid_till) VALUES
  ('B01', 'Block 1', 'office_block', 10, 'RCC frame', 2008, 'high', TRUE, '2026-03-12', TRUE, 0, '2027-06-30'),
  ('B02', 'Block 2', 'office_block', 10, 'RCC frame', 2008, 'high', TRUE, '2026-02-20', TRUE, 0, '2027-03-31'),
  ('B03', 'Block 3', 'office_block', 10, 'RCC frame', 2009, 'high', TRUE, '2024-11-05', TRUE, 0, '2027-01-20'),
  ('B04', 'Block 4', 'office_block', 10, 'RCC frame', 2010, 'medium', TRUE, '2026-05-02', TRUE, 12, '2027-08-31'),
  ('B05', 'Block 5', 'office_block', 10, 'RCC frame', 2011, 'medium', TRUE, '2026-04-18', TRUE, 8, '2027-05-31'),
  ('B06', 'Block 6', 'office_block', 10, 'RCC frame', 2012, 'medium', TRUE, '2026-06-09', TRUE, 0, '2027-09-30'),
  ('B07', 'Block 7', 'office_block', 10, 'RCC frame', 2013, 'medium', TRUE, '2026-01-25', TRUE, 0, '2027-04-30'),
  ('B08', 'Block 8', 'office_block', 10, 'RCC frame', 2014, 'low', TRUE, '2026-07-14', TRUE, 10, '2027-10-31'),
  ('B09', 'Block 9', 'office_block', 10, 'RCC frame', 2015, 'low', TRUE, '2026-08-03', TRUE, 0, '2027-07-31'),
  ('B10', 'Block 10', 'office_block', 10, 'RCC frame', 2016, 'low', TRUE, '2026-09-21', TRUE, 0, '2027-11-30'),
  ('HUB', 'The Hub', 'mall', 4, 'RCC frame with steel atrium', 2012, 'medium', TRUE, '2026-05-30', TRUE, 6, '2026-12-31');

INSERT INTO tenants (id, company_name, building_id, floor_from, floor_to, occupancy_type, employees, has_server_room, has_gas_suppression, uses_lpg, declared_sum_insured) VALUES
  ('T001', 'Tessaract Labs', 'B01', 1, 3, 'it_office', 486, TRUE, TRUE, FALSE, 346300000),
  ('T002', 'Quantiq Analytics', 'B01', 4, 4, 'it_office', 155, TRUE, TRUE, FALSE, 129200000),
  ('T003', 'Ventura Byte', 'B01', 5, 7, 'it_office', 594, FALSE, FALSE, FALSE, 338800000),
  ('T004', 'Northwind Fintech', 'B01', 8, 10, 'it_office', 780, TRUE, FALSE, FALSE, 354600000),
  ('T005', 'Indigo Loop Technologies', 'B02', 1, 1, 'it_office', 248, FALSE, FALSE, FALSE, 74500000),
  ('T006', 'Bluepeak Digital', 'B02', 2, 2, 'it_office', 162, TRUE, TRUE, FALSE, 110400000),
  ('T007', 'Tangent Health IT', 'B02', 3, 4, 'it_office', 512, FALSE, FALSE, FALSE, 168800000),
  ('T008', 'Orbitra Technologies', 'B02', 5, 10, 'it_office', 1056, FALSE, FALSE, FALSE, 393900000),
  ('T009', 'Granite Peak Software', 'B03', 1, 2, 'it_office', 340, FALSE, FALSE, FALSE, 199000000),
  ('T010', 'Fernhill Cyber Security', 'B03', 3, 3, 'it_office', 238, TRUE, FALSE, FALSE, 101500000),
  ('T011', 'Starling Mobility Tech', 'B03', 4, 5, 'it_office', 514, FALSE, FALSE, FALSE, 169300000),
  ('T012', 'Veltrix Systems', 'B03', 6, 10, 'it_office', 1265, TRUE, FALSE, FALSE, 698900000),
  ('T013', 'Umbra Cloud Hosting', 'B04', 1, 2, 'server_room', 132, TRUE, TRUE, FALSE, 1200000000),
  ('T014', 'Kestrel Payments', 'B04', 3, 5, 'it_office', 696, TRUE, TRUE, FALSE, 237100000),
  ('T015', 'Zenora Consulting', 'B04', 6, 8, 'it_office', 663, TRUE, TRUE, FALSE, 372000000),
  ('T016', 'Westgate Global Services', 'B04', 9, 10, 'it_office', 408, FALSE, FALSE, FALSE, 197500000),
  ('T017', 'Nimbus Softlabs', 'B05', 1, 2, 'it_office', 334, FALSE, FALSE, FALSE, 127200000),
  ('T018', 'Silverline KPO', 'B05', 3, 6, 'it_office', 656, TRUE, TRUE, FALSE, 518400000),
  ('T019', 'Arclight Infotech', 'B05', 7, 7, 'it_office', 226, TRUE, FALSE, FALSE, 135000000),
  ('T020', 'Yarrow Logistics Tech', 'B05', 8, 10, 'it_office', 627, FALSE, FALSE, FALSE, 199600000),
  ('T021', 'Talon Data Centre Services', 'B06', 1, 1, 'server_room', 74, TRUE, FALSE, FALSE, 1650000000),
  ('T022', 'Cobalt Spire Systems', 'B06', 2, 6, 'it_office', 1230, FALSE, FALSE, FALSE, 357400000),
  ('T023', 'Brightwave Telecom Solutions', 'B06', 7, 9, 'it_office', 492, FALSE, FALSE, FALSE, 276500000),
  ('T024', 'Monsoon Labs', 'B06', 10, 10, 'it_office', 242, TRUE, TRUE, FALSE, 85500000),
  ('T025', 'Marina Code Works', 'B07', 1, 3, 'it_office', 690, FALSE, FALSE, FALSE, 213000000),
  ('T026', 'Helix Ridge IT', 'B07', 4, 5, 'it_office', 454, FALSE, FALSE, FALSE, 175500000),
  ('T027', 'Pinnacle Claims Processing', 'B07', 6, 9, 'it_office', 680, FALSE, FALSE, FALSE, 449800000),
  ('T028', 'Openfield AI Labs', 'B07', 10, 10, 'it_office', 217, FALSE, FALSE, FALSE, 64500000),
  ('T029', 'Redwood Edge Networks', 'B08', 1, 1, 'it_office', 256, TRUE, TRUE, FALSE, 135600000),
  ('T030', 'Coral Bay Engineering', 'B08', 2, 6, 'it_office', 1110, TRUE, TRUE, FALSE, 695900000),
  ('T031', 'Aurora Ledger', 'B08', 7, 8, 'it_office', 316, TRUE, TRUE, FALSE, 164600000),
  ('T032', 'Kaveri Data Services', 'B08', 9, 10, 'it_office', 332, FALSE, FALSE, FALSE, 198200000),
  ('T033', 'Vayu Edge Compute', 'B09', 1, 3, 'server_room', 127, TRUE, TRUE, FALSE, 880000000),
  ('T034', 'Deccan DataWorks', 'B09', 4, 8, 'it_office', 885, FALSE, FALSE, FALSE, 462100000),
  ('T035', 'Quill & Pixel Studios', 'B09', 9, 9, 'it_office', 238, FALSE, FALSE, FALSE, 60800000),
  ('T036', 'Riverstone BPO Services', 'B09', 10, 10, 'it_office', 233, TRUE, FALSE, FALSE, 81900000),
  ('T037', 'Corvane Software', 'B10', 1, 1, 'it_office', 152, TRUE, TRUE, FALSE, 131500000),
  ('T038', 'Saffron Cloud Services', 'B10', 2, 8, 'it_office', 1113, TRUE, TRUE, FALSE, 649000000),
  ('T039', 'Vertex Lane Analytics', 'B10', 9, 9, 'it_office', 154, TRUE, TRUE, FALSE, 105400000),
  ('T040', 'Lumen Grid Solutions', 'B10', 10, 10, 'it_office', 235, TRUE, TRUE, FALSE, 111100000),
  ('T041', 'Spice Route Food Court', 'HUB', 4, 4, 'food_court', 140, FALSE, FALSE, TRUE, 35900000),
  ('T042', 'Tiffin Junction', 'HUB', 4, 4, 'food_court', 45, FALSE, FALSE, TRUE, 37000000),
  ('T043', 'Brew Theory Cafe', 'HUB', 1, 1, 'food_court', 22, FALSE, FALSE, FALSE, 14900000),
  ('T044', 'Chettinad Kitchen Co', 'HUB', 4, 4, 'food_court', 38, FALSE, FALSE, TRUE, 10000000),
  ('T045', 'Reel Box Cinemas', 'HUB', 3, 4, 'cinema', 85, FALSE, FALSE, FALSE, 183400000),
  ('T046', 'FitNation Gym', 'HUB', 2, 2, 'gym', 30, FALSE, FALSE, FALSE, 38500000),
  ('T047', 'Urban Thread Apparel', 'HUB', 1, 1, 'retail', 26, FALSE, FALSE, FALSE, 65300000),
  ('T048', 'Gadget Bay Electronics', 'HUB', 1, 1, 'retail', 34, FALSE, FALSE, FALSE, 31300000),
  ('T049', 'Bookmark Stores', 'HUB', 2, 2, 'retail', 14, FALSE, FALSE, FALSE, 59300000),
  ('T050', 'Petal & Perfume', 'HUB', 1, 1, 'retail', 9, FALSE, FALSE, FALSE, 61600000),
  ('T051', 'Coastal Cooperative Bank', 'HUB', 1, 1, 'bank_branch', 18, FALSE, FALSE, FALSE, 45600000),
  ('T052', 'Kids Kingdom Play Zone', 'HUB', 3, 3, 'entertainment', 40, FALSE, FALSE, FALSE, 49800000);

INSERT INTO glm_factors (id, factor, level, relativity, description) VALUES
  ('F01', 'base_rate', 'per_mille', 0.40, 'Base rate per ₹1,000 sum insured, GLM v4.2 Commercial Fire'),
  ('F02', 'occupancy', 'it_office', 1.00, 'IT / ITES office'),
  ('F03', 'occupancy', 'server_room', 1.35, 'Server room / data centre floor'),
  ('F04', 'occupancy', 'food_court', 1.40, 'Food court / restaurant'),
  ('F05', 'occupancy', 'retail', 1.15, 'Retail store'),
  ('F06', 'occupancy', 'cinema', 1.30, 'Cinema / multiplex'),
  ('F07', 'occupancy', 'gym', 1.05, 'Gym / fitness'),
  ('F08', 'occupancy', 'bank_branch', 1.00, 'Bank branch'),
  ('F09', 'occupancy', 'entertainment', 1.20, 'Indoor entertainment'),
  ('F10', 'flood_zone', 'low', 1.00, 'Low flood exposure'),
  ('F11', 'flood_zone', 'medium', 1.10, 'Medium flood exposure'),
  ('F12', 'flood_zone', 'high', 1.20, 'High flood exposure (already captures basement flooding)'),
  ('F13', 'sprinklers', 'yes', 0.85, 'Working sprinkler system: 15% credit'),
  ('F14', 'sprinklers', 'no', 1.00, 'No sprinklers'),
  ('F15', 'building_age', '0-10', 1.00, 'Built within 10 years'),
  ('F16', 'building_age', '11-15', 1.04, '11-15 years'),
  ('F17', 'building_age', '16+', 1.08, '16+ years'),
  ('F18', 'sum_insured_band', '<10cr', 1.10, 'Small risk'),
  ('F19', 'sum_insured_band', '10-50cr', 1.00, 'Mid risk'),
  ('F20', 'sum_insured_band', '>50cr', 0.92, 'Large risk volume credit'),
  ('F21', 'gas_suppression', 'yes', 0.90, 'Gas suppression in server room'),
  ('F22', 'gas_suppression', 'no', 1.00, 'No gas suppression'),
  ('F23', 'claims_last_3y', '0', 1.00, 'No claims'),
  ('F24', 'claims_last_3y', '1', 1.10, 'One claim'),
  ('F25', 'claims_last_3y', '2+', 1.25, 'Two or more claims');

INSERT INTO documents (id, title, doc_type, author_id, doc_date, body, is_seed) VALUES
  ('D01', 'Pricing Memo PM-2021-11: Flood loading for DLF Porur campus', 'pricing_memo', 'U08', '2021-12-06', 'Pricing Memo PM-2021-11
Author: Vikram Sethi, Pricing Actuary
Date: 6 December 2021
Subject: Flood loading for all DLF Porur commercial fire risks

Background: During the November 2021 north-east monsoon, the basement of Block 2 at the DLF Porur campus was flooded. Water entered the electrical room and the basement storage of two tenants. Claim CLM-0007 was paid at Rs 3.2 crore.

Decision: With immediate effect, add a 25% loading on the final premium of every commercial fire risk located anywhere on the DLF Porur campus (Blocks 1 to 10 and The Hub). This applies to new business and renewals.

Reason: Our flood experience on this campus is limited and I am not comfortable relying on the current flood zone factor alone. This is a temporary measure until we have better data. To be reviewed next year.

Note: This loading is applied manually in the pricing spreadsheet after the model premium is calculated.', TRUE),
  ('D02', 'Pricing Memo PM-2022-07: Server room loading after Block 6 UPS fire', 'pricing_memo', 'U08', '2022-08-19', 'Pricing Memo PM-2022-07
Author: Vikram Sethi, Pricing Actuary
Date: 19 August 2022
Subject: Additional loading for tenants with server rooms

Background: On 2 August 2022 a UPS battery bank caught fire in the server room of a data-centre tenant in Block 6. The fire spread to the cable trays before it was contained. Claim CLM-0019 was paid at Rs 2.1 crore. The server room did not have a gas suppression system.

Decision: Add a 40% loading to any tenant that has a server room or is a server room / data centre occupancy, regardless of protection.

Reason: Battery fires are severe and our model has little data on them.', TRUE),
  ('D03', 'Pricing Memo PM-2020-02: LPG kitchen loading for The Hub food court', 'pricing_memo', 'U08', '2020-03-02', 'Pricing Memo PM-2020-02
Author: Vikram Sethi, Pricing Actuary
Date: 2 March 2020
Subject: Loading for food court kitchens using LPG banks

Background: On 11 February 2020 a kitchen fire started at an LPG cylinder manifold in The Hub food court. Claim CLM-0003 was paid at Rs 0.9 crore.

Decision: Add a 30% loading for food court tenants in The Hub that use LPG cylinder banks.

Reason: The occupancy factor for food courts reflects general cooking risk but our model has no variable for LPG storage. LPG manifolds in enclosed mall kitchens create an explosion and fire-spread risk not captured elsewhere. Electric-only kitchens are not loaded.', TRUE),
  ('D04', 'Pricing Memo PM-2021-04: Cap on sprinkler discount', 'pricing_memo', 'U08', '2021-05-10', 'Pricing Memo PM-2021-04
Author: Vikram Sethi, Pricing Actuary
Date: 10 May 2021
Subject: Sprinkler credit capped at 10%

Background: In April 2021 a client in another city declared working sprinklers but the system was found switched off after a fire.

Decision: Even though the model gives a 15% credit for working sprinklers, the credit applied on DLF Porur risks must not exceed 10%.

Reason: Sprinkler declarations cannot always be trusted.', TRUE),
  ('D05', 'Underwriting Circular UC-2019-05: Mandatory physical survey', 'uw_circular', 'U09', '2019-06-14', 'Underwriting Circular UC-2019-05
Author: Ramesh Pillai, Head of Underwriting
Date: 14 June 2019
Subject: Physical risk survey before every commercial fire policy

Background: A tenant declared its occupancy as IT office but was actually storing packaging material. This was found only after a claim.

Decision: Every commercial fire proposal, irrespective of sum insured, must have a physical site survey by a risk surveyor before the policy is issued.

Reason: To verify occupancy and protection before we accept the risk.', TRUE),
  ('D06', 'Actuarial Note AN-2020-01: Large loss exclusion in model data', 'actuarial_note', 'U07', '2020-01-20', 'Actuarial Note AN-2020-01
Author: Meena Krishnan, Chief Actuary
Date: 20 January 2020
Subject: Treatment of large losses in GLM training data

Background: The Block 9 electrical fire of 2019 (CLM-0001, Rs 14.2 crore) is a single event larger than all other campus losses combined. Including it in the frequency-severity model distorts relativities for every occupancy.

Decision: Exclude individual claims above Rs 10 crore from GLM training data. Large losses are priced separately through a catastrophe and large-loss load set by the Chief Actuary.

Reason: Standard actuarial practice; required for model stability. This rule must not be removed without a replacement large-loss method.', TRUE),
  ('D07', 'Pricing Memo PM-2022-10: Renewal premium change cap', 'pricing_memo', 'U08', '2022-11-02', 'Pricing Memo PM-2022-10
Author: Vikram Sethi, Pricing Actuary
Date: 2 November 2022
Subject: Cap on renewal premium changes

Decision: At renewal, the premium for an existing client cannot go up or down by more than 15% compared with the expiring premium, unless the sum insured or occupancy has changed.

Reason: Large swings after model updates caused broker complaints and lapses in 2022. A cap keeps renewals stable while the model change is phased in.', TRUE),
  ('D08', 'Underwriting Circular UC-2020-08: Minimum premium', 'uw_circular', 'U09', '2020-09-01', 'Underwriting Circular UC-2020-08
Author: Ramesh Pillai, Head of Underwriting
Date: 1 September 2020
Subject: Minimum premium for commercial fire policies

Decision: No commercial fire policy shall be issued with a premium below Rs 25,000.

Reason: In 2020 the cost of issuing and servicing a policy, including the mandatory survey, was higher than the premium for very small shops.', TRUE),
  ('D09', 'Underwriting Circular UC-2021-01: Referral for large risks', 'uw_circular', 'U09', '2021-02-15', 'Underwriting Circular UC-2021-01
Author: Ramesh Pillai, Head of Underwriting
Date: 15 February 2021
Subject: Referral of large commercial fire risks

Decision: Any proposal with a sum insured of Rs 100 crore or more must be referred to the Head of Underwriting before a quote is released.

Reason: A large risk in 2020 was quoted below our technical price by a junior underwriter.', TRUE),
  ('D10', 'Actuarial Note AN-2023-02: Campus accumulation limit for DLF Porur', 'actuarial_note', 'U07', '2023-04-03', 'Actuarial Note AN-2023-02
Author: Meena Krishnan, Chief Actuary
Date: 3 April 2023
Subject: Maximum total exposure on the DLF Porur campus

Decision: The total sum insured we hold across all policies on the DLF Porur campus must not exceed the campus accumulation limit. New business that would breach the limit must be declined or reinsured facultatively.

Reason: Many tenants sit in connected buildings with shared basements and utilities. A single large event could affect several policies at once. This protects our capital and reinsurance programme.', TRUE),
  ('D11', 'Compliance Note CN-2019-03: Valid Fire NOC before issuing a policy', 'compliance_note', 'U07', '2019-03-11', 'Compliance Note CN-2019-03
Author: Meena Krishnan, on behalf of Compliance
Date: 11 March 2019
Subject: Fire No Objection Certificate

Decision: A commercial fire policy may only be issued or renewed if the building holds a valid Fire NOC from the fire services department on the policy start date.

Reason: Legal and compliance requirement. Not a pricing choice.', TRUE),
  ('D12', 'Pricing Memo PM-2025-06: EV charging loading for basements', 'pricing_memo', 'U05', '2025-08-11', 'Pricing Memo PM-2025-06
Author: Arjun Menon, Pricing Actuary
Date: 11 August 2025
Subject: Loading for risks in blocks with basement EV charging

Background: On 24 July 2025 an electric vehicle caught fire while charging in the Block 4 basement. Smoke damage spread to two tenants'' ground-floor server and storage areas. Claim CLM-0071 was paid at Rs 1.6 crore.

Decision: Add a 20% loading for risks located in blocks that have basement EV chargers.

Reason: EV charging is new on the campus and GLM v4.2 has no EV variable because there is no history to train on. Lithium battery fires are hard to extinguish. The loading should be revisited once 2 years of EV data are available or once the estate installs dedicated fire-rated EV bays.', TRUE),
  ('D13', 'Underwriting Circular UC-2018-09: Wet-signed proposal forms', 'uw_circular', 'U09', '2018-11-20', 'Underwriting Circular UC-2018-09
Author: Ramesh Pillai, Head of Underwriting
Date: 20 November 2018
Subject: Hard-copy proposal forms

Decision: Every commercial fire proposal must be submitted as a printed proposal form signed in ink by the client, couriered to our Chennai office.

Reason: In 2018 a client disputed an emailed proposal form.', TRUE),
  ('D14', 'GLM v4.2 Commercial Fire: Model factor summary', 'model_doc', 'U03', '2026-04-15', 'GLM v4.2 Commercial Fire: Model factor summary
Prepared by: Karthik Iyer, Pricing Analyst. Reviewed by: Meena Krishnan.
Date: 15 April 2026

Technical premium = sum insured x base rate (0.40 per mille) x product of relativities.

Factors in the model: occupancy (it_office 1.00, server_room 1.35, food_court 1.40, retail 1.15, cinema 1.30, gym 1.05, bank_branch 1.00, entertainment 1.20); flood_zone (low 1.00, medium 1.10, high 1.20), trained on 2016-2025 water damage claims including the 2021 Block 2 basement flood; sprinklers (working 0.85); building_age; sum_insured_band; gas_suppression (0.90); claims_last_3y.

Not in the model: LPG storage, EV charging (no history yet), large losses above Rs 10 crore (excluded per AN-2020-01).

Important: the flood_zone factor already reflects basement flooding experience on the DLF Porur campus. Any manual flood loading applied on top of the model premium will double count flood risk. Server room occupancy is also already priced through the occupancy factor; gas suppression earns a 10% credit.', TRUE),
  ('D15', 'Claim note CLM-0007: Block 2 basement flood, November 2021', 'claim_note', 'U04', '2022-01-10', 'Claim note CLM-0007
Prepared by: Suresh Babu, Risk Surveyor
Date: 10 January 2022

Loss: Basement flooding at Block 2, DLF Porur, on 26 November 2021. Water entered through a blocked storm-water drain on the west side during heavy rain. Electrical room and tenant storage damaged. Paid: Rs 3.2 crore.

Root cause: The storm-water drain was blocked with construction debris from an adjacent site.

Follow-up (estate survey, September 2022): The estate has widened the drain, installed two automatic sump pumps and a flood barrier at the basement ramp of Blocks 1 to 3. No basement flooding has been reported on the campus since these works.', TRUE);

INSERT INTO rules (id, title, description, rule_type, tier, effect_type, effect_value, scope, overlaps_glm_factor, owner_user_id, owner_role, original_reason, source_document_id, created_on, last_renewed_on, expiry_date, review_period_months, status, line_of_business, imported_on) VALUES
  ('R01', '+25% flood loading on all DLF Porur risks', 'Add 25% to the final premium of every commercial fire risk on the campus, after the model premium.', 'loading', 'standard', 'multiplier', 1.25, '{"campus": "all"}', 'flood_zone', 'U08', 'pricing_actuary', 'One basement flood claim at Block 2 in November 2021 (CLM-0007, Rs 3.2 crore).', 'D01', '2021-12-06', NULL, '2026-12-31', 6, 'active', 'commercial_fire', '2026-07-01'),
  ('R02', '+40% loading for tenants with a server room', 'Add 40% for any tenant with a server room or server room occupancy, regardless of protection.', 'loading', 'standard', 'multiplier', 1.40, '{"has_server_room": true}', 'occupancy', 'U05', 'pricing_actuary', 'UPS battery fire in a Block 6 server room in August 2022 (CLM-0019, Rs 2.1 crore).', 'D02', '2022-08-19', NULL, '2027-01-15', 6, 'active', 'commercial_fire', '2026-07-01'),
  ('R03', '+30% loading for Hub food court kitchens using LPG', 'Add 30% for food court tenants in The Hub that use LPG cylinder banks.', 'loading', 'standard', 'multiplier', 1.30, '{"occupancy": "food_court", "uses_lpg": true}', NULL, 'U05', 'pricing_actuary', 'LPG manifold kitchen fire in The Hub food court in February 2020 (CLM-0003, Rs 0.9 crore).', 'D03', '2020-03-02', NULL, '2027-01-10', 12, 'active', 'commercial_fire', '2026-07-01'),
  ('R04', 'Sprinkler credit capped at 10%', 'Model gives 15% credit for working sprinklers; cap applied credit at 10%.', 'discount_cap', 'light', 'discount_cap', 0.90, '{"has_sprinklers": true}', 'sprinklers', 'U05', 'pricing_actuary', 'A client in another city declared sprinklers that were switched off (April 2021).', 'D04', '2021-05-10', NULL, '2026-12-30', 3, 'active', 'commercial_fire', '2026-07-01'),
  ('R05', 'Physical survey before every policy', 'Every proposal needs a site survey before issue, regardless of sum insured.', 'process', 'light', 'process', NULL, '{"campus": "all"}', NULL, 'U06', 'head_of_underwriting', 'Misdeclared occupancy found only after a claim (2019).', 'D05', '2019-06-14', NULL, '2027-02-28', 3, 'active', 'commercial_fire', '2026-07-01'),
  ('R06', 'Exclude claims above ₹10 crore from model data', 'Large single losses are removed from GLM training data and priced through a separate large-loss load.', 'data', 'critical', 'data', 100000000, '{"model": "glm_v4.2"}', NULL, 'U07', 'chief_actuary', 'The 2019 Block 9 electrical fire (Rs 14.2 crore) distorted all model relativities.', 'D06', '2020-01-20', NULL, '2026-12-31', 12, 'active', 'commercial_fire', '2026-07-01'),
  ('R07', 'Renewal premium change capped at ±15%', 'At renewal, premium cannot move more than 15% either way unless sum insured or occupancy changed.', 'capping', 'standard', 'cap_change', 0.15, '{"transaction": "renewal"}', NULL, 'U05', 'pricing_actuary', 'Broker complaints and lapses after large swings in 2022.', 'D07', '2022-11-02', '2026-09-10', '2027-09-30', 12, 'active', 'commercial_fire', '2026-07-01'),
  ('R08', 'Minimum premium ₹25,000 per policy', 'No policy may be issued below ₹25,000 premium.', 'minimum_premium', 'light', 'min_premium', 25000, '{"campus": "all"}', NULL, 'U06', 'head_of_underwriting', 'In 2020 servicing a small policy (including mandatory survey) cost more than its premium.', 'D08', '2020-09-01', NULL, '2027-03-31', 3, 'active', 'commercial_fire', '2026-07-01'),
  ('R09', 'Referral for sum insured ₹100 crore and above', 'Quotes with sum insured of ₹100 crore or more must be referred to the Head of Underwriting.', 'referral', 'standard', 'referral', 1000000000, '{"min_sum_insured": 1000000000}', NULL, 'U06', 'head_of_underwriting', 'A large risk was underpriced by a junior underwriter in 2020.', 'D09', '2021-02-15', NULL, '2027-01-31', 6, 'active', 'commercial_fire', '2026-07-01'),
  ('R10', 'Campus accumulation limit ₹600 crore', 'Total sum insured across all active policies on DLF Porur must stay below the limit.', 'accumulation', 'critical', 'accumulation', 6000000000, '{"campus": "all"}', NULL, 'U07', 'chief_actuary', 'Connected buildings and shared basements mean one event can hit many policies.', 'D10', '2023-04-03', '2026-07-01', '2027-06-30', 12, 'active', 'commercial_fire', '2026-07-01'),
  ('R11', 'Valid Fire NOC required before issue or renewal', 'Policy may only be issued or renewed if the building has a valid Fire NOC on the start date.', 'regulatory', 'critical', 'compliance', NULL, '{"campus": "all"}', NULL, 'U07', 'chief_actuary', 'Legal and compliance requirement.', 'D11', '2019-03-11', '2026-07-01', '2027-12-31', 12, 'active', 'commercial_fire', '2026-07-01'),
  ('R12', '+20% loading in blocks with basement EV charging', 'Add 20% for risks in blocks that have basement EV chargers.', 'loading', 'standard', 'multiplier', 1.20, '{"building_has_ev_chargers": true}', NULL, 'U05', 'pricing_actuary', 'EV charging fire in the Block 4 basement in July 2025 (CLM-0071, Rs 1.6 crore). No EV variable in the model yet.', 'D12', '2025-08-11', '2026-08-20', '2027-02-28', 6, 'active', 'commercial_fire', '2026-07-01'),
  ('R13', 'Wet-signed hard-copy proposal forms', 'Every proposal must be a printed form signed in ink and couriered to Chennai office.', 'process', 'light', 'process', NULL, '{"campus": "all"}', NULL, 'U06', 'head_of_underwriting', 'A client disputed an emailed proposal form in 2018.', 'D13', '2018-11-20', NULL, '2026-10-31', 3, 'lapsed', 'commercial_fire', '2026-07-01');

INSERT INTO quotes (id, tenant_id, underwriter_id, quote_date, sum_insured, model_premium, final_premium, competitor_premium, outcome, lost_reason, claims_last_3y) VALUES
  ('Q0001', 'T003', 'U01', '2024-01-31', 323700000, 142635.17, 188781.84, 203862.35, 'won', NULL, 0),
  ('Q0002', 'T010', 'U02', '2024-02-05', 108200000, 45911.42, 85071.17, 55890.47, 'lost', 'Price not competitive', 0),
  ('Q0003', 'T027', 'U01', '2024-02-06', 484200000, 188334.43, 249266.16, 268750.75, 'won', NULL, 0),
  ('Q0004', 'T014', 'U02', '2024-02-12', 255300000, 98308.47, 182159.82, 138933.37, 'lost', 'Client chose cheaper quote', 1),
  ('Q0005', 'T034', 'U01', '2024-02-24', 485900000, 165206.00, 218655.00, 222643.37, 'won', NULL, 0),
  ('Q0006', 'T036', 'U01', '2024-02-25', 80600000, 33158.84, 61441.38, 38912.22, 'won', NULL, 1),
  ('Q0007', 'T045', 'U01', '2024-03-08', 179500000, 99840.20, 132141.44, 128064.42, 'won', NULL, 1),
  ('Q0008', 'T026', 'U01', '2024-03-09', 171800000, 66823.33, 88442.64, 84432.91, 'won', NULL, 0),
  ('Q0009', 'T035', 'U02', '2024-03-10', 65400000, 24459.60, 32373.00, 32747.96, 'won', NULL, 0),
  ('Q0010', 'T052', 'U02', '2024-03-17', 49400000, 25363.30, 33569.08, 35809.99, 'won', NULL, 0),
  ('Q0011', 'T050', 'U02', '2024-03-18', 66200000, 32572.68, 43110.90, 38227.45, 'lost', 'Client chose cheaper quote', 0),
  ('Q0012', 'T037', 'U01', '2024-03-21', 132300000, 50604.75, 93767.62, 59503.61, 'won', NULL, 2),
  ('Q0013', 'T017', 'U02', '2024-04-15', 125000000, 48620.00, 64350.00, 55452.29, 'won', NULL, 0),
  ('Q0014', 'T025', 'U01', '2024-04-20', 221300000, 94684.53, 125317.76, 129574.05, 'won', NULL, 1),
  ('Q0015', 'T011', 'U01', '2024-05-01', 162300000, 68867.14, 91147.68, 85557.91, 'lost', 'Client chose cheaper quote', 0),
  ('Q0016', 'T046', 'U01', '2024-05-15', 39100000, 17565.63, 25000.00, 21800.99, 'won', NULL, 0),
  ('Q0017', 'T002', 'U02', '2024-06-01', 129800000, 56623.12, 104919.31, 76439.43, 'won', NULL, 1),
  ('Q0018', 'T033', 'U01', '2024-06-03', 901100000, 342464.86, 634567.24, 478921.62, 'lost', 'Price not competitive', 0),
  ('Q0019', 'T030', 'U02', '2024-06-04', 732100000, 206100.79, 381892.64, 255543.81, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0020', 'T018', 'U02', '2024-06-10', 526900000, 186662.11, 345873.90, 268335.72, 'lost', 'Competitor quoted lower', 1),
  ('Q0021', 'T016', 'U01', '2024-06-11', 194900000, 75808.30, 100334.52, 100974.45, 'lost', 'Client chose cheaper quote', 0),
  ('Q0022', 'T021', 'U01', '2024-06-11', 1615600000, 780477.49, 1446178.88, 895654.01, 'lost', 'Competitor quoted lower', 0),
  ('Q0023', 'T039', 'U01', '2024-06-25', 106300000, 35780.58, 66299.31, 47175.19, 'lost', 'Price not competitive', 1),
  ('Q0024', 'T028', 'U01', '2024-07-09', 64600000, 27639.50, 36581.69, 37400.74, 'won', NULL, 0),
  ('Q0025', 'T051', 'U01', '2024-07-09', 47900000, 20494.30, 27124.81, 28472.20, 'won', NULL, 0),
  ('Q0026', 'T043', 'U02', '2024-08-05', 14200000, 8505.78, 25000.00, 12195.23, 'lost', 'Client chose cheaper quote', 0),
  ('Q0027', 'T048', 'U02', '2024-08-07', 33600000, 18185.59, 25000.00, 24185.42, 'won', NULL, 1),
  ('Q0028', 'T029', 'U01', '2024-08-13', 136600000, 41799.60, 77452.20, 58814.69, 'lost', 'Client chose cheaper quote', 0),
  ('Q0029', 'T047', 'U01', '2024-08-15', 68500000, 33704.36, 44608.71, 44971.45, 'won', NULL, 0),
  ('Q0030', 'T001', 'U01', '2024-09-07', 361100000, 143203.59, 265347.84, 178161.41, 'won', NULL, 0),
  ('Q0031', 'T041', 'U01', '2024-09-16', 34700000, 20785.24, 35762.85, 28166.59, 'lost', 'Price not competitive', 0),
  ('Q0032', 'T007', 'U01', '2024-09-29', 169300000, 74600.35, 98735.76, 94659.64, 'won', NULL, 0),
  ('Q0033', 'T012', 'U02', '2024-10-19', 699300000, 300287.70, 556415.44, 430396.12, 'lost', 'Price not competitive', 1),
  ('Q0034', 'T015', 'U01', '2024-10-26', 376400000, 144940.50, 268566.22, 178649.30, 'lost', 'Broker placed with competitor on price', 1),
  ('Q0035', 'T006', 'U02', '2024-10-27', 111800000, 44337.20, 82154.22, 57219.33, 'lost', 'Price not competitive', 0),
  ('Q0036', 'T038', 'U02', '2024-11-06', 677600000, 209833.75, 388809.59, 299025.24, 'won', NULL, 1),
  ('Q0037', 'T023', 'U02', '2024-11-15', 263600000, 102529.86, 135701.28, 134822.81, 'lost', 'Price not competitive', 0),
  ('Q0038', 'T040', 'U01', '2024-11-21', 107500000, 32895.00, 60952.50, 38013.08, 'lost', 'Price not competitive', 0),
  ('Q0039', 'T020', 'U01', '2024-11-27', 198100000, 84758.27, 112180.07, 106586.00, 'won', NULL, 1),
  ('Q0040', 'T031', 'U01', '2024-12-01', 161700000, 49480.20, 91683.90, 56704.75, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0041', 'T032', 'U01', '2024-12-08', 205000000, 76670.00, 101475.00, 102894.51, 'won', NULL, 1),
  ('Q0042', 'T044', 'U02', '2025-01-24', 9700000, 5810.28, 25000.00, 9883.55, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0043', 'T042', 'U02', '2025-01-28', 37300000, 22342.64, 38442.48, 28025.66, 'lost', 'Competitor quoted lower', 0),
  ('Q0044', 'T003', 'U01', '2025-01-31', 356100000, 156911.90, 207677.52, 194009.34, 'won', NULL, 0),
  ('Q0045', 'T010', 'U01', '2025-02-05', 104000000, 50409.22, 93405.31, 63331.37, 'won', NULL, 1),
  ('Q0046', 'T027', 'U01', '2025-02-06', 431700000, 167914.03, 222239.16, 224072.06, 'lost', 'Competitor quoted lower', 0),
  ('Q0047', 'T022', 'U02', '2025-02-08', 376500000, 146443.44, 193822.20, 168809.96, 'won', NULL, 0),
  ('Q0048', 'T014', 'U01', '2025-02-12', 236600000, 82825.14, 153470.12, 103182.04, 'lost', 'Competitor quoted lower', 0),
  ('Q0049', 'T024', 'U01', '2025-02-22', 86000000, 33116.05, 61362.10, 46905.19, 'lost', 'Price not competitive', 0),
  ('Q0050', 'T034', 'U02', '2025-02-24', 449500000, 152830.00, 202275.00, 205043.12, 'won', NULL, 0),
  ('Q0051', 'T036', 'U01', '2025-02-25', 86000000, 32164.00, 59598.00, 44900.23, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0052', 'T049', 'U01', '2025-02-28', 62700000, 30850.56, 40831.62, 43601.27, 'won', NULL, 0),
  ('Q0053', 'T045', 'U01', '2025-03-09', 187800000, 94960.69, 125683.27, 118157.97, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0054', 'T026', 'U02', '2025-03-10', 177800000, 69157.09, 91531.44, 84377.82, 'lost', 'Client chose cheaper quote', 0),
  ('Q0055', 'T035', 'U01', '2025-03-11', 62100000, 23225.40, 30739.50, 27852.54, 'lost', 'Price not competitive', 0),
  ('Q0056', 'T052', 'U01', '2025-03-18', 50900000, 26133.44, 34588.38, 33649.13, 'won', NULL, 0),
  ('Q0057', 'T050', 'U01', '2025-03-19', 64800000, 31883.83, 42199.19, 38537.82, 'won', NULL, 0),
  ('Q0058', 'T037', 'U02', '2025-03-22', 136200000, 41677.20, 77225.40, 54662.84, 'lost', 'Client chose cheaper quote', 0),
  ('Q0059', 'T009', 'U02', '2025-04-07', 198100000, 87290.78, 115531.92, 107808.76, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0060', 'T017', 'U01', '2025-04-16', 126000000, 49008.96, 64864.80, 70316.69, 'won', NULL, 0),
  ('Q0061', 'T025', 'U02', '2025-04-21', 208300000, 81020.37, 107232.84, 110562.12, 'won', NULL, 0),
  ('Q0062', 'T011', 'U01', '2025-05-02', 173900000, 95784.12, 126773.10, 133917.20, 'won', NULL, 2),
  ('Q0063', 'T046', 'U02', '2025-05-16', 37400000, 16801.91, 25000.00, 21936.26, 'won', NULL, 0),
  ('Q0064', 'T002', 'U01', '2025-06-02', 127600000, 55663.41, 103141.02, 74463.14, 'lost', 'Competitor quoted lower', 1),
  ('Q0065', 'T033', 'U01', '2025-06-04', 901600000, 342654.88, 634919.34, 437414.49, 'lost', 'Client chose cheaper quote', 0),
  ('Q0066', 'T030', 'U01', '2025-06-05', 746200000, 218473.03, 404817.68, 304738.39, 'lost', 'Competitor quoted lower', 0),
  ('Q0067', 'T005', 'U01', '2025-06-11', 72200000, 38495.19, 50949.52, 55210.92, 'lost', 'Competitor quoted lower', 1),
  ('Q0068', 'T018', 'U02', '2025-06-11', 530000000, 170691.21, 316280.76, 226131.59, 'lost', 'Price not competitive', 0),
  ('Q0069', 'T016', 'U01', '2025-06-12', 199100000, 77441.94, 102496.68, 108933.83, 'won', NULL, 0),
  ('Q0070', 'T021', 'U01', '2025-06-12', 1689400000, 816129.41, 1512239.79, 1173295.16, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0071', 'T039', 'U01', '2025-06-26', 103700000, 31732.20, 58797.90, 38534.26, 'lost', 'Competitor quoted lower', 0),
  ('Q0072', 'T028', 'U01', '2025-07-10', 64700000, 27682.28, 36638.32, 35590.36, 'lost', 'Client chose cheaper quote', 0),
  ('Q0073', 'T051', 'U02', '2025-07-10', 47400000, 20280.37, 26841.67, 27441.16, 'won', NULL, 0),
  ('Q0074', 'T019', 'U01', '2025-07-23', 138600000, 59300.84, 109880.97, 71239.52, 'lost', 'Broker placed with competitor on price', 1),
  ('Q0075', 'T043', 'U02', '2025-08-06', 15900000, 10476.48, 25000.00, 12175.11, 'lost', 'Client chose cheaper quote', 1),
  ('Q0076', 'T048', 'U02', '2025-08-08', 31500000, 15499.08, 25000.00, 19130.03, 'lost', 'Price not competitive', 0),
  ('Q0077', 'T029', 'U02', '2025-08-14', 136500000, 43439.76, 96589.58, 61498.58, 'lost', 'Client chose cheaper quote', 0),
  ('Q0078', 'T047', 'U02', '2025-08-16', 62200000, 30604.54, 48607.21, 41286.52, 'won', NULL, 0),
  ('Q0079', 'T001', 'U01', '2025-09-08', 371700000, 184259.12, 341421.32, 248456.35, 'lost', 'Broker placed with competitor on price', 2),
  ('Q0080', 'T041', 'U02', '2025-09-17', 36300000, 21743.64, 44894.23, 30962.57, 'lost', 'Price not competitive', 0),
  ('Q0081', 'T008', 'U01', '2025-09-19', 406700000, 179208.29, 237187.44, 209366.38, 'lost', 'Client chose cheaper quote', 0),
  ('Q0082', 'T007', 'U01', '2025-09-30', 175000000, 84823.20, 112266.00, 105370.70, 'won', NULL, 1),
  ('Q0083', 'T004', 'U01', '2025-10-06', 367400000, 161891.14, 299974.75, 222722.53, 'lost', 'Client chose cheaper quote', 0),
  ('Q0084', 'T012', 'U01', '2025-10-20', 686800000, 278421.03, 515897.79, 384078.98, 'won', NULL, 0),
  ('Q0085', 'T015', 'U01', '2025-10-27', 385200000, 134844.65, 299831.05, 170997.41, 'lost', 'Price not competitive', 0),
  ('Q0086', 'T006', 'U01', '2025-10-28', 113800000, 49643.38, 91986.27, 59726.11, 'lost', 'Price not competitive', 1),
  ('Q0087', 'T013', 'U01', '2025-11-02', 1277400000, 555387.32, 1234920.04, 638112.00, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0088', 'T038', 'U01', '2025-11-07', 642700000, 180932.90, 335258.03, 229147.38, 'lost', 'Price not competitive', 0),
  ('Q0089', 'T023', 'U01', '2025-11-16', 296700000, 115404.43, 152741.16, 137069.43, 'won', NULL, 0),
  ('Q0090', 'T040', 'U01', '2025-11-22', 112800000, 34516.80, 63957.60, 48280.87, 'won', NULL, 0),
  ('Q0091', 'T020', 'U02', '2025-11-28', 201400000, 78336.54, 124416.86, 93932.51, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0092', 'T031', 'U02', '2025-12-02', 174800000, 55628.35, 123691.28, 77039.81, 'lost', 'Client chose cheaper quote', 0),
  ('Q0093', 'T032', 'U02', '2025-12-09', 209400000, 74043.84, 117599.04, 91262.91, 'lost', 'Price not competitive', 0),
  ('Q0094', 'T044', 'U01', '2026-01-24', 10600000, 6349.38, 25000.00, 11327.08, 'lost', 'Price not competitive', 0),
  ('Q0095', 'T042', 'U01', '2026-01-28', 39600000, 26092.37, 53873.07, 37678.43, 'lost', 'Broker placed with competitor on price', 1),
  ('Q0096', 'T003', 'U01', '2026-01-31', 359500000, 158410.08, 209660.40, 196212.22, 'lost', 'Price not competitive', 0),
  ('Q0097', 'T010', 'U01', '2026-02-05', 109400000, 53026.62, 98255.20, 71168.40, 'lost', 'Broker placed with competitor on price', 1),
  ('Q0098', 'T027', 'U01', '2026-02-06', 456600000, 177599.14, 235057.68, 250345.00, 'won', NULL, 0),
  ('Q0099', 'T022', 'U02', '2026-02-08', 344100000, 147225.25, 194856.95, 168537.25, 'lost', 'Broker placed with competitor on price', 1),
  ('Q0100', 'T014', 'U01', '2026-02-12', 227500000, 90972.88, 202280.88, 111183.15, 'lost', 'Competitor quoted lower', 1),
  ('Q0101', 'T024', 'U01', '2026-02-22', 90600000, 38376.12, 71108.69, 53972.02, 'lost', 'Price not competitive', 1),
  ('Q0102', 'T034', 'U01', '2026-02-24', 491400000, 173759.04, 229975.20, 201770.81, 'won', NULL, 0),
  ('Q0103', 'T036', 'U02', '2026-02-25', 88400000, 34384.06, 63711.65, 43823.56, 'lost', 'Competitor quoted lower', 0),
  ('Q0104', 'T049', 'U01', '2026-02-28', 59700000, 29374.45, 46653.54, 41713.53, 'lost', 'Client chose cheaper quote', 0),
  ('Q0105', 'T045', 'U02', '2026-03-09', 182700000, 92381.89, 146724.18, 112308.77, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0106', 'T026', 'U01', '2026-03-10', 170600000, 66356.58, 87824.88, 93560.14, 'won', NULL, 0),
  ('Q0107', 'T035', 'U01', '2026-03-11', 61600000, 23959.94, 31711.68, 29038.93, 'won', NULL, 0),
  ('Q0108', 'T052', 'U02', '2026-03-18', 48900000, 25106.59, 39875.17, 34884.01, 'won', NULL, 0),
  ('Q0109', 'T050', 'U01', '2026-03-19', 62800000, 30899.76, 49076.09, 44280.07, 'won', NULL, 0),
  ('Q0110', 'T037', 'U01', '2026-03-22', 135800000, 41554.80, 76998.60, 50594.23, 'lost', 'Price not competitive', 0),
  ('Q0111', 'T009', 'U01', '2026-04-07', 211100000, 93019.10, 123113.52, 117038.77, 'lost', 'Client chose cheaper quote', 0),
  ('Q0112', 'T017', 'U02', '2026-04-16', 121200000, 51856.15, 82359.76, 65478.75, 'lost', 'Competitor quoted lower', 1),
  ('Q0113', 'T025', 'U01', '2026-04-21', 227500000, 88488.40, 117117.00, 123722.72, 'won', NULL, 0),
  ('Q0114', 'T011', 'U02', '2026-05-02', 174100000, 76715.42, 101535.12, 102595.49, 'won', NULL, 0),
  ('Q0115', 'T046', 'U01', '2026-05-16', 40300000, 19915.20, 31630.02, 26906.73, 'lost', 'Competitor quoted lower', 1),
  ('Q0116', 'T002', 'U01', '2026-06-02', 127900000, 50722.07, 93985.01, 66936.29, 'lost', 'Client chose cheaper quote', 0),
  ('Q0117', 'T033', 'U01', '2026-06-04', 873300000, 345175.39, 639589.69, 414985.86, 'lost', 'Client chose cheaper quote', 0),
  ('Q0118', 'T030', 'U01', '2026-06-05', 736200000, 215545.22, 479271.15, 300826.52, 'lost', 'Client chose cheaper quote', 0),
  ('Q0119', 'T005', 'U01', '2026-06-11', 78500000, 38049.26, 50359.32, 44264.34, 'won', NULL, 0),
  ('Q0120', 'T018', 'U02', '2026-06-11', 550400000, 177261.21, 394145.51, 255926.56, 'won', NULL, 0),
  ('Q0121', 'T016', 'U01', '2026-06-12', 197000000, 87529.46, 139017.38, 100161.26, 'lost', 'Client chose cheaper quote', 1),
  ('Q0122', 'T021', 'U01', '2026-06-12', 1711800000, 826950.59, 1532290.79, 1092578.38, 'lost', 'Competitor quoted lower', 0),
  ('Q0123', 'T039', 'U01', '2026-06-26', 109300000, 33445.80, 61973.10, 44551.80, 'won', NULL, 0),
  ('Q0124', 'T028', 'U02', '2026-07-10', 68900000, 29479.28, 39016.69, 34184.09, 'won', NULL, 0),
  ('Q0125', 'T051', 'U01', '2026-07-10', 45100000, 19296.31, 30647.07, 22833.91, 'lost', 'Competitor quoted lower', 0),
  ('Q0126', 'T019', 'U02', '2026-07-23', 129900000, 55578.49, 123580.42, 65696.88, 'lost', 'Price not competitive', 1),
  ('Q0127', 'T043', 'U02', '2026-08-06', 15200000, 9104.78, 25000.00, 13584.45, 'lost', 'Price not competitive', 0),
  ('Q0128', 'T048', 'U01', '2026-08-08', 33500000, 16483.15, 26179.12, 22317.97, 'lost', 'Client chose cheaper quote', 0),
  ('Q0129', 'T029', 'U01', '2026-08-14', 130500000, 41530.32, 92343.89, 54354.24, 'won', NULL, 0),
  ('Q0130', 'T047', 'U01', '2026-08-16', 62500000, 30752.15, 48841.65, 44287.53, 'won', NULL, 0),
  ('Q0131', 'T001', 'U01', '2026-09-08', 333100000, 132099.47, 244772.54, 176781.16, 'won', NULL, 0),
  ('Q0132', 'T041', 'U01', '2026-09-17', 37700000, 22582.24, 46625.68, 26625.28, 'lost', 'Broker placed with competitor on price', 0),
  ('Q0133', 'T008', 'U02', '2026-09-19', 404200000, 195917.36, 259302.38, 237496.82, 'won', NULL, 1),
  ('Q0134', 'T007', 'U01', '2026-09-30', 160400000, 77746.52, 102899.81, 92118.22, 'lost', 'Broker placed with competitor on price', 1),
  ('Q0135', 'T004', 'U01', '2026-10-06', 341900000, 165720.30, 307069.96, 195692.31, 'lost', 'Client chose cheaper quote', 1),
  ('Q0136', 'T012', 'U01', '2026-10-20', 665300000, 269705.17, 499747.81, 318062.00, 'lost', 'Competitor quoted lower', 0),
  ('Q0137', 'T015', 'U02', '2026-10-27', 376400000, 150515.13, 334674.83, 195534.78, 'lost', 'Broker placed with competitor on price', 1),
  ('Q0138', 'T006', 'U02', '2026-10-28', 118400000, 46954.60, 87004.11, 64928.84, 'won', NULL, 0),
  ('Q0139', 'T013', 'U01', '2026-11-02', 1187000000, 535932.61, 1191661.92, 616138.51, 'won', NULL, 0),
  ('Q0140', 'T038', 'U01', '2026-11-07', 652500000, 183691.80, 340370.10, 249975.96, 'lost', 'Client chose cheaper quote', 0),
  ('Q0141', 'T023', 'U02', '2026-11-16', 284500000, 110659.12, 146460.60, 135585.64, 'won', NULL, 0),
  ('Q0142', 'T040', 'U02', '2026-11-22', 115800000, 35434.80, 65658.60, 46957.89, 'lost', 'Price not competitive', 0),
  ('Q0143', 'T020', 'U02', '2026-11-28', 192100000, 74719.22, 118671.70, 104933.11, 'pending', NULL, 0),
  ('Q0144', 'T031', 'U01', '2026-12-02', 175100000, 55723.82, 123903.56, 78476.01, 'pending', NULL, 0),
  ('Q0145', 'T032', 'U01', '2026-12-09', 199900000, 70684.64, 112263.84, 88007.24, 'pending', NULL, 0);

INSERT INTO quote_rules (quote_id, rule_id, premium_impact) VALUES
  ('Q0001', 'R01', 35658.79),
  ('Q0001', 'R04', 10487.88),
  ('Q0001', 'R05', 0.00),
  ('Q0001', 'R13', 0.00),
  ('Q0001', 'R11', 0.00),
  ('Q0002', 'R01', 11477.86),
  ('Q0002', 'R02', 22955.71),
  ('Q0002', 'R04', 4726.18),
  ('Q0002', 'R05', 0.00),
  ('Q0002', 'R13', 0.00),
  ('Q0002', 'R11', 0.00),
  ('Q0003', 'R01', 47083.61),
  ('Q0003', 'R04', 13848.12),
  ('Q0003', 'R05', 0.00),
  ('Q0003', 'R13', 0.00),
  ('Q0003', 'R11', 0.00),
  ('Q0004', 'R01', 24577.12),
  ('Q0004', 'R02', 49154.24),
  ('Q0004', 'R04', 10119.99),
  ('Q0004', 'R05', 0.00),
  ('Q0004', 'R13', 0.00),
  ('Q0004', 'R11', 0.00),
  ('Q0005', 'R01', 41301.50),
  ('Q0005', 'R04', 12147.50),
  ('Q0005', 'R05', 0.00),
  ('Q0005', 'R13', 0.00),
  ('Q0005', 'R11', 0.00),
  ('Q0006', 'R01', 8289.71),
  ('Q0006', 'R02', 16579.42),
  ('Q0006', 'R04', 3413.41),
  ('Q0006', 'R05', 0.00),
  ('Q0006', 'R13', 0.00),
  ('Q0006', 'R11', 0.00),
  ('Q0007', 'R01', 24960.05),
  ('Q0007', 'R04', 7341.19),
  ('Q0007', 'R05', 0.00),
  ('Q0007', 'R13', 0.00),
  ('Q0007', 'R11', 0.00),
  ('Q0008', 'R01', 16705.83),
  ('Q0008', 'R04', 4913.48),
  ('Q0008', 'R05', 0.00),
  ('Q0008', 'R13', 0.00),
  ('Q0008', 'R11', 0.00),
  ('Q0009', 'R01', 6114.90),
  ('Q0009', 'R04', 1798.50),
  ('Q0009', 'R05', 0.00),
  ('Q0009', 'R13', 0.00),
  ('Q0009', 'R11', 0.00),
  ('Q0010', 'R01', 6340.83),
  ('Q0010', 'R04', 1864.95),
  ('Q0010', 'R05', 0.00),
  ('Q0010', 'R13', 0.00),
  ('Q0010', 'R11', 0.00),
  ('Q0011', 'R01', 8143.17),
  ('Q0011', 'R04', 2395.05),
  ('Q0011', 'R05', 0.00),
  ('Q0011', 'R13', 0.00),
  ('Q0011', 'R11', 0.00),
  ('Q0012', 'R01', 12651.19),
  ('Q0012', 'R02', 25302.38),
  ('Q0012', 'R04', 5209.31),
  ('Q0012', 'R05', 0.00),
  ('Q0012', 'R13', 0.00),
  ('Q0012', 'R11', 0.00),
  ('Q0013', 'R01', 12155.00),
  ('Q0013', 'R04', 3575.00),
  ('Q0013', 'R05', 0.00),
  ('Q0013', 'R13', 0.00),
  ('Q0013', 'R11', 0.00),
  ('Q0014', 'R01', 23671.13),
  ('Q0014', 'R04', 6962.10),
  ('Q0014', 'R05', 0.00),
  ('Q0014', 'R13', 0.00),
  ('Q0014', 'R11', 0.00),
  ('Q0015', 'R01', 17216.78),
  ('Q0015', 'R04', 5063.76),
  ('Q0015', 'R05', 0.00),
  ('Q0015', 'R13', 0.00),
  ('Q0015', 'R11', 0.00),
  ('Q0016', 'R01', 4391.41),
  ('Q0016', 'R04', 1291.59),
  ('Q0016', 'R05', 0.00),
  ('Q0016', 'R13', 0.00),
  ('Q0016', 'R11', 0.00),
  ('Q0016', 'R08', 1751.37),
  ('Q0017', 'R01', 14155.78),
  ('Q0017', 'R02', 28311.56),
  ('Q0017', 'R04', 5828.85),
  ('Q0017', 'R05', 0.00),
  ('Q0017', 'R13', 0.00),
  ('Q0017', 'R11', 0.00),
  ('Q0018', 'R01', 85616.21),
  ('Q0018', 'R02', 171232.43),
  ('Q0018', 'R04', 35253.74),
  ('Q0018', 'R05', 0.00),
  ('Q0018', 'R13', 0.00),
  ('Q0018', 'R11', 0.00),
  ('Q0019', 'R01', 51525.20),
  ('Q0019', 'R02', 103050.40),
  ('Q0019', 'R04', 21216.26),
  ('Q0019', 'R05', 0.00),
  ('Q0019', 'R13', 0.00),
  ('Q0019', 'R11', 0.00),
  ('Q0020', 'R01', 46665.53),
  ('Q0020', 'R02', 93331.05),
  ('Q0020', 'R04', 19215.22),
  ('Q0020', 'R05', 0.00),
  ('Q0020', 'R13', 0.00),
  ('Q0020', 'R11', 0.00),
  ('Q0021', 'R01', 18952.08),
  ('Q0021', 'R04', 5574.14),
  ('Q0021', 'R05', 0.00),
  ('Q0021', 'R13', 0.00),
  ('Q0021', 'R11', 0.00),
  ('Q0022', 'R01', 195119.37),
  ('Q0022', 'R02', 390238.74),
  ('Q0022', 'R04', 80343.27),
  ('Q0022', 'R05', 0.00),
  ('Q0022', 'R09', 0.00),
  ('Q0022', 'R13', 0.00),
  ('Q0022', 'R11', 0.00),
  ('Q0023', 'R01', 8945.15),
  ('Q0023', 'R02', 17890.29),
  ('Q0023', 'R04', 3683.30),
  ('Q0023', 'R05', 0.00),
  ('Q0023', 'R13', 0.00),
  ('Q0023', 'R11', 0.00),
  ('Q0024', 'R01', 6909.87),
  ('Q0024', 'R04', 2032.32),
  ('Q0024', 'R05', 0.00),
  ('Q0024', 'R13', 0.00),
  ('Q0024', 'R11', 0.00),
  ('Q0025', 'R01', 5123.58),
  ('Q0025', 'R04', 1506.93),
  ('Q0025', 'R05', 0.00),
  ('Q0025', 'R13', 0.00),
  ('Q0025', 'R11', 0.00),
  ('Q0026', 'R01', 2126.44),
  ('Q0026', 'R04', 625.42),
  ('Q0026', 'R05', 0.00),
  ('Q0026', 'R13', 0.00),
  ('Q0026', 'R11', 0.00),
  ('Q0026', 'R08', 13742.35),
  ('Q0027', 'R01', 4546.40),
  ('Q0027', 'R04', 1337.18),
  ('Q0027', 'R05', 0.00),
  ('Q0027', 'R13', 0.00),
  ('Q0027', 'R11', 0.00),
  ('Q0027', 'R08', 930.83),
  ('Q0028', 'R01', 10449.90),
  ('Q0028', 'R02', 20899.80),
  ('Q0028', 'R04', 4302.90),
  ('Q0028', 'R05', 0.00),
  ('Q0028', 'R13', 0.00),
  ('Q0028', 'R11', 0.00),
  ('Q0029', 'R01', 8426.09),
  ('Q0029', 'R04', 2478.26),
  ('Q0029', 'R05', 0.00),
  ('Q0029', 'R13', 0.00),
  ('Q0029', 'R11', 0.00),
  ('Q0030', 'R01', 35800.90),
  ('Q0030', 'R02', 71601.80),
  ('Q0030', 'R04', 14741.55),
  ('Q0030', 'R05', 0.00),
  ('Q0030', 'R13', 0.00),
  ('Q0030', 'R11', 0.00),
  ('Q0031', 'R01', 5196.31),
  ('Q0031', 'R03', 7794.47),
  ('Q0031', 'R04', 1986.82),
  ('Q0031', 'R05', 0.00),
  ('Q0031', 'R13', 0.00),
  ('Q0031', 'R11', 0.00),
  ('Q0032', 'R01', 18650.09),
  ('Q0032', 'R04', 5485.32),
  ('Q0032', 'R05', 0.00),
  ('Q0032', 'R13', 0.00),
  ('Q0032', 'R11', 0.00),
  ('Q0033', 'R01', 75071.92),
  ('Q0033', 'R02', 150143.85),
  ('Q0033', 'R04', 30911.97),
  ('Q0033', 'R05', 0.00),
  ('Q0033', 'R13', 0.00),
  ('Q0033', 'R11', 0.00),
  ('Q0034', 'R01', 36235.12),
  ('Q0034', 'R02', 72470.25),
  ('Q0034', 'R04', 14920.35),
  ('Q0034', 'R05', 0.00),
  ('Q0034', 'R13', 0.00),
  ('Q0034', 'R11', 0.00),
  ('Q0035', 'R01', 11084.30),
  ('Q0035', 'R02', 22168.60),
  ('Q0035', 'R04', 4564.12),
  ('Q0035', 'R05', 0.00),
  ('Q0035', 'R13', 0.00),
  ('Q0035', 'R11', 0.00),
  ('Q0036', 'R01', 52458.44),
  ('Q0036', 'R02', 104916.87),
  ('Q0036', 'R04', 21600.53),
  ('Q0036', 'R05', 0.00),
  ('Q0036', 'R13', 0.00),
  ('Q0036', 'R11', 0.00),
  ('Q0037', 'R01', 25632.46),
  ('Q0037', 'R04', 7538.96),
  ('Q0037', 'R05', 0.00),
  ('Q0037', 'R13', 0.00),
  ('Q0037', 'R11', 0.00),
  ('Q0038', 'R01', 8223.75),
  ('Q0038', 'R02', 16447.50),
  ('Q0038', 'R04', 3386.25),
  ('Q0038', 'R05', 0.00),
  ('Q0038', 'R13', 0.00),
  ('Q0038', 'R11', 0.00),
  ('Q0039', 'R01', 21189.57),
  ('Q0039', 'R04', 6232.23),
  ('Q0039', 'R05', 0.00),
  ('Q0039', 'R13', 0.00),
  ('Q0039', 'R11', 0.00),
  ('Q0040', 'R01', 12370.05),
  ('Q0040', 'R02', 24740.10),
  ('Q0040', 'R04', 5093.55),
  ('Q0040', 'R05', 0.00),
  ('Q0040', 'R13', 0.00),
  ('Q0040', 'R11', 0.00),
  ('Q0041', 'R01', 19167.50),
  ('Q0041', 'R04', 5637.50),
  ('Q0041', 'R05', 0.00),
  ('Q0041', 'R13', 0.00),
  ('Q0041', 'R11', 0.00),
  ('Q0042', 'R01', 1452.57),
  ('Q0042', 'R03', 2178.86),
  ('Q0042', 'R04', 555.39),
  ('Q0042', 'R05', 0.00),
  ('Q0042', 'R13', 0.00),
  ('Q0042', 'R11', 0.00),
  ('Q0042', 'R08', 15002.89),
  ('Q0043', 'R01', 5585.66),
  ('Q0043', 'R03', 8378.49),
  ('Q0043', 'R04', 2135.69),
  ('Q0043', 'R05', 0.00),
  ('Q0043', 'R13', 0.00),
  ('Q0043', 'R11', 0.00),
  ('Q0044', 'R01', 39227.98),
  ('Q0044', 'R04', 11537.64),
  ('Q0044', 'R05', 0.00),
  ('Q0044', 'R13', 0.00),
  ('Q0044', 'R11', 0.00),
  ('Q0045', 'R01', 12602.30),
  ('Q0045', 'R02', 25204.61),
  ('Q0045', 'R04', 5189.18),
  ('Q0045', 'R05', 0.00),
  ('Q0045', 'R13', 0.00),
  ('Q0045', 'R11', 0.00),
  ('Q0046', 'R01', 41978.51),
  ('Q0046', 'R04', 12346.62),
  ('Q0046', 'R05', 0.00),
  ('Q0046', 'R13', 0.00),
  ('Q0046', 'R11', 0.00),
  ('Q0047', 'R01', 36610.86),
  ('Q0047', 'R04', 10767.90),
  ('Q0047', 'R05', 0.00),
  ('Q0047', 'R13', 0.00),
  ('Q0047', 'R11', 0.00),
  ('Q0048', 'R01', 20706.29),
  ('Q0048', 'R02', 41412.57),
  ('Q0048', 'R04', 8526.12),
  ('Q0048', 'R05', 0.00),
  ('Q0048', 'R13', 0.00),
  ('Q0048', 'R11', 0.00),
  ('Q0049', 'R01', 8279.01),
  ('Q0049', 'R02', 16558.03),
  ('Q0049', 'R04', 3409.01),
  ('Q0049', 'R05', 0.00),
  ('Q0049', 'R13', 0.00),
  ('Q0049', 'R11', 0.00),
  ('Q0050', 'R01', 38207.50),
  ('Q0050', 'R04', 11237.50),
  ('Q0050', 'R05', 0.00),
  ('Q0050', 'R13', 0.00),
  ('Q0050', 'R11', 0.00),
  ('Q0051', 'R01', 8041.00),
  ('Q0051', 'R02', 16082.00),
  ('Q0051', 'R04', 3311.00),
  ('Q0051', 'R05', 0.00),
  ('Q0051', 'R13', 0.00),
  ('Q0051', 'R11', 0.00),
  ('Q0052', 'R01', 7712.64),
  ('Q0052', 'R04', 2268.42),
  ('Q0052', 'R05', 0.00),
  ('Q0052', 'R13', 0.00),
  ('Q0052', 'R11', 0.00),
  ('Q0053', 'R01', 23740.17),
  ('Q0053', 'R04', 6982.40),
  ('Q0053', 'R05', 0.00),
  ('Q0053', 'R13', 0.00),
  ('Q0053', 'R11', 0.00),
  ('Q0054', 'R01', 17289.27),
  ('Q0054', 'R04', 5085.08),
  ('Q0054', 'R05', 0.00),
  ('Q0054', 'R13', 0.00),
  ('Q0054', 'R11', 0.00),
  ('Q0055', 'R01', 5806.35),
  ('Q0055', 'R04', 1707.75),
  ('Q0055', 'R05', 0.00),
  ('Q0055', 'R13', 0.00),
  ('Q0055', 'R11', 0.00),
  ('Q0056', 'R01', 6533.36),
  ('Q0056', 'R04', 1921.58),
  ('Q0056', 'R05', 0.00),
  ('Q0056', 'R13', 0.00),
  ('Q0056', 'R11', 0.00),
  ('Q0057', 'R01', 7970.96),
  ('Q0057', 'R04', 2344.40),
  ('Q0057', 'R05', 0.00),
  ('Q0057', 'R13', 0.00),
  ('Q0057', 'R11', 0.00),
  ('Q0058', 'R01', 10419.30),
  ('Q0058', 'R02', 20838.60),
  ('Q0058', 'R04', 4290.30),
  ('Q0058', 'R05', 0.00),
  ('Q0058', 'R13', 0.00),
  ('Q0058', 'R11', 0.00),
  ('Q0059', 'R01', 21822.70),
  ('Q0059', 'R04', 6418.44),
  ('Q0059', 'R05', 0.00),
  ('Q0059', 'R13', 0.00),
  ('Q0059', 'R11', 0.00),
  ('Q0060', 'R01', 12252.24),
  ('Q0060', 'R04', 3603.60),
  ('Q0060', 'R05', 0.00),
  ('Q0060', 'R13', 0.00),
  ('Q0060', 'R11', 0.00),
  ('Q0061', 'R01', 20255.09),
  ('Q0061', 'R04', 5957.38),
  ('Q0061', 'R05', 0.00),
  ('Q0061', 'R13', 0.00),
  ('Q0061', 'R11', 0.00),
  ('Q0062', 'R01', 23946.03),
  ('Q0062', 'R04', 7042.95),
  ('Q0062', 'R05', 0.00),
  ('Q0062', 'R13', 0.00),
  ('Q0062', 'R11', 0.00),
  ('Q0063', 'R01', 4200.48),
  ('Q0063', 'R04', 1235.43),
  ('Q0063', 'R05', 0.00),
  ('Q0063', 'R13', 0.00),
  ('Q0063', 'R11', 0.00),
  ('Q0063', 'R08', 2762.18),
  ('Q0064', 'R01', 13915.85),
  ('Q0064', 'R02', 27831.70),
  ('Q0064', 'R04', 5730.06),
  ('Q0064', 'R05', 0.00),
  ('Q0064', 'R13', 0.00),
  ('Q0064', 'R11', 0.00),
  ('Q0065', 'R01', 85663.72),
  ('Q0065', 'R02', 171327.44),
  ('Q0065', 'R04', 35273.30),
  ('Q0065', 'R05', 0.00),
  ('Q0065', 'R13', 0.00),
  ('Q0065', 'R11', 0.00),
  ('Q0066', 'R01', 54618.26),
  ('Q0066', 'R02', 109236.52),
  ('Q0066', 'R04', 22489.87),
  ('Q0066', 'R05', 0.00),
  ('Q0066', 'R13', 0.00),
  ('Q0066', 'R11', 0.00),
  ('Q0067', 'R01', 9623.80),
  ('Q0067', 'R04', 2830.53),
  ('Q0067', 'R05', 0.00),
  ('Q0067', 'R13', 0.00),
  ('Q0067', 'R11', 0.00),
  ('Q0068', 'R01', 42672.80),
  ('Q0068', 'R02', 85345.60),
  ('Q0068', 'R04', 17571.15),
  ('Q0068', 'R05', 0.00),
  ('Q0068', 'R13', 0.00),
  ('Q0068', 'R11', 0.00),
  ('Q0069', 'R01', 19360.48),
  ('Q0069', 'R04', 5694.26),
  ('Q0069', 'R05', 0.00),
  ('Q0069', 'R13', 0.00),
  ('Q0069', 'R11', 0.00),
  ('Q0070', 'R01', 204032.35),
  ('Q0070', 'R02', 408064.70),
  ('Q0070', 'R04', 84013.32),
  ('Q0070', 'R05', 0.00),
  ('Q0070', 'R09', 0.00),
  ('Q0070', 'R13', 0.00),
  ('Q0070', 'R11', 0.00),
  ('Q0071', 'R01', 7933.05),
  ('Q0071', 'R02', 15866.10),
  ('Q0071', 'R04', 3266.55),
  ('Q0071', 'R05', 0.00),
  ('Q0071', 'R13', 0.00),
  ('Q0071', 'R11', 0.00),
  ('Q0072', 'R01', 6920.57),
  ('Q0072', 'R04', 2035.46),
  ('Q0072', 'R05', 0.00),
  ('Q0072', 'R13', 0.00),
  ('Q0072', 'R11', 0.00),
  ('Q0073', 'R01', 5070.09),
  ('Q0073', 'R04', 1491.20),
  ('Q0073', 'R05', 0.00),
  ('Q0073', 'R13', 0.00),
  ('Q0073', 'R11', 0.00),
  ('Q0074', 'R01', 14825.21),
  ('Q0074', 'R02', 29650.42),
  ('Q0074', 'R04', 6104.50),
  ('Q0074', 'R05', 0.00),
  ('Q0074', 'R13', 0.00),
  ('Q0074', 'R11', 0.00),
  ('Q0075', 'R01', 2619.12),
  ('Q0075', 'R04', 770.33),
  ('Q0075', 'R05', 0.00),
  ('Q0075', 'R13', 0.00),
  ('Q0075', 'R11', 0.00),
  ('Q0075', 'R08', 11134.07),
  ('Q0076', 'R01', 3874.77),
  ('Q0076', 'R04', 1139.64),
  ('Q0076', 'R05', 0.00),
  ('Q0076', 'R13', 0.00),
  ('Q0076', 'R11', 0.00),
  ('Q0076', 'R08', 4486.51),
  ('Q0077', 'R01', 10859.94),
  ('Q0077', 'R02', 21719.88),
  ('Q0077', 'R04', 4471.74),
  ('Q0077', 'R12', 16098.26),
  ('Q0077', 'R05', 0.00),
  ('Q0077', 'R13', 0.00),
  ('Q0077', 'R11', 0.00),
  ('Q0078', 'R01', 7651.13),
  ('Q0078', 'R04', 2250.33),
  ('Q0078', 'R12', 8101.20),
  ('Q0078', 'R05', 0.00),
  ('Q0078', 'R13', 0.00),
  ('Q0078', 'R11', 0.00),
  ('Q0079', 'R01', 46064.78),
  ('Q0079', 'R02', 92129.56),
  ('Q0079', 'R04', 18967.85),
  ('Q0079', 'R05', 0.00),
  ('Q0079', 'R13', 0.00),
  ('Q0079', 'R11', 0.00),
  ('Q0080', 'R01', 5435.91),
  ('Q0080', 'R03', 8153.87),
  ('Q0080', 'R04', 2078.44),
  ('Q0080', 'R12', 7482.37),
  ('Q0080', 'R05', 0.00),
  ('Q0080', 'R13', 0.00),
  ('Q0080', 'R11', 0.00),
  ('Q0081', 'R01', 44802.07),
  ('Q0081', 'R04', 13177.08),
  ('Q0081', 'R05', 0.00),
  ('Q0081', 'R13', 0.00),
  ('Q0081', 'R11', 0.00),
  ('Q0082', 'R01', 21205.80),
  ('Q0082', 'R04', 6237.00),
  ('Q0082', 'R05', 0.00),
  ('Q0082', 'R13', 0.00),
  ('Q0082', 'R11', 0.00),
  ('Q0083', 'R01', 40472.78),
  ('Q0083', 'R02', 80945.57),
  ('Q0083', 'R04', 16665.26),
  ('Q0083', 'R05', 0.00),
  ('Q0083', 'R13', 0.00),
  ('Q0083', 'R11', 0.00),
  ('Q0084', 'R01', 69605.26),
  ('Q0084', 'R02', 139210.51),
  ('Q0084', 'R04', 28660.99),
  ('Q0084', 'R05', 0.00),
  ('Q0084', 'R13', 0.00),
  ('Q0084', 'R11', 0.00),
  ('Q0085', 'R01', 33711.16),
  ('Q0085', 'R02', 67422.33),
  ('Q0085', 'R04', 13881.07),
  ('Q0085', 'R12', 49971.84),
  ('Q0085', 'R05', 0.00),
  ('Q0085', 'R13', 0.00),
  ('Q0085', 'R11', 0.00),
  ('Q0086', 'R01', 12410.85),
  ('Q0086', 'R02', 24821.69),
  ('Q0086', 'R04', 5110.35),
  ('Q0086', 'R05', 0.00),
  ('Q0086', 'R13', 0.00),
  ('Q0086', 'R11', 0.00),
  ('Q0087', 'R01', 138846.83),
  ('Q0087', 'R02', 277693.66),
  ('Q0087', 'R04', 57172.22),
  ('Q0087', 'R12', 205820.01),
  ('Q0087', 'R05', 0.00),
  ('Q0087', 'R09', 0.00),
  ('Q0087', 'R13', 0.00),
  ('Q0087', 'R11', 0.00),
  ('Q0088', 'R01', 45233.23),
  ('Q0088', 'R02', 90466.45),
  ('Q0088', 'R04', 18625.45),
  ('Q0088', 'R05', 0.00),
  ('Q0088', 'R13', 0.00),
  ('Q0088', 'R11', 0.00),
  ('Q0089', 'R01', 28851.11),
  ('Q0089', 'R04', 8485.62),
  ('Q0089', 'R05', 0.00),
  ('Q0089', 'R13', 0.00),
  ('Q0089', 'R11', 0.00),
  ('Q0090', 'R01', 8629.20),
  ('Q0090', 'R02', 17258.40),
  ('Q0090', 'R04', 3553.20),
  ('Q0090', 'R05', 0.00),
  ('Q0090', 'R13', 0.00),
  ('Q0090', 'R11', 0.00),
  ('Q0091', 'R01', 19584.14),
  ('Q0091', 'R04', 5760.04),
  ('Q0091', 'R12', 20736.14),
  ('Q0091', 'R05', 0.00),
  ('Q0091', 'R13', 0.00),
  ('Q0091', 'R11', 0.00),
  ('Q0092', 'R01', 13907.09),
  ('Q0092', 'R02', 27814.18),
  ('Q0092', 'R04', 5726.45),
  ('Q0092', 'R12', 20615.21),
  ('Q0092', 'R05', 0.00),
  ('Q0092', 'R13', 0.00),
  ('Q0092', 'R11', 0.00),
  ('Q0093', 'R01', 18510.96),
  ('Q0093', 'R04', 5444.40),
  ('Q0093', 'R12', 19599.84),
  ('Q0093', 'R05', 0.00),
  ('Q0093', 'R13', 0.00),
  ('Q0093', 'R11', 0.00),
  ('Q0094', 'R01', 1587.35),
  ('Q0094', 'R03', 2381.02),
  ('Q0094', 'R04', 606.93),
  ('Q0094', 'R12', 2184.93),
  ('Q0094', 'R05', 0.00),
  ('Q0094', 'R13', 0.00),
  ('Q0094', 'R11', 0.00),
  ('Q0094', 'R08', 11890.39),
  ('Q0095', 'R01', 6523.09),
  ('Q0095', 'R03', 9784.64),
  ('Q0095', 'R04', 2494.12),
  ('Q0095', 'R12', 8978.85),
  ('Q0095', 'R05', 0.00),
  ('Q0095', 'R13', 0.00),
  ('Q0095', 'R11', 0.00),
  ('Q0096', 'R01', 39602.52),
  ('Q0096', 'R04', 11647.80),
  ('Q0096', 'R05', 0.00),
  ('Q0096', 'R13', 0.00),
  ('Q0096', 'R11', 0.00),
  ('Q0097', 'R01', 13256.65),
  ('Q0097', 'R02', 26513.31),
  ('Q0097', 'R04', 5458.62),
  ('Q0097', 'R05', 0.00),
  ('Q0097', 'R13', 0.00),
  ('Q0097', 'R11', 0.00),
  ('Q0098', 'R01', 44399.78),
  ('Q0098', 'R04', 13058.76),
  ('Q0098', 'R05', 0.00),
  ('Q0098', 'R13', 0.00),
  ('Q0098', 'R11', 0.00),
  ('Q0099', 'R01', 36806.31),
  ('Q0099', 'R04', 10825.39),
  ('Q0099', 'R05', 0.00),
  ('Q0099', 'R13', 0.00),
  ('Q0099', 'R11', 0.00),
  ('Q0100', 'R01', 22743.22),
  ('Q0100', 'R02', 45486.44),
  ('Q0100', 'R04', 9364.86),
  ('Q0100', 'R12', 33713.48),
  ('Q0100', 'R05', 0.00),
  ('Q0100', 'R13', 0.00),
  ('Q0100', 'R11', 0.00),
  ('Q0101', 'R01', 9594.03),
  ('Q0101', 'R02', 19188.06),
  ('Q0101', 'R04', 3950.48),
  ('Q0101', 'R05', 0.00),
  ('Q0101', 'R13', 0.00),
  ('Q0101', 'R11', 0.00),
  ('Q0102', 'R01', 43439.76),
  ('Q0102', 'R04', 12776.40),
  ('Q0102', 'R05', 0.00),
  ('Q0102', 'R13', 0.00),
  ('Q0102', 'R11', 0.00),
  ('Q0103', 'R01', 8596.02),
  ('Q0103', 'R02', 17192.03),
  ('Q0103', 'R04', 3539.54),
  ('Q0103', 'R05', 0.00),
  ('Q0103', 'R13', 0.00),
  ('Q0103', 'R11', 0.00),
  ('Q0104', 'R01', 7343.61),
  ('Q0104', 'R04', 2159.89),
  ('Q0104', 'R12', 7775.59),
  ('Q0104', 'R05', 0.00),
  ('Q0104', 'R13', 0.00),
  ('Q0104', 'R11', 0.00),
  ('Q0105', 'R01', 23095.47),
  ('Q0105', 'R04', 6792.79),
  ('Q0105', 'R12', 24454.03),
  ('Q0105', 'R05', 0.00),
  ('Q0105', 'R13', 0.00),
  ('Q0105', 'R11', 0.00),
  ('Q0106', 'R01', 16589.14),
  ('Q0106', 'R04', 4879.16),
  ('Q0106', 'R05', 0.00),
  ('Q0106', 'R13', 0.00),
  ('Q0106', 'R11', 0.00),
  ('Q0107', 'R01', 5989.98),
  ('Q0107', 'R04', 1761.76),
  ('Q0107', 'R05', 0.00),
  ('Q0107', 'R13', 0.00),
  ('Q0107', 'R11', 0.00),
  ('Q0108', 'R01', 6276.65),
  ('Q0108', 'R04', 1846.07),
  ('Q0108', 'R12', 6645.86),
  ('Q0108', 'R05', 0.00),
  ('Q0108', 'R13', 0.00),
  ('Q0108', 'R11', 0.00),
  ('Q0109', 'R01', 7724.94),
  ('Q0109', 'R04', 2272.04),
  ('Q0109', 'R12', 8179.35),
  ('Q0109', 'R05', 0.00),
  ('Q0109', 'R13', 0.00),
  ('Q0109', 'R11', 0.00),
  ('Q0110', 'R01', 10388.70),
  ('Q0110', 'R02', 20777.40),
  ('Q0110', 'R04', 4277.70),
  ('Q0110', 'R05', 0.00),
  ('Q0110', 'R13', 0.00),
  ('Q0110', 'R11', 0.00),
  ('Q0111', 'R01', 23254.78),
  ('Q0111', 'R04', 6839.64),
  ('Q0111', 'R05', 0.00),
  ('Q0111', 'R13', 0.00),
  ('Q0111', 'R11', 0.00),
  ('Q0112', 'R01', 12964.04),
  ('Q0112', 'R04', 3812.95),
  ('Q0112', 'R12', 13726.63),
  ('Q0112', 'R05', 0.00),
  ('Q0112', 'R13', 0.00),
  ('Q0112', 'R11', 0.00),
  ('Q0113', 'R01', 22122.10),
  ('Q0113', 'R04', 6506.50),
  ('Q0113', 'R05', 0.00),
  ('Q0113', 'R13', 0.00),
  ('Q0113', 'R11', 0.00),
  ('Q0114', 'R01', 19178.86),
  ('Q0114', 'R04', 5640.84),
  ('Q0114', 'R05', 0.00),
  ('Q0114', 'R13', 0.00),
  ('Q0114', 'R11', 0.00),
  ('Q0115', 'R01', 4978.80),
  ('Q0115', 'R04', 1464.35),
  ('Q0115', 'R12', 5271.67),
  ('Q0115', 'R05', 0.00),
  ('Q0115', 'R13', 0.00),
  ('Q0115', 'R11', 0.00),
  ('Q0116', 'R01', 12680.52),
  ('Q0116', 'R02', 25361.04),
  ('Q0116', 'R04', 5221.39),
  ('Q0116', 'R05', 0.00),
  ('Q0116', 'R13', 0.00),
  ('Q0116', 'R11', 0.00),
  ('Q0117', 'R01', 86293.85),
  ('Q0117', 'R02', 172587.69),
  ('Q0117', 'R04', 35532.76),
  ('Q0117', 'R05', 0.00),
  ('Q0117', 'R13', 0.00),
  ('Q0117', 'R11', 0.00),
  ('Q0118', 'R01', 53886.31),
  ('Q0118', 'R02', 107772.61),
  ('Q0118', 'R04', 22188.48),
  ('Q0118', 'R12', 79878.52),
  ('Q0118', 'R05', 0.00),
  ('Q0118', 'R13', 0.00),
  ('Q0118', 'R11', 0.00),
  ('Q0119', 'R01', 9512.32),
  ('Q0119', 'R04', 2797.74),
  ('Q0119', 'R05', 0.00),
  ('Q0119', 'R13', 0.00),
  ('Q0119', 'R11', 0.00),
  ('Q0120', 'R01', 44315.30),
  ('Q0120', 'R02', 88630.60),
  ('Q0120', 'R04', 18247.48),
  ('Q0120', 'R12', 65690.92),
  ('Q0120', 'R05', 0.00),
  ('Q0120', 'R13', 0.00),
  ('Q0120', 'R11', 0.00),
  ('Q0121', 'R01', 21882.37),
  ('Q0121', 'R04', 6435.99),
  ('Q0121', 'R12', 23169.56),
  ('Q0121', 'R05', 0.00),
  ('Q0121', 'R13', 0.00),
  ('Q0121', 'R11', 0.00),
  ('Q0122', 'R01', 206737.65),
  ('Q0122', 'R02', 413475.29),
  ('Q0122', 'R04', 85127.27),
  ('Q0122', 'R05', 0.00),
  ('Q0122', 'R09', 0.00),
  ('Q0122', 'R13', 0.00),
  ('Q0122', 'R11', 0.00),
  ('Q0123', 'R01', 8361.45),
  ('Q0123', 'R02', 16722.90),
  ('Q0123', 'R04', 3442.95),
  ('Q0123', 'R05', 0.00),
  ('Q0123', 'R13', 0.00),
  ('Q0123', 'R11', 0.00),
  ('Q0124', 'R01', 7369.82),
  ('Q0124', 'R04', 2167.59),
  ('Q0124', 'R05', 0.00),
  ('Q0124', 'R13', 0.00),
  ('Q0124', 'R11', 0.00),
  ('Q0125', 'R01', 4824.08),
  ('Q0125', 'R04', 1418.85),
  ('Q0125', 'R12', 5107.85),
  ('Q0125', 'R05', 0.00),
  ('Q0125', 'R13', 0.00),
  ('Q0125', 'R11', 0.00),
  ('Q0126', 'R01', 13894.62),
  ('Q0126', 'R02', 27789.25),
  ('Q0126', 'R04', 5721.32),
  ('Q0126', 'R12', 20596.74),
  ('Q0126', 'R05', 0.00),
  ('Q0126', 'R13', 0.00),
  ('Q0126', 'R11', 0.00),
  ('Q0127', 'R01', 2276.19),
  ('Q0127', 'R04', 669.47),
  ('Q0127', 'R12', 2410.09),
  ('Q0127', 'R05', 0.00),
  ('Q0127', 'R13', 0.00),
  ('Q0127', 'R11', 0.00),
  ('Q0127', 'R08', 10539.47),
  ('Q0128', 'R01', 4120.79),
  ('Q0128', 'R04', 1212.00),
  ('Q0128', 'R12', 4363.19),
  ('Q0128', 'R05', 0.00),
  ('Q0128', 'R13', 0.00),
  ('Q0128', 'R11', 0.00),
  ('Q0129', 'R01', 10382.58),
  ('Q0129', 'R02', 20765.16),
  ('Q0129', 'R04', 4275.18),
  ('Q0129', 'R12', 15390.65),
  ('Q0129', 'R05', 0.00),
  ('Q0129', 'R13', 0.00),
  ('Q0129', 'R11', 0.00),
  ('Q0130', 'R01', 7688.04),
  ('Q0130', 'R04', 2261.19),
  ('Q0130', 'R12', 8140.28),
  ('Q0130', 'R05', 0.00),
  ('Q0130', 'R13', 0.00),
  ('Q0130', 'R11', 0.00),
  ('Q0131', 'R01', 33024.87),
  ('Q0131', 'R02', 66049.73),
  ('Q0131', 'R04', 13598.47),
  ('Q0131', 'R05', 0.00),
  ('Q0131', 'R13', 0.00),
  ('Q0131', 'R11', 0.00),
  ('Q0132', 'R01', 5645.56),
  ('Q0132', 'R03', 8468.34),
  ('Q0132', 'R04', 2158.60),
  ('Q0132', 'R12', 7770.95),
  ('Q0132', 'R05', 0.00),
  ('Q0132', 'R13', 0.00),
  ('Q0132', 'R11', 0.00),
  ('Q0133', 'R01', 48979.34),
  ('Q0133', 'R04', 14405.69),
  ('Q0133', 'R05', 0.00),
  ('Q0133', 'R13', 0.00),
  ('Q0133', 'R11', 0.00),
  ('Q0134', 'R01', 19436.63),
  ('Q0134', 'R04', 5716.66),
  ('Q0134', 'R05', 0.00),
  ('Q0134', 'R13', 0.00),
  ('Q0134', 'R11', 0.00),
  ('Q0135', 'R01', 41430.07),
  ('Q0135', 'R02', 82860.15),
  ('Q0135', 'R04', 17059.44),
  ('Q0135', 'R05', 0.00),
  ('Q0135', 'R13', 0.00),
  ('Q0135', 'R11', 0.00),
  ('Q0136', 'R01', 67426.29),
  ('Q0136', 'R02', 134852.58),
  ('Q0136', 'R04', 27763.77),
  ('Q0136', 'R05', 0.00),
  ('Q0136', 'R13', 0.00),
  ('Q0136', 'R11', 0.00),
  ('Q0137', 'R01', 37628.78),
  ('Q0137', 'R02', 75257.57),
  ('Q0137', 'R04', 15494.20),
  ('Q0137', 'R12', 55779.14),
  ('Q0137', 'R05', 0.00),
  ('Q0137', 'R13', 0.00),
  ('Q0137', 'R11', 0.00),
  ('Q0138', 'R01', 11738.65),
  ('Q0138', 'R02', 23477.30),
  ('Q0138', 'R04', 4833.56),
  ('Q0138', 'R05', 0.00),
  ('Q0138', 'R13', 0.00),
  ('Q0138', 'R11', 0.00),
  ('Q0139', 'R01', 133983.15),
  ('Q0139', 'R02', 267966.30),
  ('Q0139', 'R04', 55169.53),
  ('Q0139', 'R12', 198610.32),
  ('Q0139', 'R05', 0.00),
  ('Q0139', 'R09', 0.00),
  ('Q0139', 'R11', 0.00),
  ('Q0140', 'R01', 45922.95),
  ('Q0140', 'R02', 91845.90),
  ('Q0140', 'R04', 18909.45),
  ('Q0140', 'R05', 0.00),
  ('Q0140', 'R11', 0.00),
  ('Q0141', 'R01', 27664.78),
  ('Q0141', 'R04', 8136.70),
  ('Q0141', 'R05', 0.00),
  ('Q0141', 'R11', 0.00),
  ('Q0142', 'R01', 8858.70),
  ('Q0142', 'R02', 17717.40),
  ('Q0142', 'R04', 3647.70),
  ('Q0142', 'R05', 0.00),
  ('Q0142', 'R11', 0.00),
  ('Q0143', 'R01', 18679.80),
  ('Q0143', 'R04', 5494.06),
  ('Q0143', 'R12', 19778.62),
  ('Q0143', 'R05', 0.00),
  ('Q0143', 'R11', 0.00),
  ('Q0144', 'R01', 13930.96),
  ('Q0144', 'R02', 27861.91),
  ('Q0144', 'R04', 5736.28),
  ('Q0144', 'R12', 20650.59),
  ('Q0144', 'R05', 0.00),
  ('Q0144', 'R11', 0.00),
  ('Q0145', 'R01', 17671.16),
  ('Q0145', 'R04', 5197.40),
  ('Q0145', 'R12', 18710.64),
  ('Q0145', 'R05', 0.00),
  ('Q0145', 'R11', 0.00);

INSERT INTO policies (id, tenant_id, quote_id, sum_insured, model_premium, final_premium, start_date, end_date, status) VALUES
  ('P0001', 'T003', 'Q0001', 323700000, 142635.17, 188781.84, '2024-02-10', '2025-02-08', 'expired'),
  ('P0002', 'T027', 'Q0003', 484200000, 188334.43, 249266.16, '2024-02-16', '2025-02-14', 'expired'),
  ('P0003', 'T034', 'Q0005', 485900000, 165206.00, 218655.00, '2024-03-05', '2025-03-04', 'expired'),
  ('P0004', 'T036', 'Q0006', 80600000, 33158.84, 61441.38, '2024-03-06', '2025-03-05', 'expired'),
  ('P0005', 'T045', 'Q0007', 179500000, 99840.20, 132141.44, '2024-03-18', '2025-03-17', 'expired'),
  ('P0006', 'T026', 'Q0008', 171800000, 66823.33, 88442.64, '2024-03-19', '2025-03-18', 'expired'),
  ('P0007', 'T035', 'Q0009', 65400000, 24459.60, 32373.00, '2024-03-20', '2025-03-19', 'expired'),
  ('P0008', 'T052', 'Q0010', 49400000, 25363.30, 33569.08, '2024-03-27', '2025-03-26', 'expired'),
  ('P0009', 'T037', 'Q0012', 132300000, 50604.75, 93767.62, '2024-03-31', '2025-03-30', 'expired'),
  ('P0010', 'T017', 'Q0013', 125000000, 48620.00, 64350.00, '2024-04-25', '2025-04-24', 'expired'),
  ('P0011', 'T025', 'Q0014', 221300000, 94684.53, 125317.76, '2024-04-30', '2025-04-29', 'expired'),
  ('P0012', 'T046', 'Q0016', 39100000, 17565.63, 25000.00, '2024-05-25', '2025-05-24', 'expired'),
  ('P0013', 'T002', 'Q0017', 129800000, 56623.12, 104919.31, '2024-06-11', '2025-06-10', 'expired'),
  ('P0014', 'T028', 'Q0024', 64600000, 27639.50, 36581.69, '2024-07-19', '2025-07-18', 'expired'),
  ('P0015', 'T051', 'Q0025', 47900000, 20494.30, 27124.81, '2024-07-19', '2025-07-18', 'expired'),
  ('P0016', 'T048', 'Q0027', 33600000, 18185.59, 25000.00, '2024-08-17', '2025-08-16', 'expired'),
  ('P0017', 'T047', 'Q0029', 68500000, 33704.36, 44608.71, '2024-08-25', '2025-08-24', 'expired'),
  ('P0018', 'T001', 'Q0030', 361100000, 143203.59, 265347.84, '2024-09-17', '2025-09-16', 'expired'),
  ('P0019', 'T007', 'Q0032', 169300000, 74600.35, 98735.76, '2024-10-09', '2025-10-08', 'expired'),
  ('P0020', 'T038', 'Q0036', 677600000, 209833.75, 388809.59, '2024-11-16', '2025-11-15', 'expired'),
  ('P0021', 'T020', 'Q0039', 198100000, 84758.27, 112180.07, '2024-12-07', '2025-12-06', 'expired'),
  ('P0022', 'T032', 'Q0041', 205000000, 76670.00, 101475.00, '2024-12-18', '2025-12-17', 'expired'),
  ('P0023', 'T003', 'Q0044', 356100000, 156911.90, 207677.52, '2025-02-10', '2026-02-09', 'expired'),
  ('P0024', 'T010', 'Q0045', 104000000, 50409.22, 93405.31, '2025-02-15', '2026-02-14', 'expired'),
  ('P0025', 'T022', 'Q0047', 376500000, 146443.44, 193822.20, '2025-02-18', '2026-02-17', 'expired'),
  ('P0026', 'T034', 'Q0050', 449500000, 152830.00, 202275.00, '2025-03-06', '2026-03-05', 'expired'),
  ('P0027', 'T049', 'Q0052', 62700000, 30850.56, 40831.62, '2025-03-10', '2026-03-09', 'expired'),
  ('P0028', 'T052', 'Q0056', 50900000, 26133.44, 34588.38, '2025-03-28', '2026-03-27', 'expired'),
  ('P0029', 'T050', 'Q0057', 64800000, 31883.83, 42199.19, '2025-03-29', '2026-03-28', 'expired'),
  ('P0030', 'T017', 'Q0060', 126000000, 49008.96, 64864.80, '2025-04-26', '2026-04-25', 'expired'),
  ('P0031', 'T025', 'Q0061', 208300000, 81020.37, 107232.84, '2025-05-01', '2026-04-30', 'expired'),
  ('P0032', 'T011', 'Q0062', 173900000, 95784.12, 126773.10, '2025-05-12', '2026-05-11', 'expired'),
  ('P0033', 'T046', 'Q0063', 37400000, 16801.91, 25000.00, '2025-05-26', '2026-05-25', 'expired'),
  ('P0034', 'T016', 'Q0069', 199100000, 77441.94, 102496.68, '2025-06-22', '2026-06-21', 'expired'),
  ('P0035', 'T051', 'Q0073', 47400000, 20280.37, 26841.67, '2025-07-20', '2026-07-19', 'expired'),
  ('P0036', 'T047', 'Q0078', 62200000, 30604.54, 48607.21, '2025-08-26', '2026-08-25', 'expired'),
  ('P0037', 'T007', 'Q0082', 175000000, 84823.20, 112266.00, '2025-10-10', '2026-10-09', 'expired'),
  ('P0038', 'T012', 'Q0084', 686800000, 278421.03, 515897.79, '2025-10-30', '2026-10-29', 'expired'),
  ('P0039', 'T023', 'Q0089', 296700000, 115404.43, 152741.16, '2025-11-26', '2026-11-25', 'expired'),
  ('P0040', 'T040', 'Q0090', 112800000, 34516.80, 63957.60, '2025-12-02', '2026-12-01', 'expired'),
  ('P0041', 'T027', 'Q0098', 456600000, 177599.14, 235057.68, '2026-02-16', '2027-02-15', 'active'),
  ('P0042', 'T034', 'Q0102', 491400000, 173759.04, 229975.20, '2026-03-06', '2027-03-05', 'active'),
  ('P0043', 'T026', 'Q0106', 170600000, 66356.58, 87824.88, '2026-03-20', '2027-03-19', 'active'),
  ('P0044', 'T035', 'Q0107', 61600000, 23959.94, 31711.68, '2026-03-21', '2027-03-20', 'active'),
  ('P0045', 'T052', 'Q0108', 48900000, 25106.59, 39875.17, '2026-03-28', '2027-03-27', 'active'),
  ('P0046', 'T050', 'Q0109', 62800000, 30899.76, 49076.09, '2026-03-29', '2027-03-28', 'active'),
  ('P0047', 'T025', 'Q0113', 227500000, 88488.40, 117117.00, '2026-05-01', '2027-04-30', 'active'),
  ('P0048', 'T011', 'Q0114', 174100000, 76715.42, 101535.12, '2026-05-12', '2027-05-11', 'active'),
  ('P0049', 'T005', 'Q0119', 78500000, 38049.26, 50359.32, '2026-06-21', '2027-06-20', 'active'),
  ('P0050', 'T018', 'Q0120', 550400000, 177261.21, 394145.51, '2026-06-21', '2027-06-20', 'active'),
  ('P0051', 'T039', 'Q0123', 109300000, 33445.80, 61973.10, '2026-07-06', '2027-07-05', 'active'),
  ('P0052', 'T028', 'Q0124', 68900000, 29479.28, 39016.69, '2026-07-20', '2027-07-19', 'active'),
  ('P0053', 'T029', 'Q0129', 130500000, 41530.32, 92343.89, '2026-08-24', '2027-08-23', 'active'),
  ('P0054', 'T047', 'Q0130', 62500000, 30752.15, 48841.65, '2026-08-26', '2027-08-25', 'active'),
  ('P0055', 'T001', 'Q0131', 333100000, 132099.47, 244772.54, '2026-09-18', '2027-09-17', 'active'),
  ('P0056', 'T008', 'Q0133', 404200000, 195917.36, 259302.38, '2026-09-29', '2027-09-28', 'active'),
  ('P0057', 'T006', 'Q0138', 118400000, 46954.60, 87004.11, '2026-11-07', '2027-11-06', 'active'),
  ('P0058', 'T013', 'Q0139', 1187000000, 535932.61, 1191661.92, '2026-11-12', '2027-11-11', 'active'),
  ('P0059', 'T023', 'Q0141', 284500000, 110659.12, 146460.60, '2026-11-26', '2027-11-25', 'active');

INSERT INTO claims (id, policy_id, tenant_id, building_id, loss_date, cause, amount, description, status, linked_rule_id) VALUES
  ('CLM-0032', NULL, 'T008', 'B02', '2019-02-05', 'electrical_short_circuit', 2338756, 'Electrical short circuit reported at Block 2.', 'settled', NULL),
  ('CLM-0021', NULL, 'T050', 'HUB', '2019-05-10', 'electrical_short_circuit', 594558, 'Electrical short circuit reported at The Hub.', 'settled', NULL),
  ('CLM-0053', NULL, 'T031', 'B08', '2019-06-08', 'electrical_short_circuit', 444627, 'Electrical short circuit reported at Block 8.', 'settled', NULL),
  ('CLM-0056', NULL, 'T036', 'B09', '2019-06-22', 'minor_fire', 1404227, 'Minor fire reported at Block 9.', 'settled', NULL),
  ('CLM-0024', NULL, 'T006', 'B02', '2019-08-08', 'water_leak', 271137, 'Water leak reported at Block 2.', 'settled', NULL),
  ('CLM-0030', NULL, 'T038', 'B10', '2019-08-17', 'minor_fire', 122292, 'Minor fire reported at Block 10.', 'settled', NULL),
  ('CLM-0001', NULL, 'T035', 'B09', '2019-09-14', 'electrical_fire', 142000000, 'Electrical fire in Block 9 LT panel room spreading to two floors.', 'settled', 'R06'),
  ('CLM-0042', NULL, 'T048', 'HUB', '2019-11-13', 'kitchen_fire', 559434, 'Kitchen fire reported at The Hub.', 'settled', NULL),
  ('CLM-0059', NULL, 'T022', 'B06', '2019-12-16', 'minor_fire', 1563192, 'Minor fire reported at Block 6.', 'settled', NULL),
  ('CLM-0039', NULL, 'T023', 'B06', '2019-12-31', 'water_leak', 580382, 'Water leak reported at Block 6.', 'settled', NULL),
  ('CLM-0005', NULL, 'T008', 'B02', '2020-01-21', 'electrical_short_circuit', 2057069, 'Electrical short circuit reported at Block 2.', 'settled', NULL),
  ('CLM-0003', NULL, 'T041', 'HUB', '2020-02-11', 'kitchen_fire', 9000000, 'Fire at LPG cylinder manifold in The Hub food court kitchen.', 'settled', 'R03'),
  ('CLM-0012', NULL, 'T015', 'B04', '2020-03-23', 'water_leak', 485125, 'Water leak reported at Block 4.', 'settled', NULL),
  ('CLM-0069', NULL, 'T024', 'B06', '2020-06-11', 'water_leak', 837128, 'Water leak reported at Block 6.', 'settled', NULL),
  ('CLM-0006', NULL, 'T036', 'B09', '2020-06-20', 'ups_battery_fire', 1524015, 'Ups battery fire reported at Block 9.', 'settled', NULL),
  ('CLM-0077', NULL, 'T038', 'B10', '2020-06-24', 'minor_fire', 1832014, 'Minor fire reported at Block 10.', 'settled', NULL),
  ('CLM-0031', NULL, 'T014', 'B04', '2020-07-20', 'electrical_short_circuit', 3485891, 'Electrical short circuit reported at Block 4.', 'settled', NULL),
  ('CLM-0044', NULL, 'T050', 'HUB', '2020-08-31', 'minor_fire', 785179, 'Minor fire reported at The Hub.', 'settled', NULL),
  ('CLM-0058', NULL, 'T034', 'B09', '2020-09-13', 'water_leak', 1153494, 'Water leak reported at Block 9.', 'settled', NULL),
  ('CLM-0061', NULL, 'T039', 'B10', '2020-10-16', 'water_leak', 500287, 'Water leak reported at Block 10.', 'settled', NULL),
  ('CLM-0079', NULL, 'T041', 'HUB', '2020-11-13', 'kitchen_fire', 749064, 'Kitchen fire reported at The Hub.', 'settled', NULL),
  ('CLM-0038', NULL, 'T024', 'B06', '2020-12-08', 'minor_fire', 2423834, 'Minor fire reported at Block 6.', 'settled', NULL),
  ('CLM-0045', NULL, 'T015', 'B04', '2020-12-15', 'electrical_short_circuit', 2790315, 'Electrical short circuit reported at Block 4.', 'settled', NULL),
  ('CLM-0073', NULL, 'T017', 'B05', '2021-01-12', 'electrical_short_circuit', 4290028, 'Electrical short circuit reported at Block 5.', 'settled', NULL),
  ('CLM-0074', NULL, 'T029', 'B08', '2021-03-01', 'minor_fire', 756974, 'Minor fire reported at Block 8.', 'settled', NULL),
  ('CLM-0043', NULL, 'T035', 'B09', '2021-03-09', 'electrical_short_circuit', 4095467, 'Electrical short circuit reported at Block 9.', 'settled', NULL),
  ('CLM-0007', NULL, 'T005', 'B02', '2021-11-26', 'flood', 32000000, 'Basement flooding through blocked storm-water drain; electrical room and storage damaged.', 'settled', 'R01'),
  ('CLM-0017', NULL, 'T010', 'B03', '2022-01-28', 'electrical_short_circuit', 3221604, 'Electrical short circuit reported at Block 3.', 'settled', NULL),
  ('CLM-0013', NULL, 'T007', 'B02', '2022-02-19', 'water_leak', 731510, 'Water leak reported at Block 2.', 'settled', NULL),
  ('CLM-0010', NULL, 'T004', 'B01', '2022-03-28', 'minor_fire', 1841189, 'Minor fire reported at Block 1.', 'settled', NULL),
  ('CLM-0075', NULL, 'T006', 'B02', '2022-04-30', 'electrical_short_circuit', 3831042, 'Electrical short circuit reported at Block 2.', 'settled', NULL),
  ('CLM-0029', NULL, 'T047', 'HUB', '2022-06-21', 'minor_fire', 231710, 'Minor fire reported at The Hub.', 'settled', NULL),
  ('CLM-0068', NULL, 'T005', 'B02', '2022-06-26', 'electrical_short_circuit', 2603364, 'Electrical short circuit reported at Block 2.', 'settled', NULL),
  ('CLM-0002', NULL, 'T006', 'B02', '2022-07-08', 'minor_fire', 1337615, 'Minor fire reported at Block 2.', 'settled', NULL),
  ('CLM-0050', NULL, 'T048', 'HUB', '2022-07-22', 'minor_fire', 537776, 'Minor fire reported at The Hub.', 'settled', NULL),
  ('CLM-0019', NULL, 'T021', 'B06', '2022-08-02', 'ups_battery_fire', 21000000, 'UPS battery fire in data-centre server room without gas suppression.', 'settled', 'R02'),
  ('CLM-0023', NULL, 'T017', 'B05', '2022-08-25', 'electrical_short_circuit', 3540393, 'Electrical short circuit reported at Block 5.', 'settled', NULL),
  ('CLM-0041', NULL, 'T020', 'B05', '2022-10-26', 'electrical_short_circuit', 1152759, 'Electrical short circuit reported at Block 5.', 'settled', NULL),
  ('CLM-0018', NULL, 'T021', 'B06', '2022-12-12', 'electrical_short_circuit', 226254, 'Electrical short circuit reported at Block 6.', 'settled', NULL),
  ('CLM-0052', NULL, 'T004', 'B01', '2022-12-16', 'electrical_short_circuit', 2381548, 'Electrical short circuit reported at Block 1.', 'settled', NULL),
  ('CLM-0033', NULL, 'T011', 'B03', '2023-04-11', 'minor_fire', 1644488, 'Minor fire reported at Block 3.', 'settled', NULL),
  ('CLM-0062', NULL, 'T026', 'B07', '2023-08-06', 'malicious_damage', 487232, 'Malicious damage reported at Block 7.', 'settled', NULL),
  ('CLM-0037', NULL, 'T047', 'HUB', '2023-09-11', 'minor_fire', 939594, 'Minor fire reported at The Hub.', 'settled', NULL),
  ('CLM-0022', NULL, 'T025', 'B07', '2023-09-20', 'water_leak', 599010, 'Water leak reported at Block 7.', 'settled', NULL),
  ('CLM-0072', NULL, 'T046', 'HUB', '2023-10-05', 'electrical_short_circuit', 2386500, 'Electrical short circuit reported at The Hub.', 'settled', NULL),
  ('CLM-0035', NULL, 'T002', 'B01', '2023-11-26', 'electrical_short_circuit', 280588, 'Electrical short circuit reported at Block 1.', 'settled', NULL),
  ('CLM-0060', NULL, 'T013', 'B04', '2023-12-03', 'electrical_short_circuit', 4461239, 'Electrical short circuit reported at Block 4.', 'settled', NULL),
  ('CLM-0048', NULL, 'T039', 'B10', '2024-01-17', 'water_leak', 849246, 'Water leak reported at Block 10.', 'settled', NULL),
  ('CLM-0026', 'P0011', 'T025', 'B07', '2024-06-16', 'minor_fire', 1860520, 'Minor fire reported at Block 7.', 'settled', NULL),
  ('CLM-0047', 'P0008', 'T052', 'HUB', '2024-07-20', 'sprinkler_leakage', 378371, 'Sprinkler leakage reported at The Hub.', 'settled', NULL),
  ('CLM-0011', NULL, 'T039', 'B10', '2024-09-13', 'minor_fire', 716942, 'Minor fire reported at Block 10.', 'settled', NULL),
  ('CLM-0027', NULL, 'T014', 'B04', '2024-10-03', 'minor_fire', 430070, 'Minor fire reported at Block 4.', 'settled', NULL),
  ('CLM-0076', 'P0003', 'T034', 'B09', '2024-11-30', 'electrical_short_circuit', 362314, 'Electrical short circuit reported at Block 9.', 'settled', NULL),
  ('CLM-0064', NULL, 'T005', 'B02', '2025-04-08', 'electrical_short_circuit', 3117031, 'Electrical short circuit reported at Block 2.', 'settled', NULL),
  ('CLM-0014', NULL, 'T045', 'HUB', '2025-04-20', 'kitchen_fire', 977091, 'Kitchen fire reported at The Hub.', 'settled', NULL),
  ('CLM-0008', NULL, 'T036', 'B09', '2025-04-23', 'water_leak', 462610, 'Water leak reported at Block 9.', 'settled', NULL),
  ('CLM-0036', 'P0025', 'T022', 'B06', '2025-06-20', 'malicious_damage', 314642, 'Malicious damage reported at Block 6.', 'settled', NULL),
  ('CLM-0071', 'P0034', 'T016', 'B04', '2025-07-24', 'ev_fire', 16000000, 'EV caught fire while charging in Block 4 basement; smoke damage to two tenants.', 'settled', 'R12'),
  ('CLM-0040', NULL, 'T028', 'B07', '2025-08-13', 'electrical_short_circuit', 1921934, 'Electrical short circuit reported at Block 7.', 'settled', NULL),
  ('CLM-0055', NULL, 'T037', 'B10', '2025-09-03', 'lightning', 454947, 'Lightning reported at Block 10.', 'settled', NULL),
  ('CLM-0065', NULL, 'T042', 'HUB', '2025-10-08', 'electrical_short_circuit', 3955102, 'Electrical short circuit reported at The Hub.', 'settled', NULL),
  ('CLM-0015', NULL, 'T041', 'HUB', '2025-11-22', 'kitchen_fire', 707479, 'Kitchen fire reported at The Hub.', 'settled', NULL),
  ('CLM-0063', NULL, 'T015', 'B04', '2026-02-01', 'flood', 653113, 'Flood reported at Block 4.', 'settled', NULL),
  ('CLM-0051', NULL, 'T030', 'B08', '2026-02-03', 'electrical_short_circuit', 1502127, 'Electrical short circuit reported at Block 8.', 'settled', NULL),
  ('CLM-0049', NULL, 'T043', 'HUB', '2026-02-19', 'malicious_damage', 593265, 'Malicious damage reported at The Hub.', 'settled', NULL),
  ('CLM-0054', NULL, 'T008', 'B02', '2026-03-29', 'lightning', 704975, 'Lightning reported at Block 2.', 'settled', NULL),
  ('CLM-0057', NULL, 'T042', 'HUB', '2026-04-27', 'kitchen_fire', 269415, 'Kitchen fire reported at The Hub.', 'settled', NULL),
  ('CLM-0046', NULL, 'T045', 'HUB', '2026-05-12', 'kitchen_fire', 167817, 'Kitchen fire reported at The Hub.', 'settled', NULL),
  ('CLM-0020', NULL, 'T038', 'B10', '2026-05-20', 'lightning', 380549, 'Lightning reported at Block 10.', 'settled', NULL),
  ('CLM-0016', NULL, 'T039', 'B10', '2026-05-22', 'water_leak', 1012406, 'Water leak reported at Block 10.', 'settled', NULL),
  ('CLM-0066', NULL, 'T037', 'B10', '2026-06-15', 'minor_fire', 510142, 'Minor fire reported at Block 10.', 'settled', NULL),
  ('CLM-0009', NULL, 'T021', 'B06', '2026-06-22', 'electrical_short_circuit', 4246858, 'Electrical short circuit reported at Block 6.', 'settled', NULL),
  ('CLM-0034', 'P0042', 'T034', 'B09', '2026-07-03', 'electrical_short_circuit', 3666660, 'Electrical short circuit reported at Block 9.', 'settled', NULL),
  ('CLM-0025', NULL, 'T016', 'B04', '2026-07-27', 'ups_battery_fire', 479479, 'Ups battery fire reported at Block 4.', 'settled', NULL),
  ('CLM-0080', NULL, 'T024', 'B06', '2026-08-06', 'electrical_short_circuit', 3294218, 'Electrical short circuit reported at Block 6.', 'settled', NULL),
  ('CLM-0028', NULL, 'T017', 'B05', '2026-08-13', 'minor_fire', 2067610, 'Minor fire reported at Block 5.', 'settled', NULL),
  ('CLM-0070', NULL, 'T042', 'HUB', '2026-09-12', 'kitchen_fire', 921203, 'Kitchen fire reported at The Hub.', 'settled', NULL),
  ('CLM-0078', 'P0038', 'T012', 'B03', '2026-10-12', 'electrical_short_circuit', 3515720, 'Electrical short circuit reported at Block 3.', 'open', NULL),
  ('CLM-0067', 'P0046', 'T050', 'HUB', '2026-11-04', 'minor_fire', 2020191, 'Minor fire reported at The Hub.', 'open', NULL),
  ('CLM-0004', 'P0047', 'T025', 'B07', '2026-11-07', 'flood', 846089, 'Flood reported at Block 7.', 'open', NULL);

INSERT INTO cost_reports (id, rule_id, reported_by, report_date, hours_lost, deal_value_lost, quote_id, note, source, is_seed) VALUES
  ('C0054', 'R05', 'U04', '2025-07-10', 1, 0.00, NULL, '1 hrs: survey of small Hub retail unit, no new findings.', 'form', TRUE),
  ('C0094', 'R09', 'U01', '2025-07-10', 1, 0.00, NULL, 'Referral for Kaveri Data Services approved without changes after 3 days.', 'ai_parsed', TRUE),
  ('C0118', 'R02', 'U03', '2025-07-26', 1, 1446178.88, 'Q0022', 'Talon Data Centre Services has gas suppression but still gets 40% server room loading. Lost the deal.', 'form', TRUE),
  ('C0132', 'R03', 'U01', '2025-08-01', 2.50, 0.00, NULL, 'Rework of Hub kitchen quote for LPG declaration, 2.5 hrs.', 'ai_parsed', TRUE),
  ('C0036', 'R01', 'U01', '2025-08-11', 0.50, 0.00, NULL, 'Manual flood loading step in pricing sheet took 0.5 hrs this week across renewals.', 'form', TRUE),
  ('C0011', 'R01', 'U02', '2025-08-13', 4, 0.00, NULL, 'Lost Silverline KPO quote, our price 20% above competitor. Broker said flood loading makes us uncompetitive.', 'form', TRUE),
  ('C0095', 'R09', 'U01', '2025-08-13', 2, 0.00, NULL, 'Referral for Reel Box Cinemas approved without changes after 3 days.', 'ai_parsed', TRUE),
  ('C0003', 'R01', 'U03', '2025-08-14', 3, 0.00, NULL, 'Client in Block 5 asked why they pay flood loading when their block is low flood zone. No answer.', 'form', TRUE),
  ('C0074', 'R08', 'U03', '2025-08-15', 5, 25000.00, 'Q0026', 'Lost Brew Theory Cafe: their premium should be about ₹13,000 but minimum premium forced ₹25,000.', 'form', TRUE),
  ('C0068', 'R05', 'U04', '2025-08-16', 3, 0.00, NULL, 'Survey for a 1-floor office in The Hub, 3 hrs including travel and report.', 'ai_parsed', TRUE),
  ('C0007', 'R01', 'U02', '2025-08-18', 2.50, 0.00, NULL, 'Manual flood loading step in pricing sheet took 2.5 hrs this week across renewals.', 'ai_parsed', TRUE),
  ('C0130', 'R04', 'U02', '2025-08-24', 0.50, 0.00, NULL, 'Sprinkler credit cut to 10% on Kaveri Data Services even though survey confirmed sprinklers tested this year.', 'ai_parsed', TRUE),
  ('C0052', 'R05', 'U04', '2025-08-30', 2, 0.00, NULL, 'Survey for a 1-floor office in Block 9, 2 hrs including travel and report.', 'ai_parsed', TRUE),
  ('C0076', 'R08', 'U01', '2025-09-01', 4, 25000.00, 'Q0075', '4 hrs on minimum premium exception request for Brew Theory Cafe.', 'form', TRUE),
  ('C0060', 'R05', 'U01', '2025-09-02', 1, 0.00, NULL, '1 hrs: survey of small Hub retail unit, no new findings.', 'ai_parsed', TRUE),
  ('C0124', 'R04', 'U01', '2025-09-03', 6, 0.00, NULL, '6 hrs on sprinkler cap exception for Veltrix Systems.', 'form', TRUE),
  ('C0020', 'R01', 'U01', '2025-09-14', 3, 71108.69, 'Q0101', 'Re-did Monsoon Labs quote twice because flood loading was missed in the spreadsheet.', 'ai_parsed', TRUE),
  ('C0099', 'R09', 'U02', '2025-09-16', 4, 0.00, NULL, 'Referral for Petal & Perfume approved without changes after 3 days.', 'ai_parsed', TRUE),
  ('C0014', 'R01', 'U01', '2025-09-17', 6, 1512239.79, 'Q0070', 'Spent 6 hrs preparing exception request to remove flood loading for Talon Data Centre Services.', 'ai_parsed', TRUE),
  ('C0092', 'R09', 'U02', '2025-09-19', 4, 0.00, NULL, 'Coral Bay Engineering quote waited 4 days in referral queue, 4 hrs follow-up.', 'ai_parsed', TRUE),
  ('C0093', 'R09', 'U01', '2025-09-21', 1, 0.00, NULL, 'Referral for Helix Ridge IT approved without changes after 3 days.', 'form', TRUE),
  ('C0002', 'R01', 'U02', '2025-09-26', 1, 123113.52, 'Q0111', 'Re-did Granite Peak Software quote twice because flood loading was missed in the spreadsheet.', 'ai_parsed', TRUE),
  ('C0135', 'R03', 'U03', '2025-09-28', 1, 0.00, NULL, 'Rework of Hub kitchen quote for LPG declaration, 1 hrs.', 'form', TRUE),
  ('C0140', 'R12', 'U03', '2025-10-04', 6, 0.00, NULL, 'Broker questioned EV loading for Gadget Bay Electronics; explained memo PM-2025-06.', 'ai_parsed', TRUE),
  ('C0004', 'R01', 'U02', '2025-10-15', 1.50, 44894.23, 'Q0080', 'Spent 1.5 hrs preparing exception request to remove flood loading for Spice Route Food Court.', 'ai_parsed', TRUE),
  ('C0121', 'R04', 'U01', '2025-10-20', 2, 0.00, NULL, 'Sprinkler credit cut to 10% on Deccan DataWorks even though survey confirmed sprinklers tested this year.', 'form', TRUE),
  ('C0064', 'R05', 'U04', '2025-10-23', 6, 0.00, NULL, 'Policy for Vayu Edge Compute delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0018', 'R01', 'U01', '2025-11-02', 1.50, 0.00, NULL, 'Lost Westgate Global Services quote, our price 29% above competitor. Broker said flood loading makes us uncompetitive.', 'form', TRUE),
  ('C0062', 'R05', 'U04', '2025-11-14', 1.50, 0.00, NULL, '1.5 hrs: survey of small Hub retail unit, no new findings.', 'ai_parsed', TRUE),
  ('C0055', 'R05', 'U01', '2025-11-15', 5, 0.00, NULL, 'Policy for Silverline KPO delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0005', 'R01', 'U01', '2025-11-16', 5, 381892.64, 'Q0019', 'Spent 5 hrs preparing exception request to remove flood loading for Coral Bay Engineering.', 'ai_parsed', TRUE),
  ('C0108', 'R02', 'U02', '2025-11-16', 0.50, 479271.15, 'Q0118', '0.5 hrs explaining server room loading to broker for Coral Bay Engineering.', 'form', TRUE),
  ('C0109', 'R02', 'U02', '2025-11-17', 3, 0.00, NULL, 'Vertex Lane Analytics has gas suppression but still gets 40% server room loading. Lost the deal.', 'form', TRUE),
  ('C0136', 'R03', 'U01', '2025-11-20', 2, 0.00, NULL, 'Collected LPG manifold details for Spice Route Food Court, 2 hrs.', 'form', TRUE),
  ('C0098', 'R09', 'U01', '2025-11-21', 6, 0.00, NULL, 'Referral for Gadget Bay Electronics approved without changes after 3 days.', 'form', TRUE),
  ('C0078', 'R08', 'U03', '2025-11-25', 0.50, 25000.00, 'Q0076', '0.5 hrs on minimum premium exception request for Gadget Bay Electronics.', 'form', TRUE),
  ('C0047', 'R05', 'U04', '2025-11-27', 0.50, 0.00, NULL, 'Survey for a 1-floor office in Block 5, 0.5 hrs including travel and report.', 'ai_parsed', TRUE),
  ('C0091', 'R09', 'U01', '2025-11-30', 2, 0.00, NULL, 'Referral for Lumen Grid Solutions approved without changes after 3 days.', 'ai_parsed', TRUE),
  ('C0051', 'R05', 'U04', '2025-12-09', 5, 0.00, NULL, 'Policy for Aurora Ledger delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0012', 'R01', 'U01', '2025-12-11', 1.50, 0.00, NULL, 'Manual flood loading step in pricing sheet took 1.5 hrs this week across renewals.', 'form', TRUE),
  ('C0030', 'R01', 'U03', '2025-12-11', 6, 25000.00, 'Q0075', 'Manual flood loading step in pricing sheet took 6 hrs this week across renewals.', 'ai_parsed', TRUE),
  ('C0022', 'R01', 'U01', '2025-12-16', 3, 31630.02, 'Q0115', 'Client in The Hub asked why they pay flood loading when their block is low flood zone. No answer.', 'form', TRUE),
  ('C0106', 'R02', 'U01', '2025-12-21', 2.50, 268566.22, 'Q0034', 'Zenora Consulting has gas suppression but still gets 40% server room loading. Lost the deal.', 'form', TRUE),
  ('C0040', 'R01', 'U03', '2025-12-22', 1.50, 123580.42, 'Q0126', 'Lost Arclight Infotech quote, our price 24% above competitor. Broker said flood loading makes us uncompetitive.', 'form', TRUE),
  ('C0129', 'R04', 'U01', '2025-12-25', 5, 0.00, NULL, 'Sprinkler credit cut to 10% on Arclight Infotech even though survey confirmed sprinklers tested this year.', 'ai_parsed', TRUE),
  ('C0053', 'R05', 'U04', '2025-12-28', 4, 0.00, NULL, 'Survey backlog: 9 pending, small offices waiting.', 'ai_parsed', TRUE),
  ('C0021', 'R01', 'U01', '2026-01-03', 4, 0.00, NULL, 'Lost Vayu Edge Compute quote, our price 21% above competitor. Broker said flood loading makes us uncompetitive.', 'form', TRUE),
  ('C0058', 'R05', 'U04', '2026-01-06', 5, 0.00, NULL, 'Policy for Talon Data Centre Services delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0080', 'R08', 'U01', '2026-01-12', 2.50, 0.00, NULL, 'Lost Petal & Perfume: their premium should be about ₹12,000 but minimum premium forced ₹25,000.', 'ai_parsed', TRUE),
  ('C0057', 'R05', 'U04', '2026-01-14', 4, 0.00, NULL, '4 hrs: survey of small Hub retail unit, no new findings.', 'ai_parsed', TRUE),
  ('C0123', 'R04', 'U03', '2026-01-19', 4, 0.00, NULL, 'Sprinkler credit cut to 10% on Marina Code Works even though survey confirmed sprinklers tested this year.', 'form', TRUE),
  ('C0027', 'R01', 'U02', '2026-01-25', 1.50, 0.00, NULL, 'Client in Block 6 asked why they pay flood loading when their block is low flood zone. No answer.', 'form', TRUE),
  ('C0112', 'R02', 'U03', '2026-01-31', 2.50, 299974.75, 'Q0083', 'Exception request for server room loading on Northwind Fintech, waiting for approval.', 'ai_parsed', TRUE),
  ('C0081', 'R08', 'U03', '2026-02-08', 2, 25000.00, 'Q0026', 'Lost Brew Theory Cafe: their premium should be about ₹10,000 but minimum premium forced ₹25,000.', 'ai_parsed', TRUE),
  ('C0063', 'R05', 'U04', '2026-02-09', 1, 0.00, NULL, 'Survey backlog: 9 pending, small offices waiting.', 'form', TRUE),
  ('C0117', 'R02', 'U03', '2026-02-12', 3, 499747.81, 'Q0136', 'Exception request for server room loading on Veltrix Systems, waiting for approval.', 'form', TRUE),
  ('C0072', 'R08', 'U01', '2026-02-21', 5, 25000.00, 'Q0042', '5 hrs on minimum premium exception request for Chettinad Kitchen Co.', 'ai_parsed', TRUE),
  ('C0049', 'R05', 'U04', '2026-03-03', 0.50, 0.00, NULL, 'Policy for Brew Theory Cafe delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0113', 'R02', 'U02', '2026-03-05', 1.50, 96589.58, 'Q0077', 'Redwood Edge Networks has gas suppression but still gets 40% server room loading. Lost the deal.', 'form', TRUE),
  ('C0079', 'R08', 'U01', '2026-03-19', 3, 25000.00, 'Q0076', 'Gadget Bay Electronics (small Hub shop) went to competitor because of minimum premium.', 'ai_parsed', TRUE),
  ('C0125', 'R04', 'U03', '2026-03-26', 6, 0.00, NULL, '6 hrs on sprinkler cap exception for Spice Route Food Court.', 'form', TRUE),
  ('C0023', 'R01', 'U01', '2026-04-08', 2.50, 123113.52, 'Q0111', 'Spent 2.5 hrs preparing exception request to remove flood loading for Granite Peak Software.', 'ai_parsed', TRUE),
  ('C0090', 'R09', 'U02', '2026-04-08', 0.50, 0.00, NULL, 'Referral for Vayu Edge Compute approved without changes after 3 days.', 'ai_parsed', TRUE),
  ('C0138', 'R12', 'U01', '2026-04-10', 1.50, 0.00, NULL, 'Collected EV charger details for Block 4, 1.5 hrs.', 'ai_parsed', TRUE),
  ('C0096', 'R09', 'U01', '2026-04-14', 1.50, 0.00, NULL, 'Talon Data Centre Services quote waited 4 days in referral queue, 1.5 hrs follow-up.', 'ai_parsed', TRUE),
  ('C0029', 'R01', 'U03', '2026-04-24', 4, 0.00, NULL, 'Spent 4 hrs preparing exception request to remove flood loading for Westgate Global Services.', 'form', TRUE),
  ('C0137', 'R12', 'U02', '2026-04-26', 2.50, 0.00, NULL, 'Collected EV charger details for Block 9, 2.5 hrs.', 'ai_parsed', TRUE),
  ('C0045', 'R05', 'U04', '2026-05-02', 2.50, 0.00, NULL, '2.5 hrs: survey of small Hub retail unit, no new findings.', 'form', TRUE),
  ('C0107', 'R02', 'U03', '2026-05-03', 1, 59598.00, 'Q0051', 'Exception request for server room loading on Riverstone BPO Services, waiting for approval.', 'form', TRUE),
  ('C0039', 'R01', 'U01', '2026-05-12', 5, 0.00, NULL, 'Re-did Nimbus Softlabs quote twice because flood loading was missed in the spreadsheet.', 'form', TRUE),
  ('C0067', 'R05', 'U01', '2026-05-12', 0.50, 0.00, NULL, '0.5 hrs: survey of small Hub retail unit, no new findings.', 'form', TRUE),
  ('C0103', 'R02', 'U03', '2026-05-12', 3, 556415.44, 'Q0033', 'Veltrix Systems has gas suppression but still gets 40% server room loading. Lost the deal.', 'form', TRUE),
  ('C0061', 'R05', 'U01', '2026-05-15', 1, 0.00, NULL, '1 hrs: survey of small Hub retail unit, no new findings.', 'form', TRUE),
  ('C0127', 'R04', 'U01', '2026-05-17', 2, 0.00, NULL, 'Sprinkler credit cut to 10% on Yarrow Logistics Tech even though survey confirmed sprinklers tested this year.', 'ai_parsed', TRUE),
  ('C0075', 'R08', 'U02', '2026-05-23', 2, 0.00, NULL, '2 hrs on minimum premium exception request for Coastal Cooperative Bank.', 'form', TRUE),
  ('C0017', 'R01', 'U02', '2026-05-24', 1, 109880.97, 'Q0074', 'Spent 1 hrs preparing exception request to remove flood loading for Arclight Infotech.', 'form', TRUE),
  ('C0084', 'R08', 'U01', '2026-05-24', 3, 25000.00, 'Q0094', 'Lost Chettinad Kitchen Co: their premium should be about ₹9,000 but minimum premium forced ₹25,000.', 'form', TRUE),
  ('C0010', 'R01', 'U02', '2026-06-01', 2.50, 0.00, NULL, 'Manual flood loading step in pricing sheet took 2.5 hrs this week across renewals.', 'form', TRUE),
  ('C0141', 'R12', 'U01', '2026-06-01', 1, 0.00, NULL, 'Broker questioned EV loading for Urban Thread Apparel; explained memo PM-2025-06.', 'ai_parsed', TRUE),
  ('C0050', 'R05', 'U01', '2026-06-04', 5, 0.00, NULL, 'Policy for Tangent Health IT delayed 6 days waiting for survey slot.', 'ai_parsed', TRUE),
  ('C0024', 'R01', 'U01', '2026-06-11', 0.50, 65658.60, 'Q0142', 'Re-did Lumen Grid Solutions quote twice because flood loading was missed in the spreadsheet.', 'ai_parsed', TRUE),
  ('C0086', 'R08', 'U02', '2026-06-11', 5, 0.00, NULL, 'Gadget Bay Electronics (small Hub shop) went to competitor because of minimum premium.', 'form', TRUE),
  ('C0126', 'R04', 'U02', '2026-06-22', 5, 0.00, NULL, 'Sprinkler credit cut to 10% on Lumen Grid Solutions even though survey confirmed sprinklers tested this year.', 'ai_parsed', TRUE),
  ('C0046', 'R05', 'U01', '2026-06-23', 2.50, 0.00, NULL, 'Survey for a 1-floor office in Block 5, 2.5 hrs including travel and report.', 'ai_parsed', TRUE),
  ('C0044', 'R05', 'U01', '2026-06-28', 2.50, 0.00, NULL, 'Survey backlog: 9 pending, small offices waiting.', 'form', TRUE),
  ('C0115', 'R02', 'U01', '2026-06-29', 0.50, 0.00, NULL, 'Exception request for server room loading on Corvane Software, waiting for approval.', 'ai_parsed', TRUE),
  ('C0083', 'R08', 'U02', '2026-07-03', 2.50, 25000.00, 'Q0076', 'Gadget Bay Electronics (small Hub shop) went to competitor because of minimum premium.', 'ai_parsed', TRUE),
  ('C0013', 'R01', 'U02', '2026-07-11', 4, 25000.00, 'Q0042', 'Manual flood loading step in pricing sheet took 4 hrs this week across renewals.', 'form', TRUE),
  ('C0148', 'R13', 'U01', '2026-07-14', 2, 0.00, NULL, 'Client asked why e-sign is not accepted; 2 hrs.', 'form', TRUE),
  ('C0028', 'R01', 'U01', '2026-07-15', 3, 316280.76, 'Q0068', 'Manual flood loading step in pricing sheet took 3 hrs this week across renewals.', 'form', TRUE),
  ('C0150', 'R13', 'U01', '2026-07-16', 1, 0.00, NULL, '1 hrs chasing wet-signed proposal for Talon Data Centre Services.', 'form', TRUE),
  ('C0101', 'R09', 'U01', '2026-07-25', 2.50, 0.00, NULL, 'Kids Kingdom Play Zone quote waited 4 days in referral queue, 2.5 hrs follow-up.', 'form', TRUE),
  ('C0102', 'R09', 'U01', '2026-07-25', 4, 0.00, NULL, 'Referral for Talon Data Centre Services approved without changes after 3 days.', 'form', TRUE),
  ('C0070', 'R05', 'U04', '2026-07-27', 4, 0.00, NULL, 'Survey for a 1-floor office in Block 7, 4 hrs including travel and report.', 'form', TRUE),
  ('C0008', 'R01', 'U02', '2026-07-31', 1.50, 0.00, NULL, 'Client in Block 8 asked why they pay flood loading when their block is low flood zone. No answer.', 'ai_parsed', TRUE),
  ('C0034', 'R01', 'U03', '2026-07-31', 6, 0.00, NULL, 'Re-did Silverline KPO quote twice because flood loading was missed in the spreadsheet.', 'ai_parsed', TRUE),
  ('C0071', 'R08', 'U01', '2026-08-07', 2, 0.00, NULL, 'Reel Box Cinemas (small Hub shop) went to competitor because of minimum premium.', 'form', TRUE),
  ('C0111', 'R02', 'U02', '2026-08-07', 1, 71108.69, 'Q0101', 'Monsoon Labs has gas suppression but still gets 40% server room loading. Lost the deal.', 'ai_parsed', TRUE),
  ('C0139', 'R12', 'U03', '2026-08-07', 1.50, 0.00, NULL, 'Broker questioned EV loading for Corvane Software; explained memo PM-2025-06.', 'form', TRUE),
  ('C0035', 'R01', 'U02', '2026-08-08', 3, 0.00, NULL, 'Spent 3 hrs preparing exception request to remove flood loading for Riverstone BPO Services.', 'form', TRUE),
  ('C0097', 'R09', 'U01', '2026-08-12', 2.50, 0.00, NULL, 'Starling Mobility Tech quote waited 4 days in referral queue, 2.5 hrs follow-up.', 'form', TRUE),
  ('C0110', 'R02', 'U02', '2026-08-12', 2.50, 0.00, NULL, '2.5 hrs explaining server room loading to broker for Gadget Bay Electronics.', 'form', TRUE),
  ('C0147', 'R13', 'U01', '2026-08-13', 4, 0.00, NULL, 'Courier delay for signed proposal from Tiffin Junction, policy start pushed by 5 days.', 'form', TRUE),
  ('C0033', 'R01', 'U02', '2026-08-17', 0.50, 1532290.79, 'Q0122', 'Spent 0.5 hrs preparing exception request to remove flood loading for Talon Data Centre Services.', 'form', TRUE),
  ('C0143', 'R13', 'U01', '2026-08-17', 5, 0.00, NULL, '5 hrs chasing wet-signed proposal for Coastal Cooperative Bank.', 'form', TRUE),
  ('C0149', 'R13', 'U01', '2026-08-17', 4, 0.00, NULL, 'Courier delay for signed proposal from Reel Box Cinemas, policy start pushed by 5 days.', 'form', TRUE),
  ('C0026', 'R01', 'U02', '2026-08-20', 5, 0.00, NULL, 'Spent 5 hrs preparing exception request to remove flood loading for Indigo Loop Technologies.', 'form', TRUE),
  ('C0146', 'R13', 'U02', '2026-08-20', 1, 0.00, NULL, 'Client asked why e-sign is not accepted; 1 hrs.', 'form', TRUE),
  ('C0142', 'R13', 'U01', '2026-08-24', 4, 0.00, NULL, '4 hrs chasing wet-signed proposal for Kestrel Payments.', 'ai_parsed', TRUE),
  ('C0088', 'R08', 'U01', '2026-08-27', 2, 0.00, NULL, 'Lost Spice Route Food Court: their premium should be about ₹16,000 but minimum premium forced ₹25,000.', 'form', TRUE),
  ('C0105', 'R02', 'U03', '2026-08-28', 1, 0.00, NULL, 'Urban Thread Apparel has gas suppression but still gets 40% server room loading. Lost the deal.', 'ai_parsed', TRUE),
  ('C0145', 'R13', 'U01', '2026-08-28', 1.50, 0.00, NULL, '1.5 hrs chasing wet-signed proposal for Tiffin Junction.', 'form', TRUE),
  ('C0025', 'R01', 'U01', '2026-08-31', 5, 65658.60, 'Q0142', 'Client in Block 10 asked why they pay flood loading when their block is low flood zone. No answer.', 'ai_parsed', TRUE),
  ('C0077', 'R08', 'U03', '2026-08-31', 1.50, 25000.00, 'Q0094', 'Chettinad Kitchen Co (small Hub shop) went to competitor because of minimum premium.', 'form', TRUE),
  ('C0085', 'R08', 'U02', '2026-09-01', 1.50, 25000.00, 'Q0076', '1.5 hrs on minimum premium exception request for Gadget Bay Electronics.', 'form', TRUE),
  ('C0041', 'R05', 'U04', '2026-09-02', 4, 0.00, NULL, 'Policy for Reel Box Cinemas delayed 6 days waiting for survey slot.', 'ai_parsed', TRUE),
  ('C0073', 'R08', 'U01', '2026-09-03', 2, 25000.00, 'Q0094', 'Lost Chettinad Kitchen Co: their premium should be about ₹9,000 but minimum premium forced ₹25,000.', 'form', TRUE),
  ('C0009', 'R01', 'U01', '2026-09-08', 4, 0.00, NULL, 'Spent 4 hrs preparing exception request to remove flood loading for Vertex Lane Analytics.', 'form', TRUE),
  ('C0134', 'R03', 'U01', '2026-09-09', 2, 0.00, NULL, 'Collected LPG manifold details for Spice Route Food Court, 2 hrs.', 'ai_parsed', TRUE),
  ('C0116', 'R02', 'U01', '2026-09-14', 0.50, 98255.20, 'Q0097', 'Exception request for server room loading on Fernhill Cyber Security, waiting for approval.', 'form', TRUE),
  ('C0066', 'R05', 'U04', '2026-09-30', 5, 0.00, NULL, 'Survey backlog: 9 pending, small offices waiting.', 'form', TRUE),
  ('C0059', 'R05', 'U04', '2026-10-01', 3, 0.00, NULL, 'Survey for a 1-floor office in Block 5, 3 hrs including travel and report.', 'ai_parsed', TRUE),
  ('C0100', 'R09', 'U03', '2026-10-05', 2, 0.00, NULL, 'Referral for Brightwave Telecom Solutions approved without changes after 3 days.', 'ai_parsed', TRUE),
  ('C0120', 'R04', 'U02', '2026-10-07', 1, 0.00, NULL, 'Sprinkler credit cut to 10% on Yarrow Logistics Tech even though survey confirmed sprinklers tested this year.', 'ai_parsed', TRUE),
  ('C0119', 'R04', 'U01', '2026-10-10', 6, 0.00, NULL, '6 hrs on sprinkler cap exception for Aurora Ledger.', 'form', TRUE),
  ('C0056', 'R05', 'U01', '2026-10-13', 2.50, 0.00, NULL, 'Policy for FitNation Gym delayed 6 days waiting for survey slot.', 'ai_parsed', TRUE),
  ('C0144', 'R13', 'U02', '2026-10-13', 0.50, 0.00, NULL, 'Courier delay for signed proposal from Orbitra Technologies, policy start pushed by 5 days.', 'form', TRUE),
  ('C0122', 'R04', 'U01', '2026-10-17', 4, 0.00, NULL, 'Sprinkler credit cut to 10% on Spice Route Food Court even though survey confirmed sprinklers tested this year.', 'form', TRUE),
  ('C0019', 'R01', 'U01', '2026-10-22', 1, 46653.54, 'Q0104', 'Re-did Bookmark Stores quote twice because flood loading was missed in the spreadsheet.', 'ai_parsed', TRUE),
  ('C0032', 'R01', 'U02', '2026-10-25', 6, 0.00, NULL, 'Manual flood loading step in pricing sheet took 6 hrs this week across renewals.', 'ai_parsed', TRUE),
  ('C0042', 'R05', 'U01', '2026-10-26', 0.50, 0.00, NULL, 'Policy for FitNation Gym delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0069', 'R05', 'U04', '2026-10-27', 2.50, 0.00, NULL, 'Policy for Pinnacle Claims Processing delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0043', 'R05', 'U01', '2026-11-02', 4, 0.00, NULL, 'Policy for Talon Data Centre Services delayed 6 days waiting for survey slot.', 'form', TRUE),
  ('C0048', 'R05', 'U04', '2026-11-03', 2, 0.00, NULL, '2 hrs: survey of small Hub retail unit, no new findings.', 'form', TRUE),
  ('C0082', 'R08', 'U01', '2026-11-03', 2, 0.00, NULL, 'Bookmark Stores (small Hub shop) went to competitor because of minimum premium.', 'form', TRUE),
  ('C0089', 'R09', 'U03', '2026-11-07', 0.50, 0.00, NULL, 'Referral for Tessaract Labs approved without changes after 3 days.', 'form', TRUE),
  ('C0087', 'R08', 'U01', '2026-11-13', 6, 0.00, NULL, 'Lost Bookmark Stores: their premium should be about ₹9,000 but minimum premium forced ₹25,000.', 'ai_parsed', TRUE),
  ('C0016', 'R01', 'U01', '2026-11-15', 1, 0.00, NULL, 'Manual flood loading step in pricing sheet took 1 hrs this week across renewals.', 'ai_parsed', TRUE),
  ('C0133', 'R03', 'U01', '2026-11-20', 1, 0.00, NULL, 'Rework of Hub kitchen quote for LPG declaration, 1 hrs.', 'form', TRUE),
  ('C0015', 'R01', 'U03', '2026-11-24', 6, 50949.52, 'Q0067', 'Manual flood loading step in pricing sheet took 6 hrs this week across renewals.', 'ai_parsed', TRUE),
  ('C0031', 'R01', 'U03', '2026-11-30', 2, 0.00, NULL, 'Lost Kestrel Payments quote, our price 19% above competitor. Broker said flood loading makes us uncompetitive.', 'form', TRUE),
  ('C0131', 'R03', 'U03', '2026-11-30', 4, 0.00, NULL, 'Collected LPG manifold details for Chettinad Kitchen Co, 4 hrs.', 'form', TRUE),
  ('C0114', 'R02', 'U03', '2026-12-01', 6, 0.00, NULL, '6 hrs explaining server room loading to broker for Ventura Byte.', 'ai_parsed', TRUE),
  ('C0038', 'R01', 'U03', '2026-12-04', 2.50, 0.00, NULL, 'Client in Block 8 asked why they pay flood loading when their block is low flood zone. No answer.', 'ai_parsed', TRUE),
  ('C0128', 'R04', 'U03', '2026-12-06', 4, 0.00, NULL, 'Sprinkler credit cut to 10% on Vertex Lane Analytics even though survey confirmed sprinklers tested this year.', 'form', TRUE),
  ('C0104', 'R02', 'U03', '2026-12-07', 1, 63711.65, 'Q0103', 'Riverstone BPO Services has gas suppression but still gets 40% server room loading. Lost the deal.', 'form', TRUE),
  ('C0001', 'R01', 'U01', '2026-12-10', 1.50, 307069.96, 'Q0135', 'Client in Block 1 asked why they pay flood loading when their block is low flood zone. No answer.', 'form', TRUE),
  ('C0006', 'R01', 'U03', '2026-12-10', 6, 65658.60, 'Q0142', 'Spent 6 hrs preparing exception request to remove flood loading for Lumen Grid Solutions.', 'ai_parsed', TRUE),
  ('C0037', 'R01', 'U01', '2026-12-10', 3, 124416.86, 'Q0091', 'Re-did Yarrow Logistics Tech quote twice because flood loading was missed in the spreadsheet.', 'form', TRUE),
  ('C0065', 'R05', 'U04', '2026-12-15', 1, 0.00, NULL, 'Policy for Chettinad Kitchen Co delayed 6 days waiting for survey slot.', 'ai_parsed', TRUE);

INSERT INTO rule_reviews (id, rule_id, reviewer_id, submitted_on, justification, ai_grade, ai_feedback, decision, new_expiry, lighter_proposal, is_seed) VALUES
  ('RV01', 'R07', 'U05', '2026-09-10', 'Premium stability at renewal is still a live issue: GLM v4.2 moved some relativities by more than 20%. Without the cap, 14 renewals in Q3 2026 would have moved more than 15%. Brokers confirm this remains a retention driver. Keep for 12 months and review after the v4.3 model release.', 'strong', 'Specific, current evidence (14 renewals affected, model version change) and a clear review trigger.', 'renew', '2027-09-30', NULL, TRUE),
  ('RV02', 'R12', 'U05', '2026-08-20', 'EV chargers increased from 18 to 36 on campus in 2026. GLM v4.2 has no EV variable and we have only one year of EV loss data. The estate has not yet built fire-rated EV bays. Renew for 6 months; reduce to 10% once fire-rated bays are installed.', 'strong', 'Names the model gap, the growing exposure and an exit condition.', 'renew', '2027-02-28', 'Reduce to +10% once fire-rated EV bays are certified.', TRUE),
  ('RV03', 'R04', 'U05', '2026-12-12', 'Sprinkler declarations cannot be trusted, so the cap should stay.', 'weak', 'Does not use current evidence. 2026 survey data shows sprinklers tested within 12 months in 10 of 11 buildings. The original incident was in another city in 2021. Consider capping only where the last test is older than 12 months.', 'pending', NULL, 'Apply 10% cap only where the sprinkler test is older than 12 months (currently Block 3).', TRUE);

INSERT INTO rule_history (id, rule_id, event, actor_id, event_date, details, is_seed) VALUES
  ('H0001', 'R01', 'created', 'U08', '2021-12-06', 'Rule introduced via Pricing Memo PM-2021-11: Flood loading for DLF Porur campus', TRUE),
  ('H0002', 'R02', 'created', 'U08', '2022-08-19', 'Rule introduced via Pricing Memo PM-2022-07: Server room loading after Block 6 UPS fire', TRUE),
  ('H0003', 'R03', 'created', 'U08', '2020-03-02', 'Rule introduced via Pricing Memo PM-2020-02: LPG kitchen loading for The Hub food court', TRUE),
  ('H0004', 'R04', 'created', 'U08', '2021-05-10', 'Rule introduced via Pricing Memo PM-2021-04: Cap on sprinkler discount', TRUE),
  ('H0005', 'R05', 'created', 'U06', '2019-06-14', 'Rule introduced via Underwriting Circular UC-2019-05: Mandatory physical survey', TRUE),
  ('H0006', 'R06', 'created', 'U07', '2020-01-20', 'Rule introduced via Actuarial Note AN-2020-01: Large loss exclusion in model data', TRUE),
  ('H0007', 'R07', 'created', 'U08', '2022-11-02', 'Rule introduced via Pricing Memo PM-2022-10: Renewal premium change cap', TRUE),
  ('H0008', 'R08', 'created', 'U06', '2020-09-01', 'Rule introduced via Underwriting Circular UC-2020-08: Minimum premium', TRUE),
  ('H0009', 'R09', 'created', 'U06', '2021-02-15', 'Rule introduced via Underwriting Circular UC-2021-01: Referral for large risks', TRUE),
  ('H0010', 'R10', 'created', 'U07', '2023-04-03', 'Rule introduced via Actuarial Note AN-2023-02: Campus accumulation limit for DLF Porur', TRUE),
  ('H0011', 'R11', 'created', 'U07', '2019-03-11', 'Rule introduced via Compliance Note CN-2019-03: Valid Fire NOC before issuing a policy', TRUE),
  ('H0012', 'R12', 'created', 'U05', '2025-08-11', 'Rule introduced via Pricing Memo PM-2025-06: EV charging loading for basements', TRUE),
  ('H0013', 'R13', 'created', 'U06', '2018-11-20', 'Rule introduced via Underwriting Circular UC-2018-09: Wet-signed proposal forms', TRUE),
  ('H0014', 'R02', 'reassigned', 'U07', '2024-10-15', 'Handed over from Vikram Sethi (left) to Arjun Menon.', TRUE),
  ('H0015', 'R03', 'reassigned', 'U07', '2024-10-15', 'Handed over from Vikram Sethi (left) to Arjun Menon.', TRUE),
  ('H0016', 'R04', 'reassigned', 'U07', '2024-10-15', 'Handed over from Vikram Sethi (left) to Arjun Menon.', TRUE),
  ('H0017', 'R07', 'reassigned', 'U07', '2024-10-15', 'Handed over from Vikram Sethi (left) to Arjun Menon.', TRUE),
  ('H0018', 'R05', 'reassigned', 'U07', '2022-04-04', 'Handed over from Ramesh Pillai (left) to Lakshmi Narayanan.', TRUE),
  ('H0019', 'R08', 'reassigned', 'U07', '2022-04-04', 'Handed over from Ramesh Pillai (left) to Lakshmi Narayanan.', TRUE),
  ('H0020', 'R09', 'reassigned', 'U07', '2022-04-04', 'Handed over from Ramesh Pillai (left) to Lakshmi Narayanan.', TRUE),
  ('H0021', 'R13', 'reassigned', 'U07', '2022-04-04', 'Handed over from Ramesh Pillai (left) to Lakshmi Narayanan.', TRUE),
  ('H0022', 'R01', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0023', 'R02', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0024', 'R03', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0025', 'R04', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0026', 'R05', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0027', 'R06', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0028', 'R07', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0029', 'R08', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0030', 'R09', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0031', 'R10', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0032', 'R11', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0033', 'R12', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0034', 'R13', 'imported', 'U07', '2026-07-01', 'Registered in Chesterton with owner, reason and expiry date.', TRUE),
  ('H0035', 'R01', 'flagged_orphan', 'system', '2026-07-01', 'Owner Vikram Sethi has left the company. Rule was missed in the 2024 handover (it lived in the pricing spreadsheet).', TRUE),
  ('H0036', 'R07', 'renewed', 'U05', '2026-09-10', 'Renewed to 2027-09-30. AI grade: strong.', TRUE),
  ('H0037', 'R12', 'renewed', 'U05', '2026-08-20', 'Renewed to 2027-02-28. AI grade: strong.', TRUE),
  ('H0038', 'R11', 'renewed', 'U07', '2026-07-01', 'Renewed to 2027-12-31 (regulatory requirement).', TRUE),
  ('H0039', 'R10', 'renewed', 'U07', '2026-07-01', 'Renewed to 2027-06-30.', TRUE),
  ('H0040', 'R13', 'lapsed', 'system', '2026-11-01', 'Not justified before expiry 2026-10-31. Rule lapsed automatically.', TRUE),
  ('H0041', 'R04', 'justification_submitted', 'U05', '2026-12-12', 'Justification submitted. AI grade: weak. Decision pending.', TRUE);

INSERT INTO notifications (id, user_id, rule_id, kind, message, created_on, is_read, is_seed) VALUES
  ('N001', 'U07', 'R01', 'orphan', 'R01 has no active owner (Vikram Sethi left). Assign an owner before 31 Dec 2026 or it will lapse.', '2026-12-01', FALSE, TRUE),
  ('N002', 'U05', 'R04', 'expiring', 'R04 expires on 30 Dec 2026. Your justification was graded weak.', '2026-12-12', FALSE, TRUE),
  ('N003', 'U07', 'R06', 'expiring_critical', 'Critical rule R06 expires on 31 Dec 2026. Critical rules escalate if not renewed.', '2026-12-01', FALSE, TRUE),
  ('N004', 'U05', 'R03', 'expiring', 'R03 expires on 10 Jan 2027. Submit a justification.', '2026-12-11', FALSE, TRUE),
  ('N005', 'U05', 'R02', 'expiring', 'R02 expires on 15 Jan 2027. Submit a justification.', '2026-12-16', FALSE, TRUE),
  ('N006', 'U06', 'R13', 'lapsed', 'R13 lapsed on 1 Nov 2026. Staff no longer need wet-signed proposal forms.', '2026-11-01', TRUE, TRUE);

INSERT INTO app_settings (key, value) VALUES
  ('simulated_today', '2026-12-18'),
  ('expiring_window_days', '30'),
  ('usd_inr_rate', ''),
  ('demo_seed_date', '2026-12-18');

INSERT INTO model_pricing (model, deployment_env, input_usd_per_1m, cached_input_usd_per_1m, output_usd_per_1m, kind, notes) VALUES
  ('gpt-6-sol', 'AZURE_OPENAI_CHAT_DEPLOYMENT', NULL, NULL, NULL, 'chat', 'Enter current Azure pricing (USD per 1M tokens) in Admin > Settings.'),
  ('text-embedding-ada-002', 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', NULL, NULL, NULL, 'embedding', 'Enter current Azure pricing (USD per 1M tokens) in Admin > Settings.');

UPDATE rules SET lapsed_on = '2026-11-01' WHERE id = 'R13';

-- =====================================================================
-- INDEXES
-- =====================================================================
CREATE INDEX idx_tenants_building ON tenants(building_id);
CREATE INDEX idx_quotes_tenant ON quotes(tenant_id);
CREATE INDEX idx_quote_rules_rule ON quote_rules(rule_id);
CREATE INDEX idx_cost_reports_rule ON cost_reports(rule_id, report_date);
CREATE INDEX idx_rule_history_rule ON rule_history(rule_id, event_date);
CREATE INDEX idx_claims_building ON claims(building_id);
CREATE INDEX idx_llm_calls_created ON llm_calls(created_at);
CREATE INDEX idx_llm_calls_feature ON llm_calls(feature);
CREATE INDEX idx_spans_trace ON spans(trace_id);
CREATE INDEX idx_request_logs_created ON request_logs(created_at);
CREATE INDEX idx_chunks_embedding ON document_chunks USING hnsw (embedding vector_cosine_ops); -- @pg-only

-- =====================================================================
-- DEMO RESET SUPPORT: snapshot of rules as seeded
-- =====================================================================
CREATE TABLE rules_baseline AS SELECT * FROM rules;

-- @pg-only-start
-- Rule scorecard (cost side). "as_of" filtering by simulated date is done in the app.
CREATE VIEW v_rule_scorecard AS
SELECT
  r.id                                   AS rule_id,
  r.title,
  r.tier,
  r.status,
  r.expiry_date,
  o.name                                 AS owner_name,
  o.status                               AS owner_status,
  (o.status = 'left')                    AS is_orphan,
  COALESCE(cr.hours_lost, 0)             AS hours_lost_total,
  COALESCE(cr.deal_value_lost, 0)        AS deal_value_lost_total,
  COALESCE(cr.reports, 0)                AS cost_report_count,
  COALESCE(qr.quotes_affected, 0)        AS quotes_affected,
  COALESCE(qr.premium_added, 0)          AS premium_added_total,
  COALESCE(qr.lost_quotes, 0)            AS lost_quotes_with_rule,
  COALESCE(cl.claims_since_created, 0)   AS related_claims_since_created
FROM rules r
JOIN users o ON o.id = r.owner_user_id
LEFT JOIN (
  SELECT rule_id, SUM(hours_lost) AS hours_lost, SUM(deal_value_lost) AS deal_value_lost, COUNT(*) AS reports
  FROM cost_reports GROUP BY rule_id
) cr ON cr.rule_id = r.id
LEFT JOIN (
  SELECT x.rule_id,
         COUNT(*) AS quotes_affected,
         SUM(x.premium_impact) AS premium_added,
         SUM(CASE WHEN q.outcome = 'lost' AND x.premium_impact > 0 THEN 1 ELSE 0 END) AS lost_quotes
  FROM quote_rules x JOIN quotes q ON q.id = x.quote_id
  GROUP BY x.rule_id
) qr ON qr.rule_id = r.id
LEFT JOIN (
  SELECT r2.id AS rule_id, COUNT(c.id) AS claims_since_created
  FROM rules r2
  JOIN claims c ON c.cause = CASE r2.id
                               WHEN 'R01' THEN 'flood'
                               WHEN 'R02' THEN 'ups_battery_fire'
                               WHEN 'R03' THEN 'kitchen_fire'
                               WHEN 'R12' THEN 'ev_fire'
                               ELSE '__none__' END
               AND c.loss_date > r2.created_on
  GROUP BY r2.id
) cl ON cl.rule_id = r.id;

-- Restores the demo to its seeded state (rules, reviews, history, cost reports,
-- notifications, uploaded documents, simulated date). Telemetry and chat are kept.
CREATE OR REPLACE FUNCTION chesterton_reset_demo() RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM notifications  WHERE is_seed = FALSE;
  UPDATE notifications SET is_read = FALSE WHERE is_seed = TRUE AND kind <> 'lapsed';
  DELETE FROM cost_reports   WHERE is_seed = FALSE;
  DELETE FROM rule_reviews   WHERE is_seed = FALSE;
  DELETE FROM rule_history   WHERE is_seed = FALSE;
  DELETE FROM quote_rules    WHERE rule_id NOT IN (SELECT id FROM rules_baseline);
  DELETE FROM rules          WHERE id NOT IN (SELECT id FROM rules_baseline);
  DELETE FROM documents      WHERE is_seed = FALSE;
  UPDATE rules r SET
    title = b.title, description = b.description, tier = b.tier,
    effect_type = b.effect_type, effect_value = b.effect_value, scope = b.scope,
    owner_user_id = b.owner_user_id, owner_role = b.owner_role,
    last_renewed_on = b.last_renewed_on, expiry_date = b.expiry_date,
    review_period_months = b.review_period_months, status = b.status, lapsed_on = b.lapsed_on
  FROM rules_baseline b
  WHERE r.id = b.id;
  UPDATE app_settings SET value = '2026-12-18' WHERE key = 'simulated_today';
END;
$$;
-- @pg-only-end

-- =====================================================================
-- AFTER RUNNING: map your real Microsoft (Entra ID) emails to demo users.
-- Replace the emails below with your team's real sign-in emails, then run.
-- =====================================================================
-- INSERT INTO auth_identities (email, user_id, display_name) VALUES
--   ('your.name@yourcompany.com', 'U10', 'You as Platform Admin'),
--   ('teammate1@yourcompany.com', 'U05', 'Teammate as Pricing Actuary'),
--   ('teammate2@yourcompany.com', 'U01', 'Teammate as Underwriter');

-- Quick checks
SELECT 'users' AS t, COUNT(*) FROM users UNION ALL
SELECT 'buildings', COUNT(*) FROM buildings UNION ALL
SELECT 'tenants', COUNT(*) FROM tenants UNION ALL
SELECT 'rules', COUNT(*) FROM rules UNION ALL
SELECT 'quotes', COUNT(*) FROM quotes UNION ALL
SELECT 'policies', COUNT(*) FROM policies UNION ALL
SELECT 'claims', COUNT(*) FROM claims UNION ALL
SELECT 'cost_reports', COUNT(*) FROM cost_reports UNION ALL
SELECT 'documents', COUNT(*) FROM documents;
