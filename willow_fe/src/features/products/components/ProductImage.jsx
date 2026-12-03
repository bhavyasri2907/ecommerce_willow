import { useState } from 'react';
import Garment from '../../../assets/icons/Garment.jsx';

/**
 * A product photo. When there isn't one (or it fails to load) it falls back to a
 * tile in the product's colour with a drawing of its category.
 */
export default function ProductImage({ product, src = product.imageUrl, className = '', iconSize = '55%' }) {
  const [failedSrc, setFailedSrc] = useState(null);

  if (src && failedSrc !== src) {
    return (
      <div className={`product-image ${className}`}>
        <img src={src} alt={product.name} loading="lazy" onError={() => setFailedSrc(src)} />
      </div>
    );
  }

  const hex = product.hex || '#B4636F';
  return (
    <div className={`product-image product-image--drawn ${className}`} style={{ background: `${hex}22` }}>
      <Garment type={product.type} hex={hex} size={iconSize} />
    </div>
  );
}
