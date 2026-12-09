// Command qu-server serves query expansion with the synonym set the pipeline shipped.
//
//	qu-server -rules testdata/rules.json [-catalog testdata/catalog.json] [-addr :8080]
//
// SIGHUP or POST /v1/reload re-reads the rules file; an invalid file is refused and the current set stays live.
package main

import (
	"context"
	"errors"
	"flag"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/manojrevenkar12-web/synonym-suggestion-pipeline/service/internal/httpapi"
	"github.com/manojrevenkar12-web/synonym-suggestion-pipeline/service/internal/synonyms"
)

func env(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func main() {
	addr := flag.String("addr", env("QU_ADDR", ":8080"), "listen address")
	rules := flag.String("rules", env("QU_RULES", "testdata/rules.json"), "synonym set exported by `ssp export`")
	catalogPath := flag.String("catalog", env("QU_CATALOG", ""), "optional catalog for /v1/search")
	flag.Parse()
	log := slog.New(slog.NewJSONHandler(os.Stdout, nil))

	var cat *synonyms.Catalog
	if *catalogPath != "" {
		c, err := synonyms.LoadCatalog(*catalogPath)
		if err != nil {
			log.Error("catalog", "err", err)
			os.Exit(1)
		}
		cat = c
	}
	srv, err := httpapi.New(func() (*synonyms.Set, error) { return synonyms.Load(*rules) }, cat, log)
	if err != nil {
		log.Error("startup", "err", err)
		os.Exit(1)
	}
	hs := &http.Server{Addr: *addr, Handler: srv.Handler(), ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout: 10 * time.Second, WriteTimeout: 10 * time.Second}

	hup := make(chan os.Signal, 1)
	signal.Notify(hup, syscall.SIGHUP)
	go func() {
		for range hup {
			if err := srv.Reload(); err != nil {
				log.Warn("reload refused, keeping the current set", "err", err)
			}
		}
	}()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go func() {
		log.Info("listening", "addr", *addr)
		if err := hs.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Error("serve", "err", err)
			os.Exit(1)
		}
	}()
	<-ctx.Done()
	shutdown, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	_ = hs.Shutdown(shutdown)
}
