import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { tryOnService } from '../../../services/tryOnService.js';
import { useTryOnPolling } from '../../tryon/hooks/useTryOnPolling.js';
import { ExpandIcon, HangerIcon } from '../../tryon/TryOnIcons.jsx';
import { formatOrderDate } from '../../orders/orderStatus.js';

/** My Account > My Try-ons: every "See it on me" image the shopper has created, newest first. */
export default function MyTryOns() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState('');

  const reload = useCallback(
    () => tryOnService.mine().then(setItems).catch((err) => setError(err.message)),
    []
  );

  useEffect(() => {
    reload();
  }, [reload]);

  const update = useCallback((next) => setItems((list) => list?.map((t) => (t.id === next.id ? next : t))), []);
  const removed = useCallback((id) => setItems((list) => list?.filter((t) => t.id !== id)), []);

  const loading = items === null && !error;

  return (
    <section className="account-section">
      <header className="account-section__header">
        <p className="account-hero__eyebrow">My Account</p>
        <h1 className="account-section__title">My Try-ons</h1>
        <p className="account-section__intro">
          Pieces you&apos;ve previewed on yourself with &ldquo;See it on me&rdquo;. Only you can see these.
        </p>
      </header>

      {error && (
        <p className="form-alert" role="alert">
          {error}{' '}
          <button type="button" className="link-btn" onClick={() => { setError(''); reload(); }}>Try again</button>
        </p>
      )}
      {loading && <p className="state-msg">Loading your try-ons…</p>}

      {items?.length === 0 && (
        <div className="account-empty">
          <span className="quick-link__icon quick-link__icon--rose"><HangerIcon size={26} /></span>
          <h2 className="account-empty__title">No try-ons yet</h2>
          <p className="account-empty__text">
            Open a top you like and tap &ldquo;See it on me&rdquo; to preview it on a photo of yourself.
          </p>
          <Link to="/all" className="account-empty__action">Browse products</Link>
        </div>
      )}

      {items?.length > 0 && (
        <ul className="tryon-grid">
          {items.map((t) => (
            <TryOnCard key={t.id} item={t} onChange={update} onRemoved={removed} />
          ))}
        </ul>
      )}
    </section>
  );
}

function TryOnCard({ item, onChange, onRemoved }) {
  const tryOn = useTryOnPolling(item, onChange); // keeps unfinished ones updating
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');
  const { product } = tryOn;

  async function remove() {
    setDeleting(true);
    setDeleteError('');
    try {
      await tryOnService.remove(tryOn.id);
      onRemoved(tryOn.id);
    } catch (err) {
      setDeleteError(err.message);
      setDeleting(false);
    }
  }

  return (
    <li className="tryon-card">
      <div className="tryon-card__media">
        {tryOn.status === 'SUCCEEDED' ? (
          <a href={tryOn.resultUrl} target="_blank" rel="noreferrer" aria-label={`Open full size: ${product.name}`}>
            <img src={tryOn.resultUrl} alt={`You wearing ${product.name}`} loading="lazy" />
            <span className="tryon-card__zoom" aria-hidden="true"><ExpandIcon size={15} /></span>
          </a>
        ) : tryOn.status === 'FAILED' ? (
          <div className="tryon-card__state tryon-card__state--failed">
            <strong>Couldn&apos;t create this one</strong>
            <span>{tryOn.error}</span>
            <Link to={`/product/${product.id}`} className="link-btn">Try again</Link>
          </div>
        ) : (
          <div className="tryon-card__state" role="status">
            <span className="tryon-spinner" aria-hidden="true" />
            <strong>Creating your look…</strong>
            <span>Usually under a minute</span>
          </div>
        )}
      </div>

      <div className="tryon-card__info">
        <Link to={`/product/${product.id}`} className="tryon-card__product" title={product.name}>
          <img src={product.imageUrl} alt="" className="tryon-card__thumb" loading="lazy" />
          <span>
            <strong>{product.name}</strong>
            <span>{formatOrderDate(tryOn.createdAt)}</span>
          </span>
        </Link>

        {confirming ? (
          <div className="tryon-card__confirm">
            <span>Delete this?</span>
            <button type="button" className="link-btn link-btn--danger" onClick={remove} disabled={deleting}>
              {deleting ? 'Deleting…' : 'Delete'}
            </button>
            <button type="button" className="link-btn" onClick={() => setConfirming(false)} disabled={deleting}>Keep</button>
          </div>
        ) : (
          <div className="tryon-card__actions">
            <Link to={`/product/${product.id}`} className="link-btn">Shop this piece</Link>
            <button type="button" className="link-btn link-btn--danger" onClick={() => setConfirming(true)}>Delete</button>
          </div>
        )}
        {deleteError && <p className="form-alert" role="alert">{deleteError}</p>}
      </div>
    </li>
  );
}
