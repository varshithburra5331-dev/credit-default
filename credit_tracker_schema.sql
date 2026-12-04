-- =====================================================================
-- credit_tracker_schema.sql
-- Tables, reason-code catalogue and default settings for the
-- "credit_tracker" database (MySQL 8.0.16 or newer, because of CHECK).
--
-- Safe to run more than once: tables use IF NOT EXISTS and the
-- catalogue / settings rows are inserted with ON DUPLICATE KEY.
-- It contains NO customers: the seed script creates them (they depend on
-- your trained model). There is no users table because the app has no login.
-- =====================================================================

USE credit_tracker;
SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 1. customers  (one row per cardholder; ids start at 1001)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
  id            INT NOT NULL AUTO_INCREMENT,
  full_name     VARCHAR(100) NOT NULL,
  email         VARCHAR(150) NULL,
  phone         VARCHAR(30)  NULL,
  city          VARCHAR(80)  NULL,
  sex           TINYINT NOT NULL,                  -- 1 = male, 2 = female (dataset coding)
  education     TINYINT NOT NULL,                  -- 1 grad school, 2 university, 3 high school, 4 other
  marriage      TINYINT NOT NULL,                  -- 1 married, 2 single, 3 other
  age           TINYINT UNSIGNED NOT NULL,
  credit_limit  DECIMAL(12,2) NOT NULL,
  card_last4    CHAR(4) NOT NULL,                  -- ONLY the last 4 digits are ever stored
  avatar_key    VARCHAR(30) NOT NULL,
  opened_on     DATE NULL,
  status        ENUM('active','blocked') NOT NULL DEFAULT 'active',
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  CONSTRAINT chk_customers_sex       CHECK (sex IN (1, 2)),
  CONSTRAINT chk_customers_education CHECK (education BETWEEN 1 AND 4),
  CONSTRAINT chk_customers_marriage  CHECK (marriage BETWEEN 1 AND 3),
  CONSTRAINT chk_customers_age       CHECK (age BETWEEN 18 AND 100),
  CONSTRAINT chk_customers_limit     CHECK (credit_limit > 0)
) ENGINE=InnoDB AUTO_INCREMENT=1001 DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 2. statements  (one row per customer per month)
--    pay_status follows the dataset: -2 no bill, -1 paid in full,
--    0 minimum paid, 1..9 = months late
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS statements (
  id               INT NOT NULL AUTO_INCREMENT,
  customer_id      INT NOT NULL,
  statement_month  DATE NOT NULL,
  bill_amount      DECIMAL(12,2) NOT NULL,         -- may be negative (credit balance)
  amount_paid      DECIMAL(12,2) NOT NULL,
  pay_status       TINYINT NOT NULL,
  created_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_statements_customer_month (customer_id, statement_month),
  CONSTRAINT fk_statements_customer FOREIGN KEY (customer_id)
      REFERENCES customers (id) ON DELETE CASCADE,
  CONSTRAINT chk_statements_status CHECK (pay_status BETWEEN -2 AND 9),
  CONSTRAINT chk_statements_paid   CHECK (amount_paid >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 3. assessments  (every model run is saved, so risk history is tracked)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS assessments (
  id                BIGINT NOT NULL AUTO_INCREMENT,
  customer_id       INT NOT NULL,
  run_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  risk_probability  DECIMAL(6,5) NOT NULL,         -- 0.00000 to 1.00000
  risk_band         ENUM('LOW','MEDIUM','HIGH') NOT NULL,
  decision          ENUM('ELIGIBLE','REVIEW','NOT ELIGIBLE') NOT NULL,
  suggested_limit   DECIMAL(12,2) NOT NULL,
  snapshot          JSON NULL,                     -- inputs, reason codes, policy used
  PRIMARY KEY (id),
  KEY idx_assessments_customer_time (customer_id, run_at),
  CONSTRAINT fk_assessments_customer FOREIGN KEY (customer_id)
      REFERENCES customers (id) ON DELETE CASCADE,
  CONSTRAINT chk_assessments_prob CHECK (risk_probability BETWEEN 0 AND 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 4. reason_codes  (catalogue of explanations; editable without code)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reason_codes (
  code           VARCHAR(4)   NOT NULL,
  kind           ENUM('risk','strength') NOT NULL,
  title          VARCHAR(80)  NOT NULL,
  analyst_text   VARCHAR(255) NOT NULL,
  customer_text  VARCHAR(255) NOT NULL,
  sort_order     TINYINT NOT NULL DEFAULT 0,
  PRIMARY KEY (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 5. flags  ("needs review" signals; never accusations)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS flags (
  id            INT NOT NULL AUTO_INCREMENT,
  customer_id   INT NOT NULL,
  statement_id  INT NULL,
  flag_code     VARCHAR(4) NOT NULL,               -- F01 .. F07
  severity      ENUM('low','medium','high') NOT NULL,
  detail        VARCHAR(255) NOT NULL,
  status        ENUM('open','reviewed','dismissed') NOT NULL DEFAULT 'open',
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  reviewed_by   VARCHAR(50)  NULL,
  reviewed_at   DATETIME     NULL,
  note          VARCHAR(500) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_flags_once (customer_id, statement_id, flag_code),
  KEY idx_flags_status (status, severity),
  CONSTRAINT fk_flags_customer  FOREIGN KEY (customer_id)
      REFERENCES customers (id) ON DELETE CASCADE,
  CONSTRAINT fk_flags_statement FOREIGN KEY (statement_id)
      REFERENCES statements (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 6. settings  (all editable rules live here, not in the code)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS settings (
  setting_key    VARCHAR(60) NOT NULL,
  setting_value  JSON NOT NULL,
  updated_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  updated_by     VARCHAR(50) NULL,
  PRIMARY KEY (setting_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- =====================================================================
-- Reason-code catalogue (12 rows)
-- =====================================================================
INSERT INTO reason_codes (code, kind, title, analyst_text, customer_text, sort_order) VALUES
('R01','risk','Latest payment overdue',
 'The latest statement was paid late or only partly.',
 'Your latest bill was paid late. Paying on time is the quickest way to improve.', 1),
('R02','risk','Repeated late payments',
 'Several of the last 6 months were paid late.',
 'Some recent bills were paid late. A run of on-time months will help.', 2),
('R03','risk','High credit usage',
 'The latest bill uses a high share of the credit limit.',
 'You are using a large part of your credit limit. Keeping it lower helps.', 3),
('R04','risk','Low repayment compared with bills',
 'Only a small part of the billed amount was repaid over 6 months.',
 'You repaid only a small part of what was billed. Paying more each month helps.', 4),
('R05','risk','Rising balance trend',
 'Bills have been growing relative to the credit limit over recent months.',
 'Your bills have been growing. Slowing your spending will help.', 5),
('R06','risk','Falling payments trend',
 'Payments have been getting smaller over recent months.',
 'Your payments have been getting smaller. Keeping them steady or larger helps.', 6),
('R07','risk','Minimum-only payments',
 'The customer repeatedly paid only the minimum due.',
 'You often pay only the minimum. Paying more reduces what you owe faster.', 7),
('R08','risk','Over credit limit',
 'A statement exceeded the credit limit.',
 'A recent bill went above your credit limit. Staying below it protects you.', 8),
('S01','strength','Latest payment on time',
 'The latest statement was paid on time.',
 'Great: your latest bill was paid on time.', 9),
('S02','strength','No late payments in 6 months',
 'No late payment in the last 6 statements.',
 'Great: no late payments in the last 6 months.', 10),
('S03','strength','Low credit usage',
 'Credit usage is low compared with the limit.',
 'Great: you are using only a small part of your limit.', 11),
('S04','strength','Pays bills in full',
 'Most of the billed amount is repaid.',
 'Great: you pay most of what you are billed.', 12)
ON DUPLICATE KEY UPDATE
  title = VALUES(title), analyst_text = VALUES(analyst_text),
  customer_text = VALUES(customer_text), sort_order = VALUES(sort_order);

-- =====================================================================
-- Default settings that do NOT depend on the trained model.
-- (risk_bands needs the model's threshold, so the seed script adds it
--  from model_info.json.)
-- =====================================================================
INSERT INTO settings (setting_key, setting_value, updated_by) VALUES
('minimum_due_percent', '5', 'schema'),
('eligibility_policy',
 '{"max_months_late": 0, "max_utilization": 0.80, "severe_pay_status": 2, "increase_percent": 20}', 'schema'),
('cost_model',
 '{"fn": 5, "fp": 1, "unit_value": 1000}', 'schema'),
('advisor_config',
 '{"usage_cap": 0.30, "horizon_months": 6}', 'schema'),
('watchlist_weights',
 '{"status_worsening": 0.35, "usage_growth": 0.25, "payment_decline": 0.25, "risk_change": 0.15}', 'schema'),
('flag_rules',
 '{"F01": {"paid_multiple_of_bill": 3, "min_share_of_limit": 0.20},
   "F02": {"bill_multiple_of_recent_average": 3, "min_share_of_limit": 0.50},
   "F03": {"bill_multiple_of_limit": 1.0},
   "F04": {"min_usage": 0.95, "months_without_payment": 2},
   "F05": {"months_minimum_only": 4},
   "F06": {},
   "F07": {"status_jump_levels": 3}}', 'schema')
ON DUPLICATE KEY UPDATE setting_key = setting_key;

-- =====================================================================
-- Quick checks (run these yourself after importing):
--   SHOW TABLES;                       -> 6 tables
--   SELECT COUNT(*) FROM reason_codes; -> 12
--   SELECT setting_key FROM settings;  -> 6 rows
--   SELECT COUNT(*) FROM customers;    -> 0 (the seed script adds 60)
-- =====================================================================
