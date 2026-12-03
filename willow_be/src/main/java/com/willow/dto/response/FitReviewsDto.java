package com.willow.dto.response;

import java.math.BigDecimal;

/** A Curated Fit's rating summary and one page of its reviews. */
public record FitReviewsDto(BigDecimal average, long count, PageResponse<FitReviewDto> reviews) {}
