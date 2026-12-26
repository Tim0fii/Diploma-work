// payment-service: demo payment authorisation (Go, net/http + otelhttp).
// Called by api-gateway after an order is created; has no database.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"math/rand/v2"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"sync"
	"syscall"
	"time"

	"go.opentelemetry.io/contrib/instrumentation/net/http/otelhttp"
)

const (
	serviceName = "payment-service"
	listenAddr  = ":8080"
)

func main() {
	if len(os.Args) > 1 && os.Args[1] == "-healthcheck" {
		os.Exit(healthcheck())
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	shutdownTelemetry, err := setupTelemetry(ctx)
	if err != nil {
		slog.Error("telemetry setup failed", "error", err)
		os.Exit(1)
	}
	log := newLogger(serviceName)
	slog.SetDefault(log)

	seed := envUint("FAULT_SEED", 42)
	faults := newFaultState(seed, log)
	payments := &paymentHandler{rng: rand.New(rand.NewPCG(seed, seed+1)), log: log}

	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	mux.Handle("POST /payments", payments)
	faults.register(mux)

	// Fault middleware sits inside otelhttp, so injected 500s appear in spans and metrics.
	handler := otelhttp.NewHandler(faults.middleware(mux), serviceName,
		otelhttp.WithSpanNameFormatter(func(_ string, r *http.Request) string { return r.Method + " " + r.URL.Path }),
		otelhttp.WithFilter(func(r *http.Request) bool { return !unfaulted(r.URL.Path) }),
	)

	server := &http.Server{Addr: listenAddr, Handler: handler, ReadHeaderTimeout: 5 * time.Second}
	go func() {
		log.Info("payment-service listening", "addr", listenAddr)
		if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Error("server failed", "error", err)
			stop()
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	_ = server.Shutdown(shutdownCtx)
	_ = shutdownTelemetry(shutdownCtx)
}

type paymentHandler struct {
	mu  sync.Mutex
	rng *rand.Rand
	seq int64
	log *slog.Logger
}

func (h *paymentHandler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	var req struct {
		OrderID     int64 `json:"order_id"`
		AmountCents int   `json:"amount_cents"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.OrderID <= 0 || req.AmountCents <= 0 {
		writeJSON(w, http.StatusUnprocessableEntity, map[string]string{"error": "order_id and amount_cents must be positive"})
		return
	}

	h.mu.Lock()
	delay := time.Duration(20+h.rng.IntN(41)) * time.Millisecond // simulated processor: 20–60 ms
	h.seq++
	paymentID := fmt.Sprintf("pay-%d-%d", req.OrderID, h.seq)
	h.mu.Unlock()

	select {
	case <-time.After(delay):
	case <-r.Context().Done():
		h.log.WarnContext(r.Context(), "payment cancelled by client", "order_id", req.OrderID)
		return
	}

	h.log.InfoContext(r.Context(), "payment approved", "order_id", req.OrderID, "amount_cents", req.AmountCents, "payment_id", paymentID)
	writeJSON(w, http.StatusCreated, map[string]any{"payment_id": paymentID, "status": "approved"})
}

func healthcheck() int {
	client := http.Client{Timeout: 2 * time.Second}
	resp, err := client.Get("http://127.0.0.1" + listenAddr + "/healthz")
	if err != nil {
		return 1
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return 1
	}
	return 0
}

func envUint(key string, fallback uint64) uint64 {
	if v, err := strconv.ParseUint(os.Getenv(key), 10, 64); err == nil {
		return v
	}
	return fallback
}
