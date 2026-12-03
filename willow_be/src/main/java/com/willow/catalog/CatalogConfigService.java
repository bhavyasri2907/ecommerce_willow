package com.willow.catalog;

import com.willow.catalog.CatalogConfig.Category;
import com.willow.catalog.CatalogConfig.Collection;
import com.willow.catalog.CatalogConfig.Group;
import com.willow.catalog.CatalogConfig.Length;
import com.willow.catalog.CatalogConfig.Subcategory;
import com.willow.catalog.CatalogConfig.TryOn;
import com.willow.entity.ProductGender;
import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.time.Instant;
import java.util.*;

/**
 * Reads the catalogue configuration tables (product_groups, garment_lengths, catalog_categories,
 * catalog_subcategories, storefront_collections, product_styles) into a {@link CatalogConfig} and keeps it fresh:
 * a snapshot older than {@code willow.catalog.refresh-seconds} (default 60) is re-read on next use,
 * so edits to those tables show up without a restart. If a reload fails the last good snapshot stays.
 */
@Service
public class CatalogConfigService {

    private static final Logger log = LoggerFactory.getLogger(CatalogConfigService.class);

    private final JdbcTemplate jdbc;
    private final Duration maxAge;
    private volatile CatalogConfig current;
    private volatile Instant loadedAt = Instant.EPOCH;

    public CatalogConfigService(JdbcTemplate jdbc,
                                @Value("${willow.catalog.refresh-seconds:60}") long refreshSeconds) {
        this.jdbc = jdbc;
        this.maxAge = Duration.ofSeconds(Math.max(refreshSeconds, 1));
    }

    @PostConstruct
    void init() {
        current = load(); // fail fast at startup if the tables are missing
        loadedAt = Instant.now();
        CatalogTaxonomy.use(this::config);
    }

    /** The current configuration, re-read from the database when it is older than the refresh interval. */
    public CatalogConfig config() {
        if (Instant.now().isAfter(loadedAt.plus(maxAge))) {
            synchronized (this) {
                if (Instant.now().isAfter(loadedAt.plus(maxAge))) {
                    try {
                        current = load();
                    } catch (RuntimeException e) {
                        log.warn("Could not reload catalogue configuration; keeping the previous one", e);
                    }
                    loadedAt = Instant.now();
                }
            }
        }
        return current;
    }

    /** Forget the cached snapshot so the next call re-reads the tables. */
    public void invalidate() {
        loadedAt = Instant.EPOCH;
    }

    private CatalogConfig load() {
        Map<String, Group> groups = new LinkedHashMap<>();
        jdbc.query("""
                SELECT code, label, sku_prefix, size_presets, icon, default_try_on, default_length, default_lower_shape
                FROM product_groups WHERE active ORDER BY sort_order, code""",
                rs -> {
                    groups.put(rs.getString("code"), new Group(rs.getString("code"), rs.getString("label"),
                            rs.getString("sku_prefix"), split(rs.getString("size_presets"), ","),
                            rs.getString("icon"), TryOn.valueOf(rs.getString("default_try_on")),
                            rs.getString("default_length"), rs.getString("default_lower_shape")));
                });

        List<Length> lengths = jdbc.query("""
                SELECT code, label, hint, auto_mask, body_from, body_to, fraction, flare, min_aspect,
                       keywords, match_order
                FROM garment_lengths ORDER BY sort_order, code""",
                (rs, i) -> new Length(rs.getString("code"), rs.getString("label"), rs.getString("hint"),
                        rs.getBoolean("auto_mask"), rs.getString("body_from"), rs.getString("body_to"),
                        rs.getBigDecimal("fraction"), rs.getBigDecimal("flare"), rs.getBigDecimal("min_aspect"),
                        split(rs.getString("keywords"), "\\|"), rs.getInt("match_order")));

        // Subcategories per category id, in order.
        Map<Integer, List<Subcategory>> subs = new HashMap<>();
        jdbc.query("""
                SELECT category_id, key, label, group_code, try_on, length_code, lower_shape
                FROM catalog_subcategories WHERE active ORDER BY category_id, sort_order, key""",
                rs -> {
                    subs.computeIfAbsent(rs.getInt("category_id"), k -> new ArrayList<>())
                            .add(new Subcategory(rs.getString("key"), rs.getString("label"), rs.getString("group_code"),
                                    TryOn.valueOf(rs.getString("try_on")), rs.getString("length_code"),
                                    rs.getString("lower_shape")));
                });

        Map<ProductGender, List<Category>> byGender = new EnumMap<>(ProductGender.class);
        jdbc.query("""
                SELECT id, gender, key, label, group_code, icon
                FROM catalog_categories WHERE active ORDER BY gender, sort_order, key""",
                rs -> {
                    ProductGender gender = ProductGender.valueOf(rs.getString("gender"));
                    byGender.computeIfAbsent(gender, g -> new ArrayList<>())
                            .add(new Category(rs.getString("key"), rs.getString("label"), rs.getString("group_code"),
                                    rs.getString("icon"), List.copyOf(subs.getOrDefault(rs.getInt("id"), List.of()))));
                });
        List<Category> women = byGender.getOrDefault(ProductGender.WOMEN, List.of());
        List<Category> men = byGender.getOrDefault(ProductGender.MEN, List.of());
        Map<ProductGender, List<Category>> all = new EnumMap<>(ProductGender.class);
        all.put(ProductGender.WOMEN, List.copyOf(women));
        all.put(ProductGender.MEN, List.copyOf(men));
        all.put(ProductGender.UNISEX, merge(women, men));

        List<Collection> collections = jdbc.query("""
                SELECT slug, title, rule, rule_value, filter_by, nav_order, highlight
                FROM storefront_collections WHERE active ORDER BY sort_order, slug""",
                (rs, i) -> new Collection(rs.getString("slug"), rs.getString("title"), rs.getString("rule"),
                        rs.getString("rule_value"), rs.getString("filter_by"),
                        (Integer) rs.getObject("nav_order"), rs.getBoolean("highlight")));

        List<String> styles = jdbc.queryForList(
                "SELECT name FROM product_styles WHERE active ORDER BY sort_order, name", String.class);

        return new CatalogConfig(Collections.unmodifiableMap(groups), List.copyOf(lengths),
                Collections.unmodifiableMap(all), List.copyOf(collections), List.copyOf(styles));
    }

    /** Unisex: every category from both lists, with the subcategories of both (each once). */
    static List<Category> merge(List<Category> a, List<Category> b) {
        Map<String, Category> merged = new LinkedHashMap<>();
        for (Category c : a) merged.put(c.key(), c);
        for (Category c : b) {
            Category existing = merged.get(c.key());
            if (existing == null) {
                merged.put(c.key(), c);
                continue;
            }
            List<Subcategory> list = new ArrayList<>(existing.subcategories());
            for (Subcategory s : c.subcategories()) {
                if (existing.subcategory(s.key()).isEmpty()) list.add(s);
            }
            merged.put(c.key(), new Category(c.key(), existing.label(), existing.group(), existing.icon(), List.copyOf(list)));
        }
        return List.copyOf(merged.values());
    }

    private static List<String> split(String value, String regex) {
        if (value == null || value.isBlank()) return List.of();
        return Arrays.stream(value.split(regex)).map(String::trim).filter(s -> !s.isEmpty()).toList();
    }
}
