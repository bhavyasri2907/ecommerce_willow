package com.willow.repository;

import com.willow.entity.VirtualTryOn;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;
import java.util.Optional;

public interface VirtualTryOnRepository extends JpaRepository<VirtualTryOn, Long> {

    /** One try-on, only if it belongs to this shopper. */
    @Query("select t from VirtualTryOn t join fetch t.product where t.id = :id and t.customer.id = :customerId")
    Optional<VirtualTryOn> findOwned(@Param("id") Long id, @Param("customerId") Long customerId);

    /** A shopper's try-ons, newest first. */
    @Query("select t from VirtualTryOn t join fetch t.product where t.customer.id = :customerId order by t.createdAt desc, t.id desc")
    List<VirtualTryOn> findForCustomer(@Param("customerId") Long customerId, Pageable pageable);

    /** Unfinished try-ons this shopper started after {@code since} (limits parallel requests). */
    @Query("select count(t) from VirtualTryOn t where t.customer.id = :customerId and t.createdAt > :since " +
            "and t.status in (com.willow.entity.TryOnStatus.QUEUED, com.willow.entity.TryOnStatus.RUNNING)")
    long countInProgress(@Param("customerId") Long customerId, @Param("since") Instant since);
}
