"""Small-catalog collaborative ranking. Only observed preferences form training pairs."""

from collections import defaultdict, Counter
from math import exp, sqrt
from random import Random


def neighbors(matrix):
    # Sparse cosine similarity with shrinkage for short overlaps.
    index = defaultdict(list)
    norms = {}
    for user, items in matrix.items():
        norms[user] = sqrt(sum(x * x for x in items.values()))
        for pk, value in items.items():
            if value > 0:
                index[pk].append((user, value))
    output = {}
    for user, items in matrix.items():
        dot = Counter()
        common = Counter()
        for pk, w in items.items():
            if w <= 0:
                continue
            for other, x in index[pk]:
                if other != user:
                    dot[other] += w * x
                    common[other] += 1
        near = Counter(
            {
                other: score
                / (norms[user] * norms[other])
                * common[other]
                / (common[other] + 2)
                for other, score in dot.items()
                if common[other] >= 2
            }
        ).most_common(30)
        mass = sum(s for _, s in near)
        scores, support = Counter(), Counter()
        for other, s in near:
            for pk, value in matrix[other].items():
                if pk in items or value < 0.5:
                    continue
                scores[pk] += s * value
                support[pk] += 1
        if mass:
            output[user] = {
                pk: min(3, 3 * v / mass) for pk, v in scores.items() if support[pk] >= 3
            }
    return output


def bpr(matrix, candidates):
    """Pairwise matrix factorization, with explicit negatives or weaker observed actions."""
    rng = Random(42)

    def vector():
        return [rng.uniform(-0.1, 0.1) for _ in range(12)]

    users = {u: vector() for u in sorted(matrix)}
    items = {
        pk: vector() for pk in sorted({p for values in matrix.values() for p in values})
    }
    pairs = []
    for user in users:
        row = matrix[user]
        weak = [pk for pk, w in row.items() if w < 0.4]
        if weak:
            for pk, w in row.items():
                if w >= 0.5:
                    pairs.append((user, pk, weak))
    if not pairs:
        return {}
    for _ in range(20):
        rng.shuffle(pairs)
        for uid, pk, weak in pairs:
            u, x, y = users[uid], items[pk], items[rng.choice(weak)]
            gap = sum(a * (b - c) for a, b, c in zip(u, x, y))
            gradient = 1 / (1 + exp(min(gap, 40)))
            for n, (a, b, c) in enumerate(zip(u, x, y)):
                u[n] += 0.06 * (gradient * (b - c) - 0.02 * a)
                x[n] += 0.06 * (gradient * a - 0.02 * b)
                y[n] += 0.06 * (-gradient * a - 0.02 * c)
    # Restrict to phones independently supported by at least three neighbors.
    trained = {user for user, _, _ in pairs}
    return {
        user: {
            pk: 3
            / (1 + exp(min(40, -sum(a * b for a, b in zip(users[user], items[pk])))))
            for pk in row
        }
        for user, row in candidates.items()
        if user in trained
    }
