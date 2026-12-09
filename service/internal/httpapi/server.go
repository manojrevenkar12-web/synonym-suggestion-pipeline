// Package httpapi serves query expansion and the current synonym set over HTTP.
//
// The synonym set is swapped atomically on reload: requests in flight keep the set they started with,
// and a file that fails validation never replaces the working set.
package httpapi

import (
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/manojrevenkar12-web/synonym-suggestion-pipeline/service/internal/synonyms"
)

// MaxQueryBytes bounds a request body; queries are short.
const MaxQueryBytes = 4 << 10

// Server holds the live synonym set, an optional catalog for search, and counters.
type Server struct {
	set      atomic.Pointer[synonyms.Set]
	loadedAt atomic.Int64
	catalog  *synonyms.Catalog
	load     func() (*synonyms.Set, error)
	log      *slog.Logger
	metrics  *metrics
}

// New builds a server. load reads the synonym set; it is called once now and on every reload.
// catalog may be nil, which disables /v1/search.
func New(load func() (*synonyms.Set, error), catalog *synonyms.Catalog, log *slog.Logger) (*Server, error) {
	if log == nil {
		log = slog.Default()
	}
	s := &Server{catalog: catalog, load: load, log: log, metrics: newMetrics()}
	if err := s.Reload(); err != nil {
		return nil, err
	}
	return s, nil
}

// Reload reads the set again and swaps it in only if it is valid.
func (s *Server) Reload() error {
	set, err := s.load()
	if err != nil {
		s.metrics.inc("reload_failures_total", "")
		return fmt.Errorf("reload: %w", err)
	}
	s.set.Store(set)
	s.loadedAt.Store(time.Now().Unix())
	s.metrics.inc("reloads_total", "")
	s.log.Info("synonym set loaded", "store", set.Store, "rules", len(set.Rules))
	return nil
}

// Set returns the live synonym set.
func (s *Server) Set() *synonyms.Set { return s.set.Load() }

// Handler returns the routes.
func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", s.healthz)
	mux.HandleFunc("GET /v1/synonyms", s.listSynonyms)
	mux.HandleFunc("POST /v1/expand", s.expand)
	mux.HandleFunc("POST /v1/search", s.search)
	mux.HandleFunc("POST /v1/reload", s.reload)
	mux.HandleFunc("GET /metrics", s.metrics.serve)
	return s.instrument(mux)
}

type expandRequest struct {
	Query string `json:"query"`
}

// WordExpansion is what one query word matches.
type WordExpansion struct {
	Word         string   `json:"word"`
	Exact        []string `json:"exact"`        // matched as if the shopper had typed them
	Alternatives []string `json:"alternatives"` // matched, ranked after every exact match
}

// ExpandResponse is the body of POST /v1/expand.
type ExpandResponse struct {
	Query string          `json:"query"`
	Words []WordExpansion `json:"words"`
	Store string          `json:"store"`
}

func (s *Server) decode(w http.ResponseWriter, r *http.Request) (string, bool) {
	r.Body = http.MaxBytesReader(w, r.Body, MaxQueryBytes)
	var req expandRequest
	dec := json.NewDecoder(r.Body)
	dec.DisallowUnknownFields()
	if err := dec.Decode(&req); err != nil {
		var tooBig *http.MaxBytesError
		if errors.As(err, &tooBig) {
			writeError(w, http.StatusRequestEntityTooLarge, "query body is larger than 4 KB")
			return "", false
		}
		writeError(w, http.StatusBadRequest, "body must be JSON like {\"query\": \"grey sofa\"}")
		return "", false
	}
	if strings.TrimSpace(req.Query) == "" {
		writeError(w, http.StatusBadRequest, "query is empty")
		return "", false
	}
	return req.Query, true
}

func (s *Server) expand(w http.ResponseWriter, r *http.Request) {
	q, ok := s.decode(w, r)
	if !ok {
		return
	}
	set := s.set.Load()
	out := ExpandResponse{Query: q, Store: set.Store, Words: []WordExpansion{}}
	expanded := false
	for _, word := range synonyms.Words(q) {
		we := WordExpansion{Word: word, Exact: []string{}, Alternatives: []string{}}
		for _, m := range set.Expand(word) {
			if m.Exact {
				we.Exact = append(we.Exact, m.Word)
			} else {
				we.Alternatives = append(we.Alternatives, m.Word)
			}
			expanded = true
		}
		out.Words = append(out.Words, we)
	}
	if expanded {
		s.metrics.inc("expanded_queries_total", "")
	}
	writeJSON(w, http.StatusOK, out)
}

// SearchHit is one result of POST /v1/search.
type SearchHit struct {
	ID    int    `json:"id"`
	Title string `json:"title"`
}

