"""Pure-function Operational Transformation (OT) for insert/delete text operations."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class TextOp:
    """Immutable text operation: insert(pos, text) or delete(pos, length)."""

    op_type: Literal["insert", "delete"]
    pos: int
    text: str = ""
    length: int = 0
    site_id: int = 0

    def __post_init__(self) -> None:
        if self.pos < 0:
            raise ValueError("pos must be non-negative")
        if self.op_type == "insert":
            if not self.text:
                raise ValueError("insert op requires non-empty text")
        elif self.op_type == "delete":
            if self.length <= 0:
                raise ValueError("delete op requires positive length")
        else:
            raise ValueError(f"Unsupported op_type: {self.op_type}")


def apply_op(content: str, op: TextOp) -> str:
    """Apply a single TextOp to content and return the new string."""
    pos = min(max(op.pos, 0), len(content))
    if op.op_type == "insert":
        return content[:pos] + op.text + content[pos:]
    end = min(pos + op.length, len(content))
    return content[:pos] + content[end:]


def apply_ops(content: str, ops: Sequence[TextOp]) -> str:
    """Apply a sequence of TextOps in order."""
    result = content
    for op in ops:
        result = apply_op(result, op)
    return result


def transform_pair(a: TextOp, b: TextOp) -> tuple[list[TextOp], list[TextOp]]:
    """Transform concurrent ops (a, b) returning (a_prime, b_prime) satisfying TP1.

    apply_ops(apply_op(doc, b), a_prime) == apply_ops(apply_op(doc, a), b_prime)
    """
    if a.op_type == "insert" and b.op_type == "insert":
        return _transform_ins_ins(a, b)
    if a.op_type == "insert" and b.op_type == "delete":
        a_p, b_p = _transform_ins_del(a, b)
        return a_p, b_p
    if a.op_type == "delete" and b.op_type == "insert":
        b_p, a_p = _transform_ins_del(b, a)
        return a_p, b_p
    return _transform_del_del(a, b)


def _transform_ins_ins(a: TextOp, b: TextOp) -> tuple[list[TextOp], list[TextOp]]:
    if a.pos < b.pos:
        return [a], [TextOp("insert", b.pos + len(a.text), text=b.text, site_id=b.site_id)]
    if a.pos > b.pos:
        return [TextOp("insert", a.pos + len(b.text), text=a.text, site_id=a.site_id)], [b]
    # Same position: deterministic tie-break by site_id (lower site_id goes first)
    if a.site_id < b.site_id:
        return [a], [TextOp("insert", b.pos + len(a.text), text=b.text, site_id=b.site_id)]
    return [TextOp("insert", a.pos + len(b.text), text=a.text, site_id=a.site_id)], [b]


def _transform_ins_del(ins: TextOp, dele: TextOp) -> tuple[list[TextOp], list[TextOp]]:
    del_end = dele.pos + dele.length
    if ins.pos <= dele.pos:
        return (
            [ins],
            [TextOp("delete", dele.pos + len(ins.text), length=dele.length, site_id=dele.site_id)],
        )
    if ins.pos >= del_end:
        return (
            [TextOp("insert", ins.pos - dele.length, text=ins.text, site_id=ins.site_id)],
            [dele],
        )
    # Insert is strictly inside deleted range [dele.pos, del_end):
    # After dele, ins lands at dele.pos.
    # After ins, dele splits into [dele.pos, ins.pos) and the remainder shifted after ins.text.
    left_len = ins.pos - dele.pos
    right_len = del_end - ins.pos
    split_deletes: list[TextOp] = []
    if left_len > 0:
        split_deletes.append(TextOp("delete", dele.pos, length=left_len, site_id=dele.site_id))
    if right_len > 0:
        split_deletes.append(
            TextOp("delete", dele.pos + len(ins.text), length=right_len, site_id=dele.site_id)
        )
    return (
        [TextOp("insert", dele.pos, text=ins.text, site_id=ins.site_id)],
        split_deletes,
    )


def _transform_del_del(a: TextOp, b: TextOp) -> tuple[list[TextOp], list[TextOp]]:
    a_end = a.pos + a.length
    b_end = b.pos + b.length

    if a_end <= b.pos:
        return [a], [TextOp("delete", b.pos - a.length, length=b.length, site_id=b.site_id)]
    if b_end <= a.pos:
        return [TextOp("delete", a.pos - b.length, length=a.length, site_id=a.site_id)], [b]

    # Overlapping deletes
    a_rem = (b.pos - a.pos if a.pos < b.pos else 0) + (a_end - b_end if a_end > b_end else 0)
    b_rem = (a.pos - b.pos if b.pos < a.pos else 0) + (b_end - a_end if b_end > a_end else 0)
    start = min(a.pos, b.pos)

    a_prime = [TextOp("delete", start, length=a_rem, site_id=a.site_id)] if a_rem > 0 else []
    b_prime = [TextOp("delete", start, length=b_rem, site_id=b.site_id)] if b_rem > 0 else []
    return a_prime, b_prime


def transform_against_history(op: TextOp, history: Sequence[TextOp]) -> list[TextOp]:
    """Transform a client op against a sequence of already-committed server ops."""
    current_ops: list[TextOp] = [op]
    for committed in history:
        next_ops: list[TextOp] = []
        comp = committed
        for item in current_ops:
            item_prime, comp_prime_list = transform_pair(item, comp)
            next_ops.extend(item_prime)
            # If comp split (only happens if item was insert inside comp delete),
            # subsequent items in current_ops are transformed against each piece.
            if len(comp_prime_list) == 1:
                comp = comp_prime_list[0]
            elif len(comp_prime_list) == 0:
                break
            else:
                # Propagate split pieces across remaining items
                remaining = current_ops[current_ops.index(item) + 1 :]
                for rem_item in remaining:
                    rem_ops = [rem_item]
                    for piece in comp_prime_list:
                        new_rem: list[TextOp] = []
                        for r in rem_ops:
                            r_p, _ = transform_pair(r, piece)
                            new_rem.extend(r_p)
                        rem_ops = new_rem
                    next_ops.extend(rem_ops)
                current_ops = next_ops
                break
        else:
            current_ops = next_ops
    return current_ops
