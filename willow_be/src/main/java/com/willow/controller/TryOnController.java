package com.willow.controller;

import com.willow.dto.response.TryOnDto;
import com.willow.security.CustomerContext;
import com.willow.service.TryOnService;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;

/**
 * The signed-in shopper's virtual try-ons ("See it on me" on product pages, and My Try-ons).
 * Sits under /api/account, so CustomerAuthInterceptor requires a signed-in shopper.
 *
 * Flow: POST a photo + productId -> 202 with the try-on -> poll GET /{id} every few seconds
 * until {@code finished} is true -> show {@code resultUrl} (or {@code error}).
 */
@RestController
@RequestMapping("/api/account/tryon")
public class TryOnController {

    private final TryOnService tryOnService;
    private final CustomerContext customer;

    public TryOnController(TryOnService tryOnService, CustomerContext customer) {
        this.tryOnService = tryOnService;
        this.customer = customer;
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<TryOnDto> start(@RequestParam(value = "productId", required = false) Long productId,
                                          @RequestParam(value = "photo", required = false) MultipartFile photo) {
        // Both are checked in TryOnService so a missing field gets Willow's usual {"error": "..."} body.
        return ResponseEntity.status(HttpStatus.ACCEPTED)
                .body(tryOnService.start(customer.customerId(), productId, photo));
    }

    @GetMapping
    public List<TryOnDto> mine() {
        return tryOnService.mine(customer.customerId());
    }

    @GetMapping("/{id}")
    public TryOnDto get(@PathVariable Long id) {
        return tryOnService.get(customer.customerId(), id);
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> delete(@PathVariable Long id) {
        tryOnService.delete(customer.customerId(), id);
        return ResponseEntity.noContent().build();
    }
}
