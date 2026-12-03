import { useState } from 'react';
import { NavLink, Link, useNavigate } from 'react-router-dom';
import { useCart } from '../../context/CartContext.jsx';
import { useAuth } from '../../context/AuthContext.jsx';
import WillowLogo from './WillowLogo.jsx';
import AnnouncementBar from './AnnouncementBar.jsx';
import { useTaxonomy } from '../../features/products/useTaxonomy.js';
import {
  SearchIcon,
  UserIcon,
  HeartIcon,
  ShoppingCartIcon,
  MenuIcon,
  CloseIcon,
} from '../../assets/icons/NavIcons.jsx';

const HOME = { name: 'HOME', path: '/' };

/**
 * Menu items: Home, then every collection with a menu position (storefront_collections.nav_order
 * in the database), in that order. Gender collections get the category menu.
 */
function navItems(collections) {
  return [
    HOME,
    ...collections
      .filter((c) => c.navOrder != null)
      .sort((a, b) => a.navOrder - b.navOrder)
      .map((c) => ({
        name: c.title.toUpperCase(),
        path: `/${c.slug}`,
        isSale: c.highlight,
        gender: c.rule === 'GENDER' ? c.ruleValue : null,
      })),
  ];
}

const ICON_SIZE = 24;

/**
 * Hover / focus panel under MEN and WOMEN, aligned to that menu item: the gender's categories
 * with their subcategories in flowing columns, then the categories without subcategories
 * (e.g. Footwear, Bags) as one short list.
 */
