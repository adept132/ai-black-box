"""Offline positive and negative controls for review_pairs."""

import hashlib
import json

from review_pairs import checkpoint, score, windows


def calibrate():
    pairs = []
    for i, (old, new) in enumerate(
        [(False, False), (True, True), (True, False), (False, True)]
    ):

        def text(bug):
            op = "<=" if bug else "<"
            return (
                f"def accepts(index, size):\n    return 0 <= index {op} size\n".encode()
            )

        def versions(b):
            return {"bounds.py": hashlib.sha256(b).hexdigest()}

        initial = text(old)
        current = text(new)
        query = windows({"bounds.py": initial.decode().splitlines()}, ["index", "size"])
        cached, _ = checkpoint(query, versions(initial), lambda _, data=initial: data)
        case = dict(id=str(i), truth=["upper-bound"] if new else [])
        for arm, state in [("search", None), ("reuse", cached)]:
            snapshot, counts = checkpoint(
                query, versions(current), lambda _, data=current: data, state
            )
            fragment = snapshot[query[0]][1]
            case[arm] = dict(
                findings=["upper-bound"] if "index <= size" in fragment else [],
                complete=True,
                rereads=counts["reads"],
                stale=int(fragment != current.decode()),
            )
        pairs.append(case)
    return score(dict(version=1, pairs=pairs))


if __name__ == "__main__":
    print(json.dumps(calibrate()))
