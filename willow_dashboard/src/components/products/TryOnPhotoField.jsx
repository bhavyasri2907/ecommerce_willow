import { useRef, useState } from 'react';
import { ImagePlus, Loader2, Trash2 } from 'lucide-react';
import { productService } from '../../services/productService.js';
import { MAX_PHOTO_BYTES, PHOTO_TYPES } from '../../constants/productOptions.js';

const TIPS = [
  'Only the garment: no model, mannequin or hanger',
  'Front view, laid flat or on a ghost mannequin, sleeves visible',
  'Plain white or light background, garment filling most of the photo',
];

/**
 * One optional photo used only by virtual try-on (not shown in the gallery).
 * A clean garment-only shot keeps the try-on's sleeves, neckline and length true to the product;
 * without one, try-on falls back to the cover photo.
 */
export default function TryOnPhotoField({ value, onChange, error }) {
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [problem, setProblem] = useState('');

  async function upload(file) {
    setProblem('');
    if (!file) return;
    if (!PHOTO_TYPES.includes(file.type) || file.size > MAX_PHOTO_BYTES) {
      setProblem('The photo must be JPG, PNG or WebP, up to 5 MB.');
      return;
    }
    setUploading(true);
    try {
      const { url } = await productService.uploadImage(file);
      onChange(url);
    } catch (err) {
      setProblem(err.message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="uploader">
      <div className="uploader__grid">
        {value ? (
          <figure className="uploader__tile">
            <img src={value} alt="Try-on photo" />
            <div className="uploader__actions">
              <button type="button" onClick={() => onChange('')} aria-label="Remove try-on photo">
                <Trash2 size={14} />
              </button>
            </div>
          </figure>
        ) : (
          <button
            type="button"
            className="uploader__drop"
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              upload(e.dataTransfer.files?.[0]);
            }}
            disabled={uploading}
          >
            {uploading ? <Loader2 size={20} className="spin" aria-hidden /> : <ImagePlus size={20} aria-hidden />}
            <strong>{uploading ? 'Uploading…' : 'Add try-on photo'}</strong>
            <span>Drop here or click to browse</span>
          </button>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept={PHOTO_TYPES.join(',')}
        hidden
        onChange={(e) => {
          upload(e.target.files?.[0]);
          e.target.value = '';
        }}
      />

      <ul className="field__hint" style={{ margin: '8px 0 0', paddingLeft: 18 }}>
        {TIPS.map((t) => <li key={t}>{t}</li>)}
      </ul>
      {(problem || error) && <p className="field__error" role="alert">{problem || error}</p>}
    </div>
  );
}
