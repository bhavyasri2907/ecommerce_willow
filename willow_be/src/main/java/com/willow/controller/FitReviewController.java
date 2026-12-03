package com.willow.controller;

import com.willow.dto.request.FitReviewRequest;
import com.willow.dto.response.FitReviewDto;
import com.willow.dto.response.FitReviewStatusDto;
import com.willow.dto.response.FitReviewsDto;
import com.willow.security.CustomerContext;
import com.willow.service.FitReviewService;
import com.willow.service.UploadService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.servlet.support.ServletUriComponentsBuilder;

import java.util.Map;

/**
 * Reviews of a seller's Curated Fit. Reading them is public; writing one, and uploading a photo of
 * the styled fit, needs a signed-in shopper (the customer guard covers /api/account/**).
 */
@RestController
public class FitReviewController {

    private final FitReviewService fitReviews;
    private final UploadService uploads;
    private final CustomerContext customer;

    public FitReviewController(FitReviewService fitReviews, UploadService uploads, CustomerContext customer) {
        this.fitReviews = fitReviews;
        this.uploads = uploads;
        this.customer = customer;
    }

    // GET /api/products/1003/fit-reviews?page=0&size=5
    @GetMapping("/api/products/{productId}/fit-reviews")
    public FitReviewsDto forProduct(@PathVariable Long productId,
                                    @RequestParam(defaultValue = "0") int page,
                                    @RequestParam(defaultValue = "5") int size) {
        return fitReviews.forProduct(productId, page, size);
    }

    @GetMapping("/api/account/fit-reviews/product/{productId}")
    public FitReviewStatusDto status(@PathVariable Long productId) {
        return fitReviews.status(customer.customerId(), productId);
    }

    /** Writes the fit review, or replaces the shopper's earlier one. */
    @PutMapping("/api/account/fit-reviews/product/{productId}")
    public FitReviewDto save(@PathVariable Long productId, @Valid @RequestBody FitReviewRequest req) {
        return fitReviews.save(customer.customerId(), productId, req);
    }

    @DeleteMapping("/api/account/fit-reviews/product/{productId}")
    public ResponseEntity<Void> delete(@PathVariable Long productId) {
        fitReviews.delete(customer.customerId(), productId);
        return ResponseEntity.noContent().build();
    }

    /** A shopper's photo, e.g. of their styled fit. Returns {@code {"url": ...}}. */
    @PostMapping(value = "/api/account/uploads", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<Map<String, String>> upload(@RequestParam("file") MultipartFile file) {
        String name = uploads.saveImage(file);
        String url = ServletUriComponentsBuilder.fromCurrentContextPath().path("/uploads/").path(name).toUriString();
        return ResponseEntity.status(HttpStatus.CREATED).body(Map.of("url", url));
    }
}
