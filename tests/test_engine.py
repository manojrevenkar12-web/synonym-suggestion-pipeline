import pytest

from ssp.engine import Engine, Index, Product, Rule, expansions


def index():
    return Index(
        [
            Product(1, frozenset({"grey", "sofa"}), "grey sofa", 0.2, 300),
            Product(2, frozenset({"grey", "couch"}), "grey couch", 0.9, 250),
            Product(3, frozenset({"red", "parka"}), "red parka", 0.5, 120),
            Product(4, frozenset({"red", "jacket"}), "red jacket", 0.1, 90),
            Product(5, frozenset({"adidas", "shoe"}), "adidas shoe", 0.99, 80),
            Product(6, frozenset({"nike", "shoe"}), "nike shoe", 0.3, 85),
        ]
    )


RULES = frozenset(
    {Rule("two_way", "sofa", "couch"), Rule("one_way", "jacket", "parka"), Rule("alt_correction", "nike", "adidas")}
)


def test_rule_validation():
    with pytest.raises(ValueError):
        Rule("three_way", "a", "b")
    with pytest.raises(ValueError):
        Rule("two_way", "a", "a")


def test_expansions():
    e = expansions(RULES)
    assert e["sofa"] == [("couch", True)] and e["couch"] == [("sofa", True)]
    assert e["jacket"] == [("parka", True)] and "parka" not in e
    assert e["nike"] == [("adidas", False)] and e["adidas"] == [("nike", False)]


@pytest.mark.parametrize(
    "query,want",
    [
        ("sofa", (2, 1)),  # both exact: popularity decides
        ("jacket", (3, 4)),  # the broad word finds the specific product as an exact match
        ("parka", (3,)),  # never the other way
        ("nike shoe", (6, 5)),  # an alternative ranks after every exact match, despite popularity
        ("blue sofa", ()),  # every word must match
    ],
)
def test_search_semantics(query, want):
    assert Engine(index(), RULES).search(query) == want


def test_no_rules_and_page_size():
    assert Engine(index()).search("sofa") == (1,)
    assert len(Engine(index(), RULES, page_size=1).search("sofa")) == 1
