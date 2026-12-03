import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { productService } from '../services/productService.js';
import ProductCard from '../features/products/components/ProductCard.jsx';
import { filtersForCollection, itemsForCollection } from '../features/products/categoryFilters.js';
import { useTaxonomy } from '../features/products/useTaxonomy.js';
import { formatPrice } from '../utils/formatPrice.js';

const SORTS = [
  { value: 'newest', label: 'Newest' },
  { value: 'price-low', label: 'Price: Low to High' },
  { value: 'price-high', label: 'Price: High to Low' },
  { value: 'discount', label: 'Biggest discount' },
];

/**
 * A collection page (Men, Women, Bags, Sale, ...) laid out like a standard storefront listing:
 * breadcrumb and title, a filter sidebar (category and its types, price, size, on sale) and the
 * product grid with sort and removable filter tags. `collection` is the page's row from the
 * database (storefront_collections); it decides which products show and which category list the
 * sidebar offers. Every filter lives in the URL, so links, back/forward and sharing all work.
 */
/** Height of the site's sticky header, kept up to date, so the filter sidebar can pin just below it. */
function useHeaderHeight() {
  const [height, setHeight] = useState(0);
  useEffect(() => {
    const header = document.querySelector('.willow-header-container');
    if (!header) return undefined;
    const measure = () => setHeight(header.offsetHeight);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(header);
    return () => observer.disconnect();
  }, []);
  return height;
}

