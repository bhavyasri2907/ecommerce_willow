import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { tryOnService } from '../../../services/tryOnService.js';
import { useTryOnPolling } from '../hooks/useTryOnPolling.js';
import { ACCEPT_ATTR, preparePhoto } from '../preparePhoto.js';
import { CloseIcon, ExpandIcon, HangerIcon, UploadIcon } from '../TryOnIcons.jsx';

// Bottoms are drawn from the legs' position, so the whole body must be in the photo.
const LOWER_TIP = 'Full length, head to feet, with your legs clearly visible';

const TIPS = [
  'Face the camera, standing straight, arms slightly away from your body',
  'Head to hips in frame (head to knees is even better)',
  'Wear something fitted: a bulky jacket or scarf hides your shape',
  'Good light, a plain background, and just you in the photo',
];

/**
 * The "See it on me" flow for one product: choose a photo -> generating -> result.
 * Closing while it is generating is fine: the try-on keeps going and appears in My Try-ons.
 */
export default function TryOnDialog({ product, onClose }) {
  const [photo, setPhoto] = useState(null); // { file, previewUrl }
  const [photoError, setPhotoError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null); // { message, status }
  const [started, setStarted] = useState(null); // the try-on returned by willow_be
  const inputRef = useRef(null);
  const dialogRef = useRef(null);

  const tryOn = useTryOnPolling(started);
  const step = !tryOn ? 'pick' : !tryOn.finished ? 'running' : tryOn.status === 'SUCCEEDED' ? 'done' : 'failed';

  // Escape closes; page behind doesn't scroll; focus moves into the dialog.
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    dialogRef.current?.focus();
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
    };
  }, [onClose]);

  // Free the preview when the photo changes or the dialog closes.
  useEffect(() => () => photo && URL.revokeObjectURL(photo.previewUrl), [photo]);

  async function choose(file) {
    setPhotoError('');
    setSubmitError(null);
    if (!file) return;
    try {
      setPhoto(await preparePhoto(file));
    } catch (err) {
      setPhotoError(err.message);
    }
  }

  async function submit() {
    if (!photo) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      setStarted(await tryOnService.start(product.id, photo.file));
    } catch (err) {
      setSubmitError({ message: err.message, status: err.status });
    } finally {
      setSubmitting(false);
    }
  }

  function startOver() {
    setStarted(null);
    setSubmitError(null);
  }

  // Rendered on <body> so no product-page layout (sticky columns, transforms) can affect the overlay.
  return createPortal(
    <div className="tryon-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="tryon-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="tryon-title"
        tabIndex={-1}
        ref={dialogRef}
      >
        <header className="tryon-dialog__head">
          <img className="tryon-dialog__thumb" src={product.imageUrl} alt="" />
          <div className="tryon-dialog__heading">
            <p className="tryon-dialog__eyebrow"><HangerIcon size={14} /> Virtual try-on</p>
            <h2 id="tryon-title">See it on me</h2>
            <p className="tryon-dialog__product">{product.name}</p>
          </div>
          <button type="button" className="tryon-dialog__close" onClick={onClose} aria-label="Close">
            <CloseIcon size={20} />
          </button>
        </header>

        {step === 'pick' && (
          <div className="tryon-dialog__body">
            <div className="tryon-pick">
              <label
                className={`tryon-drop ${photo ? 'has-photo' : ''}`}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  choose(e.dataTransfer.files?.[0]);
                }}
              >
                <input
                  ref={inputRef}
                  type="file"
                  accept={ACCEPT_ATTR}
                  className="tryon-drop__input"
                  onChange={(e) => {
                    choose(e.target.files?.[0]);
                    e.target.value = '';
                  }}
                />
                {photo ? (
                  <>
                    <img src={photo.previewUrl} alt="Your photo" className="tryon-drop__preview" />
                    <span className="tryon-drop__change">Change photo</span>
                  </>
                ) : (
                  <span className="tryon-drop__empty">
                    <span className="tryon-drop__icon"><UploadIcon size={24} /></span>
                    <strong>Upload a photo of yourself</strong>
                    <span>JPG, PNG or WebP · drag it here or click to browse</span>
                  </span>
                )}
              </label>

              <div className="tryon-tips">
                <h3>For the best result</h3>
                <ul>
                  {(product.tryOnRegion === 'LOWER' ? [LOWER_TIP, ...TIPS.filter((t) => !t.startsWith('Head to hips'))] : TIPS)
                    .map((t) => <li key={t}>{t}</li>)}
                </ul>
                <p className="tryon-note">
                  Only what this piece covers changes; the rest of your outfit, your face, hands
                  and the background stay exactly as in your photo.
                </p>
                <p className="tryon-note">
                  Your photo is only used to create this image and isn&apos;t saved. AI previews show the look,
                  not the exact fit or length.
                </p>
              </div>
            </div>

            {photoError && <p className="form-alert" role="alert">{photoError}</p>}
            {submitError && (
              <p className="form-alert" role="alert">
                {submitError.message}
                {submitError.status === 409 && <> <Link to="/account/tryons" className="link-btn">View My Try-ons</Link></>}
              </p>
            )}

            <div className="tryon-dialog__actions">
              <button type="button" className="btn btn--ghost" onClick={onClose}>Cancel</button>
              <button type="button" className="btn btn--primary" onClick={submit} disabled={!photo || submitting}>
                {submitting ? 'Uploading…' : 'Create my try-on'}
              </button>
            </div>
          </div>
        )}

        {step === 'running' && (
          <div className="tryon-dialog__body">
            <div className="tryon-running">
              <div className="tryon-running__frame">
                {photo && <img src={photo.previewUrl} alt="" />}
                <span className="tryon-running__shimmer" aria-hidden="true" />
              </div>
              <div className="tryon-running__text" role="status" aria-live="polite">
                <span className="tryon-spinner" aria-hidden="true" />
                <h3>Creating your look…</h3>
                <Elapsed since={tryOn.createdAt} />
                <p>This usually takes under a minute. You can close this window: your try-on will be waiting in{' '}
                  <Link to="/account/tryons" onClick={onClose}>My Try-ons</Link>.</p>
              </div>
            </div>
          </div>
        )}

        {step === 'done' && (
          <div className="tryon-dialog__body">
            <div className="tryon-result">
              <figure>
                {photo && <img src={photo.previewUrl} alt="Your photo" />}
                <figcaption>Your photo</figcaption>
              </figure>
              <figure className="is-result">
                <img src={tryOn.resultUrl} alt={`You wearing ${product.name}`} />
                <figcaption>Wearing {product.name}</figcaption>
              </figure>
            </div>
            <p className="tryon-note">AI preview: colours and details are close to the real piece, but fit and length may differ.</p>
            <div className="tryon-dialog__actions">
              <button type="button" className="btn btn--ghost" onClick={startOver}>Try another photo</button>
              <a className="btn btn--ghost" href={tryOn.resultUrl} target="_blank" rel="noreferrer">
                <ExpandIcon size={15} /> Full size
              </a>
              <Link to="/account/tryons" className="btn btn--primary" onClick={onClose}>My Try-ons</Link>
            </div>
          </div>
        )}

        {step === 'failed' && (
          <div className="tryon-dialog__body">
            <div className="tryon-failed">
              <h3>We couldn&apos;t create this try-on</h3>
              <p>{tryOn.error || 'Something went wrong. Please try again.'}</p>
            </div>
            <div className="tryon-dialog__actions">
              <button type="button" className="btn btn--ghost" onClick={onClose}>Close</button>
              <button type="button" className="btn btn--primary" onClick={startOver}>Try again</button>
            </div>
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}

/** "0:23" since the try-on started, ticking every second. */
function Elapsed({ since }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const secs = Math.max(0, Math.floor((now - new Date(since).getTime()) / 1000));
  return <p className="tryon-running__elapsed">{Math.floor(secs / 60)}:{String(secs % 60).padStart(2, '0')}</p>;
}
