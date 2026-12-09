// Package synonyms holds a shipped synonym set and expands query words with it.
//
// The semantics match the Python engine (src/ssp/engine.py) exactly:
//   - two_way a <=> b: either word also matches the other, as an exact match;
//   - one_way a => b: a also matches b, as an exact match; b does not match a;
//   - alt_correction a <-> b: either matches the other as a non-exact match,
//     ranked after every exact match.
package synonyms

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"sort"
	"strings"
)

// Kinds a rule can have.
const (
	TwoWay        = "two_way"
	OneWay        = "one_way"
	AltCorrection = "alt_correction"
)

// Rule is one synonym record, as the pipeline exports it.
type Rule struct {
	Kind string `json:"kind"`
	A    string `json:"a"`
	B    string `json:"b"`
}

// Match is a word a query word also matches.
type Match struct {
	Word  string `json:"word"`
	Exact bool   `json:"exact"`
}

// Set is an immutable, validated synonym set. Safe for concurrent reads.
type Set struct {
	Store  string
	Rules  []Rule
	expand map[string][]Match
}

type file struct {
	Store string `json:"store"`
	Rules []Rule `json:"rules"`
}

// Parse reads a rules file and validates every record. A set with any bad record is rejected whole,
// so a broken export can never replace a working set.
func Parse(r io.Reader) (*Set, error) {
	var f file
	dec := json.NewDecoder(r)
	dec.DisallowUnknownFields()
	if err := dec.Decode(&f); err != nil {
		return nil, fmt.Errorf("decode rules: %w", err)
	}
	return New(f.Store, f.Rules)
}

// Load reads a rules file from disk.
func Load(path string) (*Set, error) {
	fh, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer fh.Close()
	return Parse(fh)
}

// New validates rules and builds the expansion table.
func New(store string, rules []Rule) (*Set, error) {
	seen := make(map[[2]string]string, len(rules))
	clean := make([]Rule, 0, len(rules))
	for i, r := range rules {
		r.A, r.B = norm(r.A), norm(r.B)
		switch r.Kind {
		case TwoWay, OneWay, AltCorrection:
		default:
			return nil, fmt.Errorf("rule %d: unknown kind %q", i, r.Kind)
		}
		if r.A == "" || r.B == "" {
			return nil, fmt.Errorf("rule %d: empty word", i)
		}
		if strings.ContainsAny(r.A, " \t") || strings.ContainsAny(r.B, " \t") {
			return nil, fmt.Errorf("rule %d: words must be single tokens", i)
		}
		if r.A == r.B {
			return nil, fmt.Errorf("rule %d: a synonym needs two different words", i)
		}
		key := pairKey(r.A, r.B)
		if prev, ok := seen[key]; ok {
			return nil, fmt.Errorf("rule %d: %s/%s already has a %s rule", i, r.A, r.B, prev)
		}
		seen[key] = r.Kind
		clean = append(clean, r)
	}
	sort.Slice(clean, func(i, j int) bool {
		if clean[i].Kind != clean[j].Kind {
			return clean[i].Kind < clean[j].Kind
		}
		if clean[i].A != clean[j].A {
			return clean[i].A < clean[j].A
		}
		return clean[i].B < clean[j].B
	})
	exp := make(map[string][]Match)
	for _, r := range clean {
		switch r.Kind {
		case TwoWay:
			exp[r.A] = append(exp[r.A], Match{r.B, true})
			exp[r.B] = append(exp[r.B], Match{r.A, true})
		case OneWay:
			exp[r.A] = append(exp[r.A], Match{r.B, true})
		case AltCorrection:
			exp[r.A] = append(exp[r.A], Match{r.B, false})
			exp[r.B] = append(exp[r.B], Match{r.A, false})
		}
	}
	return &Set{Store: store, Rules: clean, expand: exp}, nil
}

// Expand returns the words w also matches. The slice must not be modified.
func (s *Set) Expand(w string) []Match { return s.expand[norm(w)] }

// Words splits a query the way the engine does.
func Words(query string) []string {
	return strings.Fields(strings.ToLower(query))
}

func norm(w string) string { return strings.ToLower(strings.TrimSpace(w)) }

func pairKey(a, b string) [2]string {
	if a < b {
		return [2]string{a, b}
	}
	return [2]string{b, a}
}
