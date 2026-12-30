def rrf(*rankings: list[int], k: int = 60) -> dict[int, float]:
    """Reciprocal Rank Fusion: merges ranked lists using positions only.

    Vector distance and keyword rank are on different scales, so adding them makes no sense.
    Each list instead gives 1 / (k + position); an item found by both lists rises.
    """
    scores: dict[int, float] = {}
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (k + position)
    return dict(sorted(scores.items(), key=lambda pair: pair[1], reverse=True))