package com.campus.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.zip.GZIPInputStream;

@RestController
public class WeatherController {
    private final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
    private final ObjectMapper mapper;
    private final String key;
    private final LinkedHashMap<String, Weather> cache = new LinkedHashMap<>();
    private long window;
    private int lookups;

    public WeatherController(ObjectMapper mapper, @Value("${QWEATHER_KEY:}") String key) {
        this.mapper = mapper;
        this.key = key;
    }

    public record Place(Double lat, Double lon, String city) {}
    public record Weather(String city, String text, long temp, String time, long fetched,
                          int icon, Long feelsLike, Long humidity, String compass, int scale) {}

    private static Long rounded(JsonNode value, int factor) {
        return value.isNumber() ? Math.round(value.asDouble() * factor) : null;
    }

    private static String decimal(double value) {
        return String.format(Locale.ROOT, "%.2f", value);
    }

    private static boolean valid(Double lat, Double lon) {
        return lat != null && lon != null && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
    }

    @PostMapping("/api/weather")
    public ResponseEntity<Weather> current(@RequestBody Place place) {
        boolean manual = place.city() != null;
        if (manual ? !place.city().matches("[\\p{L} .'-]{1,40}") || place.city().isBlank()
                   : !valid(place.lat(), place.lon())) {
            return ResponseEntity.badRequest().build();
        }
        String query = manual ? place.city().strip() : decimal(place.lon()) + "," + decimal(place.lat());
        long now = System.currentTimeMillis();
        synchronized (cache) {
            cache.values().removeIf(item -> now - item.fetched() >= 600_000);
            Weather hit = cache.get(query);
            if (hit != null) return ResponseEntity.ok(hit);
            if (now - window >= 60_000) {
                window = now;
                lookups = 0;
            }
            if (++lookups > 60) return ResponseEntity.status(429).build();
        }
        if (key.isBlank()) return ResponseEntity.status(503).build();
        try {
            JsonNode geo;
            try {
                geo = fetch("/geo/v2/city/lookup?location=" +
                        URLEncoder.encode(query, StandardCharsets.UTF_8) + "&lang=zh");
            } catch (IOException e) {
                if (manual) throw e;
                geo = mapper.createObjectNode();
            }
            if (manual && "404".equals(geo.path("code").asText())) return ResponseEntity.notFound().build();
            JsonNode city = geo.path("location").path(0);
            double lat = manual ? city.path("lat").asDouble(Double.NaN) : place.lat();
            double lon = manual ? city.path("lon").asDouble(Double.NaN) : place.lon();
            if (!valid(lat, lon)) return ResponseEntity.status(502).build();
            JsonNode data = fetch("/weather/v1/current/" + decimal(lat) + "/" + decimal(lon) + "?lang=zh");
            String text = data.path("condition").path("text").asText("");
            JsonNode temp = data.path("temperature").path("value");
            if (text.isBlank() || !temp.isNumber()) return ResponseEntity.status(502).build();
            String region = manual ? "" : city.path("adm2").asText("");
            JsonNode wind = data.path("wind");
            Weather result = new Weather(region.isBlank() ? city.path("name").asText("当地") : region,
                    text, Math.round(temp.asDouble()), data.path("validTime").asText(), now,
                    data.path("condition").path("code").asInt(), rounded(data.at("/feelsLike/value"), 1),
                    rounded(data.path("humidity"), 100), wind.at("/direction/compass").asText(""),
                    wind.path("scale").asInt(-1));
            synchronized (cache) {
                cache.put(query, result);
            }
            return ResponseEntity.ok(result);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return ResponseEntity.status(503).build();
        } catch (IOException e) {
            return ResponseEntity.status(502).build();
        }
    }

    private JsonNode fetch(String path) throws IOException, InterruptedException {
        HttpRequest request = HttpRequest.newBuilder(URI.create("https://na5u9xkk3k.re.qweatherapi.com" + path))
                .timeout(Duration.ofSeconds(5)).header("X-QW-Api-Key", key).build();
        var response = client.send(request, HttpResponse.BodyHandlers.ofInputStream());
        try (var body = response.body()) {
            if (response.statusCode() != 200) throw new IOException("Weather unavailable");
            return mapper.readTree("gzip".equalsIgnoreCase(response.headers()
                    .firstValue("Content-Encoding").orElse("")) ? new GZIPInputStream(body) : body);
        }
    }
}
