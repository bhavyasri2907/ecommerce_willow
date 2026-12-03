import { Link, useParams } from 'react-router-dom';
import Products from './Products.jsx';
import { useTaxonomy } from '../features/products/useTaxonomy.js';

/**
 * /:slug - a collection page from the database (storefront_collections). New pages added
 * there work without a deploy; an unknown slug shows "not found".
 */
export default function CollectionPage() {
  const { slug } = useParams();
  const { ready, failed, collection } = useTaxonomy();
  const page = collection(slug);

  if (page) return <Products key={page.slug} collection={page} />;
  if (!ready && !failed) return <p className="state-msg">Loading…</p>;
  return (
    <div className="category-page-container">
      <div className="empty-category-box">
        <h3>{failed ? "We couldn't load this page." : 'This page doesn’t exist.'}</h3>
        <p>{failed ? 'Please check your connection and try again.' : 'It may have moved or been retired.'}</p>
        <Link to="/" className="reset-filter-btn">Back to home</Link>
      </div>
    </div>
  );
}
