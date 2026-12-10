"""Unit tests and seeded randomized convergence tests for Operational Transformation."""

import random

import pytest

from rtworkspace.ot import TextOp, apply_op, apply_ops, transform_against_history, transform_pair


@pytest.mark.parametrize(
    ("doc", "op_a", "op_b", "expected"),
    [
        pytest.param(
            "hello",
            TextOp("insert", 0, text="A", site_id=1),
            TextOp("insert", 5, text="B", site_id=2),
            "AhelloB",
            id="ins_ins_disjoint",
        ),
        pytest.param(
            "hello",
            TextOp("insert", 2, text="X", site_id=1),
            TextOp("insert", 2, text="Y", site_id=2),
            "heXYllo",
            id="ins_ins_same_pos_tiebreak",
        ),
        pytest.param(
            "hello world",
            TextOp("insert", 2, text="ZZ", site_id=1),
            TextOp("delete", 6, length=5, site_id=2),
            "heZZllo ",
            id="ins_before_del",
        ),
        pytest.param(
            "hello world",
            TextOp("insert", 8, text="!", site_id=1),
            TextOp("delete", 0, length=6, site_id=2),
            "wo!rld",
            id="ins_after_del",
        ),
        pytest.param(
            "abcdef",
            TextOp("insert", 3, text="XY", site_id=1),
            TextOp("delete", 1, length=4, site_id=2),
            "aXYf",
            id="ins_inside_del",
        ),
        pytest.param(
            "0123456789",
            TextOp("delete", 1, length=2, site_id=1),
            TextOp("delete", 5, length=3, site_id=2),
            "03489",
            id="del_del_disjoint",
        ),
        pytest.param(
            "0123456789",
            TextOp("delete", 2, length=4, site_id=1),
            TextOp("delete", 4, length=4, site_id=2),
            "0189",
            id="del_del_overlapping",
        ),
        pytest.param(
            "0123456789",
            TextOp("delete", 1, length=6, site_id=1),
            TextOp("delete", 3, length=2, site_id=2),
            "0789",
            id="del_del_contained",
        ),
    ],
)
def test_tp1_convergence_cases(doc: str, op_a: TextOp, op_b: TextOp, expected: str) -> None:
    """Verify TP1: apply(apply(doc, b), a') == apply(apply(doc, a), b') == expected."""
    a_prime, b_prime = transform_pair(op_a, op_b)
    path_ab = apply_ops(apply_op(doc, op_a), b_prime)
    path_ba = apply_ops(apply_op(doc, op_b), a_prime)
    assert path_ab == expected
    assert path_ba == expected


@pytest.mark.parametrize(
    ("op_type", "pos", "text", "length"),
    [
        pytest.param("insert", -1, "a", 0, id="negative_pos"),
        pytest.param("insert", 0, "", 0, id="empty_insert_text"),
        pytest.param("delete", 0, "", 0, id="zero_delete_length"),
        pytest.param("delete", 0, "", -3, id="negative_delete_length"),
    ],
)
def test_text_op_validation(op_type: str, pos: int, text: str, length: int) -> None:
    """Invalid TextOp arguments raise ValueError."""
    with pytest.raises(ValueError):
        TextOp(op_type=op_type, pos=pos, text=text, length=length)  # type: ignore[arg-type]


def test_apply_op_clamps_out_of_range_positions() -> None:
    """Out-of-range positions clamp cleanly without raising IndexError."""
    assert apply_op("abc", TextOp("insert", 999, text="Z")) == "abcZ"
    assert apply_op("abc", TextOp("delete", 999, length=5)) == "abc"
    assert apply_op("abc", TextOp("delete", 1, length=50)) == "a"


@pytest.mark.parametrize(
    ("seed", "num_clients", "rounds"),
    [
        pytest.param(42, 2, 40, id="two_clients_seed_42"),
        pytest.param(1337, 3, 40, id="three_clients_seed_1337"),
        pytest.param(9001, 3, 60, id="three_clients_seed_9001"),
    ],
)
def test_seeded_randomized_ot_convergence(seed: int, num_clients: int, rounds: int) -> None:
    """Simulate concurrent clients generating random ops and syncing with server history."""
    rng = random.Random(seed)
    server_doc = "initial collaborative text"
    server_history: list[TextOp] = []

    # Each client tracks its local shadow of (doc, last_synced_version)
    clients = [
        {"doc": server_doc, "version": 0, "site_id": idx + 1} for idx in range(num_clients)
    ]

    for _ in range(rounds):
        # Pick 1..num_clients to generate concurrent ops from their current local state
        active = rng.sample(clients, k=rng.randint(1, num_clients))
        pending: list[tuple[dict, TextOp, int]] = []

        for client_state in active:
            doc = client_state["doc"]
            if len(doc) == 0 or rng.random() < 0.65:
                pos = rng.randint(0, len(doc))
                token = "".join(rng.choices("abcdefghij ", k=rng.randint(1, 4)))
                op = TextOp("insert", pos, text=token, site_id=client_state["site_id"])
            else:
                pos = rng.randint(0, len(doc) - 1)
                max_len = min(4, len(doc) - pos)
                length = rng.randint(1, max_len)
                op = TextOp("delete", pos, length=length, site_id=client_state["site_id"])
            pending.append((client_state, op, client_state["version"]))

        # Server receives pending ops in shuffled order and transforms each against missed history
        rng.shuffle(pending)
        for _client_state, raw_op, base_ver in pending:
            missed = server_history[base_ver:]
            transformed = transform_against_history(raw_op, missed)
            for t_op in transformed:
                server_doc = apply_op(server_doc, t_op)
                server_history.append(t_op)

        # All clients catch up from server_history
        for client_state in clients:
            missed = server_history[client_state["version"] :]
            client_state["doc"] = apply_ops(client_state["doc"], missed)
            client_state["version"] = len(server_history)

    for client_state in clients:
        assert client_state["doc"] == server_doc
