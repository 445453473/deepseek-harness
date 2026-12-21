# -*- coding: utf-8 -*-
"""Canonical coverage denominator from 1-spec spec_items (no generated reports)."""

SERVER_DUTIES = ("server", "both", "room")
CLIENT_DUTIES = ("client", "both")


def duty_of(item: dict) -> str:
    return str(item.get("duty") or "").strip()


def is_server(item: dict) -> bool:
    return duty_of(item) in SERVER_DUTIES


def is_client(item: dict) -> bool:
    return duty_of(item) in CLIENT_DUTIES


def server_items(items: list[dict]) -> list[dict]:
    return [item for item in items if is_server(item)]


def client_items(items: list[dict]) -> list[dict]:
    return [item for item in items if is_client(item)]
