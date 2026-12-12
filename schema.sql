-- =====================================================================
-- Karya - Intelligent Task & Project Management System
-- MySQL schema + demo dataset
-- Import:  mysql -u root -p < schema.sql
-- Demo login: demo@karya.app / Demo@123
-- Dates are relative to CURDATE() so the demo always contains
-- overdue work, live deadlines and meaningful Karya Pulse results.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS task_manager_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE task_manager_db;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS notifications;
DROP TABLE IF EXISTS activity_logs;
DROP TABLE IF EXISTS task_comments;
DROP TABLE IF EXISTS task_dependencies;
DROP TABLE IF EXISTS tasks;
DROP TABLE IF EXISTS project_members;
DROP TABLE IF EXISTS projects;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------------
-- users
-- ---------------------------------------------------------------------
CREATE TABLE users (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name            VARCHAR(120) NOT NULL,
  email           VARCHAR(190) NOT NULL,
  password_hash   VARCHAR(255) NOT NULL,
  role            ENUM('manager','member') NOT NULL DEFAULT 'member',
  job_title       VARCHAR(120) NOT NULL DEFAULT 'Team Member',
  avatar_color    CHAR(7) NOT NULL DEFAULT '#6D5EFC',
  weekly_capacity DECIMAL(5,2) NOT NULL DEFAULT 40.00,
  is_active       TINYINT(1) NOT NULL DEFAULT 1,
  created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email),
  KEY idx_users_role (role),
  CONSTRAINT chk_users_capacity CHECK (weekly_capacity >= 0 AND weekly_capacity <= 168),
  CONSTRAINT chk_users_email CHECK (email LIKE '%_@_%._%')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- projects