export default function Products({ collection }) {
  const { slug, title } = collection;
  const [products, setProducts] = useState([]);
  const [status, setStatus] = useState('loading');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [params, setParams] = useSearchParams();
  const config = useTaxonomy();
  const headerHeight = useHeaderHeight();

  // ---- filters from the URL
  const category = params.get('category') || '';
  const sub = params.get('sub') || '';
  const sizes = useMemo(() => (params.get('size') || '').split(',').filter(Boolean), [params]);
  const minPrice = params.get('min') ? Number(params.get('min')) : null;
  const maxPrice = params.get('max') ? Number(params.get('max')) : null;
  const saleOnly = params.get('sale') === '1';
  const sort = params.get('sort') || 'newest';

  function update(changes) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) => {
      if (value === null || value === undefined || value === '' || (Array.isArray(value) && !value.length)) next.delete(key);
      else next.set(key, Array.isArray(value) ? value.join(',') : String(value));
    });
    setParams(next, { replace: true });
  }

  const clearAll = () => setParams(sort !== 'newest' ? { sort } : {}, { replace: true });

  useEffect(() => {
    let cancelled = false;
    setStatus('loading');
    window.scrollTo(0, 0);
    productService
      .listProducts()
      .then((data) => {
        if (cancelled) return;
        setProducts(itemsForCollection(collection, data));
        setStatus('ready');
      })
      .catch(() => !cancelled && setStatus('error'));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the slug identifies the collection
  }, [slug]);

  // ---- category options (from the database via the collection's filter type)
  const categoryOptions = filtersForCollection(collection, config).filter((f) => f.id !== 'all');
  const activeCategory = categoryOptions.find((c) => c.id === category) ?? null;
  const subOptions = activeCategory?.subcategories ?? [];
  const activeSub = subOptions.find((s) => s.key === sub) ?? null;

  // ---- facets: each list is counted with every other active filter applied
  const passesPrice = (p) => (minPrice == null || p.price >= minPrice) && (maxPrice == null || p.price <= maxPrice);
  const passesSize = (p) => !sizes.length || (p.sizes ?? []).some((s) => sizes.includes(s));
  const passesSale = (p) => !saleOnly || Boolean(p.discountPercent);
  const passesCategory = (p) => !activeCategory || activeCategory.match(p);
  const passesSub = (p) => !activeSub || p.subcategory === activeSub.key;

  const forCategoryCounts = products.filter((p) => passesPrice(p) && passesSize(p) && passesSale(p));
  const inCategory = forCategoryCounts.filter(passesCategory);
  const visible = inCategory.filter(passesSub);

  // Size options: every size on the products in view, in the order the groups list them.
  const sizeOrder = useMemo(() => config.groups.flatMap((g) => g.sizePresets ?? []), [config.groups]);
  const sizeOptions = useMemo(() => {
    const scope = products.filter((p) => passesCategory(p) && passesSub(p));
    const all = [...new Set(scope.flatMap((p) => p.sizes ?? []))];
    const rank = (s) => (sizeOrder.indexOf(s) === -1 ? 1000 : sizeOrder.indexOf(s));
    return all.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b, undefined, { numeric: true }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [products, category, sub, sizeOrder]);

  const priceBounds = products.length
    ? [Math.min(...products.map((p) => p.price)), Math.max(...products.map((p) => p.price))]
    : null;

  const sorted = [...visible];
  if (sort === 'price-low') sorted.sort((a, b) => a.price - b.price);
  if (sort === 'price-high') sorted.sort((a, b) => b.price - a.price);
  if (sort === 'discount') sorted.sort((a, b) => (b.discountPercent ?? 0) - (a.discountPercent ?? 0));

  // ---- removable tags for what's applied
  const tags = [
    activeCategory && { key: 'category', label: activeCategory.label, clear: () => update({ category: null, sub: null }) },
    activeSub && { key: 'sub', label: activeSub.label, clear: () => update({ sub: null }) },
    ...sizes.map((s) => ({ key: `size-${s}`, label: `Size ${s}`, clear: () => update({ size: sizes.filter((x) => x !== s) }) })),
    (minPrice != null || maxPrice != null) && {
      key: 'price',
      label: `${minPrice != null ? formatPrice(minPrice) : 'Any'} – ${maxPrice != null ? formatPrice(maxPrice) : 'Any'}`,
      clear: () => update({ min: null, max: null }),
    },
    saleOnly && { key: 'sale', label: 'On sale', clear: () => update({ sale: null }) },
  ].filter(Boolean);

  const heading = activeSub?.label ?? activeCategory?.label ?? title;
  const crumbs = [
    { label: 'Home', to: '/' },
    { label: title, to: `/${slug}` },
    activeCategory && { label: activeCategory.label, to: `/${slug}?category=${activeCategory.id}` },
    activeSub && { label: activeSub.label },
  ].filter(Boolean);

  return (
    <div className="plp" style={{ '--plp-sticky-top': `${headerHeight + 20}px` }}>
      <nav className="plp-crumbs" aria-label="Breadcrumb">
        {crumbs.map((c, i) => (
          <span key={c.label}>
            {i > 0 && <span className="plp-crumbs__sep" aria-hidden="true">/</span>}
            {c.to && i < crumbs.length - 1 ? <Link to={c.to}>{c.label}</Link> : <span aria-current="page">{c.label}</span>}
          </span>
        ))}
      </nav>

      <header className="plp-head">
        <h1>{heading}</h1>
        {status === 'ready' && <span className="plp-head__count">{sorted.length} item{sorted.length === 1 ? '' : 's'}</span>}
      </header>

      <div className="plp-layout">
        {drawerOpen && <div className="plp-scrim" onClick={() => setDrawerOpen(false)} aria-hidden="true" />}

        <aside className={`plp-filters ${drawerOpen ? 'is-open' : ''}`} aria-label="Filters">
          <div className="plp-filters__head">
            <h2>Filters</h2>
            {tags.length > 0 && <button type="button" className="plp-link" onClick={clearAll}>Clear all</button>}
            <button type="button" className="plp-filters__close" onClick={() => setDrawerOpen(false)} aria-label="Close filters">×</button>
          </div>

          {categoryOptions.length > 0 && (
            <section className="plp-facet">
              <h3>Category</h3>
              <ul className="plp-facet__list">
                <li>
                  <button type="button" className={`plp-option ${!activeCategory ? 'is-on' : ''}`} onClick={() => update({ category: null, sub: null })}>
                    <span>All {title}</span>
                    <span className="plp-option__count">{forCategoryCounts.length}</span>
                  </button>
                </li>
                {categoryOptions.map((c) => {
                  const count = forCategoryCounts.filter(c.match).length;
                  const on = activeCategory?.id === c.id;
                  if (!count && !on) return null; // only categories that have something to show
                  return (
                    <li key={c.id}>
                      <button type="button" className={`plp-option ${on ? 'is-on' : ''}`} onClick={() => update({ category: c.id, sub: null })}>
                        <span>{c.label}</span>
                        <span className="plp-option__count">{count}</span>
                      </button>
                      {on && subOptions.length > 0 && (
                        <ul className="plp-facet__sublist">
                          {subOptions.map((s) => {
                            const subCount = inCategory.filter((p) => p.subcategory === s.key).length;
                            const subOn = activeSub?.key === s.key;
                            if (!subCount && !subOn) return null;
                            return (
                              <li key={s.key}>
                                <button
                                  type="button"
                                  className={`plp-option plp-option--sub ${subOn ? 'is-on' : ''}`}
                                  onClick={() => update({ sub: subOn ? null : s.key })}
                                >
                                  <span>{s.label}</span>
                                  <span className="plp-option__count">{subCount}</span>
                                </button>
                              </li>
                            );
                          })}
                        </ul>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          {priceBounds && (
            <PriceFacet
              key={`${minPrice}-${maxPrice}`}
              min={minPrice}
              max={maxPrice}
              bounds={priceBounds}
              onApply={(lo, hi) => update({ min: lo, max: hi })}
            />
          )}

          {sizeOptions.length > 0 && (
            <section className="plp-facet">
              <h3>Size</h3>
              <div className="plp-sizes">
                {sizeOptions.map((s) => {
                  const on = sizes.includes(s);
                  return (
                    <button
                      key={s}
                      type="button"
                      className={`plp-size ${on ? 'is-on' : ''}`}
                      aria-pressed={on}
                      onClick={() => update({ size: on ? sizes.filter((x) => x !== s) : [...sizes, s] })}
                    >
                      {s}
                    </button>
                  );
                })}
              </div>
            </section>
          )}

          <section className="plp-facet">
            <h3>Offers</h3>
            <label className="plp-check">
              <input type="checkbox" checked={saleOnly} onChange={(e) => update({ sale: e.target.checked ? '1' : null })} />
              <span>On sale</span>
            </label>
          </section>

          <button type="button" className="plp-filters__done" onClick={() => setDrawerOpen(false)}>
            Show {sorted.length} item{sorted.length === 1 ? '' : 's'}
          </button>
        </aside>

        <div className="plp-main">
          <div className="plp-toolbar">
            <button type="button" className="plp-filter-btn" onClick={() => setDrawerOpen(true)}>
              Filters{tags.length ? ` (${tags.length})` : ''}
            </button>
            <div className="plp-tags">
              {tags.map((t) => (
                <button key={t.key} type="button" className="plp-tag" onClick={t.clear} aria-label={`Remove ${t.label}`}>
                  {t.label} <span aria-hidden="true">×</span>
                </button>
              ))}
            </div>
            <label className="plp-sort">
              <span>Sort by</span>
              <select value={sort} onChange={(e) => update({ sort: e.target.value === 'newest' ? null : e.target.value })}>
                {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
            </label>
          </div>

          {status === 'error' && <p className="state-msg">Couldn't load this collection. Please check your connection and try again.</p>}
          {status === 'loading' && <p className="state-msg">Loading {title}…</p>}

          {status === 'ready' && sorted.length === 0 && (
            <div className="plp-empty">
              <h3>No products match these filters</h3>
              <p>{tags.length ? 'Try removing a filter.' : 'New pieces are added often. Check back soon.'}</p>
              {tags.length > 0 && <button type="button" className="plp-empty__btn" onClick={clearAll}>Clear all filters</button>}
            </div>
          )}

          {status === 'ready' && sorted.length > 0 && (
            <div className="grid plp-grid">
              {sorted.map((p) => <ProductCard key={p.id} product={p} />)}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/** Price range: two number boxes, applied together. */
function PriceFacet({ min, max, bounds, onApply }) {
  const [lo, setLo] = useState(min ?? '');
  const [hi, setHi] = useState(max ?? '');
  const apply = (e) => {
    e.preventDefault();
    const a = lo === '' ? null : Math.max(0, Number(lo));
    const b = hi === '' ? null : Math.max(0, Number(hi));
    onApply(a != null && b != null && a > b ? b : a, a != null && b != null && a > b ? a : b);
  };
  return (
    <section className="plp-facet">
      <h3>Price</h3>
      <form className="plp-price" onSubmit={apply}>
        <label className="plp-price__box">
          <span aria-hidden="true">₹</span>
          <input type="number" min="0" inputMode="numeric" placeholder="Min" value={lo}
            onChange={(e) => setLo(e.target.value)} aria-label="Minimum price" />
        </label>
        <span className="plp-price__dash" aria-hidden="true">–</span>
        <label className="plp-price__box">
          <span aria-hidden="true">₹</span>
          <input type="number" min="0" inputMode="numeric" placeholder="Max" value={hi}
            onChange={(e) => setHi(e.target.value)} aria-label="Maximum price" />
        </label>
        <button type="submit">Go</button>
      </form>
      <p className="plp-price__range">
        {formatPrice(Math.floor(bounds[0]))} – {formatPrice(Math.ceil(bounds[1]))} in this collection
      </p>
    </section>
  );
}
