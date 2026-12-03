package com.willow.dto.request;

import jakarta.validation.constraints.*;

/** Body of PUT /api/account/fit-reviews/product/{productId}: writes or replaces the shopper's fit review. */
public record FitReviewRequest(
        @NotNull(message = "Choose a star rating")
        @Min(value = 1, message = "Choose a star rating")
        @Max(value = 5, message = "Ratings go up to 5 stars")
        Integer rating,

        @Size(max = 120, message = "Keep the headline under 120 characters")
        String title,

        @Size(max = 1000, message = "Keep your review under 1000 characters")
        String comment,

        /** Optional photo of the shopper wearing the fit, from POST /api/account/uploads. */
        @Size(max = 500)
        @Pattern(regexp = "^$|^https?://.+", message = "The photo must be an uploaded image")
        String photoUrl
) {}
