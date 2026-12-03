package com.willow.repository;

import com.willow.entity.FitReview;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface FitReviewRepository extends JpaRepository<FitReview, Long> {

    /** One fit's reviews, newest first (product page). */
    @Query(value = "select r from FitReview r join fetch r.customer where r.product.id = :productId",
            countQuery = "select count(r) from FitReview r where r.product.id = :productId")
    Page<FitReview> findForProduct(@Param("productId") Long productId, Pageable pageable);

    Optional<FitReview> findByProductIdAndCustomerId(Long productId, Long customerId);

    /** One row of [average rating, review count] for a fit. */
    @Query("select avg(r.rating), count(r) from FitReview r where r.product.id = :productId")
    List<Object[]> stats(@Param("productId") Long productId);
}
