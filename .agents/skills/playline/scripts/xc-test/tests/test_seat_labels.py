"""L1：operation 座位换算走 ctx.seats（能力 seats.labels），越界报错；autogp 不设人数缺省。"""
import pytest

from features.operation import codec


def test_seat_index_uses_labels_and_rejects_out_of_range():
    assert codec.seat_index("C", ["A", "B", "C"]) == 2
    assert codec.seat_index("东", ["东", "南", "西"]) == 0
    with pytest.raises(codec.EncodeError, match="越界"):
        codec.seat_index("D", ["A", "B", "C"])
    with pytest.raises(codec.EncodeError, match="越界"):
        codec.seat_name(3, ["A", "B", "C"])


def test_autogp_encode_requires_players():
    from execution.autogp import AutogpBackend
    with pytest.raises(ValueError, match="players"):
        AutogpBackend().encode([], {"feature": "operation"})
    assert AutogpBackend().encode([], {"feature": "operation", "players": 3}).players == 3
