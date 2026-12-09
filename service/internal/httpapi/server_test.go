package httpapi

import (
	"encoding/json"
	"errors"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"

	"github.com/manojrevenkar12-web/synonym-suggestion-pipeline/service/internal/synonyms"
)

func quiet() *slog.Logger { return slog.New(slog.NewTextHandler(io.Discard, nil)) }

type source struct {
	mu   sync.Mutex
	body string
}

func (s *source) load() (*synonyms.Set, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return synonyms.Parse(strings.NewReader(s.body))
}

func (s *source) set(b string) { s.mu.Lock(); s.body = b; s.mu.Unlock() }

const good = `{"store":"demo","rules":[
 {"kind":"two_way","a":"sofa","b":"couch"},
 {"kind":"one_way","a":"jacket","b":"parka"},
 {"kind":"alt_correction","a":"nike","b":"adidas"}]}`

func newServer(t *testing.T, cat *synonyms.Catalog) (*Server, *source, *httptest.Server) {
	t.Helper()
	src := &source{body: good}
	s, err := New(src.load, cat, quiet())
	if err != nil {
		t.Fatal(err)
	}
	ts := httptest.NewServer(s.Handler())
	t.Cleanup(ts.Close)
	return s, src, ts
}

func post(t *testing.T, url, body string) (int, map[string]any) {
	t.Helper()
	resp, err := http.Post(url, "application/json", strings.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	var out map[string]any
	_ = json.NewDecoder(resp.Body).Decode(&out)
	return resp.StatusCode, out
}

func TestExpand(t *testing.T) {
	_, _, ts := newServer(t, nil)
	code, out := post(t, ts.URL+"/v1/expand", `{"query":"Grey Sofa nike parka"}`)
	if code != 200 {
		t.Fatalf("status %d %v", code, out)
	}
	words := out["words"].([]any)
	if len(words) != 4 {
		t.Fatalf("words %v", words)
	}
	sofa := words[1].(map[string]any)
	if sofa["exact"].([]any)[0] != "couch" {
		t.Errorf("sofa %v", sofa)
	}
	nike := words[2].(map[string]any)
	if nike["alternatives"].([]any)[0] != "adidas" || len(nike["exact"].([]any)) != 0 {
		t.Errorf("nike %v", nike)
	}
	if parka := words[3].(map[string]any); len(parka["exact"].([]any)) != 0 {
		t.Errorf("one-way rule widened the specific word: %v", parka)
	}
}

func TestBadRequests(t *testing.T) {
	_, _, ts := newServer(t, nil)
	for body, want := range map[string]int{
		`not json`:                400,
		`{"query":""}`:            400,
		`{"query":"x","other":1}`: 400,
		`{"query":"` + strings.Repeat("a", 5000) + `"}`: 413,
	} {
		if code, _ := post(t, ts.URL+"/v1/expand", body); code != want {
			t.Errorf("body %.20q: status %d, want %d", body, code, want)
		}
	}
	resp, err := http.Get(ts.URL + "/v1/expand")
	if err != nil {
		t.Fatal(err)
	}
	resp.Body.Close()
	if resp.StatusCode != http.StatusMethodNotAllowed {
		t.Errorf("GET /v1/expand: %d", resp.StatusCode)
	}
	if code, _ := post(t, ts.URL+"/v1/search", `{"query":"sofa"}`); code != 404 {
		t.Errorf("search without catalog: %d", code)
	}
}

func TestReloadKeepsWorkingSetOnBadFile(t *testing.T) {
	s, src, ts := newServer(t, nil)
	src.set(`{"store":"demo","rules":[{"kind":"two_way","a":"sofa","b":"sofa"}]}`)
	if code, _ := post(t, ts.URL+"/v1/reload", `{}`); code != http.StatusUnprocessableEntity {
		t.Fatalf("bad reload status %d", code)
	}
	if n := len(s.Set().Rules); n != 3 {
		t.Fatalf("bad file replaced the set: %d rules", n)
	}
	src.set(`{"store":"demo-2","rules":[{"kind":"two_way","a":"sofa","b":"settee"}]}`)
	if code, _ := post(t, ts.URL+"/v1/reload", `{}`); code != 200 {
		t.Fatalf("good reload status %d", code)
	}
	_, out := post(t, ts.URL+"/v1/expand", `{"query":"sofa"}`)
	if out["store"] != "demo-2" {
		t.Fatalf("not swapped: %v", out)
	}
}

func TestConcurrentReloadAndExpand(t *testing.T) {
	s, src, ts := newServer(t, nil)
	var wg sync.WaitGroup
	for i := 0; i < 8; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 50; j++ {
				if code, _ := post(t, ts.URL+"/v1/expand", `{"query":"sofa"}`); code != 200 {
					t.Errorf("status %d", code)
					return
				}
			}
		}()
	}
	for j := 0; j < 50; j++ {
		if j%2 == 0 {
			src.set(good)
		} else {
			src.set(`{"store":"other","rules":[{"kind":"two_way","a":"sofa","b":"settee"}]}`)
		}
		_ = s.Reload()
	}
	wg.Wait()
}

func TestSearchAndMetrics(t *testing.T) {
	cat, err := synonyms.ParseCatalog(strings.NewReader(`{"page_size":10,"products":[
	 {"id":1,"title":"grey couch","tokens":["grey","couch"],"popularity":0.5}]}`))
	if err != nil {
		t.Fatal(err)
	}
	_, _, ts := newServer(t, cat)
	code, out := post(t, ts.URL+"/v1/search", `{"query":"grey sofa"}`)
	if code != 200 || len(out["results"].([]any)) != 1 {
		t.Fatalf("search %d %v", code, out)
	}
	post(t, ts.URL+"/v1/search", `{"query":"blue sofa"}`)
	resp, err := http.Get(ts.URL + "/metrics")
	if err != nil {
		t.Fatal(err)
	}
	body, _ := io.ReadAll(resp.Body)
	resp.Body.Close()
	for _, want := range []string{"qu_zero_result_searches_total 1", `qu_http_requests_total{path="/v1/search",code="200"} 2`,
		"qu_request_seconds_count", "qu_reloads_total 1"} {
		if !strings.Contains(string(body), want) {
			t.Errorf("metrics missing %q:\n%s", want, body)
		}
	}
}

func TestStartupFailsOnBadSet(t *testing.T) {
	_, err := New(func() (*synonyms.Set, error) { return nil, errors.New("no file") }, nil, quiet())
	if err == nil {
		t.Fatal("server started without a synonym set")
	}
}
