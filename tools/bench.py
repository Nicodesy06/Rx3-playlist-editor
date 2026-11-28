"""Host-side timing of edit + commit on large synthetic libraries.

These numbers are for a desktop CPU and a tmpfs/SSD, NOT for the RX3
(i.MX6Q @ ~1 GHz, USB 2.0 stick). They bound algorithmic cost only.
Usage: python tools/bench.py [n_tracks ...]
"""
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rx3lm.fixtures import build_library, write_stick  # noqa: E402
from rx3lm.storage import Stick  # noqa: E402


def bench(n: int) -> dict:
    playlists = {f"CRATE {i:03d}": list(range(1 + i * 50, min(n, (i + 1) * 50) + 1))
                 for i in range(max(1, n // 50))}
    playlists["INBOX"] = list(range(1, min(n, 500) + 1))
    with tempfile.TemporaryDirectory() as d:
        root = write_stick(Path(d), build_library(n, playlists))
        size = (root / "PIONEER/rekordbox/export.pdb").stat().st_size
        t_open, t_op, t_commit, pages = [], [], [], []
        for i in range(10):
            a = time.perf_counter()
            st = Stick(root)
            s = st.session()
            ids = {x.name: x.id for x in s.lib.walk()}
            b = time.perf_counter()
            s.run("move_tracks", ids["INBOX"], ids["CRATE 001"], [i + 1])
            c = time.perf_counter()
            pages.append(len(s.editor.changed_pages()))
            s.commit()
            e = time.perf_counter()
            t_open.append(b - a); t_op.append(c - b); t_commit.append(e - c)
    med = lambda xs: round(statistics.median(xs) * 1000, 1)
    return {"tracks": n, "pdb_bytes": size, "open_ms": med(t_open), "op_ms": med(t_op),
            "commit_ms": med(t_commit), "pages_written": statistics.median(pages)}


if __name__ == "__main__":
    for n in [int(x) for x in sys.argv[1:]] or [500, 2000, 5000]:
        print(bench(n))
