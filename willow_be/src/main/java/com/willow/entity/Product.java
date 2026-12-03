package com.willow.entity;

import jakarta.persistence.*;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

@Entity
@Table(name = "products", indexes = {
        @Index(name = "idx_products_type", columnList = "type"),
        @Index(name = "idx_products_status", columnList = "status")
})
public class Product {

    /** Product ids start at 1000. */
    @Id
    @GeneratedValue(strategy = GenerationType.SEQUENCE, generator = "product_seq")
    @SequenceGenerator(name = "product_seq", sequenceName = "product_seq", initialValue = 1000, allocationSize = 1)
    private Long id;

    /** The store that lists this product. Set once, when the product is created. */
    @ManyToOne(optional = false)
    @JoinColumn(name = "store_id", nullable = false, updatable = false)
    private Store store;

    @Column(nullable = false)
    private String name;

    /** Unique within the store. */
    @Column(length = 40)
    private String sku;

    /** Product group code (product_groups.code), e.g. TOP; set from the subcategory. */
    @Column(nullable = false, length = 20)
    private String type;

    /** Main category key (catalog_categories.key), e.g. DRESSES. */
    @Column(length = 30)
    private String category;

    /** Subcategory key within the category, e.g. MAXI_DRESSES; null for categories without any. */
    @Column(length = 40)
    private String subcategory;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private ProductStatus status = ProductStatus.DRAFT;

    private String color;

    /** Hex swatch colour, used to render a product icon when there is no image. */
    private String hex;

    private String style;

    @Column(nullable = false, precision = 12, scale = 2)
    private BigDecimal price;

    /** Optional "compare at" price; when higher than price the product is on sale. */
    @Column(precision = 12, scale = 2)
    private BigDecimal originalPrice;

    @Column(nullable = false)
    private int stock;

    /** Comma separated list of sizes, e.g. "XS,S,M,L". Each size is one variation. */
    @Column(length = 200)
    private String sizes;

    /** The cover photo: always the first entry of {@link #images}, kept here so lists need no join. */
    @Column(length = 500)
    private String imageUrl;

    /** All photos, in the order the seller arranged them. */
    @ElementCollection(fetch = FetchType.EAGER)
    @CollectionTable(name = "product_images", joinColumns = @JoinColumn(name = "product_id"))
    @OrderColumn(name = "position")
    @Column(name = "url", nullable = false, length = 500)
    private List<String> images = new ArrayList<>();

    /**
     * Optional photo used only for virtual try-on: the garment alone, front view, on a plain
     * background. Not shown in the gallery. When empty, try-on uses the cover photo.
     */
    @Column(name = "try_on_image_url", length = 500)
    private String tryOnImageUrl;

    /**
     * Where the garment's hem falls, for virtual try-on of tops and frocks:
     * WAIST, HIP, THIGH, KNEE, CALF or ANKLE. Null = worked out from the name and photo.
     */
    @Column(name = "try_on_length", length = 10)
    private String tryOnLength;

    /** Who the product is for; decides which storefront pages list it. */
    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 10)
    private ProductGender gender = ProductGender.UNISEX;

    /** Optional; the storefront shows the store's own name when this is empty. */
    @Column(length = 80)
    private String brand;

    @Column(length = 120)
    private String material;

    @Column(length = 1000)
    private String description;

    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    @Column(nullable = false)
    private Instant updatedAt;

    @PrePersist
    void onCreate() {
        Instant now = Instant.now();
        if (createdAt == null) createdAt = now;
        updatedAt = now;
    }

    @PreUpdate
    void onUpdate() {
        updatedAt = Instant.now();
    }

    public Long getId() { return id; }

    public Store getStore() { return store; }
    public void setStore(Store store) { this.store = store; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getSku() { return sku; }
    public void setSku(String sku) { this.sku = sku; }

    public String getType() { return type; }
    public void setType(String type) { this.type = type; }

    public String getCategory() { return category; }
    public void setCategory(String category) { this.category = category; }

    public String getSubcategory() { return subcategory; }
    public void setSubcategory(String subcategory) { this.subcategory = subcategory; }

    public ProductStatus getStatus() { return status; }
    public void setStatus(ProductStatus status) { this.status = status; }

    public String getColor() { return color; }
    public void setColor(String color) { this.color = color; }

    public String getHex() { return hex; }
    public void setHex(String hex) { this.hex = hex; }

    public String getStyle() { return style; }
    public void setStyle(String style) { this.style = style; }

    public BigDecimal getPrice() { return price; }
    public void setPrice(BigDecimal price) { this.price = price; }

    public BigDecimal getOriginalPrice() { return originalPrice; }
    public void setOriginalPrice(BigDecimal originalPrice) { this.originalPrice = originalPrice; }

    public int getStock() { return stock; }
    public void setStock(int stock) { this.stock = stock; }

    public String getSizes() { return sizes; }
    public void setSizes(String sizes) { this.sizes = sizes; }

    public String getImageUrl() { return imageUrl; }

    public List<String> getImages() { return images; }

    /** Replaces the photos; the first one becomes the cover. */
    public void setImages(List<String> urls) {
        images.clear();
        images.addAll(urls);
        imageUrl = images.isEmpty() ? null : images.get(0);
    }

    public String getTryOnImageUrl() { return tryOnImageUrl; }
    public void setTryOnImageUrl(String tryOnImageUrl) { this.tryOnImageUrl = tryOnImageUrl; }

    public String getTryOnLength() { return tryOnLength; }
    public void setTryOnLength(String tryOnLength) { this.tryOnLength = tryOnLength; }

    public ProductGender getGender() { return gender; }
    public void setGender(ProductGender gender) { this.gender = gender; }

    public String getBrand() { return brand; }
    public void setBrand(String brand) { this.brand = brand; }

    public String getMaterial() { return material; }
    public void setMaterial(String material) { this.material = material; }

    public String getDescription() { return description; }
    public void setDescription(String description) { this.description = description; }

    public Instant getCreatedAt() { return createdAt; }

    public Instant getUpdatedAt() { return updatedAt; }
}
