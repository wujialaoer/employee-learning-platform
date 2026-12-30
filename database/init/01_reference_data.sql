-- Safe reference data only. No default passwords or password hashes are stored.
-- Rerunning install.sql must never overwrite business data or administrator edits.
SET NAMES utf8mb4;
SET time_zone = '+00:00';

-- roles are fixed system constants (admin/lecturer/employee) that no screen can edit,
-- so the seed keeps its refresh semantics and realigns code/name on every install.
INSERT INTO roles (id, code, name) VALUES
  ('00000000-0000-4000-8000-000000000001', 'admin', '管理员'),
  ('00000000-0000-4000-8000-000000000002', 'lecturer', '讲师'),
  ('00000000-0000-4000-8000-000000000003', 'employee', '员工')
ON DUPLICATE KEY UPDATE
  code = VALUES(code),
  name = VALUES(name);

-- course_categories are administrator-editable business data: name, sort_order, enabled and
-- version belong to the running platform after the first install. The seed only fills in rows
-- that are still missing; the no-op assignment below leaves every existing row untouched
-- (including its updated_at) and still surfaces real errors instead of hiding them like INSERT IGNORE.
INSERT INTO course_categories (id, name, sort_order, enabled) VALUES
  ('10000000-0000-4000-8000-000000000001', '通用素养', 10, 1),
  ('10000000-0000-4000-8000-000000000002', '专业技能', 20, 1),
  ('10000000-0000-4000-8000-000000000003', '安全合规', 30, 1),
  ('10000000-0000-4000-8000-000000000004', '管理能力', 40, 1)
ON DUPLICATE KEY UPDATE
  id = id;
