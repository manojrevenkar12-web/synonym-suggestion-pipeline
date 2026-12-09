package synonyms

import (
	"encoding/json"
	"os"
	"reflect"
	"strings"
	"testing"
)

func mustSet(t *testing.T, rules ...Rule) *Set {
	t.Helper()
	s, err := New("test", rules)
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func TestExpansionSemantics(t *testing.T) {
	s := mustSet(t,
		Rule{TwoWay, "sofa", "couch"},
		Rule{OneWay, "jacket", "parka"},
		Rule{AltCorrection, "nike", "adidas"},
	)
	cases := map[string][]Match{
		"sofa":   {{"couch", true}},
		"couch":  {{"sofa", true}},
		"jacket": {{"parka", true}},
		"parka":  nil, // one way: the specific word does not widen to the broad one
		"nike":   {{"adidas", false}},
		"adidas": {{"nike", false}},
		"SOFA":   {{"couch", true}},
	}
	for w, want := range cases {
		if got := s.Expand(w); !reflect.DeepEqual(got, want) {
			t.Errorf("Expand(%q) = %v, want %v", w, got, want)
		}
	}
}

func TestRejectsBadSets(t *testing.T) {
	bad := [][]Rule{
		{{"three_way", "a", "b"}},
		{{TwoWay, "a", "a"}},
		{{TwoWay, "", "b"}},
		{{TwoWay, "two words", "b"}},
		{{TwoWay, "a", "b"}, {OneWay, "b", "a"}},
	}
	for _, rules := range bad {
		if _, err := New("x", rules); err == nil {
			t.Errorf("New(%v) accepted a bad set", rules)
		}
	}
	if _, err := Parse(strings.NewReader(`{"rules":[], "extra": 1}`)); err == nil {
		t.Error("Parse accepted an unknown field")
	}
}

func catalog(t *testing.T) *Catalog {
	t.Helper()
	c, err := ParseCatalog(strings.NewReader(`{"page_size": 10, "products": [
	 {"id": 1, "title": "grey sofa", "tokens": ["grey","sofa"], "popularity": 0.2},
	 {"id": 2, "title": "grey couch", "tokens": ["grey","couch"], "popularity": 0.9},
	 {"id": 3, "title": "red parka", "tokens": ["red","parka"], "popularity": 0.5},
	 {"id": 4, "title": "red jacket", "tokens": ["red","jacket"], "popularity": 0.1},
	 {"id": 5, "title": "adidas shoe", "tokens": ["adidas","shoe"], "popularity": 0.99},
	 {"id": 6, "title": "nike shoe", "tokens": ["nike","shoe"], "popularity": 0.3}]}`))
	if err != nil {
		t.Fatal(err)
	}
	return c
}

func TestSearchRanking(t *testing.T) {
	c := catalog(t)
	s := mustSet(t, Rule{TwoWay, "sofa", "couch"}, Rule{OneWay, "jacket", "parka"}, Rule{AltCorrection, "nike", "adidas"})
	cases := map[string][]int{
		"sofa":      {2, 1}, // both exact: popularity decides
		"jacket":    {3, 4}, // the specific product is an exact match for the broad word
		"parka":     {3},    // never the other way
		"nike shoe": {6, 5}, // the alternative ranks after the exact match despite its popularity
		"grey sofa": {2, 1},
		"blue sofa": {}, // AND: every word must match
		"":          {},
	}
	for q, want := range cases {
		if got := c.Search(s, q); !reflect.DeepEqual(got, want) {
			t.Errorf("Search(%q) = %v, want %v", q, got, want)
		}
	}
	if got := c.Search(nil, "sofa"); !reflect.DeepEqual(got, []int{1}) {
		t.Errorf("no synonyms: %v", got)
	}
}

// The Go engine must return what the Python engine returned for every exported query.
func TestParityWithPython(t *testing.T) {
	c, err := LoadCatalog("../../testdata/catalog.json")
	if err != nil {
		t.Skipf("no exported catalog (run `ssp export`): %v", err)
	}
	raw, err := os.ReadFile("../../testdata/parity.json")
	if err != nil {
		t.Fatal(err)
	}
	var p struct {
		Rules   []Rule `json:"rules"`
		Vectors []struct {
			Query   string `json:"query"`
			Results []int  `json:"results"`
		} `json:"vectors"`
	}
	if err := json.Unmarshal(raw, &p); err != nil {
		t.Fatal(err)
	}
	s := mustSet(t, p.Rules...)
	if len(p.Vectors) < 50 {
		t.Fatalf("only %d parity vectors", len(p.Vectors))
	}
	for _, v := range p.Vectors {
		got := c.Search(s, v.Query)
		if !reflect.DeepEqual(got, v.Results) {
			t.Errorf("query %q: go %v, python %v", v.Query, got, v.Results)
		}
	}
}

func TestShippedSetLoads(t *testing.T) {
	s, err := Load("../../testdata/rules.json")
	if err != nil {
		t.Skipf("no exported rules: %v", err)
	}
	if len(s.Rules) == 0 {
		t.Fatal("shipped set is empty")
	}
}

func BenchmarkSearch(b *testing.B) {
	c, err := LoadCatalog("../../testdata/catalog.json")
	if err != nil {
		b.Skip(err)
	}
	s, err := Load("../../testdata/rules.json")
	if err != nil {
		b.Skip(err)
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		c.Search(s, "grey sofa")
	}
}
