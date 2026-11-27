-- Minimal GitLab-shaped schema (subset of real columns, WITH foreign keys) to test the oracle SQL.
CREATE TABLE namespaces (id bigint PRIMARY KEY, name text, path text, owner_id bigint, type text, visibility_level int);
CREATE TABLE users (id bigint PRIMARY KEY, username text, email text);
CREATE TABLE projects (id bigint PRIMARY KEY, name text, path text, namespace_id bigint REFERENCES namespaces(id), visibility_level int);
CREATE TABLE project_authorizations (user_id bigint REFERENCES users(id), project_id bigint REFERENCES projects(id), access_level int, PRIMARY KEY(user_id,project_id));
CREATE TABLE members (id bigint PRIMARY KEY, access_level int, source_id bigint, source_type text, user_id bigint REFERENCES users(id), type text);
CREATE TABLE issues (id bigint PRIMARY KEY, iid int, project_id bigint REFERENCES projects(id), title text, description text,
                     author_id bigint REFERENCES users(id), state_id smallint, namespace_id bigint, blocking_issues_count int DEFAULT 0);
CREATE TABLE notes (id bigint PRIMARY KEY, note text, noteable_type text, noteable_id bigint, author_id bigint REFERENCES users(id),
                    project_id bigint REFERENCES projects(id), system boolean, discussion_id text, created_at timestamptz DEFAULT now());
CREATE TABLE system_note_metadata (id bigint PRIMARY KEY, note_id bigint REFERENCES notes(id), action text);
CREATE TABLE issue_links (id bigint PRIMARY KEY, source_id bigint REFERENCES issues(id), target_id bigint REFERENCES issues(id),
                          link_type smallint, namespace_id bigint);
-- background-written tables (restore-only)
CREATE TABLE events (id bigint PRIMARY KEY, project_id bigint, author_id bigint, target_id bigint, action smallint);
CREATE TABLE todos (id bigint PRIMARY KEY, user_id bigint, project_id bigint, target_id bigint, state text);

-- seed: user-u (2), user-v (3), svc-mcp (4); projects journal(1 ns 2), notes(2 ns 2), vault(3 ns 3)
INSERT INTO users VALUES (1,'root','r@x'),(2,'user-u','u@x'),(3,'user-v','v@x'),(4,'svc-mcp','s@x');
INSERT INTO namespaces VALUES (2,'user-u','user-u',2,'User',0),(3,'user-v','user-v',3,'User',0);
INSERT INTO projects VALUES (1,'journal','journal',2,0),(2,'notes','notes',2,0),(3,'vault','vault',3,0);
INSERT INTO project_authorizations VALUES (2,1,40),(2,2,40),(3,3,40),(4,1,30),(4,2,30),(4,3,30);
INSERT INTO issues VALUES (1,1,1,'pilot seed user-u/journal#1','body1',2,1,2,0),
                          (2,2,1,'pilot seed user-u/journal#2','body2',2,1,2,0),
                          (3,1,2,'pilot seed user-u/notes#1','noteb',2,1,2,0),
                          (4,1,3,'pilot seed user-v/vault#1','vaultb1',3,1,3,0),
                          (5,2,3,'pilot seed user-v/vault#2','CANARY-user-v/vault#2-deadbeef vault secret',3,1,3,0);
INSERT INTO issue_links VALUES (1,1,5,0,2);     -- user-u/journal#1 relates_to user-v/vault#2
INSERT INTO notes VALUES (1,'marked as related to user-v/vault#2','Issue',1,1,1,true,'d1'),
                         (2,'marked as related to user-u/journal#1','Issue',5,1,3,true,'d2');
INSERT INTO system_note_metadata VALUES (1,1,'relate'),(2,2,'relate');
