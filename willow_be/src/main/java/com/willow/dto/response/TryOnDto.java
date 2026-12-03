package com.willow.dto.response;

import com.willow.entity.Product;
import com.willow.entity.VirtualTryOn;

import java.time.Instant;

/**
 * One of the shopper's virtual try-ons. Poll GET /api/account/tryon/{id} while {@code finished}
 * is false; once status is SUCCEEDED, {@code resultUrl} is the generated image.
 */
public record TryOnDto(
        Long id,
        String status,
        boolean finished,
        TryOnProductDto product,
        String resultUrl,
        String error,
        Instant createdAt,
        Instant completedAt
) {
    /** @param resultUrl signed URL of the generated image (null until it exists) */
    public static TryOnDto from(VirtualTryOn t, String resultUrl) {
        return new TryOnDto(t.getId(), t.getStatus().name(), t.getStatus().isFinished(),
                TryOnProductDto.from(t.getProduct()), resultUrl, t.getErrorMessage(),
                t.getCreatedAt(), t.getCompletedAt());
    }

    public record TryOnProductDto(Long id, String name, String type, String imageUrl) {
        static TryOnProductDto from(Product p) {
            return new TryOnProductDto(p.getId(), p.getName(), p.getType(), p.getImageUrl());
        }
    }
}
