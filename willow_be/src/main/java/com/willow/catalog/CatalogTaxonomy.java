package com.willow.catalog;

import java.util.Objects;
import java.util.function.Supplier;

/**
 * Static access to the current {@link CatalogConfig} for code that can't take a Spring bean,
 * such as the static {@code ProductDto.from(...)} factories. The data itself lives in the
 * database and is loaded by {@link CatalogConfigService}, which registers itself here at startup.
 */
public final class CatalogTaxonomy {

    private static volatile Supplier<CatalogConfig> source;

    private CatalogTaxonomy() {}

    /** Called by {@link CatalogConfigService}; tests can pass a fixed config. */
    public static void use(Supplier<CatalogConfig> supplier) {
        source = Objects.requireNonNull(supplier);
    }

    public static CatalogConfig config() {
        Supplier<CatalogConfig> s = source;
        if (s == null) throw new IllegalStateException("Catalogue configuration has not been loaded yet");
        return s.get();
    }
}
