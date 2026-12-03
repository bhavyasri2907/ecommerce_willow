package com.willow.catalog;

import com.willow.catalog.CatalogConfig.Category;
import com.willow.catalog.CatalogConfig.Group;
import com.willow.catalog.CatalogConfig.Subcategory;
import com.willow.catalog.CatalogConfig.TryOn;
import com.willow.entity.ProductGender;
import org.junit.jupiter.api.Test;

import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

/** Lookups and the unisex merge, on a small config like the one the database holds. */
class CatalogConfigTest {

    private static final Category WOMEN_BOTTOMS = new Category("BOTTOMWEAR", "Bottomwear", "PANTS", "bottom", List.of(
            new Subcategory("JEANS", "Jeans", "PANTS", TryOn.LOWER, "ANKLE", "LEGS"),
            new Subcategory("PALAZZOS", "Palazzos", "PANTS", TryOn.LOWER, "ANKLE", "LEGS")));
    private static final Category MEN_BOTTOMS = new Category("BOTTOMWEAR", "Bottomwear", "PANTS", "bottom", List.of(
            new Subcategory("JEANS", "Jeans", "PANTS", TryOn.LOWER, "ANKLE", "LEGS"),
            new Subcategory("CHINOS", "Chinos", "PANTS", TryOn.LOWER, "ANKLE", "LEGS")));
    private static final Category DRESSES = new Category("DRESSES", "Dresses", "DRESS", "dress", List.of(
            new Subcategory("MAXI_DRESSES", "Maxi Dresses", "DRESS", TryOn.UPPER, "ANKLE", null),
            new Subcategory("SAREES", "Sarees", "DRESS", TryOn.NONE, null, null)));
    private static final Category T_SHIRTS = new Category("T_SHIRTS", "T-shirts", "TOP", "top", List.of(
            new Subcategory("POLO", "Polo", "TOP", TryOn.UPPER, "WAIST", null)));

    private static CatalogConfig config() {
        List<Category> women = List.of(DRESSES, WOMEN_BOTTOMS);
        List<Category> men = List.of(T_SHIRTS, MEN_BOTTOMS);
        return new CatalogConfig(
                Map.of("TOP", new Group("TOP", "Tops", "TP", List.of("S", "M"), "top", TryOn.UPPER, null, null),
                        "DRESS", new Group("DRESS", "Dresses", "DR", List.of("S"), "dress", TryOn.UPPER, null, null),
                        "PANTS", new Group("PANTS", "Bottoms", "BT", List.of("28"), "bottom", TryOn.LOWER, "ANKLE", "LEGS")),
                List.of(),
                Map.of(ProductGender.WOMEN, women, ProductGender.MEN, men,
                        ProductGender.UNISEX, CatalogConfigService.merge(women, men)),
                List.of(), List.of("Casual"));
    }

    @Test
    void lookupsAreScopedToTheGender() {
        CatalogConfig c = config();
        assertTrue(c.category(ProductGender.WOMEN, "DRESSES").isPresent());
        assertTrue(c.category(ProductGender.MEN, "DRESSES").isEmpty());
        assertEquals("ANKLE", c.subcategory(ProductGender.WOMEN, "dresses", "maxi_dresses").orElseThrow().length());
        assertTrue(c.subcategory(ProductGender.WOMEN, "DRESSES", "JEANS").isEmpty());
    }

    @Test
    void unisexMergesBothListsWithoutDuplicates() {
        List<Category> unisex = config().categories(ProductGender.UNISEX);
        Set<String> keys = new HashSet<>();
        unisex.forEach(c -> assertTrue(keys.add(c.key()), "duplicate " + c.key()));
        assertEquals(Set.of("DRESSES", "BOTTOMWEAR", "T_SHIRTS"), keys);
        List<String> bottoms = config().category(ProductGender.UNISEX, "BOTTOMWEAR").orElseThrow()
                .subcategories().stream().map(Subcategory::key).toList();
        assertEquals(List.of("JEANS", "PALAZZOS", "CHINOS"), bottoms);
    }

    @Test
    void defaultCategoryIsTheGendersFirstInTheGroup() {
        assertEquals("DRESSES", config().defaultCategoryFor("DRESS", ProductGender.WOMEN).orElseThrow().key());
        assertEquals("T_SHIRTS", config().defaultCategoryFor("TOP", ProductGender.MEN).orElseThrow().key());
        assertTrue(config().defaultCategoryFor("DRESS", ProductGender.MEN).isEmpty());
    }

    @Test
    void groupsAreFoundCaseInsensitively() {
        assertEquals("DR", config().group("dress").orElseThrow().skuPrefix());
        assertTrue(config().group("SHOES").isEmpty());
    }
}