-- ---------------------------------------------------------------------
CREATE TABLE projects (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name        VARCHAR(160) NOT NULL,
  description TEXT NULL,
  start_date  DATE NOT NULL,
  deadline    DATE NOT NULL,
  status      ENUM('planning','active','on_hold','completed') NOT NULL DEFAULT 'planning',
  manager_id  INT UNSIGNED NOT NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_projects_manager (manager_id),
  KEY idx_projects_status (status),
  KEY idx_projects_deadline (deadline),
  CONSTRAINT fk_projects_manager FOREIGN KEY (manager_id)
    REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_projects_dates CHECK (deadline >= start_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- project_members  (project-specific team membership + project role)
-- ---------------------------------------------------------------------
CREATE TABLE project_members (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  project_id INT UNSIGNED NOT NULL,
  user_id    INT UNSIGNED NOT NULL,
  role       ENUM('manager','member') NOT NULL DEFAULT 'member',
  joined_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_project_member (project_id, user_id),
  KEY idx_project_members_user (user_id),
  CONSTRAINT fk_pm_project FOREIGN KEY (project_id)
    REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_pm_user FOREIGN KEY (user_id)
    REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- tasks
-- ---------------------------------------------------------------------
CREATE TABLE tasks (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  project_id      INT UNSIGNED NOT NULL,
  title           VARCHAR(200) NOT NULL,
  description     TEXT NULL,
  assigned_to     INT UNSIGNED NULL,
  priority        ENUM('low','medium','high','urgent') NOT NULL DEFAULT 'medium',
  status          ENUM('todo','in_progress','in_review','completed') NOT NULL DEFAULT 'todo',
  start_date      DATE NULL,
  due_date        DATE NULL,
  estimated_hours DECIMAL(6,2) NOT NULL DEFAULT 0,
  actual_hours    DECIMAL(6,2) NULL,
  created_by      INT UNSIGNED NOT NULL,
  created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_tasks_project (project_id),
  KEY idx_tasks_assignee (assigned_to),
  KEY idx_tasks_status (status),
  KEY idx_tasks_due (due_date),
  KEY idx_tasks_project_status (project_id, status),
  CONSTRAINT fk_tasks_project FOREIGN KEY (project_id)
    REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_tasks_assignee FOREIGN KEY (assigned_to)
    REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT fk_tasks_creator FOREIGN KEY (created_by)
    REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_tasks_estimate CHECK (estimated_hours >= 0),
  CONSTRAINT chk_tasks_actual CHECK (actual_hours IS NULL OR actual_hours >= 0),
  CONSTRAINT chk_tasks_dates CHECK (start_date IS NULL OR due_date IS NULL OR due_date >= start_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- task_dependencies  (task_id depends on depends_on_task_id)
-- A dependency must reference two different tasks. Circular chains are
-- additionally rejected in the service layer with DFS.
-- ---------------------------------------------------------------------
CREATE TABLE task_dependencies (
  id                INT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id           INT UNSIGNED NOT NULL,
  depends_on_task_id INT UNSIGNED NOT NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_dependency (task_id, depends_on_task_id),
  KEY idx_dep_depends_on (depends_on_task_id),
  CONSTRAINT fk_dep_task FOREIGN KEY (task_id)
    REFERENCES tasks (id) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_dep_depends_on FOREIGN KEY (depends_on_task_id)
    REFERENCES tasks (id) ON DELETE CASCADE ON UPDATE CASCADE
  -- A task may not depend on itself; this is enforced by the API and the
  -- DFS cycle check because MySQL forbids CHECK constraints on FK columns
  -- that use ON UPDATE CASCADE.
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- task_comments
-- ---------------------------------------------------------------------
CREATE TABLE task_comments (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id    INT UNSIGNED NOT NULL,
  user_id    INT UNSIGNED NOT NULL,
  body       TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_comments_task (task_id, created_at),
  CONSTRAINT fk_comments_task FOREIGN KEY (task_id)
    REFERENCES tasks (id) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_comments_user FOREIGN KEY (user_id)
    REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- activity_logs
-- ---------------------------------------------------------------------
CREATE TABLE activity_logs (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  project_id INT UNSIGNED NULL,
  task_id    INT UNSIGNED NULL,
  user_id    INT UNSIGNED NULL,
  action     VARCHAR(60) NOT NULL,
  details    VARCHAR(500) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_activity_project (project_id, created_at),
  KEY idx_activity_created (created_at),
  CONSTRAINT fk_activity_project FOREIGN KEY (project_id)
    REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_activity_task FOREIGN KEY (task_id)
    REFERENCES tasks (id) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_activity_user FOREIGN KEY (user_id)
    REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- notifications
-- ---------------------------------------------------------------------
CREATE TABLE notifications (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id    INT UNSIGNED NOT NULL,
  title      VARCHAR(160) NOT NULL,
  message    VARCHAR(500) NOT NULL,
  link       VARCHAR(255) NULL,
  is_read    TINYINT(1) NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_notifications_user (user_id, is_read, created_at),
  CONSTRAINT fk_notifications_user FOREIGN KEY (user_id)
    REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =====================================================================
-- DEMO DATA
-- Password for every seeded account: Demo@123
-- =====================================================================

INSERT INTO users
  (id, name, email, password_hash, role, job_title, avatar_color, weekly_capacity, created_at)
VALUES
  (1, 'Aarav Mehta', 'demo@karya.app',
   'scrypt:32768:8:1$jDWt7dph8Sl89oq1$51b1fe72427fa387d5f164e8b5a443b13bce26c763de99f882465cb3245ec25d53432f3080eb5b21026f1e707034748aab901a3a9140f7173bdd555edd11ba47',
   'manager', 'Product Engineering Manager', '#6D5EFC', 40, DATE_SUB(NOW(), INTERVAL 220 DAY)),
  (2, 'Priya Sharma', 'priya.sharma@karya.app',
   'scrypt:32768:8:1$ClkYyh1MWWWTWG94$2fe2c1696e6b3303b5609fa7e0d86027031b075f0737b1d57db3bcb8673dd782290fd6bcc619abe74f1a087009a74ff565a5937492d4677bda60b0d4f15d657c',
   'manager', 'Delivery Manager', '#3B82F6', 40, DATE_SUB(NOW(), INTERVAL 190 DAY)),
  (3, 'Daniel Carter', 'daniel.carter@karya.app',
   'scrypt:32768:8:1$jDWt7dph8Sl89oq1$51b1fe72427fa387d5f164e8b5a443b13bce26c763de99f882465cb3245ec25d53432f3080eb5b21026f1e707034748aab901a3a9140f7173bdd555edd11ba47',
   'member', 'Full-stack Developer', '#0EA5E9', 40, DATE_SUB(NOW(), INTERVAL 170 DAY)),
  (4, 'Sarah Kim', 'sarah.kim@karya.app',
   'scrypt:32768:8:1$ClkYyh1MWWWTWG94$2fe2c1696e6b3303b5609fa7e0d86027031b075f0737b1d57db3bcb8673dd782290fd6bcc619abe74f1a087009a74ff565a5937492d4677bda60b0d4f15d657c',
   'member', 'Frontend Developer', '#F59E0B', 40, DATE_SUB(NOW(), INTERVAL 160 DAY)),
  (5, 'Michael Ross', 'michael.ross@karya.app',
   'scrypt:32768:8:1$jDWt7dph8Sl89oq1$51b1fe72427fa387d5f164e8b5a443b13bce26c763de99f882465cb3245ec25d53432f3080eb5b21026f1e707034748aab901a3a9140f7173bdd555edd11ba47',
   'member', 'Backend Developer', '#8B5CF6', 40, DATE_SUB(NOW(), INTERVAL 150 DAY)),
  (6, 'Emma Collins', 'emma.collins@karya.app',
   'scrypt:32768:8:1$ClkYyh1MWWWTWG94$2fe2c1696e6b3303b5609fa7e0d86027031b075f0737b1d57db3bcb8673dd782290fd6bcc619abe74f1a087009a74ff565a5937492d4677bda60b0d4f15d657c',
   'member', 'UI/UX Designer', '#EC4899', 40, DATE_SUB(NOW(), INTERVAL 140 DAY)),
  (7, 'Alex Morgan', 'alex.morgan@karya.app',
   'scrypt:32768:8:1$jDWt7dph8Sl89oq1$51b1fe72427fa387d5f164e8b5a443b13bce26c763de99f882465cb3245ec25d53432f3080eb5b21026f1e707034748aab901a3a9140f7173bdd555edd11ba47',
   'member', 'QA Engineer', '#10B981', 40, DATE_SUB(NOW(), INTERVAL 130 DAY)),
  (8, 'Lena Fischer', 'lena.fischer@karya.app',
   'scrypt:32768:8:1$ClkYyh1MWWWTWG94$2fe2c1696e6b3303b5609fa7e0d86027031b075f0737b1d57db3bcb8673dd782290fd6bcc619abe74f1a087009a74ff565a5937492d4677bda60b0d4f15d657c',
   'member', 'DevOps Engineer', '#14B8A6', 30, DATE_SUB(NOW(), INTERVAL 120 DAY));

INSERT INTO projects
  (id, name, description, start_date, deadline, status, manager_id, created_at, updated_at)
VALUES
  (1, 'Nova Commerce Platform',
   'A headless storefront and checkout platform for a fast-growing retail brand. Focus areas: catalog APIs, payments, promotions and accessibility.',
   DATE_SUB(CURDATE(), INTERVAL 45 DAY), DATE_ADD(CURDATE(), INTERVAL 30 DAY),
   'active', 1, DATE_SUB(NOW(), INTERVAL 45 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (2, 'Atlas Mobile App',
   'Cross-platform mobile companion app with offline sync, biometric login and push notifications for Nova customers.',
   DATE_SUB(CURDATE(), INTERVAL 30 DAY), DATE_ADD(CURDATE(), INTERVAL 12 DAY),
   'active', 1, DATE_SUB(NOW(), INTERVAL 30 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (3, 'Helios Design System',
   'Shared component library, design tokens and accessibility guidelines used across all Karya client products.',
   DATE_SUB(CURDATE(), INTERVAL 20 DAY), DATE_ADD(CURDATE(), INTERVAL 45 DAY),
   'active', 2, DATE_SUB(NOW(), INTERVAL 20 DAY), DATE_SUB(NOW(), INTERVAL 4 DAY)),
  (4, 'Orion Analytics Suite',
   'Executive analytics workspace with scheduled reporting, ETL pipelines and self-service dashboard widgets.',
   DATE_SUB(CURDATE(), INTERVAL 120 DAY), DATE_SUB(CURDATE(), INTERVAL 10 DAY),
   'completed', 2, DATE_SUB(NOW(), INTERVAL 120 DAY), DATE_SUB(NOW(), INTERVAL 9 DAY)),
  (5, 'Vertex CRM Migration',
   'Migration of a legacy contact database into the new CRM, including field mapping and a parallel cutover rehearsal.',
   DATE_SUB(CURDATE(), INTERVAL 60 DAY), DATE_ADD(CURDATE(), INTERVAL 25 DAY),
   'on_hold', 2, DATE_SUB(NOW(), INTERVAL 60 DAY), DATE_SUB(NOW(), INTERVAL 6 DAY)),
  (6, 'Quantum API Gateway',
   'Public API gateway with per-tenant rate limiting, developer documentation and observability.',
   DATE_SUB(CURDATE(), INTERVAL 5 DAY), DATE_ADD(CURDATE(), INTERVAL 60 DAY),
   'planning', 1, DATE_SUB(NOW(), INTERVAL 5 DAY), DATE_SUB(NOW(), INTERVAL 5 DAY));

INSERT INTO project_members (project_id, user_id, role, joined_at) VALUES
  (1, 1, 'manager', DATE_SUB(NOW(), INTERVAL 45 DAY)),
  (1, 3, 'member',  DATE_SUB(NOW(), INTERVAL 44 DAY)),
  (1, 4, 'member',  DATE_SUB(NOW(), INTERVAL 44 DAY)),
  (1, 6, 'member',  DATE_SUB(NOW(), INTERVAL 40 DAY)),
  (1, 7, 'member',  DATE_SUB(NOW(), INTERVAL 35 DAY)),
  (2, 1, 'manager', DATE_SUB(NOW(), INTERVAL 30 DAY)),
  (2, 3, 'member',  DATE_SUB(NOW(), INTERVAL 30 DAY)),
  (2, 5, 'member',  DATE_SUB(NOW(), INTERVAL 29 DAY)),
  (2, 6, 'member',  DATE_SUB(NOW(), INTERVAL 28 DAY)),
  (2, 7, 'member',  DATE_SUB(NOW(), INTERVAL 25 DAY)),
  (3, 2, 'manager', DATE_SUB(NOW(), INTERVAL 20 DAY)),
  (3, 4, 'member',  DATE_SUB(NOW(), INTERVAL 20 DAY)),
  (3, 6, 'member',  DATE_SUB(NOW(), INTERVAL 18 DAY)),
  (3, 8, 'member',  DATE_SUB(NOW(), INTERVAL 16 DAY)),
  (4, 2, 'manager', DATE_SUB(NOW(), INTERVAL 120 DAY)),
  (4, 3, 'member',  DATE_SUB(NOW(), INTERVAL 120 DAY)),
  (4, 5, 'member',  DATE_SUB(NOW(), INTERVAL 118 DAY)),
  (4, 6, 'member',  DATE_SUB(NOW(), INTERVAL 110 DAY)),
  (5, 2, 'manager', DATE_SUB(NOW(), INTERVAL 60 DAY)),
  (5, 3, 'member',  DATE_SUB(NOW(), INTERVAL 58 DAY)),
  (5, 5, 'member',  DATE_SUB(NOW(), INTERVAL 55 DAY)),
  (5, 7, 'member',  DATE_SUB(NOW(), INTERVAL 50 DAY)),
  (6, 1, 'manager', DATE_SUB(NOW(), INTERVAL 5 DAY)),
  (6, 5, 'member',  DATE_SUB(NOW(), INTERVAL 5 DAY)),
  (6, 8, 'member',  DATE_SUB(NOW(), INTERVAL 4 DAY));

INSERT INTO tasks
  (id, project_id, title, description, assigned_to, priority, status, start_date, due_date,
   estimated_hours, actual_hours, created_by, created_at, updated_at)
VALUES
  -- Nova Commerce Platform (demo project for every Pulse module)
  (1, 1, 'Design checkout flow', 'Map the three-step checkout, error states and mobile layouts.', 6, 'high', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 40 DAY), DATE_SUB(CURDATE(), INTERVAL 30 DAY), 12, 14, 1,
   DATE_SUB(NOW(), INTERVAL 40 DAY), DATE_SUB(NOW(), INTERVAL 29 DAY)),
  (2, 1, 'Build product listing page', 'Responsive PLP with faceted filters and lazy-loaded imagery.', 4, 'medium', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 38 DAY), DATE_SUB(CURDATE(), INTERVAL 28 DAY), 16, 18, 1,
   DATE_SUB(NOW(), INTERVAL 38 DAY), DATE_SUB(NOW(), INTERVAL 27 DAY)),
  (3, 1, 'Implement cart service', 'Server-side cart persistence with optimistic client updates.', 3, 'urgent', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 25 DAY), DATE_SUB(CURDATE(), INTERVAL 1 DAY), 20, 8, 1,
   DATE_SUB(NOW(), INTERVAL 25 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (4, 1, 'Payment gateway integration', 'Integrate the payment provider, webhooks and idempotency keys.', 3, 'urgent', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 20 DAY), DATE_SUB(CURDATE(), INTERVAL 2 DAY), 24, 10, 1,
   DATE_SUB(NOW(), INTERVAL 20 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (5, 1, 'Checkout UI implementation', 'Implement the approved checkout design with inline validation.', 4, 'high', 'in_review',
   DATE_SUB(CURDATE(), INTERVAL 18 DAY), DATE_ADD(CURDATE(), INTERVAL 5 DAY), 18, 16, 1,
   DATE_SUB(NOW(), INTERVAL 18 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (6, 1, 'Order confirmation emails', 'Transactional templates with retry-safe delivery.', 4, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 5 DAY), DATE_ADD(CURDATE(), INTERVAL 8 DAY), 10, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 5 DAY), DATE_SUB(NOW(), INTERVAL 5 DAY)),
  (7, 1, 'Product search API', 'Typo-tolerant search endpoint with pagination and facets.', 7, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 6 DAY), DATE_ADD(CURDATE(), INTERVAL 12 DAY), 8, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 6 DAY), DATE_SUB(NOW(), INTERVAL 6 DAY)),
  (8, 1, 'Wishlist module', 'Saved items, stock-change notifications and empty states.', 6, 'low', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 3 DAY), DATE_ADD(CURDATE(), INTERVAL 15 DAY), 8, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (9, 1, 'Checkout accessibility audit', 'Keyboard navigation, focus order and screen-reader labels.', 4, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 10 DAY), 12, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (10, 1, 'QA regression suite', 'Automated regression for cart, payment and checkout happy paths.', 7, 'high', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 1 DAY), DATE_ADD(CURDATE(), INTERVAL 6 DAY), 6, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (11, 1, 'Payment retry & failure UX', 'Design and build recoverable payment failure states.', 6, 'high', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 1 DAY), DATE_ADD(CURDATE(), INTERVAL 4 DAY), 8, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (12, 1, 'Promo code engine', 'Stackable promotions with validation, limits and audit trail.', 4, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 1 DAY), DATE_ADD(CURDATE(), INTERVAL 18 DAY), 14, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (13, 1, 'Legacy coupon migration', 'Import historic coupon balances and reconcile duplicates.', 7, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 12 DAY), DATE_SUB(CURDATE(), INTERVAL 5 DAY), 4, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 12 DAY), DATE_SUB(NOW(), INTERVAL 12 DAY)),

  -- Atlas Mobile App
  (14, 2, 'Authentication & onboarding', 'OAuth, email verification and the three-screen onboarding flow.', 5, 'high', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 28 DAY), DATE_SUB(CURDATE(), INTERVAL 14 DAY), 16, 20, 1,
   DATE_SUB(NOW(), INTERVAL 28 DAY), DATE_SUB(NOW(), INTERVAL 13 DAY)),
  (15, 2, 'Push notification service', 'Token registration, topic routing and delivery receipts.', 5, 'high', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 16 DAY), DATE_ADD(CURDATE(), INTERVAL 2 DAY), 22, 8, 1,
   DATE_SUB(NOW(), INTERVAL 16 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (16, 2, 'Offline sync engine', 'Conflict-aware sync queue for cart and orders.', 3, 'urgent', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 20 DAY), DATE_SUB(CURDATE(), INTERVAL 3 DAY), 26, 10, 1,
   DATE_SUB(NOW(), INTERVAL 20 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (17, 2, 'Profile screen redesign', 'Profile, addresses and order history refresh.', 6, 'medium', 'in_review',
   DATE_SUB(CURDATE(), INTERVAL 12 DAY), DATE_ADD(CURDATE(), INTERVAL 4 DAY), 10, 8, 1,
   DATE_SUB(NOW(), INTERVAL 12 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (18, 2, 'Deep link routing', 'Universal links for products, promotions and order status.', 3, 'high', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 8 DAY), DATE_SUB(CURDATE(), INTERVAL 1 DAY), 8, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 8 DAY), DATE_SUB(NOW(), INTERVAL 8 DAY)),
  (19, 2, 'App store assets', 'Screenshots, preview video and localized copy.', 6, 'low', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 4 DAY), DATE_ADD(CURDATE(), INTERVAL 6 DAY), 6, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 4 DAY), DATE_SUB(NOW(), INTERVAL 4 DAY)),
  (20, 2, 'Crash reporting integration', 'Crashlytics-style reporting with release health dashboards.', 7, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 4 DAY), DATE_ADD(CURDATE(), INTERVAL 5 DAY), 6, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 4 DAY), DATE_SUB(NOW(), INTERVAL 4 DAY)),
  (21, 2, 'Beta release QA', 'End-to-end beta regression across iOS and Android.', 7, 'urgent', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 9 DAY), 14, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (22, 2, 'Biometric login', 'Face and fingerprint login with secure token storage.', 5, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 15 DAY), 12, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (23, 2, 'Analytics events', 'Track onboarding funnel and checkout conversion.', 7, 'medium', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 6 DAY), DATE_ADD(CURDATE(), INTERVAL 3 DAY), 8, 3, 1,
   DATE_SUB(NOW(), INTERVAL 6 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY)),

  -- Helios Design System
  (24, 3, 'Design token audit', 'Audit colors, spacing and typography tokens across products.', 6, 'medium', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 18 DAY), DATE_SUB(CURDATE(), INTERVAL 10 DAY), 10, 11, 2,
   DATE_SUB(NOW(), INTERVAL 18 DAY), DATE_SUB(NOW(), INTERVAL 9 DAY)),
  (25, 3, 'Button & form components', 'Accessible buttons, inputs, selects and validation states.', 4, 'high', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 12 DAY), DATE_ADD(CURDATE(), INTERVAL 8 DAY), 16, 6, 2,
   DATE_SUB(NOW(), INTERVAL 12 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (26, 3, 'Data table component', 'Sortable, virtualized table with sticky headers.', 8, 'medium', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 10 DAY), DATE_ADD(CURDATE(), INTERVAL 14 DAY), 12, 4, 2,
   DATE_SUB(NOW(), INTERVAL 10 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (27, 3, 'Accessibility documentation', 'WCAG guidance and component usage notes.', 8, 'low', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 3 DAY), DATE_ADD(CURDATE(), INTERVAL 20 DAY), 8, NULL, 2,
   DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (28, 3, 'Component usage guidelines', 'Do/don''t examples and composition patterns.', 6, 'low', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 18 DAY), 10, NULL, 2,
   DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (29, 3, 'Icon library expansion', 'Add product and navigation icons to the shared set.', 8, 'low', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 1 DAY), DATE_ADD(CURDATE(), INTERVAL 25 DAY), 6, NULL, 2,
   DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (30, 3, 'Dark mode theming', 'Token-based dark theme and contrast checks.', 4, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 1 DAY), DATE_ADD(CURDATE(), INTERVAL 22 DAY), 14, NULL, 2,
   DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),

  -- Orion Analytics Suite (completed)
  (31, 4, 'ETL pipeline', 'Nightly ETL with schema drift detection.', 3, 'high', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 110 DAY), DATE_SUB(CURDATE(), INTERVAL 40 DAY), 40, 38, 2,
   DATE_SUB(NOW(), INTERVAL 110 DAY), DATE_SUB(NOW(), INTERVAL 40 DAY)),
  (32, 4, 'Dashboard widgets', 'Drag-and-drop analytics widgets with saved layouts.', 6, 'medium', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 80 DAY), DATE_SUB(CURDATE(), INTERVAL 30 DAY), 24, 22, 2,
   DATE_SUB(NOW(), INTERVAL 80 DAY), DATE_SUB(NOW(), INTERVAL 29 DAY)),
  (33, 4, 'Report scheduler', 'Scheduled CSV and PDF report delivery.', 5, 'medium', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 70 DAY), DATE_SUB(CURDATE(), INTERVAL 20 DAY), 16, 15, 2,
   DATE_SUB(NOW(), INTERVAL 70 DAY), DATE_SUB(NOW(), INTERVAL 19 DAY)),

  -- Vertex CRM Migration
  (34, 5, 'Data migration plan', 'Migration waves, rollback plan and ownership matrix.', 3, 'high', 'in_review',
   DATE_SUB(CURDATE(), INTERVAL 30 DAY), DATE_ADD(CURDATE(), INTERVAL 5 DAY), 12, 11, 2,
   DATE_SUB(NOW(), INTERVAL 30 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (35, 5, 'Legacy contact dedupe', 'Deduplicate 120k contacts with fuzzy matching.', 7, 'urgent', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 15 DAY), DATE_SUB(CURDATE(), INTERVAL 4 DAY), 18, NULL, 2,
   DATE_SUB(NOW(), INTERVAL 15 DAY), DATE_SUB(NOW(), INTERVAL 15 DAY)),
  (36, 5, 'CRM field mapping', 'Map legacy fields to the new CRM data model.', 5, 'medium', 'completed',
   DATE_SUB(CURDATE(), INTERVAL 40 DAY), DATE_SUB(CURDATE(), INTERVAL 25 DAY), 8, 9, 2,
   DATE_SUB(NOW(), INTERVAL 40 DAY), DATE_SUB(NOW(), INTERVAL 24 DAY)),
  (37, 5, 'Cutover rehearsal', 'Rehearse the production cutover and validation checks.', 3, 'high', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 20 DAY), 16, NULL, 2,
   DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),

  -- Quantum API Gateway
  (38, 6, 'API specification', 'OpenAPI contract for the public gateway.', 5, 'high', 'in_progress',
   DATE_SUB(CURDATE(), INTERVAL 4 DAY), DATE_ADD(CURDATE(), INTERVAL 10 DAY), 16, 5, 1,
   DATE_SUB(NOW(), INTERVAL 4 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (39, 6, 'Rate limiting middleware', 'Per-tenant sliding-window rate limiting.', 5, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 3 DAY), DATE_ADD(CURDATE(), INTERVAL 25 DAY), 12, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (40, 6, 'Developer portal', 'API keys, documentation and usage analytics.', 8, 'medium', 'todo',
   DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 35 DAY), 20, NULL, 1,
   DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY));

INSERT INTO task_dependencies (task_id, depends_on_task_id, created_at) VALUES
  (5, 1, DATE_SUB(NOW(), INTERVAL 20 DAY)),
  (5, 3, DATE_SUB(NOW(), INTERVAL 20 DAY)),
  (9, 5, DATE_SUB(NOW(), INTERVAL 10 DAY)),
  (10, 4, DATE_SUB(NOW(), INTERVAL 9 DAY)),
  (10, 5, DATE_SUB(NOW(), INTERVAL 9 DAY)),
  (11, 4, DATE_SUB(NOW(), INTERVAL 8 DAY)),
  (21, 15, DATE_SUB(NOW(), INTERVAL 10 DAY)),
  (21, 17, DATE_SUB(NOW(), INTERVAL 10 DAY)),
  (21, 18, DATE_SUB(NOW(), INTERVAL 10 DAY)),
  (22, 14, DATE_SUB(NOW(), INTERVAL 12 DAY)),
  (35, 34, DATE_SUB(NOW(), INTERVAL 15 DAY)),
  (37, 34, DATE_SUB(NOW(), INTERVAL 10 DAY)),
  (37, 35, DATE_SUB(NOW(), INTERVAL 10 DAY)),
  (39, 38, DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (40, 38, DATE_SUB(NOW(), INTERVAL 2 DAY));

INSERT INTO task_comments (task_id, user_id, body, created_at) VALUES
  (3, 3, 'Cart persistence is working locally. Next step is reconciling anonymous carts after login.', DATE_SUB(NOW(), INTERVAL 4 DAY)),
  (3, 1, 'Please pair with QA on the anonymous-to-authenticated merge case before moving this to review.', DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (4, 3, 'Provider sandbox webhooks are configured. Idempotency keys still need a retry test.', DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (4, 1, 'This is now past due. Flagging it as the top blocker for checkout.', DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (5, 4, 'Validation states are done. Waiting on the accessibility audit before completion.', DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (15, 5, 'Topic routing is complete; delivery receipts need staging verification.', DATE_SUB(NOW(), INTERVAL 5 DAY)),
  (16, 3, 'Conflict resolution strategy documented. Sync queue still failing on cold start.', DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (25, 4, 'Form components are ready for review. Dark mode variants come next.', DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (35, 7, 'Dedupe rules need a final review before we can start the import.', DATE_SUB(NOW(), INTERVAL 1 DAY));

INSERT INTO activity_logs (project_id, task_id, user_id, action, details, created_at) VALUES
  (1, 4, 1, 'task.updated', 'Aarav flagged Payment gateway integration as past due.', DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (1, 5, 4, 'task.status_changed', 'Sarah moved Checkout UI implementation to In Review.', DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (1, 3, 3, 'comment.added', 'Daniel commented on Implement cart service.', DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (2, 16, 3, 'task.updated', 'Daniel updated the offline sync conflict strategy.', DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (2, 17, 6, 'task.status_changed', 'Emma moved Profile screen redesign to In Review.', DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (3, 25, 4, 'task.status_changed', 'Sarah moved Button & form components to In Progress.', DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (4, 33, 2, 'project.completed', 'Priya marked Orion Analytics Suite as completed.', DATE_SUB(NOW(), INTERVAL 9 DAY)),
  (5, 35, 7, 'comment.added', 'Alex commented on Legacy contact dedupe.', DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (6, 38, 5, 'task.created', 'Michael created API specification.', DATE_SUB(NOW(), INTERVAL 4 DAY));

INSERT INTO notifications (user_id, title, message, link, is_read, created_at) VALUES
  (1, 'Payment integration is overdue', 'Payment gateway integration is 2 days past its deadline and blocks 2 tasks.', '/kanban?project=1', 0, DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (1, 'New workload insight', 'Sarah Kim is at 135% capacity on Nova Commerce Platform.', '/pulse?project=1', 0, DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (1, 'Comment on cart service', 'Daniel Carter added a progress note to Implement cart service.', '/tasks?project=1', 1, DATE_SUB(NOW(), INTERVAL 3 DAY)),
  (1, 'Risk score increased', 'Vertex CRM Migration moved into the high-risk band.', '/pulse?project=5', 0, DATE_SUB(NOW(), INTERVAL 2 DAY)),
  (2, 'Checkout review requested', 'Checkout UI implementation is ready for review.', '/kanban?project=1', 1, DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (3, 'Task due soon', 'Offline sync engine is due in 3 days.', '/tasks', 0, DATE_SUB(NOW(), INTERVAL 1 DAY)),
  (4, 'New comment', 'Aarav Mehta commented on Checkout UI implementation.', '/tasks?project=1', 0, DATE_SUB(NOW(), INTERVAL 1 DAY));

-- Truthful completion check: 40 tasks, 15 dependencies, 8 users, 6 projects.
SELECT 'Karya schema loaded' AS status,
       (SELECT COUNT(*) FROM users) AS users,
       (SELECT COUNT(*) FROM projects) AS projects,
       (SELECT COUNT(*) FROM tasks) AS tasks,
       (SELECT COUNT(*) FROM task_dependencies) AS dependencies;
