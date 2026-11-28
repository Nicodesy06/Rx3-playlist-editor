"""Three-way merge of playlist membership and order.

    base   = playlist content at export time (USB baseline)
    ours   = playlist content on the stick now (console edits)
    theirs = playlist content in the desktop Collection now

Membership is merged as sets of changes (adds/removes from each side), so
compatible edits on both sides are all preserved. Order: if only one side
reordered the common tracks, its order wins; if both did, that is a real
conflict and the caller must choose.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MergeResult:
    tracks: list[str]
    conflicts: list[str] = field(default_factory=list)
    added_ours: list[str] = field(default_factory=list)
    removed_ours: list[str] = field(default_factory=list)
    added_theirs: list[str] = field(default_factory=list)
    removed_theirs: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.conflicts


def _dedupe(seq: list[str]) -> list[str]:
    seen, out = set(), []
    for s in seq:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _relative(order: list[str], keep: set[str]) -> list[str]:
    return [t for t in order if t in keep]


def merge_tracks(base: list[str], ours: list[str], theirs: list[str],
                 order_preference: str | None = None) -> MergeResult:
    """Merge three ordered track lists (duplicates within a list are collapsed)."""
    base, ours, theirs = _dedupe(base), _dedupe(ours), _dedupe(theirs)
    sb, so, st = set(base), set(ours), set(theirs)
    added_o = [t for t in ours if t not in sb]
    removed_o = [t for t in base if t not in so]
    added_t = [t for t in theirs if t not in sb]
    removed_t = [t for t in base if t not in st]
    final = (sb | set(added_o) | set(added_t)) - set(removed_o) - set(removed_t)

    common = sb & so & st
    ours_reordered = _relative(ours, common) != _relative(base, common)
    theirs_reordered = _relative(theirs, common) != _relative(base, common)
    conflicts = []
    if ours_reordered and theirs_reordered and _relative(ours, common) != _relative(theirs, common):
        if order_preference is None:
            conflicts.append("order changed on both the console and the desktop")
        primary = ours if order_preference == "ours" else theirs
    elif ours_reordered:
        primary = ours
    else:
        primary = theirs
    secondary = theirs if primary is ours else ours
    result = [t for t in primary if t in final]
    result += [t for t in secondary if t in final and t not in result]
    result += [t for t in base if t in final and t not in result]
    return MergeResult(result, conflicts, added_o, removed_o, added_t, removed_t)
