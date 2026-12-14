"""The input: legs, proposed duties, timetable updates, and the snapshots they produce."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any

BASE = "base"  # the label of the plan for the timetable before any update
CREWS = 2  # brief: "You have two crews." Each crew takes at most one duty.


class InputError(ValueError):
    """The input does not match the format described in the brief."""


@dataclass(frozen=True)
class Leg:
    """One flight. Times are minutes from midnight."""

    id: str
    origin: str
    destination: str
    depart: int
    arrive: int


@dataclass(frozen=True)
class Update:
    """New departure and arrival times for one leg. Updates accumulate."""

    name: str
    leg: str
    depart: int
    arrive: int


@dataclass(frozen=True)
class Problem:
    legs: dict[str, Leg]  # in input order
    proposals: dict[str, tuple[str, ...]]  # duty ID -> leg IDs in flying order, in input order
    updates: tuple[Update, ...]


@dataclass(frozen=True)
class Snapshot:
    """The timetable at one point in the day: the base schedule, or the base after some updates."""

    name: str
    legs: dict[str, Leg]
    proposals: dict[str, tuple[str, ...]]


def snapshots(problem: Problem) -> Iterator[Snapshot]:
    """Yield the base timetable, then one timetable per update, each building on the last."""
    legs = dict(problem.legs)
    yield Snapshot(BASE, dict(legs), problem.proposals)
    for update in problem.updates:
        legs[update.leg] = replace(legs[update.leg], depart=update.depart, arrive=update.arrive)
        yield Snapshot(update.name, dict(legs), problem.proposals)


# --- Reading input -----------------------------------------------------------------------------


def read_json(path: str) -> Any:
    """Read JSON from a file, or from standard input when path is '-'."""
    try:
        if path == "-":
            text = sys.stdin.read()
        else:
            with open(path, encoding="utf-8-sig") as file:  # -sig: accept a Windows byte-order mark
                text = file.read()
        return json.loads(text.removeprefix("\ufeff"), object_pairs_hook=_no_repeated_keys)
    except OSError as error:
        raise InputError(f"Could not read {path}: {error.strerror}.") from error
    except json.JSONDecodeError as error:
        raise InputError(
            f"{path} is not valid JSON (line {error.lineno}, column {error.colno}: {error.msg})."
        ) from error


def load_problem(path: str) -> Problem:
    return parse_problem(read_json(path))


def parse_problem(data: Any) -> Problem:
    """Turn decoded JSON into a Problem, or raise InputError describing the first mistake.

    The brief promises well-formed input, so these checks are a safety net: they stop a file
    the planner cannot read safely (wrong types, unknown or repeated IDs, an arrival that is not
    after its departure) from producing a plan that looks valid. Other values, such as times
    outside 0 to 1440, are accepted, because no rule depends on them.
    """
    if not isinstance(data, Mapping):
        raise InputError("The input must be a JSON object with legs, proposals and updates.")

    legs: dict[str, Leg] = {}
    for index, raw in enumerate(_list(data, "legs")):
        where = f"legs[{index}]"
        leg = Leg(
            id=_text(raw, "id", where),
            origin=_text(raw, "origin", where),
            destination=_text(raw, "destination", where),
            depart=_minute(raw, "depart", where),
            arrive=_minute(raw, "arrive", where),
        )
        if leg.id in legs:
            raise InputError(f"Leg {leg.id} is listed twice.")
        _departure_first(leg.depart, leg.arrive, f"Leg {leg.id}")
        legs[leg.id] = leg

    raw_proposals = data.get("proposals", {})
    if not isinstance(raw_proposals, Mapping):
        raise InputError("proposals must be an object that maps duty IDs to lists of leg IDs.")
    proposals: dict[str, tuple[str, ...]] = {}
    for duty_id, leg_ids in raw_proposals.items():
        if not isinstance(leg_ids, list) or not all(isinstance(leg_id, str) for leg_id in leg_ids):
            raise InputError(f"Duty {duty_id} must be a list of leg IDs.")
        for leg_id in leg_ids:
            if leg_id not in legs:
                raise InputError(f"Duty {duty_id} uses leg {leg_id}, which is not in legs.")
        # A duty with 0 or more than 3 legs, or a repeated leg, is still read: rules.check_duty
        # marks it not legal, so one bad proposal does not stop the whole day being planned.
        proposals[duty_id] = tuple(leg_ids)

    updates: list[Update] = []
    names = {BASE}
    for index, raw in enumerate(_list(data, "updates")):
        where = f"updates[{index}]"
        update = Update(
            name=_text(raw, "name", where),
            leg=_text(raw, "leg", where),
            depart=_minute(raw, "depart", where),
            arrive=_minute(raw, "arrive", where),
        )
        if update.name in names:
            raise InputError(f"Update name {update.name!r} is used twice or clashes with 'base'.")
        if update.leg not in legs:
            raise InputError(f"Update {update.name} changes leg {update.leg}, which is not in legs.")
        _departure_first(update.depart, update.arrive, f"Update {update.name}")
        names.add(update.name)
        updates.append(update)

    return Problem(legs, proposals, tuple(updates))


def _no_repeated_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # Plain json.load keeps the last of two equal keys without a word; a repeated duty ID would
    # silently drop a proposal, so refuse it instead.
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"The key {key!r} appears twice in the same JSON object.")
        result[key] = value
    return result


def _list(data: Mapping[str, Any], key: str) -> list[Any]:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise InputError(f"{key} must be a list.")
    return value


def _text(raw: Any, key: str, where: str) -> str:
    if not isinstance(raw, Mapping):
        raise InputError(f"{where} must be a JSON object.")
    value = raw.get(key)
    if not isinstance(value, str) or not value:
        raise InputError(f"{where}.{key} must be a non-empty string.")
    return value


def _minute(raw: Mapping[str, Any], key: str, where: str) -> int:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{where}.{key} must be a whole number of minutes from midnight.")
    return value


def _departure_first(depart: int, arrive: int, what: str) -> None:
    if depart >= arrive:
        raise InputError(
            f"{what} departs at minute {depart} but arrives at minute {arrive}; "
            "departure must come before arrival."
        )
