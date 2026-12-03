package com.willow.dto.response;

import com.willow.entity.FitReview;

import java.time.Instant;

/** A Curated Fit review as shown on the product page. */
public record FitReviewDto(
        Long id,
        int rating,
        String title,
        String comment,
        String photoUrl,
        String authorName,
        boolean edited,
        Instant createdAt,
        Instant updatedAt
) {
    public static FitReviewDto from(FitReview r) {
        return new FitReviewDto(r.getId(), r.getRating(), r.getTitle(), r.getComment(), r.getPhotoUrl(),
                ReviewDto.displayName(r.getCustomer().getFullName()), r.isEdited(), r.getCreatedAt(), r.getUpdatedAt());
    }
}
