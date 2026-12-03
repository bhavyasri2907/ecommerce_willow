import { useState } from 'react';
import StarInput from './StarInput.jsx';

const TITLE_MAX = 120;
const COMMENT_MAX = 1000;

const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const PHOTO_MAX_BYTES = 5 * 1024 * 1024;

/**
 * Write or edit a review. `onSubmit({ rating, title, comment, photoUrl })` must return a promise; a
 * rejected one shows its message (and any field messages from the API). `onDelete` adds a Delete button
 * when given. `onUploadPhoto(file) -> Promise<{ url }>` adds an optional photo field; `copy` overrides
 * the field labels and placeholders.
 */
export default function ReviewForm({ initial, onSubmit, onCancel, onDelete, onUploadPhoto, copy = {} }) {
  const [rating, setRating] = useState(initial?.rating ?? 0);
  const [title, setTitle] = useState(initial?.title ?? '');
  const [comment, setComment] = useState(initial?.comment ?? '');
  const [photoUrl, setPhotoUrl] = useState(initial?.photoUrl ?? '');
  const [uploading, setUploading] = useState(false);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);

  async function run(action) {
    setBusy(true);
    setFormError('');
    try {
      await action();
    } catch (err) {
      setErrors(err.fields ?? {});
      setFormError(err.message);
      setBusy(false);
    }
  }

  function submit(e) {
    e.preventDefault();
    if (!rating) {
      setErrors({ rating: 'Choose a star rating' });
      return;
    }
    run(() => onSubmit({ rating, title: title.trim(), comment: comment.trim(), ...(onUploadPhoto ? { photoUrl } : {}) }));
  }

  async function pickPhoto(file) {
    if (!file) return;
    if (!PHOTO_TYPES.includes(file.type) || file.size > PHOTO_MAX_BYTES) {
      setErrors((prev) => ({ ...prev, photoUrl: 'Use a JPG, PNG or WebP photo up to 5 MB.' }));
      return;
    }
    setUploading(true);
    setErrors((prev) => ({ ...prev, photoUrl: undefined }));
    try {
      const { url } = await onUploadPhoto(file);
      setPhotoUrl(url);
    } catch (err) {
      setErrors((prev) => ({ ...prev, photoUrl: err.message }));
    } finally {
      setUploading(false);
    }
  }

  function remove() {
    if (!window.confirm('Delete your review? This cannot be undone.')) return;
    run(onDelete);
  }

  return (
    <form className="rv-form" onSubmit={submit} noValidate>
      {formError && <p className="form-alert" role="alert">{formError}</p>}

      <div className="rv-form__row">
        <span className="addr-field__label">Overall rating</span>
        <StarInput
          value={rating}
          invalid={!!errors.rating}
          onChange={(n) => {
            setRating(n);
            setErrors((prev) => ({ ...prev, rating: undefined }));
          }}
        />
        {errors.rating && <span className="addr-field__error">{errors.rating}</span>}
      </div>

      <label className={`addr-field ${errors.title ? 'has-error' : ''}`}>
        <span className="addr-field__label">Headline <em className="rv-form__optional">(optional)</em></span>
        <input
          value={title}
          maxLength={TITLE_MAX}
          placeholder="Sum it up in a few words"
          onChange={(e) => setTitle(e.target.value)}
        />
        {errors.title && <span className="addr-field__error">{errors.title}</span>}
      </label>

      <label className={`addr-field ${errors.comment ? 'has-error' : ''}`}>
        <span className="addr-field__label">Your review <em className="rv-form__optional">(optional)</em></span>
        <textarea
          className="rv-form__text"
          rows={4}
          maxLength={COMMENT_MAX}
          placeholder={copy.commentPlaceholder ?? 'How was the fit, fabric and quality? Would you recommend it?'}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <span className="rv-form__count">{comment.length}/{COMMENT_MAX}</span>
        {errors.comment && <span className="addr-field__error">{errors.comment}</span>}
      </label>

      {onUploadPhoto && (
        <div className={`addr-field ${errors.photoUrl ? 'has-error' : ''}`}>
          <span className="addr-field__label">
            {copy.photoLabel ?? 'Add a photo'} <em className="rv-form__optional">(optional)</em>
          </span>
          {photoUrl ? (
            <div className="rv-form__photo">
              <img src={photoUrl} alt="Your photo" />
              <button type="button" className="link-btn" onClick={() => setPhotoUrl('')} disabled={busy}>Remove</button>
            </div>
          ) : (
            <label className="rv-form__photo-pick">
              <input
                type="file"
                accept={PHOTO_TYPES.join(',')}
                hidden
                disabled={uploading || busy}
                onChange={(e) => {
                  pickPhoto(e.target.files?.[0]);
                  e.target.value = '';
                }}
              />
              {uploading ? 'Uploading…' : (copy.photoButton ?? 'Choose a photo')}
            </label>
          )}
          {errors.photoUrl && <span className="addr-field__error">{errors.photoUrl}</span>}
        </div>
      )}

      <div className="addr-form__actions rv-form__actions">
        {onDelete && (
          <button type="button" className="link-btn link-btn--danger rv-form__delete" onClick={remove} disabled={busy}>
            Delete review
          </button>
        )}
        {onCancel && <button type="button" className="btn btn--ghost" onClick={onCancel} disabled={busy}>Cancel</button>}
        <button type="submit" className="btn btn--primary" disabled={busy || uploading}>
          {busy ? 'Saving…' : initial ? 'Update review' : 'Post review'}
        </button>
      </div>
    </form>
  );
}
