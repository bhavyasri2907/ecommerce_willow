package com.willow.service;

import com.willow.dto.request.FitReviewRequest;
import com.willow.dto.response.FitReviewDto;
import com.willow.dto.response.FitReviewStatusDto;
import com.willow.dto.response.FitReviewsDto;
import com.willow.dto.response.PageResponse;
import com.willow.dto.response.RatingStats;
import com.willow.entity.CuratedPick;
import com.willow.entity.FitReview;
import com.willow.entity.OrderStatus;
import com.willow.entity.Product;
import com.willow.entity.ProductStatus;
import com.willow.exception.NotFoundException;
import com.willow.repository.CuratedPickRepository;
import com.willow.repository.CustomerRepository;
import com.willow.repository.FitReviewRepository;
import com.willow.repository.OrderItemRepository;
import com.willow.repository.ProductRepository;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Reviews of a seller's Curated Fit (a product plus the pieces suggested with it), kept apart from
 * product reviews. A shopper may review a fit once they have received every piece of it: the product
 * and each of its live picks, in delivered orders (from any store). One review per shopper per fit,
 * which they can edit or delete; a review stays even if the seller changes the fit later.
 */
@Service
public class FitReviewService {

    private static final int MAX_PAGE_SIZE = 20;
    private static final Sort NEWEST = Sort.by(Sort.Order.desc("createdAt"), Sort.Order.desc("id"));

    private final FitReviewRepository reviews;
    private final CuratedPickRepository picks;
    private final OrderItemRepository orderItems;
    private final ProductRepository products;
    private final CustomerRepository customers;
    private final ProductService productService;

    public FitReviewService(FitReviewRepository reviews, CuratedPickRepository picks, OrderItemRepository orderItems,
                            ProductRepository products, CustomerRepository customers, ProductService productService) {
        this.reviews = reviews;
        this.picks = picks;
        this.orderItems = orderItems;
        this.products = products;
        this.customers = customers;
        this.productService = productService;
    }

    /** Rating summary and one page of a fit's reviews, newest first. */
    @Transactional(readOnly = true)
    public FitReviewsDto forProduct(Long productId, int page, int size) {
        productService.findLive(productId); // 404 unless the product is on sale
        RatingStats stats = RatingStats.NONE;
        List<Object[]> rows = reviews.stats(productId);
        if (!rows.isEmpty() && rows.get(0)[0] != null) {
            Object[] row = rows.get(0);
            stats = RatingStats.of(((Number) row[0]).doubleValue(), ((Number) row[1]).longValue());
        }
        PageRequest pageable = PageRequest.of(Math.max(page, 0), Math.clamp(size, 1, MAX_PAGE_SIZE), NEWEST);
        PageResponse<FitReviewDto> pageOfReviews = PageResponse.of(reviews.findForProduct(productId, pageable), FitReviewDto::from);
        return new FitReviewsDto(stats.average(), stats.count(), pageOfReviews);
    }

    /** Whether the shopper can review the fit, which pieces they still need, and their existing review. */
    @Transactional(readOnly = true)
    public FitReviewStatusDto status(Long customerId, Long productId) {
        Optional<FitReview> mine = reviews.findByProductIdAndCustomerId(productId, customerId);
        List<String> missing = missingPieces(customerId, productId);
        boolean canReview = mine.isPresent() || missing.isEmpty();
        return new FitReviewStatusDto(canReview, missing, mine.map(FitReviewDto::from).orElse(null));
    }

    /** Writes the shopper's fit review, or replaces the one they wrote before. */
    @Transactional
    public FitReviewDto save(Long customerId, Long productId, FitReviewRequest req) {
        FitReview review = reviews.findByProductIdAndCustomerId(productId, customerId).orElseGet(() -> {
            Product product = products.findById(productId).orElseThrow(() -> new NotFoundException("product", productId));
            List<String> missing = missingPieces(customerId, productId);
            if (!missing.isEmpty()) {
                throw new IllegalStateException("You can review this fit once every piece has been delivered to you. Still to come: "
                        + String.join(", ", missing) + ".");
            }
            return new FitReview(product, customers.getReferenceById(customerId));
        });
        review.setRating(req.rating());
        review.setTitle(blankToNull(req.title()));
        review.setComment(blankToNull(req.comment()));
        review.setPhotoUrl(blankToNull(req.photoUrl()));
        return FitReviewDto.from(reviews.saveAndFlush(review));
    }

    @Transactional
    public void delete(Long customerId, Long productId) {
        FitReview review = reviews.findByProductIdAndCustomerId(productId, customerId)
                .orElseThrow(() -> new NotFoundException("fit review for product", productId));
        reviews.delete(review);
    }

    /**
     * Names of the fit's pieces (the product, then its live picks) the shopper has not received yet.
     * A product with no picks has no fit, so it can't be reviewed as one.
     */
    private List<String> missingPieces(Long customerId, Long productId) {
        Product product = products.findById(productId).orElseThrow(() -> new NotFoundException("product", productId));
        List<Product> pieces = new ArrayList<>();
        pieces.add(product);
        picks.findByProductIdOrderByPositionAscIdAsc(productId).stream()
                .map(CuratedPick::getPick)
                .filter(p -> p.getStatus() == ProductStatus.LIVE)
                .forEach(pieces::add);
        if (pieces.size() == 1) {
            throw new IllegalStateException("This piece has no Curated Fit to review.");
        }
        return pieces.stream()
                .filter(p -> !orderItems.customerHasProductInStatus(customerId, p.getId(), OrderStatus.DELIVERED))
                .map(Product::getName)
                .toList();
    }

    private static String blankToNull(String s) {
        return s == null || s.isBlank() ? null : s.trim();
    }
}
