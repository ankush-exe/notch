CREATE TABLE workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
INSERT INTO workspaces(id, name, created_at, updated_at)
VALUES ('default', 'Workspace', strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now'), strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now'));

CREATE TABLE tree_nodes (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    parent_id TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('folder', 'note')),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    sort_order INTEGER NOT NULL DEFAULT 0,
    metadata TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (id, workspace_id),
    FOREIGN KEY (parent_id, workspace_id) REFERENCES tree_nodes(id, workspace_id) ON DELETE CASCADE,
    CHECK (parent_id IS NULL OR parent_id <> id)
);
CREATE INDEX idx_tree_nodes_parent_order ON tree_nodes(workspace_id, parent_id, sort_order, title COLLATE NOCASE);
CREATE INDEX idx_tree_nodes_kind ON tree_nodes(kind, workspace_id);

INSERT INTO tree_nodes(id, workspace_id, parent_id, kind, title, created_at, updated_at)
SELECT id, 'default', NULL, 'note', title, created_at, updated_at FROM notes;

CREATE TRIGGER tree_note_payload_insert
BEFORE INSERT ON tree_nodes WHEN NEW.kind='note' BEGIN
    SELECT RAISE(ABORT, 'Note node has no note content') WHERE NOT EXISTS (SELECT 1 FROM notes WHERE id=NEW.id);
END;

CREATE TRIGGER tree_note_payload_update
BEFORE UPDATE OF kind, id ON tree_nodes WHEN NEW.kind='note' BEGIN
    SELECT RAISE(ABORT, 'Note node has no note content') WHERE NOT EXISTS (SELECT 1 FROM notes WHERE id=NEW.id);
END;

CREATE TRIGGER tree_node_parent_insert
BEFORE INSERT ON tree_nodes WHEN NEW.parent_id IS NOT NULL BEGIN
    SELECT RAISE(ABORT, 'Parent node does not exist')
    WHERE NOT EXISTS (SELECT 1 FROM tree_nodes WHERE id=NEW.parent_id AND workspace_id=NEW.workspace_id);
    SELECT RAISE(ABORT, 'Folders can only be placed inside folders')
    WHERE NEW.kind='folder' AND EXISTS (SELECT 1 FROM tree_nodes WHERE id=NEW.parent_id AND kind <> 'folder');
END;

CREATE TRIGGER tree_node_parent_update
BEFORE UPDATE OF parent_id, workspace_id, kind ON tree_nodes BEGIN
    SELECT RAISE(ABORT, 'Folders can only be placed inside folders')
    WHERE NEW.parent_id IS NOT NULL AND NEW.kind='folder'
      AND EXISTS (SELECT 1 FROM tree_nodes WHERE id=NEW.parent_id AND kind <> 'folder');
    SELECT RAISE(ABORT, 'Cannot move node into itself or a descendant')
    WHERE NEW.parent_id=OLD.id OR EXISTS (
        WITH RECURSIVE descendants(id) AS (
            SELECT id FROM tree_nodes WHERE parent_id=OLD.id
            UNION ALL
            SELECT n.id FROM tree_nodes n JOIN descendants d ON n.parent_id=d.id
        ) SELECT 1 FROM descendants WHERE id=NEW.parent_id
    );
END;

CREATE TRIGGER note_title_to_node
AFTER UPDATE OF title ON notes WHEN NEW.title <> OLD.title BEGIN
    UPDATE tree_nodes SET title=NEW.title, updated_at=NEW.updated_at WHERE id=NEW.id AND kind='note';
END;

CREATE TRIGGER node_title_to_note
AFTER UPDATE OF title ON tree_nodes WHEN NEW.kind='note' AND NEW.title <> OLD.title BEGIN
    UPDATE notes SET title=NEW.title, updated_at=NEW.updated_at WHERE id=NEW.id;
END;

CREATE TRIGGER tree_node_delete_note
AFTER DELETE ON tree_nodes WHEN OLD.kind='note' BEGIN
    DELETE FROM notes WHERE id=OLD.id;
END;

CREATE TRIGGER note_delete_tree_node
AFTER DELETE ON notes BEGIN
    DELETE FROM tree_nodes WHERE id=OLD.id;
END;
