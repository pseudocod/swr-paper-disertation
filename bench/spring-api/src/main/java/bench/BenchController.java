package bench;

import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ThreadLocalRandom;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

/** Spring Boot implementation: Spring MVC on Tomcat with virtual threads, JdbcTemplate + HikariCP. */
@RestController
public class BenchController {

    static final int SEED_ROWS = 100_000;
    static final int PAYLOAD_SIZE = 100;   // items in the /payload response (~25 KB)
    static final int PRIME_LIMIT = 10_000; // /cpu counts primes below this number
    static final String DESCRIPTION =
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod "
        + "tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam.";
    static final List<String> TAGS = List.of("alpha", "beta", "gamma");

    record Item(int id, String name, String description, double price, List<String> tags, boolean in_stock) {}
    record Row(long id, String name, String payload, OffsetDateTime created_at) {}

    private final JdbcTemplate jdbc;

    public BenchController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @GetMapping("/json")
    public Map<String, String> json() {
        return Map.of("message", "hello");
    }

    @GetMapping("/payload")
    public List<Item> payload() {
        List<Item> items = new ArrayList<>(PAYLOAD_SIZE);
        for (int i = 0; i < PAYLOAD_SIZE; i++) {
            items.add(new Item(i, "item-" + i, DESCRIPTION, i * 1.5, TAGS, i % 2 == 0));
        }
        return items;
    }

    static int countPrimes(int limit) {
        int count = 0;
        for (int n = 2; n < limit; n++) {
            boolean prime = true;
            for (int d = 2; d * d <= n; d++) {
                if (n % d == 0) {
                    prime = false;
                    break;
                }
            }
            if (prime) count++;
        }
        return count;
    }

    @GetMapping("/cpu")
    public Map<String, Integer> cpu() {
        return Map.of("primes", countPrimes(PRIME_LIMIT));
    }

    @GetMapping("/db/read")
    public Row dbRead() {
        int id = ThreadLocalRandom.current().nextInt(SEED_ROWS) + 1;
        return jdbc.queryForObject(
            "SELECT id, name, payload, created_at FROM items WHERE id = ?",
            (rs, n) -> new Row(rs.getLong("id"), rs.getString("name"), rs.getString("payload"),
                               rs.getObject("created_at", OffsetDateTime.class)),
            id);
    }

    @PostMapping("/db/write")
    public Map<String, Long> dbWrite() {
        String name = "new-" + ThreadLocalRandom.current().nextInt(1_000_000);
        Long id = jdbc.queryForObject(
            "INSERT INTO items (name, payload) VALUES (?, ?) RETURNING id", Long.class, name, DESCRIPTION);
        return Map.of("id", id);
    }
}
