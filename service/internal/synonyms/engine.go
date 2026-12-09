package synonyms

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"sort"
)

// Product is one catalog record.
type Product struct {
	ID         int      `json:"id"`
	Title      string   `json:"title"`
	Tokens     []string `json:"tokens"`
	Popularity float64  `json:"popularity"`
}

// Catalog is an inverted index over products.
type Catalog struct {
	PageSize int
	products map[int]Product
	postings map[string]map[int]struct{}
}

// LoadCatalog reads a catalog exported by `ssp export`.
func LoadCatalog(path string) (*Catalog, error) {
	fh, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer fh.Close()
	return ParseCatalog(fh)
}

// ParseCatalog reads a catalog from JSON.
func ParseCatalog(r io.Reader) (*Catalog, error) {
	var f struct {
		PageSize int       `json:"page_size"`
		Products []Product `json:"products"`
	}
	if err := json.NewDecoder(r).Decode(&f); err != nil {
		return nil, fmt.Errorf("decode catalog: %w", err)
	}
	if f.PageSize <= 0 {
		f.PageSize = 10
	}
	c := &Catalog{PageSize: f.PageSize, products: make(map[int]Product, len(f.Products)),
		postings: make(map[string]map[int]struct{})}
	for _, p := range f.Products {
		if _, dup := c.products[p.ID]; dup {
			return nil, fmt.Errorf("duplicate product id %d", p.ID)
		}
		c.products[p.ID] = p
		for _, t := range p.Tokens {
			t = norm(t)
			if c.postings[t] == nil {
				c.postings[t] = make(map[int]struct{})
			}
			c.postings[t][p.ID] = struct{}{}
		}
	}
	return c, nil
}

// Product returns a product by id.
func (c *Catalog) Product(id int) (Product, bool) {
	p, ok := c.products[id]
	return p, ok
}

// Search runs an AND query with the synonym set and returns the first page of product ids,
// ranked by exactly matched words, then popularity, then id.
func (c *Catalog) Search(set *Set, query string) []int {
	words := Words(query)
	if len(words) == 0 {
		return []int{}
	}
	exactCount := make(map[int]int)
	var matched map[int]struct{}
	for i, w := range words {
		exact := make(map[int]struct{})
		for d := range c.postings[w] {
			exact[d] = struct{}{}
		}
		alt := make(map[int]struct{})
		if set != nil {
			for _, m := range set.Expand(w) {
				for d := range c.postings[m.Word] {
					if m.Exact {
						exact[d] = struct{}{}
					} else {
						alt[d] = struct{}{}
					}
				}
			}
		}
		here := make(map[int]struct{}, len(exact)+len(alt))
		for d := range exact {
			here[d] = struct{}{}
		}
		for d := range alt {
			here[d] = struct{}{}
		}
		if i == 0 {
			matched = here
		} else {
			for d := range matched {
				if _, ok := here[d]; !ok {
					delete(matched, d)
				}
			}
		}
		for d := range exact {
			exactCount[d]++
		}
		if len(matched) == 0 {
			return []int{}
		}
	}
	ids := make([]int, 0, len(matched))
	for d := range matched {
		ids = append(ids, d)
	}
	sort.Slice(ids, func(i, j int) bool {
		a, b := ids[i], ids[j]
		if exactCount[a] != exactCount[b] {
			return exactCount[a] > exactCount[b]
		}
		pa, pb := c.products[a].Popularity, c.products[b].Popularity
		if pa != pb {
			return pa > pb
		}
		return a < b
	})
	if len(ids) > c.PageSize {
		ids = ids[:c.PageSize]
	}
	return ids
}