function MegaMenu({ path, categories }) {
  if (!categories.length) return null;
  const link = (category, sub) =>
    `${path}?category=${encodeURIComponent(category)}${sub ? `&sub=${encodeURIComponent(sub)}` : ''}`;
  const withSubs = categories.filter((c) => c.subcategories.length);
  const plain = categories.filter((c) => !c.subcategories.length);
  return (
    <div className="mega-menu" role="menu">
      <div className="mega-menu__cols">
        {withSubs.map((c) => (
          <div key={c.key} className="mega-menu__col">
            <Link to={link(c.key)} className="mega-menu__heading" role="menuitem">{c.label}</Link>
            {c.subcategories.map((s) => (
              <Link key={s.key} to={link(c.key, s.key)} className="mega-menu__link" role="menuitem">
                {s.label}
              </Link>
            ))}
          </div>
        ))}
        {plain.length > 0 && (
          <div className="mega-menu__col">
            <span className="mega-menu__heading mega-menu__heading--muted">More</span>
            {plain.map((c) => (
              <Link key={c.key} to={link(c.key)} className="mega-menu__link" role="menuitem">{c.label}</Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/** Count bubble on a navbar icon. Hidden at zero; large counts collapse to 99+. */
function CountBadge({ count }) {
  if (!count) return null;
  return <span className="icon-badge">{count > 99 ? '99+' : count}</span>;
}

export default function Navbar() {
  const { count, wishlistCount } = useCart();
  const { user } = useAuth();
  const accountLabel = user ? 'My Account' : 'Sign in';
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const navigate = useNavigate();
  const { categoriesFor, collections } = useTaxonomy();
  const NAV_CATEGORIES = navItems(collections);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (searchQuery.trim()) {
      navigate(`/?search=${encodeURIComponent(searchQuery)}`);
      setSearchOpen(false);
    }
  };

  return (
    <header className="willow-header-container">
      <AnnouncementBar />
      {/* Main Navbar */}
      <nav className="willow-navbar">
        {/* Mobile Hamburger Button */}
        <button
          type="button"
          className="mobile-menu-btn"
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          aria-label="Toggle Navigation Menu"
        >
          {mobileMenuOpen ? <CloseIcon size={24} /> : <MenuIcon size={24} />}
        </button>

        {/* Left: Category Navigation Links (Desktop) */}
        <div className="nav-links-left">
          {NAV_CATEGORIES.map((cat) => {
            const link = (
              <NavLink
                key={cat.name}
                to={cat.path}
                end={cat.path === '/'}
                className={({ isActive }) =>
                  `nav-item ${cat.isSale ? 'sale' : ''} ${isActive ? 'active' : ''}`
                }
              >
                {cat.name}
              </NavLink>
            );
            if (!cat.gender) return link;
            return (
              <div key={cat.name} className="nav-item-wrap has-mega">
                {link}
                <MegaMenu path={cat.path} categories={categoriesFor(cat.gender)} />
              </div>
            );
          })}
        </div>

        {/* Center: Willow Brand Logo */}
        <div className="nav-logo-center">
          <Link to="/" aria-label="Willow Homepage" className="logo-link">
            <WillowLogo height={78} color="#2C181E" />
          </Link>
        </div>

        {/* Right: Utility Icons */}
        <div className="nav-icons-right">
          {/* Search Action */}
          <button
            type="button"
            className="icon-action-btn"
            onClick={() => setSearchOpen(!searchOpen)}
            title="Search"
            aria-label="Search items"
          >
            <SearchIcon size={ICON_SIZE} />
          </button>

          {/* User Account Action */}
          <button
            type="button"
            className="icon-action-btn desktop-only"
            onClick={() => navigate(user ? '/account' : '/login')}
            title={accountLabel}
            aria-label={accountLabel}
          >
            <UserIcon size={ICON_SIZE} />
          </button>

          {/* Wishlist Action */}
          <button
            type="button"
            className="icon-action-btn desktop-only badge-btn"
            onClick={() => navigate('/wishlist')}
            title="Wishlist"
            aria-label={`Wishlist, ${wishlistCount} item${wishlistCount === 1 ? '' : 's'}`}
          >
            <HeartIcon size={ICON_SIZE} />
            <CountBadge count={wishlistCount} />
          </button>

          {/* Shopping Bag / Cart Action */}
          <button
            type="button"
            className="icon-action-btn bag-action-btn badge-btn"
            onClick={() => navigate('/cart')}
            title="Shopping Bag"
            aria-label={`Shopping bag, ${count} item${count === 1 ? '' : 's'}`}
          >
            <ShoppingCartIcon size={ICON_SIZE} />
            <CountBadge count={count} />
          </button>
        </div>
      </nav>

      {/* Expandable Search Overlay */}
      {searchOpen && (
        <div className="search-bar-overlay">
          <form onSubmit={handleSearchSubmit} className="search-form">
            <SearchIcon size={18} color="#2C181E" className="search-form-icon" />
            <input
              type="text"
              placeholder="Search dresses, bags, accessories, shoes..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              autoFocus
              className="search-input"
            />
            <button
              type="button"
              className="search-close-btn"
              onClick={() => setSearchOpen(false)}
            >
              <CloseIcon size={18} />
            </button>
          </form>
        </div>
      )}

      {/* Mobile Drawer Menu */}
      {mobileMenuOpen && (
        <div className="mobile-menu-drawer">
          <div className="mobile-drawer-content">
            <div className="mobile-categories">
              {NAV_CATEGORIES.map((cat) => (
                <NavLink
                  key={cat.name}
                  to={cat.path}
                  end={cat.path === '/'}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    `mobile-nav-item ${cat.isSale ? 'sale' : ''} ${isActive ? 'active' : ''}`
                  }
                >
                  {cat.name}
                </NavLink>
              ))}
            </div>

            <div className="mobile-footer-actions">
              <Link to={user ? '/account' : '/login'} className="mobile-action-link" onClick={() => setMobileMenuOpen(false)}>
                <UserIcon size={20} /> {accountLabel}
              </Link>
              <Link to="/wishlist" className="mobile-action-link" onClick={() => setMobileMenuOpen(false)}>
                <HeartIcon size={20} /> Wishlist{wishlistCount > 0 ? ` (${wishlistCount})` : ''}
              </Link>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
