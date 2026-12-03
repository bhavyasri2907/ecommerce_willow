package com.willow.catalog;

import com.willow.entity.ProductGender;

import java.math.BigDecimal;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * One consistent snapshot of the catalogue configuration stored in the database
 * (see db/migration/V13__catalog_config.sql). Immutable; {@link CatalogConfigService} swaps in a new one
 * when the tables change.
 */
public record CatalogConfig(
        Map<String, Group> groups,
        List<Length> lengths,
        Map<ProductGender, List<Category>> byGender,
        List<Collection> collections,
        List<String> styles
) {

    /** Which body region virtual try-on replaces. NONE = no try-on. */
    public enum TryOn { UPPER, LOWER, NONE }

    /**
     * Coarse product group (SKU prefix, stock, analytics, size presets). The try-on defaults apply
     * to products of the group that have no subcategory.
     */
    public record Group(String code, String label, String skuPrefix, List<String> sizePresets, String icon,
                        TryOn defaultTryOn, String defaultLength, String defaultLowerShape) {}

    /** Where an upper-body garment's hem falls, and how try-on draws it. */
    public record Length(String code, String label, String hint, boolean autoMask, String bodyFrom, String bodyTo,
                         BigDecimal fraction, BigDecimal flare, BigDecimal minAspect, List<String> keywords,
                         int matchOrder) {}

    /**
     * @param length     default hem length code (garment_lengths) for try-on, or null
     * @param lowerShape for LOWER try-on: LEGS (pants, shorts) or SKIRT; null otherwise
     */
    public record Subcategory(String key, String label, String group, TryOn tryOn, String length, String lowerShape) {}

    public record Category(String key, String label, String group, String icon, List<Subcategory> subcategories) {
        public Optional<Subcategory> subcategory(String key) {
            return subcategories.stream().filter(s -> s.key().equalsIgnoreCase(key)).findFirst();
        }
    }

    /** A storefront collection page; {@code navOrder} null = not in the main menu. */
    public record Collection(String slug, String title, String rule, String ruleValue, String filterBy,
                             Integer navOrder, boolean highlight) {}

    public Optional<Group> group(String code) {
        return Optional.ofNullable(code == null ? null : groups.get(code.toUpperCase()));
    }

    public Optional<Length> length(String code) {
        if (code == null) return Optional.empty();
        return lengths.stream().filter(l -> l.code().equalsIgnoreCase(code)).findFirst();
    }

    public List<Category> categories(ProductGender gender) {
        return byGender.getOrDefault(gender == null ? ProductGender.UNISEX : gender, List.of());
    }

    public Optional<Category> category(ProductGender gender, String key) {
        if (key == null) return Optional.empty();
        return categories(gender).stream().filter(c -> c.key().equalsIgnoreCase(key)).findFirst();
    }

    public Optional<Subcategory> subcategory(ProductGender gender, String categoryKey, String subKey) {
        if (subKey == null) return Optional.empty();
        return category(gender, categoryKey).flatMap(c -> c.subcategory(subKey));
    }

    /** First category of the gender in this group, for products saved with only a group. */
    public Optional<Category> defaultCategoryFor(String groupCode, ProductGender gender) {
        return categories(gender).stream().filter(c -> c.group().equalsIgnoreCase(groupCode)).findFirst();
    }
}
