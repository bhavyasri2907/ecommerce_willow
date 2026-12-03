package com.willow.service;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.willow.exception.ServiceUnavailableException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.client.ClientHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;

import java.io.IOException;
import java.util.Map;
import java.util.Optional;

/**
 * Talks to the willow_ai service (FastAPI + IDM-VTON). Only this class knows its URLs and
 * JSON shapes; everything else in the backend works with the records below.
 */
@Component
public class TryOnAiClient {

    private static final Logger log = LoggerFactory.getLogger(TryOnAiClient.class);
    private static final String UNAVAILABLE = "Virtual try-on is unavailable right now. Please try again later.";

    private final RestClient http;
    private final ObjectMapper json;

    public TryOnAiClient(@Qualifier("tryOnAiRestClient") RestClient http, ObjectMapper json) {
        this.http = http;
        this.json = json;
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Capabilities(
            String engine,
            boolean ready,
            /** Body region (UPPER, LOWER) -> whether the engine can do it. */
            Map<String, Boolean> regions
    ) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Job(
            @JsonProperty("job_id") String jobId,
            String status,
            String error,
            boolean retryable,
            Result result
    ) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Result(String id) {}

    public Capabilities capabilities() {
        return call(() -> http.get().uri("/api/v1/tryon/capabilities")
                .retrieve()
                .onStatus(HttpStatusCode::isError, (req, res) -> raise(res))
                .body(Capabilities.class));
    }

    /** Starts a try-on of a Willow product. The AI service reads the product from our public API. */
    public Job startJob(byte[] photo, String filename, long productId) {
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("person_image", new ByteArrayResource(photo) {
            @Override
            public String getFilename() {
                return filename == null || filename.isBlank() ? "photo.jpg" : filename;
            }
        });
        form.add("product_id", String.valueOf(productId));
        return call(() -> http.post().uri("/api/v1/tryon/jobs")
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(form)
                .retrieve()
                .onStatus(HttpStatusCode::isError, (req, res) -> raise(res))
                .body(Job.class));
    }

    /** The job's current state, or empty if the AI service no longer knows it (expired or restarted). */
    public Optional<Job> job(String jobId) {
        return call(() -> http.get().uri("/api/v1/tryon/jobs/{id}", jobId)
                .exchange((req, res) -> {
                    if (res.getStatusCode().value() == 404) return Optional.<Job>empty();
                    if (res.getStatusCode().isError()) raise(res);
                    return Optional.ofNullable(json.readValue(res.getBody(), Job.class));
                }));
    }

    /** The generated PNG. Built from our configured base URL rather than trusting a URL from the response. */
    public Optional<byte[]> resultImage(String resultId) {
        return call(() -> http.get().uri("/api/v1/tryon/results/{file}", resultId + ".png")
                .exchange((req, res) -> {
                    if (res.getStatusCode().value() == 404) return Optional.<byte[]>empty();
                    if (res.getStatusCode().isError()) raise(res);
                    return Optional.of(res.getBody().readAllBytes());
                }));
    }

    // ------------------------------------------------------------------ errors

    private <T> T call(java.util.function.Supplier<T> request) {
        try {
            return request.get();
        } catch (ResourceAccessException e) {
            log.warn("willow_ai unreachable: {}", e.getMessage());
            throw new ServiceUnavailableException(UNAVAILABLE);
        }
    }

    /** Maps the AI service's {"detail": "...", "retryable": bool} errors onto Willow's exceptions. */
    private void raise(ClientHttpResponse res) throws IOException {
        int status = res.getStatusCode().value();
        String detail = null;
        try {
            JsonNode body = json.readTree(res.getBody());
            if (body != null && body.path("detail").isTextual()) detail = body.get("detail").asText();
        } catch (IOException ignored) {
            // non-JSON error body
        }
        log.warn("willow_ai returned {}: {}", status, detail);
        if (status == 404) throw new IllegalArgumentException(detail != null ? detail : "Not found");
        if (status == 400 || status == 413 || status == 422) {
            throw new IllegalArgumentException(detail != null ? detail : "The photo could not be used for a try-on");
        }
        throw new ServiceUnavailableException(UNAVAILABLE);
    }
}
