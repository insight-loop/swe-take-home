import numpy as np

from diagnostic_assist.catalogue.clustering import constrained_average_linkage


def matrix(rows):
    return np.array(rows, dtype=float)


# A, B close; C far from both.
ABC = matrix([[0.0, 0.2, 0.9], [0.2, 0.0, 0.9], [0.9, 0.9, 0.0]])


def same(result, a, b):
    return result.labels[a] == result.labels[b]


def test_threshold_decides_merges():
    r = constrained_average_linkage(ABC, threshold=0.3)
    assert same(r, 0, 1) and not same(r, 0, 2)
    assert r.n_clusters == 2


def test_singletons_survive_rather_than_being_noise():
    r = constrained_average_linkage(ABC, threshold=0.1)
    assert r.n_clusters == 3


def test_must_link_overrides_distance():
    r = constrained_average_linkage(ABC, threshold=0.3, must_link=[(0, 2)])
    assert same(r, 0, 2)


def test_cannot_link_overrides_distance():
    r = constrained_average_linkage(ABC, threshold=0.3, cannot_link=[(0, 1)])
    assert not same(r, 0, 1)


def test_cannot_link_propagates_through_merges():
    # A~B and B~C are close, but A and C must stay apart: C must not join {A, B}.
    d = matrix([[0.0, 0.1, 0.25], [0.1, 0.0, 0.12], [0.25, 0.12, 0.0]])
    r = constrained_average_linkage(d, threshold=0.3, cannot_link=[(0, 2)])
    assert same(r, 0, 1) and not same(r, 1, 2)


def test_average_linkage_does_not_chain():
    # A chain of near neighbours whose ends are far apart. Single linkage would merge all four.
    d = matrix(
        [
            [0.0, 0.25, 0.6, 0.9],
            [0.25, 0.0, 0.25, 0.6],
            [0.6, 0.25, 0.0, 0.25],
            [0.9, 0.6, 0.25, 0.0],
        ]
    )
    r = constrained_average_linkage(d, threshold=0.3)
    assert r.n_clusters == 2


def test_must_link_conflict_is_reported_not_hidden():
    r = constrained_average_linkage(ABC, threshold=0.3, must_link=[(0, 1), (1, 2)], cannot_link=[(0, 2)])
    assert (0, 2) in r.conflicts
    assert same(r, 0, 2)  # must-link wins; the conflict goes to review


def test_empty_input():
    assert constrained_average_linkage(np.zeros((0, 0)), threshold=0.5).n_clusters == 0
