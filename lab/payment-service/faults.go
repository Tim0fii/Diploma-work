package main

// In-service fault flags (ADR-0003). Same HTTP contract as the Python and Node services:
//
//	GET    /__fault           current state
//	PUT    /__fault/errors    {"rate": 0.4}
//	PUT    /__fault/cpu       {"workers": 1}
//	PUT    /__fault/memory    {"mb_per_sec": 5, "max_mb": 256}
//	DELETE /__fault           clear every fault
//
// Ground truth (fault_injections) is recorded by the platform's lab-control API (Phase 3).

import (
	"encoding/json"
	"log/slog"
	"math/rand/v2"
	"net/http"
	"strings"
	"sync"
	"time"
)

type faultState struct {
	ctl        sync.Mutex // serialises control (PUT/DELETE) operations
	mu         sync.Mutex // guards the fields below
	rng        *rand.Rand
	errorRate  float64
	cpuWorkers int
	cpuStop    chan struct{}
	memMBps    int
	memMaxMB   int
	memStop    chan struct{}
	memory     [][]byte
	updatedAt  time.Time
	log        *slog.Logger
}

func newFaultState(seed uint64, log *slog.Logger) *faultState {
	return &faultState{rng: rand.New(rand.NewPCG(seed, seed)), updatedAt: time.Now().UTC(), log: log}
}

func (f *faultState) shouldFail() bool {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.errorRate > 0 && f.rng.Float64() < f.errorRate
}

// setCPU and setMemory must be called with f.ctl held.
func (f *faultState) setCPU(workers int) {
	if f.cpuStop != nil {
		close(f.cpuStop)
		f.cpuStop = nil
	}
	f.mu.Lock()
	f.cpuWorkers = workers
	f.mu.Unlock()
	if workers == 0 {
		return
	}
	stop := make(chan struct{})
	f.cpuStop = stop
	for range workers {
		go func() {
			x := 0
			for {
				select {
				case <-stop:
					return
				default:
					for i := range 100_000 {
						x += i * i
					}
				}
			}
		}()
	}
}

func (f *faultState) setMemory(mbPerSec, maxMB int) {
	if f.memStop != nil {
		close(f.memStop)
		f.memStop = nil
	}
	f.mu.Lock()
	f.memory = nil // drop references; the GC frees the memory
	f.memMBps, f.memMaxMB = mbPerSec, 0
	if mbPerSec > 0 {
		f.memMaxMB = maxMB
	}
	f.mu.Unlock()
	if mbPerSec == 0 {
		return
	}
	stop := make(chan struct{})
	f.memStop = stop
	go func() {
		ticker := time.NewTicker(time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-stop:
				return
			case <-ticker.C:
				f.mu.Lock()
				for i := 0; i < mbPerSec && len(f.memory) < maxMB; i++ {
					chunk := make([]byte, 1<<20)
					for j := range chunk {
						chunk[j] = 1 // touch every page so it is resident
					}
					f.memory = append(f.memory, chunk)
				}
				f.mu.Unlock()
			}
		}
	}()
}

func (f *faultState) snapshot() map[string]any {
	f.mu.Lock()
	defer f.mu.Unlock()
	return map[string]any{
		"errors":     map[string]any{"rate": f.errorRate},
		"cpu":        map[string]any{"workers": f.cpuWorkers},
		"memory":     map[string]any{"mb_per_sec": f.memMBps, "max_mb": f.memMaxMB, "allocated_mb": len(f.memory)},
		"updated_at": f.updatedAt.Format(time.RFC3339Nano),
	}
}

func (f *faultState) register(mux *http.ServeMux) {
	mux.HandleFunc("GET /__fault", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, f.snapshot())
	})
	mux.HandleFunc("PUT /__fault/errors", func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Rate float64 `json:"rate"`
		}
		if json.NewDecoder(r.Body).Decode(&body) != nil || body.Rate < 0 || body.Rate > 1 {
			writeJSON(w, http.StatusUnprocessableEntity, map[string]string{"error": "rate must be in [0, 1]"})
			return
		}
		f.ctl.Lock()
		defer f.ctl.Unlock()
		f.mu.Lock()
		f.errorRate = body.Rate
		f.mu.Unlock()
		f.changed(w, r, "errors", body)
	})
	mux.HandleFunc("PUT /__fault/cpu", func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Workers int `json:"workers"`
		}
		if json.NewDecoder(r.Body).Decode(&body) != nil || body.Workers < 0 || body.Workers > 8 {
			writeJSON(w, http.StatusUnprocessableEntity, map[string]string{"error": "workers must be in [0, 8]"})
			return
		}
		f.ctl.Lock()
		defer f.ctl.Unlock()
		f.setCPU(body.Workers)
		f.changed(w, r, "cpu", body)
	})
	mux.HandleFunc("PUT /__fault/memory", func(w http.ResponseWriter, r *http.Request) {
		body := struct {
			MBPerSec int `json:"mb_per_sec"`
			MaxMB    int `json:"max_mb"`
		}{MaxMB: 256}
		if json.NewDecoder(r.Body).Decode(&body) != nil || body.MBPerSec < 0 || body.MBPerSec > 100 || body.MaxMB < 1 || body.MaxMB > 2048 {
			writeJSON(w, http.StatusUnprocessableEntity, map[string]string{"error": "mb_per_sec in [0, 100], max_mb in [1, 2048]"})
			return
		}
		f.ctl.Lock()
		defer f.ctl.Unlock()
		f.setMemory(body.MBPerSec, body.MaxMB)
		f.changed(w, r, "memory", body)
	})
	mux.HandleFunc("DELETE /__fault", func(w http.ResponseWriter, r *http.Request) {
		f.ctl.Lock()
		defer f.ctl.Unlock()
		f.mu.Lock()
		f.errorRate = 0
		f.mu.Unlock()
		f.setCPU(0)
		f.setMemory(0, 0)
		f.changed(w, r, "clear", struct{}{})
	})
}

func (f *faultState) changed(w http.ResponseWriter, r *http.Request, kind string, params any) {
	f.mu.Lock()
	f.updatedAt = time.Now().UTC()
	applied := f.updatedAt.Format(time.RFC3339Nano)
	f.mu.Unlock()
	f.log.WarnContext(r.Context(), "fault flag changed", "kind", kind, "params", params, "applied_at", applied)
	writeJSON(w, http.StatusOK, map[string]any{"applied_at": applied, "state": f.snapshot()})
}

// middleware answers a share of requests with HTTP 500 while the errors fault is active.
func (f *faultState) middleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !unfaulted(r.URL.Path) && f.shouldFail() {
			f.log.ErrorContext(r.Context(), "injected fault: returning HTTP 500", "path", r.URL.Path)
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": "injected fault"})
			return
		}
		next.ServeHTTP(w, r)
	})
}

func unfaulted(path string) bool {
	return path == "/healthz" || strings.HasPrefix(path, "/__fault")
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