func (s *Server) search(w http.ResponseWriter, r *http.Request) {
	if s.catalog == nil {
		writeError(w, http.StatusNotFound, "search is off: start the server with -catalog")
		return
	}
	q, ok := s.decode(w, r)
	if !ok {
		return
	}
	ids := s.catalog.Search(s.set.Load(), q)
	hits := make([]SearchHit, 0, len(ids))
	for _, id := range ids {
		p, _ := s.catalog.Product(id)
		hits = append(hits, SearchHit{ID: id, Title: p.Title})
	}
	if len(hits) == 0 {
		s.metrics.inc("zero_result_searches_total", "")
	}
	writeJSON(w, http.StatusOK, map[string]any{"query": q, "results": hits})
}

func (s *Server) listSynonyms(w http.ResponseWriter, _ *http.Request) {
	set := s.set.Load()
	writeJSON(w, http.StatusOK, map[string]any{
		"store": set.Store, "loaded_at": time.Unix(s.loadedAt.Load(), 0).UTC().Format(time.RFC3339),
		"count": len(set.Rules), "rules": set.Rules,
	})
}

func (s *Server) reload(w http.ResponseWriter, _ *http.Request) {
	if err := s.Reload(); err != nil {
		s.log.Warn("reload refused, keeping the current set", "err", err)
		writeError(w, http.StatusUnprocessableEntity, err.Error()+"; the current set is still live")
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"count": len(s.set.Load().Rules)})
}

func (s *Server) healthz(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]any{"status": "ok", "rules": len(s.set.Load().Rules)})
}

type statusWriter struct {
	http.ResponseWriter
	code int
}

func (w *statusWriter) WriteHeader(code int) {
	w.code = code
	w.ResponseWriter.WriteHeader(code)
}

func (s *Server) instrument(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		sw := &statusWriter{ResponseWriter: w, code: http.StatusOK}
		next.ServeHTTP(sw, r)
		s.metrics.inc("http_requests_total", fmt.Sprintf(`path=%q,code="%d"`, r.URL.Path, sw.code))
		s.metrics.observe(r.URL.Path, time.Since(start).Seconds())
	})
}

func writeJSON(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, code int, msg string) {
	writeJSON(w, code, map[string]string{"error": msg})
}

// metrics is a small Prometheus text-format registry: counters and a latency histogram.
type metrics struct {
	mu       sync.Mutex
	counters map[string]float64
	buckets  []float64
	hist     map[string][]uint64
	sum      map[string]float64
	count    map[string]uint64
}

func newMetrics() *metrics {
	return &metrics{counters: map[string]float64{}, buckets: []float64{0.0005, 0.001, 0.0025, 0.005, 0.01, 0.05, 0.1},
		hist: map[string][]uint64{}, sum: map[string]float64{}, count: map[string]uint64{}}
}

func (m *metrics) inc(name, labels string) {
	key := "qu_" + name
	if labels != "" {
		key += "{" + labels + "}"
	}
	m.mu.Lock()
	m.counters[key]++
	m.mu.Unlock()
}

func (m *metrics) observe(path string, seconds float64) {
	m.mu.Lock()
	defer m.mu.Unlock()
	h := m.hist[path]
	if h == nil {
		h = make([]uint64, len(m.buckets))
		m.hist[path] = h
	}
	for i, b := range m.buckets {
		if seconds <= b {
			h[i]++
		}
	}
	m.sum[path] += seconds
	m.count[path]++
}

func (m *metrics) serve(w http.ResponseWriter, _ *http.Request) {
	m.mu.Lock()
	defer m.mu.Unlock()
	w.Header().Set("Content-Type", "text/plain; version=0.0.4")
	keys := make([]string, 0, len(m.counters))
	for k := range m.counters {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, k := range keys {
		fmt.Fprintf(w, "%s %g\n", k, m.counters[k])
	}
	paths := make([]string, 0, len(m.hist))
	for p := range m.hist {
		paths = append(paths, p)
	}
	sort.Strings(paths)
	for _, p := range paths {
		for i, b := range m.buckets {
			fmt.Fprintf(w, "qu_request_seconds_bucket{path=%q,le=\"%g\"} %d\n", p, b, m.hist[p][i])
		}
		fmt.Fprintf(w, "qu_request_seconds_bucket{path=%q,le=\"+Inf\"} %d\n", p, m.count[p])
		fmt.Fprintf(w, "qu_request_seconds_sum{path=%q} %g\n", p, m.sum[p])
		fmt.Fprintf(w, "qu_request_seconds_count{path=%q} %d\n", p, m.count[p])
	}
}
