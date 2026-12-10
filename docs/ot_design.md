# Operational Transformation (OT) Design

## Data Model

Operations in `rtworkspace.ot` are immutable `TextOp` records:
- `insert(pos, text, site_id)`
- `delete(pos, length, site_id)`

Each document in the database stores:
- `content`: current authoritative string
- `version`: integer count of committed operations (starts at `0`)
- `operations`: append-only table keyed by `(document_id, version)`

## Transformation Rules (`transform_pair`)

`transform_pair(a, b)` returns `(a_prime, b_prime)` such that TP1 holds:
`apply_ops(apply_op(doc, b), a_prime) == apply_ops(apply_op(doc, a), b_prime)`.

1. **Insert vs Insert**:
   - Disjoint positions shift the later insert by the earlier insert's length.
   - Equal positions tie-break deterministically by `site_id` (lower `site_id` stays at `pos`; higher `site_id` shifts right).
2. **Insert vs Delete**:
   - Insert before or at `delete.pos` shifts `delete.pos` right by `len(insert.text)`.
   - Insert at or after `delete.pos + delete.length` shifts `insert.pos` left by `delete.length`.
   - Insert strictly inside `[delete.pos, delete.pos + delete.length)` lands at `delete.pos`, while the concurrent delete splits into left and right `delete` operations around the inserted text.
3. **Delete vs Delete**:
   - Disjoint deletes shift the later delete left by the earlier delete's length.
   - Overlapping or contained deletes trim the overlapping span so each character is deleted at most once (returning `[]` when a delete is completely subsumed).

## Server Serialization

`commit_document_op` acquires a per-document lock, refreshes the document row, loads all operations with `version > base_version`, transforms the incoming op via `transform_against_history`, applies the result, increments `version`, and commits atomically. Requests with `base_version > doc.version` are rejected with HTTP `409` (or WS `CONFLICT`).
