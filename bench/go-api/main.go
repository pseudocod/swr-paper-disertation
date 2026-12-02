// Go implementation: standard library net/http + pgx connection pool.
package main

import (
	"context"
	"encoding/json"
	"log"
	"math/rand/v2"
	"net/http"
	"os"
	"strconv"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
)

const (
	seedRows    = 100000
	payloadSize = 100   // items in the /payload response (~25 KB)
	primeLimit  = 10000 // /cpu counts primes below this number
	description = "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam."
)

type Item struct {
	ID          int      `json:"id"`
	Name        string   `json:"name"`
	Description string   `json:"description"`
	Price       float64  `json:"price"`
	Tags        []string `json:"tags"`
	InStock     bool     `json:"in_stock"`
}

type Row struct {
	ID        int64     `json:"id"`
	Name      string    `json:"name"`
	Payload   string    `json:"payload"`
	CreatedAt time.Time `json:"created_at"`
}

var pool *pgxpool.Pool

func writeJSON(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(v); err != nil {
		http.Error(w, err.Error(), http.StatusInternalServerError)
	}
}

func handleJSON(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, map[string]string{"message": "hello"})
}

func handlePayload(w http.ResponseWriter, r *http.Request) {
	items := make([]Item, payloadSize)
	for i := range items {
		items[i] = Item{
			ID:          i,
			Name:        "item-" + strconv.Itoa(i),
			Description: description,
			Price:       float64(i) * 1.5,
			Tags:        []string{"alpha", "beta", "gamma"},
			InStock:     i%2 == 0,
		}
	}
	writeJSON(w, items)
}

func countPrimes(limit int) int {
	count := 0
	for n := 2; n < limit; n++ {
		prime := true
		for d := 2; d*d <= n; d++ {
			if n%d == 0 {
				prime = false
				break
			}
		}
		if prime {
			count++
		}
	}
	return count
}

func handleCPU(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, map[string]int{"primes": countPrimes(primeLimit)})
}

func handleDBRead(w http.ResponseWriter, r *http.Request) {
	id := rand.IntN(seedRows) + 1
	var row Row
	err := pool.QueryRow(r.Context(),
		"SELECT id, name, payload, created_at FROM items WHERE id = $1", id).
		Scan(&row.ID, &row.Name, &row.Payload, &row.CreatedAt)
	if err != nil {
		http.Error(w, err.Error(), http.StatusInternalServerError)
		return
	}
	writeJSON(w, row)
}

func handleDBWrite(w http.ResponseWriter, r *http.Request) {
	name := "new-" + strconv.Itoa(rand.IntN(1_000_000))
	var id int64
	err := pool.QueryRow(r.Context(),
		"INSERT INTO items (name, payload) VALUES ($1, $2) RETURNING id", name, description).
		Scan(&id)
	if err != nil {
		http.Error(w, err.Error(), http.StatusInternalServerError)
		return
	}
	writeJSON(w, map[string]int64{"id": id})
}

func main() {
	cfg, err := pgxpool.ParseConfig(os.Getenv("DATABASE_URL"))
	if err != nil {
		log.Fatal(err)
	}
	cfg.MaxConns = 20
	pool, err = pgxpool.NewWithConfig(context.Background(), cfg)
	if err != nil {
		log.Fatal(err)
	}
	defer pool.Close()

	mux := http.NewServeMux()
	mux.HandleFunc("GET /json", handleJSON)
	mux.HandleFunc("GET /payload", handlePayload)
	mux.HandleFunc("GET /cpu", handleCPU)
	mux.HandleFunc("GET /db/read", handleDBRead)
	mux.HandleFunc("POST /db/write", handleDBWrite)

	log.Println("go-api listening on :8080")
	log.Fatal(http.ListenAndServe(":8080", mux))
}
