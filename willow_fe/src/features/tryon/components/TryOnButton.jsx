import { useCallback, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../../context/AuthContext.jsx';
import { useTryOnSupported } from '../hooks/useTryOnCapabilities.js';
import { HangerIcon } from '../TryOnIcons.jsx';
import TryOnDialog from './TryOnDialog.jsx';

/**
 * "See it on me" on the product page. Renders nothing unless the try-on service is up and
 * supports this product's body region, so unsupported products look exactly as before.
 * Signed-out shoppers are sent to log in and brought back to the product.
 */
export default function TryOnButton({ product }) {
  // The product's subcategory decides the body region (a saree or innerwear has none).
  const supported = useTryOnSupported(product.tryOnRegion);
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);

  if (!supported) return null;

  function handleClick() {
    if (!user) {
      navigate('/login', { state: { from: location.pathname } });
      return;
    }
    setOpen(true);
  }

  return (
    <>
      <button type="button" className="tryon-cta" onClick={handleClick}>
        <HangerIcon size={18} />
        <span className="tryon-cta__text">
          <strong>See it on me</strong>
          <span>Upload a photo and preview this piece on you</span>
        </span>
        <span className="tryon-cta__badge">AI</span>
      </button>
      {open && <TryOnDialog product={product} onClose={close} />}
    </>
  );
}
