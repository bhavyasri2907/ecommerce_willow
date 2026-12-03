package com.willow.controller;

import com.willow.catalog.CatalogConfig;
import com.willow.catalog.CatalogConfigService;
import com.willow.entity.ProductGender;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.Duration;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

/**
 * Public: the catalogue configuration every app builds itself from: product groups (size presets,
 * icons), garment lengths (try-on), genders, the category tree per gender, and the storefront's
 * collection pages and menu. All of it comes from the database (db/migration/V13__catalog_config.sql).
 */
@RestController
@RequestMapping("/api/catalog")
public class CatalogController {

    public record GenderDto(String value, String label) {}

    public record ConfigDto(
            List<CatalogConfig.Group> groups,
            List<CatalogConfig.Length> lengths,
            List<GenderDto> genders,
            Map<ProductGender, List<CatalogConfig.Category>> byGender,
            List<CatalogConfig.Collection> collections,
            List<String> styles
    ) {}

    private final CatalogConfigService catalog;

    public CatalogController(CatalogConfigService catalog) {
        this.catalog = catalog;
    }

    // GET /api/catalog/config
    @GetMapping("/config")
    public ResponseEntity<ConfigDto> config() {
        CatalogConfig c = catalog.config();
        List<GenderDto> genders = Arrays.stream(ProductGender.values())
                .map(g -> new GenderDto(g.name(), g.getLabel())).toList();
        return ResponseEntity.ok()
                .cacheControl(CacheControl.maxAge(Duration.ofSeconds(60)).cachePublic())
                .body(new ConfigDto(List.copyOf(c.groups().values()), c.lengths(), genders, c.byGender(),
                        c.collections(), c.styles()));
    }
}
