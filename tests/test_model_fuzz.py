"""Randomised model-based testing: hundreds of random operations are applied
both to the real database and to a trivial in-memory model; after every
operation the two must agree and the image must validate. Every few steps a
power loss is injected at a random point of the commit protocol."""

import random

import pytest

from rx3lm.library import LibraryError
from rx3lm.pdb import validate
from rx3lm.storage import Stick


class PowerLoss(BaseException):
    pass


def model_of(lib):
    return {n.id: (n.name, n.parent_id, n.is_folder, lib.playlist_track_ids(n.id))
            for n in lib.walk()}


@pytest.mark.parametrize("seed", range(6))
def test_random_operations_match_model(stick, seed, monkeypatch):
    rnd = random.Random(seed)
    model = model_of(Stick(stick).session().lib)
    real_apply = Stick._apply_pages
    for step in range(60):
        st = Stick(stick)
        assert validate(st.read()).ok
        s = st.session()
        L = s.lib
        assert model_of(L) == model, f"diverged at step {step}"
        pls = [i for i, v in model.items() if not v[2]]
        folders = [0] + [i for i, v in model.items() if v[2]]
        kind = rnd.choice(["add", "remove", "move", "create", "rename", "delete", "reorder"])
        if len(pls) < 2 and kind != "create":
            kind = "create"
            folders = [0]
        expected = {k: (v[0], v[1], v[2], list(v[3])) for k, v in model.items()}
        try:
            if kind == "add":
                p = rnd.choice(pls)
                ts = rnd.sample(range(1, 201), 3)
                s.run("add_tracks", p, ts)
                for t in ts:
                    if t not in expected[p][3]:
                        expected[p][3].append(t)
            elif kind == "remove":
                p = rnd.choice(pls)
                if not model[p][3]:
                    continue
                t = rnd.choice(model[p][3])
                s.run("remove_tracks", p, [t])
                expected[p] = (*expected[p][:3], [x for x in expected[p][3] if x != t])
            elif kind == "move":
                a, b = rnd.sample(pls, 2)
                if not model[a][3]:
                    continue
                t = rnd.choice(model[a][3])
                s.run("move_tracks", a, b, [t])
                if t not in expected[b][3]:
                    expected[b][3].append(t)
                expected[a] = (*expected[a][:3], [x for x in expected[a][3] if x != t])
            elif kind == "create":
                parent = rnd.choice(folders)
                folder = rnd.random() < 0.3 and len(pls) >= 2
                op = s.run("create", f"N{step}-{seed} ✓", parent, folder=folder)
                expected[op.params["id"]] = (f"N{step}-{seed} ✓", parent, folder, [])
            elif kind == "rename":
                p = rnd.choice(list(model))
                s.run("rename", p, f"R{step}")
                expected[p] = (f"R{step}", *expected[p][1:])
            elif kind == "delete":
                p = rnd.choice(pls)
                s.run("delete", p)
                del expected[p]
            elif kind == "reorder":
                p = rnd.choice(pls)
                n = len(model[p][3])
                if n < 2:
                    continue
                a, b = rnd.randint(1, n), rnd.randint(1, n)
                s.run("move_track_position", p, a, b)
                lst = list(expected[p][3])
                lst.insert(b - 1, lst.pop(a - 1))
                expected[p] = (*expected[p][:3], lst)
        except LibraryError:
            continue
        crash = rnd.random() < 0.25
        if crash:
            cut = rnd.randint(0, 2)

            def partial(self, pages, final_len, *, use_post, _cut=cut):
                if use_post:
                    real_apply(self, pages[:_cut], final_len, use_post=True)
                    raise PowerLoss()
                return real_apply(self, pages, final_len, use_post=use_post)

            monkeypatch.setattr(Stick, "_apply_pages", partial)
            try:
                s.commit()
            except PowerLoss:
                pass
            monkeypatch.setattr(Stick, "_apply_pages", real_apply)
            st2 = Stick(stick)  # recovery
            got = model_of(st2.session().lib)
            assert got in (model, expected), "recovery produced a third state"
            model = got
        else:
            s.commit()
            model = expected
