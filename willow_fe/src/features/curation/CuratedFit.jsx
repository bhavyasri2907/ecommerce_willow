import { useCallback, useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext.jsx';
import { fitReviewService } from '../../services/fitReviewService.js';
import { formatPrice } from '../../utils/formatPrice.js';
import { formatOrderDate } from '../orders/orderStatus.js';
import ProductImage from '../products/components/ProductImage.jsx';
import Stars from '../reviews/components/Stars.jsx';
import ReviewForm from '../reviews/components/ReviewForm.jsx';

const REVIEWS_PAGE = 4;

/**
 * The seller's Curated Fit on a product page: an outfit the seller put together around this piece
 * (this piece + each suggested pick), what it costs together, and the fit's own reviews (separate
 * from product reviews), written by shoppers who received every piece, often with a photo of how they
 * styled it. `fit` is the list of suggested products (null = loading).
 */
export default function CuratedFit({ product, fit }) {
  if (fit === null) return null;

  const store = product.storeName;
  const header = (
    <div className="scf__head">
      <span className="scf__avatar" aria-hidden="true">{store.slice(0, 1).toUpperCase()}</span>
      <div className="scf__heading">
        <span className="scf__eyebrow">Seller&apos;s Curated Fit</span>
        <h2 id="scf-title">Curated by {store}</h2>
      </div>
      {fit.length > 0 && (
        <a href="#fit-reviews" className="scf__rating-link">
          <FitRatingBadge productId={product.id} />
        </a>
      )}
    </div>
  );

  if (fit.length === 0) {
    return (
      <section className="scf scf--empty" aria-labelledby="scf-title">
        {header}
        <p className="scf__lead">
          No outfit yet. <Link to={`/store/${product.storeId}`}>Browse {store}</Link>
        </p>
      </section>
    );
  }

  const look = [{ ...product, isThis: true }, ...fit];
  const total = look.reduce((sum, p) => sum + Number(p.price || 0), 0);
  const was = look.reduce((sum, p) => sum + Number(p.originalPrice || p.price || 0), 0);

  return (
    <section className="scf" aria-labelledby="scf-title">
      {header}
      <ol className="scf__outfit" aria-label={`The outfit: ${look.length} pieces`}>
        {look.map((p, i) => (
          <li key={p.id} className="scf__slot">
            {i > 0 && <span className="scf__plus" aria-hidden="true">+</span>}
            <OutfitPiece piece={p} />
          </li>
        ))}
      </ol>

      <div className="scf__total">
        <span>
          Full outfit
          {was > total && <em>Save {formatPrice(was - total)}</em>}
        </span>
        <strong>
          {was > total && <s>{formatPrice(was)}</s>}
          {formatPrice(total)}
        </strong>
      </div>

      <FitReviews productId={product.id} pieces={look} />
    </section>
  );
}

/** One piece of the outfit; the piece on this page is marked and not a link. */
function OutfitPiece({ piece }) {
  const body = (
    <>
      <span className="scf-piece__media">
        <ProductImage product={piece} />
        {piece.isThis && <span className="scf-piece__tag scf-piece__tag--this">This piece</span>}
        {!piece.isThis && piece.stockStatus === 'OUT_OF_STOCK' && <span className="scf-piece__tag">Sold out</span>}
      </span>
      <span className="scf-piece__name">{piece.name}</span>
      <span className="scf-piece__price">
        {formatPrice(piece.price)}
        {piece.discountPercent && <s>{formatPrice(piece.originalPrice)}</s>}
      </span>
    </>
  );
  return piece.isThis ? (
    <div className="scf-piece is-this">{body}</div>
  ) : (
    <Link to={`/product/${piece.id}`} className="scf-piece">{body}</Link>
  );
}

// Shared between the badge in the header and the reviews below, so both stay in step.
const listeners = new Set();
const summaries = new Map();
function publishSummary(productId, summary) {
  summaries.set(productId, summary);
  listeners.forEach((fn) => fn(productId, summary));
}

/** "★ 4.6 · 3 fit reviews" next to the heading; nothing until there are reviews. */
function FitRatingBadge({ productId }) {
  const [summary, setSummary] = useState(summaries.get(productId) ?? null);
  useEffect(() => {
    const fn = (id, s) => id === productId && setSummary(s);
    listeners.add(fn);
    return () => listeners.delete(fn);
  }, [productId]);
  if (!summary?.count) return null;
  return (
    <span className="scf__rating">
      <Stars value={summary.average} size={13} />
      <span>{Number(summary.average).toFixed(1)} · {summary.count} fit review{summary.count === 1 ? '' : 's'}</span>
    </span>
  );
}

/** The fit's reviews and, for a shopper who received every piece, the form to write theirs. */
function FitReviews({ productId, pieces }) {
  const { user } = useAuth();
  const location = useLocation();
  const [data, setData] = useState(null);
  const [items, setItems] = useState([]);
  const [mine, setMine] = useState(null);
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState('');
  const [zoom, setZoom] = useState(null);

  const load = useCallback(
    (page) =>
      fitReviewService
        .forProduct(productId, { page, size: REVIEWS_PAGE })
        .then((res) => {
          setData(res);
          setItems((prev) => (page === 0 ? res.reviews.content : [...prev, ...res.reviews.content]));
          publishSummary(productId, { average: res.average, count: res.count });
        })
        .catch((err) => setError(err.message)),
    [productId]
  );

  useEffect(() => {
    setItems([]);
    load(0);
  }, [load]);

  useEffect(() => {
    setWriting(false);
    setMine(null);
    if (!user) return undefined;
    let active = true;
    fitReviewService
      .status(productId)
      .then((s) => active && setMine(s))
      .catch(() => active && setMine({ canReview: false, missing: [], review: null }));
    return () => {
      active = false;
    };
  }, [productId, user]);

  async function afterOwnChange(review) {
    setMine((prev) => ({ ...prev, canReview: true, missing: [], review }));
    setWriting(false);
    await load(0);
  }

  const count = data?.count ?? 0;
  const page = data?.reviews;
  const hasMore = page && page.page + 1 < page.totalPages;
  const ownId = mine?.review?.id;

  return (
    <div className="fit-rv" id="fit-reviews">
      <div className="fit-rv__head">
        <h3>Reviews of this fit</h3>
        {count > 0 && (
          <span className="fit-rv__score">
            <Stars value={data.average} size={14} />
            <strong>{Number(data.average).toFixed(1)}</strong>
            <span>({count})</span>
          </span>
        )}
      </div>

      {error && <p className="form-alert" role="alert">{error}</p>}

      {writing ? (
        <div className="fit-rv__form">
          <ReviewForm
            initial={mine?.review}
            onCancel={() => setWriting(false)}
            onUploadPhoto={fitReviewService.uploadPhoto}
            copy={{
              commentPlaceholder: 'How did the pieces work together? Where did you wear the look?',
              photoLabel: 'Photo of your look',
              photoButton: 'Add a photo of you wearing it',
            }}
            onSubmit={async (values) => afterOwnChange(await fitReviewService.save(productId, values))}
            onDelete={mine?.review ? async () => {
              await fitReviewService.remove(productId);
              await afterOwnChange(null);
            } : undefined}
          />
        </div>
      ) : (
        <WriteLine user={user} mine={mine} pieces={pieces} onWrite={() => setWriting(true)} from={location.pathname} />
      )}

      {items.length > 0 && (
        <ul className="fit-rv__list">
          {items.map((r) => (
            <li key={r.id} className="fit-rv__item">
              {r.photoUrl && (
                <button type="button" className="fit-rv__photo" onClick={() => setZoom(r.photoUrl)} aria-label="View photo">
                  <img src={r.photoUrl} alt={`${r.authorName} wearing the look`} loading="lazy" />
                </button>
              )}
              <div className="fit-rv__body">
                <div className="fit-rv__top">
                  <Stars value={r.rating} size={13} />
                  {r.title && <strong>{r.title}</strong>}
                </div>
                {r.comment && <p className="fit-rv__text">{r.comment}</p>}
                <p className="fit-rv__meta">
                  {r.id === ownId ? 'You' : r.authorName} · <span className="fit-rv__verified">✓ Full fit buyer</span> · {formatOrderDate(r.createdAt)}
                  {r.edited ? ' · edited' : ''}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
      {data && count === 0 && !writing && (
        <p className="fit-rv__none">No reviews yet.</p>
      )}
      {hasMore && (
        <button type="button" className="scf__more" onClick={() => load(page.page + 1)}>
          Show more reviews
        </button>
      )}

      {zoom && (
        <div className="fit-rv__zoom" onClick={() => setZoom(null)} role="dialog" aria-label="Photo">
          <img src={zoom} alt="" />
        </div>
      )}
    </div>
  );
}

/** Sign in / write / edit, or a checklist of the pieces still needed before the shopper can review. */
function WriteLine({ user, mine, pieces, onWrite, from }) {
  if (!user) {
    return (
      <p className="fit-rv__cta">
        Bought the full fit? <Link to="/login" state={{ from: `${from}#fit-reviews` }}>Sign in to review</Link>
      </p>
    );
  }
  if (!mine) return null;
  if (mine.review) {
    return (
      <p className="fit-rv__cta">
        You rated this fit {mine.review.rating}/5 ·{' '}
        <button type="button" className="link-btn" onClick={onWrite}>Edit</button>
      </p>
    );
  }
  if (mine.canReview) {
    return (
      <div className="fit-rv__cta fit-rv__cta--ready">
        <span>You have the full fit.</span>
        <button type="button" className="btn btn--primary" onClick={onWrite}>Review this fit</button>
      </div>
    );
  }
  const missing = new Set(mine.missing ?? []);
  const have = pieces.filter((p) => !missing.has(p.name)).length;
  return (
    <div className="fit-rv__progress">
      <span className="fit-rv__progress-label">Review unlocks with the full fit · {have}/{pieces.length}</span>
      <ul className="fit-rv__checklist">
        {pieces.map((p) => {
          const got = !missing.has(p.name);
          return (
            <li key={p.id} className={got ? 'is-done' : ''} title={got ? 'Received' : 'Not received yet'}>
              <span className="fit-rv__check" aria-hidden="true">{got ? '✓' : ''}</span>
              <span className="fit-rv__piece">{p.name}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
