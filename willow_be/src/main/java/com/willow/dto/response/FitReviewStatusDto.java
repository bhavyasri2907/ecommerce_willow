package com.willow.dto.response;

import java.util.List;

/**
 * Whether the signed-in shopper can review a Curated Fit. {@code missing} names the pieces they have
 * not received yet (empty when they can review); {@code review} is their existing review, if any.
 */
public record FitReviewStatusDto(boolean canReview, List<String> missing, FitReviewDto review) {}
