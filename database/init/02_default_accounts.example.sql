-- EXAMPLE ONLY: replace placeholders through your local migration/seed process.
-- Do not put a real password, Argon2id hash, Session token, or MinIO key in this file.
-- The application should generate the hash at runtime from a secret supplied by configuration.
-- Example bind parameters:
--   :admin_id / :admin_username / :admin_password_hash
--   :lecturer_id / :lecturer_username / :lecturer_password_hash
--   :employee_id / :employee_username / :employee_password_hash
--   :lecturer2_id / :lecturer2_username / :lecturer2_password_hash
--   :multi_role_id / :multi_role_username / :multi_role_password_hash

SET NAMES utf8mb4;
SET time_zone = '+00:00';

-- INSERT INTO users (id, username, password_hash, display_name, must_change_password)
-- VALUES
--   (:admin_id, :admin_username, :admin_password_hash, '系统管理员', 1),
--   (:lecturer_id, :lecturer_username, :lecturer_password_hash, '示例讲师', 1),
--   (:employee_id, :employee_username, :employee_password_hash, '示例员工', 1),
--   (:lecturer2_id, :lecturer2_username, :lecturer2_password_hash, '示例讲师二', 1),
--   (:multi_role_id, :multi_role_username, :multi_role_password_hash, '多角色演示账号', 1);

-- INSERT INTO user_roles (user_id, role_id) VALUES
--   (:admin_id, '00000000-0000-4000-8000-000000000001'),
--   (:lecturer_id, '00000000-0000-4000-8000-000000000002'),
--   (:employee_id, '00000000-0000-4000-8000-000000000003'),
--   (:lecturer2_id, '00000000-0000-4000-8000-000000000002'),
--   (:multi_role_id, '00000000-0000-4000-8000-000000000002'),
--   (:multi_role_id, '00000000-0000-4000-8000-000000000003');
