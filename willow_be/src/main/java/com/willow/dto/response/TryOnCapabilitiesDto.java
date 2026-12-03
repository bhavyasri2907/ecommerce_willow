package com.willow.dto.response;

import java.util.List;

/**
 * Whether virtual try-on can be offered right now, and for which body regions
 * (UPPER, LOWER). The storefront shows "See it on me" only when {@code available}
 * and the product's {@code tryOnRegion} (from its subcategory) is listed.
 */
public record TryOnCapabilitiesDto(boolean available, List<String> regions) {

    public static TryOnCapabilitiesDto unavailable() {
        return new TryOnCapabilitiesDto(false, List.of());
    }

    public boolean supports(String region) {
        return available && region != null && regions.contains(region);
    }
}
