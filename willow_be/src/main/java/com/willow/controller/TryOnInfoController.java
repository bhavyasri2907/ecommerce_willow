package com.willow.controller;

import com.willow.dto.response.TryOnCapabilitiesDto;
import com.willow.service.TryOnService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Public: lets product pages decide whether to show "See it on me", even before sign-in. */
@RestController
@RequestMapping("/api/tryon")
public class TryOnInfoController {

    private final TryOnService tryOnService;

    public TryOnInfoController(TryOnService tryOnService) {
        this.tryOnService = tryOnService;
    }

    @GetMapping("/capabilities")
    public TryOnCapabilitiesDto capabilities() {
        return tryOnService.capabilities();
    }
}
